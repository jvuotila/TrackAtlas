"""SQLCipher vault bootstrap and on-disk owner binding."""

import os
from collections.abc import Generator
from contextlib import closing
from datetime import tzinfo
from enum import StrEnum
from hashlib import sha256
from itertools import groupby
from pathlib import Path
from sqlite3 import Connection
from tempfile import TemporaryDirectory
from typing import Literal, NotRequired, TypedDict, cast
from uuid import uuid4

from sqlcipher3 import dbapi2 as sqlcipher

from .activity_metrics import ALGORITHM_VERSION, ActivityMetrics, calculate_metrics
from .activity_schema import (
    ACTIVITY_SCHEMA_VERSION,
    create_activity_schema,
    create_elevation_cache_schema,
    create_gpx_fingerprint_schema,
    create_map_cache_schema,
    create_poster_style_schema,
    create_road_attempt_schema,
    create_road_matching_schema,
    create_road_screen_cache_schema,
)
from .classifications import activity_links, attach_year_tag, replace_activity_links
from .gpx import MAX_GPX_BYTES, Point, parse_gpx, recorded_date
from .gpx_fingerprint import FINGERPRINT_VERSION, IndexedPoint, fingerprint_gpx
from .map_geometry import (
    OVERVIEW_POINTS_PER_ACTIVITY,
    OVERVIEW_TOLERANCE_M,
    overview_row,
    simplify_paths,
    store_overviews,
)
from .map_index import insert_segment_bounds, install_spatial_index
from .speed_analysis import reliable_display_paths

DATABASE = "vault.db"
OWNER = "owner"
_LEGACY_FINGERPRINT_BATCH = 8


class VaultFormatError(ValueError):
    """The existing vault cannot be safely used."""


def read_owner(directory: Path) -> str | None:
    """Read the public owner binding, distinguishing missing from damaged."""
    if not os.path.lexists(directory):
        return None
    if directory.is_symlink() or not directory.is_dir():
        raise VaultFormatError

    owner_path = directory / OWNER
    database = directory / DATABASE
    if (
        owner_path.is_symlink()
        or not owner_path.is_file()
        or database.is_symlink()
        or not database.is_file()
    ):
        raise VaultFormatError
    with owner_path.open(encoding="ascii") as owner_file:
        owner = owner_file.read(129)
    if not owner or len(owner) > 128 or not owner.isalnum():
        raise VaultFormatError
    return owner


def _connect(path: Path, passphrase: str, mode: str) -> Connection:
    # SQLCipher serializes through the vault runtime. Executor calls may use
    # different threads, so the driver's thread-affinity check is disabled.
    connection = sqlcipher.connect(
        f"{path.as_uri()}?mode={mode}", uri=True, check_same_thread=False
    )
    try:
        version = connection.execute("PRAGMA cipher_version").fetchone()
        if not version or not version[0].startswith("4."):
            raise VaultFormatError

        # The binding calls sqlite3_key directly, so the secret is not SQL text.
        connection.set_key(passphrase)
        connection.execute("PRAGMA cipher_compatibility = 4")
        if (
            connection.execute("PRAGMA cipher_status").fetchone() != ("1",)
            or connection.execute("PRAGMA cipher_use_hmac").fetchone() != ("1",)
            or connection.execute("PRAGMA cipher_plaintext_header_size").fetchone()
            != ("0",)
        ):
            raise VaultFormatError
        connection.execute("PRAGMA temp_store = MEMORY")
        connection.execute("PRAGMA foreign_keys = ON")
        if connection.execute("PRAGMA temp_store").fetchone() != (
            2,
        ) or connection.execute("PRAGMA foreign_keys").fetchone() != (1,):
            raise VaultFormatError
        return cast(Connection, connection)
    except BaseException:
        connection.close()
        raise


def _sync_directory(path: Path) -> None:
    """Make publication of directory entries durable on the config volume."""
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def create_vault(directory: Path, owner: str, passphrase: str) -> None:
    """Publish the encrypted database and its owner binding together."""
    if os.path.lexists(directory):
        raise VaultFormatError
    directory.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".trackatlas-init-", dir=directory.parent) as temp:
        candidate = Path(temp)
        with closing(_connect(candidate / DATABASE, passphrase, "rwc")) as database:
            database.execute("PRAGMA journal_mode = DELETE")
            with database:
                database.execute("BEGIN IMMEDIATE")
                database.execute("CREATE TABLE vault (owner TEXT NOT NULL)")
                database.execute("INSERT INTO vault VALUES (?)", (owner,))
                create_activity_schema(database)
                create_gpx_fingerprint_schema(database)
                create_road_matching_schema(database)
                create_road_attempt_schema(database)
                create_map_cache_schema(database)
                create_elevation_cache_schema(database)
                create_poster_style_schema(database)
                create_road_screen_cache_schema(database)
        with (candidate / OWNER).open("x", encoding="ascii") as owner_file:
            owner_file.write(owner)
            owner_file.flush()
            os.fsync(owner_file.fileno())
        with closing(open_vault(candidate, owner, passphrase)):
            pass
        _sync_directory(candidate)
        # One runtime serializes initialization; never replace an existing vault.
        if os.path.lexists(directory):
            raise VaultFormatError
        candidate.rename(directory)
        _sync_directory(directory.parent)


def open_vault(directory: Path, owner: str, passphrase: str) -> Connection:
    """Open only an existing vault and authenticate its encrypted binding."""
    if read_owner(directory) != owner:
        raise VaultFormatError
    connection = _connect(directory / DATABASE, passphrase, "rw")
    try:
        version = connection.execute("PRAGMA user_version").fetchone()
        if version not in (
            (1,),
            (2,),
            (3,),
            (4,),
            (5,),
            (6,),
            (7,),
            (8,),
            (ACTIVITY_SCHEMA_VERSION,),
        ):
            raise VaultFormatError
        if connection.execute("SELECT owner FROM vault").fetchmany(2) != [(owner,)]:
            raise VaultFormatError
        if version != (ACTIVITY_SCHEMA_VERSION,):
            with connection:
                # sqlite3's implicit DML transaction does not cover initial DDL.
                connection.execute("BEGIN IMMEDIATE")
                version = connection.execute("PRAGMA user_version").fetchone()
                if version == (1,):
                    create_activity_schema(connection)
                if version in ((1,), (2,)):
                    create_gpx_fingerprint_schema(connection)
                if version in ((1,), (2,), (3,)):
                    create_road_matching_schema(connection)
                if version in ((1,), (2,), (3,), (4,)):
                    create_road_attempt_schema(connection)
                if version in ((1,), (2,), (3,), (4,), (5,)):
                    create_map_cache_schema(connection)
                if version in ((1,), (2,), (3,), (4,), (5,), (6,)):
                    create_elevation_cache_schema(connection)
                if version in ((1,), (2,), (3,), (4,), (5,), (6,), (7,)):
                    create_poster_style_schema(connection)
                create_road_screen_cache_schema(connection)
        install_spatial_index(connection)
        return connection
    except BaseException:
        connection.close()
        raise


def verify_vault_passphrase(directory: Path, owner: str, passphrase: str) -> None:
    """Verify a passphrase without retaining another database connection."""
    with closing(open_vault(directory, owner, passphrase)):
        pass


def change_vault_passphrase(
    database: Connection, directory: Path, owner: str, passphrase: str
) -> None:
    """Re-encrypt the open vault and verify the new passphrase independently."""
    # reset_key calls sqlite3_rekey directly rather than embedding secrets in SQL.
    database.reset_key(passphrase)  # type: ignore[attr-defined]
    verify_vault_passphrase(directory, owner, passphrase)


STORAGE_ERRORS = (OSError, UnicodeError, sqlcipher.DatabaseError, VaultFormatError)


class ImportResult(StrEnum):
    """The outcome of one encrypted GPX import attempt."""

    IMPORTED = "imported"
    DUPLICATE = "duplicate"
    NORMALIZED_DUPLICATE = "normalized_duplicate"
    DUPLICATE_CHECK_PENDING = "duplicate_check_pending"


def import_gpx(
    connection: Connection,
    filename: str,
    content: bytes,
    year_tag_zone: tzinfo | None = None,
    display_name: str | None = None,
) -> ImportResult:
    """Check duplicates and store each accepted GPX in one transaction."""
    digest = sha256(content).digest()
    duplicate_query = "SELECT 1 FROM activity_source WHERE sha256 = ?"
    if connection.execute(duplicate_query, (digest,)).fetchone():
        return ImportResult.DUPLICATE
    track = parse_gpx(content)
    activity_id = uuid4().hex
    name = (display_name or track.name or filename)[:255]

    with connection:
        connection.execute("BEGIN IMMEDIATE")
        if connection.execute(duplicate_query, (digest,)).fetchone():
            return ImportResult.DUPLICATE
        fingerprint = fingerprint_gpx(
            (track_index, segment_index, point_index, point)
            for track_index, segments in enumerate(track.tracks)
            for segment_index, points in enumerate(segments)
            for point_index, point in enumerate(points)
        )
        if fingerprint is not None:
            comparison = _compare_gpx_fingerprint(
                connection, fingerprint, track.tracks[0][0][0]
            )
            if comparison is not None:
                return comparison
        connection.execute(
            "INSERT INTO activity (id, name) VALUES (?, ?)", (activity_id, name)
        )
        connection.execute(
            """
            INSERT INTO activity_source (activity_id, format, filename, content, sha256)
            VALUES (?, 'gpx', ?, ?, ?)
            """,
            (activity_id, filename, content, digest),
        )
        for track_index, segments in enumerate(track.tracks):
            connection.execute(
                "INSERT INTO activity_track VALUES (?, ?)", (activity_id, track_index)
            )
            for segment_index, points in enumerate(segments):
                segment = (activity_id, track_index, segment_index)
                connection.execute(
                    "INSERT INTO activity_segment VALUES (?, ?, ?)", segment
                )
                connection.executemany(
                    """
                    INSERT INTO activity_point (
                        activity_id, track_index, segment_index, point_index,
                        latitude, longitude, elevation_m, recorded_at_us
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        (
                            *segment,
                            index,
                            point.latitude,
                            point.longitude,
                            point.elevation_m,
                            point.recorded_at_us,
                        )
                        for index, point in enumerate(points)
                    ),
                )
                insert_segment_bounds(connection, segment, points)
        _remember_fingerprint(connection, activity_id, fingerprint)
        metrics = calculate_metrics(
            segment for track_segments in track.tracks for segment in track_segments
        )
        _insert_metrics(connection, activity_id, metrics)
        display_paths = [
            [(point.latitude, point.longitude) for point in points]
            for segments in track.tracks
            for points in reliable_display_paths(segments)
        ]
        overview, limited = simplify_paths(
            display_paths, OVERVIEW_TOLERANCE_M, OVERVIEW_POINTS_PER_ACTIVITY
        )
        if not limited:
            row = overview_row(
                activity_id,
                OVERVIEW_TOLERANCE_M,
                sum(len(segment) for segments in track.tracks for segment in segments),
                overview,
            )
            store_overviews(connection, [row])
        if year_tag_zone is not None and metrics.recorded_start_us is not None:
            attach_year_tag(
                connection,
                activity_id,
                recorded_date(metrics.recorded_start_us, year_tag_zone)[:4],
            )
    return ImportResult.IMPORTED


def _remember_fingerprint(
    connection: Connection, activity_id: str, digest: bytes | None
) -> None:
    # NULL records that a track was checked and cannot be compared reliably.
    connection.execute(
        "INSERT INTO activity_gpx_fingerprint VALUES (?, ?, ?)",
        (activity_id, FINGERPRINT_VERSION, digest),
    )


def _saved_gpx_points(
    connection: Connection, activity_id: str
) -> Generator[IndexedPoint]:
    rows = connection.execute(
        """
        SELECT track_index, segment_index, point_index, latitude, longitude,
               elevation_m, recorded_at_us
        FROM activity_point
        WHERE activity_id = ?
        ORDER BY track_index, segment_index, point_index
        """,
        (activity_id,),
    )
    with closing(rows):
        for track, segment, index, latitude, longitude, elevation, instant in rows:
            yield track, segment, index, Point(latitude, longitude, elevation, instant)


def _compare_gpx_fingerprint(
    connection: Connection, digest: bytes, first: Point
) -> ImportResult | None:
    if connection.execute(
        """
        SELECT 1 FROM activity_gpx_fingerprint WHERE version = ? AND digest = ? LIMIT 1
        """,
        (FINGERPRINT_VERSION, digest),
    ).fetchone():
        return ImportResult.NORMALIZED_DUPLICATE

    # Legacy imports without a fingerprint need comparison only if the
    # first sample already agrees. Cache the checked candidates on every
    # attempt and defer the import rather than silently skipping comparisons.
    candidates = connection.execute(
        """
        SELECT point.activity_id
        FROM activity_point AS point
        JOIN activity_source AS source USING (activity_id)
        LEFT JOIN activity_gpx_fingerprint AS fingerprint
            ON fingerprint.activity_id = point.activity_id AND fingerprint.version = ?
        WHERE point.track_index = 0 AND point.segment_index = 0
            AND point.point_index = 0
            AND point.recorded_at_us = ? AND point.latitude = ? AND point.longitude = ?
            AND source.format = 'gpx' AND fingerprint.activity_id IS NULL
        ORDER BY point.activity_id
        LIMIT ?
        """,
        (
            FINGERPRINT_VERSION,
            first.recorded_at_us,
            first.latitude,
            first.longitude,
            _LEGACY_FINGERPRINT_BATCH + 1,
        ),
    ).fetchall()
    for (activity_id,) in candidates[:_LEGACY_FINGERPRINT_BATCH]:
        with closing(_saved_gpx_points(connection, activity_id)) as points:
            existing = fingerprint_gpx(points)
        _remember_fingerprint(connection, activity_id, existing)
        if existing == digest:
            return ImportResult.NORMALIZED_DUPLICATE
    if len(candidates) > _LEGACY_FINGERPRINT_BATCH:
        return ImportResult.DUPLICATE_CHECK_PENDING
    return None


def _insert_metrics(
    connection: Connection, activity_id: str, metrics: ActivityMetrics
) -> None:
    connection.execute(
        """
        INSERT INTO activity_metrics (
            activity_id, recorded_start_us, recorded_end_us,
            distance_m, elapsed_us, algorithm_version
        ) VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(activity_id) DO UPDATE SET
            recorded_start_us = excluded.recorded_start_us,
            recorded_end_us = excluded.recorded_end_us,
            distance_m = excluded.distance_m,
            elapsed_us = excluded.elapsed_us,
            algorithm_version = excluded.algorithm_version
        """,
        (activity_id, *metrics, ALGORITHM_VERSION),
    )


def ensure_gpx_metrics(connection: Connection, activity_id: str) -> bool:
    """Calculate missing metrics from the saved geometry without rewriting the GPX."""
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            """
            SELECT metrics.algorithm_version
            FROM activity_source AS source
            LEFT JOIN activity_metrics AS metrics USING (activity_id)
            WHERE source.activity_id = ? AND source.format = 'gpx'
            """,
            (activity_id,),
        ).fetchone()
        if row is None:
            return False
        if row[0] == ALGORITHM_VERSION:
            return True

        with closing(_saved_gpx_points(connection, activity_id)) as points:
            segments = groupby(points, key=lambda row: (row[0], row[1]))
            metrics = calculate_metrics(
                (row[3] for row in segment) for _, segment in segments
            )
        _insert_metrics(connection, activity_id, metrics)
    return True


class ActivityMetadata(TypedDict):
    """Editable fields and the revision used to detect conflicting saves."""

    name: str
    notes: str | None
    rating: int | None
    favorite: bool
    date_override: str | None
    revision: int
    associations: NotRequired[dict[str, list[str]]]


def read_activity_metadata(
    connection: Connection, activity_id: str
) -> ActivityMetadata | None:
    """Read editable fields without fetching the original or recorded points."""
    row = connection.execute(
        """
        SELECT name, notes, rating, favorite, date_override, revision
        FROM activity WHERE id = ?
        """,
        (activity_id,),
    ).fetchone()
    if row is None:
        return None
    name, notes, rating, favorite, date_override, revision = row
    return {
        "name": name,
        "notes": notes,
        "rating": rating,
        "favorite": bool(favorite),
        "date_override": date_override,
        "revision": revision,
        "associations": activity_links(connection, activity_id),
    }


def save_activity_metadata(
    connection: Connection, activity_id: str, metadata: ActivityMetadata
) -> Literal["saved", "stale", "missing"]:
    """Atomically update the editable fields if the revision still matches."""
    with connection:
        changed = connection.execute(
            """
            UPDATE activity SET name = ?, notes = ?, rating = ?, favorite = ?,
                date_override = ?, revision = revision + 1
            WHERE id = ? AND revision = ?
            """,
            (
                metadata["name"],
                metadata["notes"],
                metadata["rating"],
                metadata["favorite"],
                metadata["date_override"],
                activity_id,
                metadata["revision"],
            ),
        ).rowcount
        if changed:
            if "associations" in metadata:
                replace_activity_links(
                    connection, activity_id, metadata["associations"]
                )
            return "saved"
        if connection.execute(
            "SELECT 1 FROM activity WHERE id = ?", (activity_id,)
        ).fetchone():
            return "stale"
        return "missing"


def delete_activity(
    connection: Connection, activity_id: str, revision: int
) -> Literal["deleted", "stale", "missing"]:
    """Delete an activity and its dependent rows through foreign-key cascades."""
    with connection:
        if connection.execute(
            "DELETE FROM activity WHERE id = ? AND revision = ?",
            (activity_id, revision),
        ).rowcount:
            return "deleted"
        if connection.execute(
            "SELECT 1 FROM activity WHERE id = ?", (activity_id,)
        ).fetchone():
            return "stale"
        return "missing"


class GPXFile(TypedDict):
    """An opaque activity ID and the original filename."""

    id: str
    filename: str
    name: str
    distance_m: float | None
    elapsed_us: int | None
    metrics_ready: bool
    revision: int
    gpx_date: NotRequired[str | None]
    effective_date: NotRequired[str | None]
    effective_order: NotRequired[tuple[int, str, str]]
    rating: NotRequired[int | None]
    favorite: NotRequired[bool]
    category_icon: NotRequired[str]
    category_icons: NotRequired[dict[str, str]]
    route_color: NotRequired[str]
    labels: NotRequired[dict[str, list[str]]]


class GPXFilePage(TypedDict):
    """Files and a cursor for older imports in the same vault."""

    files: list[GPXFile]
    next_cursor: str | None


GPX_PAGE_SIZE = 50
MAX_SOURCE_ROWID = 2**63 - 1


def list_gpx_files(connection: Connection, before: int | None) -> GPXFilePage:
    """Read one bounded page in reverse import order without reading any BLOBs."""
    upper_bound = MAX_SOURCE_ROWID if before is None else before - 1
    rows = connection.execute(
        """
        SELECT source.rowid, source.activity_id, source.filename, activity.name,
               activity.revision, metrics.distance_m,
               metrics.elapsed_us, metrics.algorithm_version
        FROM activity_source AS source
        JOIN activity ON activity.id = source.activity_id
        LEFT JOIN activity_metrics AS metrics
            ON metrics.activity_id = source.activity_id
        WHERE source.format = 'gpx' AND source.rowid <= ?
        ORDER BY source.rowid DESC
        LIMIT ?
        """,
        (upper_bound, GPX_PAGE_SIZE + 1),
    ).fetchall()
    page = rows[:GPX_PAGE_SIZE]
    return {
        "files": [
            {
                "id": activity_id,
                "filename": filename,
                "name": name,
                "revision": revision,
                "distance_m": distance,
                "elapsed_us": elapsed,
                "metrics_ready": version is not None,
            }
            for (
                _,
                activity_id,
                filename,
                name,
                revision,
                distance,
                elapsed,
                version,
            ) in page
        ],
        "next_cursor": str(page[-1][0]) if len(rows) > GPX_PAGE_SIZE else None,
    }


def read_original_gpx(connection: Connection, activity_id: str) -> bytes | None:
    """Read the original source bytes within the current import size limit."""
    row = connection.execute(
        """
        SELECT content FROM activity_source
        WHERE activity_id = ? AND format = 'gpx' AND length(content) <= ?
        """,
        (activity_id, MAX_GPX_BYTES),
    ).fetchone()
    return None if row is None else cast(bytes, row[0])
