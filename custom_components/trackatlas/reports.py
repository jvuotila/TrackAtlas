"""On-demand equipment and tag usage reports for the encrypted activity vault."""

from datetime import date, tzinfo
from sqlite3 import Connection
from typing import Literal, NotRequired, TypedDict

from .activity_query import (
    ActivityFilters,
    _activity_elevation,
    _select_activities,
    activity_speeds,
)
from .classifications import ClassificationKind
from .gpx import recorded_date
from .storage import GPX_PAGE_SIZE, ensure_activity_metrics

ReportMode = Literal["year", "month"]
ReportKind = Literal["equipment", "tag", "highlights"]
HighlightMetric = Literal["distance", "speed", "duration", "elevation"]


class ReportAmounts(TypedDict):
    """Known measurements and their coverage within a group of activities."""

    activity_count: int
    distance_m: float | None
    distance_count: int
    moving_time_s: float | None
    moving_time_count: int


class ReportRow(ReportAmounts):
    """One classification, or the unassigned group when its id is null."""

    id: str | None
    name: str | None
    value: NotRequired[float | None]
    activity_id: NotRequired[str | None]
    activity_name: NotRequired[str | None]


class ReportLabel(TypedDict):
    """A classification available to a report filter."""

    id: str
    name: str


class UsageReport(TypedDict):
    """A single period and the nonempty periods available under the filter."""

    categories: list[ReportLabel]
    tags: list[ReportLabel]
    equipment_options: list[ReportLabel]
    category: str | None
    tag: str | None
    equipment: str | None
    years: list[str]
    months: list[str]
    periods: list[str]
    period: str | None
    undated_count: int
    totals: ReportAmounts
    rows: list[ReportRow]


def _empty_amounts() -> ReportAmounts:
    return {
        "activity_count": 0,
        "distance_m": None,
        "distance_count": 0,
        "moving_time_s": None,
        "moving_time_count": 0,
    }


def _add(amounts: ReportAmounts, distance: float | None, moving: float | None) -> None:
    amounts["activity_count"] += 1
    if distance is not None:
        amounts["distance_m"] = (amounts["distance_m"] or 0) + distance
        amounts["distance_count"] += 1
    if moving is not None:
        amounts["moving_time_s"] = (amounts["moving_time_s"] or 0) + moving
        amounts["moving_time_count"] += 1


def usage_report(
    connection: Connection,
    zone: tzinfo,
    today: date,
    mode: ReportMode,
    kind: ReportKind,
    category: str | None,
    tag: str | None,
    requested_period: str | None,
    equipment: str | None = None,
    metric: HighlightMetric | None = None,
) -> UsageReport:
    """Aggregate current activity data, calculating moving time only on request."""
    if kind not in ("equipment", "tag", "highlights"):
        raise ValueError("Invalid report kind")
    if kind == "highlights" and (
        mode != "year"
        or requested_period == "all"
        or category is not None
        or tag is not None
        or equipment is not None
        or metric not in ("distance", "speed", "duration", "elevation")
    ):
        raise ValueError("Invalid highlights filters")
    categories: list[ReportLabel] = [
        {"id": item_id, "name": name}
        for item_id, name in connection.execute(
            "SELECT id, name FROM category ORDER BY name_key, id"
        )
    ]
    tags: list[ReportLabel] = [
        {"id": item_id, "name": name}
        for item_id, name in connection.execute(
            "SELECT id, name FROM tag ORDER BY name_key, id"
        )
    ]
    equipment_options: list[ReportLabel] = [
        {"id": item_id, "name": name}
        for item_id, name in connection.execute(
            "SELECT id, name FROM equipment ORDER BY name_key, id"
        )
    ]
    if not categories:
        category = None
    if not tags:
        tag = None
    if not equipment_options:
        equipment = None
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
    if category:
        filters["groups"][ClassificationKind.CATEGORY] = [category]
    if tag:
        filters["groups"][ClassificationKind.TAG] = [tag]
    if equipment:
        filters["groups"][ClassificationKind.EQUIPMENT] = [equipment]

    activities: dict[str, list[tuple[str, str]]] = {}
    undated_count = 0
    cursor: tuple[int, int, int] | None = None
    while True:
        rows, _ = _select_activities(
            connection, filters, cursor, zone, today, GPX_PAGE_SIZE
        )
        for row in rows[:GPX_PAGE_SIZE]:
            override, recorded = row[10], row[11]
            effective = override or (
                recorded_date(recorded, zone) if recorded is not None else None
            )
            if effective is None:
                undated_count += 1
                continue
            key = effective[:7]
            activities.setdefault(key, []).append((row[1], row[3] or row[2]))
        if len(rows) <= GPX_PAGE_SIZE:
            break
        last = rows[GPX_PAGE_SIZE - 1]
        cursor = (last[-2], last[-1], last[0])

    months = sorted(activities, reverse=True)
    years = sorted({month[:4] for month in months}, reverse=True)
    periods = years if mode == "year" else months
    current = today.isoformat()[: 4 if mode == "year" else 7]
    earlier = [period for period in periods if period <= current]
    selected: str | None
    if mode == "year" and requested_period == "all" and periods:
        selected = "all"
    elif requested_period in periods:
        selected = requested_period
    elif mode == "year":
        selected = periods[0] if periods else None
    else:
        selected = earlier[0] if earlier else periods[0] if periods else None
    totals = _empty_amounts()
    grouped: dict[str | None, ReportRow] = {}
    selected_activities = [
        (activity_id, activity_name)
        for month, activity_items in activities.items()
        if selected
        and (selected == "all" or month == selected or month[:4] == selected)
        for activity_id, activity_name in activity_items
    ]
    for activity_id, activity_name in selected_activities:
        if kind == "highlights":
            links = connection.execute(
                """
                SELECT equipment.id, equipment.name
                FROM activity_equipment AS link
                JOIN equipment ON equipment.id = link.equipment_id
                WHERE link.activity_id = ?
                """,
                (activity_id,),
            ).fetchall()
            if not links:
                continue
            if metric in ("distance", "duration"):
                if not ensure_activity_metrics(connection, activity_id):
                    raise ValueError("Activity disappeared while producing report")
                distance, elapsed = connection.execute(
                    "SELECT distance_m, elapsed_us FROM activity_metrics "
                    "WHERE activity_id = ?",
                    (activity_id,),
                ).fetchone()
                value = distance if metric == "distance" else elapsed
            elif metric == "speed":
                speeds = activity_speeds(connection, activity_id)
                if speeds is None:
                    raise ValueError("Activity disappeared while producing report")
                value = speeds["moving_average_kmh"]
            else:
                elevation = _activity_elevation(connection, activity_id)
                value = elevation["gain_m"] if elevation is not None else None
            for label_id, name in links:
                if label_id not in grouped:
                    grouped[label_id] = {
                        "id": label_id,
                        "name": name,
                        "value": None,
                        "activity_id": None,
                        "activity_name": None,
                        **_empty_amounts(),
                    }
                previous = grouped[label_id].get("value")
                if value is not None and (previous is None or value > previous):
                    grouped[label_id]["value"] = value
                    grouped[label_id]["activity_id"] = activity_id
                    grouped[label_id]["activity_name"] = activity_name
            continue
        if not ensure_activity_metrics(connection, activity_id):
            raise ValueError("Activity disappeared while producing report")
        distance = connection.execute(
            "SELECT distance_m FROM activity_metrics WHERE activity_id = ?",
            (activity_id,),
        ).fetchone()[0]
        speeds = activity_speeds(connection, activity_id, include_moving_time=True)
        if speeds is None:
            raise ValueError("Activity disappeared while producing report")
        moving = speeds["moving_time_s"]
        _add(totals, distance, moving)
        links = connection.execute(
            f"""
            SELECT label.id, label.name
            FROM activity_{kind} AS link
            JOIN {kind} AS label ON label.id = link.{kind}_id
            WHERE link.activity_id = ?
            ORDER BY label.name_key, label.id
            """,
            (activity_id,),
        ).fetchall()
        groups = links if kind == "equipment" else links or [(None, None)]
        for label_id, name in groups:
            if label_id not in grouped:
                grouped[label_id] = {
                    "id": label_id,
                    "name": name,
                    "activity_count": 0,
                    "distance_m": None,
                    "distance_count": 0,
                    "moving_time_s": None,
                    "moving_time_count": 0,
                }
            _add(grouped[label_id], distance, moving)
    return {
        "categories": categories,
        "tags": tags,
        "equipment_options": equipment_options,
        "category": category,
        "tag": tag,
        "equipment": equipment,
        "years": years,
        "months": months,
        "periods": periods,
        "period": selected,
        "undated_count": undated_count,
        "totals": totals,
        "rows": list(grouped.values()),
    }
