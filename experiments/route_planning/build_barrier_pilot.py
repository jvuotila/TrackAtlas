"""Build a bounded, local-only regional barrier association candidate.

The inputs are explicit public exports, never private activity history. A
nearby pair is an association candidate for display, not a confirmed identity
or an access restriction. Do not distribute the combined candidate database.
"""

import argparse
import hashlib
import json
import math
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any

from experiments.route_planning.road_enrichment import BOUNDS, LocalProjection

MATCH_METRES = 5.0
MAX_INPUT_BYTES = 64 * 1024 * 1024
MAX_OUTPUT_BYTES = 32 * 1024 * 1024
MAX_INPUT_FEATURES = 100_000
MAX_REGIONAL_FEATURES = 20_000
MAX_CELL_FEATURES = 256
OSM_TYPES = {"gate", "lift_gate", "swing_gate", "bollard", "block"}
SOURCES = ("osm", "mml_barrier", "mml_gate")


def validate_bounds(bounds: tuple[float, float, float, float]) -> None:
    west, south, east, north = bounds
    if not (
        19 <= west < east <= 32
        and 59 <= south < north <= 71
        and east - west <= 1
        and north - south <= 1
    ):
        raise ValueError("Expected a bounded Finnish WGS84 pilot region (max 1° × 1°)")


def reject_nonfinite(value: str) -> None:
    raise ValueError(f"Invalid JSON number: {value}")


def load_source(
    path: Path,
    source: str,
    supplied_date: str,
    bounds: tuple[float, float, float, float],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Read RFC 7946 longitude/latitude points and preserve raw observations."""
    if source not in SOURCES:
        raise ValueError("Unsupported barrier source")
    if date.fromisoformat(supplied_date).isoformat() != supplied_date:
        raise ValueError("Use YYYY-MM-DD for the source delivery date")
    with path.open("rb") as stream:
        raw = stream.read(MAX_INPUT_BYTES + 1)
    if len(raw) > MAX_INPUT_BYTES:
        raise ValueError("Barrier source exceeds size budget")
    collection = json.loads(raw, parse_constant=reject_nonfinite)
    if (
        not isinstance(collection, dict)
        or collection.get("type") != "FeatureCollection"
        or "crs" in collection
        or not isinstance(collection.get("features"), list)
    ):
        raise ValueError("Expected RFC 7946 WGS84 GeoJSON FeatureCollection")
    features = collection["features"]
    if len(features) > MAX_INPUT_FEATURES:
        raise ValueError("Barrier source exceeds input feature budget")
    west, south, east, north = bounds
    observations = []
    identifiers = set()
    for feature in features:
        if not isinstance(feature, dict) or feature.get("type") != "Feature":
            raise ValueError("Invalid barrier feature")
        geometry = feature.get("geometry")
        properties = feature.get("properties")
        coordinates = (
            geometry.get("coordinates") if isinstance(geometry, dict) else None
        )
        if (
            not isinstance(properties, dict)
            or not isinstance(coordinates, list)
            or geometry.get("type") != "Point"
            or len(coordinates) not in (2, 3)
            or any(
                type(value) not in (int, float) or not math.isfinite(value)
                for value in coordinates
            )
            or not (-180 <= coordinates[0] <= 180 and -90 <= coordinates[1] <= 90)
        ):
            raise ValueError("Expected finite WGS84 point geometry and properties")
        source_id = feature.get("id")
        if source_id is not None:
            if type(source_id) not in (str, int) or source_id in identifiers:
                raise ValueError("Invalid or repeated source feature ID")
            identifiers.add(source_id)
        if source == "osm" and properties.get("barrier") not in OSM_TYPES:
            raise ValueError("Expected existing TrackAtlas OSM barrier types")
        lon, lat = coordinates[:2]
        if west <= lon <= east and south <= lat <= north:
            observations.append(
                {
                    "source": source,
                    "source_id": source_id,
                    "coordinates": coordinates,
                    "properties": properties,
                }
            )
    return observations, {
        "delivery_date": supplied_date,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "input_features": len(features),
        "regional_features": len(observations),
    }


def compatible(first: dict, second: dict) -> bool:
    """Fence openings are not equivalent to mapped bollards or blocks."""
    if first["source"] == second["source"]:
        return False
    if any(item["source"] == "mml_gate" for item in (first, second)):
        return all(
            item["source"] != "osm"
            or item["properties"]["barrier"] in {"gate", "lift_gate", "swing_gate"}
            for item in (first, second)
        )
    return True


def marker(observations: list[dict]) -> str:
    for observation in observations:
        if observation["source"] == "osm":
            return observation["properties"]["barrier"]
    if any(item["source"] == "mml_barrier" for item in observations):
        return "unknown_barrier"
    return "fence_opening"


def associate(
    observations: list[dict[str, Any]], bounds: tuple[float, float, float, float]
) -> list[dict[str, Any]]:
    """Collapse only isolated reciprocal compatible pairs; never chain matches."""
    if len(observations) > MAX_REGIONAL_FEATURES:
        raise ValueError("Regional barrier feature budget exceeded")
    projection = LocalProjection(bounds)
    points = [projection.project(item["coordinates"]) for item in observations]

    def cell(point):
        return tuple(math.floor(value / MATCH_METRES) for value in point)

    cells = defaultdict(list)
    for index, point in enumerate(points):
        bucket = cells[cell(point)]
        if len(bucket) >= MAX_CELL_FEATURES:
            raise ValueError("Dense barrier cell exceeds pilot processing budget")
        bucket.append(index)

    # Include same-source and incompatible neighbors in ambiguity detection:
    # even with a compatible cross-source candidate, a competing point can
    # denote a distinct real-world object. Stop at two neighbors per point.
    neighbors = []
    for index, point in enumerate(points):
        x, y = cell(point)
        nearby = []
        for candidate in (
            candidate
            for dx in (-1, 0, 1)
            for dy in (-1, 0, 1)
            for candidate in cells.get((x + dx, y + dy), ())
        ):
            if (
                candidate != index
                and math.dist(point, points[candidate]) <= MATCH_METRES
            ):
                nearby.append(candidate)
                if len(nearby) == 2:
                    break
        neighbors.append(nearby)

    east, north = projection.project(list(bounds[2:]))
    near_boundary = [min(x, y, east - x, north - y) <= MATCH_METRES for x, y in points]
    features = []
    consumed = set()
    for index, observation in enumerate(observations):
        if index in consumed:
            continue
        members = [observation]
        association = (
            "ambiguous" if neighbors[index] or near_boundary[index] else "single"
        )
        if len(neighbors[index]) == 1:
            other = neighbors[index][0]
            if (
                neighbors[other] == [index]
                and not (near_boundary[index] or near_boundary[other])
                and compatible(observation, observations[other])
            ):
                members.append(observations[other])
                consumed.add(other)
                association = "candidate_pair"
        # Preserve the original point (OSM first when present), never invent a
        # midpoint or snap a feature to a road. Retain every raw observation.
        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": observation["coordinates"][:2],
                },
                "properties": {
                    "marker": marker(members),
                    "association": association,
                    "observation_count": len(members),
                    "observations": json.dumps(
                        members, ensure_ascii=False, allow_nan=False
                    ),
                },
            }
        )
    return features


def build(
    inputs: dict[str, tuple[Path, str]], bounds: tuple[float, float, float, float]
) -> dict[str, Any]:
    validate_bounds(bounds)
    if set(inputs) != set(SOURCES):
        raise ValueError(
            "Supply all three source exports (empty collections are allowed)"
        )
    observations = []
    sources = {}
    for source in SOURCES:
        path, supplied_date = inputs[source]
        regional, sources[source] = load_source(path, source, supplied_date, bounds)
        observations.extend(regional)
    features = associate(observations, bounds)
    counts = Counter(feature["properties"]["association"] for feature in features)
    return {
        "type": "FeatureCollection",
        "features": features,
        "pilot": {
            "schema": 1,
            "status": "local-candidate-not-for-distribution",
            "bounds": bounds,
            "match_metres": MATCH_METRES,
            "sources": sources,
            "observations": len(observations),
            "markers": len(features),
            "associations": dict(counts),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for source in SOURCES:
        flag = source.replace("_", "-")
        parser.add_argument(f"--{flag}", required=True, type=Path)
        parser.add_argument(
            f"--{flag}-date", required=True, help="Source delivery YYYY-MM-DD"
        )
    parser.add_argument("--bounds", nargs=4, type=float, default=BOUNDS)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    inputs = {
        source: (getattr(args, source), getattr(args, source + "_date"))
        for source in SOURCES
    }
    result = build(inputs, tuple(args.bounds))
    data = json.dumps(result, ensure_ascii=False, allow_nan=False).encode("utf-8")
    if len(data) > MAX_OUTPUT_BYTES:
        raise ValueError("Combined candidate exceeds output size budget")
    with args.output.open("xb") as stream:
        stream.write(data)
    print(json.dumps(result["pilot"], indent=2))
    print(f"Candidate size: {len(data)} bytes")


if __name__ == "__main__":
    main()
