"""Conservative spatial candidates for recorded segments inside the vault."""

from sqlite3 import Connection

from sqlcipher3 import dbapi2 as sqlcipher

from .gpx import Point

type SegmentKey = tuple[int, int]
type DetailBounds = tuple[float, float, float, float]


def install_spatial_index(connection: Connection) -> None:
    """Use a memory-only R*Tree when the current SQLCipher build provides it.

    The encrypted bounds table is authoritative. A vault can move between
    platforms with different SQLCipher builds without changing its schema.
    """
    try:
        connection.execute(
            "CREATE VIRTUAL TABLE temp.segment_rtree USING rtree("
            "id, min_lat, max_lat, min_lon, max_lon)"
        )
    except sqlcipher.OperationalError as error:
        if str(error) != "no such module: rtree":
            raise
        return
    with connection:
        connection.execute(
            "INSERT INTO temp.segment_rtree "
            "SELECT id, min_lat, max_lat, min_lon, max_lon FROM activity_segment_bounds"
        )
        connection.execute(
            """
            CREATE TEMP TRIGGER segment_rtree_insert
            AFTER INSERT ON main.activity_segment_bounds BEGIN
                INSERT INTO segment_rtree
                VALUES (new.id, new.min_lat, new.max_lat, new.min_lon, new.max_lon);
            END
            """
        )
        connection.execute(
            """
            CREATE TEMP TRIGGER segment_rtree_delete
            AFTER DELETE ON main.activity_segment_bounds BEGIN
                DELETE FROM segment_rtree WHERE id = old.id;
            END
            """
        )


def insert_segment_bounds(
    connection: Connection, key: tuple[str, int, int], points: list[Point]
) -> None:
    """Store an enclosing box, conservatively using all longitudes at a seam."""
    if not points:
        return
    west = min(point.longitude for point in points)
    east = max(point.longitude for point in points)
    if east - west >= 180:
        west, east = -180, 180
    connection.execute(
        """
        INSERT INTO activity_segment_bounds
            (activity_id, track_index, segment_index,
             min_lat, max_lat, min_lon, max_lon)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            *key,
            min(point.latitude for point in points),
            max(point.latitude for point in points),
            west,
            east,
        ),
    )


def visible_segments(
    connection: Connection, activity_ids: list[str], bounds: DetailBounds
) -> dict[str, list[SegmentKey]]:
    """Find recorded segment keys intersecting the buffered map bounds."""
    if not activity_ids:
        return {}
    south, north, longitude, margin = bounds
    if margin == 180:
        spans = [(-180.0, 180.0)]
    else:
        west, east = longitude - margin, longitude + margin
        spans = [(max(-180, west), min(180, east))]
        if west <= -180:
            spans.append((west + 360, 180))
        if east >= 180:
            spans.append((-180, east - 360))
    has_rtree = connection.execute(
        "SELECT 1 FROM sqlite_temp_schema WHERE name = 'segment_rtree'"
    ).fetchone()
    placeholders = ", ".join("?" for _ in activity_ids)
    # CROSS JOIN keeps the virtual-table overlap search ahead of the PK lookup.
    source = (
        "temp.segment_rtree AS r CROSS JOIN activity_segment_bounds AS bounds"
        if has_rtree
        else "activity_segment_bounds AS bounds"
    )
    spatial = (
        "r.id = bounds.id AND r.min_lat <= ? AND r.max_lat >= ? "
        "AND r.min_lon <= ? AND r.max_lon >= ? AND "
        if has_rtree
        else ""
    )
    candidates: dict[str, set[SegmentKey]] = {}
    for west, east in spans:
        area = (north, south, east, west)
        parameters = (*area, *activity_ids)
        if has_rtree:
            parameters = (*area, *parameters)
        for activity_id, track, segment in connection.execute(
            f"""
            SELECT bounds.activity_id, bounds.track_index, bounds.segment_index
            FROM {source}
            WHERE {spatial} bounds.min_lat <= ? AND bounds.max_lat >= ?
                AND bounds.min_lon <= ? AND bounds.max_lon >= ?
                AND bounds.activity_id IN ({placeholders})
            """,
            parameters,
        ):
            candidates.setdefault(activity_id, set()).add((track, segment))
    return {activity_id: sorted(keys) for activity_id, keys in candidates.items()}
