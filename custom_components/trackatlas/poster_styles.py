"""Named poster styles persisted in the encrypted vault."""

import json
import math
import sys
from sqlite3 import Connection

MAX_STYLES = 100
MAX_NAME_LENGTH = 80
STYLE_KEYS = frozenset(
    {
        "mapStyle",
        "orientation",
        "colorsLocked",
        "frameColorLocked",
        "attributionOrientation",
        "aspectRatio",
        "resolution",
        "margin",
        "fontColor",
        "routeColor",
        "routeStyle",
        "routeWidth",
        "showFrame",
        "frameColor",
        "frameWidth",
        "frameShadow",
        "frameLighten",
        "dates",
        "equipment",
        "distance",
        "duration",
        "elevationGain",
        "averageSpeed",
        "topSpeed",
        "showIcons",
        "direction",
        "directionOffset",
        "directionSide",
        "showPauses",
        "pauseDuration",
    }
)


def valid_settings(value: object) -> bool:
    """Bound and restrict saved values to the poster style format."""
    if not isinstance(value, dict) or not value.keys() <= STYLE_KEYS:
        return False
    for item in value.values():
        if isinstance(item, bool):
            continue
        if isinstance(item, str) and len(item) <= 128:
            continue
        if isinstance(item, int) and abs(item) <= sys.float_info.max:
            continue
        if isinstance(item, float) and math.isfinite(item):
            continue
        return False
    return True


def list_styles(database: Connection) -> list[dict[str, object]]:
    """Return all named styles from the caller's vault."""
    return [
        {"name": name, "settings": json.loads(settings)}
        for name, settings in database.execute(
            "SELECT name, settings FROM poster_style ORDER BY name"
        )
    ]


def save_style(
    database: Connection, name: str, settings: dict[str, object], overwrite: bool
) -> str:
    """Save atomically, requiring explicit consent to replace a name."""
    with database:
        existing = database.execute(
            "SELECT 1 FROM poster_style WHERE name = ?", (name,)
        ).fetchone()
        if existing and not overwrite:
            return "exists"
        if not existing:
            count = database.execute("SELECT COUNT(*) FROM poster_style").fetchone()[0]
            if count >= MAX_STYLES:
                return "limit"
        database.execute(
            """INSERT INTO poster_style (name, settings) VALUES (?, ?)
               ON CONFLICT(name) DO UPDATE SET settings = excluded.settings""",
            (name, json.dumps(settings, ensure_ascii=False, allow_nan=False)),
        )
    return "saved"


def delete_style(database: Connection, name: str) -> bool:
    """Delete one named style."""
    with database:
        cursor = database.execute("DELETE FROM poster_style WHERE name = ?", (name,))
    return cursor.rowcount > 0
