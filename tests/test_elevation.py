"""Synthetic elevation filtering and profile regressions."""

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
