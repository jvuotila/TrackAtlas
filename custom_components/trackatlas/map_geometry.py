"""Shape-preserving display geometry; original samples and metrics stay intact."""

from heapq import heappop, heappush
from math import cos, radians, sin

from .heatmap import EARTH_RADIUS_M, Coordinate


def simplify_paths(
    paths: list[list[Coordinate]], tolerance_m: float, point_limit: int
) -> tuple[list[list[Coordinate]], bool]:
    """Split the largest Douglas–Peucker errors first within a vertex budget.

    Earth-centered meters avoid longitude seams and polar singularities. The
    error includes Earth curvature, so long straight-looking geographic spans
    may retain extra vertices. Tolerance is a ground-space rendering target,
    not a topology guarantee or a promise to correct recorded GPS errors.
    """
    selected: list[set[int]] = []
    coordinates: list[list[tuple[float, float, float]]] = []
    retained: list[list[Coordinate]] = []
    count = 0
    limited = False
    for path in paths:
        if not path:
            continue
        endpoints = {0, len(path) - 1}
        if count + len(endpoints) > point_limit:
            limited = True
            continue
        retained.append(path)
        selected.append(endpoints)
        count += len(endpoints)
        projected = []
        for latitude, longitude in path:
            latitude, longitude = radians(latitude), radians(longitude)
            radius = EARTH_RADIUS_M * cos(latitude)
            projected.append(
                (
                    radius * cos(longitude),
                    radius * sin(longitude),
                    EARTH_RADIUS_M * sin(latitude),
                )
            )
        coordinates.append(projected)

    # Adversarial sawtooth recordings can make ordinary recursive DP quadratic.
    # Bound distance evaluations as well as output size and report degraded LOD.
    remaining_work = 32 * sum(map(len, retained))
    candidates: list[tuple[float, int, int, int, int]] = []
    tolerance_squared = tolerance_m * tolerance_m

    def candidate(path_index: int, start: int, end: int) -> None:
        nonlocal remaining_work, limited
        if end - start <= 1:
            return
        evaluations = end - start - 1
        if evaluations > remaining_work:
            limited = True
            return
        remaining_work -= evaluations
        points = coordinates[path_index]
        start_x, start_y, start_z = points[start]
        end_x, end_y, end_z = points[end]
        dx, dy, dz = end_x - start_x, end_y - start_y, end_z - start_z
        length_squared = dx * dx + dy * dy + dz * dz
        largest_error = tolerance_squared
        furthest = -1
        midpoint = (start + end) / 2
        for index in range(start + 1, end):
            x, y, z = points[index]
            x, y, z = x - start_x, y - start_y, z - start_z
            fraction = (
                max(0.0, min(1.0, (x * dx + y * dy + z * dz) / length_squared))
                if length_squared
                else 0.0
            )
            x, y, z = x - fraction * dx, y - fraction * dy, z - fraction * dz
            error = x * x + y * y + z * z
            if error > largest_error or (
                error == largest_error
                and furthest >= 0
                and abs(index - midpoint) < abs(furthest - midpoint)
            ):
                largest_error, furthest = error, index
        if furthest >= 0:
            heappush(candidates, (-largest_error, path_index, start, end, furthest))

    for path_index, path in enumerate(retained):
        candidate(path_index, 0, len(path) - 1)
    while candidates and count < point_limit:
        _, path_index, start, end, furthest = heappop(candidates)
        selected[path_index].add(furthest)
        count += 1
        candidate(path_index, start, furthest)
        candidate(path_index, furthest, end)
    limited |= bool(candidates)
    return [
        [path[index] for index in sorted(indices)]
        for path, indices in zip(retained, selected, strict=True)
    ], limited
