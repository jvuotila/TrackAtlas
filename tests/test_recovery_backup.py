"""Verify recovery-key backup primitives using synthetic SQLCipher vaults."""

import sqlite3
import struct
from contextlib import closing, contextmanager
from importlib import import_module
from pathlib import Path

import pytest
from sqlcipher3 import dbapi2 as sqlcipher

OWNER = "syntheticowner"
DESTINATION_OWNER = "anotherowner"
PASSPHRASE = "synthetic original passphrase"
NEW_PASSPHRASE = "synthetic replacement passphrase"
MARKER = b"synthetic-private-track-marker"


@pytest.fixture
def modules(hass, enable_custom_integrations):
    return (
        import_module("custom_components.trackatlas.storage"),
        import_module("custom_components.trackatlas.recovery_slots"),
        import_module("custom_components.trackatlas.recovery_backup"),
        import_module("custom_components.trackatlas.staged_backup"),
    )


@contextmanager
def sample_backup(modules, parent):
    storage, slots, backup, _ = modules
    directory = parent / "source"
    storage.create_vault(directory, OWNER, PASSPHRASE)
    with closing(storage.open_vault(directory, OWNER, PASSPHRASE)) as database:
        with database:
            database.execute("CREATE TABLE synthetic_test (content BLOB)")
            database.execute("INSERT INTO synthetic_test VALUES (?)", (MARKER,))
        prepared = slots.prepare_recovery_vault(database, directory, OWNER, PASSPHRASE)
    candidate = Path(prepared.temporary.name)
    try:
        with closing(
            slots.open_recovery_vault(candidate, OWNER, PASSPHRASE, recovery=False)
        ) as database:
            output = backup.create_recovery_backup(
                database, candidate, OWNER, PASSPHRASE
            )
        try:
            yield Path(output.name) / "backup", prepared.recovery_key
        finally:
            output.cleanup()
    finally:
        prepared.temporary.cleanup()


@contextmanager
def staged(modules, parent, data):
    stage = modules[3].EncryptedBackupStage(parent)
    try:
        stage.write(data)
        stage.finish()
        yield stage
    finally:
        stage.close()


@pytest.mark.parametrize("recovery", [False, True])
def test_backup_restores_with_either_credential_and_rebinds_owner(
    modules, tmp_path, recovery
):
    storage, slots, backup, _ = modules
    with sample_backup(modules, tmp_path) as (source, recovery_key):
        contents = source.read_bytes()
        assert MARKER not in contents
        assert PASSPHRASE.encode() not in contents
        assert recovery_key.encode() not in contents
        with staged(modules, tmp_path, contents) as stage:
            assert backup.is_recovery_backup(stage)
            credential = recovery_key if recovery else PASSPHRASE
            passphrase = NEW_PASSPHRASE if recovery else PASSPHRASE
            with backup.restore_recovery_backup(
                stage,
                tmp_path,
                DESTINATION_OWNER,
                credential,
                recovery=recovery,
                new_passphrase=NEW_PASSPHRASE if recovery else None,
            ) as candidate:
                with closing(
                    slots.open_recovery_vault(
                        candidate, DESTINATION_OWNER, passphrase, recovery=False
                    )
                ) as database:
                    assert database.execute(
                        "SELECT content FROM synthetic_test"
                    ).fetchone() == (MARKER,)
                with closing(
                    slots.open_recovery_vault(
                        candidate, DESTINATION_OWNER, recovery_key, recovery=True
                    )
                ):
                    pass
                assert (candidate / storage.OWNER).read_text() == DESTINATION_OWNER
                for path in candidate.iterdir():
                    assert MARKER not in path.read_bytes()
        assert source.read_bytes() == contents


@pytest.mark.parametrize("damage", ["wrong", "truncated", "suffix", "slot", "database"])
def test_recovery_backup_rejects_bad_inputs_without_leaving_candidates(
    modules, tmp_path, damage
):
    _, slots, backup, _ = modules
    with sample_backup(modules, tmp_path) as (source, _):
        data = bytearray(source.read_bytes())
        magic, slot_size, _ = struct.unpack(">16sQQ", data[:32])
        assert magic == backup.MAGIC
        if damage == "truncated":
            del data[-1:]
        elif damage == "suffix":
            data.extend(b"synthetic")
        elif damage == "slot":
            data[32 + slot_size - 100] ^= 0x55
        elif damage == "database":
            data[-100] ^= 0x55
        password = "synthetic wrong passphrase" if damage == "wrong" else PASSPHRASE
        with staged(modules, tmp_path, data) as stage:
            with pytest.raises(
                (ValueError, OSError, sqlcipher.DatabaseError, slots.VaultFormatError)
            ):
                with backup.restore_recovery_backup(
                    stage, tmp_path, DESTINATION_OWNER, password, recovery=False
                ):
                    pass
        assert not list(tmp_path.glob(".trackatlas-restore-*"))


def test_recovery_restore_never_persists_untrusted_slot_bytes(modules, tmp_path):
    _, slots, backup, _ = modules
    untrusted = b"synthetic untrusted private slot content"
    with sample_backup(modules, tmp_path) as (source, recovery_key):
        contents = source.read_bytes()
        _, slot_size, db_size = struct.unpack(">16sQQ", contents[:32])
        database = contents[32 + slot_size :]
        modified = struct.pack(">16sQQ", backup.MAGIC, len(untrusted), db_size)
        modified += untrusted + database
        with staged(modules, tmp_path, modified) as stage:
            with backup.restore_recovery_backup(
                stage,
                tmp_path,
                DESTINATION_OWNER,
                recovery_key,
                recovery=True,
                new_passphrase=NEW_PASSPHRASE,
            ) as candidate:
                for path in candidate.iterdir():
                    assert untrusted not in path.read_bytes()
                with sqlite3.connect(candidate / slots.PASSPHRASE_SLOT) as database:
                    with pytest.raises(sqlite3.DatabaseError):
                        database.execute("SELECT * FROM key_slot").fetchall()


def test_recovery_restore_rejects_wrong_key_and_requires_new_passphrase(
    modules, tmp_path
):
    _, _, backup, _ = modules
    with sample_backup(modules, tmp_path) as (source, recovery_key):
        with staged(modules, tmp_path, source.read_bytes()) as stage:
            for credential, new in (("0" * 64, NEW_PASSPHRASE), (recovery_key, None)):
                with pytest.raises((ValueError, sqlcipher.DatabaseError)):
                    with backup.restore_recovery_backup(
                        stage,
                        tmp_path,
                        DESTINATION_OWNER,
                        credential,
                        recovery=True,
                        new_passphrase=new,
                    ):
                        pass
        assert not list(tmp_path.glob(".trackatlas-restore-*"))


def test_backup_rejects_mismatched_slot_and_database(modules, tmp_path):
    _, _, backup, _ = modules
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir()
    second.mkdir()
    with (
        sample_backup(modules, first) as (source_a, _),
        sample_backup(modules, second) as (source_b, _),
    ):
        data_a, data_b = source_a.read_bytes(), source_b.read_bytes()
        _, slot_a_size, db_size = struct.unpack(">16sQQ", data_a[:32])
        _, slot_b_size, _ = struct.unpack(">16sQQ", data_b[:32])
        mixed = struct.pack(">16sQQ", backup.MAGIC, slot_b_size, db_size)
        mixed += data_b[32 : 32 + slot_b_size] + data_a[32 + slot_a_size :]
        with staged(modules, tmp_path, mixed) as stage:
            with pytest.raises((ValueError, OSError, sqlcipher.DatabaseError)):
                with backup.restore_recovery_backup(
                    stage, tmp_path, DESTINATION_OWNER, PASSPHRASE, recovery=False
                ):
                    pass
        assert not list(tmp_path.glob(".trackatlas-restore-*"))


def test_backup_rejects_oversized_slot_declaration(modules, tmp_path):
    _, slots, backup, _ = modules
    header = struct.pack(">16sQQ", backup.MAGIC, slots.MAX_SLOT_BYTES + 1, 1)
    with staged(modules, tmp_path, header + b"x") as stage:
        with pytest.raises(ValueError):
            with backup.restore_recovery_backup(
                stage, tmp_path, DESTINATION_OWNER, PASSPHRASE, recovery=False
            ):
                pass
