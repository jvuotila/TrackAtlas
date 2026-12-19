"""Calendar windows and shared activity selection for the encrypted vault."""

from datetime import UTC, date, datetime, time, timedelta, tzinfo
from hashlib import sha256
from itertools import groupby
from math import ceil, cos, radians
from sqlite3 import Connection
from typing import Literal, NotRequired, TypedDict

from .classifications import ClassificationKind, category_color
from .gpx import recorded_date
from .heatmap import Coordinate, activity_heatmap
from .road_matching import read_road_matches
from .storage import GPX_PAGE_SIZE, GPXFile

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


class ActivityFilters(TypedDict):
    """Validated list filters. Within a collection matches are inclusive OR."""

    search: str
    groups: dict[ClassificationKind, list[str]]
    missing: set[ClassificationKind]
    rating: int | Literal["unrated"] | None
    rating_range: NotRequired[tuple[int, int]]
    favorite: bool
    period: str
    anchor: date | None
    start: date | None
    end: date | None


class ActivityDatePage(TypedDict):
    """Current calendar window and its adjacent preset anchors."""

    anchor: str | None
    start: str | None
    end: str | None
    previous: str | None
    next: str | None


def _window_start(period: str, anchor: date) -> date:
    if period == "week":
        return anchor - timedelta(days=anchor.weekday())
    if period == "month":
        return anchor.replace(day=1)
    if period == "year":
        return anchor.replace(month=1, day=1)
    return anchor


def _window_end(period: str, start: date) -> date | None:
    try:
        if period == "year":
            return start.replace(year=start.year + 1)
        if period == "month":
            if start.month == 12:
                return start.replace(year=start.year + 1, month=1)
            return start.replace(month=start.month + 1)
        return start + timedelta(days=7 if period == "week" else 1)
    except OverflowError, ValueError:
        return None


def _calendar_window(
    filters: ActivityFilters, today: date
) -> tuple[date | None, date | None, ActivityDatePage]:
    page: ActivityDatePage = {
        "anchor": None,
        "start": None,
        "end": None,
        "previous": None,
        "next": None,
    }
    period = filters["period"]
    if period in ("all", "undated"):
        return None, None, page
    if period == "custom":
        start, end = filters["start"], filters["end"]
        assert start is not None and end is not None
        page["start"] = start.isoformat()
        page["end"] = end.isoformat()
        return start, _window_end("day", end), page
    anchor = filters["anchor"] or today
    start = _window_start(period, anchor)
    end = _window_end(period, start)
    previous = start - timedelta(days=1) if start > date.min else None
    return (
        start,
        end,
        {
            "anchor": anchor.isoformat(),
            "start": start.isoformat(),
            "end": (end - timedelta(days=1) if end else date.max).isoformat(),
            "previous": previous.isoformat() if previous else None,
            "next": end.isoformat() if end else None,
        },
    )


def _utc_us(day: date, zone: tzinfo) -> int:
    delta = datetime.combine(day, time.min, tzinfo=zone) - _EPOCH
    return (delta.days * 86_400 + delta.seconds) * 1_000_000 + delta.microseconds


def _predicates(filters: ActivityFilters) -> tuple[list[str], list[object]]:
    clauses: list[str] = []
    values: list[object] = []
    if filters["search"]:
        clauses.append("trackatlas_contains(activity.name, activity.notes, ?)")
        values.append(filters["search"].casefold())
    if filters["rating"] == "unrated":
        clauses.append("activity.rating IS NULL")
    elif filters["rating"] is not None:
        clauses.append("activity.rating >= ?")
        values.append(filters["rating"])
    if (rating_range := filters.get("rating_range")) is not None:
        clauses.append("COALESCE(activity.rating, 0) BETWEEN ? AND ?")
        values.extend(rating_range)
    if filters["favorite"]:
        clauses.append("activity.favorite = 1")
    for kind in ClassificationKind:
        ids = filters["groups"][kind]
        include_missing = kind in filters["missing"]
        if not ids and not include_missing:
            continue
        relation = f"SELECT 1 FROM activity_{kind} WHERE activity_id = activity.id"
        group = []
        if ids:
            placeholders = ", ".join("?" for _ in ids)
            group.append(f"EXISTS ({relation} AND {kind}_id IN ({placeholders}))")
            values.extend(ids)
        if include_missing:
            group.append(f"NOT EXISTS ({relation})")
        clauses.append("(" + " OR ".join(group) + ")")
    return clauses, values


type ActivityRow = tuple[
    int,
    str,
    str,
    str,
    int,
    int | None,
    int,
    float | None,
    int | None,
    int | None,
    str | None,
    int | None,
    int,
    int,
]


def _recorded_month_rank(instant: int | None, zone: tzinfo) -> int:
    """Sort newer local months first and undated recordings last."""
    if instant is None:
        return 0
    return -int(recorded_date(instant, zone)[:7].replace("-", ""))


def _select_activities(
    connection: Connection,
    filters: ActivityFilters,
    cursor: tuple[int, int, int] | None,
    zone: tzinfo,
    today: date,
    limit: int,
    recorded_calendar: bool = False,
) -> tuple[list[ActivityRow], ActivityDatePage]:
    """Share the complete activity predicate between the list and both map modes."""
    start, end, calendar = _calendar_window(filters, today)
    clauses, values = _predicates(filters)
    inner_where = " AND ".join(["source.format = 'gpx'", *clauses])
    conditions: list[str] = []
    if filters["period"] == "undated":
        conditions.append("dated = 0")
    if start is not None:
        conditions.append("dated = 1 AND sort_us >= ?")
        values.append(_utc_us(start, zone))
    if end is not None:
        conditions.append("sort_us < ?")
        values.append(_utc_us(end, zone))
    if recorded_calendar:
        columns = (
            "trackatlas_recorded_month_rank(recorded_us)",
            "COALESCE(recorded_us, 0)",
            "-row_id",
        )
        direction, comparison = "ASC", ">"
    else:
        columns = ("dated", "sort_us", "row_id")
        direction, comparison = "DESC", "<"
    if cursor is not None:
        conditions.append(f"({', '.join(columns)}) {comparison} (?, ?, ?)")
        values.extend((*cursor[:2], -cursor[2]) if recorded_calendar else cursor)
    order = ", ".join(f"{column} {direction}" for column in columns)
    outer_where = " AND ".join(conditions) if conditions else "1"

    def override_us(value: str) -> int:
        return _utc_us(date.fromisoformat(value), zone)

    connection.create_function(
        "trackatlas_override_us", 1, override_us, deterministic=True
    )
    connection.create_function(
        "trackatlas_contains",
        3,
        lambda name, notes, term: (
            term in name.casefold() or term in (notes or "").casefold()
        ),
        deterministic=True,
    )
    if recorded_calendar:
        connection.create_function(
            "trackatlas_recorded_month_rank",
            1,
            lambda instant: _recorded_month_rank(instant, zone),
            deterministic=True,
        )
    try:
        rows: list[ActivityRow] = connection.execute(
            f"""
            WITH source_rows AS (
                SELECT source.rowid AS row_id, activity.id, source.filename,
                       activity.name, activity.revision, activity.rating,
                       activity.favorite,
                       metrics.distance_m, metrics.elapsed_us,
                       metrics.algorithm_version,
                       activity.date_override,
                       COALESCE(metrics.recorded_start_us, first.recorded_at_us)
                           AS recorded_us
                FROM activity_source AS source
                JOIN activity ON activity.id = source.activity_id
                LEFT JOIN activity_metrics AS metrics
                    ON metrics.activity_id = activity.id
                LEFT JOIN activity_point AS first
                    ON metrics.activity_id IS NULL AND first.activity_id = activity.id
                    AND first.track_index = 0 AND first.segment_index = 0
                    AND first.point_index = 0
                WHERE {inner_where}
            ), matching AS (
                SELECT *, date_override IS NOT NULL OR recorded_us IS NOT NULL AS dated,
                       CASE WHEN date_override IS NOT NULL
                           THEN trackatlas_override_us(date_override)
                           ELSE COALESCE(recorded_us, 0)
                       END AS sort_us
                FROM source_rows
            )
            SELECT * FROM matching WHERE {outer_where}
            ORDER BY {order} LIMIT ?
            """,
            (*values, limit + 1),
        ).fetchall()
    finally:
        connection.create_function("trackatlas_override_us", 1, None)
        connection.create_function("trackatlas_contains", 3, None)
        if recorded_calendar:
            connection.create_function("trackatlas_recorded_month_rank", 1, None)

    return rows, calendar


def _activity_files(
    connection: Connection, rows: list[ActivityRow], zone: tzinfo
) -> list[GPXFile]:
    files: list[GPXFile] = []
    for row in rows:
        (
            _,
            activity_id,
            filename,
            name,
            revision,
            rating,
            favorite,
            distance,
            elapsed,
            version,
            override,
            recorded,
            _,
            _,
        ) = row
        labels = {
            kind.value: [
                label
                for (label,) in connection.execute(
                    f"SELECT label.name FROM activity_{kind} AS link "
                    f"JOIN {kind} AS label ON label.id = link.{kind}_id "
                    "WHERE link.activity_id = ? ORDER BY label.name_key",
                    (activity_id,),
                )
            ]
            for kind in ClassificationKind
        }
        gpx_date = recorded_date(recorded, zone) if recorded is not None else None
        files.append(
            {
                "id": activity_id,
                "filename": filename,
                "name": name,
                "revision": revision,
                "distance_m": distance,
                "elapsed_us": elapsed,
                "metrics_ready": version is not None,
                "gpx_date": gpx_date,
                "effective_date": override or gpx_date,
                "rating": rating,
                "favorite": bool(favorite),
                "labels": labels,
            }
        )
    return files


def list_activities(
    connection: Connection,
    filters: ActivityFilters,
    cursor: tuple[int, int, int] | None,
    zone: tzinfo,
    today: date,
    include_map: bool = False,
    recorded_calendar: bool = False,
) -> dict[str, object]:
    """Page matching activities in effective-date or recorded-calendar order."""
    rows, calendar = _select_activities(
        connection, filters, cursor, zone, today, GPX_PAGE_SIZE, recorded_calendar
    )
    files = _activity_files(connection, rows[:GPX_PAGE_SIZE], zone)
    next_cursor = None
    if len(rows) > GPX_PAGE_SIZE:
        row = rows[GPX_PAGE_SIZE - 1]
        if recorded_calendar:
            recorded = row[-3]
            rank = _recorded_month_rank(recorded, zone)
            next_cursor = f"{rank}:{recorded or 0}:{row[0]}"
        else:
            next_cursor = f"{row[-2]}:{row[-1]}:{row[0]}"
    page: dict[str, object] = {
        "files": files,
        "next_cursor": next_cursor,
        "calendar": calendar,
    }
    if include_map:
        page["map"] = activity_map(connection, files)
    return page


MAX_DELETE_SELECTION = 200
MAX_DELETE_MATCHES = 10_000


class BulkDeleteError(ValueError):
    """The reviewed bulk deletion could not be completed."""


class BulkDeleteRequest(TypedDict):
    """Either selected activity revisions or a filtered deletion review."""

    activities: dict[str, int] | None
    filters: ActivityFilters | None
    token: str | None


def bulk_delete_activities(
    connection: Connection, request: BulkDeleteRequest, zone: tzinfo, today: date
) -> dict[str, int | str]:
    """Review matching activities or atomically remove a reviewed selection."""
    targets = request["activities"]
    token = request["token"]
    preview = targets is None and token is None
    with connection:
        if not preview:
            connection.execute("BEGIN IMMEDIATE")
        if targets is None:
            filters = request["filters"]
            assert filters is not None
            rows, _ = _select_activities(
                connection, filters, None, zone, today, MAX_DELETE_MATCHES
            )
            if len(rows) > MAX_DELETE_MATCHES:
                raise BulkDeleteError("delete_match_limit")
            targets = {row[1]: row[4] for row in rows}
            digest = sha256()
            for activity_id, revision in sorted(targets.items()):
                digest.update(f"{activity_id}:{revision}\n".encode())
            if preview:
                return {"count": len(targets), "token": digest.hexdigest()}
            if token != digest.hexdigest():
                raise BulkDeleteError("delete_stale")
        deleted = connection.executemany(
            "DELETE FROM activity WHERE id = ? AND revision = ?", targets.items()
        ).rowcount
        if deleted != len(targets):
            raise BulkDeleteError("delete_stale")
        return {"deleted": deleted}


MAP_POINTS_PER_ACTIVITY = 1000
MAP_ACTIVITY_LIMIT = 200
MAP_POINT_LIMIT = 60_000
DETAIL_POINTS_PER_ACTIVITY = 4_000

type MapDetail = tuple[float, float, float]


def _detail_bounds(detail: MapDetail) -> tuple[float, float, float, float]:
    latitude, longitude, radius = detail
    latitude_margin = radius / 110
    longitude_scale = cos(radians(min(90, abs(latitude) + latitude_margin)))
    longitude_margin = min(180, latitude_margin / longitude_scale)
    return (
        max(-90, latitude - latitude_margin),
        min(90, latitude + latitude_margin),
        longitude,
        longitude_margin,
    )


def _detail_route(
    connection: Connection,
    activity_id: str,
    bounds: tuple[float, float, float, float],
    point_limit: int,
    has_matches: bool,
) -> tuple[list[list[Coordinate]], bool]:
    south, north, longitude, margin = bounds
    input_limit = min(12_000, point_limit * 4)
    # Also keep adjacent edges whose bounds cross the viewport without a point in it.
    rows = connection.execute(
        """
        WITH visible AS MATERIALIZED (
            SELECT point.track_index, point.segment_index, point.point_index
            FROM activity_point AS point
            WHERE point.activity_id = :activity
                AND (NOT :has_matches OR NOT EXISTS (
                    SELECT 1 FROM activity_road_match AS matched
                    WHERE matched.activity_id = point.activity_id
                        AND matched.track_index = point.track_index
                        AND matched.segment_index = point.segment_index
                ))
                AND (
                    (point.latitude BETWEEN :south AND :north
                        AND (abs(point.longitude - :longitude) <= :margin
                             OR abs(point.longitude - :longitude) >= 360 - :margin))
                    OR EXISTS (
                        SELECT 1 FROM activity_point AS next
                        WHERE next.activity_id = point.activity_id
                            AND next.track_index = point.track_index
                            AND next.segment_index = point.segment_index
                            AND next.point_index = point.point_index + 1
                            AND max(point.latitude, next.latitude) >= :south
                            AND min(point.latitude, next.latitude) <= :north
                            AND CASE WHEN abs(point.longitude - next.longitude) > 180
                                THEN (
                                    :west - 360 <= min(point.longitude, next.longitude)
                                    AND :east >= max(point.longitude, next.longitude)
                                ) OR (
                                    :west <= min(point.longitude, next.longitude)
                                    AND :east + 360 >=
                                        max(point.longitude, next.longitude)
                                )
                                ELSE (
                                    :west <= max(point.longitude, next.longitude)
                                    AND :east >= min(point.longitude, next.longitude)
                                ) OR (
                                    :west - 360 <= max(point.longitude, next.longitude)
                                    AND :east - 360 >=
                                        min(point.longitude, next.longitude)
                                ) OR (
                                    :west + 360 <= max(point.longitude, next.longitude)
                                    AND :east + 360 >=
                                        min(point.longitude, next.longitude)
                                )
                            END
                    )
                )
            ORDER BY point.track_index, point.segment_index, point.point_index
            LIMIT :limit
        ),
        neighbors AS (
            SELECT * FROM visible
            UNION SELECT track_index, segment_index, point_index - 1 FROM visible
            UNION SELECT track_index, segment_index, point_index + 1 FROM visible
        )
        SELECT point.track_index, point.segment_index, point.point_index,
               point.latitude, point.longitude
        FROM neighbors
        JOIN activity_point AS point USING (track_index, segment_index, point_index)
        WHERE point.activity_id = :activity
        ORDER BY point.track_index, point.segment_index, point.point_index
        LIMIT :limit
        """,
        {
            "activity": activity_id,
            "south": south,
            "north": north,
            "longitude": longitude,
            "margin": margin,
            "west": longitude - margin,
            "east": longitude + margin,
            "has_matches": has_matches,
            "limit": input_limit + 1,
        },
    ).fetchall()
    segments: list[list[Coordinate]] = []
    previous = None
    for track, segment, point, lat, lon in rows[:input_limit]:
        if previous != (track, segment, point - 1):
            segments.append([])
        segments[-1].append((lat, lon))
        previous = (track, segment, point)
    bounded, _ = _bounded_paths(segments, point_limit)
    return bounded, len(bounded) < len(segments) or len(rows) > input_limit


def _visible_road_paths(
    paths: list[list[Coordinate]], bounds: tuple[float, float, float, float] | None
) -> list[list[Coordinate]]:
    if bounds is None:
        return paths
    south, north, longitude, margin = bounds
    visible = []
    for path in paths:
        indices = []
        for index, (start, end) in enumerate(zip(path, path[1:], strict=False)):
            if max(start[0], end[0]) < south or min(start[0], end[0]) > north:
                continue
            start_lon = (start[1] - longitude + 180) % 360 - 180
            end_lon = start_lon + (end[1] - start[1] + 180) % 360 - 180
            west, east = sorted((start_lon, end_lon))
            if any(
                west <= offset + margin and east >= offset - margin
                for offset in (-360, 0, 360)
            ):
                indices.append(index)
        for _, run in groupby(enumerate(indices), key=lambda item: item[1] - item[0]):
            run_indices = [index for _, index in run]
            visible.append(path[run_indices[0] : run_indices[-1] + 2])
    return visible


def _bounded_paths(
    paths: list[list[Coordinate]], limit: int
) -> tuple[list[list[Coordinate]], bool]:
    total = sum(map(len, paths))
    if total <= limit:
        return paths, False
    stride = max(1, ceil(total / max(1, limit - len(paths))))
    bounded = []
    remaining = limit
    for path in paths:
        kept = path[:-1:stride] + path[-1:]
        if len(kept) > remaining:
            break
        bounded.append(kept)
        remaining -= len(kept)
    return bounded, True


def _library_month_bounds(connection: Connection, zone: tzinfo) -> list[str] | None:
    """Find the effective date range of the entire GPX vault, before filtering."""
    earliest, latest, first_override, last_override = connection.execute(
        """
        SELECT min(recorded), max(recorded), min(date_override), max(date_override)
        FROM (
            SELECT CASE WHEN activity.date_override IS NULL
                        THEN COALESCE(metrics.recorded_start_us, first.recorded_at_us)
                   END AS recorded,
                activity.date_override
            FROM activity_source AS source
            JOIN activity ON activity.id = source.activity_id
            LEFT JOIN activity_metrics AS metrics ON metrics.activity_id = activity.id
            LEFT JOIN activity_point AS first
                ON metrics.activity_id IS NULL AND first.activity_id = activity.id
                AND first.track_index = 0 AND first.segment_index = 0
                AND first.point_index = 0
            WHERE source.format = 'gpx'
        )
        """
    ).fetchone()
    dates = [value for value in (first_override, last_override) if value is not None]
    dates.extend(
        recorded_date(value, zone) for value in (earliest, latest) if value is not None
    )
    return [min(dates)[:7], max(dates)[:7]] if dates else None


def library_map(
    connection: Connection,
    filters: ActivityFilters,
    zone: tzinfo,
    today: date,
    heatmap: bool,
    detail: MapDetail | None = None,
    use_road_matches: bool = False,
) -> dict[str, object]:
    """Start at the newest filtered activity, independently of list pagination."""
    matching, _ = _select_activities(
        connection, filters, None, zone, today, MAP_ACTIVITY_LIMIT
    )
    rows = matching[:MAP_ACTIVITY_LIMIT]
    distance = [row[7] for row in rows if row[7] is not None]
    duration = [row[8] for row in rows if row[8] is not None]
    result: dict[str, object] = {
        "activity_count": len(rows),
        "month_bounds": _library_month_bounds(connection, zone),
        "activities_limited": len(matching) > MAP_ACTIVITY_LIMIT,
        "distance_m": sum(distance) if distance else None,
        "elapsed_us": sum(duration) if duration else None,
    }
    files = _activity_files(connection, rows, zone)
    result["files"] = files
    if heatmap and detail is None:
        sampled = activity_heatmap(
            connection,
            [row[1] for row in rows],
            sum(distance),
            (lambda activity_id: read_road_matches(connection, activity_id))
            if use_road_matches
            else None,
        )
        if not sampled["truncated"]:
            result.update(sampled)
            return result
        # Simplify each route across its full length if sampling stopped early.

    points_per_activity = min(
        DETAIL_POINTS_PER_ACTIVITY if detail else MAP_POINTS_PER_ACTIVITY,
        MAP_POINT_LIMIT // max(1, len(files)),
    )
    geometry = activity_map(
        connection, files, points_per_activity, detail, use_road_matches
    )
    result["truncated"] = geometry["truncated"]
    if heatmap:
        result["heat"] = list(geometry["routes"].values())
        return result

    result["routes"] = geometry["routes"]
    colors: dict[str, str] = {}
    for file in files:
        activity_id = file["id"]
        candidates = connection.execute(
            """
            SELECT category.color
            FROM activity_category AS link
            JOIN category ON category.id = link.category_id
            WHERE link.activity_id = ? AND category.color IS NOT NULL
            ORDER BY category.name_key, category.id
            """,
            (activity_id,),
        )
        for (value,) in candidates:
            if color := category_color(value):
                colors[activity_id] = color
                break
        candidates.close()
    if colors:
        result["route_colors"] = colors
    return result


class RouteGeometry(TypedDict):
    routes: dict[str, list[list[Coordinate]]]
    truncated: bool


def activity_map(
    connection: Connection,
    files: list[GPXFile],
    point_limit: int = MAP_POINTS_PER_ACTIVITY,
    detail: MapDetail | None = None,
    use_road_matches: bool = False,
) -> RouteGeometry:
    """Read bounded display geometry without exporting source bytes or timestamps."""
    routes = {}
    truncated = False
    bounds = _detail_bounds(detail) if detail else None
    for file in files:
        activity_id = file["id"]
        matches = read_road_matches(connection, activity_id) if use_road_matches else {}
        matched = [path for paths in matches.values() for path in paths]
        if bounds is not None:
            recorded, incomplete = _detail_route(
                connection, activity_id, bounds, point_limit, bool(matches)
            )
            visible = [*_visible_road_paths(matched, bounds), *recorded]
            local_paths, _ = _bounded_paths(visible, point_limit)
            if not incomplete and len(local_paths) == len(visible):
                if local_paths:
                    routes[activity_id] = local_paths
                continue
            # Keep full route coverage when the close-zoom query could only
            # read a prefix or the point budget cannot keep all visible runs.
            truncated = True

        # Give matched and recorded stretches a shared budget so one source
        # cannot consume all available points before the other is considered.
        recorded, limited = _overview_route(
            connection, activity_id, point_limit, bool(matches)
        )
        paths, reduced = _bounded_paths([*matched, *recorded], point_limit)
        routes[activity_id] = paths
        truncated |= limited or reduced
    return {"routes": routes, "truncated": truncated}


def _overview_route(
    connection: Connection, activity_id: str, point_limit: int, has_matches: bool
) -> tuple[list[list[Coordinate]], bool]:
    (count,) = connection.execute(
        "SELECT count(*) FROM activity_point WHERE activity_id = ?", (activity_id,)
    ).fetchone()
    stride = max(1, ceil(count / max(1, point_limit // 2)))
    points = connection.execute(
        """
        SELECT track_index, segment_index, latitude, longitude
        FROM activity_point AS point
        WHERE activity_id = ?
        AND (NOT ? OR NOT EXISTS (
            SELECT 1 FROM activity_road_match AS matched
            WHERE matched.activity_id = point.activity_id
                AND matched.track_index = point.track_index
                AND matched.segment_index = point.segment_index
        ))
        AND (point_index % ? = 0 OR NOT EXISTS (
            SELECT 1 FROM activity_point AS following
            WHERE following.activity_id = point.activity_id
                AND following.track_index = point.track_index
                AND following.segment_index = point.segment_index
                AND following.point_index = point.point_index + 1
        ))
        ORDER BY track_index, segment_index, point_index
        LIMIT ?
        """,
        (activity_id, has_matches, stride, point_limit + 1),
    ).fetchall()
    return [
        [(lat, lon) for _, _, lat, lon in segment]
        for _, segment in groupby(points[:point_limit], key=lambda point: point[:2])
    ], len(points) > point_limit
