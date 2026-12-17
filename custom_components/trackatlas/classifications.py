"""User-managed labels and activity links inside a single encrypted vault."""

from enum import StrEnum
from sqlite3 import Connection
from typing import TypedDict
from unicodedata import normalize
from uuid import uuid4

MAX_CLASSIFICATIONS = 200
MAX_ACTIVITY_LINKS = 50
MAX_BULK_ACTIVITIES = 50


class ClassificationKind(StrEnum):
    """The only table and link names accepted by classification queries."""

    CATEGORY = "category"
    EQUIPMENT = "equipment"
    TAG = "tag"


_DETAILS = {
    ClassificationKind.CATEGORY: ("description", "icon", "color", "archived"),
    ClassificationKind.EQUIPMENT: ("description", "icon", "type_label", "archived"),
    ClassificationKind.TAG: (),
}


class ClassificationFields(TypedDict):
    """Fields shared by the API, with irrelevant optional fields left empty."""

    name: str
    description: str | None
    icon: str | None
    color: str | None
    type_label: str | None
    archived: bool


class Classification(ClassificationFields):
    """A stable label that can be assigned to more than one activity."""

    id: str
    kind: ClassificationKind


class ClassificationError(ValueError):
    """A classification operation could not be completed safely."""


def list_classifications(connection: Connection) -> list[Classification]:
    """List the owner's bounded collections without scanning activity history."""
    items: list[Classification] = []
    for kind, details in _DETAILS.items():
        columns = ", ".join(("id", "name", *details))
        for item_id, name, *values in connection.execute(
            f"SELECT {columns} FROM {kind} ORDER BY name_key LIMIT ?",
            (MAX_CLASSIFICATIONS,),
        ):
            fields = dict(zip(details, values, strict=True))
            items.append(
                {
                    "kind": kind,
                    "id": item_id,
                    "name": name,
                    "description": fields.get("description"),
                    "icon": fields.get("icon"),
                    "color": fields.get("color"),
                    "type_label": fields.get("type_label"),
                    "archived": bool(fields.get("archived")),
                }
            )
    return items


def save_classification(
    connection: Connection,
    kind: ClassificationKind,
    item_id: str | None,
    fields: ClassificationFields,
) -> str:
    """Create or update a label while preserving its existing links."""
    name = " ".join(fields["name"].split())
    key = " ".join(normalize("NFKC", name).casefold().split())
    details = _DETAILS[kind]
    by_column: dict[str, object] = dict(fields)
    values = (name, key, *(by_column[column] for column in details))
    columns = ("name", "name_key", *details)
    with connection:
        if connection.execute(
            f"SELECT 1 FROM {kind} WHERE name_key = ? AND id IS NOT ?",
            (key, item_id),
        ).fetchone():
            raise ClassificationError("classification_duplicate")
        if item_id is not None:
            assignments = ", ".join(f"{column} = ?" for column in columns)
            if not connection.execute(
                f"UPDATE {kind} SET {assignments} WHERE id = ?", (*values, item_id)
            ).rowcount:
                raise ClassificationError("classification_missing")
            return item_id
        if (
            connection.execute(f"SELECT count(*) FROM {kind}").fetchone()[0]
            >= MAX_CLASSIFICATIONS
        ):
            raise ClassificationError("classification_limit")
        item_id = uuid4().hex
        placeholders = ", ".join("?" for _ in range(len(values) + 1))
        connection.execute(
            f"INSERT INTO {kind} (id, {', '.join(columns)}) VALUES ({placeholders})",
            (item_id, *values),
        )
        return item_id


def delete_classification(
    connection: Connection, kind: ClassificationKind, item_id: str
) -> None:
    """Delete an unused label. Shared activity links must be removed explicitly."""
    with connection:
        if connection.execute(
            f"SELECT 1 FROM activity_{kind} WHERE {kind}_id = ? LIMIT 1", (item_id,)
        ).fetchone():
            raise ClassificationError("classification_in_use")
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
    available = " AND archived = 0" if kind != ClassificationKind.TAG else ""
    for item_id in sorted(added):
        if not connection.execute(
            f"SELECT 1 FROM {kind} WHERE id = ?{available}", (item_id,)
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


class BulkOperation(StrEnum):
    """How the selected IDs affect each activity's current links."""

    ADD = "add"
    REMOVE = "remove"
    REPLACE = "replace"


class BulkClassificationEdit(TypedDict):
    """A bounded selection with the revisions the owner reviewed."""

    activities: dict[str, int]
    kind: ClassificationKind
    operation: BulkOperation
    labels: set[str]


def bulk_edit_activity_links(
    connection: Connection, edit: BulkClassificationEdit
) -> list[str]:
    """Apply one collection change atomically across the selected activities."""
    kind = edit["kind"]
    labels = edit["labels"]
    changed: list[str] = []
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        for activity_id, revision in edit["activities"].items():
            if not connection.execute(
                "SELECT 1 FROM activity WHERE id = ? AND revision = ?",
                (activity_id, revision),
            ).fetchone():
                raise ClassificationError("bulk_stale")
        for item_id in labels:
            if not connection.execute(
                f"SELECT 1 FROM {kind} WHERE id = ?", (item_id,)
            ).fetchone():
                raise ClassificationError("classification_unavailable")
        for activity_id in edit["activities"]:
            existing = set(_links_for_kind(connection, activity_id, kind))
            match edit["operation"]:
                case BulkOperation.ADD:
                    target = existing | labels
                case BulkOperation.REMOVE:
                    target = existing - labels
                case BulkOperation.REPLACE:
                    target = labels
            if target == existing:
                continue
            _write_links(connection, activity_id, kind, existing, target)
            connection.execute(
                "UPDATE activity SET revision = revision + 1 WHERE id = ?",
                (activity_id,),
            )
            changed.append(activity_id)
    return changed
