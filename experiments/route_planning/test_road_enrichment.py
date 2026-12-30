"""Synthetic public geometry and download-boundary regression tests."""

import json

import pytest

from experiments.route_planning import run_enrichment_pilot as pilot
from experiments.route_planning.preview_enrichment import (
    build_preview,
    verify_map_archive,
)
from experiments.route_planning.road_enrichment import (
    digiroad_surface,
    geographic,
    reconcile,
)


def line(identifier, points, **properties):
    return {
        "type": "Feature",
        "id": identifier,
        "geometry": {
            "type": "LineString",
            "coordinates": [geographic(point) for point in points],
        },
        "properties": properties,
    }


def road(identifier, points, **properties):
    return line(identifier, points, highway="unclassified", **properties)


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        (1, "paved"),
        (2, "paved"),
        (3, "unpaved"),
        (4, "unknown"),
        (99, "paved"),
        (40, "unknown"),
        (10, "unknown"),
        (None, "unknown"),
    ],
)
def test_current_digiroad_surface_codes(code, expected):
    assert digiroad_surface(code) == expected


def test_partial_surface_coverage_never_extends_to_entire_way():
    roads = [road("w1", [(100, 100), (200, 100)])]
    sources = {"surface": [line("s1", [(100, 102), (150, 102)], arvo=3)]}
    report, features = reconcile(roads, sources)
    assert report["road_length_km"] == {
        "total": 0.1,
        "osm_unknown": 0.1,
        "candidate_unpaved": 0.05,
        "candidate_unknown": 0.05,
    }
    assert len(features) >= 4
    assert all(feature["properties"]["osm_surface"] is None for feature in features)
    assert all(
        feature["properties"]["supplemental"]["surface"]["id"] == "s1"
        for feature in features
    )


def test_qa_keeps_missing_and_rejected_fragments_and_only_merges_adjacent_matches():
    roads = [road("w1", [(100, 100), (200, 100)]), road("w2", [(300, 100), (400, 100)])]
    sources = {
        "surface": [line("s1", [(100, 100), (150, 100)], arvo=3)],
        "width": [line("width1", [(100, 100), (150, 100)], arvo=400)],
        "condition": [line("condition1", [(100, 100), (150, 100)], kunto_lk_nro=2)],
    }
    report, features = reconcile(roads, sources, qa=True)
    standard_report, _ = reconcile(roads, sources)
    assert report["road_length_km"] == standard_report["road_length_km"]
    assert report["source_matching_km"] == standard_report["source_matching_km"]
    assert report["output_fragments"] == standard_report["output_fragments"]
    additions = [f for f in features if f["properties"]["surface_change"] == "added"]
    assert len(additions) == 1
    assert additions[0]["properties"]["width_arvo"] == 400
    assert additions[0]["properties"]["condition_kunto_lk_nro"] == 2
    assert additions[0]["geometry"]["coordinates"][-1] == [
        round(v, 7) for v in geographic((150, 100))
    ]
    assert any(f["properties"]["surface_status"] == "missing" for f in features)
    assert any(f["properties"]["osm_id"] == "w2" for f in features)


def test_qa_displays_conflicts_and_rejected_observations_without_transferring_values():
    roads = [road("w1", [(100, 100), (200, 100)], surface="asphalt")]
    sources = {
        "surface": [line("s1", [(100, 100), (200, 100)], arvo=3)],
        "width": [
            line("w1", [(100, 100), (200, 100)], arvo=400),
            line("w2", [(100, 101), (200, 101)], arvo=600),
        ],
    }
    _, features = reconcile(roads, sources, qa=True)
    assert features
    for feature in features:
        props = feature["properties"]
        assert props["osm_surface"] == "asphalt"
        assert props["candidate_surface"] == "unknown"
        assert props["surface_change"] == "conflict"
        assert props["width_status"] == "ambiguous"
        assert "width_arvo" not in props


def test_preview_build_checks_source_hash_and_preserves_original_files(tmp_path):
    work = tmp_path / "pilot"
    cache = work / "map_cache"
    cache.mkdir(parents=True)
    out = tmp_path / "preview"
    out.mkdir()
    surface = cache / "surface.geojson"
    surface.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [line("s1", [(100, 100), (200, 100)], arvo=3)],
            }
        )
    )
    road_path = cache / "roads.geojson"
    road_path.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [road("w1", [(100, 100), (200, 100)])],
            }
        )
    )
    manifest = {
        "bbox": pilot.BOUNDS,
        "osm_source_sha256": "osm-hash",
        "sources": {
            "surface": {
                "collection": pilot.SOURCES["surface"],
                "bytes": surface.stat().st_size,
                "sha256": pilot.file_sha256(surface),
            }
        },
    }
    (work / "sources.json").write_text(json.dumps(manifest))
    before = {path.name: path.read_bytes() for path in cache.iterdir()}
    report = build_preview(work, out)
    assert report["status"] == "unvalidated-pilot"
    assert report["road_length_km"]["candidate_unpaved"] == 0.1
    assert (out / "qa.geojson").is_file()
    assert (out / "digiroad-surface.geojson").is_file()
    assert {path.name: path.read_bytes() for path in cache.iterdir()} == before
    surface.write_text("changed")
    with pytest.raises(ValueError, match="Source checksum changed"):
        build_preview(work, out)


def test_preview_requires_matching_map_snapshot_and_archive(tmp_path):
    work = tmp_path / "pilot"
    work.mkdir()
    (work / "sources.json").write_text(json.dumps({"osm_source_sha256": "osm-hash"}))
    country = tmp_path / "country"
    cache = country / "map_cache"
    cache.mkdir(parents=True)
    archive = cache / "finland.pmtiles"
    archive.write_bytes(b"public fixture")
    metadata = {
        "source": {"sha256": "osm-hash"},
        "archive": {
            "filename": "map_cache/finland.pmtiles",
            "bytes": archive.stat().st_size,
            "sha256": pilot.file_sha256(archive),
        },
    }
    (country / "map.json").write_text(json.dumps(metadata))
    verify_map_archive(work, archive)
    archive.write_bytes(b"changed")
    with pytest.raises(ValueError, match="does not match map.json"):
        verify_map_archive(work, archive)
    metadata["source"]["sha256"] = "different"
    (country / "map.json").write_text(json.dumps(metadata))
    with pytest.raises(ValueError, match="different OSM snapshots"):
        verify_map_archive(work, archive)


def test_crossing_is_not_a_match():
    roads = [road("w1", [(100, 100), (200, 100)])]
    sources = {"surface": [line("s1", [(150, 50), (150, 150)], arvo=3)]}
    report, features = reconcile(roads, sources)
    assert report["source_matching_km"]["surface"] == {"missing": 0.1}
    assert features == []


def test_parallel_osm_roads_are_ambiguous():
    roads = [road("w1", [(100, 100), (200, 100)]), road("w2", [(100, 104), (200, 104)])]
    sources = {"surface": [line("s1", [(100, 102), (200, 102)], arvo=3)]}
    report, features = reconcile(roads, sources)
    assert report["source_matching_km"]["surface"] == {"ambiguous": 0.2}
    assert features == []


def test_competing_source_roads_are_ambiguous():
    roads = [road("w1", [(100, 100), (200, 100)])]
    sources = {
        "surface": [
            line("s1", [(100, 99), (200, 99)], arvo=3),
            line("s2", [(100, 101), (200, 101)], arvo=1),
        ]
    }
    report, features = reconcile(roads, sources)
    assert report["source_matching_km"]["surface"] == {"ambiguous": 0.1}
    assert features == []


def test_reverse_alignment_and_conflict_preserve_original_attributes():
    roads = [road("w1", [(100, 100), (200, 100)], surface="asphalt", access="private")]
    sources = {
        "surface": [line("s1", [(200, 100), (100, 100)], arvo=3)],
        "condition": [line("c1", [(100, 100), (200, 100)], kunto_lk="Huono")],
    }
    report, features = reconcile(roads, sources)
    assert report["road_length_km"]["conflict"] == 0.1
    assert report["road_length_km"]["candidate_unknown"] == 0.1
    assert all(f["properties"]["osm_surface"] == "asphalt" for f in features)
    assert all(
        f["properties"]["supplemental"]["condition"]["properties"]["kunto_lk"]
        == "Huono"
        for f in features
    )
    assert roads[0]["properties"]["access"] == "private"


def test_road_class_and_condition_never_imply_surface():
    roads = [road("w1", [(100, 100), (200, 100)])]
    sources = {
        "gravel_class": [line("g1", [(100, 100), (200, 100)], soratieluokka="I")],
        "surface": [line("s1", [(100, 100), (200, 100)], arvo=4)],
    }
    report, _ = reconcile(roads, sources)
    assert report["road_length_km"]["candidate_unknown"] == 0.1


def test_bbox_clips_complete_ways_before_length_counting():
    roads = [road("w1", [(-100, 100), (100, 100)])]
    report, _ = reconcile(roads, {})
    assert report["road_length_km"]["total"] == 0.1


def test_invalid_coordinates_are_rejected():
    invalid = road("w1", [(100, 100), (200, 100)])
    invalid["geometry"]["coordinates"][0] = [300000, 7000000]
    with pytest.raises(ValueError, match="WGS84"):
        reconcile([invalid], {})


def test_download_follows_pagination_and_records_provenance(tmp_path, monkeypatch):
    feature = line("s1", [(100, 100), (200, 100)], arvo=3)
    second = line("s2", [(300, 100), (400, 100)], arvo=1)
    path = tmp_path / "surface.geojson"
    base = pilot.BASE + pilot.SOURCES["surface"] + "/items"
    pages = iter(
        [
            {
                "type": "FeatureCollection",
                "numberMatched": 2,
                "features": [feature],
                "links": [
                    {"rel": "next", "href": base + "?bbox=" + pilot.BBOX + "&offset=1"}
                ],
            },
            {"type": "FeatureCollection", "numberMatched": 2, "features": [second]},
        ]
    )
    monkeypatch.setattr(pilot, "read_json", lambda url: next(pages))
    metadata = pilot.fetch_collection(pilot.SOURCES["surface"], path)
    assert metadata["features"] == 2
    assert metadata["declared_crs"] == [None]
    assert metadata["geometry_counts"] == {
        "bbox_overlap": 2,
        "outside_bbox": 0,
        "null_geometry": 0,
    }
    assert metadata["sha256"] == pilot.file_sha256(path)
    assert json.loads(path.read_text())["features"] == [feature, second]


@pytest.mark.parametrize(
    "name",
    [
        "urn:ogc:def:crs:EPSG::4326",
        "EPSG:4326",
        "http://www.opengis.net/def/crs/OGC/1.3/CRS84",
    ],
)
def test_download_accepts_known_wgs84_names_with_lon_lat_geometry(
    tmp_path, monkeypatch, name
):
    feature = line("s1", [(-50, 100), (200, 100)], arvo=3)
    page = {
        "type": "FeatureCollection",
        "crs": {"type": "name", "properties": {"name": name}},
        "features": [feature],
    }
    monkeypatch.setattr(pilot, "read_json", lambda url: page)
    path = tmp_path / "surface.geojson"
    metadata = pilot.fetch_collection(pilot.SOURCES["surface"], path)
    assert metadata["declared_crs"] == [name]
    assert json.loads(path.read_text()) == {
        "type": "FeatureCollection",
        "features": [feature],
    }


@pytest.mark.parametrize(
    ("name", "coordinates", "message"),
    [
        ("EPSG:3067", [[24.5, 60.7], [24.6, 60.8]], "EPSG:3067"),
        ("not-CRS84", [[24.5, 60.7], [24.6, 60.8]], "not-CRS84"),
        ("EPSG:4326", [[60.7, 24.5], [60.8, 24.6]], "reversed CRS axes"),
        ("EPSG:4326", [[60.9, 24.3], [60.91, 24.31]], "reversed CRS axes"),
        ("EPSG:4326", [[300000, 7000000], [300010, 7000010]], "WGS84"),
        (None, [[60.7, 24.5], [60.8, 24.6]], "reversed CRS axes"),
    ],
)
def test_download_rejects_unknown_crs_or_wrong_coordinates(
    tmp_path, monkeypatch, name, coordinates, message
):
    feature = line("s1", [(100, 100), (200, 100)], arvo=3)
    feature["geometry"]["coordinates"] = coordinates
    page = {"type": "FeatureCollection", "features": [feature]}
    if name is not None:
        page["crs"] = {"type": "name", "properties": {"name": name}}
    monkeypatch.setattr(pilot, "read_json", lambda url: page)
    path = tmp_path / "surface.geojson"
    with pytest.raises(ValueError, match=message):
        pilot.fetch_collection(pilot.SOURCES["surface"], path)
    assert not path.exists()


def test_download_retains_outside_bbox_features_without_affecting_matching(
    tmp_path, monkeypatch
):
    inside = line("inside", [(100, 100), (200, 100)], arvo=3)
    outside = line("outside", [(-700, 100), (-600, 100)], arvo=1)
    north = line("north", [(100, 100), (200, 100)], arvo=1)
    north["geometry"]["coordinates"] = [[24.70, 60.871], [24.71, 60.872]]
    missing = {**inside, "id": "missing", "geometry": None}
    features = [inside, outside, north, missing]
    page = {
        "type": "FeatureCollection",
        "crs": {"type": "name", "properties": {"name": "EPSG:4326"}},
        "numberMatched": len(features),
        "features": features,
    }
    monkeypatch.setattr(pilot, "read_json", lambda url: page)
    path = tmp_path / "surface.geojson"
    metadata = pilot.fetch_collection(pilot.SOURCES["surface"], path)
    assert metadata["features"] == 4
    assert metadata["geometry_counts"] == {
        "bbox_overlap": 1,
        "outside_bbox": 2,
        "null_geometry": 1,
    }
    downloaded = json.loads(path.read_text())["features"]
    assert downloaded == features
    roads = [road("w1", [(100, 100), (200, 100)])]
    report, candidates = reconcile(roads, {"surface": downloaded})
    expected_report, expected_candidates = reconcile(roads, {"surface": [inside]})
    assert candidates == expected_candidates
    assert report["road_length_km"] == expected_report["road_length_km"]
    assert report["source_matching_km"] == expected_report["source_matching_km"]
    assert report["input_feature_counts"] == {"surface": 4}


@pytest.mark.parametrize(
    "reason", ["incomplete", "external", "wrong_bbox", "duplicate"]
)
def test_failed_download_does_not_publish_partial_collection(
    tmp_path, monkeypatch, reason
):
    feature = line("s1", [(100, 100), (200, 100)], arvo=3)
    path = tmp_path / "surface.geojson"
    page = {"type": "FeatureCollection", "numberMatched": 2, "features": [feature]}
    base = pilot.BASE + pilot.SOURCES["surface"] + "/items"
    if reason == "external":
        page["links"] = [{"rel": "next", "href": "https://example.com/items"}]
    elif reason == "wrong_bbox":
        page["links"] = [{"rel": "next", "href": base + "?bbox=0,0,1,1"}]
    elif reason == "duplicate":
        page["features"].append(feature)
    monkeypatch.setattr(pilot, "read_json", lambda url: page)
    with pytest.raises(ValueError):
        pilot.fetch_collection(pilot.SOURCES["surface"], path)
    assert not path.exists()


def test_gap_within_multiline_observation_is_not_bridged():
    roads = [road("w1", [(100, 100), (110, 100)])]
    source = line("s1", [(100, 100), (102, 100)], arvo=3)
    source["geometry"] = {
        "type": "MultiLineString",
        "coordinates": [
            [geographic((100, 100)), geographic((102, 100))],
            [geographic((104, 100)), geographic((110, 100))],
        ],
    }
    report, features = reconcile(roads, {"surface": [source]})
    assert report["source_matching_km"]["surface"] == {"partial": 0.01}
    assert features == []


def test_osmium_export_uses_supported_type_id_option(tmp_path, monkeypatch):
    commands = []
    monkeypatch.setattr(
        pilot.subprocess, "run", lambda args, **kw: commands.append(args)
    )
    pilot.extract_osm(tmp_path / "finland.osm.pbf", tmp_path)
    assert "--add-unique-id=type_id " in commands[0][-1]


def test_reuse_downloads_preserves_provenance_and_rejects_changed_inputs(
    tmp_path, monkeypatch
):
    previous = tmp_path / "previous"
    original_cache = previous / "map_cache"
    original_cache.mkdir(parents=True)
    feature = line("s1", [(100, 100), (200, 100)], arvo=3)
    page = {"type": "FeatureCollection", "features": [feature]}
    monkeypatch.setattr(pilot, "read_json", lambda url: page)
    original = original_cache / "surface.geojson"
    metadata = pilot.fetch_collection(pilot.SOURCES["surface"], original)
    manifest = {
        "bbox": pilot.BOUNDS,
        "osm_source_sha256": "original-osm-hash",
        "sources": {"surface": metadata},
        "errors": {"width": "Unavailable"},
    }
    (previous / "sources.json").write_text(json.dumps(manifest))
    new_cache = tmp_path / "new"
    new_cache.mkdir()
    reused = pilot.reuse_downloads(previous, new_cache, "original-osm-hash")
    assert reused["sources"] == json.loads(json.dumps(manifest["sources"]))
    assert reused["errors"] == manifest["errors"]
    assert reused["reused_downloads"] is True
    assert (new_cache / original.name).read_bytes() == original.read_bytes()
    with pytest.raises(ValueError, match="different bounds or OSM input"):
        pilot.reuse_downloads(previous, new_cache, "different-hash")
    original.write_bytes(original.read_bytes() + b" ")
    with pytest.raises(ValueError, match="source verification failed: surface"):
        pilot.reuse_downloads(previous, new_cache, "original-osm-hash")


def test_empty_collection_with_null_crs_is_a_valid_zero_feature_download(
    tmp_path, monkeypatch
):
    page = {
        "type": "FeatureCollection",
        "crs": None,
        "numberMatched": 0,
        "numberReturned": 0,
        "features": [],
    }
    monkeypatch.setattr(pilot, "read_json", lambda url: page)
    path = tmp_path / "gravel.geojson"
    metadata = pilot.fetch_collection(pilot.SOURCES["gravel_class"], path)
    assert metadata["features"] == 0
    assert metadata["declared_crs"] == [None]
    assert json.loads(path.read_text())["features"] == []
    assert metadata["sha256"] == pilot.file_sha256(path)


@pytest.mark.parametrize(
    "changes",
    [
        {"features": [line("s1", [(100, 100), (200, 100)], arvo=3)]},
        {"numberMatched": 1},
        {"numberReturned": 1},
        {"links": [{"rel": "next", "href": "https://example.com/items"}]},
    ],
)
def test_null_crs_does_not_allow_nonempty_or_incomplete_responses(
    tmp_path, monkeypatch, changes
):
    page = {
        "type": "FeatureCollection",
        "crs": None,
        "features": [],
        "numberMatched": 0,
        "numberReturned": 0,
        **changes,
    }
    monkeypatch.setattr(pilot, "read_json", lambda url: page)
    path = tmp_path / "gravel.geojson"
    with pytest.raises(ValueError):
        pilot.fetch_collection(pilot.SOURCES["gravel_class"], path)
    assert not path.exists()
