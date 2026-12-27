"""Derive reliable elevation totals and a bounded profile from GPX samples."""

from collections.abc import Iterable
from math import ceil, isfinite
from statistics import median
from typing import TypedDict

from homeassistant.util.location import vincenty

from .gpx import Point

ELEVATION_ALGORITHM_VERSION = 3

_MIN_COVERAGE = 0.8
_MIN_ELEVATION_POINTS = 3
_MIN_ELEVATION_M = -12_000.0
_MAX_ELEVATION_M = 12_000.0
_NOISE_THRESHOLD_M = 3.0
_MAX_PROFILE_POINTS = 700
_MAX_PROFILE_PATHS = 250
_MAX_TIMING_GAP_US = 60_000_000

type ElevationProfilePoint = tuple[float, float]
type ElevationProfilePath = list[ElevationProfilePoint]
type ProfileTime = tuple[int, int] | None
type _ProfileSource = tuple[float, int, float, float, float, ProfileTime]


class ElevationResult(TypedDict):
    """Elevation totals in meters and profile x-values in meters or point order."""

    gain_m: float
    loss_m: float
    distance_m: float | None
    profile: list[ElevationProfilePath]
    coordinates: list[list[tuple[float, float]]]
    times: list[list[ProfileTime]]


def _valid_elevation(value: float | None) -> float | None:
    if value is None or not isfinite(value):
        return None
    if not _MIN_ELEVATION_M <= value <= _MAX_ELEVATION_M:
        return None
    return value


def _smooth_elevations(values: list[float]) -> list[float]:
    """Remove isolated spikes with a three-sample median, preserving endpoints."""
    return [
        median(
            (
                values[max(0, index - 1)],
                value,
                values[min(len(values) - 1, index + 1)],
            )
        )
        for index, value in enumerate(values)
    ]


def _elevation_totals(values: list[float]) -> tuple[float, float]:
    """Accumulate direction changes only after a three-meter hysteresis."""
    if len(values) < 2:
        return 0.0, 0.0

    gain = loss = 0.0
    anchor = extreme = values[0]
    direction = 0
    for value in values[1:]:
        if direction == 0:
            if value - anchor >= _NOISE_THRESHOLD_M:
                direction = 1
                extreme = value
            elif value - anchor <= -_NOISE_THRESHOLD_M:
                direction = -1
                extreme = value
        elif direction > 0:
            if value > extreme:
                extreme = value
            elif extreme - value >= _NOISE_THRESHOLD_M:
                gain += extreme - anchor
                anchor = extreme
                extreme = value
                direction = -1
        elif value < extreme:
            extreme = value
        elif value - extreme >= _NOISE_THRESHOLD_M:
            loss += anchor - extreme
            anchor = extreme
            extreme = value
            direction = 1

    if direction > 0:
        gain += extreme - anchor
    elif direction < 0:
        loss += anchor - extreme
    return gain, loss


def calculate_elevation(
    segments: Iterable[Iterable[Point]],
) -> ElevationResult | None:
    """Calculate elevation only when the recording has sufficiently complete data."""
    source_segments = [list(segment) for segment in segments]
    point_count = sum(len(segment) for segment in source_segments)
    if point_count == 0:
        return None

    valid_count = sum(
        _valid_elevation(point.elevation_m) is not None
        for segment in source_segments
        for point in segment
    )
    if valid_count < _MIN_ELEVATION_POINTS or valid_count / point_count < _MIN_COVERAGE:
        return None

    distance_m = 0.0
    distance_known = True
    point_order = 0
    profile_runs: list[list[_ProfileSource]] = []
    timing_run = 0
    for segment in source_segments:
        run: list[_ProfileSource] = []
        previous: Point | None = None
        for point in segment:
            if previous is not None and distance_known:
                leg_km = vincenty(
                    (previous.latitude, previous.longitude),
                    (point.latitude, point.longitude),
                )
                if leg_km is None:
                    distance_known = False
                else:
                    distance_m += leg_km * 1000

            instant = point.recorded_at_us
            prior_instant = previous.recorded_at_us if previous is not None else None
            if (
                instant is None
                or prior_instant is None
                or not (0 < instant - prior_instant <= _MAX_TIMING_GAP_US)
            ):
                timing_run += 1
            timing = (instant, timing_run) if instant is not None else None
            elevation = _valid_elevation(point.elevation_m)
            if elevation is None:
                if len(run) > 1:
                    profile_runs.append(run)
                run = []
            else:
                run.append(
                    (
                        distance_m,
                        point_order,
                        elevation,
                        point.latitude,
                        point.longitude,
                        timing,
                    )
                )
            point_order += 1
            previous = point
        if len(run) > 1:
            profile_runs.append(run)

    if not profile_runs or len(profile_runs) > _MAX_PROFILE_PATHS:
        return None

    usable_points = sum(len(run) for run in profile_runs)
    if usable_points < _MIN_ELEVATION_POINTS:
        return None

    gain_m = loss_m = 0.0
    smoothed_runs: list[list[tuple[float, float, float, float, ProfileTime]]] = []
    for run in profile_runs:
        elevations = _smooth_elevations([point[2] for point in run])
        run_gain, run_loss = _elevation_totals(elevations)
        gain_m += run_gain
        loss_m += run_loss
        smoothed_runs.append(
            [
                (
                    distance if distance_known else float(order),
                    elevation,
                    lat,
                    lon,
                    timing,
                )
                for (distance, order, _, lat, lon, timing), elevation in zip(
                    run, elevations, strict=True
                )
            ]
        )

    stride = max(1, ceil(usable_points / _MAX_PROFILE_POINTS))
    profile: list[ElevationProfilePath] = []
    coordinates: list[list[tuple[float, float]]] = []
    times: list[list[ProfileTime]] = []
    for smoothed_run in smoothed_runs:
        sampled = smoothed_run[::stride]
        if sampled[-1] != smoothed_run[-1]:
            sampled.append(smoothed_run[-1])
        profile.append([(position, height) for position, height, _, _, _ in sampled])
        coordinates.append([(lat, lon) for _, _, lat, lon, _ in sampled])
        times.append([timing for _, _, _, _, timing in sampled])

    return {
        "gain_m": gain_m,
        "loss_m": loss_m,
        "distance_m": distance_m if distance_known else None,
        "profile": profile,
        "coordinates": coordinates,
        "times": times,
    }
