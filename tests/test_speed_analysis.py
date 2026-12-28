"""Synthetic coverage for domain-agnostic GPX speed analysis."""

from dataclasses import replace
from importlib import import_module
from math import degrees

import pytest


@pytest.fixture
def analysis(hass, enable_custom_integrations):
    return import_module("custom_components.trackatlas.speed_analysis")


def route(analysis, speeds, *, interval=1, start=0, longitude=0.0):
    """Place equatorial points at the given leg speeds in meters per second."""
    points = [analysis.Point(0.0, longitude, None, round(start * 1e6))]
    for index, speed in enumerate(speeds, start=1):
        longitude += degrees(speed * interval / 6_371_000)
        points.append(
            analysis.Point(
                0.0, longitude, None, round((start + index * interval) * 1e6)
            )
        )
    return points


@pytest.mark.parametrize("excursion", [1, 2])
def test_walking_rejects_a_short_teleport_and_preserves_the_surrounding_run(
    analysis, excursion
):
    points = route(analysis, [1.5] * 26)
    for index in range(12, 12 + excursion):
        points[index] = replace(points[index], latitude=0.005)
    result = analysis.analyze_speed([points])
    assert result.diagnostics["raw_max_mps"] > 500
    assert result.diagnostics["filtered_top_mps"] == pytest.approx(1.5)
    assert result.diagnostics["p99_mps"] == pytest.approx(1.5)
    assert result.diagnostics["dropped_spike_count"] == 1
    assert result.diagnostics["segment_count"] == 1
    assert not result.diagnostics["multi_regime"]


@pytest.mark.parametrize("speed", [44.0, 250.0])
def test_sustained_motorway_and_flight_speeds_have_no_sport_specific_cap(
    analysis, speed
):
    points = [
        replace(point, elevation_m=20_000 * (index % 2), hdop=7, sat=3, fix="2d")
        for index, point in enumerate(route(analysis, [speed] * 20, interval=4))
    ]
    result = analysis.analyze_speed([points])
    assert result.diagnostics["raw_max_mps"] == pytest.approx(speed)
    assert result.diagnostics["filtered_top_mps"] == pytest.approx(speed)
    assert result.diagnostics["dropped_spike_count"] == 0


def test_genuine_short_sprint_is_preserved_and_window_remains_configurable(analysis):
    points = route(analysis, [2.0] * 12 + [4, 7, 10, 12, 10, 7, 4] + [2.0] * 12)
    result = analysis.analyze_speed([points])
    assert result.diagnostics["raw_max_mps"] == pytest.approx(12)
    assert result.diagnostics["filtered_top_mps"] == pytest.approx(32 / 3)
    assert result.diagnostics["dropped_spike_count"] == 0
    smoothed = analysis.analyze_speed([points], analysis.SpeedConfig(window_s=9))
    assert smoothed.diagnostics["filtered_top_mps"] < 8
    sparse = analysis.analyze_speed([route(analysis, [10.0, 20.0, 10.0], interval=4)])
    assert sparse.diagnostics["filtered_top_mps"] == pytest.approx(15)


def test_isolated_speed_spike_is_filtered_without_inventing_a_bridge(analysis):
    points = route(analysis, [10.0] * 12 + [35.0] + [10.0] * 12)
    result = analysis.analyze_speed([points])
    assert result.diagnostics["raw_max_mps"] == pytest.approx(35)
    assert result.diagnostics["filtered_top_mps"] == pytest.approx(10)
    assert result.diagnostics["dropped_spike_count"] == 1
    assert result.diagnostics["segment_count"] == 2


def test_invalid_intervals_and_gaps_split_runs_and_warn_for_sustained_regime_changes(
    analysis,
):
    walk = route(analysis, [1.5] * 24 + [0.0] * 12)
    drive = route(analysis, [30.0] * 24, start=140, longitude=0.1)
    reversed_time = route(analysis, [2.0] * 8, start=120, longitude=0.2)
    flight = route(analysis, [230.0] * 24, start=260, longitude=0.3)
    missing = replace(drive[-1], longitude=3.0, recorded_at_us=None)
    result = analysis.analyze_speed(
        [walk + drive + reversed_time + [missing] + flight],
        analysis.SpeedConfig(max_gap_s=30),
    )
    assert result.diagnostics["filtered_top_mps"] == pytest.approx(230)
    assert result.diagnostics["segment_count"] == 4
    assert result.diagnostics["dropped_spike_count"] == 0
    assert result.diagnostics["multi_regime"]
    assert result.moving_average_mps == pytest.approx(
        (1.5 * 24 + 30 * 24 + 2 * 8 + 230 * 24) / 80
    )


def test_gpx_quality_is_optional_and_invalid_timestamps_split_the_analysis(analysis):
    content = b"""<gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1">
      <trk><trkseg>
        <trkpt lat="0" lon="0"><time>2020-01-01T00:00:00Z</time></trkpt>
        <trkpt lat="0" lon="0.0001"><time>2020-01-01T00:00:01Z</time>
          <hdop>4.5</hdop><pdop>not numeric</pdop><sat>3</sat><fix>2d</fix>
          <speed>9000000</speed></trkpt>
        <trkpt lat="0" lon="8"><time>invalid</time></trkpt>
        <trkpt lat="0" lon="0.0002"><time>2020-01-01T00:00:03Z</time></trkpt>
        <trkpt lat="0" lon="0.0003"><time>2020-01-01T00:00:04Z</time></trkpt>
      </trkseg></trk></gpx>"""
    gpx = import_module("custom_components.trackatlas.gpx")
    with pytest.raises(gpx.GPXError):
        gpx.parse_gpx(content)
    point = gpx.parse_gpx(content, speed_analysis=True).tracks[0][0][1]
    assert (point.hdop, point.pdop, point.sat, point.fix) == (4.5, None, 3, "2d")
    result = analysis.analyze_gpx_speed(content)
    assert result.diagnostics["segment_count"] == 2
    assert result.diagnostics["filtered_top_mps"] == pytest.approx(11.1195, rel=1e-5)


def test_extreme_jumps_are_reported_but_excluded_from_the_peak(analysis):
    points = route(analysis, [10.0] * 5 + [15_000.0] + [10.0] * 5)
    result = analysis.analyze_speed([points])
    assert result.diagnostics["raw_max_mps"] == pytest.approx(15_000)
    assert result.diagnostics["filtered_top_mps"] == pytest.approx(10)
    assert result.diagnostics["dropped_spike_count"] == 1


def test_stationary_and_missing_gpx_have_distinct_unknown_results(analysis):
    stopped = analysis.analyze_speed([route(analysis, [0.0] * 4)])
    assert stopped.diagnostics["filtered_top_mps"] == 0
    assert stopped.moving_average_mps is None
    assert stopped.moving_time_s == 0
    untimed = analysis.analyze_speed(
        [[replace(point, recorded_at_us=None) for point in route(analysis, [15.0])]]
    )
    assert untimed.diagnostics["raw_max_mps"] is None
    assert untimed.diagnostics["p99_mps"] is None
    assert untimed.diagnostics["segment_count"] == 0


def test_moving_time_excludes_stationary_and_invalid_intervals(analysis):
    moving = route(analysis, [2.0] * 8 + [0.0] * 4, interval=2)
    untimed = [
        replace(point, recorded_at_us=None) for point in route(analysis, [4.0] * 4)
    ]
    result = analysis.analyze_speed([moving, untimed])
    assert result.moving_average_mps == pytest.approx(2.0)
    assert result.moving_time_s == pytest.approx(16.0)


def test_speed_gradient_uses_the_moving_average_and_omits_invalid_legs(analysis):
    points = route(analysis, [10.0] * 8)
    average = analysis.analyze_speed([points]).moving_average_mps
    legs = analysis.speed_gradient_legs([points], average)

    assert average == pytest.approx(10.0)
    assert len(legs) == 8
    assert all(leg[4] == pytest.approx(1.0) for leg in legs)

    stopped = analysis.analyze_speed([route(analysis, [0.0] * 4)])
    assert (
        analysis.speed_gradient_legs(
            [route(analysis, [0.0] * 4)], stopped.moving_average_mps
        )
        == []
    )

    untimed = [[replace(point, recorded_at_us=None) for point in points]]
    assert analysis.speed_gradient_legs(untimed, average) == []

    non_increasing = list(points)
    non_increasing[4] = replace(
        non_increasing[4], recorded_at_us=non_increasing[3].recorded_at_us
    )
    invalid_time_legs = analysis.speed_gradient_legs([non_increasing], average)
    assert len(invalid_time_legs) < len(points) - 1


def test_speed_chart_keeps_stops_and_does_not_bridge_invalid_recording_gaps(analysis):
    first = route(analysis, [10.0] * 8 + [0.0] * 4)
    second = route(analysis, [10.0] * 8, start=120, longitude=first[-1].longitude)
    points = first + second
    average = analysis.analyze_speed([points]).moving_average_mps

    gradient, profile = analysis.speed_visualizations(
        [points], average, analysis.SpeedConfig(), include_profile=True
    )

    assert profile is not None
    assert profile["duration_s"] == 128
    assert profile["chart_intervals_us"] == [
        (0, 12_000_000),
        (120_000_000, 128_000_000),
    ]
    first_run, second_run = profile["paths"]
    assert first_run[-1] == (12, 0)
    assert second_run[0] == pytest.approx((120, 36))
    assert profile["coordinates"][1][0] == (second[0].latitude, second[0].longitude)
    assert len(gradient) == 16


def test_chart_clock_removes_sustained_stops_without_changing_speed_analysis(analysis):
    points = route(analysis, [10.0] * 10 + [0.0] * 35 + [10.0] * 10)
    speed = analysis.analyze_speed([points])
    gradient, profile = analysis.speed_visualizations(
        [points], speed.moving_average_mps, analysis.SpeedConfig(), include_profile=True
    )

    assert profile is not None
    assert profile["chart_intervals_us"] == [(0, 10_000_000), (45_000_000, 55_000_000)]
    assert profile["duration_s"] == 55
    assert len(gradient) == 20
    assert speed.diagnostics["filtered_top_mps"] == pytest.approx(10)
    assert speed.moving_time_s == 20


def test_speed_gradient_does_not_color_rejected_gps_spikes(analysis):
    points = route(analysis, [10.0] * 12 + [35.0] + [10.0] * 12)
    average = analysis.analyze_speed([points]).moving_average_mps
    legs = analysis.speed_gradient_legs([points], average)

    assert legs
    assert all(leg[5] == pytest.approx(36.0) for leg in legs)


def test_display_geometry_splits_an_isolated_long_distance_and_time_gap(analysis):
    points = [analysis.Point(0.0, 0.0, None, 0)]
    longitude = 0.0
    for index in range(8):
        longitude += degrees(30.0 / 6_371_000)
        points.append(analysis.Point(0.0, longitude, None, (index + 1) * 1_000_000))

    longitude += degrees(20_000 / 6_371_000)
    points.append(analysis.Point(0.0, longitude, None, 608_000_000))
    for index in range(8):
        longitude += degrees(30.0 / 6_371_000)
        points.append(analysis.Point(0.0, longitude, None, (index + 609) * 1_000_000))

    paths = analysis.reliable_display_paths([points])

    assert len(paths) == 2
    assert paths[0][-1] is points[8]
    assert paths[1][0] is points[9]
    assert (
        analysis.leg_m(
            (paths[0][-1].latitude, paths[0][-1].longitude),
            (paths[1][0].latitude, paths[1][0].longitude),
        )
        > 19_000
    )


@pytest.mark.parametrize(
    ("distance", "seconds"),
    [(999.0, 61.0), (1_000.0, 60.0), (1_000.0, 61.0), (1_001.0, 60.0)],
)
def test_short_or_boundary_display_legs_skip_unneeded_medians(
    analysis, monkeypatch, distance, seconds
):
    point = analysis.Point(0.0, 0.0, None, 0)
    normal = analysis._Leg(point, point, 10.0, 1.0, 10.0, False)
    candidate = analysis._Leg(point, point, distance, seconds, 1.0, False)

    def unexpected_median(_):
        pytest.fail("A leg outside the relative-gap thresholds needs no median")

    monkeypatch.setattr(analysis, "median", unexpected_median)
    assert not analysis._is_display_gap_leg([normal, candidate, normal], 1)


def test_display_gap_thresholds_preserve_relative_absolute_and_cluster_rules(analysis):
    point = analysis.Point(0.0, 0.0, None, 0)

    def leg(distance, seconds):
        return analysis._Leg(point, point, distance, seconds, 1.0, False)

    normal = leg(10, 1)
    assert analysis._is_display_gap_leg([normal, leg(1_001, 61), normal], 1)
    assert analysis._is_display_gap_leg([leg(10_000, 60)], 0)
    assert analysis._is_display_gap_leg(
        [leg(1_000, 60), leg(2_000, 120), leg(4_000, 240)], 0
    )
    assert not analysis._is_display_gap_leg([leg(1_000, 60)] * 3, 0)


def test_display_geometry_keeps_consistently_sparse_and_untimed_tracks(analysis):
    sparse = route(analysis, [10.0] * 8, interval=600)
    untimed = [
        replace(point, recorded_at_us=None) for point in route(analysis, [10.0] * 8)
    ]

    assert analysis.reliable_display_paths([sparse]) == [sparse]
    assert analysis.reliable_display_paths([untimed]) == [untimed]


def test_display_geometry_splits_multiple_unstable_long_leg_clusters(analysis):
    points = [analysis.Point(0.0, 0.0, None, 0)]
    longitude = 0.0
    recorded_us = 0
    for _ in range(8):
        longitude += 0.00027
        recorded_us += 1_000_000
        points.append(analysis.Point(0.0, longitude, None, recorded_us))

    for distance_delta, interval_s in (
        (0.067, 370),
        (0.027, 208),
        (0.027, 149),
        (0.011, 67),
    ):
        longitude += distance_delta
        recorded_us += interval_s * 1_000_000
        points.append(analysis.Point(0.0, longitude, None, recorded_us))

    for _ in range(8):
        longitude += 0.00027
        recorded_us += 1_000_000
        points.append(analysis.Point(0.0, longitude, None, recorded_us))

    paths = analysis.reliable_display_paths([points])

    assert len(paths) >= 2
    first = paths[0]
    last = paths[-1]
    assert first[-1] is points[8]
    assert last[0] is points[12]


def test_display_geometry_splits_non_increasing_timestamps_and_speed_spikes(
    analysis,
):
    timed = route(analysis, [10.0] * 12 + [35.0] + [10.0] * 12)
    timed[15] = replace(timed[15], recorded_at_us=timed[14].recorded_at_us)

    paths = analysis.reliable_display_paths([timed])

    assert len(paths) >= 3
    assert all(
        first.recorded_at_us < second.recorded_at_us
        for path in paths
        for first, second in zip(path, path[1:])
    )


def test_fast_interval_after_signal_gap_needs_neighboring_evidence(analysis):
    opening = route(analysis, [65.0], interval=38)
    steady = route(analysis, [26.0] * 24, start=38, longitude=opening[-1].longitude)
    result = analysis.analyze_speed([opening + steady[1:]])
    assert result.diagnostics["raw_max_mps"] == pytest.approx(65)
    assert result.diagnostics["filtered_top_mps"] == pytest.approx(26)
    assert result.diagnostics["dropped_spike_count"] == 1


def test_erratic_burst_does_not_overrule_a_supported_peak(analysis):
    points = route(
        analysis,
        [15.0] * 12 + [48, 23, 52, 24, 46, 21] + [15.0] * 12 + [34.0] * 8,
    )
    result = analysis.analyze_speed([points])
    assert result.diagnostics["raw_max_mps"] == pytest.approx(52)
    assert result.diagnostics["filtered_top_mps"] == pytest.approx(34)


def test_sparse_high_speed_segment_survives_alongside_dense_samples(analysis):
    dense = route(analysis, [1.5] * 30)
    sparse = route(analysis, [235] * 10, interval=6, start=90)
    result = analysis.analyze_speed([dense, sparse])
    assert result.diagnostics["filtered_top_mps"] == pytest.approx(235)


def test_similar_speeds_inside_noisy_region_do_not_set_peak(analysis):
    noisy = [16, 51, 11, 48, 23, 55] * 2 + [46, 49, 47] + [10, 52, 18, 54] * 3
    points = route(analysis, [25.0] * 20 + noisy + [29.0] * 25)
    result = analysis.analyze_speed([points])
    assert result.diagnostics["raw_max_mps"] == pytest.approx(55)
    assert result.diagnostics["filtered_top_mps"] == pytest.approx(29)
