"""Public regional barrier candidates preserve uncertainty and source evidence."""

import json
from pathlib import Path

import pytest

from experiments.route_planning import build_barrier_pilot as pilot
from experiments.route_planning.road_enrichment import BOUNDS, LocalProjection

PROJECTION = LocalProjection(BOUNDS)


def feature(x, y, identifier, **properties):
    return {
        "type": "Feature",
        "id": identifier,
        "geometry": {"type": "Point", "coordinates": PROJECTION.geographic((x, y))},
        "properties": properties,
    }


def export(path: Path, features):
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features}))
    return path, "2026-12-29"


def build(tmp_path, osm, barriers, gates):
    return pilot.build(
        {
            "osm": export(tmp_path / "osm.geojson", osm),
            "mml_barrier": export(tmp_path / "barrier.geojson", barriers),
            "mml_gate": export(tmp_path / "gate.geojson", gates),
        },
        BOUNDS,
    )


def test_unique_close_pair_preserves_raw_sources_and_original_geometry(tmp_path):
    osm = feature(100, 100, "node1", barrier="lift_gate", locked="yes")
    barrier = feature(103, 100, "mml1", modification="2020-01-01")
    opening = feature(200, 200, "mml2")
    result = build(tmp_path, [osm], [barrier], [opening])
    matched, separate = result["features"]
    assert matched["geometry"] == osm["geometry"]
    properties = matched["properties"]
    assert properties["marker"] == "lift_gate"
    assert properties["association"] == "candidate_pair"
    assert properties["observation_count"] == 2
    assert "locked" not in properties
    members = json.loads(properties["observations"])
    assert members[0]["properties"] == osm["properties"]
    assert members[1]["properties"] == barrier["properties"]
    assert members[1]["source_id"] == "mml1"
    assert members[1]["coordinates"] == barrier["geometry"]["coordinates"]
    assert separate["properties"]["marker"] == "fence_opening"
    assert result["pilot"]["observations"] == 3
    assert result["pilot"]["markers"] == 2
    assert result["pilot"]["sources"]["mml_barrier"]["delivery_date"] == "2026-12-29"
    assert len(result["pilot"]["sources"]["mml_barrier"]["sha256"]) == 64


def test_competing_points_and_chains_are_not_collapsed(tmp_path):
    # A and C are outside the match radius but both are near B.
    result = build(
        tmp_path,
        [feature(100, 100, "a", barrier="gate")],
        [feature(104, 100, "b")],
        [feature(108, 100, "c")],
    )
    assert result["pilot"]["markers"] == 3
    assert result["pilot"]["associations"] == {"ambiguous": 3}
    assert [f["properties"]["observation_count"] for f in result["features"]] == [
        1,
        1,
        1,
    ]


def test_fence_opening_and_block_are_not_equivalent(tmp_path):
    result = build(
        tmp_path,
        [feature(100, 100, "a", barrier="block")],
        [],
        [feature(101, 100, "b")],
    )
    assert result["pilot"]["associations"] == {"ambiguous": 2}
    assert {f["properties"]["marker"] for f in result["features"]} == {
        "block",
        "fence_opening",
    }


def test_same_source_neighbors_remain_separate(tmp_path):
    result = build(
        tmp_path,
        [
            feature(100, 100, "a", barrier="gate"),
            feature(101, 100, "b", barrier="gate"),
        ],
        [],
        [],
    )
    assert result["pilot"]["associations"] == {"ambiguous": 2}


def test_missing_osm_match_keeps_road_barrier_as_unknown(tmp_path):
    result = build(tmp_path, [], [feature(100, 100, None)], [])
    props = result["features"][0]["properties"]
    assert props["marker"] == "unknown_barrier"
    assert props["association"] == "single"
    assert json.loads(props["observations"])[0]["source_id"] is None


def test_outside_region_is_counted_but_not_rendered(tmp_path):
    outside = feature(-100, 100, "outside", barrier="gate")
    result = build(tmp_path, [outside], [], [])
    assert result["features"] == []
    assert result["pilot"]["sources"]["osm"]["input_features"] == 1
    assert result["pilot"]["sources"]["osm"]["regional_features"] == 0


@pytest.mark.parametrize(
    "bad_geometry",
    [
        {"type": "LineString", "coordinates": [[24.5, 60.8], [24.6, 60.8]]},
        {"type": "Point", "coordinates": [367000, 6670000]},
        {"type": "Point", "coordinates": [24.5, True]},
    ],
)
def test_invalid_geometry_is_rejected(tmp_path, bad_geometry):
    invalid = feature(100, 100, "a")
    invalid["geometry"] = bad_geometry
    with pytest.raises(ValueError, match="WGS84 point"):
        build(tmp_path, [], [invalid], [])


def test_duplicate_ids_invalid_dates_and_unbounded_region_are_rejected(tmp_path):
    point = feature(100, 100, "id")
    with pytest.raises(ValueError, match="repeated source feature ID"):
        build(tmp_path, [], [point, point], [])
    path, _ = export(tmp_path / "valid.geojson", [point])
    with pytest.raises(ValueError):
        pilot.load_source(path, "mml_barrier", "2026-02-30", BOUNDS)
    with pytest.raises(ValueError, match="bounded Finnish"):
        pilot.validate_bounds((19, 59, 32, 71))


def test_regional_budget_is_enforced(tmp_path, monkeypatch):
    monkeypatch.setattr(pilot, "MAX_REGIONAL_FEATURES", 1)
    with pytest.raises(ValueError, match="feature budget"):
        build(tmp_path, [], [feature(100, 100, "a"), feature(200, 200, "b")], [])


def test_pairs_near_region_boundary_remain_uncertain(tmp_path):
    result = build(
        tmp_path,
        [feature(3, 100, "a", barrier="gate")],
        [feature(6, 100, "b")],
        [],
    )
    assert result["pilot"]["associations"] == {"ambiguous": 2}
