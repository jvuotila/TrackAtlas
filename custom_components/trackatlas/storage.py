"""SQLCipher vault bootstrap and on-disk owner binding."""

import os
from contextlib import closing
from hashlib import sha256
from itertools import groupby
from pathlib import Path
from sqlite3 import Connection
from tempfile import TemporaryDirectory
from typing import TypedDict, cast
from uuid import uuid4

from sqlcipher3 import dbapi2 as sqlcipher

from .activity_metrics import ALGORITHM_VERSION, ActivityMetrics, calculate_metrics
from .activity_schema import ACTIVITY_SCHEMA_VERSION, create_activity_schema
from .gpx import MAX_GPX_BYTES, Point, parse_gpx

DATABASE = "vault.db"
OWNER = "owner"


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
        if version not in ((1,), (ACTIVITY_SCHEMA_VERSION,)):
            raise VaultFormatError
        if connection.execute("SELECT owner FROM vault").fetchmany(2) != [(owner,)]:
            raise VaultFormatError
        if version == (1,):
            with connection:
                # sqlite3's implicit DML transaction does not cover initial DDL.
                connection.execute("BEGIN IMMEDIATE")
                version = connection.execute("PRAGMA user_version").fetchone()
                if version == (1,):
                    create_activity_schema(connection)
                elif version != (ACTIVITY_SCHEMA_VERSION,):
                    raise VaultFormatError
        return connection
    except BaseException:
        connection.close()
        raise


STORAGE_ERRORS = (OSError, UnicodeError, sqlcipher.DatabaseError, VaultFormatError)


def import_gpx(connection: Connection, filename: str, content: bytes) -> bool:
    """Store one validated GPX atomically. Return false for identical source bytes."""
    track = parse_gpx(content)
    digest = sha256(content).digest()
    activity_id = uuid4().hex
    name = (track.name or filename)[:255]

    with connection:
        connection.execute("BEGIN IMMEDIATE")
        if connection.execute(
            "SELECT 1 FROM activity_source WHERE sha256 = ?", (digest,)
        ).fetchone():
            return False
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
        _insert_metrics(
            connection,
            activity_id,
            calculate_metrics(
                segment for track_segments in track.tracks for segment in track_segments
            ),
        )
    return True


def _insert_metrics(
    connection: Connection, activity_id: str, metrics: ActivityMetrics
) -> None:
    connection.execute(
        """
        INSERT INTO activity_metrics (
            activity_id, recorded_start_us, recorded_end_us,
            distance_m, elapsed_us, algorithm_version
        ) VALUES (?, ?, ?, ?, ?, ?)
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
        if row[0] is not None:
            return True

        rows = connection.execute(
            """
            SELECT track_index, segment_index, latitude, longitude,
                   elevation_m, recorded_at_us
            FROM activity_point
            WHERE activity_id = ?
            ORDER BY track_index, segment_index, point_index
            """,
            (activity_id,),
        )
        with closing(rows):
            segments = groupby(rows, key=lambda row: (row[0], row[1]))
            metrics = calculate_metrics(
                (Point(*row[2:]) for row in segment) for _, segment in segments
            )
        _insert_metrics(connection, activity_id, metrics)
    return True


class GPXFile(TypedDict):
    """An opaque activity ID and the original filename."""

    id: str
    filename: str
    distance_m: float | None
    elapsed_us: int | None
    metrics_ready: bool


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
        SELECT source.rowid, source.activity_id, source.filename, metrics.distance_m,
               metrics.elapsed_us, metrics.algorithm_version
        FROM activity_source AS source
        LEFT JOIN activity_metrics AS metrics USING (activity_id)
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
                "distance_m": distance,
                "elapsed_us": elapsed,
                "metrics_ready": version is not None,
            }
            for _, activity_id, filename, distance, elapsed, version in page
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
