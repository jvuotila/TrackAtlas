"""Versioned encrypted backup container for recovery-enabled vaults."""

from __future__ import annotations

import os
import re
import shutil
import struct
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from sqlite3 import Connection
from tempfile import TemporaryDirectory

from .backup_input import InvalidBackup
from .recovery_slots import (
    MAX_SLOT_BYTES,
    PASSPHRASE_SLOT,
    SlotMaterial,
    open_recovery_vault,
    read_key_slot,
    write_key_slot,
)
from .staged_backup import CHUNK_SIZE, EncryptedBackupStage, StagedBackupSlice
from .storage import DATABASE, _connect, _finish_restore_candidate, _sync_directory

MAGIC = b"TRACKATLASRKEY1\x00"
_HEADER = struct.Struct(">16sQQ")
_VAULT_ID = re.compile(r"[0-9a-f]{32}")
_RECOVERY_KEY = re.compile(r"[0-9a-f]{64}")
_BINDING_SCHEMA = "CREATE TABLE recovery_binding (vault_id TEXT NOT NULL)"


def is_recovery_backup(stage: EncryptedBackupStage) -> bool:
    """Recognize the versioned container without consuming its input."""
    return stage.read_at(0, len(MAGIC)) == MAGIC


def _read_binding(database: Connection) -> str:
    database.execute("PRAGMA trusted_schema = OFF")
    if database.execute("PRAGMA trusted_schema").fetchone() != (0,):
        raise InvalidBackup
    schema = database.execute(
        "SELECT type, sql FROM sqlite_schema WHERE name = 'recovery_binding'"
    ).fetchall()
    if schema != [("table", _BINDING_SCHEMA)]:
        raise InvalidBackup
    rows = database.execute("SELECT vault_id FROM recovery_binding").fetchmany(2)
    if (
        len(rows) != 1
        or not isinstance(rows[0][0], str)
        or not _VAULT_ID.fullmatch(rows[0][0])
    ):
        raise InvalidBackup
    return str(rows[0][0])


def create_recovery_backup(
    database: Connection,
    directory: Path,
    owner: str,
    passphrase: str,
    progress: Callable[[str, int, int], None] | None = None,
) -> TemporaryDirectory[str]:
    """Build a bounded-memory encrypted snapshot while vault access is serialized."""
    if database.in_transaction:
        raise InvalidBackup
    material = read_key_slot(directory / PASSPHRASE_SLOT, passphrase)
    with closing(open_recovery_vault(directory, owner, passphrase, recovery=False)):
        pass
    if database.execute("SELECT owner FROM vault").fetchmany(2) != [(owner,)]:
        raise InvalidBackup
    if database.execute("SELECT vault_id FROM recovery_binding").fetchmany(2) != [
        (material.vault_id,)
    ]:
        raise InvalidBackup
    temporary = TemporaryDirectory(prefix=".trackatlas-export-", dir=directory.parent)
    work = Path(temporary.name)
    try:
        snapshot = work / DATABASE
        descriptor = os.open(snapshot, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(descriptor)
        with closing(_connect(snapshot, material.vault_secret, "rw")) as target:
            if progress is None:
                database.backup(target)
            else:

                def copied(_status: int, remaining: int, total: int) -> None:
                    if total > 0:
                        progress("creating", total - remaining, total)

                progress("creating", 0, 0)
                database.backup(target, pages=128, progress=copied)
        with closing(_connect(snapshot, material.vault_secret, "ro")) as target:
            if progress is not None:
                progress("checking", 0, 3)
            if target.execute("PRAGMA cipher_integrity_check").fetchall() != []:
                raise InvalidBackup
            if progress is not None:
                progress("checking", 1, 3)
            if target.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise InvalidBackup
            if progress is not None:
                progress("checking", 2, 3)
            if target.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise InvalidBackup
            if target.execute("SELECT owner FROM vault").fetchmany(2) != [(owner,)]:
                raise InvalidBackup
            if _read_binding(target) != material.vault_id:
                raise InvalidBackup
            if progress is not None:
                progress("checking", 3, 3)
        slot = directory / PASSPHRASE_SLOT
        slot_size, database_size = slot.stat().st_size, snapshot.stat().st_size
        if not 0 < slot_size <= MAX_SLOT_BYTES or database_size <= 0:
            raise InvalidBackup
        container = work / "backup"
        descriptor = os.open(container, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(descriptor, "wb") as output:
            output.write(_HEADER.pack(MAGIC, slot_size, database_size))
            with slot.open("rb") as source:
                shutil.copyfileobj(source, output, CHUNK_SIZE)
            with snapshot.open("rb") as source:
                shutil.copyfileobj(source, output, CHUNK_SIZE)
            output.flush()
            os.fsync(output.fileno())
        if container.stat().st_size != _HEADER.size + slot_size + database_size:
            raise OSError("Encrypted backup size changed during creation")
        snapshot.unlink()
        return temporary
    except BaseException:
        temporary.cleanup()
        raise


@contextmanager
def restore_recovery_backup(
    stage: EncryptedBackupStage,
    parent: Path,
    owner: str,
    credential: str,
    *,
    recovery: bool,
    new_passphrase: str | None = None,
    progress: Callable[[str, int, int], None] | None = None,
    expected_source_owner: str | None = None,
) -> Iterator[Path]:
    """Authenticate a staged container into an unpublished encrypted candidate."""
    header = stage.read_at(0, _HEADER.size)
    if len(header) != _HEADER.size:
        raise InvalidBackup
    magic, slot_size, database_size = _HEADER.unpack(header)
    if (
        magic != MAGIC
        or not 0 < slot_size <= MAX_SLOT_BYTES
        or database_size <= 0
        or _HEADER.size + slot_size + database_size != stage.size
    ):
        raise InvalidBackup
    if recovery and (not _RECOVERY_KEY.fullmatch(credential) or not new_passphrase):
        raise InvalidBackup
    slot = StagedBackupSlice(stage, _HEADER.size, slot_size)
    source = StagedBackupSlice(stage, _HEADER.size + slot_size, database_size)
    with TemporaryDirectory(prefix=".trackatlas-restore-", dir=parent) as temporary:
        candidate = Path(temporary)
        if recovery:
            secret = credential
            material = None
        else:
            slot.copy_validated(candidate / PASSPHRASE_SLOT, credential, key_slot=True)
            material = read_key_slot(candidate / PASSPHRASE_SLOT, credential)
            secret = material.vault_secret
        source.copy_validated(candidate / DATABASE, secret, progress)
        with closing(_connect(candidate / DATABASE, secret, "ro")) as database:
            vault_id = _read_binding(database)
            if expected_source_owner is not None and database.execute(
                "SELECT owner FROM vault"
            ).fetchmany(2) != [(expected_source_owner,)]:
                raise InvalidBackup
        if material is not None and material.vault_id != vault_id:
            raise InvalidBackup
        _finish_restore_candidate(candidate, owner, secret, progress)
        if recovery:
            assert new_passphrase is not None
            write_key_slot(
                candidate / PASSPHRASE_SLOT,
                new_passphrase,
                SlotMaterial(vault_id, secret),
            )
            restored_passphrase = new_passphrase
        else:
            restored_passphrase = credential
        with closing(
            open_recovery_vault(
                candidate,
                owner,
                restored_passphrase,
                recovery=False,
            )
        ):
            pass
        _sync_directory(candidate)
        yield candidate
