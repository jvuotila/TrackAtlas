"""Conservative, regional public-road reconciliation experiment.

Use a separate local metric approximation for each bounded region, not
a single projection for the entire country or a production routing graph.
"""

import math
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Any

# Public pilot rectangle covering Tervakoski, Riihimäki and nearby rural roads.
BOUNDS = (24.40, 60.68, 24.91, 60.87)
METRES_PER_DEGREE = 111_195
MAX_DISTANCE = 5.0
MIN_ALIGNMENT = math.cos(math.radians(25))
CHUNK_LENGTH = 10.0
CELL_SIZE = 50.0
MAX_SEGMENTS = 500_000

ROAD_TYPES = {
    "motorway",
    "motorway_link",
    "trunk",
    "trunk_link",
    "primary",
    "primary_link",
    "secondary",
    "secondary_link",
    "tertiary",
    "tertiary_link",
    "unclassified",
    "residential",
    "living_street",
    "service",
    "road",
    "track",
}
PAVED = {
    "paved",
    "asphalt",
    "concrete",
    "concrete:lanes",
    "concrete:plates",
    "paving_stones",
    "sett",
    "cobblestone",
}
UNPAVED = {
    "gravel",
    "fine_gravel",
    "unpaved",
    "compacted",
    "dirt",
    "earth",
    "ground",
    "sand",
    "grass",
    "mud",
    "pebblestone",
}


class RegionCapacityError(ValueError):
    """The region exceeds the bounded processing budget."""


Point = tuple[float, float]


@dataclass(frozen=True)
class Segment:
    feature: int
    start: Point
    end: Point

    @property
    def length(self) -> float:
        return math.dist(self.start, self.end)


@dataclass(frozen=True)
class LocalProjection:
    bounds: tuple[float, float, float, float] = BOUNDS

    @property
    def lon_scale(self) -> float:
        return METRES_PER_DEGREE * math.cos(
            math.radians((self.bounds[1] + self.bounds[3]) / 2)
        )

    def project(self, coordinate: list[float]) -> Point:
        lon, lat = coordinate[:2]
        if not (-180 <= lon <= 180 and -90 <= lat <= 90):
            raise ValueError("Expected finite WGS84 longitude/latitude")
        return (
            (lon - self.bounds[0]) * self.lon_scale,
            (lat - self.bounds[1]) * METRES_PER_DEGREE,
        )

    def geographic(self, point: Point) -> list[float]:
        return [
            point[0] / self.lon_scale + self.bounds[0],
            point[1] / METRES_PER_DEGREE + self.bounds[1],
        ]


def geographic(point: Point) -> list[float]:
    return LocalProjection().geographic(point)


def interpolate(start: Point, end: Point, fraction: float) -> Point:
    return tuple(a + (b - a) * fraction for a, b in zip(start, end))


def clip(
    segment: Segment, projection: LocalProjection, margin: float = 0
) -> Segment | None:
    """Clip to the region; east/north boundary lines belong to the next region."""
    east, north = projection.project(list(projection.bounds[2:]))
    lower, upper = 0.0, 1.0
    for start, end, maximum in zip(segment.start, segment.end, (east, north)):
        delta = end - start
        if delta == 0:
            if margin == 0 and abs(start - maximum) < 1e-8:
                return None
            if not -margin <= start <= maximum + margin:
                return None
            continue
        limits = sorted(((-margin - start) / delta, (maximum + margin - start) / delta))
        lower, upper = max(lower, limits[0]), min(upper, limits[1])
        if lower >= upper:
            return None
    clipped = Segment(
        segment.feature,
        interpolate(segment.start, segment.end, lower),
        interpolate(segment.start, segment.end, upper),
    )
    return clipped if clipped.length > 0 else None


def segments(
    features: list[dict], projection: LocalProjection, margin: float = 0
) -> list[Segment]:
    result = []
    for index, feature in enumerate(features):
        geometry = feature.get("geometry")
        if not geometry:
            continue
        kind = geometry["type"]
        lines = (
            [geometry["coordinates"]]
            if kind == "LineString"
            else geometry["coordinates"]
            if kind == "MultiLineString"
            else []
        )
        for line in lines:
            points = [projection.project(point) for point in line]
            for start, end in zip(points, points[1:]):
                clipped = clip(Segment(index, start, end), projection, margin)
                if clipped:
                    result.append(clipped)
                    if len(result) > MAX_SEGMENTS:
                        raise RegionCapacityError("Pilot segment limit exceeded")
    return result


class SegmentIndex:
    """Index short line pieces by fixed metric cells; no external dependency."""

    def __init__(self, items: list[Segment]):
        self.cells: dict[tuple[int, int], list[Segment]] = defaultdict(list)
        for original in items:
            count = max(1, math.ceil(original.length / CELL_SIZE))
            for number in range(count):
                self.add(
                    Segment(
                        original.feature,
                        interpolate(original.start, original.end, number / count),
                        interpolate(original.start, original.end, (number + 1) / count),
                    )
                )

    def add(self, item: Segment) -> None:
        for x in range(
            math.floor((min(item.start[0], item.end[0]) - MAX_DISTANCE) / CELL_SIZE),
            math.floor((max(item.start[0], item.end[0]) + MAX_DISTANCE) / CELL_SIZE)
            + 1,
        ):
            for y in range(
                math.floor(
                    (min(item.start[1], item.end[1]) - MAX_DISTANCE) / CELL_SIZE
                ),
                math.floor((max(item.start[1], item.end[1]) + MAX_DISTANCE) / CELL_SIZE)
                + 1,
            ):
                self.cells[x, y].append(item)

    def coverage(self, chunk: Segment) -> dict[int, list[tuple[float, float]]]:
        """Intervals along the chunk actually covered by each aligned feature."""
        items = set()
        for x in range(
            math.floor(min(chunk.start[0], chunk.end[0]) / CELL_SIZE),
            math.floor(max(chunk.start[0], chunk.end[0]) / CELL_SIZE) + 1,
        ):
            for y in range(
                math.floor(min(chunk.start[1], chunk.end[1]) / CELL_SIZE),
                math.floor(max(chunk.start[1], chunk.end[1]) / CELL_SIZE) + 1,
            ):
                items.update(self.cells.get((x, y), []))
        intervals = defaultdict(list)
        for item in items:
            dx = item.end[0] - item.start[0]
            dy = item.end[1] - item.start[1]
            length = item.length
            ux, uy = dx / length, dy / length
            cx = chunk.end[0] - chunk.start[0]
            cy = chunk.end[1] - chunk.start[1]
            alignment = abs(ux * cx + uy * cy) / chunk.length
            if alignment < MIN_ALIGNMENT:
                continue
            sx = chunk.start[0] - item.start[0]
            sy = chunk.start[1] - item.start[1]
            # Project the chunk onto the source's tangent and normal.
            # Intersect both linear constraints, avoiding endpoint extrapolation.
            constraints = (
                (sx * ux + sy * uy, cx * ux + cy * uy, 0, length),
                (-sx * uy + sy * ux, -cx * uy + cy * ux, -MAX_DISTANCE, MAX_DISTANCE),
            )
            lower, upper = 0.0, 1.0
            for value, slope, minimum, maximum in constraints:
                if abs(slope) < 1e-10:
                    if not minimum - 1e-8 <= value <= maximum + 1e-8:
                        upper = -1
                    continue
                limits = sorted(((minimum - value) / slope, (maximum - value) / slope))
                lower, upper = max(lower, limits[0]), min(upper, limits[1])
            if upper - lower > 1e-8:
                intervals[item.feature].append((lower, upper))
        return intervals

    def near(self, point: Point, direction: Segment) -> dict[int, Point]:
        """Only aligned projections inside recorded line coverage qualify."""
        cell = tuple(math.floor(value / CELL_SIZE) for value in point)
        candidates: dict[int, Point] = {}
        for item in self.cells.get(cell, []):
            dx, dy = item.end[0] - item.start[0], item.end[1] - item.start[1]
            ux, uy = (
                direction.end[0] - direction.start[0],
                direction.end[1] - direction.start[1],
            )
            length_squared = dx * dx + dy * dy
            alignment = abs(dx * ux + dy * uy) / (item.length * direction.length)
            if alignment < MIN_ALIGNMENT:
                continue
            fraction = (
                (point[0] - item.start[0]) * dx + (point[1] - item.start[1]) * dy
            ) / length_squared
            if not -1e-8 <= fraction <= 1 + 1e-8:
                continue
            projected = interpolate(item.start, item.end, fraction)
            if math.dist(point, projected) <= MAX_DISTANCE:
                previous = candidates.get(item.feature)
                if previous is None or math.dist(point, projected) < math.dist(
                    point, previous
                ):
                    candidates[item.feature] = projected
        return candidates


def match(
    chunk: Segment, source: SegmentIndex, roads: SegmentIndex
) -> tuple[str, int | None]:
    intervals = source.coverage(chunk)
    if not intervals:
        return "missing", None
    if len(intervals) != 1:
        return "ambiguous", None
    feature, portions = next(iter(intervals.items()))
    covered = 0.0
    for start, end in sorted(portions):
        if start > covered + 1e-7:
            return "partial", None
        covered = max(covered, end)
    if covered < 1 - 1e-7:
        return "partial", None
    candidates = [
        source.near(interpolate(chunk.start, chunk.end, fraction), chunk)
        for fraction in (0, 0.5, 1)
    ]
    for sample in candidates:
        # A nearby parallel OSM way may be the true source road. Conservatively
        # reject rather than assign the same observation to both carriageways.
        if feature not in sample:
            return "partial", None
        if set(roads.near(sample[feature], chunk)) - {chunk.feature}:
            return "ambiguous", None
    return "matched", feature


def osm_surface(value: Any) -> str:
    if isinstance(value, str):
        if value in PAVED:
            return "paved"
        if value in UNPAVED:
            return "unpaved"
    return "unknown"


def digiroad_surface(value: Any) -> str:
    # Current Digiroad snapshot codes, not the historical 10/20/40 scheme.
    # Code 99 indicates known paved, with unspecified material; mixed code 4
    # cannot reliably distinguish paved from unpaved materials.
    if type(value) is int:
        if value in {1, 2, 99}:
            return "paved"
        if value == 3:
            return "unpaved"
    return "unknown"


def reconcile(
    roads: list[dict],
    layers: dict[str, list[dict]],
    *,
    qa: bool = False,
    bounds: tuple[float, float, float, float] = BOUNDS,
    compact: bool = False,
) -> tuple[dict, list[dict]]:
    """Produce candidate fragments, or compact diagnostic geometry for all roads."""
    projection = LocalProjection(bounds)
    road_segments = segments(roads, projection)
    # Reciprocal checks can reach twice the matching distance beyond a seam.
    road_index = SegmentIndex(segments(roads, projection, 2 * MAX_DISTANCE))
    source_indexes = {
        name: SegmentIndex(segments(features, projection, MAX_DISTANCE))
        for name, features in layers.items()
    }
    coverage: Counter = Counter()
    by_class: dict[str, Counter] = defaultdict(Counter)
    matches: dict[str, Counter] = {name: Counter() for name in layers}
    output = []
    fragment_count = 0
    candidate_count = 0
    for road in road_segments:
        properties = roads[road.feature]["properties"]
        highway = properties.get("highway")
        if highway not in ROAD_TYPES:
            continue
        original = osm_surface(properties.get("surface"))
        count = max(1, math.ceil(road.length / CHUNK_LENGTH - 1e-8))
        for number in range(count):
            fragment_count += 1
            if fragment_count > MAX_SEGMENTS:
                raise RegionCapacityError("Pilot fragment limit exceeded")
            chunk = Segment(
                road.feature,
                interpolate(road.start, road.end, number / count),
                interpolate(road.start, road.end, (number + 1) / count),
            )
            length = chunk.length
            coverage["total"] += length
            coverage["osm_" + original] += length
            by_class[highway]["total"] += length
            by_class[highway]["osm_" + original] += length
            attributes = {}
            statuses = {}
            effective = original
            for name, index in source_indexes.items():
                status, feature_index = match(chunk, index, road_index)
                matches[name][status] += length
                if qa and name in {"surface", "width", "condition"}:
                    statuses[name] = status
                if feature_index is None:
                    continue
                feature = layers[name][feature_index]
                raw = feature["properties"]
                attributes[name] = {"id": feature.get("id"), "properties": raw}
                if name == "surface":
                    supplementary = digiroad_surface(raw.get("arvo"))
                    if original == "unknown":
                        effective = supplementary
                    elif supplementary != "unknown" and supplementary != original:
                        coverage["conflict"] += length
                        by_class[highway]["conflict"] += length
                        effective = "unknown"
            coverage["candidate_" + effective] += length
            by_class[highway]["candidate_" + effective] += length
            if attributes:
                candidate_count += 1
            if qa:
                # Flatten only the fields needed for visual QA, including rejected
                # fragments. Preserve the raw source files for further investigation.
                diagnostic = {
                    "osm_id": roads[road.feature].get("id"),
                    "name": properties.get("name"),
                    "highway": highway,
                    "tracktype": properties.get("tracktype"),
                    "osm_surface": properties.get("surface"),
                    "candidate_surface": effective,
                    "surface_change": (
                        "added"
                        if original == "unknown" and effective != "unknown"
                        else "conflict"
                        if original != "unknown" and effective == "unknown"
                        else "unchanged"
                    ),
                    **{f"{name}_status": status for name, status in statuses.items()},
                }
                for name, fields in {
                    "surface": ("arvo", "muokkauspv"),
                    "width": ("arvo", "muokkauspv"),
                    "condition": ("kunto_lk", "kunto_lk_nro"),
                }.items():
                    if name in attributes:
                        observation = attributes[name]
                        diagnostic[f"{name}_id"] = observation["id"]
                        diagnostic.update(
                            {
                                f"{name}_{field}": observation["properties"].get(field)
                                for field in fields
                            }
                        )
                diagnostic = {
                    key: value for key, value in diagnostic.items() if value is not None
                }
                coordinates = [
                    [round(value, 7) for value in projection.geographic(point)]
                    for point in (chunk.start, chunk.end)
                ]
                # Merge only adjoining pieces with identical observations and
                # status, never bridge a gap or extend an observation to a way.
                if (
                    output
                    and output[-1]["properties"] == diagnostic
                    and output[-1]["geometry"]["coordinates"][-1] == coordinates[0]
                ):
                    output[-1]["geometry"]["coordinates"].append(coordinates[1])
                else:
                    output.append(
                        {
                            "type": "Feature",
                            "geometry": {
                                "type": "LineString",
                                "coordinates": coordinates,
                            },
                            "properties": diagnostic,
                        }
                    )
            elif attributes:
                output.append(
                    {
                        "type": "Feature",
                        "geometry": {
                            "type": "LineString",
                            "coordinates": [
                                projection.geographic(chunk.start),
                                projection.geographic(chunk.end),
                            ],
                        },
                        "properties": {
                            "osm_id": roads[road.feature].get("id"),
                            "highway": highway,
                            "osm_surface": properties.get("surface"),
                            "osm_smoothness": properties.get("smoothness"),
                            "osm_tracktype": properties.get("tracktype"),
                            "candidate_surface": effective,
                            "supplemental": attributes,
                        },
                    }
                )

    if compact and not qa:
        merged = []
        for feature in output:
            coordinates = feature["geometry"]["coordinates"]
            if (
                merged
                and merged[-1]["properties"] == feature["properties"]
                and merged[-1]["geometry"]["coordinates"][-1] == coordinates[0]
            ):
                merged[-1]["geometry"]["coordinates"].append(coordinates[-1])
            else:
                merged.append(feature)
        output = merged

    def kilometres(items: Counter) -> dict:
        return {key: round(value / 1000, 3) for key, value in items.items()}

    return {
        "road_length_km": kilometres(coverage),
        "road_class_km": {
            name: kilometres(values) for name, values in by_class.items()
        },
        "source_matching_km": {
            name: kilometres(values) for name, values in matches.items()
        },
        "input_feature_counts": {
            name: len(features) for name, features in layers.items()
        },
        "output_fragments": candidate_count,
        **({"qa_features": len(output)} if qa else {}),
    }, output
