"""Compare the documented Valhalla motorcycle options using public test points.

Run against an explicitly prepared local graph; never pass personal tracks.
"""

import argparse
import http.client
import json
import math
import time
from collections import Counter
from typing import Any

MAX_RESPONSE_BYTES = 2 * 1024 * 1024
SEARCH_CUTOFF_METERS = 50
PROFILES = {
    "baseline": {},
    "avoid-unpaved": {"exclude_unpaved": True, "use_trails": 0.0},
    "adventure": {"use_trails": 1.0, "use_highways": 0.0},
}


def request(port: int, action: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Send a bounded POST only to a loopback Valhalla instance."""
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        connection.request(
            "POST",
            "/" + action,
            json.dumps(payload),
            {"Content-Type": "application/json"},
        )
        response = connection.getresponse()
        data = response.read(MAX_RESPONSE_BYTES + 1)
        if len(data) > MAX_RESPONSE_BYTES:
            raise ValueError("Valhalla response exceeded the probe limit")
        if response.status != 200:
            message = f"{action} returned HTTP {response.status}"
            # This probe only handles synthetic and public OSM test points.
            # Keep the engine's diagnostic, but never dump the whole response.
            try:
                details = json.loads(data)
            except ValueError:
                details = None
            if isinstance(details, dict):
                error_code = details.get("error_code")
                description = details.get("error")
                if type(error_code) is int:
                    message += f" (Valhalla {error_code})"
                if isinstance(description, str):
                    message += f": {description[:300]}"
            raise ValueError(message)
        return json.loads(data)
    finally:
        connection.close()


def coordinate(value: str) -> dict[str, float]:
    """Accept latitude,longitude supplied for a public sample."""
    try:
        latitude, longitude = map(float, value.split(","))
    except ValueError as error:
        raise argparse.ArgumentTypeError("Use latitude,longitude") from error
    if not (
        math.isfinite(latitude)
        and math.isfinite(longitude)
        and -90 <= latitude <= 90
        and -180 <= longitude <= 180
    ):
        raise argparse.ArgumentTypeError("Invalid coordinates")
    return {"lat": latitude, "lon": longitude}


def compare(port: int, points: list[dict[str, float]]) -> dict[str, dict[str, Any]]:
    """Return observed summaries; an unmatched trace does not prove a surface."""
    results: dict[str, dict[str, Any]] = {}
    for name, options in PROFILES.items():
        started = time.monotonic()
        result: dict[str, Any] = {}
        try:
            trip = request(
                port,
                "route",
                {
                    # Public fixture points are selected on mapped roads. Avoid
                    # correlating a restricted destination to a distant road.
                    "locations": [
                        {**point, "search_cutoff": SEARCH_CUTOFF_METERS}
                        for point in points
                    ],
                    "costing": "motorcycle",
                    "costing_options": {"motorcycle": options},
                    "directions_type": "none",
                    "units": "kilometers",
                },
            )["trip"]
            result["route_ms"] = round((time.monotonic() - started) * 1000)
            result["distance_km"] = trip["summary"]["length"]
            result["estimated_seconds"] = trip["summary"]["time"]
            surface_counts = Counter()
            use_counts = Counter()
            way_ids = set()
            for leg in trip["legs"]:
                attributes = request(
                    port,
                    "trace_attributes",
                    {
                        "encoded_polyline": leg["shape"],
                        "shape_match": "edge_walk",
                        "costing": "motorcycle",
                        "filters": {
                            "action": "include",
                            "attributes": ["edge.surface", "edge.use", "edge.way_id"],
                        },
                    },
                )
                for edge in attributes["edges"]:
                    surface_counts[edge.get("surface", "unknown")] += 1
                    use_counts[edge.get("use", "unknown")] += 1
                    if "way_id" in edge:
                        way_ids.add(edge["way_id"])
            result["matched_edge_surface_counts"] = dict(surface_counts)
            result["matched_edge_use_counts"] = dict(use_counts)
            result["matched_way_ids"] = sorted(way_ids)
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            http.client.HTTPException,
        ) as error:
            result["error"] = (
                str(error) if isinstance(error, ValueError) else type(error).__name__
            )
        results[name] = result
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("start", type=coordinate)
    parser.add_argument("end", type=coordinate)
    parser.add_argument("--port", type=int, default=8002)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Port must be between 1 and 65535")
    results = compare(args.port, [args.start, args.end])
    print(json.dumps(results, indent=2))
    return 1 if any("error" in result for result in results.values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
