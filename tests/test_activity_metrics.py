"""Check M04 metrics against synthetic tracks with known geometry and time."""

from importlib import import_module

import pytest


@pytest.fixture
def measure(hass, enable_custom_integrations):
    metrics = import_module("custom_components.trackatlas.activity_metrics")
    gpx = import_module("custom_components.trackatlas.gpx")

    def from_samples(segments):
        return metrics.calculate_metrics(
            (gpx.Point(lat, lon, None, instant) for lat, lon, instant in segment)
            for segment in segments
        )

    return from_samples


def test_distance_sums_geodesics_without_connecting_segments(measure):
    metrics = measure(
        [
            [(0, 0, 0), (0, 1, None)],
            [(0, 80, 60_000_000), (0, 81, 65_000_000)],
        ]
    )
    # One equatorial degree is 2*pi*6378137/360 meters on WGS84.
    assert metrics.distance_m == pytest.approx(222638.9816, abs=0.01)
    assert metrics.recorded_start_us == 0
    assert metrics.recorded_end_us == 65_000_000
    # Elapsed time spans the segment gap even though distance does not.
    assert metrics.elapsed_us == 65_000_000


def test_distance_crosses_the_antimeridian_on_the_short_leg(measure):
    metrics = measure([[(0, 179.99, None), (0, -179.99, None)]])
    assert metrics.distance_m == pytest.approx(2226.3898, abs=0.01)
    assert metrics.elapsed_us is None


def test_nonconvergent_leg_does_not_report_a_partial_distance(measure):
    metrics = measure([[(0, 0, None), (0, 1, None), (0, -179, None)]])
    assert metrics.distance_m is None


@pytest.mark.parametrize(
    ("samples", "distance", "duration"),
    [
        ([(0, 0, 0)], None, None),
        ([(0, 0, 0), (0, 0, 0)], 0, 0),
        ([(0, 0, None), (0, 0, 5), (0, 0, 10)], 0, None),
        ([(0, 0, 0), (0, 0, 5), (0, 0, None)], 0, None),
        ([(0, 0, 0), (0, 0, 20), (0, 0, 10)], 0, None),
    ],
    ids=["one-point", "zero", "missing-start", "missing-end", "out-of-order"],
)
def test_unknown_duration_differs_from_zero(measure, samples, distance, duration):
    metrics = measure([samples])
    assert metrics.distance_m == distance
    assert metrics.elapsed_us == duration
