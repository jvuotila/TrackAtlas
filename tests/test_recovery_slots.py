"""Verify recovery slot primitives with the real SQLCipher backend."""

import sqlite3
from contextlib import closing
from importlib import import_module
from pathlib import Path

import pytest
from sqlcipher3 import dbapi2 as sqlcipher

PASSPHRASE = "synthetic vault passphrase"


@pytest.fixture
def slots(hass, enable_custom_integrations):
    return import_module("custom_components.trackatlas.recovery_slots")


def test_passphrase_slot_protects_the_generated_recovery_key(slots, tmp_path):
    result = slots.create_recovery_key(tmp_path, PASSPHRASE)
    passphrase_slot = tmp_path / slots.PASSPHRASE_SLOT
    assert slots.read_key_slot(passphrase_slot, PASSPHRASE) == result.material
    assert result.recovery_key == result.material.vault_secret
    assert result.material.vault_secret not in repr(result)
    assert result.recovery_key not in repr(result)
    for path in (passphrase_slot,):
        assert path.stat().st_mode & 0o077 == 0
        data = path.read_bytes()
        assert PASSPHRASE.encode() not in data
        assert result.recovery_key.encode() not in data
        assert result.material.vault_secret.encode() not in data
        with sqlite3.connect(path) as database:
            with pytest.raises(sqlite3.DatabaseError):
                database.execute("SELECT * FROM key_slot").fetchall()
    with pytest.raises((slots.VaultFormatError, sqlcipher.DatabaseError)):
        slots.read_key_slot(passphrase_slot, "synthetic wrong passphrase")


def test_replacing_passphrase_slot_preserves_recovery_key(slots, tmp_path):
    result = slots.create_recovery_key(tmp_path, PASSPHRASE)
    replacement = tmp_path / "new.slot"
    slots.write_key_slot(replacement, "synthetic new passphrase", result.material)
    assert (
        slots.read_key_slot(replacement, "synthetic new passphrase") == result.material
    )
    assert result.recovery_key == result.material.vault_secret
    with pytest.raises((slots.VaultFormatError, sqlcipher.DatabaseError)):
        slots.read_key_slot(replacement, PASSPHRASE)


def test_slot_creation_never_replaces_existing_file(slots, tmp_path):
    path = tmp_path / slots.PASSPHRASE_SLOT
    path.write_bytes(b"synthetic existing file")
    with pytest.raises(slots.VaultFormatError):
        slots.create_recovery_key(tmp_path, PASSPHRASE)
    assert path.read_bytes() == b"synthetic existing file"


def test_slot_rejects_damage_symlinks_and_sidecars(slots, tmp_path):
    slots.create_recovery_key(tmp_path, PASSPHRASE)
    path = tmp_path / slots.PASSPHRASE_SLOT
    link = tmp_path / "link.slot"
    link.symlink_to(path)
    with pytest.raises(slots.VaultFormatError):
        slots.read_key_slot(link, PASSPHRASE)
    sidecar = tmp_path / (slots.PASSPHRASE_SLOT + "-wal")
    sidecar.write_bytes(b"synthetic journal")
    with pytest.raises(slots.VaultFormatError):
        slots.read_key_slot(path, PASSPHRASE)
    sidecar.unlink()
    content = bytearray(path.read_bytes())
    content[-100] ^= 0x55
    path.write_bytes(content)
    with pytest.raises((slots.VaultFormatError, sqlcipher.DatabaseError)):
        slots.read_key_slot(path, PASSPHRASE)


def test_slot_rejects_extra_schema_and_plaintext(slots, tmp_path):
    result = slots.create_recovery_key(tmp_path, PASSPHRASE)
    path = tmp_path / slots.PASSPHRASE_SLOT
    with sqlcipher.connect(path) as database:
        database.set_key(PASSPHRASE)
        database.execute("CREATE TABLE unexpected (value TEXT)")
    with pytest.raises(slots.VaultFormatError):
        slots.read_key_slot(path, PASSPHRASE)
    path.write_bytes(b"synthetic plaintext")
    with pytest.raises((slots.VaultFormatError, sqlcipher.DatabaseError)):
        slots.read_key_slot(path, PASSPHRASE)
    assert result.recovery_key == result.material.vault_secret


def test_slot_rejects_oversized_input(slots, tmp_path):
    path = tmp_path / "oversized.slot"
    with path.open("wb") as file:
        file.truncate(slots.MAX_SLOT_BYTES + 1)
    with pytest.raises(slots.VaultFormatError):
        slots.read_key_slot(path, PASSPHRASE)


def test_recovery_candidate_preserves_original_and_opens_with_both_slots(
    slots, tmp_path
):
    storage = import_module("custom_components.trackatlas.storage")
    owner = "syntheticowner"
    original = tmp_path / "vault"
    storage.create_vault(original, owner, PASSPHRASE)
    marker = "synthetic private activity marker"
    with closing(storage.open_vault(original, owner, PASSPHRASE)) as database:
        with database:
            database.execute("CREATE TABLE synthetic_test (content TEXT)")
            database.execute("INSERT INTO synthetic_test VALUES (?)", (marker,))
        original_bytes = (original / storage.DATABASE).read_bytes()
        prepared = slots.prepare_recovery_vault(database, original, owner, PASSPHRASE)
        candidate = Path(prepared.temporary.name)
        try:
            passphrase_material = slots.read_key_slot(
                candidate / slots.PASSPHRASE_SLOT, PASSPHRASE
            )
            assert passphrase_material.vault_secret == prepared.recovery_key
            with closing(
                slots.open_recovery_vault(
                    candidate, owner, prepared.recovery_key, recovery=True
                )
            ) as recovered:
                assert recovered.execute(
                    "SELECT content FROM synthetic_test"
                ).fetchone() == (marker,)
                assert recovered.execute(
                    "SELECT vault_id FROM recovery_binding"
                ).fetchone() == (passphrase_material.vault_id,)
            with closing(
                slots.open_recovery_vault(candidate, owner, PASSPHRASE, recovery=False)
            ) as recovered:
                assert recovered.execute(
                    "SELECT content FROM synthetic_test"
                ).fetchone() == (marker,)
            with pytest.raises((slots.VaultFormatError, sqlcipher.DatabaseError)):
                slots.open_recovery_vault(
                    candidate, owner, "synthetic wrong key", recovery=True
                )
            with pytest.raises(slots.VaultFormatError):
                slots.open_recovery_vault(
                    candidate, "anotherowner", PASSPHRASE, recovery=False
                )
            with pytest.raises(sqlcipher.DatabaseError):
                with closing(storage.open_vault(candidate, owner, PASSPHRASE)):
                    pass
            assert (original / storage.DATABASE).read_bytes() == original_bytes
            for path in candidate.iterdir():
                contents = path.read_bytes()
                assert marker.encode() not in contents
                assert prepared.recovery_key.encode() not in contents
                assert passphrase_material.vault_secret.encode() not in contents
        finally:
            prepared.temporary.cleanup()
        assert not candidate.exists()
        assert database.execute("SELECT content FROM synthetic_test").fetchone() == (
            marker,
        )


def test_recovery_candidate_rejects_mismatched_slot_binding(slots, tmp_path):
    storage = import_module("custom_components.trackatlas.storage")
    owner = "syntheticowner"
    original = tmp_path / "vault"
    storage.create_vault(original, owner, PASSPHRASE)
    with closing(storage.open_vault(original, owner, PASSPHRASE)) as database:
        prepared = slots.prepare_recovery_vault(database, original, owner, PASSPHRASE)
        candidate = Path(prepared.temporary.name)
        try:
            path = candidate / slots.PASSPHRASE_SLOT
            material = slots.read_key_slot(path, PASSPHRASE)
            path.unlink()
            slots.write_key_slot(
                path,
                PASSPHRASE,
                slots.SlotMaterial("0" * 32, material.vault_secret),
            )
            with pytest.raises(slots.VaultFormatError):
                slots.open_recovery_vault(candidate, owner, PASSPHRASE, recovery=False)
            with closing(
                slots.open_recovery_vault(
                    candidate, owner, prepared.recovery_key, recovery=True
                )
            ):
                pass
        finally:
            prepared.temporary.cleanup()


def test_recovery_key_resets_passphrase_without_losing_data(slots, tmp_path):
    storage = import_module("custom_components.trackatlas.storage")
    owner = "syntheticowner"
    original = tmp_path / "vault"
    storage.create_vault(original, owner, PASSPHRASE)
    with closing(storage.open_vault(original, owner, PASSPHRASE)) as database:
        prepared = slots.prepare_recovery_vault(database, original, owner, PASSPHRASE)
        candidate = Path(prepared.temporary.name)
        try:
            new_passphrase = "synthetic replacement passphrase"
            candidate_database = (candidate / storage.DATABASE).read_bytes()
            slots.replace_passphrase_slot(
                candidate,
                owner,
                prepared.recovery_key,
                new_passphrase,
                recovery=True,
            )
            with closing(
                slots.open_recovery_vault(
                    candidate, owner, new_passphrase, recovery=False
                )
            ) as recovered:
                assert recovered.execute("SELECT owner FROM vault").fetchone() == (
                    owner,
                )
            with pytest.raises((slots.VaultFormatError, sqlcipher.DatabaseError)):
                slots.open_recovery_vault(candidate, owner, PASSPHRASE, recovery=False)
            assert (candidate / storage.DATABASE).read_bytes() == candidate_database
            with closing(
                slots.open_recovery_vault(
                    candidate, owner, prepared.recovery_key, recovery=True
                )
            ):
                pass
        finally:
            prepared.temporary.cleanup()


def test_failed_passphrase_slot_preparation_keeps_both_credentials(
    slots, tmp_path, monkeypatch
):
    storage = import_module("custom_components.trackatlas.storage")
    owner = "syntheticowner"
    original = tmp_path / "vault"
    storage.create_vault(original, owner, PASSPHRASE)
    with closing(storage.open_vault(original, owner, PASSPHRASE)) as database:
        prepared = slots.prepare_recovery_vault(database, original, owner, PASSPHRASE)
        candidate = Path(prepared.temporary.name)
        try:

            def fail_write(*args):
                raise OSError("synthetic slot write failure")

            monkeypatch.setattr(slots, "write_key_slot", fail_write)
            with pytest.raises(OSError):
                slots.replace_passphrase_slot(
                    candidate,
                    owner,
                    PASSPHRASE,
                    "synthetic replacement passphrase",
                    recovery=False,
                )
            with closing(
                slots.open_recovery_vault(candidate, owner, PASSPHRASE, recovery=False)
            ):
                pass
            with closing(
                slots.open_recovery_vault(
                    candidate, owner, prepared.recovery_key, recovery=True
                )
            ):
                pass
            assert not list(candidate.glob(".passphrase-slot-*"))
        finally:
            prepared.temporary.cleanup()


def test_passphrase_slot_sync_failure_is_reported_as_uncertain(
    slots, tmp_path, monkeypatch
):
    storage = import_module("custom_components.trackatlas.storage")
    owner = "syntheticowner"
    original = tmp_path / "vault"
    storage.create_vault(original, owner, PASSPHRASE)
    with closing(storage.open_vault(original, owner, PASSPHRASE)) as database:
        prepared = slots.prepare_recovery_vault(database, original, owner, PASSPHRASE)
        candidate = Path(prepared.temporary.name)
        try:

            def fail_sync(*args):
                raise OSError("synthetic directory sync failure")

            monkeypatch.setattr(slots, "_sync_directory", fail_sync)
            new_passphrase = "synthetic replacement passphrase"
            with pytest.raises(OSError):
                slots.replace_passphrase_slot(
                    candidate,
                    owner,
                    prepared.recovery_key,
                    new_passphrase,
                    recovery=True,
                )
            with closing(
                slots.open_recovery_vault(
                    candidate, owner, new_passphrase, recovery=False
                )
            ):
                pass
            with closing(
                slots.open_recovery_vault(
                    candidate, owner, prepared.recovery_key, recovery=True
                )
            ):
                pass
        finally:
            prepared.temporary.cleanup()


def test_passphrase_slot_replacement_does_not_remove_existing_temporary_file(
    slots, tmp_path, monkeypatch
):
    storage = import_module("custom_components.trackatlas.storage")
    owner = "syntheticowner"
    original = tmp_path / "vault"
    storage.create_vault(original, owner, PASSPHRASE)
    with closing(storage.open_vault(original, owner, PASSPHRASE)) as database:
        prepared = slots.prepare_recovery_vault(database, original, owner, PASSPHRASE)
        candidate = Path(prepared.temporary.name)
        try:
            temporary = candidate / f".passphrase-slot-{'0' * 32}"
            temporary.write_bytes(b"synthetic existing file")
            monkeypatch.setattr(slots.secrets, "token_hex", lambda _: "0" * 32)
            with pytest.raises(FileExistsError):
                slots.replace_passphrase_slot(
                    candidate,
                    owner,
                    PASSPHRASE,
                    "synthetic replacement passphrase",
                    recovery=False,
                )
            assert temporary.read_bytes() == b"synthetic existing file"
            with closing(
                slots.open_recovery_vault(candidate, owner, PASSPHRASE, recovery=False)
            ):
                pass
        finally:
            prepared.temporary.cleanup()


def test_recovery_candidate_failure_keeps_original_and_cleans_up(
    slots, tmp_path, monkeypatch
):
    storage = import_module("custom_components.trackatlas.storage")
    owner = "syntheticowner"
    original = tmp_path / "vault"
    storage.create_vault(original, owner, PASSPHRASE)
    with closing(storage.open_vault(original, owner, PASSPHRASE)) as database:
        original_bytes = (original / storage.DATABASE).read_bytes()

        def fail_slot(*args):
            raise OSError("synthetic slot creation failure")

        monkeypatch.setattr(slots, "create_recovery_key", fail_slot)
        with pytest.raises(OSError):
            slots.prepare_recovery_vault(database, original, owner, PASSPHRASE)
        assert (original / storage.DATABASE).read_bytes() == original_bytes
        assert not list(tmp_path.glob(".trackatlas-recovery-setup-*"))
        with pytest.raises(sqlcipher.DatabaseError):
            slots.prepare_recovery_vault(database, original, owner, "wrong passphrase")
        assert (original / storage.DATABASE).read_bytes() == original_bytes
        assert not list(tmp_path.glob(".trackatlas-recovery-setup-*"))


def test_recovery_candidate_sync_failure_cleans_up_without_publishing(
    slots, tmp_path, monkeypatch
):
    storage = import_module("custom_components.trackatlas.storage")
    owner = "syntheticowner"
    original = tmp_path / "vault"
    storage.create_vault(original, owner, PASSPHRASE)
    with closing(storage.open_vault(original, owner, PASSPHRASE)) as database:
        original_bytes = (original / storage.DATABASE).read_bytes()

        def fail_sync(*args):
            raise OSError("synthetic directory sync failure")

        monkeypatch.setattr(slots, "_sync_directory", fail_sync)
        with pytest.raises(OSError):
            slots.prepare_recovery_vault(database, original, owner, PASSPHRASE)
        assert (original / storage.DATABASE).read_bytes() == original_bytes
        assert not list(tmp_path.glob(".trackatlas-recovery-setup-*"))
