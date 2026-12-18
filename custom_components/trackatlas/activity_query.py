"""Calendar windows and shared activity selection for the encrypted vault."""

from datetime import UTC, date, datetime, time, timedelta, tzinfo
from itertools import groupby
from math import ceil
from sqlite3 import Connection
from typing import Literal, TypedDict

from .classifications import ClassificationKind
from .heatmap import activity_heatmap
from .storage import GPX_PAGE_SIZE, GPXFile

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


class ActivityFilters(TypedDict):
    """Validated list filters. Within a collection matches are inclusive OR."""

    search: str
    groups: dict[ClassificationKind, list[str]]
    missing: set[ClassificationKind]
    rating: int | Literal["unrated"] | None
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


def _local_date(instant: int, zone: tzinfo) -> str:
    value = _EPOCH + timedelta(microseconds=instant)
    try:
        return value.astimezone(zone).date().isoformat()
    except OverflowError:
        return value.date().isoformat()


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


def _select_activities(
    connection: Connection,
    filters: ActivityFilters,
    cursor: tuple[int, int, int] | None,
    zone: tzinfo,
    today: date,
    limit: int,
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
    if cursor is not None:
        conditions.append("(dated, sort_us, row_id) < (?, ?, ?)")
        values.extend(cursor)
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
            ORDER BY dated DESC, sort_us DESC, row_id DESC LIMIT ?
            """,
            (*values, limit + 1),
        ).fetchall()
    finally:
        connection.create_function("trackatlas_override_us", 1, None)
        connection.create_function("trackatlas_contains", 3, None)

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
        gpx_date = _local_date(recorded, zone) if recorded is not None else None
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
) -> dict[str, object]:
    """Filter and page by effective date, without loading original sources."""
    rows, calendar = _select_activities(
        connection, filters, cursor, zone, today, GPX_PAGE_SIZE
    )
    files = _activity_files(connection, rows[:GPX_PAGE_SIZE], zone)
    next_cursor = None
    if len(rows) > GPX_PAGE_SIZE:
        row = rows[GPX_PAGE_SIZE - 1]
        next_cursor = f"{row[-2]}:{row[-1]}:{row[0]}"
    page: dict[str, object] = {
        "files": files,
        "next_cursor": next_cursor,
        "calendar": calendar,
    }
    if include_map:
        page["map"] = activity_map(connection, files)
    return page


MAP_POINTS_PER_ACTIVITY = 1000
MAP_ACTIVITY_LIMIT = 200
MAP_POINT_LIMIT = 60_000


def library_map(
    connection: Connection,
    filters: ActivityFilters,
    zone: tzinfo,
    today: date,
    heatmap: bool,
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
        "activities_limited": len(matching) > MAP_ACTIVITY_LIMIT,
        "distance_m": sum(distance) if distance else None,
        "elapsed_us": sum(duration) if duration else None,
    }
    files = _activity_files(connection, rows, zone)
    result["files"] = files
    if heatmap:
        result.update(
            activity_heatmap(connection, [row[1] for row in rows], sum(distance))
        )
    else:
        points_per_activity = min(
            MAP_POINTS_PER_ACTIVITY, MAP_POINT_LIMIT // max(1, len(files))
        )
        result.update(activity_map(connection, files, points_per_activity))
    return result


def activity_map(
    connection: Connection,
    files: list[GPXFile],
    point_limit: int = MAP_POINTS_PER_ACTIVITY,
) -> dict[str, object]:
    """Read bounded display geometry without exporting source bytes or timestamps."""
    routes = {}
    truncated = False
    for file in files:
        activity_id = file["id"]
        (count,) = connection.execute(
            "SELECT count(*) FROM activity_point WHERE activity_id = ?", (activity_id,)
        ).fetchone()
        stride = max(1, ceil(count / (point_limit // 2)))
        points = connection.execute(
            """
            SELECT track_index, segment_index, latitude, longitude
            FROM activity_point AS point
            WHERE activity_id = ?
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
            (activity_id, stride, point_limit + 1),
        ).fetchall()
        truncated |= len(points) > point_limit
        routes[activity_id] = [
            [(lat, lon) for _, _, lat, lon in segment]
            for _, segment in groupby(points[:point_limit], key=lambda point: point[:2])
        ]
    return {"routes": routes, "truncated": truncated}
