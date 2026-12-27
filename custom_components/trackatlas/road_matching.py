"""Optional map matching against a Valhalla service on the HA host."""

import asyncio
import json
from itertools import groupby, pairwise
from sqlite3 import Connection
from typing import cast

from aiohttp import ClientError, ClientSession, ClientTimeout, DummyCookieJar
from homeassistant.util.hass_dict import HassKey

from .heatmap import Coordinate, leg_m
from .map_geometry import simplify_paths

ROAD_MATCH_PORT: HassKey[int] = HassKey("trackatlas_road_match_port")
ROAD_PROFILES = ("auto", "motorcycle", "bicycle")

_TRACE_SIZE = 400
_MAX_CHUNKS = 200
_MAX_SHAPE_POINTS = 4_000
_MAX_RESPONSE_BYTES = 512 * 1024
_MAX_SNAP_M = 45
_MAX_TRACE_LEG_M = 250
_MIN_CONFIDENCE = 0.75
_MATCH_TIMEOUT_SECONDS = 40
_TRACE_ANCHOR_SPACING_M = 15
_TRACE_SIMPLIFICATION_M = 2

type RoadMatches = dict[tuple[int, int], list[list[Coordinate]]]
type RecordedRoutes = dict[tuple[int, int], list[Coordinate]]


class RoadMatcherUnavailable(Exception):
    """The configured local service could not complete its requests."""


def road_source(connection: Connection, activity_id: str) -> RecordedRoutes:
    """Read immutable points grouped by original recording segment."""
    points = connection.execute(
        """
        SELECT track_index, segment_index, latitude, longitude
        FROM activity_point WHERE activity_id = ?
        ORDER BY track_index, segment_index, point_index
        """,
        (activity_id,),
    )
    return {
        (track, segment): [(lat, lon) for _, _, lat, lon in rows]
        for (track, segment), rows in groupby(points, key=lambda row: row[:2])
    }


def read_road_matches(connection: Connection, activity_id: str) -> RoadMatches:
    """Read the encrypted derived paths for one activity."""
    return {
        (track, segment): cast(list[list[Coordinate]], json.loads(geometry))
        for track, segment, geometry in connection.execute(
            """
            SELECT track_index, segment_index, geometry FROM activity_road_match
            WHERE activity_id = ? ORDER BY track_index, segment_index
            """,
            (activity_id,),
        )
    }


def has_road_match(connection: Connection, activity_id: str, profile: str) -> bool:
    """Check whether the activity already has geometry for this travel profile."""
    return (
        connection.execute(
            "SELECT 1 FROM activity_road_match "
            "WHERE activity_id = ? AND profile = ? LIMIT 1",
            (activity_id, profile),
        ).fetchone()
        is not None
    )


def road_status(
    connection: Connection, activity_ids: list[str]
) -> dict[str, dict[str, str]]:
    """Read saved outcomes for the selected activities and travel profiles."""
    if not activity_ids:
        return {}
    slots = ", ".join("?" for _ in activity_ids)
    rows = connection.execute(
        f"""
        SELECT activity_id, profile, 'unmatched' FROM activity_road_unmatched
        WHERE activity_id IN ({slots})
        UNION
        SELECT activity_id, profile, 'matched' FROM activity_road_match
        WHERE activity_id IN ({slots})
        """,
        (*activity_ids, *activity_ids),
    )
    results: dict[str, dict[str, str]] = {}
    for activity_id, profile, outcome in rows:
        results.setdefault(activity_id, {})[profile] = outcome
    return results


def save_road_matches(
    connection: Connection, activity_id: str, profile: str, matches: RoadMatches
) -> bool:
    """Replace only the derived representation, if the activity still exists."""
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        if not connection.execute(
            "SELECT 1 FROM activity_source WHERE activity_id = ?", (activity_id,)
        ).fetchone():
            return False
        if not matches:
            connection.execute(
                "INSERT OR IGNORE INTO activity_road_unmatched VALUES (?, ?)",
                (activity_id, profile),
            )
            return True
        connection.execute(
            "DELETE FROM activity_road_unmatched WHERE activity_id = ? AND profile = ?",
            (activity_id, profile),
        )
        connection.execute(
            "DELETE FROM activity_road_match WHERE activity_id = ?", (activity_id,)
        )
        connection.executemany(
            "INSERT INTO activity_road_match VALUES (?, ?, ?, ?, ?)",
            (
                (
                    activity_id,
                    track,
                    segment,
                    profile,
                    json.dumps(paths, separators=(",", ":")),
                )
                for (track, segment), paths in matches.items()
            ),
        )
        return True


def _decode_shape(encoded: str) -> list[Coordinate]:
    """Decode Valhalla's bounded polyline6 response."""
    path: list[Coordinate] = []
    position = latitude = longitude = 0
    while position < len(encoded) and len(path) < _MAX_SHAPE_POINTS:
        deltas = []
        for _ in range(2):
            value = shift = 0
            while position < len(encoded):
                digit = ord(encoded[position]) - 63
                position += 1
                if not 0 <= digit <= 63 or shift > 30:
                    return []
                value |= (digit & 31) << shift
                if digit < 32:
                    break
                shift += 5
            else:
                return []
            deltas.append(~(value >> 1) if value & 1 else value >> 1)
        latitude += deltas[0]
        longitude += deltas[1]
        if not -90_000_000 <= latitude <= 90_000_000 or not (
            -180_000_000 <= longitude <= 180_000_000
        ):
            return []
        path.append((latitude / 1e6, longitude / 1e6))
    return path if position == len(encoded) else []


def matched_path(data: object, samples: list[Coordinate]) -> list[Coordinate]:
    """Reject partial, distant, discontinuous, and implausibly long matches."""
    if not isinstance(data, dict):
        return []
    confidence, points, shape = (
        data.get("confidence_score"),
        data.get("matched_points"),
        data.get("shape"),
    )
    if (
        not isinstance(confidence, (int, float))
        or not _MIN_CONFIDENCE <= confidence <= 1
        or not isinstance(points, list)
        or len(points) != len(samples)
        or not isinstance(shape, str)
    ):
        return []
    for sample, point in zip(samples, points, strict=True):
        if (
            not isinstance(point, dict)
            or point.get("type") not in ("matched", "interpolated")
            or point.get("begin_route_discontinuity")
            or point.get("end_route_discontinuity")
        ):
            return []
        lat, lon = point.get("lat"), point.get("lon")
        if (
            not isinstance(lat, (int, float))
            or not isinstance(lon, (int, float))
            or not -90 <= lat <= 90
            or not -180 <= lon <= 180
            or leg_m(sample, (lat, lon)) > _MAX_SNAP_M
        ):
            return []
    path = _decode_shape(shape)
    if (
        len(path) < 2
        or leg_m(samples[0], path[0]) > _MAX_SNAP_M
        or leg_m(samples[-1], path[-1]) > _MAX_SNAP_M
    ):
        return []
    original_m = sum(leg_m(a, b) for a, b in pairwise(samples))
    matched_m = sum(leg_m(a, b) for a, b in pairwise(path))
    return path if 0 < matched_m <= 1.65 * original_m + 60 else []


async def _match_chunk(
    session: ClientSession, port: int, samples: list[Coordinate], profile: str
) -> list[Coordinate]:
    payload = {
        "shape": [{"lat": lat, "lon": lon} for lat, lon in samples],
        "costing": profile,
        "shape_match": "map_snap",
        "trace_options": {"search_radius": _MAX_SNAP_M, "gps_accuracy": 12},
        "filters": {
            "action": "include",
            "attributes": [
                "shape",
                "confidence_score",
                "matched.point",
                "matched.type",
                "matched.begin_route_discontinuity",
                "matched.end_route_discontinuity",
            ],
        },
    }
    try:
        # Fixed loopback destination, no cookies, proxies, or redirects to another host.
        async with session.post(
            f"http://127.0.0.1:{port}/trace_attributes",
            json=payload,
            allow_redirects=False,
        ) as response:
            if response.status in (400, 422):
                return []
            if response.status != 200:
                raise RoadMatcherUnavailable
            content = bytearray()
            async for chunk in response.content.iter_chunked(16 * 1024):
                content.extend(chunk)
                if len(content) > _MAX_RESPONSE_BYTES:
                    return []
            return matched_path(json.loads(content), samples)
    except ClientError, TimeoutError, ValueError, RecursionError:
        raise RoadMatcherUnavailable from None


def _trace_samples(raw: list[Coordinate]) -> list[Coordinate]:
    """Thin dense straight stretches while keeping bends and nearby anchors."""
    points = [point for point, _ in groupby(raw)]
    if len(points) < 2:
        return []
    sections = []
    anchor = 0
    distance = 0.0
    for index, (previous, point) in enumerate(pairwise(points), start=1):
        leg = leg_m(previous, point)
        if leg > _MAX_TRACE_LEG_M:
            return []
        # A long recorded leg should stand on its own. Otherwise thinning a
        # dense lead-in could create an artificial gap before that leg.
        if leg >= _TRACE_ANCHOR_SPACING_M and index - anchor > 1:
            sections.append(points[anchor:index])
            anchor = index - 1
            distance = 0.0
        distance += leg
        if distance < _TRACE_ANCHOR_SPACING_M and index < len(points) - 1:
            continue
        sections.append(points[anchor : index + 1])
        anchor = index
        distance = 0.0
    if len(sections) == len(points) - 1:
        return points
    budget = len(points) + len(sections) - 1  # Adjacent sections share endpoints.
    paths, _ = simplify_paths(sections, _TRACE_SIMPLIFICATION_M, budget)
    return [*paths[0], *(point for path in paths[1:] for point in path[1:])]


async def async_match_roads(
    port: int, routes: RecordedRoutes, profile: str
) -> RoadMatches:
    """Match bounded chunks. Keep each rejected or unprocessed chunk as recorded."""
    matches: RoadMatches = {}
    chunks = 0
    async with ClientSession(
        timeout=ClientTimeout(total=3), cookie_jar=DummyCookieJar(), trust_env=False
    ) as session:
        try:
            async with asyncio.timeout(_MATCH_TIMEOUT_SECONDS):
                for key, points in routes.items():
                    await asyncio.sleep(0)
                    if len(points) < 2:
                        continue
                    paths: list[list[Coordinate]] = []
                    changed = False
                    for start in range(0, len(points) - 1, _TRACE_SIZE - 1):
                        raw = points[start : start + _TRACE_SIZE]
                        if chunks >= _MAX_CHUNKS:
                            paths.append(points[start:])
                            break
                        path = []
                        if samples := _trace_samples(raw):
                            chunks += 1
                            path = await _match_chunk(session, port, samples, profile)
                        changed |= bool(path)
                        paths.append(path or raw)
                    if changed:
                        matches[key] = paths
                    if chunks >= _MAX_CHUNKS:
                        break
        except TimeoutError:
            if not matches:
                raise RoadMatcherUnavailable from None
    return matches


def road_preference(connection: Connection, activity_id: str) -> tuple[str, int]:
    """Return the chosen profile and the revision checked around matching I/O."""
    row = connection.execute(
        "SELECT profile, revision FROM activity_road_preference WHERE activity_id = ?",
        (activity_id,),
    ).fetchone()
    return (row[0], row[1]) if row else ("pending", 0)


def set_road_preferences(
    connection: Connection, activity_ids: list[str], profile: str
) -> bool:
    """Save a batch of choices atomically for existing activities."""
    placeholders = ", ".join("?" for _ in activity_ids)
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        count = connection.execute(
            f"SELECT count(*) FROM activity WHERE id IN ({placeholders})", activity_ids
        ).fetchone()[0]
        if count != len(activity_ids):
            return False
        connection.executemany(
            """
            INSERT INTO activity_road_preference VALUES (?, ?, 1)
            ON CONFLICT(activity_id) DO UPDATE SET
                profile = excluded.profile,
                revision = activity_road_preference.revision + 1
            WHERE activity_road_preference.profile <> excluded.profile
            """,
            ((activity_id, profile) for activity_id in activity_ids),
        )
    return True


def road_candidates(
    connection: Connection, after: str, limit: int
) -> dict[str, object]:
    """Return a page of private metadata without reading track geometry."""
    rows = connection.execute(
        """
        SELECT activity.id, activity.name, COALESCE(preference.profile, 'pending'),
            EXISTS (
                SELECT 1 FROM activity_road_unmatched AS attempt
                WHERE attempt.activity_id = activity.id
                    AND attempt.profile = preference.profile
            ),
            (
                SELECT json_group_array(
                    json_object('id', category.id, 'name', category.name)
                )
                FROM activity_category AS association
                JOIN category ON category.id = association.category_id
                WHERE association.activity_id = activity.id
            )
        FROM activity
        LEFT JOIN activity_road_preference AS preference
            ON preference.activity_id = activity.id
        WHERE activity.id > ?
            AND (preference.profile IS NULL OR preference.profile <> 'never')
            AND NOT EXISTS (
                SELECT 1 FROM activity_road_match AS matched
                WHERE matched.activity_id = activity.id
            )
            AND EXISTS (
                SELECT 1 FROM activity_point AS point
                WHERE point.activity_id = activity.id AND point.point_index = 1
            )
        ORDER BY activity.id LIMIT ?
        """,
        (after, limit + 1),
    )
    candidates = [
        {
            "id": activity_id,
            "name": name,
            "profile": profile,
            "retry": bool(retry),
            "categories": json.loads(categories),
        }
        for activity_id, name, profile, retry, categories in rows
    ]

    result: dict[str, object] = {
        "rows": candidates[:limit],
        "next": candidates[limit - 1]["id"] if len(candidates) > limit else None,
    }
    if not after:
        result["matched"] = connection.execute(
            "SELECT count(DISTINCT activity_id) FROM activity_road_match"
        ).fetchone()[0]
    return result
