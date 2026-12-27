"""Synthetic elevation filtering and profile regressions."""

import json
import sqlite3
from contextlib import closing
from importlib import import_module

import pytest


@pytest.fixture
def calculate_elevation(hass, enable_custom_integrations):
    return import_module("custom_components.trackatlas.elevation").calculate_elevation


def points(elevations):
    Point = import_module("custom_components.trackatlas.gpx").Point
    return [
        Point(0.0, index * 0.001, elevation, None)
        for index, elevation in enumerate(elevations)
    ]


def test_flat_route_has_zero_gain_and_loss(calculate_elevation):
    result = calculate_elevation([points([100, 100, 100, 100])])

    assert result is not None
    assert result["gain_m"] == 0
    assert result["loss_m"] == 0
    profile = result["profile"][0]
    assert profile[0] == (0.0, 100)
    assert profile[-1][0] == pytest.approx(result["distance_m"])
    assert all(height == 100 for _, height in profile)


@pytest.mark.parametrize(
    ("elevations", "expected_gain", "expected_loss"),
    [
        ([100, 104, 108, 112], 12, 0),
        ([112, 108, 104, 100], 0, 12),
    ],
)
def test_monotonic_routes_calculate_gain_and_loss(
    calculate_elevation, elevations, expected_gain, expected_loss
):
    result = calculate_elevation([points(elevations)])

    assert result is not None
    assert result["gain_m"] == expected_gain
    assert result["loss_m"] == expected_loss


def test_median_and_hysteresis_remove_spikes_and_small_noise(calculate_elevation):
    result = calculate_elevation([points([100, 101, 99, 500, 102, 100])])

    assert result is not None
    assert result["gain_m"] == 0
    assert result["loss_m"] == 0
    assert max(height for path in result["profile"] for _, height in path) == 102


def test_missing_elevations_split_profile_without_bridging(calculate_elevation):
    result = calculate_elevation([points([100, 104, 108, None, 108, 112, 116])])

    assert result is not None
    assert result["gain_m"] == 16
    assert result["loss_m"] == 0
    assert len(result["profile"]) == 2
    assert result["profile"][0][-1][0] < result["profile"][1][0][0]


@pytest.mark.parametrize(
    "elevations",
    [
        [None, None, None],
        [100, None, 110],
        [100],
    ],
)
def test_incomplete_or_single_point_elevation_is_unavailable(
    calculate_elevation, elevations
):
    assert calculate_elevation([points(elevations)]) is None


def test_separate_gpx_segments_do_not_create_artificial_elevation_loss(
    calculate_elevation,
):
    result = calculate_elevation([points([100, 105, 110]), points([20, 25, 30])])

    assert result is not None
    assert result["gain_m"] == 20
    assert result["loss_m"] == 0
    assert result["profile"][0][-1][0] == result["profile"][1][0][0]


def test_profile_coordinates_follow_samples_across_gaps_and_segments(
    calculate_elevation,
):
    first = points([100, 104, 108, None, 108, 112, 116])
    second = points([20, 25, 30])
    result = calculate_elevation([first, second])

    assert result is not None
    expected_runs = [first[:3], first[4:], second]
    for profile, coordinates, source in zip(
        result["profile"], result["coordinates"], expected_runs, strict=True
    ):
        assert len(profile) == len(coordinates)
        assert coordinates == [(point.latitude, point.longitude) for point in source]


def test_sampled_profile_coordinates_still_match_original_points(calculate_elevation):
    source = points([100 + index for index in range(1500)])
    result = calculate_elevation([source])

    assert result is not None
    profile, coordinates = result["profile"][0], result["coordinates"][0]
    assert len(profile) == len(coordinates) < len(source)
    assert coordinates[0] == (source[0].latitude, source[0].longitude)
    assert coordinates[-1] == (source[-1].latitude, source[-1].longitude)
    for (_, elevation), (_, longitude) in zip(profile, coordinates, strict=True):
        assert elevation == pytest.approx(100 + longitude / 0.001)


def test_point_order_fallback_keeps_sample_coordinates(
    calculate_elevation, monkeypatch
):
    module = import_module("custom_components.trackatlas.elevation")
    monkeypatch.setattr(module, "vincenty", lambda *_: None)
    source = points([100, 104, 108])
    result = calculate_elevation([source])

    assert result is not None
    assert result["distance_m"] is None
    assert [position for position, _ in result["profile"][0]] == [0, 1, 2]
    assert result["coordinates"][0] == [
        (point.latitude, point.longitude) for point in source
    ]


def test_old_elevation_cache_is_rebuilt_with_coordinates(
    hass, enable_custom_integrations
):
    query = import_module("custom_components.trackatlas.activity_query")
    elevation = import_module("custom_components.trackatlas.elevation")
    source = points([100, 104, 108, 112])
    old_result = elevation.calculate_elevation([source])
    assert old_result is not None
    del old_result["coordinates"]
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.execute(
            "CREATE TABLE activity_elevation_cache "
            "(activity_id TEXT PRIMARY KEY, algorithm_version INTEGER, result TEXT)"
        )
        connection.execute(
            "INSERT INTO activity_elevation_cache VALUES (?, ?, ?)",
            (
                "synthetic",
                elevation.ELEVATION_ALGORITHM_VERSION - 1,
                json.dumps(old_result),
            ),
        )
        result = query._activity_elevation(connection, "synthetic", [source])
        version, cached = connection.execute(
            "SELECT algorithm_version, result FROM activity_elevation_cache"
        ).fetchone()

    assert result is not None
    assert result["gain_m"] == old_result["gain_m"]
    assert result["loss_m"] == old_result["loss_m"]
    assert len(result["coordinates"][0]) == len(result["profile"][0])
    assert version == elevation.ELEVATION_ALGORITHM_VERSION
    assert json.loads(cached)["coordinates"]


def test_profile_timestamps_keep_recording_pauses(calculate_elevation):
    Point = import_module("custom_components.trackatlas.gpx").Point
    stamps = [0, 1_000_000, 70_000_000, 71_000_000]
    points = [
        Point(0.0, index * 0.001, 100, stamp) for index, stamp in enumerate(stamps)
    ]
    result = calculate_elevation([points])
    assert result is not None
    assert result["times"] == [
        [(0, 1), (1_000_000, 1), (70_000_000, 2), (71_000_000, 2)]
    ]
