"""Calendar windows and shared activity selection for the encrypted vault."""

from copy import deepcopy
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from hashlib import sha256
from itertools import groupby, pairwise
from json import dumps, loads
from math import ceil, cos, radians
from sqlite3 import Connection
from typing import Literal, NotRequired, TypedDict, cast

from .classifications import (
    MAX_BULK_ACTIVITIES,
    ClassificationKind,
    category_color,
    category_icon,
)
from .elevation import ELEVATION_ALGORITHM_VERSION, ElevationResult, calculate_elevation
from .fit import parse_fit
from .gpx import Point, recorded_date
from .heatmap import Coordinate, leg_m
from .map_geometry import (
    OVERVIEW_POINTS_PER_ACTIVITY,
    OVERVIEW_TOLERANCE_M,
    OVERVIEW_VERSION,
    CachedOverview,
    overview_row,
    simplify_paths,
    store_overviews,
)
from .map_index import DetailBounds, SegmentKey, visible_segments
from .road_matching import read_road_matches, road_status
from .speed_analysis import (
    DISPLAY_PATH_ALGORITHM_VERSION,
    SPEED_ALGORITHM_VERSION,
    SpeedConfig,
    SpeedDiagnostics,
    SpeedProfile,
    analyze_gpx_speed,
    analyze_speed,
    reliable_display_paths,
    speed_visualizations,
)
from .storage import (
    GPX_PAGE_SIZE,
    GPXFile,
    ensure_activity_metrics,
    read_activity_segments,
    read_original_gpx,
)
from .tcx import RecordingTiming, TCXDetails, recording_details, tcx_details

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


_ACTIVITY_SOURCE_JOINS = """
    FROM activity_source AS source
    JOIN activity ON activity.id = source.activity_id
    LEFT JOIN activity_metrics AS metrics ON metrics.activity_id = activity.id
    LEFT JOIN activity_point AS first
        ON metrics.activity_id IS NULL AND first.activity_id = activity.id
        AND first.track_index = 0 AND first.segment_index = 0 AND first.point_index = 0
"""


def _activity_contains(name: str, notes: str | None, term: str) -> bool:
    return term in name.casefold() or term in (notes or "").casefold()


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
    activity_id: str | None = None,
) -> tuple[list[ActivityRow], ActivityDatePage]:
    """Share the complete activity predicate between the list and both map modes."""
    start, end, calendar = _calendar_window(filters, today)
    clauses, values = _predicates(filters)
    inner_where = " AND ".join(["source.format IN ('gpx', 'tcx', 'fit')", *clauses])
    conditions: list[str] = []
    if filters["period"] == "undated":
        conditions.append("dated = 0")
    if start is not None:
        conditions.append("dated = 1 AND sort_us >= ?")
        values.append(_utc_us(start, zone))
    if end is not None:
        conditions.append("sort_us < ?")
        values.append(_utc_us(end, zone))
    if activity_id is not None:
        conditions.append("id = ?")
        values.append(activity_id)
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
        _activity_contains,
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
                {_ACTIVITY_SOURCE_JOINS}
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
        route_color = None
        for kind in ClassificationKind:
            icon_column = (
                "label.icon" if kind == ClassificationKind.CATEGORY else "NULL"
            )
            color_column = (
                "label.color" if kind == ClassificationKind.CATEGORY else "NULL"
            )
            linked_labels = connection.execute(
                f"SELECT label.name, {icon_column}, {color_column} "
                f"FROM activity_{kind} AS link "
                f"JOIN {kind} AS label ON label.id = link.{kind}_id "
                "WHERE link.activity_id = ? ORDER BY label.name_key, label.id",
                (activity_id,),
            ).fetchall()
            labels[kind.value] = [label for label, _, _ in linked_labels]
            if kind == ClassificationKind.CATEGORY:
                for label, raw_icon, raw_color in linked_labels:
                    if icon := category_icon(raw_icon):
                        icons[label] = icon
                    if route_color is None:
                        route_color = category_color(raw_color)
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
        if route_color:
            file["route_color"] = route_color
        files.append(file)
    return files


def activity_detail(
    connection: Connection, activity_id: str, zone: tzinfo, today: date
) -> GPXFile | None:
    """Read one activity independently of the current list and map filters."""
    if not ensure_activity_metrics(connection, activity_id):
        return None
    filters: ActivityFilters = {
        "search": "",
        "groups": {kind: [] for kind in ClassificationKind},
        "missing": set(),
        "rating": None,
        "favorite": False,
        "period": "all",
        "anchor": None,
        "start": None,
        "end": None,
    }
    rows, _ = _select_activities(
        connection, filters, None, zone, today, 1, activity_id=activity_id
    )
    return _activity_files(connection, rows, zone)[0] if rows else None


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
    if recorded_calendar:
        for file, row in zip(files, rows[:GPX_PAGE_SIZE], strict=True):
            file["effective_order"] = (row[-2], str(row[-1]), str(row[0]))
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


MAP_ACTIVITY_LIMIT = 200
MAP_POINT_LIMIT = 60_000
DETAIL_POINTS_PER_ACTIVITY = 4_000
FOCUSED_ROUTE_TOLERANCE_M = 2.0
MAP_INPUT_LIMIT = 600_000
MAP_SPEED_BOUND_VERSION = SPEED_ALGORITHM_VERSION
# Tolerance multiplier and total drawing budget for the owner's chosen detail.
MAP_QUALITY_LEVELS = {
    "fast": (4.0, 20_000),
    "balanced": (1.0, MAP_POINT_LIMIT),
    "high": (0.5, MAP_POINT_LIMIT),
}

# Center, buffered radius in km, and ground-space simplification tolerance in m.
type MapDetail = tuple[float, float, float, float]


def _detail_bounds(detail: MapDetail) -> DetailBounds:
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
    paths: list[list[Coordinate]], bounds: DetailBounds | None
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


def _library_summary(
    connection: Connection, zone: tzinfo
) -> tuple[int, list[str] | None]:
    """Count the full GPX library and find its effective date range."""
    count, earliest, latest, first_override, last_override = connection.execute(
        f"""
        SELECT count(*), min(recorded), max(recorded),
               min(date_override), max(date_override)
        FROM (
            SELECT CASE WHEN activity.date_override IS NULL
                        THEN COALESCE(metrics.recorded_start_us, first.recorded_at_us)
                   END AS recorded,
                activity.date_override
            {_ACTIVITY_SOURCE_JOINS}
            WHERE source.format IN ('gpx', 'tcx', 'fit')
        )
        """
    ).fetchone()
    dates = [value for value in (first_override, last_override) if value is not None]
    dates.extend(
        recorded_date(value, zone) for value in (earliest, latest) if value is not None
    )
    return count, [min(dates)[:7], max(dates)[:7]] if dates else None


def _map_date_months(
    connection: Connection, filters: ActivityFilters, zone: tzinfo
) -> list[str]:
    """List effective months before applying the date range or geometry limit."""
    clauses, values = _predicates(filters)
    where = " AND ".join(["source.format IN ('gpx', 'tcx', 'fit')", *clauses])
    months: set[str] = set()
    connection.create_function(
        "trackatlas_contains", 3, _activity_contains, deterministic=True
    )
    try:
        for override, recorded in connection.execute(
            f"""
            SELECT activity.date_override,
                   COALESCE(metrics.recorded_start_us, first.recorded_at_us)
            {_ACTIVITY_SOURCE_JOINS}
            WHERE {where}
            """,
            values,
        ):
            if override is not None:
                months.add(override[:7])
            elif recorded is not None:
                months.add(recorded_date(recorded, zone)[:7])
    finally:
        connection.create_function("trackatlas_contains", 3, None)
    return sorted(months)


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


def _reliable_map_paths(rows: list[TimedMapPoint]) -> list[list[Coordinate]]:
    """Apply display-only gap screening independently to each original segment."""
    return [
        [(point[2], point[3]) for point in path]
        for path in _reliable_map_point_paths(rows)
    ]


def _reliable_map_point_paths(
    rows: list[TimedMapPoint],
) -> list[list[TimedMapPoint]]:
    """Keep source timestamps available while screening map display paths."""
    paths: list[list[TimedMapPoint]] = []
    for _, segment in groupby(rows, key=lambda point: point[:2]):
        segment_rows = list(segment)
        points = [
            Point(latitude, longitude, None, recorded_at_us)
            for _, _, latitude, longitude, recorded_at_us in segment_rows
        ]
        source_rows = {
            id(point): row for point, row in zip(points, segment_rows, strict=True)
        }
        paths.extend(
            [
                [source_rows[id(point)] for point in path]
                for path in reliable_display_paths([points])
            ]
        )
    return paths


def _matched_source_points(
    connection: Connection,
    activity_id: str,
    matches: dict[SegmentKey, list[list[Coordinate]]],
    budget: int,
) -> tuple[list[TimedMapPoint], bool]:
    """Read timed originals so road-match fallbacks can be screened too."""
    rows: list[TimedMapPoint] = []
    for track_index, segment_index in matches:
        remaining = budget - len(rows)
        segment_rows = connection.execute(
            """
            SELECT track_index, segment_index, latitude, longitude, recorded_at_us
            FROM activity_point
            WHERE activity_id = ? AND track_index = ? AND segment_index = ?
            ORDER BY point_index LIMIT ?
            """,
            (activity_id, track_index, segment_index, remaining + 1),
        ).fetchall()
        if len(segment_rows) > remaining:
            return rows, True
        rows.extend(segment_rows)
    return rows, False


def _road_match_display_paths(
    connection: Connection,
    activity_id: str,
    matches: dict[SegmentKey, list[list[Coordinate]]],
    source_rows: list[TimedMapPoint],
    cache_rows: list[tuple[str, int, int, int, int]],
) -> list[list[Coordinate]]:
    """Replace a matched segment with screened source paths when needed."""
    if not matches:
        return []
    source_segments = {
        key: list(segment)
        for key, segment in groupby(source_rows, key=lambda point: point[:2])
    }
    screened = {
        (track, segment): bool(has_gaps)
        for track, segment, has_gaps in connection.execute(
            """
            SELECT track_index, segment_index, has_gaps
            FROM activity_road_screen_cache
            WHERE activity_id = ? AND version = ?
            """,
            (activity_id, DISPLAY_PATH_ALGORITHM_VERSION),
        )
    }
    paths = []
    for key, matched_paths in matches.items():
        segment_rows = source_segments.get(key)
        if segment_rows and screened.get(key) is not False:
            source_paths = _reliable_map_paths(segment_rows)
            source_edge_count = len(segment_rows) - 1
            display_edge_count = sum(len(path) - 1 for path in source_paths)
            has_gaps = display_edge_count < source_edge_count
            if key not in screened:
                cache_rows.append(
                    (activity_id, *key, DISPLAY_PATH_ALGORITHM_VERSION, int(has_gaps))
                )
            if has_gaps:
                paths.extend(source_paths)
                continue
        paths.extend(matched_paths)
    return paths


def _viewport_points(
    connection: Connection,
    activity_id: str,
    segments: list[SegmentKey],
    budget: int,
    *,
    timed: bool,
) -> tuple[list[TimedMapPoint], bool]:
    """Read only intersecting segment ranges through the point primary key."""
    timestamp = "recorded_at_us" if timed else "NULL"
    statement = f"""
        SELECT track_index, segment_index, latitude, longitude, {timestamp}
        FROM activity_point
        WHERE activity_id = ? AND track_index = ? AND segment_index = ?
        ORDER BY point_index LIMIT ?
    """
    points: list[TimedMapPoint] = []
    for track, segment in segments:
        points.extend(
            connection.execute(
                statement, (activity_id, track, segment, budget - len(points) + 1)
            )
        )
        if len(points) > budget:
            points.pop()
            return points, True
    return points, False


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
    for segment in _reliable_map_point_paths(rows):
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


def _speed_matching_ids(
    connection: Connection, activity_ids: list[str], speed_range: tuple[int, int]
) -> tuple[set[str], bool]:
    """Find activities with matching recorded legs within the map input budget."""
    matching: set[str] = set()
    remaining = MAP_INPUT_LIMIT
    truncated = False
    for index, activity_id in enumerate(activity_ids):
        budget = remaining // (len(activity_ids) - index)
        if budget < 2:
            truncated = True
            break
        points, limited = _timed_map_points(connection, activity_id, budget)
        remaining -= len(points)
        truncated |= limited
        if _speed_paths(points, speed_range):
            matching.add(activity_id)
    return matching, truncated


def _map_peak_kmh(rows: list[TimedMapPoint]) -> float | None:
    # Use normalized, unsimplified samples. Quality hints are only available
    # when the speed card analyzes the original GPX.
    points = (
        (Point(lat, lon, None, instant) for _, _, lat, lon, instant in segment)
        for _, segment in groupby(rows, key=lambda point: point[:2])
    )
    top = analyze_speed(points).diagnostics["filtered_top_mps"]
    return top * 3.6 if top is not None else None


class AttachedSource(TypedDict):
    id: str
    filename: str


class FitDurations(TypedDict, total=False):
    elapsed_s: float
    moving_s: float


def _recording_details(
    content: bytes, ordinal: int, source_format: str, fit_durations: FitDurations
) -> TCXDetails:
    if source_format == "fit":
        recording = parse_fit(content, sensor_ordinal=ordinal)[ordinal]
        if recording.recorded_elapsed_s is not None:
            fit_durations.setdefault("elapsed_s", recording.recorded_elapsed_s)
        if recording.fit_moving_time_s is not None:
            fit_durations.setdefault("moving_s", recording.fit_moving_time_s)
        details = recording_details(recording)
    else:
        details = tcx_details(content, ordinal)
    if "reported_top_speed_mps" in details:
        details["reported_top_speed_format"] = source_format.upper()
    return details


def _fill_missing_recording_details(
    primary: TCXDetails, supplemental: TCXDetails, filename: str
) -> None:
    """Keep primary measurements and each supplemental chart's own clock."""
    added_measurements: set[str] = set()
    timing: RecordingTiming = {"duration_s": supplemental["duration_s"]}
    if "time_origin_us" in supplemental:
        timing["time_origin_us"] = supplemental["time_origin_us"]
    if "timer_intervals_us" in supplemental:
        timing["timer_intervals_us"] = supplemental["timer_intervals_us"]
    if "timer_duration_s" in supplemental:
        timing["timer_duration_s"] = supplemental["timer_duration_s"]
    if "chart_intervals_us" in supplemental:
        timing["chart_intervals_us"] = supplemental["chart_intervals_us"]
    for key, sensor in supplemental["sensors"].items():
        if key not in primary["sensors"]:
            added_measurements.update((f"{key}.average", f"{key}.maximum"))
            primary["sensors"][key] = {
                **sensor,
                "timing": timing,
                "source_filename": filename,
            }
    if not primary["laps"]:
        primary["laps"] = supplemental["laps"]
    if "device_name" in supplemental:
        primary.setdefault("device_name", supplemental["device_name"])
    for measurement in (
        "reported_top_speed_mps",
        "active_calories",
        "total_calories",
        "estimated_active_calories",
        "average_temperature_c",
    ):
        if measurement not in primary:
            added_measurements.add(measurement)
    if (
        "reported_top_speed_mps" in supplemental
        and "reported_top_speed_mps" not in primary
    ):
        primary["reported_top_speed_mps"] = supplemental["reported_top_speed_mps"]
        primary["reported_top_speed_format"] = supplemental["reported_top_speed_format"]
    if "active_calories" in supplemental:
        primary.setdefault("active_calories", supplemental["active_calories"])
    if "total_calories" in supplemental:
        primary.setdefault("total_calories", supplemental["total_calories"])
    if "active_calories" in primary:
        primary.pop("estimated_active_calories", None)
        primary.get("measurement_sources", {}).pop("estimated_active_calories", None)
    elif "estimated_active_calories" in supplemental and primary.get(
        "total_calories"
    ) == supplemental.get("total_calories"):
        primary.setdefault(
            "estimated_active_calories", supplemental["estimated_active_calories"]
        )
    if "average_temperature_c" in supplemental:
        primary.setdefault(
            "average_temperature_c", supplemental["average_temperature_c"]
        )
    for measurement, source in supplemental.get("measurement_sources", {}).items():
        if measurement in added_measurements and (
            "." in measurement or measurement in primary
        ):
            primary.setdefault("measurement_sources", {})[measurement] = source


class ActivitySpeeds(TypedDict):
    """Derived speeds in km/h, unknown when recorded coverage is insufficient."""

    moving_average_kmh: float | None
    top_speed_kmh: float | None
    diagnostics: SpeedDiagnostics
    moving_time_s: NotRequired[float | None]
    fit_elapsed_s: NotRequired[float]
    speed_legs: NotRequired[list[tuple[float, float, float, float, float, float]]]
    speed_profile: NotRequired[SpeedProfile | None]
    elevation: NotRequired[ElevationResult | None]
    tcx: NotRequired[TCXDetails]
    attached_sources: NotRequired[list[AttachedSource]]


def activity_detail_metrics(
    connection: Connection, activity_id: str, *, include_gradient: bool
) -> ActivitySpeeds | None:
    """Load the selected activity's metrics and any recorded TCX sensor data."""
    result = activity_speeds(
        connection,
        activity_id,
        include_gradient=include_gradient,
        include_moving_time=include_gradient,
    )
    if result is None or not include_gradient:
        return result
    fit_durations: FitDurations = {}
    member = connection.execute(
        """
        SELECT document.content, member.ordinal, source.format
        FROM activity_tcx_member AS member
        JOIN activity_tcx_document AS document USING (digest)
        JOIN activity_source AS source USING (activity_id)
        WHERE member.activity_id = ?
        """,
        (activity_id,),
    ).fetchone()
    if member is not None:
        content, ordinal, source_format = member
        result["tcx"] = _recording_details(
            content, ordinal, source_format, fit_durations
        )
    attachments = connection.execute(
        """
        SELECT document.id, document.filename, source.ordinal, source.format,
               CASE WHEN source.format <> 'gpx' THEN document.content END
        FROM activity_attached_source AS source
        JOIN activity_attached_document AS document ON document.id = source.document_id
        WHERE source.activity_id = ?
        ORDER BY CASE source.format WHEN 'fit' THEN 0 WHEN 'tcx' THEN 1 ELSE 2 END,
                 document.id
        """,
        (activity_id,),
    ).fetchall()
    if attachments:
        result["attached_sources"] = [
            {"id": document, "filename": filename}
            for document, filename, _, _, _ in attachments
        ]
    for _, filename, ordinal, source_format, content in attachments:
        if content is None:
            continue
        primary = result.setdefault(
            "tcx", {"duration_s": 0.0, "sensors": {}, "laps": []}
        )
        _fill_missing_recording_details(
            primary,
            _recording_details(content, ordinal, source_format, fit_durations),
            filename,
        )
    if "elapsed_s" in fit_durations:
        result["fit_elapsed_s"] = fit_durations["elapsed_s"]
    if "moving_s" in fit_durations:
        result["moving_time_s"] = fit_durations["moving_s"]
    return result


def _activity_elevation(
    connection: Connection,
    activity_id: str,
    segments: list[list[Point]] | None = None,
) -> ElevationResult | None:
    cached = connection.execute(
        """
        SELECT algorithm_version, result FROM activity_elevation_cache
        WHERE activity_id = ?
        """,
        (activity_id,),
    ).fetchone()
    if cached is not None and cached[0] == ELEVATION_ALGORITHM_VERSION:
        return cast(ElevationResult | None, loads(cached[1]))

    if segments is None:
        segments = read_activity_segments(connection, activity_id)
        if segments is None:
            raise ValueError("Activity disappeared while calculating elevation")
    result = calculate_elevation(segments)
    with connection:
        connection.execute(
            """
            INSERT INTO activity_elevation_cache
                (activity_id, algorithm_version, result)
            VALUES (?, ?, ?)
            ON CONFLICT(activity_id) DO UPDATE SET
                algorithm_version = excluded.algorithm_version,
                result = excluded.result
            """,
            (activity_id, ELEVATION_ALGORITHM_VERSION, dumps(result)),
        )
    return result


def activity_speeds(
    connection: Connection,
    activity_id: str,
    config: SpeedConfig = SpeedConfig(),
    *,
    include_gradient: bool = False,
    include_moving_time: bool = False,
) -> ActivitySpeeds | None:
    """Cache analysis by immutable source identity, algorithm and parameters."""
    key = dumps((SPEED_ALGORITHM_VERSION, config.max_gap_s, config.window_s))
    cached = connection.execute(
        "SELECT result FROM activity_speed_cache "
        "WHERE activity_id = ? AND config_key = ?",
        (activity_id, key),
    ).fetchone()
    if cached is not None:
        cached_result = cast(ActivitySpeeds, loads(cached[0]))
    else:
        cached_result = None
    if cached_result is not None and (
        not include_moving_time or "moving_time_s" in cached_result
    ):
        cached_speeds: ActivitySpeeds = {
            "moving_average_kmh": cached_result["moving_average_kmh"],
            "top_speed_kmh": cached_result["top_speed_kmh"],
            "diagnostics": cached_result["diagnostics"],
        }
        if include_moving_time:
            cached_speeds["moving_time_s"] = cached_result["moving_time_s"]
        if not include_gradient:
            return cached_speeds
        segments = read_activity_segments(connection, activity_id)
        if segments is None:
            return None
        average = cached_speeds["moving_average_kmh"]
        cached_speeds["speed_legs"], cached_speeds["speed_profile"] = (
            speed_visualizations(
                segments,
                average / 3.6 if average is not None else None,
                config,
                include_profile=True,
            )
        )
        cached_speeds["elevation"] = _activity_elevation(
            connection,
            activity_id,
            segments,
        )
        return cached_speeds
    original = None if include_gradient else read_original_gpx(connection, activity_id)
    gradient_segments = None
    if original is not None:
        analysis = analyze_gpx_speed(original, config)
    else:
        segments = read_activity_segments(connection, activity_id)
        if segments is None:
            return None
        analysis = analyze_speed(segments, config)
        if include_gradient:
            gradient_segments = segments
    average = analysis.moving_average_mps
    top = analysis.diagnostics["filtered_top_mps"]
    result: ActivitySpeeds = {
        "moving_average_kmh": average * 3.6 if average is not None else None,
        "top_speed_kmh": top * 3.6 if top is not None else None,
        "diagnostics": analysis.diagnostics,
    }
    moving_time = (
        analysis.moving_time_s if analysis.diagnostics["segment_count"] > 0 else None
    )
    if include_moving_time:
        result["moving_time_s"] = moving_time
    if gradient_segments is not None:
        result["speed_legs"], result["speed_profile"] = speed_visualizations(
            gradient_segments,
            average,
            config,
            include_profile=True,
        )
        result["elevation"] = _activity_elevation(
            connection,
            activity_id,
            gradient_segments,
        )
    cached_result = {
        "moving_average_kmh": result["moving_average_kmh"],
        "top_speed_kmh": result["top_speed_kmh"],
        "diagnostics": result["diagnostics"],
        "moving_time_s": moving_time,
    }
    with connection:
        connection.execute(
            """
            INSERT INTO activity_speed_cache VALUES (?, ?, ?)
            ON CONFLICT(activity_id) DO UPDATE SET
                config_key = excluded.config_key, result = excluded.result
            """,
            (activity_id, key, dumps(cached_result)),
        )
    return result


def _map_speed_bounds(
    connection: Connection, activity_ids: list[str]
) -> dict[str, object]:
    fastest = None
    remaining = MAP_INPUT_LIMIT
    limited = False
    updates: list[tuple[str, int, int, int, float | None]] = []
    for index, activity_id in enumerate(activity_ids):
        budget = remaining // (len(activity_ids) - index)
        if budget < 2:
            limited = True
            break
        cached = connection.execute(
            """
            SELECT point_count, scan_budget, max_kmh FROM activity_map_speed_bound
            WHERE activity_id = ? AND version = ? AND point_count <= ?
                AND scan_budget IN (0, ?)
            """,
            (activity_id, MAP_SPEED_BOUND_VERSION, budget, budget),
        ).fetchone()
        if cached is not None:
            count, scan_cap, peak = cached
            limited |= bool(scan_cap)
        else:
            rows, truncated = _timed_map_points(connection, activity_id, budget)
            limited |= truncated
            count = len(rows)
            peak = _map_peak_kmh(rows)
            updates.append(
                (
                    activity_id,
                    MAP_SPEED_BOUND_VERSION,
                    count,
                    budget if truncated else 0,
                    peak,
                )
            )
        remaining -= count
        if peak is not None and (fastest is None or peak > fastest):
            fastest = peak
    if updates:
        with connection:
            connection.executemany(
                """
                INSERT INTO activity_map_speed_bound VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(activity_id) DO UPDATE SET version = excluded.version,
                    point_count = excluded.point_count,
                    scan_budget = excluded.scan_budget,
                    max_kmh = excluded.max_kmh
                """,
                updates,
            )
    return {
        "speed_max": ceil(fastest) if fastest is not None else None,
        "truncated": limited,
    }


type MapCacheKey = tuple[
    ActivityFilters,
    tzinfo,
    date,
    bool,
    MapDetail | None,
    bool,
    str,
    int,
    int,
    int,
    int,
    tuple[float, int],
]


class MapResultCache:
    """Keep the two most recent map results only while their vault is unlocked."""

    def __init__(self) -> None:
        self._connection: Connection | None = None
        self._revision: tuple[int, int] | None = None
        self._entries: list[tuple[MapCacheKey, dict[str, object]]] = []

    def clear(self) -> None:
        """Discard private cached results and their connection."""
        self._connection = None
        self._revision = None
        self._entries.clear()

    @staticmethod
    def _database_revision(connection: Connection) -> tuple[int, int]:
        (data_version,) = connection.execute("PRAGMA data_version").fetchone()
        return connection.total_changes, data_version

    def get(self, connection: Connection, key: MapCacheKey) -> dict[str, object] | None:
        """Return a detached result only when no database changes occurred."""
        if connection.in_transaction:
            self.clear()
            return None
        revision = self._database_revision(connection)
        if self._connection is not connection or self._revision != revision:
            self.clear()
            self._connection = connection
            self._revision = revision
        for index, (saved_key, result) in enumerate(self._entries):
            if saved_key == key:
                self._entries.append(self._entries.pop(index))
                return deepcopy(result)
        return None

    def put(
        self, connection: Connection, key: MapCacheKey, result: dict[str, object]
    ) -> None:
        """Keep bounded results, unless another connection changed the vault."""
        if connection.in_transaction:
            self.clear()
            return
        revision = self._database_revision(connection)
        if (
            self._connection is not connection
            or self._revision is None
            or self._revision[1] != revision[1]
        ):
            self.clear()
            return
        if self._revision != revision:
            self._entries.clear()
        self._revision = revision
        self._entries.append((deepcopy(key), deepcopy(result)))
        if len(self._entries) > 2:
            self._entries.pop(0)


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
    date_months: bool = False,
    focus_activity_id: str | None = None,
    cache: MapResultCache | None = None,
) -> dict[str, object]:
    """Start at the newest filtered activity, independently of list pagination."""
    if date_months:
        return {"date_months": _map_date_months(connection, filters, zone)}
    cache_key: MapCacheKey | None = None
    if cache is not None and not speed_bounds and focus_activity_id is None:
        cache_key = (
            filters,
            zone,
            today,
            heatmap,
            detail,
            use_road_matches,
            quality,
            MAP_ACTIVITY_LIMIT,
            MAP_INPUT_LIMIT,
            DETAIL_POINTS_PER_ACTIVITY,
            OVERVIEW_POINTS_PER_ACTIVITY,
            MAP_QUALITY_LEVELS[quality],
        )
        if (cached := cache.get(connection, cache_key)) is not None:
            return cached
    matching, _ = _select_activities(
        connection, filters, None, zone, today, MAP_ACTIVITY_LIMIT
    )
    rows = matching[:MAP_ACTIVITY_LIMIT]
    if speed_bounds:
        return _map_speed_bounds(connection, [row[1] for row in rows])
    speed_range = filters.get("speed_range")
    speed_scan_limited = False
    if speed_range is not None and not heatmap:
        matching_ids, speed_scan_limited = _speed_matching_ids(
            connection, [row[1] for row in rows], speed_range
        )
        rows = [row for row in rows if row[1] in matching_ids]
    distance = [row[7] for row in rows if row[7] is not None]
    duration = [row[8] for row in rows if row[8] is not None]
    library_count, month_bounds = _library_summary(connection, zone)
    result: dict[str, object] = {
        "activity_count": len(rows),
        "library_count": library_count,
        "month_bounds": month_bounds,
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
        DETAIL_POINTS_PER_ACTIVITY if detail else OVERVIEW_POINTS_PER_ACTIVITY,
        budget // max(1, len(files)),
    )
    if focus_activity_id is not None:
        focused_rows, _ = _select_activities(
            connection,
            filters,
            None,
            zone,
            today,
            1,
            activity_id=focus_activity_id,
        )
        if not focused_rows:
            result["_focus_matched"] = False
            return result
        if speed_range is not None and not heatmap:
            focused_ids, limited = _speed_matching_ids(
                connection, [focused_rows[0][1]], speed_range
            )
            speed_scan_limited |= limited
            if focused_rows[0][1] not in focused_ids:
                result["_focus_matched"] = False
                result["truncated"] = speed_scan_limited
                result["_speed_no_match"] = not limited
                return result
        focused_file = _activity_files(connection, focused_rows[:1], zone)[0]
        geometry = activity_map(
            connection,
            [focused_file],
            min(DETAIL_POINTS_PER_ACTIVITY, budget),
            use_road_matches=use_road_matches,
            focused=True,
            tolerance_scale=tolerance_scale,
            speed_range=speed_range if heatmap else None,
        )
        result["routes"] = geometry["routes"]
        result["truncated"] = geometry["truncated"] or speed_scan_limited
        result["_focus_matched"] = True
        return result

    geometry = activity_map(
        connection,
        files,
        points_per_activity,
        detail,
        use_road_matches,
        tolerance_scale=tolerance_scale,
        speed_range=speed_range if heatmap else None,
    )
    result["truncated"] = geometry["truncated"] or speed_scan_limited
    if heatmap:
        heat = []
        for paths in geometry["routes"].values():
            moving_paths = [
                path for path in paths if any(point != path[0] for point in path[1:])
            ]
            if moving_paths:
                heat.append(moving_paths)
        result["heat"] = heat
        if cache is not None and cache_key is not None:
            cache.put(connection, cache_key, result)
        return result

    result["routes"] = geometry["routes"]
    colors = {
        file["id"]: file["route_color"] for file in files if "route_color" in file
    }
    if colors:
        result["route_colors"] = colors
    if cache is not None and cache_key is not None:
        cache.put(connection, cache_key, result)
    return result


class RouteGeometry(TypedDict):
    routes: dict[str, list[list[Coordinate]]]
    truncated: bool


def activity_map(
    connection: Connection,
    files: list[GPXFile],
    point_limit: int = OVERVIEW_POINTS_PER_ACTIVITY,
    detail: MapDetail | None = None,
    use_road_matches: bool = False,
    *,
    focused: bool = False,
    tolerance_scale: float = 1.0,
    speed_range: tuple[int, int] | None = None,
) -> RouteGeometry:
    """Read bounded display geometry without exporting source bytes or timestamps."""
    routes: dict[str, list[list[Coordinate]]] = {}
    truncated = False
    remaining_input = MAP_INPUT_LIMIT
    bounds = _detail_bounds(detail) if detail else None
    tolerance = OVERVIEW_TOLERANCE_M
    if detail is not None:
        tolerance = detail[3]
    elif focused:
        # A selected route needs its bends before the map fits the whole path.
        tolerance = FOCUSED_ROUTE_TOLERANCE_M
    tolerance *= tolerance_scale
    cache_overview = detail is None and not use_road_matches and speed_range is None
    overview_rows: list[CachedOverview] = []
    road_screen_rows: list[tuple[str, int, int, int, int]] = []
    candidates = (
        visible_segments(connection, [file["id"] for file in files], bounds)
        if bounds is not None and (not use_road_matches or speed_range is not None)
        else None
    )
    if candidates is not None:
        files = [file for file in files if file["id"] in candidates]
    for index, file in enumerate(files):
        activity_id = file["id"]
        # Leave room for later activities even if an earlier road shape is dense.
        input_budget = remaining_input // (len(files) - index)
        if input_budget < 2:
            truncated = True
            break
        if cache_overview:
            cached = connection.execute(
                """
                SELECT source_point_count, input_budget, output_budget, geometry
                FROM activity_overview
                WHERE activity_id = ? AND tolerance_m = ? AND version = ?
                    AND vertex_count <= ? AND source_point_count <= ?
                    AND input_budget IN (0, ?) AND output_budget IN (0, ?)
                """,
                (
                    activity_id,
                    tolerance,
                    OVERVIEW_VERSION,
                    point_limit,
                    input_budget,
                    input_budget,
                    point_limit,
                ),
            ).fetchone()
            if cached is not None:
                source_point_count, input_cap, output_cap, encoded = cached
                truncated |= bool(input_cap or output_cap)
                # Charge the original input size so cold and warm budgets match.
                remaining_input -= source_point_count
                if paths := loads(encoded):
                    routes[activity_id] = [
                        [(lat, lon) for lat, lon in path] for path in paths
                    ]
                continue
        input_limited = False
        segments = candidates[activity_id] if candidates is not None else None
        if speed_range is not None:
            timed_points, input_limited = (
                _timed_map_points(connection, activity_id, input_budget)
                if segments is None
                else _viewport_points(
                    connection, activity_id, segments, input_budget, timed=True
                )
            )
            remaining_input -= len(timed_points)
            paths = _speed_paths(timed_points, speed_range)
        elif segments is not None:
            timed_points, input_limited = _viewport_points(
                connection, activity_id, segments, input_budget, timed=True
            )
            if input_limited:
                rows = _overview_points(connection, activity_id, input_budget, segments)
            else:
                rows = timed_points
            remaining_input -= len(rows)
            paths = _reliable_map_paths(rows)
        else:
            matches = (
                read_road_matches(connection, activity_id) if use_road_matches else {}
            )
            matched_points = sum(
                len(path) for matched in matches.values() for path in matched
            )
            matched_source_points: list[TimedMapPoint] = []
            source_limited = False
            if matches and matched_points <= input_budget:
                matched_source_points, source_limited = _matched_source_points(
                    connection,
                    activity_id,
                    matches,
                    input_budget - matched_points,
                )
            rows = []
            matched_input = matched_points + len(matched_source_points)
            if not source_limited and matched_input <= input_budget:
                rows = connection.execute(
                    """
                    SELECT track_index, segment_index, latitude, longitude,
                           recorded_at_us
                    FROM activity_point AS point
                    WHERE activity_id = ? AND (NOT ? OR NOT EXISTS (
                        SELECT 1 FROM activity_road_match AS matched
                        WHERE matched.activity_id = point.activity_id
                            AND matched.track_index = point.track_index
                            AND matched.segment_index = point.segment_index
                    ))
                    ORDER BY track_index, segment_index, point_index LIMIT ?
                    """,
                    (activity_id, bool(matches), input_budget - matched_input + 1),
                ).fetchall()
            if (
                source_limited
                or matched_input + len(rows) > input_budget
                or matched_points > input_budget
            ):
                # A prefix can omit the visible part of a long recording. Fall back
                # to a bounded overview of the original across its entire length.
                paths = []
                rows = _overview_points(connection, activity_id, input_budget)
                remaining_input -= len(rows)
                input_limited = True
                paths.extend(_reliable_map_paths(rows))
            else:
                remaining_input -= matched_input + len(rows)
                paths = _road_match_display_paths(
                    connection,
                    activity_id,
                    matches,
                    matched_source_points,
                    road_screen_rows,
                )
                paths.extend(_reliable_map_paths(rows))
        # Clip before allocating the output budget. Out-of-view portions must
        # not force visible road bends back to a coarse whole-track overview.
        visible = _visible_paths(paths, bounds)
        simplified, limited = simplify_paths(visible, tolerance, point_limit)
        if simplified:
            routes[activity_id] = simplified
        truncated |= input_limited or limited
        if cache_overview:
            overview_rows.append(
                overview_row(
                    activity_id,
                    tolerance,
                    len(rows),
                    simplified,
                    input_budget=input_budget if input_limited else 0,
                    output_budget=point_limit if limited else 0,
                )
            )
    if overview_rows or road_screen_rows:
        with connection:
            store_overviews(connection, overview_rows)
            connection.executemany(
                """
                INSERT INTO activity_road_screen_cache VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(activity_id, track_index, segment_index) DO UPDATE SET
                    version = excluded.version, has_gaps = excluded.has_gaps
                """,
                road_screen_rows,
            )
    return {"routes": routes, "truncated": truncated}


def _overview_points(
    connection: Connection,
    activity_id: str,
    budget: int,
    segments: list[SegmentKey] | None = None,
) -> list[TimedMapPoint]:
    """Read a bounded original overview, keeping both ends of each segment."""
    sources = "activity_point AS point"
    scope = "point.activity_id = ?"
    parameters: tuple[object, ...] = (activity_id,)
    if segments is not None:
        sources = "json_each(?) AS segment CROSS JOIN activity_point AS point"
        scope += (
            " AND point.track_index = json_extract(segment.value, '$[0]')"
            " AND point.segment_index = json_extract(segment.value, '$[1]')"
        )
        parameters = (dumps(segments), activity_id)
    (count,) = connection.execute(
        f"SELECT count(*) FROM {sources} WHERE {scope}", parameters
    ).fetchone()
    stride = max(1, (2 * count + budget - 1) // budget)
    return connection.execute(
        f"""
        SELECT track_index, segment_index, latitude, longitude, recorded_at_us
        FROM {sources}
        WHERE {scope} AND (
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
        (*parameters, stride, budget),
    ).fetchall()
