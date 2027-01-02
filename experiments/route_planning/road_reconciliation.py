"""Conservative whole-OSM-way display reconciliation.

Candidate lines originate on the original OSM geometry. Certify the union of
their along-segment intervals rather than comparing summed lengths (overlaps
could otherwise conceal a gap). Never extrapolate around junctions or seams.
"""

import math

from experiments.route_planning.road_enrichment import osm_surface


def width_class(surface, width):
    if type(width) is not int or width <= 0:
        return 0
    low, high = (650, 700) if surface == "paved" else (450, 600)
    return 3 if width >= high else 2 if width >= low else 1


def covers_way(way, fragments):
    """Require coverage of each original segment, with only rounding tolerance."""
    pieces = [
        (a, b)
        for fragment in fragments
        for a, b in zip(fragment, fragment[1:])
        if a != b
    ]
    edges = list(zip(way, way[1:]))
    # Pathological geometries are left at the ordinary base style.
    if not pieces or len(edges) * len(pieces) > 2_000_000:
        return False
    # A local metric projection; coordinates were already validated as Finnish.
    scale = 111_195 * math.cos(math.radians(way[0][1]))

    def point(p):
        return p[0] * scale, p[1] * 111_195

    projected = [(point(a), point(b)) for a, b in pieces]
    for a, b in edges:
        if a == b:
            continue
        start, end = point(a), point(b)
        dx, dy = end[0] - start[0], end[1] - start[1]
        length = math.hypot(dx, dy)
        if length == 0:
            continue
        ux, uy = dx / length, dy / length
        intervals = []
        for p, q in projected:
            vx, vy = p[0] - start[0], p[1] - start[1]
            wx, wy = q[0] - start[0], q[1] - start[1]
            # Both endpoints must lie on the same straight original segment.
            if max(abs(vx * uy - vy * ux), abs(wx * uy - wy * ux)) > 0.02:
                continue
            lo, hi = sorted((vx * ux + vy * uy, wx * ux + wy * uy))
            if hi > 0 and lo < length:
                intervals.append((max(0, lo), min(length, hi)))
        covered = 0.0
        for lo, hi in sorted(intervals):
            if lo > covered + 0.02:
                return False
            covered = max(covered, hi)
        if covered < length - 0.02:
            return False
    return True


def reconcile_way(way, fragments):
    """Return one complete-way display feature or no correction.

    Known OSM surfaces are retained; contradictory observations disqualify
    the way. Missing OSM surface needs full agreement from Digiroad. Widths
    may differ in centimetres, but must cover the whole way in one class.
    """
    props = way["properties"]
    highway = props.get("highway")
    if highway in {"track", "path", "footway", "cycleway", "bridleway", "steps"}:
        return None
    original = osm_surface(props.get("surface"))
    coords = way["geometry"]["coordinates"]
    if len(coords) < 2:
        return None
    if any(f["properties"]["surface_change"] == "conflict" for f in fragments):
        return None
    observations = {
        f["properties"]["candidate_surface"]
        for f in fragments
        if f["properties"]["surface_code"] in {1, 2, 3, 99}
    }
    if len(observations) > 1:
        return None
    effective = original
    if original == "unknown":
        if len(observations) != 1 or "unknown" in observations:
            return None
        effective = next(iter(observations))
        if not covers_way(
            coords,
            [
                f["geometry"]["coordinates"]
                for f in fragments
                if f["properties"]["candidate_surface"] == effective
                and f["properties"]["surface_code"] in {1, 2, 3, 99}
            ],
        ):
            return None
    widths = [f for f in fragments if f["properties"]["width_cm"] > 0]
    classes = {width_class(effective, f["properties"]["width_cm"]) for f in widths}
    measured = len(classes) == 1 and covers_way(
        coords, [f["geometry"]["coordinates"] for f in widths]
    )
    if not measured and effective == original:
        return None
    return {
        "type": "Feature",
        "geometry": way["geometry"],
        "properties": {
            "osm_id": way["id"],
            "highway": highway,
            "osm_surface": props.get("surface") or "",
            "osm_surface_group": original,
            "candidate_surface": effective,
            "surface_change": "added" if original == "unknown" else "unchanged",
            "record_kind": "whole_way",
            "width_class": next(iter(classes)) if measured else 0,
            "width_min_cm": min(f["properties"]["width_cm"] for f in widths)
            if measured
            else 0,
            "width_max_cm": max(f["properties"]["width_cm"] for f in widths)
            if measured
            else 0,
            "condition": 0,
        },
    }
