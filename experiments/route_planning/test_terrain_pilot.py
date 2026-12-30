"""Tests for the public regional contour artifact boundary."""

import json

import pytest

from experiments.route_planning.run_terrain_pilot import validate_contours


@pytest.mark.parametrize(
    ("elevation", "coordinates", "valid"),
    [
        (100, [[24.5, 60.8], [24.51, 60.81]], True),
        (103, [[24.5, 60.8], [24.51, 60.81]], False),
        (100, [[60.8, 24.5], [60.81, 24.51]], False),
        (100, [[24.5, 60.8]], False),
    ],
)
def test_contours_require_regional_geometry_and_five_meter_interval(
    tmp_path, elevation, coordinates, valid
):
    path = tmp_path / "contours.geojson"
    path.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {"elevation": elevation},
                        "geometry": {"type": "LineString", "coordinates": coordinates},
                    }
                ],
            }
        )
    )
    if valid:
        assert validate_contours(path) == 1
    else:
        with pytest.raises(ValueError):
            validate_contours(path)
