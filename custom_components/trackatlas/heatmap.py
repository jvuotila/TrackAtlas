"""Bounded distance sampling of the original normalized GPX segments."""

from collections.abc import Callable, Iterable, Iterator
from itertools import chain, groupby
from math import asin, cos, isfinite, radians, sin, sqrt
from sqlite3 import Connection

HEAT_SPACING_M = 25
HEAT_SAMPLE_LIMIT = 40_000
HEAT_INPUT_LIMIT = 600_000
EARTH_RADIUS_M = 6_371_000

type Coordinate = tuple[float, float]
type Sample = tuple[float, float, float]


def leg_m(start: Coordinate, end: Coordinate) -> float:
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
        length = leg_m(previous, point)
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
    connection: Connection,
    activity_ids: list[str],
    known_distance_m: float,
    road_matches: Callable[[str], dict[tuple[int, int], list[list[Coordinate]]]]
    | None = None,
) -> dict[str, object]:
    """Return bounded resampled segments grouped by activity for line rendering."""
    # Increase the common spacing when known distance would exhaust the budget.
    # An independent cap handles short segments, missing metrics and old vaults.
    spacing = float(HEAT_SPACING_M)
    if isfinite(known_distance_m):
        spacing = max(spacing, known_distance_m / HEAT_SAMPLE_LIMIT)
    activities: list[list[list[Coordinate]]] = []
    vertex_count = 0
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
        segments: list[list[Coordinate]] = []
        matched = road_matches(activity_id) if road_matches else {}
        for paths in matched.values():
            for path in paths:
                available = HEAT_SAMPLE_LIMIT - vertex_count
                if len(path) > available:
                    truncated = True
                    path = path[:available]
                if len(path) > 1:
                    segments.append(path)
                    vertex_count += len(path)
        # Exact shared road geometry keeps repeated trips on the same road aligned.
        for key, segment in groupby(rows, key=lambda row: row[:2]):
            if key in matched:
                continue
            points = ((lat, lon) for _, _, lat, lon in segment)
            start = next(points)
            vertices = [(round(start[0], 6), round(start[1], 6))]
            for lat, lon, _ in distance_samples(chain((start,), points), spacing):
                # Include the starting vertex in the shared geometry budget.
                if vertex_count + len(vertices) >= HEAT_SAMPLE_LIMIT:
                    if len(vertices) > 1:
                        segments.append(vertices)
                    if segments:
                        activities.append(segments)
                    return {
                        "heat": activities,
                        "spacing_m": spacing,
                        "truncated": True,
                    }
                vertices.append((round(lat, 6), round(lon, 6)))
            if len(vertices) > 1:
                segments.append(vertices)
                vertex_count += len(vertices)
        if segments:
            activities.append(segments)
        if truncated:
            break
    return {"heat": activities, "spacing_m": spacing, "truncated": truncated}
