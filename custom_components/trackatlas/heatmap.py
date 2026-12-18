"""Bounded distance sampling of the original normalized GPX segments."""

from collections.abc import Iterable, Iterator
from itertools import groupby
from math import asin, cos, isfinite, radians, sin, sqrt
from sqlite3 import Connection

HEAT_SPACING_M = 25
HEAT_SAMPLE_LIMIT = 40_000
HEAT_INPUT_LIMIT = 600_000
EARTH_RADIUS_M = 6_371_000

type Coordinate = tuple[float, float]
type Sample = tuple[float, float, float]


def _leg_m(start: Coordinate, end: Coordinate) -> float:
    lat1, lat2 = radians(start[0]), radians(end[0])
    delta_lon = radians(end[1] - start[1])
    half_angle = sin((lat2 - lat1) / 2) ** 2 + (
        cos(lat1) * cos(lat2) * sin(delta_lon / 2) ** 2
    )
    return 2 * EARTH_RADIUS_M * asin(min(1, sqrt(half_angle)))


def distance_samples(
    points: Iterable[Coordinate], spacing_m: float
) -> Iterator[Sample]:
    """Emit one sample per spacing interval and a weighted tail for one segment."""
    previous: Coordinate | None = None
    remainder = 0.0
    for point in points:
        if previous is None:
            previous = point
            continue
        length = _leg_m(previous, point)
        if length == 0:
            previous = point
            continue
        longitude_delta = (point[1] - previous[1] + 180) % 360 - 180
        offset = spacing_m - remainder
        while offset <= length:
            fraction = offset / length
            latitude = previous[0] + (point[0] - previous[0]) * fraction
            longitude = (previous[1] + longitude_delta * fraction + 180) % 360 - 180
            yield latitude, longitude, spacing_m
            offset += spacing_m
        remainder = length - (offset - spacing_m)
        previous = point
    if previous is not None and remainder > 0.001:
        yield *previous, remainder


def activity_heatmap(
    connection: Connection, activity_ids: list[str], known_distance_m: float
) -> dict[str, object]:
    """Sample ordered original points without bridging tracks or persisting results."""
    # Increase the common spacing when known distance would exhaust the budget.
    # An independent cap handles short segments, missing metrics and old vaults.
    spacing = float(HEAT_SPACING_M)
    if isfinite(known_distance_m):
        spacing = max(spacing, known_distance_m / HEAT_SAMPLE_LIMIT)
    samples: list[Sample] = []
    remaining = HEAT_INPUT_LIMIT
    truncated = False
    for activity_id in activity_ids:
        rows = connection.execute(
            """
            SELECT track_index, segment_index, latitude, longitude
            FROM activity_point WHERE activity_id = ?
            ORDER BY track_index, segment_index, point_index LIMIT ?
            """,
            (activity_id, remaining + 1),
        ).fetchall()
        if len(rows) > remaining:
            truncated = True
            rows = rows[:remaining]
        remaining -= len(rows)
        for _, segment in groupby(rows, key=lambda row: row[:2]):
            points = ((lat, lon) for _, _, lat, lon in segment)
            for lat, lon, weight in distance_samples(points, spacing):
                if len(samples) >= HEAT_SAMPLE_LIMIT:
                    return {
                        "heat": samples,
                        "spacing_m": spacing,
                        "truncated": True,
                    }
                samples.append((round(lat, 6), round(lon, 6), round(weight, 3)))
        if truncated:
            break
    return {"heat": samples, "spacing_m": spacing, "truncated": truncated}
