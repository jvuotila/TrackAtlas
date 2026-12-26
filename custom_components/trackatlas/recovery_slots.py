"""SQLCipher-protected credentials for the experimental recovery-enabled vault."""

from __future__ import annotations

import os
import re
import secrets
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from sqlite3 import Connection
from tempfile import TemporaryDirectory

from .storage import (
    DATABASE,
    OWNER,
    VaultFormatError,
    _connect,
    _sync_directory,
    open_vault,
    read_owner,
    verify_vault_passphrase,
)

PASSPHRASE_SLOT = "passphrase.slot"
MAX_SLOT_BYTES = 1024 * 1024
_SLOT_SCHEMA = (
    "CREATE TABLE key_slot (vault_id TEXT NOT NULL, vault_secret TEXT NOT NULL)"
)
_HEX_SECRET = re.compile(r"[0-9a-f]{64}")
_VAULT_ID = re.compile(r"[0-9a-f]{32}")


@dataclass(frozen=True, repr=False)
class SlotMaterial:
    """Vault identity and secret recovered from an authenticated key slot."""

    vault_id: str
    vault_secret: str


@dataclass(frozen=True, repr=False)
class NewRecoveryKey:
    """New key material; the recovery key must be delivered to its owner."""

    material: SlotMaterial
    recovery_key: str


@dataclass(repr=False)
class PreparedRecoveryVault:
    """Unpublished encrypted candidate and its newly generated recovery key."""

    temporary: TemporaryDirectory[str]
    recovery_key: str


def recovery_enabled(directory: Path) -> bool:
    """Detect a recovery-enabled vault without opening its encrypted data."""
    path = directory / PASSPHRASE_SLOT
    if not os.path.lexists(path):
        return False
    if path.is_symlink() or not path.is_file():
        raise VaultFormatError
    return True


def _validate_material(material: SlotMaterial) -> None:
    if not _VAULT_ID.fullmatch(material.vault_id) or not _HEX_SECRET.fullmatch(
        material.vault_secret
    ):
        raise VaultFormatError


def write_key_slot(path: Path, credential: str, material: SlotMaterial) -> None:
    """Write one new encrypted slot; never replace an existing file."""
    _validate_material(material)
    if not credential:
        raise VaultFormatError
    descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(descriptor)
    try:
        with closing(_connect(path, credential, "rw")) as database:
            database.execute("PRAGMA journal_mode = DELETE")
            with database:
                database.execute(_SLOT_SCHEMA)
                database.execute(
                    "INSERT INTO key_slot VALUES (?, ?)",
                    (material.vault_id, material.vault_secret),
                )
        if read_key_slot(path, credential) != material:
            raise VaultFormatError
        with path.open("rb") as slot_file:
            os.fsync(slot_file.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def read_key_slot(path: Path, credential: str) -> SlotMaterial:
    """Authenticate and read a slot without accepting unexpected schema or rows."""
    if (
        not credential
        or path.is_symlink()
        or not path.is_file()
        or not 0 < path.stat().st_size <= MAX_SLOT_BYTES
        or any(
            os.path.lexists(path.with_name(path.name + suffix))
            for suffix in ("-journal", "-wal", "-shm")
        )
    ):
        raise VaultFormatError
    with closing(_connect(path, credential, "ro")) as database:
        database.execute("PRAGMA trusted_schema = OFF")
        if database.execute("PRAGMA trusted_schema").fetchone() != (0,):
            raise VaultFormatError
        if database.execute("PRAGMA cipher_integrity_check").fetchall() != []:
            raise VaultFormatError
        if database.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise VaultFormatError
        schema = database.execute(
            "SELECT type, name, sql FROM sqlite_schema"
        ).fetchall()
        if schema != [("table", "key_slot", _SLOT_SCHEMA)]:
            raise VaultFormatError
        rows = database.execute(
            "SELECT vault_id, vault_secret FROM key_slot LIMIT 2"
        ).fetchall()
        if len(rows) != 1 or not all(isinstance(value, str) for value in rows[0]):
            raise VaultFormatError
        material = SlotMaterial(*rows[0])
        _validate_material(material)
        return material


def create_recovery_key(
    directory: Path, passphrase: str, recovery_key: str | None = None
) -> NewRecoveryKey:
    """Create a passphrase slot in a private candidate directory."""
    passphrase_slot = directory / PASSPHRASE_SLOT
    if os.path.lexists(passphrase_slot):
        raise VaultFormatError
    if recovery_key is None:
        recovery_key = secrets.token_hex(32)
    if not _HEX_SECRET.fullmatch(recovery_key):
        raise VaultFormatError
    material = SlotMaterial(secrets.token_hex(16), recovery_key)
    write_key_slot(passphrase_slot, passphrase, material)
    return NewRecoveryKey(material, material.vault_secret)


def prepare_recovery_vault(
    database: Connection,
    directory: Path,
    owner: str,
    passphrase: str,
    recovery_key: str | None = None,
) -> PreparedRecoveryVault:
    """Copy a legacy vault to an encrypted candidate without publishing it.

    The caller must serialize vault access until the candidate is published or
    discarded. A candidate is a snapshot and cannot absorb later writes.
    """
    if database.in_transaction:
        raise VaultFormatError
    verify_vault_passphrase(directory, owner, passphrase)
    if database.execute("SELECT owner FROM vault").fetchmany(2) != [(owner,)]:
        raise VaultFormatError
    if (
        database.execute(
            "SELECT 1 FROM sqlite_schema WHERE name = 'recovery_binding'"
        ).fetchone()
        is not None
    ):
        raise VaultFormatError
    temporary = TemporaryDirectory(
        prefix=".trackatlas-recovery-setup-", dir=directory.parent
    )
    candidate = Path(temporary.name)
    try:
        slots = create_recovery_key(candidate, passphrase, recovery_key)
        candidate_database = candidate / DATABASE
        descriptor = os.open(
            candidate_database, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600
        )
        os.close(descriptor)
        with closing(
            _connect(candidate_database, slots.material.vault_secret, "rw")
        ) as target:
            database.backup(target)
            with target:
                target.execute("CREATE TABLE recovery_binding (vault_id TEXT NOT NULL)")
                target.execute(
                    "INSERT INTO recovery_binding VALUES (?)",
                    (slots.material.vault_id,),
                )
        owner_path = candidate / OWNER
        with owner_path.open("x", encoding="ascii") as owner_file:
            owner_file.write(owner)
            owner_file.flush()
            os.fsync(owner_file.fileno())
        with closing(
            open_vault(candidate, owner, slots.material.vault_secret)
        ) as target:
            if target.execute("PRAGMA cipher_integrity_check").fetchall() != []:
                raise VaultFormatError
            if target.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise VaultFormatError
            if target.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise VaultFormatError
            if target.execute("SELECT vault_id FROM recovery_binding").fetchmany(2) != [
                (slots.material.vault_id,)
            ]:
                raise VaultFormatError
        if read_key_slot(candidate / PASSPHRASE_SLOT, passphrase) != slots.material:
            raise VaultFormatError
        with candidate_database.open("rb") as candidate_file:
            os.fsync(candidate_file.fileno())
        _sync_directory(candidate)
        return PreparedRecoveryVault(temporary, slots.recovery_key)
    except BaseException:
        temporary.cleanup()
        raise


def open_recovery_vault(
    directory: Path, owner: str, credential: str, *, recovery: bool
) -> Connection:
    """Open a candidate only after authenticating its slot and vault binding."""
    if read_owner(directory) != owner:
        raise VaultFormatError
    if recovery:
        if not _HEX_SECRET.fullmatch(credential):
            raise VaultFormatError
        secret = credential
        expected_id = None
    else:
        material = read_key_slot(directory / PASSPHRASE_SLOT, credential)
        secret = material.vault_secret
        expected_id = material.vault_id
    with closing(_connect(directory / DATABASE, secret, "ro")) as check:
        if check.execute("SELECT owner FROM vault").fetchmany(2) != [(owner,)]:
            raise VaultFormatError
        rows = check.execute("SELECT vault_id FROM recovery_binding").fetchmany(2)
        if (
            len(rows) != 1
            or not isinstance(rows[0][0], str)
            or not _VAULT_ID.fullmatch(rows[0][0])
            or (expected_id is not None and rows[0][0] != expected_id)
        ):
            raise VaultFormatError
    return open_vault(directory, owner, secret)


def open_compatible_vault(
    directory: Path, owner: str, passphrase: str, *, enabled: bool
) -> Connection:
    """Open a legacy or recovery-enabled vault without silently downgrading."""
    if enabled:
        return open_recovery_vault(directory, owner, passphrase, recovery=False)
    database = open_vault(directory, owner, passphrase)
    try:
        if (
            database.execute(
                "SELECT 1 FROM sqlite_schema WHERE name = 'recovery_binding'"
            ).fetchone()
            is not None
        ):
            raise VaultFormatError
        return database
    except BaseException:
        database.close()
        raise


def verify_compatible_passphrase(
    directory: Path, owner: str, passphrase: str, *, enabled: bool
) -> None:
    """Check a user's passphrase for either supported vault format."""
    with closing(open_compatible_vault(directory, owner, passphrase, enabled=enabled)):
        pass


def verify_recovery_key(directory: Path, owner: str, recovery_key: str) -> None:
    """Verify a recovery key without retaining another database connection."""
    with closing(open_recovery_vault(directory, owner, recovery_key, recovery=True)):
        pass


def replace_passphrase_slot(
    directory: Path, owner: str, credential: str, new_passphrase: str, *, recovery: bool
) -> None:
    """Replace the passphrase slot after authenticating the bound vault.

    The caller must serialize access and treat any publication error as
    uncertain: replacement may already have taken place.
    """
    with closing(
        open_recovery_vault(directory, owner, credential, recovery=recovery)
    ) as database:
        if recovery:
            vault_id = database.execute(
                "SELECT vault_id FROM recovery_binding"
            ).fetchone()[0]
            material = SlotMaterial(vault_id, credential)
        else:
            material = read_key_slot(directory / PASSPHRASE_SLOT, credential)
    temporary = directory / f".passphrase-slot-{secrets.token_hex(16)}"
    created = False
    try:
        write_key_slot(temporary, new_passphrase, material)
        created = True
        os.replace(temporary, directory / PASSPHRASE_SLOT)
        _sync_directory(directory)
        with closing(
            open_recovery_vault(directory, owner, new_passphrase, recovery=False)
        ):
            pass
    finally:
        if created:
            temporary.unlink(missing_ok=True)
