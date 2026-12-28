"""Encrypted derived-cache and buffered spatial-query regressions."""

from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from importlib import import_module
from math import sin

import pytest

OWNER = "syntheticspatialowner"
PASSPHRASE = "synthetic spatial benchmark passphrase"


@pytest.fixture
def pipeline(hass, enable_custom_integrations):
    return (
        import_module("custom_components.trackatlas.storage"),
        import_module("custom_components.trackatlas.activity_query"),
        import_module("custom_components.trackatlas.map_index"),
    )


def gpx_segments(*segments):
    points = []
    timestamp = datetime(2026, 1, 1, tzinfo=UTC)
    for segment in segments:
        points.append("<trkseg>")
        for lat, lon in segment:
            points.append(
                f'<trkpt lat="{lat}" lon="{lon}"><time>{timestamp.isoformat()}'
                "</time></trkpt>"
            )
            timestamp += timedelta(seconds=1)
        points.append("</trkseg>")
    return (
        '<gpx xmlns="http://www.topografix.com/GPX/1/1" version="1.1"><trk>'
        + "".join(points)
        + "</trk></gpx>"
    ).encode()


def gpx_with_isolated_long_gap():
    points = []
    timestamp = datetime(2026, 1, 1, tzinfo=UTC)
    longitude = 0.0

    def append_point(interval_seconds):
        nonlocal timestamp
        timestamp += timedelta(seconds=interval_seconds)
        points.append(
            f'<trkpt lat="0" lon="{longitude}"><time>{timestamp.isoformat()}'
            "</time></trkpt>"
        )

    append_point(0)
    for _ in range(8):
        longitude += 0.00027
        append_point(1)
    longitude += 0.18
    append_point(600)
    for _ in range(8):
        longitude += 0.00027
        append_point(1)
    return (
        '<gpx xmlns="http://www.topografix.com/GPX/1/1" version="1.1"><trk><trkseg>'
        + "".join(points)
        + "</trkseg></trk></gpx>"
    ).encode()


def map_result(query, db, *, heatmap=False, **options):
    filters = {
        "search": "",
        "groups": {"category": [], "equipment": [], "tag": []},
        "missing": set(),
        "rating": None,
        "favorite": False,
        "period": "all",
        "anchor": None,
        "start": None,
        "end": None,
    }
    if "speed_range" in options:
        filters["speed_range"] = options.pop("speed_range")
    return query.library_map(db, filters, UTC, date(2026, 1, 1), heatmap, **options)


def test_map_geometry_cuts_an_unreliable_gap_without_changing_original_gpx(
    pipeline, tmp_path
):
    storage, query, _ = pipeline
    path = tmp_path / "vault"
    content = gpx_with_isolated_long_gap()
    storage.create_vault(path, OWNER, PASSPHRASE)
    with closing(storage.open_vault(path, OWNER, PASSPHRASE)) as db:
        assert storage.import_gpx(db, "gap.gpx", content) == "imported"
        activity_id = db.execute("SELECT id FROM activity").fetchone()[0]

        result = map_result(query, db)
        map_paths = result["routes"][activity_id]

        assert len(map_paths) == 2
        assert abs(map_paths[1][0][1] - map_paths[0][-1][1]) > 0.1
        filtered = map_result(query, db, speed_range=(0, 2_000))
        assert len(filtered["routes"][activity_id]) == 2
        assert storage.read_original_gpx(db, activity_id) == content


def test_road_match_fallback_does_not_restore_an_unreliable_gap(pipeline, tmp_path):
    storage, query, _ = pipeline
    road_matching = import_module("custom_components.trackatlas.road_matching")
    path = tmp_path / "vault"
    content = gpx_with_isolated_long_gap()
    storage.create_vault(path, OWNER, PASSPHRASE)
    with closing(storage.open_vault(path, OWNER, PASSPHRASE)) as db:
        assert storage.import_gpx(db, "gap.gpx", content) == "imported"
        activity_id = db.execute("SELECT id FROM activity").fetchone()[0]
        source_coordinates = [
            (latitude, longitude)
            for latitude, longitude in db.execute(
                """
                SELECT latitude, longitude FROM activity_point
                WHERE activity_id = ? ORDER BY track_index, segment_index, point_index
                """,
                (activity_id,),
            )
        ]
        assert road_matching.save_road_matches(
            db, activity_id, "motorcycle", {(0, 0): [source_coordinates]}
        )

        result = map_result(query, db, use_road_matches=True)
        map_paths = result["routes"][activity_id]

        assert len(map_paths) == 2
        assert abs(map_paths[1][0][1] - map_paths[0][-1][1]) > 0.1
        assert storage.read_original_gpx(db, activity_id) == content


def test_focused_route_keeps_matched_road_bends_before_zooming(pipeline, tmp_path):
    storage, query, _ = pipeline
    road_matching = import_module("custom_components.trackatlas.road_matching")
    path = tmp_path / "vault"
    recorded = [(0, 0), (0, 0.00015), (0, 0.00030)]
    matched = [recorded[0], (0.00008, 0.00015), recorded[-1]]
    storage.create_vault(path, OWNER, PASSPHRASE)
    with closing(storage.open_vault(path, OWNER, PASSPHRASE)) as db:
        assert storage.import_gpx(db, "bend.gpx", gpx_segments(recorded)) == "imported"
        activity_id = db.execute("SELECT id FROM activity").fetchone()[0]
        assert road_matching.save_road_matches(
            db, activity_id, "auto", {(0, 0): [matched]}
        )

        overview = map_result(query, db, use_road_matches=True)
        focused = map_result(
            query, db, focus_activity_id=activity_id, use_road_matches=True
        )
        zoomed = map_result(query, db, detail=(0, 0, 1, 1), use_road_matches=True)
        recorded_focus = map_result(query, db, focus_activity_id=activity_id)

        assert overview["routes"][activity_id] == [
            [list(recorded[0]), list(recorded[-1])]
        ]
        assert zoomed["routes"][activity_id] == [[list(point) for point in matched]]
        assert focused["routes"][activity_id] == zoomed["routes"][activity_id]
        assert recorded_focus["routes"][activity_id] == [[recorded[0], recorded[-1]]]


def test_road_screen_cache_reuses_only_complete_immutable_source_segments(
    pipeline, tmp_path, monkeypatch
):
    storage, query, _ = pipeline
    road_matching = import_module("custom_components.trackatlas.road_matching")
    path = tmp_path / "vault"
    storage.create_vault(path, OWNER, PASSPHRASE)
    normal = gpx_segments([(0, 0), (0, 0.0002), (0, 0.0004)])
    gap = gpx_with_isolated_long_gap()
    with closing(storage.open_vault(path, OWNER, PASSPHRASE)) as db:
        for name, content in (("normal", normal), ("gap", gap)):
            assert storage.import_gpx(db, name + ".gpx", content) == "imported"
        ids = dict(db.execute("SELECT filename, activity_id FROM activity_source"))
        for activity_id in ids.values():
            points = [
                (latitude, longitude)
                for latitude, longitude in db.execute(
                    """
                    SELECT latitude, longitude FROM activity_point
                    WHERE activity_id = ? ORDER BY point_index
                    """,
                    (activity_id,),
                )
            ]
            assert road_matching.save_road_matches(
                db, activity_id, "auto", {(0, 0): [points]}
            )
        cold = map_result(query, db, use_road_matches=True)
        assert len(cold["routes"][ids["gap.gpx"]]) == 2
        assert sorted(
            db.execute("SELECT has_gaps FROM activity_road_screen_cache").fetchall()
        ) == [(0,), (1,)]

    original = query._reliable_map_paths
    screened = []

    def count_screened(rows):
        if rows:
            screened.append(len(rows))
        return original(rows)

    monkeypatch.setattr(query, "_reliable_map_paths", count_screened)
    with closing(storage.open_vault(path, OWNER, PASSPHRASE)) as db:
        assert map_result(query, db, use_road_matches=True) == cold
        assert screened == [18]
        screened.clear()

        # A different matched shape still uses the immutable source's gap check.
        replacement = [(0.001, 0), (0.001, 0.0004)]
        assert road_matching.save_road_matches(
            db, ids["normal.gpx"], "auto", {(0, 0): [replacement]}
        )
        changed = map_result(query, db, use_road_matches=True)
        assert changed["routes"][ids["normal.gpx"]] == [
            [list(point) for point in replacement]
        ]
        assert screened == [18]
        screened.clear()

        monkeypatch.setattr(
            query,
            "DISPLAY_PATH_ALGORITHM_VERSION",
            query.DISPLAY_PATH_ALGORITHM_VERSION + 1,
        )
        assert map_result(query, db, use_road_matches=True) == changed
        assert sorted(screened) == [3, 18]
        screened.clear()

        detail = (0, 0, 50, 5)
        cached_detail = map_result(query, db, use_road_matches=True, detail=detail)
        with db:
            db.execute("DELETE FROM activity_road_screen_cache")
        uncached_detail = map_result(query, db, use_road_matches=True, detail=detail)
        assert cached_detail == uncached_detail

        with db:
            db.execute("DELETE FROM activity_road_screen_cache")
        with monkeypatch.context() as patch:
            patch.setattr(query, "MAP_INPUT_LIMIT", 4)
            assert map_result(query, db, use_road_matches=True)["truncated"]
        assert db.execute(
            "SELECT count(*) FROM activity_road_screen_cache"
        ).fetchone() == (0,)
        map_result(query, db, use_road_matches=True)
        assert storage.delete_activity(db, ids["normal.gpx"], 1) == "deleted"
        assert db.execute(
            "SELECT count(*) FROM activity_road_screen_cache WHERE activity_id = ?",
            (ids["normal.gpx"],),
        ).fetchone() == (0,)


def test_source_and_algorithm_version_control_encrypted_cache_reuse(
    pipeline, tmp_path, monkeypatch
):
    storage, query, _ = pipeline
    path = tmp_path / "vault"
    content = gpx_segments([(0, 0), (0, 0.0002), (0, 0.0004), (0, 0.0006)])
    storage.create_vault(path, OWNER, PASSPHRASE)
    with closing(storage.open_vault(path, OWNER, PASSPHRASE)) as db:
        assert storage.import_gpx(db, "synthetic.gpx", content) == "imported"
        activity_id = db.execute("SELECT id FROM activity").fetchone()[0]
        assert db.execute("SELECT count(*) FROM activity_overview").fetchone() == (1,)
        first = map_result(query, db)
        speed = query.activity_speeds(db, activity_id)
        bounds = map_result(query, db, speed_bounds=True)
        assert speed["diagnostics"]["raw_max_mps"] == pytest.approx(22.239, abs=0.01)
        assert speed["diagnostics"]["filtered_top_mps"] == pytest.approx(
            speed["diagnostics"]["raw_max_mps"]
        )
        assert bounds == {"speed_max": 81, "truncated": False}

    def unexpected(*args):
        pytest.fail("A valid cached result should avoid recomputation")

    with closing(storage.open_vault(path, OWNER, PASSPHRASE)) as db:
        with monkeypatch.context() as patches:
            patches.setattr(storage, "parse_gpx", unexpected)
            patches.setattr(query, "analyze_gpx_speed", unexpected)
            patches.setattr(query, "_timed_map_points", unexpected)
            patches.setattr(query, "simplify_paths", unexpected)
            assert storage.import_gpx(db, "renamed.gpx", content) == "duplicate"
            assert map_result(query, db) == first
            assert map_result(query, db, speed_bounds=True) == bounds
            assert query.activity_speeds(db, activity_id) == speed

        original_analyze = query.analyze_gpx_speed
        calls = []

        def track_analysis(original, config):
            calls.append(config)
            return original_analyze(original, config)

        monkeypatch.setattr(query, "analyze_gpx_speed", track_analysis)
        config = query.SpeedConfig(window_s=8)
        configured = query.activity_speeds(db, activity_id, config)
        assert (
            configured["diagnostics"]["raw_max_mps"]
            == speed["diagnostics"]["raw_max_mps"]
        )
        assert query.activity_speeds(db, activity_id, config) == configured
        monkeypatch.setattr(query, "SPEED_ALGORITHM_VERSION", 9001)
        assert query.activity_speeds(db, activity_id, config) == configured
        assert calls == [config, config]

        with db:
            db.execute("UPDATE activity_overview SET version = 0")
        assert map_result(query, db) == first
        assert db.execute("SELECT version FROM activity_overview").fetchone() == (
            query.OVERVIEW_VERSION,
        )

        # Same filename with different bytes must never reuse the previous source.
        changed = gpx_segments([(0, 0), (0, 0.0005), (0, 0.001), (0, 0.0015)])
        assert storage.import_gpx(db, "synthetic.gpx", changed) == "imported"
        changed_id = db.execute(
            "SELECT id FROM activity WHERE id <> ?", (activity_id,)
        ).fetchone()[0]
        assert (
            query.activity_speeds(db, changed_id)["top_speed_kmh"]
            > speed["top_speed_kmh"]
        )
        assert storage.read_original_gpx(db, activity_id) == content
        assert storage.delete_activity(db, activity_id, 1) == "deleted"
        for table in (
            "activity_speed_cache",
            "activity_map_speed_bound",
            "activity_overview",
            "activity_segment_bounds",
        ):
            assert (
                db.execute(
                    f"SELECT 1 FROM {table} WHERE activity_id = ?", (activity_id,)
                ).fetchone()
                is None
            )


@pytest.mark.parametrize("fallback", [False, True])
def test_buffered_bbox_reads_only_candidate_segments(
    pipeline, tmp_path, monkeypatch, fallback
):
    storage, query, spatial = pipeline
    path = tmp_path / "vault"
    if fallback:
        monkeypatch.setattr(storage, "install_spatial_index", lambda connection: None)
    storage.create_vault(path, OWNER, PASSPHRASE)
    with closing(storage.open_vault(path, OWNER, PASSPHRASE)) as db:
        capability = db.execute(
            "SELECT sqlite_compileoption_used('ENABLE_RTREE')"
        ).fetchone()[0]
        has_rtree = bool(
            db.execute(
                "SELECT 1 FROM sqlite_temp_schema WHERE name = 'segment_rtree'"
            ).fetchone()
        )
        assert has_rtree == (not fallback and bool(capability))
        crossing = [(0, -0.02), (0, 0.02)]
        far = [(45, 80), (45, 81)]
        seam = [(10, 179.97), (10, -179.97)]
        for name, content in (
            ("mixed", gpx_segments(crossing, far)),
            ("far", gpx_segments(far)),
            ("dateline", gpx_segments(seam)),
        ):
            assert storage.import_gpx(db, name + ".gpx", content) == "imported"
        ids = dict(db.execute("SELECT filename, activity_id FROM activity_source"))
        trace = []
        db.set_trace_callback(trace.append)
        detail = (0, 0, 1, 5)
        result = map_result(query, db, detail=detail)
        db.set_trace_callback(None)
        assert result["activity_count"] == 3
        assert result["routes"] == {ids["mixed.gpx"]: [crossing]}
        point_reads = [sql for sql in trace if "ORDER BY point_index LIMIT" in sql]
        assert len(point_reads) == 1
        assert ids["mixed.gpx"] in point_reads[0]
        assert "segment_index = 0" in point_reads[0]
        bbox_sql = next(sql for sql in trace if "bounds.min_lat <=" in sql)
        plan = [step[-1] for step in db.execute("EXPLAIN QUERY PLAN " + bbox_sql)]
        if has_rtree:
            assert any("VIRTUAL TABLE INDEX" in step for step in plan)
            assert (
                db.execute(
                    "SELECT 1 FROM sqlite_schema WHERE name LIKE '%rtree%'"
                ).fetchone()
                is None
            )
        else:
            assert any("SEARCH bounds USING INDEX" in step for step in plan)

        seam_detail = (10, -179.99, 5, 5)
        assert map_result(query, db, detail=seam_detail)["routes"] == {
            ids["dateline.gpx"]: [seam],
        }
        speed = query.activity_speeds(db, ids["mixed.gpx"])
        assert map_result(query, db, detail=detail, speed_range=(0, 20_000))[
            "routes"
        ] == {ids["mixed.gpx"]: [crossing]}
        assert (
            map_result(query, db, detail=detail, speed_range=(0, 100))["routes"] == {}
        )
        assert query.activity_speeds(db, ids["mixed.gpx"]) == speed
        assert storage.delete_activity(db, ids["mixed.gpx"], 1) == "deleted"
        assert (
            spatial.visible_segments(
                db, [ids["mixed.gpx"]], query._detail_bounds(detail)
            )
            == {}
        )
        if has_rtree:
            assert db.execute("SELECT count(*) FROM temp.segment_rtree").fetchone() == (
                2,
            )


def test_speed_filter_selects_whole_activity_independently_of_viewport(
    pipeline, tmp_path, monkeypatch
):
    storage, query, _ = pipeline
    path = tmp_path / "vault"
    storage.create_vault(path, OWNER, PASSPHRASE)
    with closing(storage.open_vault(path, OWNER, PASSPHRASE)) as db:
        near = [(0, 0), (0, 0.0001)]
        far = [(0, 1), (0, 1.0002)]
        content = gpx_segments(near, far)
        assert storage.import_gpx(db, "matching.gpx", content) == "imported"
        assert storage.import_gpx(db, "slow.gpx", gpx_segments(near)) == "imported"
        ids = dict(db.execute("SELECT filename, activity_id FROM activity_source"))
        detail = (0, 0, 1, 5)
        result = map_result(query, db, detail=detail, speed_range=(70, 90))
        assert result["activity_count"] == 1
        assert result["routes"] == {ids["matching.gpx"]: [near]}
        focused = map_result(
            query, db, focus_activity_id=ids["matching.gpx"], speed_range=(70, 90)
        )
        assert focused["_focus_matched"]
        assert focused["routes"][ids["matching.gpx"]] == [near, far]
        unmatched = map_result(
            query, db, focus_activity_id=ids["slow.gpx"], speed_range=(70, 90)
        )
        assert not unmatched["_focus_matched"]

        monkeypatch.setattr(query, "MAP_INPUT_LIMIT", 4)
        assert map_result(query, db, speed_range=(70, 90))["truncated"]


def test_cached_overviews_and_speed_bounds_preserve_input_budget(
    pipeline, tmp_path, monkeypatch
):
    storage, query, _ = pipeline
    path = tmp_path / "vault"
    content = gpx_segments(
        [(0, lon) for lon in (0, 0.0001, 0.0002, 0.0003, 0.0006, 0.0009, 0.0012)]
    )
    storage.create_vault(path, OWNER, PASSPHRASE)
    with closing(storage.open_vault(path, OWNER, PASSPHRASE)) as db:
        assert storage.import_gpx(db, "synthetic.gpx", content) == "imported"
        assert not map_result(query, db)["truncated"]
        full_bounds = map_result(query, db, speed_bounds=True)
        monkeypatch.setattr(query, "MAP_INPUT_LIMIT", 4)
        capped_routes = map_result(query, db)
        capped_bounds = map_result(query, db, speed_bounds=True)
        assert capped_routes["truncated"]
        assert capped_bounds["truncated"]
        assert capped_bounds["speed_max"] < full_bounds["speed_max"]
        with db:
            db.execute("DELETE FROM activity_overview")
            db.execute("DELETE FROM activity_map_speed_bound")
        assert map_result(query, db) == capped_routes
        assert map_result(query, db, speed_bounds=True) == capped_bounds
        assert db.execute("SELECT input_budget FROM activity_overview").fetchone() == (
            4,
        )
        with monkeypatch.context() as patch:

            def unexpected(*args):
                pytest.fail("A bounded overview with the same cap should be reused")

            patch.setattr(query, "_overview_points", unexpected)
            patch.setattr(query, "_timed_map_points", unexpected)
            assert map_result(query, db) == capped_routes
            assert map_result(query, db, speed_bounds=True) == capped_bounds
        assert db.execute(
            "SELECT scan_budget FROM activity_map_speed_bound"
        ).fetchone() == (4,)


def test_cached_overviews_charge_points_discarded_by_gap_screening(
    pipeline, tmp_path, monkeypatch
):
    storage, query, _ = pipeline
    path = tmp_path / "vault"
    storage.create_vault(path, OWNER, PASSPHRASE)

    def track(number, point_count, duplicate_times=False):
        start = datetime(2026, 1, 1, tzinfo=UTC)
        points = []
        for index in range(point_count):
            timestamp = start + timedelta(seconds=0 if duplicate_times else index * 5)
            latitude = 61 + 0.002 * sin(index / 3)
            longitude = 24 + number * 0.1 + index * 0.0001
            points.append(
                f'<trkpt lat="{latitude:.7f}" lon="{longitude:.7f}">'
                f"<time>{timestamp.isoformat()}</time></trkpt>"
            )
        return (
            '<gpx xmlns="http://www.topografix.com/GPX/1/1" version="1.1">'
            "<trk><trkseg>" + "".join(points) + "</trkseg></trk></gpx>"
        ).encode()

    with closing(storage.open_vault(path, OWNER, PASSPHRASE)) as db:
        for number in range(3):
            content = track(number, 20 if number == 2 else 100, number == 2)
            assert storage.import_gpx(db, f"synthetic-{number}.gpx", content) == (
                "imported"
            )
        monkeypatch.setattr(query, "MAP_INPUT_LIMIT", 100)
        cold = map_result(query, db, quality="high")
        with db:
            db.execute(
                "UPDATE activity_overview SET source_point_count = 0, version = ? "
                "WHERE tolerance_m = 50",
                (query.OVERVIEW_VERSION - 1,),
            )
        rebuilt = map_result(query, db, quality="high")
        warm = map_result(query, db, quality="high")

        assert cold["truncated"]
        assert len(cold["routes"]) == 2
        assert rebuilt == cold
        assert warm == cold

        def unexpected(*args):
            pytest.fail("Identical map budgets should reuse cached overviews")

        monkeypatch.setattr(query, "_overview_points", unexpected)
        assert map_result(query, db, quality="high") == cold


def test_map_result_cache_reuses_both_views_and_invalidates_on_road_match_change(
    pipeline, tmp_path, monkeypatch
):
    storage, query, _ = pipeline
    road_matching = import_module("custom_components.trackatlas.road_matching")
    path = tmp_path / "vault"
    storage.create_vault(path, OWNER, PASSPHRASE)
    with closing(storage.open_vault(path, OWNER, PASSPHRASE)) as db:
        content = gpx_segments([(0, 0), (0, 0.001), (0, 0.002)])
        assert storage.import_gpx(db, "synthetic.gpx", content) == "imported"
        activity_id = db.execute("SELECT id FROM activity").fetchone()[0]
        first_path = [(0.0, 0.0), (0.003, 0.001), (0.0, 0.002)]
        assert road_matching.save_road_matches(
            db, activity_id, "auto", {(0, 0): [first_path]}
        )
        cache = query.MapResultCache()
        calls = []
        original = query.activity_map

        def count_geometry(*args, **kwargs):
            calls.append(1)
            return original(*args, **kwargs)

        monkeypatch.setattr(query, "activity_map", count_geometry)
        options = {"cache": cache, "use_road_matches": True}
        detail = (0, 0, 5, 1)
        overview = map_result(query, db, **options)
        detailed = map_result(query, db, detail=detail, **options)
        assert map_result(query, db, **options) == overview
        assert map_result(query, db, detail=detail, **options) == detailed
        assert len(calls) == 2

        overview["files"][0]["name"] = "modified locally"
        assert (
            map_result(query, db, **options)["files"][0]["name"] != "modified locally"
        )
        second_path = [(0.0, 0.0), (-0.003, 0.001), (0.0, 0.002)]
        assert road_matching.save_road_matches(
            db, activity_id, "auto", {(0, 0): [second_path]}
        )
        changed = map_result(query, db, **options)
        assert changed["routes"] != overview["routes"]
        assert len(calls) == 3


def test_map_result_cache_detects_another_connection_writing(pipeline, tmp_path):
    storage, query, _ = pipeline
    path = tmp_path / "vault"
    storage.create_vault(path, OWNER, PASSPHRASE)
    with closing(storage.open_vault(path, OWNER, PASSPHRASE)) as db:
        assert (
            storage.import_gpx(db, "synthetic.gpx", gpx_segments([(0, 0), (0, 0.001)]))
            == "imported"
        )
        activity_id = db.execute("SELECT id FROM activity").fetchone()[0]
        cache = query.MapResultCache()
        first = map_result(query, db, cache=cache)
        assert map_result(query, db, cache=cache) == first
        with closing(storage.open_vault(path, OWNER, PASSPHRASE)) as writer:
            with writer:
                writer.execute(
                    "UPDATE activity SET name = ? WHERE id = ?",
                    ("synthetic renamed", activity_id),
                )
        updated = map_result(query, db, cache=cache)
        assert updated["files"][0]["name"] == "synthetic renamed"


def test_map_result_cache_separates_modes_and_quality_and_evicts_oldest(
    pipeline, tmp_path, monkeypatch
):
    storage, query, _ = pipeline
    path = tmp_path / "vault"
    storage.create_vault(path, OWNER, PASSPHRASE)
    with closing(storage.open_vault(path, OWNER, PASSPHRASE)) as db:
        assert (
            storage.import_gpx(db, "synthetic.gpx", gpx_segments([(0, 0), (0, 0.001)]))
            == "imported"
        )
        cache = query.MapResultCache()
        original = query.activity_map
        calls = []

        def count_geometry(*args, **kwargs):
            calls.append(1)
            return original(*args, **kwargs)

        monkeypatch.setattr(query, "activity_map", count_geometry)
        options = {"cache": cache, "detail": (0, 0, 5, 1)}
        default = map_result(query, db, **options)
        map_result(query, db, quality="high", **options)
        assert map_result(query, db, **options) == default
        assert "heat" in map_result(query, db, heatmap=True, **options)
        assert map_result(query, db, **options) == default
        assert len(calls) == 3
        map_result(query, db, quality="high", **options)
        assert len(calls) == 4


def test_map_result_cache_does_not_keep_rolled_back_changes(pipeline, tmp_path):
    storage, query, _ = pipeline
    path = tmp_path / "vault"
    storage.create_vault(path, OWNER, PASSPHRASE)
    with closing(storage.open_vault(path, OWNER, PASSPHRASE)) as db:
        assert (
            storage.import_gpx(db, "synthetic.gpx", gpx_segments([(0, 0), (0, 0.001)]))
            == "imported"
        )
        cache = query.MapResultCache()
        options = {"cache": cache, "detail": (0, 0, 5, 1)}
        first = map_result(query, db, **options)
        db.execute("UPDATE activity SET name = ?", ("uncommitted",))
        assert map_result(query, db, **options)["files"][0]["name"] == "uncommitted"
        db.rollback()
        assert map_result(query, db, **options) == first


def test_slider_replaces_stale_raw_max_with_filtered_speed(pipeline, tmp_path):
    storage, query, _ = pipeline
    path = tmp_path / "vault"
    points = [(0, index * 0.0001) for index in range(24)]
    points[11] = (0.004, points[11][1])
    storage.create_vault(path, OWNER, PASSPHRASE)
    with closing(storage.open_vault(path, OWNER, PASSPHRASE)) as db:
        assert (
            storage.import_gpx(db, "synthetic.gpx", gpx_segments(points)) == "imported"
        )
        activity_id = db.execute("SELECT id FROM activity").fetchone()[0]
        with db:
            db.execute(
                "INSERT INTO activity_map_speed_bound VALUES (?, ?, ?, 0, ?)",
                (activity_id, query.MAP_SPEED_BOUND_VERSION - 1, len(points), 1_600),
            )
        speed = query.activity_speeds(db, activity_id)
        assert speed["diagnostics"]["raw_max_mps"] * 3.6 > 1_100
        assert map_result(query, db, speed_bounds=True) == {
            "speed_max": 41,
            "truncated": False,
        }
        version, maximum = db.execute(
            "SELECT version, max_kmh FROM activity_map_speed_bound"
        ).fetchone()
        assert version == query.MAP_SPEED_BOUND_VERSION
        assert maximum == pytest.approx(speed["top_speed_kmh"])
