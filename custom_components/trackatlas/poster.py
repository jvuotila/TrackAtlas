"""Prepare one activity's source-derived data for a printable poster."""

from datetime import tzinfo
from itertools import pairwise
from sqlite3 import Connection
from typing import TypedDict

from .activity_metrics import calculate_metrics
from .elevation import ElevationResult, calculate_elevation
from .gpx import Point, parse_gpx, recorded_date
from .speed_analysis import analyze_speed, reliable_display_paths, speed_gradient_legs
from .storage import read_original_gpx

_MINIMUM_PAUSE_CANDIDATE_US = 15 * 60 * 1_000_000


class PosterActivity(TypedDict):
    """Transient poster data; coordinates are latitude and longitude."""

    start_us: int | None
    end_us: int | None
    start_date: str | None
    end_date: str | None
    start: tuple[float, float]
    end: tuple[float, float]
    paths: list[list[tuple[float, float]]]
    distance_m: float | None
    elapsed_us: int | None
    moving_average_kmh: float | None
    top_speed_kmh: float | None
    moving_time_s: float
    speed_legs: list[tuple[float, float, float, float, float, float]]
    pause_candidates: list[tuple[int, float, float, float, float]]
    elevation: ElevationResult | None


def poster_activity(
    connection: Connection, activity_id: str, zone: tzinfo
) -> PosterActivity | None:
    """Analyze the immutable GPX using the same metrics as activity details."""
    content = read_original_gpx(connection, activity_id)
    if content is None:
        return None
    gpx = parse_gpx(content, speed_analysis=True)
    segments = [segment for track in gpx.tracks for segment in track if segment]
    points: list[Point] = [point for segment in segments for point in segment]
    if not points:
        return None
    metrics = calculate_metrics(segments)
    speed = analyze_speed(segments)
    paths = reliable_display_paths(segments)
    display_edges = {
        (first.latitude, first.longitude, second.latitude, second.longitude)
        for path in paths
        for first, second in pairwise(path)
    }
    gradient = speed_gradient_legs(segments, speed.moving_average_mps)
    top_speed = speed.diagnostics["filtered_top_mps"]
    pause_candidates: list[tuple[int, float, float, float, float]] = []
    previous_timed_point: Point | None = None
    for point in points:
        if point.recorded_at_us is None:
            previous_timed_point = None
            continue
        previous_recorded_at_us = (
            previous_timed_point.recorded_at_us
            if previous_timed_point is not None
            else None
        )
        if previous_timed_point is not None and previous_recorded_at_us is not None:
            pause_us = point.recorded_at_us - previous_recorded_at_us
            if pause_us <= 0:
                previous_timed_point = None
                continue
            if pause_us >= _MINIMUM_PAUSE_CANDIDATE_US:
                pause_candidates.append(
                    (
                        pause_us,
                        previous_timed_point.latitude,
                        previous_timed_point.longitude,
                        point.latitude,
                        point.longitude,
                    )
                )
        previous_timed_point = point
    return {
        "start_us": metrics.recorded_start_us,
        "end_us": (metrics.recorded_end_us if metrics.elapsed_us is not None else None),
        "start_date": (
            recorded_date(metrics.recorded_start_us, zone)
            if metrics.recorded_start_us is not None
            else None
        ),
        "end_date": (
            recorded_date(metrics.recorded_end_us, zone)
            if metrics.recorded_end_us is not None
            else None
        ),
        "start": (points[0].latitude, points[0].longitude),
        "end": (points[-1].latitude, points[-1].longitude),
        "paths": [
            [(point.latitude, point.longitude) for point in path] for path in paths
        ],
        "distance_m": metrics.distance_m,
        "elapsed_us": metrics.elapsed_us,
        "moving_average_kmh": (
            speed.moving_average_mps * 3.6
            if speed.moving_average_mps is not None
            else None
        ),
        "moving_time_s": speed.moving_time_s,
        "top_speed_kmh": top_speed * 3.6 if top_speed is not None else None,
        "speed_legs": [leg for leg in gradient if leg[:4] in display_edges],
        "pause_candidates": pause_candidates,
        "elevation": calculate_elevation(segments),
    }
