"""Prepare one activity's source-derived data for a printable poster."""

from datetime import tzinfo
from sqlite3 import Connection
from typing import TypedDict

from .activity_metrics import calculate_metrics
from .elevation import ElevationResult, calculate_elevation
from .gpx import Point, parse_gpx, recorded_date
from .speed_analysis import analyze_speed, reliable_display_paths
from .storage import read_original_gpx


class PosterActivity(TypedDict):
    """Transient poster data; coordinates are latitude and longitude."""

    start_us: int | None
    start_date: str | None
    end_date: str | None
    start: tuple[float, float]
    end: tuple[float, float]
    paths: list[list[tuple[float, float]]]
    distance_m: float | None
    moving_average_kmh: float | None
    moving_time_s: float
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
    return {
        "start_us": metrics.recorded_start_us,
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
            [(point.latitude, point.longitude) for point in path]
            for path in reliable_display_paths(segments)
        ],
        "distance_m": metrics.distance_m,
        "moving_average_kmh": (
            speed.moving_average_mps * 3.6
            if speed.moving_average_mps is not None
            else None
        ),
        "moving_time_s": speed.moving_time_s,
        "elevation": calculate_elevation(segments),
    }
