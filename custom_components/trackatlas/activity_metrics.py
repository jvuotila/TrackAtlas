"""Derive distance and elapsed duration from normalized GPX samples."""

from collections.abc import Iterable
from typing import NamedTuple

from homeassistant.util.location import vincenty

from .gpx import Point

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
