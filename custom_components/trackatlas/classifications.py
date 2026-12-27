"""User-managed labels and activity links inside a single encrypted vault."""

from datetime import tzinfo
from enum import StrEnum
from re import fullmatch
from sqlite3 import Connection
from typing import NotRequired, TypedDict
from unicodedata import normalize
from uuid import uuid4

from .gpx import recorded_date

MAX_CLASSIFICATIONS = 200
MAX_ACTIVITY_LINKS = 50
MAX_BULK_ACTIVITIES = 1_000


CATEGORY_ICONS = frozenset(
    {
        "motorcycle",
        "running",
        "walking",
        "hiking",
        "cycle",
        "velomobile",
        "canoe",
        "swim",
        "ski",
        "ice-skate",
        "snowshoe",
        "golf",
        "disc-golf",
    }
)


class ClassificationKind(StrEnum):
    """The only table and link names accepted by classification queries."""

    CATEGORY = "category"
    EQUIPMENT = "equipment"
    TAG = "tag"


class Classification(TypedDict):
    """A named label and the number of activities it is attached to."""

    id: str
    kind: ClassificationKind
    name: str
    usage_count: int
    color: NotRequired[str]
    icon: NotRequired[str]
    last_used_date: NotRequired[str | None]


class ClassificationError(ValueError):
    """A classification operation could not be completed safely."""


def category_color(value: object) -> str | None:
    """Accept opaque six-digit RGB values, including those from older vaults."""
    if isinstance(value, str) and fullmatch(r"#[0-9a-fA-F]{6}", value):
        return value.upper()
    return None


def category_icon(value: object) -> str | None:
    """Accept only identifiers for the icons shipped with the frontend."""
    return value if isinstance(value, str) and value in CATEGORY_ICONS else None


def list_classifications(
    connection: Connection, zone: tzinfo | None = None
) -> list[Classification]:
    """List labels, optionally including equipment's latest effective date."""
    items: list[Classification] = []
    for kind in ClassificationKind:
        appearance = (
            "label.color, label.icon"
            if kind == ClassificationKind.CATEGORY
            else "NULL, NULL"
        )
        for item_id, name, usage_count, raw_color, raw_icon in connection.execute(
            f"""
            SELECT label.id, label.name, COALESCE(usage.count, 0), {appearance}
            FROM {kind} AS label
            LEFT JOIN (
                SELECT {kind}_id AS id, count(*) AS count
                FROM activity_{kind} GROUP BY {kind}_id
            ) AS usage ON usage.id = label.id
            ORDER BY label.name_key LIMIT ?
            """,
            (MAX_CLASSIFICATIONS,),
        ):
            item: Classification = {
                "kind": kind,
                "id": item_id,
                "name": name,
                "usage_count": usage_count,
            }
            if color := category_color(raw_color):
                item["color"] = color
            if icon := category_icon(raw_icon):
                item["icon"] = icon
            items.append(item)
    if zone is not None:
        equipment = {
            item["id"]: item
            for item in items
            if item["kind"] == ClassificationKind.EQUIPMENT
        }
        for item in equipment.values():
            item["last_used_date"] = None
        rows = connection.execute(
            """
            SELECT link.equipment_id, activity.date_override,
                   COALESCE(metrics.recorded_start_us, first.recorded_at_us)
            FROM activity_equipment AS link
            JOIN activity ON activity.id = link.activity_id
            JOIN activity_source AS source
                ON source.activity_id = activity.id
               AND source.format IN ('gpx', 'tcx', 'fit')
            LEFT JOIN activity_metrics AS metrics
                ON metrics.activity_id = activity.id
            LEFT JOIN activity_point AS first
                ON metrics.activity_id IS NULL AND first.activity_id = activity.id
                AND first.track_index = 0 AND first.segment_index = 0
                AND first.point_index = 0
            """
        )
        for equipment_id, override, recorded in rows:
            equipment_item = equipment.get(equipment_id)
            if equipment_item is None:
                continue
            effective = override or (
                recorded_date(recorded, zone) if recorded is not None else None
            )
            previous = equipment_item["last_used_date"]
            if effective is not None and (previous is None or effective > previous):
                equipment_item["last_used_date"] = effective
    return items


def save_classification(
    connection: Connection,
    kind: ClassificationKind,
    item_id: str | None,
    name: str,
    color: str | None = None,
    icon: str | None = None,
) -> str:
    """Save a label and its optional category appearance while preserving links."""
    name = " ".join(name.split())
    key = " ".join(normalize("NFKC", name).casefold().split())
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        if connection.execute(
            f"SELECT 1 FROM {kind} WHERE name_key = ? AND id IS NOT ?",
            (key, item_id),
        ).fetchone():
            raise ClassificationError("classification_duplicate")
        if item_id is not None:
            if not connection.execute(
                f"UPDATE {kind} SET name = ?, name_key = ? WHERE id = ?",
                (name, key, item_id),
            ).rowcount:
                raise ClassificationError("classification_missing")
        else:
            item_id = _insert_classification(connection, kind, name, key)
        if kind == ClassificationKind.CATEGORY and color is not None:
            connection.execute(
                "UPDATE category SET color = ? WHERE id = ?", (color or None, item_id)
            )
        if kind == ClassificationKind.CATEGORY and icon is not None:
            connection.execute(
                "UPDATE category SET icon = ? WHERE id = ?", (icon or None, item_id)
            )
        return item_id


def _insert_classification(
    connection: Connection, kind: ClassificationKind, name: str, key: str
) -> str:
    if (
        connection.execute(f"SELECT count(*) FROM {kind}").fetchone()[0]
        >= MAX_CLASSIFICATIONS
    ):
        raise ClassificationError("classification_limit")
    item_id = uuid4().hex
    connection.execute(
        f"INSERT INTO {kind} (id, name, name_key) VALUES (?, ?, ?)",
        (item_id, name, key),
    )
    return item_id


def delete_classification(
    connection: Connection, kind: ClassificationKind, item_id: str, confirmed_usage: int
) -> None:
    """Detach a reviewed label and delete it in one transaction."""
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        (usage,) = connection.execute(
            f"SELECT count(*) FROM activity_{kind} WHERE {kind}_id = ?", (item_id,)
        ).fetchone()
        if usage != confirmed_usage:
            raise ClassificationError("classification_in_use")
        if usage:
            connection.execute(
                f"""UPDATE activity SET revision = revision + 1
                WHERE id IN (
                    SELECT activity_id FROM activity_{kind} WHERE {kind}_id = ?
                )""",
                (item_id,),
            )
            connection.execute(
                f"DELETE FROM activity_{kind} WHERE {kind}_id = ?", (item_id,)
            )
        if not connection.execute(
            f"DELETE FROM {kind} WHERE id = ?", (item_id,)
        ).rowcount:
            raise ClassificationError("classification_missing")


def _links_for_kind(
    connection: Connection, activity_id: str, kind: ClassificationKind
) -> list[str]:
    return [
        item_id
        for (item_id,) in connection.execute(
            f"SELECT {kind}_id FROM activity_{kind} WHERE activity_id = ? "
            f"ORDER BY {kind}_id",
            (activity_id,),
        )
    ]


def activity_links(connection: Connection, activity_id: str) -> dict[str, list[str]]:
    """Read selected IDs from the three activity link tables."""
    return {
        kind.value: _links_for_kind(connection, activity_id, kind)
        for kind in ClassificationKind
    }


def _write_links(
    connection: Connection,
    activity_id: str,
    kind: ClassificationKind,
    existing: set[str],
    target: set[str],
) -> None:
    if len(target) > MAX_ACTIVITY_LINKS:
        raise ClassificationError("association_limit")
    added = target - existing
    for item_id in sorted(added):
        if not connection.execute(
            f"SELECT 1 FROM {kind} WHERE id = ?", (item_id,)
        ).fetchone():
            raise ClassificationError("classification_unavailable")
    connection.executemany(
        f"DELETE FROM activity_{kind} WHERE activity_id = ? AND {kind}_id = ?",
        ((activity_id, item_id) for item_id in sorted(existing - target)),
    )
    connection.executemany(
        f"INSERT INTO activity_{kind} (activity_id, {kind}_id) VALUES (?, ?)",
        ((activity_id, item_id) for item_id in sorted(added)),
    )


def replace_activity_links(
    connection: Connection, activity_id: str, links: dict[str, list[str]]
) -> None:
    """Replace links within the caller's metadata transaction."""
    for kind in ClassificationKind:
        existing = set(_links_for_kind(connection, activity_id, kind))
        _write_links(connection, activity_id, kind, existing, set(links[kind]))


def attach_import_category(
    connection: Connection,
    activity_id: str,
    category_id: str | None,
    new_name: str | None,
) -> None:
    """Attach the confirmed category in the caller’s import transaction."""
    if new_name is not None:
        name = " ".join(new_name.split())
        key = " ".join(normalize("NFKC", name).casefold().split())
        row = connection.execute(
            "SELECT id, archived FROM category WHERE name_key = ?", (key,)
        ).fetchone()
        if row is not None and row[1]:
            raise ClassificationError("classification_unavailable")
        category_id = (
            row[0]
            if row is not None
            else _insert_classification(
                connection, ClassificationKind.CATEGORY, name, key
            )
        )
    if category_id is not None:
        if not connection.execute(
            "SELECT 1 FROM category WHERE id = ? AND archived = 0", (category_id,)
        ).fetchone():
            raise ClassificationError("classification_unavailable")
        connection.execute(
            "INSERT INTO activity_category VALUES (?, ?)", (activity_id, category_id)
        )


def attach_year_tag(connection: Connection, activity_id: str, year: str) -> bool:
    """Add a recorded year tag within the caller's transaction."""
    kind = ClassificationKind.TAG
    row = connection.execute(
        "SELECT id FROM tag WHERE name_key = ?", (year,)
    ).fetchone()
    tag = (
        row[0]
        if row is not None
        else _insert_classification(connection, kind, year, year)
    )
    existing = set(_links_for_kind(connection, activity_id, kind))
    if tag in existing:
        return False
    _write_links(connection, activity_id, kind, existing, existing | {tag})
    return True


def add_missing_year_tags(connection: Connection, zone: tzinfo) -> int:
    """Tag dated GPX activities without changing their other associations."""
    changed = 0
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        rows = connection.execute(
            """
            SELECT source.activity_id,
                   COALESCE(metrics.recorded_start_us, first.recorded_at_us)
                       AS recorded_us
            FROM activity_source AS source
            LEFT JOIN activity_metrics AS metrics
                ON metrics.activity_id = source.activity_id
            LEFT JOIN activity_point AS first
                ON metrics.activity_id IS NULL
                AND first.activity_id = source.activity_id
                AND first.track_index = 0 AND first.segment_index = 0
                AND first.point_index = 0
            WHERE source.format IN ('gpx', 'tcx', 'fit') AND recorded_us IS NOT NULL
            """
        )
        for activity_id, recorded_us in rows:
            if attach_year_tag(
                connection, activity_id, recorded_date(recorded_us, zone)[:4]
            ):
                connection.execute(
                    "UPDATE activity SET revision = revision + 1 WHERE id = ?",
                    (activity_id,),
                )
                changed += 1
    return changed


class BulkOperation(StrEnum):
    """How the selected IDs affect each activity's current links."""

    ADD = "add"
    REMOVE = "remove"
    REPLACE = "replace"


class BulkClassificationEdit(TypedDict):
    """A bounded selection with the revisions the owner reviewed."""

    activities: dict[str, int]
    operation: BulkOperation
    labels_by_kind: dict[ClassificationKind, set[str]]


def bulk_edit_activity_links(
    connection: Connection, edit: BulkClassificationEdit
) -> list[str]:
    """Apply the requested collection changes in one transaction."""
    changed: list[str] = []
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        for activity_id, revision in edit["activities"].items():
            if not connection.execute(
                "SELECT 1 FROM activity WHERE id = ? AND revision = ?",
                (activity_id, revision),
            ).fetchone():
                raise ClassificationError("bulk_stale")
        for kind, labels in edit["labels_by_kind"].items():
            for item_id in labels:
                if not connection.execute(
                    f"SELECT 1 FROM {kind} WHERE id = ?", (item_id,)
                ).fetchone():
                    raise ClassificationError("classification_unavailable")
        for activity_id in edit["activities"]:
            activity_changed = False
            for kind, labels in edit["labels_by_kind"].items():
                existing = set(_links_for_kind(connection, activity_id, kind))
                match edit["operation"]:
                    case BulkOperation.ADD:
                        target = existing | labels
                    case BulkOperation.REMOVE:
                        target = existing - labels
                    case BulkOperation.REPLACE:
                        target = labels
                if target != existing:
                    _write_links(connection, activity_id, kind, existing, target)
                    activity_changed = True
            if not activity_changed:
                continue
            connection.execute(
                "UPDATE activity SET revision = revision + 1 WHERE id = ?",
                (activity_id,),
            )
            changed.append(activity_id)
    return changed
