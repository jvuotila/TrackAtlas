"""Derive distance and elapsed duration from normalized GPX samples."""

from collections.abc import Iterable
from datetime import tzinfo
from typing import NamedTuple, TypedDict

from homeassistant.util.location import vincenty

from .gpx import Point, parse_gpx, recorded_date

ALGORITHM_VERSION = 1


class ActivityMetrics(NamedTuple):
    """Values stored in meters and integer UTC microseconds."""

    recorded_start_us: int | None
    recorded_end_us: int | None
    distance_m: float | None
    elapsed_us: int | None


def calculate_metrics(segments: Iterable[Iterable[Point]]) -> ActivityMetrics:
    """Sum geodesic legs inside segments and use recorded endpoints for elapsed time."""
    start = end = last_timestamp = None
    forward = True
    point_count = 0
    distance = None
    recoverable_distance = True

    for segment in segments:
        previous: Point | None = None
        for point in segment:
            end = point.recorded_at_us
            if point_count == 0:
                start = end
            point_count += 1
            if end is not None:
                if last_timestamp is not None and end < last_timestamp:
                    forward = False
                last_timestamp = end

            if previous is not None and recoverable_distance:
                # The HA distance wrapper caches coordinates. Use its uncached
                # WGS84 calculation so samples do not outlive the vault operation.
                leg_km = vincenty(
                    (previous.latitude, previous.longitude),
                    (point.latitude, point.longitude),
                )
                if leg_km is None:
                    # An unmeasurable leg must not silently shorten the route.
                    recoverable_distance = False
                    distance = None
                else:
                    distance = (distance or 0.0) + leg_km * 1000
            previous = point

    elapsed = None
    if point_count >= 2 and forward and start is not None and end is not None:
        elapsed = end - start
    return ActivityMetrics(start, end, distance, elapsed)


class GPXPreview(TypedDict):
    """Short-lived summary of a GPX file that has not been imported."""

    name: str | None
    tracks: int
    segments: int
    points: int
    distance_m: float | None
    elapsed_us: int | None
    gpx_year: str | None


def preview_gpx(content: bytes, zone: tzinfo) -> GPXPreview:
    """Parse and summarize a selected file without opening a database."""
    gpx = parse_gpx(content)
    segments = [segment for track in gpx.tracks for segment in track]
    metrics = calculate_metrics(segments)
    return {
        "name": gpx.name[:255] if gpx.name is not None else None,
        "tracks": len(gpx.tracks),
        "segments": len(segments),
        "points": sum(len(segment) for segment in segments),
        "distance_m": metrics.distance_m,
        "elapsed_us": metrics.elapsed_us,
        "gpx_year": (
            recorded_date(metrics.recorded_start_us, zone)[:4]
            if metrics.recorded_start_us is not None
            else None
        ),
    }
