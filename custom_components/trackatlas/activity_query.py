"""Calendar windows and shared activity selection for the encrypted vault."""

from collections.abc import Iterator
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from hashlib import sha256
from itertools import groupby, pairwise
from math import ceil, cos, radians
from sqlite3 import Connection
from typing import Literal, NotRequired, TypedDict

from .classifications import (
    MAX_BULK_ACTIVITIES,
    ClassificationKind,
    category_color,
    category_icon,
)
from .gpx import MAX_POINTS, recorded_date
from .heatmap import Coordinate, leg_m
from .map_geometry import simplify_paths
from .road_matching import read_road_matches, road_status
from .storage import GPX_PAGE_SIZE, GPXFile

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


class ActivityFilters(TypedDict):
    """Validated list filters. Within a collection matches are inclusive OR."""

    search: str
    groups: dict[ClassificationKind, list[str]]
    missing: set[ClassificationKind]
    rating: int | Literal["unrated"] | None
    rating_range: NotRequired[tuple[int, int]]
    speed_range: NotRequired[tuple[int, int]]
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
        labels: dict[str, list[str]] = {}
        icons: dict[str, str] = {}
        for kind in ClassificationKind:
            icon_column = (
                "label.icon" if kind == ClassificationKind.CATEGORY else "NULL"
            )
            linked_labels = connection.execute(
                f"SELECT label.name, {icon_column} FROM activity_{kind} AS link "
                f"JOIN {kind} AS label ON label.id = link.{kind}_id "
                "WHERE link.activity_id = ? ORDER BY label.name_key, label.id",
                (activity_id,),
            ).fetchall()
            labels[kind.value] = [label for label, _ in linked_labels]
            if kind == ClassificationKind.CATEGORY:
                for label, raw_icon in linked_labels:
                    if icon := category_icon(raw_icon):
                        icons[label] = icon
        gpx_date = recorded_date(recorded, zone) if recorded is not None else None
        file: GPXFile = {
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
        if icons:
            file["category_icon"] = next(iter(icons.values()))
            file["category_icons"] = icons
        files.append(file)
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
                connection, filters, None, zone, today, MAX_BULK_ACTIVITIES
            )
            if len(rows) > MAX_BULK_ACTIVITIES:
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
MAP_INPUT_LIMIT = 600_000
# Tolerance multiplier and total drawing budget for the owner's chosen detail.
MAP_QUALITY_LEVELS = {
    "fast": (4.0, 20_000),
    "balanced": (1.0, MAP_POINT_LIMIT),
    "high": (0.5, MAP_POINT_LIMIT),
}

# Center, buffered radius in km, and ground-space simplification tolerance in m.
type MapDetail = tuple[float, float, float, float]


def _detail_bounds(detail: MapDetail) -> tuple[float, float, float, float]:
    latitude, longitude, radius, _ = detail
    latitude_margin = radius / 110
    longitude_scale = cos(radians(min(90, abs(latitude) + latitude_margin)))
    longitude_margin = (
        180
        if abs(latitude) + latitude_margin >= 90
        else min(180, latitude_margin / longitude_scale)
    )
    return (
        max(-90, latitude - latitude_margin),
        min(90, latitude + latitude_margin),
        longitude,
        longitude_margin,
    )


def _visible_paths(
    paths: list[list[Coordinate]], bounds: tuple[float, float, float, float] | None
) -> list[list[Coordinate]]:
    if bounds is None:
        return paths
    south, north, longitude, margin = bounds
    visible = []
    for path in paths:
        run_start = None
        for index in range(len(path) - 1):
            start_lat, start_lon = path[index]
            end_lat, end_lon = path[index + 1]
            intersects = False
            if not (start_lat < south and end_lat < south) and not (
                start_lat > north and end_lat > north
            ):
                if margin == 180:
                    intersects = True
                else:
                    # Only calculate longitude for edges that can cross this latitude
                    # band. Test adjacent world copies for antimeridian crossings.
                    longitude_delta = (end_lon - start_lon + 180) % 360 - 180
                    start_lon = (start_lon - longitude + 180) % 360 - 180
                    end_lon = start_lon + longitude_delta
                    west, east = (
                        (start_lon, end_lon)
                        if start_lon <= end_lon
                        else (end_lon, start_lon)
                    )
                    intersects = (
                        west <= margin
                        and east >= -margin
                        or west <= margin - 360
                        and east >= -margin - 360
                        or west <= margin + 360
                        and east >= -margin + 360
                    )
            if intersects and run_start is None:
                run_start = index
            elif not intersects and run_start is not None:
                visible.append(path[run_start : index + 1])
                run_start = None
        if run_start is not None:
            visible.append(path[run_start:])
    return visible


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


type TimedMapPoint = tuple[int, int, float, float, int | None]


def _timed_map_points(
    connection: Connection, activity_id: str, budget: int
) -> tuple[list[TimedMapPoint], bool]:
    # Unlike a map overview, skipping points here would change the speed.
    rows = connection.execute(
        """
        SELECT track_index, segment_index, latitude, longitude, recorded_at_us
        FROM activity_point WHERE activity_id = ?
        ORDER BY track_index, segment_index, point_index LIMIT ?
        """,
        (activity_id, budget + 1),
    ).fetchall()
    if len(rows) > budget:
        rows.pop()
        return rows, True
    return rows, False


def _timed_leg(first: TimedMapPoint, second: TimedMapPoint) -> tuple[float, int] | None:
    start, end = first[4], second[4]
    if start is None or end is None or end <= start:
        return None
    # Meters per microsecond to kilometers per hour.
    distance = leg_m((first[2], first[3]), (second[2], second[3]))
    elapsed = end - start
    return distance * 3_600_000 / elapsed, elapsed


def _speed_paths(
    rows: list[TimedMapPoint], speed_range: tuple[int, int]
) -> list[list[Coordinate]]:
    minimum, maximum = speed_range
    paths: list[list[Coordinate]] = []
    for _, segment in groupby(rows, key=lambda point: point[:2]):
        run: list[Coordinate] | None = None
        for first, second in pairwise(segment):
            leg = _timed_leg(first, second)
            if leg is None or not minimum <= leg[0] <= maximum:
                run = None
                continue
            if run is None:
                run = [(first[2], first[3])]
                paths.append(run)
            run.append((second[2], second[3]))
    return paths


def _timed_speeds(rows: list[TimedMapPoint]) -> Iterator[tuple[float, int]]:
    for _, segment in groupby(rows, key=lambda point: point[:2]):
        for first, second in pairwise(segment):
            if leg := _timed_leg(first, second):
                yield leg


class ActivitySpeeds(TypedDict):
    """Derived speeds in km/h, unknown when recorded coverage is insufficient."""

    moving_average_kmh: float | None
    top_speed_kmh: float | None


MIN_MOVING_SPEED_KMH = 1.0
MAX_MOVING_GAP_US = 60_000_000


def activity_speeds(connection: Connection, activity_id: str) -> ActivitySpeeds | None:
    """Calculate an activity's speed cards from its original timed legs."""
    exists = connection.execute(
        "SELECT 1 FROM activity_source WHERE activity_id = ? AND format = 'gpx'",
        (activity_id,),
    ).fetchone()
    if exists is None:
        return None
    rows, truncated = _timed_map_points(connection, activity_id, MAX_POINTS)
    peak = None
    moving_time = 0
    weighted_speed = 0.0
    if not truncated:
        for speed, elapsed in _timed_speeds(rows):
            if peak is None or speed > peak:
                peak = speed
            if speed >= MIN_MOVING_SPEED_KMH and elapsed <= MAX_MOVING_GAP_US:
                moving_time += elapsed
                weighted_speed += speed * elapsed
    return {
        "moving_average_kmh": weighted_speed / moving_time if moving_time else None,
        "top_speed_kmh": peak,
    }


def _map_speed_bounds(
    connection: Connection, activity_ids: list[str]
) -> dict[str, object]:
    fastest = None
    remaining = MAP_INPUT_LIMIT
    limited = False
    for index, activity_id in enumerate(activity_ids):
        budget = remaining // (len(activity_ids) - index)
        if budget < 2:
            limited = True
            break
        rows, truncated = _timed_map_points(connection, activity_id, budget)
        limited |= truncated
        remaining -= len(rows)
        for speed, _ in _timed_speeds(rows):
            if fastest is None or speed > fastest:
                fastest = speed
    return {
        "speed_max": ceil(fastest) if fastest is not None else None,
        "truncated": limited,
    }


def library_map(
    connection: Connection,
    filters: ActivityFilters,
    zone: tzinfo,
    today: date,
    heatmap: bool,
    detail: MapDetail | None = None,
    use_road_matches: bool = False,
    quality: str = "balanced",
    speed_bounds: bool = False,
) -> dict[str, object]:
    """Start at the newest filtered activity, independently of list pagination."""
    matching, _ = _select_activities(
        connection, filters, None, zone, today, MAP_ACTIVITY_LIMIT
    )
    rows = matching[:MAP_ACTIVITY_LIMIT]
    if speed_bounds:
        return _map_speed_bounds(connection, [row[1] for row in rows])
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
    if use_road_matches:
        result["road_status"] = road_status(connection, [file["id"] for file in files])
    tolerance_scale, budget = MAP_QUALITY_LEVELS[quality]
    points_per_activity = min(
        DETAIL_POINTS_PER_ACTIVITY if detail else MAP_POINTS_PER_ACTIVITY,
        budget // max(1, len(files)),
    )
    geometry = activity_map(
        connection,
        files,
        points_per_activity,
        detail,
        use_road_matches,
        tolerance_scale=tolerance_scale,
        speed_range=filters.get("speed_range"),
    )
    result["truncated"] = geometry["truncated"]
    if heatmap:
        heat = []
        for paths in geometry["routes"].values():
            moving_paths = [
                path for path in paths if any(point != path[0] for point in path[1:])
            ]
            if moving_paths:
                heat.append(moving_paths)
        result["heat"] = heat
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
    *,
    tolerance_scale: float = 1.0,
    speed_range: tuple[int, int] | None = None,
) -> RouteGeometry:
    """Read bounded display geometry without exporting source bytes or timestamps."""
    routes = {}
    truncated = False
    remaining_input = MAP_INPUT_LIMIT
    bounds = _detail_bounds(detail) if detail else None
    tolerance = (detail[3] if detail else 100.0) * tolerance_scale
    for index, file in enumerate(files):
        # Leave room for later activities even if an earlier road shape is dense.
        input_budget = remaining_input // (len(files) - index)
        if input_budget < 2:
            truncated = True
            break
        activity_id = file["id"]
        if speed_range is not None:
            timed_points, limited = _timed_map_points(
                connection, activity_id, input_budget
            )
            remaining_input -= len(timed_points)
            truncated |= limited
            paths = _speed_paths(timed_points, speed_range)
        else:
            matches = (
                read_road_matches(connection, activity_id) if use_road_matches else {}
            )
            paths = [path for matched in matches.values() for path in matched]
            matched_points = sum(map(len, paths))
            rows = []
            if matched_points <= input_budget:
                rows = connection.execute(
                    """
                    SELECT track_index, segment_index, latitude, longitude
                    FROM activity_point AS point
                    WHERE activity_id = ? AND (NOT ? OR NOT EXISTS (
                        SELECT 1 FROM activity_road_match AS matched
                        WHERE matched.activity_id = point.activity_id
                            AND matched.track_index = point.track_index
                            AND matched.segment_index = point.segment_index
                    ))
                    ORDER BY track_index, segment_index, point_index LIMIT ?
                    """,
                    (activity_id, bool(matches), input_budget - matched_points + 1),
                ).fetchall()
            if matched_points + len(rows) > input_budget:
                # A prefix can omit the visible part of a long recording. Fall back
                # to a bounded overview of the original across its entire length.
                paths = []
                rows = _overview_points(connection, activity_id, input_budget)
                truncated = True
            remaining_input -= sum(map(len, paths)) + len(rows)
            paths.extend(
                [(lat, lon) for _, _, lat, lon in segment]
                for _, segment in groupby(rows, key=lambda point: point[:2])
            )
        # Clip before allocating the output budget. Out-of-view portions must
        # not force visible road bends back to a coarse whole-track overview.
        visible = _visible_paths(paths, bounds)
        simplified, limited = simplify_paths(visible, tolerance, point_limit)
        if simplified:
            routes[activity_id] = simplified
        truncated |= limited
    return {"routes": routes, "truncated": truncated}


def _overview_points(
    connection: Connection, activity_id: str, budget: int
) -> list[tuple[int, int, float, float]]:
    """Read a bounded original overview, keeping both ends of each segment."""
    (count,) = connection.execute(
        "SELECT count(*) FROM activity_point WHERE activity_id = ?", (activity_id,)
    ).fetchone()
    stride = max(1, (2 * count + budget - 1) // budget)
    return connection.execute(
        """
        SELECT track_index, segment_index, latitude, longitude
        FROM activity_point AS point
        WHERE activity_id = ? AND (
            point_index % ? = 0 OR NOT EXISTS (
                SELECT 1 FROM activity_point AS next
                WHERE next.activity_id = point.activity_id
                    AND next.track_index = point.track_index
                    AND next.segment_index = point.segment_index
                    AND next.point_index = point.point_index + 1
            )
        )
        ORDER BY track_index, segment_index, point_index LIMIT ?
        """,
        (activity_id, stride, budget),
    ).fetchall()
