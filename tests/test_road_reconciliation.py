"""Whole-way coverage guards against repeated fragment width/style changes."""

from copy import deepcopy

from experiments.route_planning.road_reconciliation import covers_way, reconcile_way


def way(surface="asphalt"):
    return {
        "id": "w123",
        "properties": {"highway": "secondary", "surface": surface},
        "geometry": {
            "type": "LineString",
            "coordinates": [[24.5, 60.8], [24.501, 60.8], [24.502, 60.801]],
        },
    }


def fragments(surface="paved", width=650, code=1):
    points = way()["geometry"]["coordinates"]
    return [
        {
            "geometry": {"type": "LineString", "coordinates": [a, b]},
            "properties": {
                "candidate_surface": surface,
                "surface_change": "unchanged",
                "width_cm": width,
                "surface_code": code,
            },
        }
        for a, b in zip(points, points[1:])
    ]


def test_whole_way_class_allows_variation_inside_one_threshold():
    data = fragments()
    data[1]["properties"]["width_cm"] = 699
    result = reconcile_way(way(), data)
    assert result["geometry"] == way()["geometry"]
    assert result["properties"]["width_class"] == 2
    assert (
        result["properties"]["width_min_cm"],
        result["properties"]["width_max_cm"],
    ) == (650, 699)


def test_different_classes_or_partial_coverage_do_not_draw_fragments():
    data = fragments()
    data[1]["properties"]["width_cm"] = 700
    assert reconcile_way(way(), data) is None
    assert reconcile_way(way(), data[:1]) is None


def test_overlapping_length_cannot_mask_gap_or_use_parallel_road():
    points = way()["geometry"]["coordinates"]
    assert not covers_way(points, [points[:2], points[:2]])
    offset = [[x, y + 0.0001] for x, y in points]
    assert not covers_way(points, [offset])
    assert covers_way(points, [points[:2], points[1:]])


def test_missing_surface_needs_complete_consistent_digiroad_evidence():
    data = fragments("unpaved", 600, 3)
    result = reconcile_way(way(None), data)
    assert result["properties"]["candidate_surface"] == "unpaved"
    assert result["properties"]["width_class"] == 3
    assert reconcile_way(way(None), data[:1]) is None
    conflicting = deepcopy(data)
    conflicting[0]["properties"]["surface_change"] = "conflict"
    assert reconcile_way(way("asphalt"), conflicting) is None
