"""SQLCipher vault bootstrap and on-disk owner binding."""

import os
import re
import shutil
from collections.abc import Callable, Generator, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from datetime import UTC, tzinfo
from enum import StrEnum
from hashlib import sha256
from itertools import groupby
from pathlib import Path
from sqlite3 import Connection
from tempfile import TemporaryDirectory
from typing import Literal, NotRequired, TypedDict, cast
from uuid import uuid4

from sqlcipher3 import dbapi2 as sqlcipher

from .activity_metrics import (
    ALGORITHM_VERSION,
    ActivityMetrics,
    GPXPreview,
    calculate_metrics,
    preview_gpx,
    preview_recording,
    tcx_metrics,
)
from .activity_schema import (
    ACTIVITY_SCHEMA_VERSION,
    correct_tcx_elapsed_durations,
    create_activity_schema,
    create_attached_source_schema,
    create_elevation_cache_schema,
    create_gpx_fingerprint_schema,
    create_map_cache_schema,
    create_poster_style_schema,
    create_road_attempt_schema,
    create_road_matching_schema,
    create_road_preference_schema,
    create_road_screen_cache_schema,
    create_tcx_schema,
)
from .backup_input import InvalidBackup
from .classifications import (
    ClassificationError,
    activity_links,
    attach_import_category,
    attach_year_tag,
    replace_activity_links,
)
from .fit import parse_fit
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
from .staged_backup import CHUNK_SIZE, EncryptedBackupStage
from .tcx import parse_tcx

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
                create_road_preference_schema(database)
                create_tcx_schema(database)
                create_attached_source_schema(database)
                correct_tcx_elapsed_durations(database)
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
            (9,),
            (10,),
            (11,),
            (12,),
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
                if version[0] <= 8:
                    create_road_screen_cache_schema(connection)
                if version[0] <= 9:
                    create_road_preference_schema(connection)
                if version[0] <= 10:
                    create_tcx_schema(connection)
                if version[0] <= 11:
                    create_attached_source_schema(connection)
                if version[0] <= 12:
                    correct_tcx_elapsed_durations(connection)
        install_spatial_index(connection)
        return connection
    except BaseException:
        connection.close()
        raise


def verify_vault_passphrase(directory: Path, owner: str, passphrase: str) -> None:
    """Verify a passphrase without retaining another database connection."""
    with closing(open_vault(directory, owner, passphrase)):
        pass


def write_encrypted_backup(
    database: Connection,
    directory: Path,
    owner: str,
    passphrase: str,
    destination: Path,
    progress: Callable[[str, int, int], None] | None = None,
) -> None:
    """Write a new encrypted snapshot while the caller serializes vault access."""
    if database.in_transaction:
        raise VaultFormatError
    verify_vault_passphrase(directory, owner, passphrase)
    descriptor = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(descriptor)
    try:
        with closing(_connect(destination, passphrase, "rw")) as backup:
            if progress is None:
                database.backup(backup)
            else:

                def copied(_status: int, remaining: int, total: int) -> None:
                    if total > 0:
                        progress("creating", total - remaining, total)

                progress("creating", 0, 0)
                database.backup(backup, pages=128, progress=copied)
        with closing(_connect(destination, passphrase, "rw")) as backup:
            if progress is not None:
                progress("checking", 0, 3)
            if backup.execute("SELECT owner FROM vault").fetchmany(2) != [(owner,)]:
                raise VaultFormatError
            if progress is not None:
                progress("checking", 1, 3)
            if backup.execute("PRAGMA cipher_integrity_check").fetchall() != []:
                raise VaultFormatError
            if progress is not None:
                progress("checking", 2, 3)
            if backup.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise VaultFormatError
            if progress is not None:
                progress("checking", 3, 3)
        with destination.open("rb") as backup_file:
            os.fsync(backup_file.fileno())
    except BaseException:
        destination.unlink()
        raise


def create_temporary_encrypted_backup(
    database: Connection,
    directory: Path,
    owner: str,
    passphrase: str,
    progress: Callable[[str, int, int], None] | None = None,
) -> TemporaryDirectory[str]:
    """Create an encrypted snapshot in a private temporary directory."""
    temporary = TemporaryDirectory(prefix=".trackatlas-export-", dir=directory.parent)
    try:
        write_encrypted_backup(
            database,
            directory,
            owner,
            passphrase,
            Path(temporary.name) / DATABASE,
            progress,
        )
    except BaseException:
        temporary.cleanup()
        raise
    return temporary


def _finish_restore_candidate(
    candidate: Path,
    owner: str,
    passphrase: str,
    progress: Callable[[str, int, int], None] | None = None,
) -> None:
    """Migrate, rebind and verify a private encrypted restore candidate."""
    database_path = candidate / DATABASE
    with closing(_connect(database_path, passphrase, "rw")) as database:
        if progress is not None:
            progress("restore_preparing", 0, 7)
        if database.execute("PRAGMA cipher_integrity_check").fetchall() != []:
            raise VaultFormatError
        if progress is not None:
            progress("restore_preparing", 1, 7)
        if database.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise VaultFormatError
        if progress is not None:
            progress("restore_preparing", 2, 7)
        if (
            database.execute(
                "SELECT 1 FROM sqlite_schema "
                "WHERE type = 'trigger' AND tbl_name = 'vault' LIMIT 1"
            ).fetchone()
            is not None
        ):
            raise VaultFormatError
        owners = database.execute("SELECT owner FROM vault").fetchmany(2)
        if (
            len(owners) != 1
            or not isinstance(owners[0][0], str)
            or not owners[0][0]
            or len(owners[0][0]) > 128
            or not owners[0][0].isascii()
            or not owners[0][0].isalnum()
        ):
            raise VaultFormatError
        original_owner = owners[0][0]

    owner_path = candidate / OWNER
    owner_path.write_text(original_owner, encoding="ascii")
    with closing(open_vault(candidate, original_owner, passphrase)) as database:
        with database:
            database.execute("UPDATE vault SET owner = ?", (owner,))

    if progress is not None:
        progress("restore_preparing", 3, 7)
    with owner_path.open("w", encoding="ascii") as owner_file:
        owner_file.write(owner)
        owner_file.flush()
        os.fsync(owner_file.fileno())
    with closing(open_vault(candidate, owner, passphrase)) as database:
        if database.execute("PRAGMA cipher_integrity_check").fetchall() != []:
            raise VaultFormatError
        if progress is not None:
            progress("restore_preparing", 4, 7)
        if database.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise VaultFormatError
        if progress is not None:
            progress("restore_preparing", 5, 7)
        if database.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise VaultFormatError
        if progress is not None:
            progress("restore_preparing", 6, 7)
    with database_path.open("rb") as database_file:
        os.fsync(database_file.fileno())
    _sync_directory(candidate)
    if progress is not None:
        progress("restore_preparing", 7, 7)


@contextmanager
def restore_candidate_from_stage(
    stage: EncryptedBackupStage,
    parent: Path,
    owner: str,
    passphrase: str,
    progress: Callable[[str, int, int], None] | None = None,
) -> Iterator[Path]:
    """Validate a staged upload and prepare its encrypted restore candidate."""
    if not owner or len(owner) > 128 or not owner.isascii() or not owner.isalnum():
        raise VaultFormatError
    with TemporaryDirectory(prefix=".trackatlas-restore-", dir=parent) as temp:
        candidate = Path(temp)
        if progress is None:
            stage.copy_validated(candidate / DATABASE, passphrase)
        else:
            stage.copy_validated(candidate / DATABASE, passphrase, progress)
        _finish_restore_candidate(candidate, owner, passphrase, progress)
        yield candidate


def recover_interrupted_restore(directory: Path, expected_owner: str | None) -> None:
    """Roll back an interrupted replacement, retaining any published candidate."""
    previous = directory.parent / f".{directory.name}.restore-previous"
    if not os.path.lexists(previous):
        return
    owner = read_owner(previous)
    if owner is None or (expected_owner is not None and owner != expected_owner):
        raise VaultFormatError
    if os.path.lexists(directory):
        if read_owner(directory) != owner:
            raise VaultFormatError
        orphan = directory.parent / f".trackatlas-recovery-{uuid4().hex}"
        directory.rename(orphan)
        _sync_directory(directory.parent)
    previous.rename(directory)
    _sync_directory(directory.parent)


def load_vault_owner(directory: Path, expected_owner: str | None) -> str | None:
    """Recover an interrupted restore before reading the public owner binding."""
    recover_interrupted_restore(directory, expected_owner)
    return read_owner(directory)


def archive_vault(directory: Path, owner: str, *, alternate: Path | None) -> None:
    """Retain a locked vault without opening it or replacing another vault."""
    if read_owner(directory) != owner:
        raise VaultFormatError
    if alternate is not None and os.path.lexists(alternate):
        raise VaultFormatError
    previous = directory.parent / f".{directory.name}.restore-previous"
    if os.path.lexists(previous):
        raise VaultFormatError
    archive = directory.parent / f".trackatlas-recovery-{uuid4().hex}"
    if os.path.lexists(archive):
        raise VaultFormatError
    directory.rename(archive)
    _sync_directory(directory.parent)


def _archive_path(storage: Path, archive_id: str) -> Path:
    """Resolve only a generated archive identifier under a known directory."""
    if not re.fullmatch(r"[ul]-[0-9a-f]{32}", archive_id):
        raise VaultFormatError
    parent = storage / "trackatlas_vaults" if archive_id[0] == "u" else storage
    return parent / f".trackatlas-recovery-{archive_id[2:]}"


class VaultArchive(TypedDict):
    """Non-sensitive archive identity and last directory modification time."""

    id: str
    modified: int


def list_vault_archives(storage: Path, owner: str) -> list[VaultArchive]:
    """List only archives with the authenticated owner's public binding."""
    archives: list[VaultArchive] = []
    for location, parent in (("u", storage / "trackatlas_vaults"), ("l", storage)):
        if not parent.exists():
            continue
        for path in parent.glob(".trackatlas-recovery-*"):
            identifier = f"{location}-{path.name.removeprefix('.trackatlas-recovery-')}"
            if not re.fullmatch(r"[ul]-[0-9a-f]{32}", identifier):
                continue
            try:
                if read_owner(path) == owner:
                    archives.append(
                        {
                            "id": identifier,
                            "modified": path.stat().st_mtime_ns // 1_000_000,
                        }
                    )
            except VaultFormatError, UnicodeError:
                continue
    return sorted(archives, key=lambda archive: archive["modified"], reverse=True)


def delete_vault_archive(storage: Path, owner: str, archive_id: str) -> None:
    """Delete only the named owner's encrypted archive, without following links."""
    path = _archive_path(storage, archive_id)
    if read_owner(path) != owner or not shutil.rmtree.avoids_symlink_attacks:
        raise VaultFormatError
    shutil.rmtree(path)
    _sync_directory(path.parent)


def prepare_archived_vault(
    storage: Path, destination: Path, owner: str, archive_id: str, passphrase: str
) -> TemporaryDirectory[str]:
    """Copy an archive intact, then authenticate and verify only its copy."""
    archive = _archive_path(storage, archive_id)
    if read_owner(archive) != owner:
        raise VaultFormatError
    temporary = TemporaryDirectory(
        prefix=".trackatlas-restore-", dir=destination.parent
    )
    candidate = Path(temporary.name)
    try:
        from .recovery_backup import _HEADER, MAGIC, restore_recovery_backup
        from .recovery_slots import MAX_SLOT_BYTES, PASSPHRASE_SLOT

        for source in archive.iterdir():
            if (
                source.name not in {OWNER, DATABASE, PASSPHRASE_SLOT}
                or source.is_symlink()
                or not source.is_file()
            ):
                raise VaultFormatError
        stage = EncryptedBackupStage(destination.parent)
        try:
            slot = archive / PASSPHRASE_SLOT
            has_slot = slot.is_file()
            if has_slot:
                slot_size = slot.stat().st_size
                database_size = (archive / DATABASE).stat().st_size
                if not 0 < slot_size <= MAX_SLOT_BYTES or database_size <= 0:
                    raise VaultFormatError
                stage.write(_HEADER.pack(MAGIC, slot_size, database_size))
                with slot.open("rb") as source_file:
                    while chunk := source_file.read(CHUNK_SIZE):
                        stage.write(chunk)
            with (archive / DATABASE).open("rb") as source_file:
                while chunk := source_file.read(CHUNK_SIZE):
                    stage.write(chunk)
            stage.finish()
            if has_slot:
                with restore_recovery_backup(
                    stage,
                    destination.parent,
                    owner,
                    passphrase,
                    recovery=False,
                    expected_source_owner=owner,
                ) as verified:
                    for source in verified.iterdir():
                        source.rename(candidate / source.name)
            else:
                stage.copy_validated(candidate / DATABASE, passphrase)
        finally:
            stage.close()
        if not has_slot:
            (candidate / OWNER).write_text(owner, encoding="ascii")
            with closing(open_vault(candidate, owner, passphrase)):
                pass
            _finish_restore_candidate(candidate, owner, passphrase)
        else:
            _sync_directory(candidate)
        return temporary
    except BaseException:
        temporary.cleanup()
        raise


def publish_restore_candidate(
    candidate: Path, directory: Path, owner: str, *, replace: bool
) -> None:
    """Publish a verified candidate, retaining any previous vault for recovery."""
    if candidate.parent != directory.parent or read_owner(candidate) != owner:
        raise VaultFormatError
    previous = directory.parent / f".{directory.name}.restore-previous"
    if os.path.lexists(previous):
        raise VaultFormatError
    existing_owner = read_owner(directory)
    if existing_owner is not None and (not replace or existing_owner != owner):
        raise VaultFormatError
    try:
        if existing_owner is not None:
            directory.rename(previous)
            _sync_directory(directory.parent)
        candidate.rename(directory)
        _sync_directory(directory.parent)
        if existing_owner is not None:
            archive = directory.parent / f".trackatlas-recovery-{uuid4().hex}"
            previous.rename(archive)
            _sync_directory(directory.parent)
    except OSError:
        recover_interrupted_restore(directory, owner)
        raise


def change_vault_passphrase(
    database: Connection, directory: Path, owner: str, passphrase: str
) -> None:
    """Re-encrypt the open vault and verify the new passphrase independently."""
    # reset_key calls sqlite3_rekey directly rather than embedding secrets in SQL.
    database.reset_key(passphrase)  # type: ignore[attr-defined]
    verify_vault_passphrase(directory, owner, passphrase)


RESTORE_INPUT_ERRORS = (
    UnicodeError,
    sqlcipher.DatabaseError,
    VaultFormatError,
    InvalidBackup,
)
STORAGE_ERRORS = (OSError, *RESTORE_INPUT_ERRORS)


class ImportResult(StrEnum):
    """The outcome of one encrypted GPX import attempt."""

    IMPORTED = "imported"
    ATTACHED = "attached"
    DUPLICATE = "duplicate"
    NORMALIZED_DUPLICATE = "normalized_duplicate"
    DUPLICATE_CHECK_PENDING = "duplicate_check_pending"


@dataclass(slots=True)
class ImportChoices:
    """Validated category and profile choices for an import document."""

    category: str | None = None
    new_category: str | None = None
    profile: str | None = None
    overrides: dict[int, dict[str, str | None]] = field(default_factory=dict)
    attach_to: tuple[str, ...] = ()


def _source_already_attached(connection: Connection, digest: bytes) -> bool:
    return (
        connection.execute(
            "SELECT 1 FROM activity_attached_document WHERE digest = ?", (digest,)
        ).fetchone()
        is not None
    )


def attach_activity_source(
    connection: Connection,
    filename: str,
    content: bytes,
    source_format: Literal["gpx", "tcx", "fit"],
    targets: tuple[str, ...],
) -> ImportResult:
    """Attach all document members atomically after rechecking their suggestions."""
    digest = sha256(content).digest()
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        already_primary = connection.execute(
            """
            SELECT 1 FROM activity_source WHERE sha256 = ?
            UNION ALL SELECT 1 FROM activity_tcx_document WHERE digest = ?
            LIMIT 1
            """,
            (digest, digest),
        ).fetchone()
        if already_primary or _source_already_attached(connection, digest):
            return ImportResult.DUPLICATE
        if source_format == "gpx":
            members: list[GPXPreview] = [preview_gpx(connection, content, UTC)]
        else:
            members = list(
                preview_recording(connection, content, UTC, source_format)["activities"]
            )
        if len(targets) != len(members) or any(
            not any(
                match["id"] == target and match["can_attach"]
                for match in member.get("possible_matches", [])
            )
            for target, member in zip(targets, members)
        ):
            raise ClassificationError("attachment_unavailable")
        document = uuid4().hex
        connection.execute(
            "INSERT INTO activity_attached_document VALUES (?, ?, ?, ?)",
            (document, digest, filename, content),
        )
        connection.executemany(
            "INSERT INTO activity_attached_source VALUES (?, ?, ?, ?)",
            [
                (target, document, source_format, ordinal)
                for ordinal, target in enumerate(targets)
            ],
        )
    return ImportResult.ATTACHED


def import_gpx(
    connection: Connection,
    filename: str,
    content: bytes,
    year_tag_zone: tzinfo | None = None,
    display_name: str | None = None,
    choices: ImportChoices | None = None,
    imported: list[str] | None = None,
) -> ImportResult:
    """Check duplicates and store each accepted GPX in one transaction."""
    digest = sha256(content).digest()
    duplicate_query = "SELECT 1 FROM activity_source WHERE sha256 = ?"
    if connection.execute(
        duplicate_query, (digest,)
    ).fetchone() or _source_already_attached(connection, digest):
        return ImportResult.DUPLICATE
    track = parse_gpx(content)
    activity_id = uuid4().hex
    name = (display_name or track.name or filename)[:255]

    with connection:
        connection.execute("BEGIN IMMEDIATE")
        if connection.execute(
            duplicate_query, (digest,)
        ).fetchone() or _source_already_attached(connection, digest):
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
        metrics = calculate_metrics(
            segment for track_segments in track.tracks for segment in track_segments
        )
        _store_recorded_activity(connection, activity_id, track.tracks, metrics)
        _remember_fingerprint(connection, activity_id, fingerprint)
        _apply_import_choices(
            connection, activity_id, metrics, year_tag_zone, choices, 0
        )
    if imported is not None:
        imported.append(activity_id)
    return ImportResult.IMPORTED


def _store_recorded_activity(
    connection: Connection,
    activity_id: str,
    tracks: list[list[list[Point]]],
    metrics: ActivityMetrics,
) -> None:
    """Persist common route data and summaries inside the import transaction."""
    _insert_metrics(connection, activity_id, metrics)
    for track_index, segments in enumerate(tracks):
        connection.execute(
            "INSERT INTO activity_track VALUES (?, ?)", (activity_id, track_index)
        )
        for segment_index, points in enumerate(segments):
            segment = (activity_id, track_index, segment_index)
            connection.execute("INSERT INTO activity_segment VALUES (?, ?, ?)", segment)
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
    display_paths = [
        [(point.latitude, point.longitude) for point in points]
        for segments in tracks
        for points in reliable_display_paths(segments)
    ]
    overview, limited = simplify_paths(
        display_paths, OVERVIEW_TOLERANCE_M, OVERVIEW_POINTS_PER_ACTIVITY
    )
    if not limited:
        row = overview_row(
            activity_id,
            OVERVIEW_TOLERANCE_M,
            sum(len(segment) for segments in tracks for segment in segments),
            overview,
        )
        store_overviews(connection, [row])


def _apply_import_choices(
    connection: Connection,
    activity_id: str,
    metrics: ActivityMetrics,
    year_tag_zone: tzinfo | None,
    choices: ImportChoices | None,
    ordinal: int,
) -> None:
    if year_tag_zone is not None and metrics.recorded_start_us is not None:
        attach_year_tag(
            connection,
            activity_id,
            recorded_date(metrics.recorded_start_us, year_tag_zone)[:4],
        )
    if choices is not None:
        choice = choices.overrides.get(ordinal, {})
        attach_import_category(
            connection,
            activity_id,
            choice.get("category", choices.category),
            choices.new_category if "category" not in choice else None,
        )
        profile = choice.get("profile", choices.profile)
        if profile and profile != "pending":
            connection.execute(
                "INSERT INTO activity_road_preference VALUES (?, ?, 1)",
                (activity_id, profile),
            )


def import_recording(
    connection: Connection,
    filename: str,
    content: bytes,
    year_tag_zone: tzinfo | None,
    display_name: str | None,
    choices: ImportChoices | None,
    imported: list[str],
    source_format: Literal["tcx", "fit"],
) -> ImportResult:
    """Store all members atomically and retain one copy of the exact source."""
    digest = sha256(content).digest()
    duplicate_query = "SELECT 1 FROM activity_tcx_document WHERE digest = ?"
    if connection.execute(
        duplicate_query, (digest,)
    ).fetchone() or _source_already_attached(connection, digest):
        return ImportResult.DUPLICATE
    activities = parse_fit(content) if source_format == "fit" else parse_tcx(content)
    if choices and any(ordinal >= len(activities) for ordinal in choices.overrides):
        raise ClassificationError("invalid_request")
    ids: list[str] = []
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        if connection.execute(
            duplicate_query, (digest,)
        ).fetchone() or _source_already_attached(connection, digest):
            return ImportResult.DUPLICATE
        connection.execute(
            "INSERT INTO activity_tcx_document VALUES (?, ?)", (digest, content)
        )
        for ordinal, normalized in enumerate(activities):
            activity_id = uuid4().hex
            stem = display_name or filename.rsplit(".", 1)[0].strip() or filename
            suffix = f" ({ordinal + 1})" if len(activities) > 1 else ""
            name = stem[: 255 - len(suffix)] + suffix
            connection.execute(
                "INSERT INTO activity (id, name) VALUES (?, ?)", (activity_id, name)
            )
            # Existing source-dependent foreign keys and row IDs are kept.
            # The existing TCX document tables also hold FIT files. Keep the
            # original identity for TCX imports and one encrypted copy per source.
            identity = sha256(
                f"TrackAtlas {source_format.upper()} member\0".encode()
                + digest
                + ordinal.to_bytes(4)
            ).digest()
            connection.execute(
                "INSERT INTO activity_source VALUES (?, ?, ?, ?, ?)",
                (activity_id, source_format, filename, digest, identity),
            )
            connection.execute(
                "INSERT INTO activity_tcx_member VALUES (?, ?, ?)",
                (activity_id, digest, ordinal),
            )
            metrics = tcx_metrics(normalized)
            _store_recorded_activity(
                connection, activity_id, normalized.tracks, metrics
            )
            _apply_import_choices(
                connection, activity_id, metrics, year_tag_zone, choices, ordinal
            )
            ids.append(activity_id)
    imported.extend(ids)
    return ImportResult.IMPORTED


def read_activity_segments(
    connection: Connection, activity_id: str
) -> list[list[Point]] | None:
    """Read coordinates for analysis using GPX quality fields where available."""
    original = read_original_gpx(connection, activity_id)
    if original is not None:
        track = parse_gpx(original, speed_analysis=True)
        return [segment for segments in track.tracks for segment in segments]
    if not connection.execute(
        "SELECT 1 FROM activity_tcx_member WHERE activity_id = ?", (activity_id,)
    ).fetchone():
        return None
    rows = connection.execute(
        """
        SELECT track_index, segment_index, latitude, longitude, elevation_m,
               recorded_at_us
        FROM activity_point WHERE activity_id = ?
        ORDER BY track_index, segment_index, point_index
        """,
        (activity_id,),
    )
    return [
        [
            Point(latitude, longitude, elevation, timestamp)
            for _, _, latitude, longitude, elevation, timestamp in segment
        ]
        for _, segment in groupby(rows, key=lambda row: row[:2])
    ]


def read_original_activity(
    connection: Connection, activity_id: str, source_id: str | None = None
) -> bytes | None:
    """Export the primary or explicitly requested attached original."""
    if source_id is not None:
        attached = connection.execute(
            """
            SELECT document.content
            FROM activity_attached_source AS source
            JOIN activity_attached_document AS document
                ON document.id = source.document_id
            WHERE source.activity_id = ? AND document.id = ?
                AND length(document.content) <= ?
            """,
            (activity_id, source_id, MAX_GPX_BYTES),
        ).fetchone()
        return cast(bytes, attached[0]) if attached else None
    row = connection.execute(
        """
        SELECT CASE WHEN source.format IN ('tcx', 'fit') THEN document.content
                    ELSE source.content END
        FROM activity_source AS source
        LEFT JOIN activity_tcx_member AS member USING (activity_id)
        LEFT JOIN activity_tcx_document AS document ON document.digest = member.digest
        WHERE source.activity_id = ? AND source.format IN ('gpx', 'tcx', 'fit')
            AND length(CASE WHEN source.format IN ('tcx', 'fit') THEN document.content
                            ELSE source.content END) <= ?
        """,
        (activity_id, MAX_GPX_BYTES),
    ).fetchone()
    if row is None or row[0] is None or len(row[0]) > MAX_GPX_BYTES:
        return None
    return cast(bytes, row[0])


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


def ensure_activity_metrics(connection: Connection, activity_id: str) -> bool:
    """Use recorded import metrics or calculate missing legacy GPX metrics."""
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            """
            SELECT source.format, metrics.algorithm_version
            FROM activity_source AS source
            LEFT JOIN activity_metrics AS metrics USING (activity_id)
            WHERE source.activity_id = ? AND source.format IN ('gpx', 'tcx', 'fit')
            """,
            (activity_id,),
        ).fetchone()
        if row is None:
            return False
        source_format, version = row
        if source_format != "gpx":
            # TCX and FIT summaries are saved on import and can include lap totals.
            return version is not None
        if version == ALGORITHM_VERSION:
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
        WHERE source.format IN ('gpx', 'tcx', 'fit') AND source.rowid <= ?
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
