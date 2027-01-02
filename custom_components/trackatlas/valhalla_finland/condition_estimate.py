"""Conservative display-only estimate from matched condition and paving data.

Single-carriageway roads only: the source has Finnish lane names whereas
condition uses numeric codes. Requiring both named main directions avoids
assuming a numeric direction mapping or painting an unpaved opposite lane.
"""

import math
import re
from collections import defaultdict
from datetime import date
from typing import Any, cast

REFERENCE_BUCKETS = 128
REFERENCE_NAME = re.compile(r"condition-ref-(\d{3})\.json")
MAX_ESTIMATES = 100_000
MAIN_LANES = {
    "Kaista tieosoitteen kasvusuuntaan - Pääkaista",
    "Kaista tieosoitteen kasvusuuntaa vastaan - Pääkaista",
}


def reference_member(road: int) -> str:
    return f"condition-ref-{road % REFERENCE_BUCKETS:03}.json"


def is_reference_member(name: str) -> bool:
    match = REFERENCE_NAME.fullmatch(name)
    return bool(match and int(match[1]) < REFERENCE_BUCKETS)


def source_date(value: Any) -> date | None:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}Z?", value):
        return None
    try:
        return date.fromisoformat(value.removesuffix("Z"))
    except ValueError:
        return None


def address(p: dict[str, Any]) -> tuple[tuple[int, int], tuple[int, int]] | None:
    fields = [p.get(key) for key in ("aosa", "aet", "losa", "let")]
    if any(type(value) is not int or not 0 <= value <= 100000 for value in fields):
        return None
    aosa, aet, losa, let = cast(list[int], fields)
    start, end = (aosa, aet), (losa, let)
    return (start, end) if start[0] and end[0] and start < end else None


def reference_feature(feature: dict[str, Any]) -> dict[str, Any] | None:
    """Extract eligible existing measured-condition geometry, not raw works."""
    p = feature["properties"]
    if (
        p.get("condition") not in (1, 2, 3)
        or p.get("condition_carriageway") != 0
        or p.get("condition_lane") not in (11, 21)
        or p.get("candidate_surface") != "paved"
        or p.get("surface_change") == "conflict"
        or p.get("highway")
        not in ("trunk", "primary", "secondary", "tertiary", "unclassified")
        or type(p.get("condition_road")) is not int
        or not 1 <= p["condition_road"] <= 99999
    ):
        return None
    result = {
        "road": p["condition_road"],
        "aosa": p["condition_start_section"],
        "aet": p["condition_start_distance"],
        "losa": p["condition_end_section"],
        "let": p["condition_end_distance"],
        "lane": p["condition_lane"],
        "condition": p["condition"],
        "osm_id": p["osm_id"],
        "observed": p.get("condition_observed") or "",
        "coordinates": feature["geometry"]["coordinates"],
    }
    return result if address(result) else None


def lines(geometry: dict[str, Any]) -> list[Any]:
    if geometry.get("type") == "LineString":
        return [geometry["coordinates"]]
    if geometry.get("type") == "MultiLineString":
        return cast(list[Any], geometry["coordinates"])
    return []


def overlaps_geometry(coordinates: list[Any], work: dict[str, Any]) -> bool:
    """Require the complete matched geometry within 8 m of each work line.

    Sample every 4 m rather than only testing endpoints. The prior original
    condition-to-OSM match already rejected nearby alternative OSM roads.
    """
    if len(coordinates) < 2 or len(coordinates) > 5000:
        return False
    scale = 111195 * math.cos(math.radians(coordinates[0][1]))

    def project(p: Any) -> tuple[float, float]:
        return p[0] * scale, p[1] * 111195

    projected = [project(p) for p in coordinates]
    west, east = min(p[0] for p in projected) - 8, max(p[0] for p in projected) + 8
    south, north = min(p[1] for p in projected) - 8, max(p[1] for p in projected) + 8
    edges = []
    for line in lines(work["geometry"]):
        points = [project(p) for p in line]
        for a, b in zip(points, points[1:]):
            if max(a[0], b[0]) < west or min(a[0], b[0]) > east:
                continue
            if max(a[1], b[1]) < south or min(a[1], b[1]) > north:
                continue
            edges.append((a, b))
    if not edges:
        return False

    def close(point: tuple[float, float]) -> bool:
        for a, b in edges:
            dx, dy = b[0] - a[0], b[1] - a[1]
            length2 = dx * dx + dy * dy
            if not length2:
                continue
            t = max(
                0.0,
                min(1.0, ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / length2),
            )
            if math.hypot(point[0] - a[0] - t * dx, point[1] - a[1] - t * dy) <= 8:
                return True
        return False

    budget = 0
    for a, b in zip(projected, projected[1:]):
        count = max(1, math.ceil(math.dist(a, b) / 4))
        budget += (count + 1) * len(edges)
        if budget > 250_000:
            return False
        for i in range(count + 1):
            t = i / count
            if not close((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)):
                return False
    return True


def works_by_road(collections: list[dict[str, Any]]) -> dict[int, list[dict[str, Any]]]:
    result: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for collection in collections:
        kind = collection["pavement"]["kind"]
        if kind not in ("roads", "gravel"):
            continue
        for feature in collection["features"]:
            p = feature["properties"]
            road = p.get("tienumero")
            if type(road) is not int or not 1 <= road <= 99999:
                raise ValueError("Pavement record without usable road number")
            result[road].append(
                {**feature, "kind": kind, "year": collection["pavement"]["year"]}
            )
    return dict(result)


def estimate(
    reference: dict[str, Any], works: list[dict[str, Any]], today: date
) -> dict[str, Any] | None:
    """Full address containment, both directions, no uncertain overlapping work."""
    location = address(reference)
    if not location or reference.get("condition") not in (1, 2, 3):
        return None
    observed = source_date(reference.get("observed"))
    if reference.get("observed") and observed is None:
        return None
    dates: dict[str, date] = {}
    years: set[int] = set()
    for work in works:
        p = work["properties"]
        if (
            work["kind"] not in ("roads", "gravel")
            or p.get("tienumero") != reference["road"]
        ):
            continue
        if p.get("ajorata") not in (0, None):
            continue
        extent = address(p)
        if extent is None:
            # Unknown range on this same road can be contradictory evidence.
            return None
        if extent[0] >= location[1] or extent[1] <= location[0]:
            continue
        if work["kind"] == "gravel":
            return None
        lane = p.get("kaista")
        if lane not in MAIN_LANES:
            # An extra lane cannot prove the main road has been paved.
            continue
        finished = source_date(p.get("paallystys_valmis_date"))
        started = source_date(p.get("kohteen_aloitus_date"))
        if (
            p.get("ajorata") != 0
            or not finished
            or finished >= today
            or (p.get("kohteen_aloitus_date") and started is None)
            or (started and started > finished)
            or (p.get("status") not in (None, "", "completed"))
            or extent[0] > location[0]
            or extent[1] < location[1]
            or (observed and observed >= finished)
            or not overlaps_geometry(reference["coordinates"], work)
        ):
            return None
        if lane in dates and dates[lane] != finished:
            return None
        dates[lane] = finished
        years.add(work["year"])
    if set(dates) != MAIN_LANES:
        return None
    return {
        "type": "Feature",
        "geometry": {"type": "LineString", "coordinates": reference["coordinates"]},
        "properties": {
            "osm_id": reference["osm_id"],
            "condition": reference["condition"],
            "estimated_condition": 4,
            "road_number": reference["road"],
            "paving_date": max(dates.values()).isoformat(),
            "observed": reference.get("observed", ""),
            "source_years": ", ".join(str(year) for year in sorted(years)),
        },
    }


def valid_reference(value: Any, member: str) -> bool:
    if not isinstance(value, dict) or set(value) != {
        "road",
        "aosa",
        "aet",
        "losa",
        "let",
        "lane",
        "condition",
        "osm_id",
        "observed",
        "coordinates",
    }:
        return False
    if (
        type(value["road"]) is not int
        or not 1 <= value["road"] <= 99999
        or reference_member(value["road"]) != member
        or address(value) is None
        or value["lane"] not in (11, 21)
        or value["condition"] not in (1, 2, 3)
        or not isinstance(value["osm_id"], str)
        or not re.fullmatch(r"w[0-9]{1,14}", value["osm_id"])
        or not isinstance(value["observed"], str)
        or (value["observed"] and source_date(value["observed"]) is None)
    ):
        return False
    coordinates = value["coordinates"]
    return (
        isinstance(coordinates, list)
        and 2 <= len(coordinates) <= 5000
        and all(
            isinstance(point, list)
            and len(point) == 2
            and all(type(n) in (float, int) and math.isfinite(n) for n in point)
            and 18 <= point[0] <= 33
            and 59 <= point[1] <= 71
            for point in coordinates
        )
    )
