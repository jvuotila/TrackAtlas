"""Exercise M03 migrations and crash recovery with the native SQLCipher driver."""

import sqlite3
import subprocess
import sys
from contextlib import closing, contextmanager
from datetime import UTC, date
from hashlib import sha256
from importlib import import_module
from pathlib import Path

import pytest
from sqlcipher3 import dbapi2 as sqlcipher

OWNER = "syntheticowner"
PASSPHRASE = "synthetic M03 vault passphrase"
SOURCE = b"TRACKATLAS_SYNTHETIC_ACTIVITY_BYTES\x00\r\n"
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def storage(hass, enable_custom_integrations):
    return import_module("custom_components.trackatlas.storage")


@pytest.mark.parametrize(
    "damage", ["wrong_key", "corrupt", "truncated", "plaintext", "suffix"]
)
def test_staged_backup_rejects_invalid_input(storage, tmp_path, damage):
    staged_backup = import_module("custom_components.trackatlas.staged_backup")
    backup_input = import_module("custom_components.trackatlas.backup_input")
    directory = tmp_path / "source"
    storage.create_vault(directory, OWNER, PASSPHRASE)
    content = bytearray((directory / "vault.db").read_bytes())
    if damage == "corrupt":
        content[-100] ^= 0x55
    elif damage == "truncated":
        del content[-1:]
    elif damage == "plaintext":
        content = bytearray(b"synthetic plaintext upload")
    elif damage == "suffix":
        content.extend(b"synthetic plaintext suffix")
    password = "wrong passphrase" if damage == "wrong_key" else PASSPHRASE
    stage = staged_backup.EncryptedBackupStage(tmp_path)
    try:
        stage.write(content)
        stage.finish()
        with pytest.raises(backup_input.InvalidBackup):
            stage.copy_validated(tmp_path / "candidate.db", password)
    finally:
        stage.close()
    assert not list(tmp_path.glob(".trackatlas-upload-*"))


def test_staged_upload_and_journal_do_not_contain_plaintext(storage, tmp_path):
    staged_backup = import_module("custom_components.trackatlas.staged_backup")
    marker = b"TRACKATLAS_SYNTHETIC_UNTRUSTED_UPLOAD"
    stage = staged_backup.EncryptedBackupStage(tmp_path)
    try:
        stage.write(marker * 40000)
        files = list(Path(stage._temporary.name).iterdir())
        assert any(path.name.endswith("-journal") for path in files)
        for path in files:
            assert marker not in path.read_bytes()
    finally:
        stage.close()
    assert not list(tmp_path.glob(".trackatlas-upload-*"))


def test_staged_upload_reads_ranges_across_chunks_without_plaintext_files(
    storage, tmp_path
):
    staged_backup = import_module("custom_components.trackatlas.staged_backup")
    marker = b"synthetic-private-upload-marker"
    content = b"a" * (staged_backup.CHUNK_SIZE - 8) + marker + b"z"
    stage = staged_backup.EncryptedBackupStage(tmp_path)
    try:
        stage.write(content)
        with pytest.raises(ValueError):
            stage.read_at(0, 1)
        stage.finish()
        assert stage.read_at(staged_backup.CHUNK_SIZE - 8, len(marker)) == marker
        assert stage.read_at(len(content) - 1, 10) == b"z"
        assert stage.read_at(len(content) + 1, 1) == b""
        with pytest.raises(ValueError):
            stage.read_at(-1, 1)
        with pytest.raises(ValueError):
            stage.write(b"more")
        for path in Path(stage._temporary.name).iterdir():
            assert marker not in path.read_bytes()
    finally:
        stage.close()
    with pytest.raises(ValueError):
        stage.read_at(0, 1)
    assert not list(tmp_path.glob(".trackatlas-upload-*"))


def test_staged_backup_reports_missing_chunk(storage, tmp_path):
    staged_backup = import_module("custom_components.trackatlas.staged_backup")
    directory = tmp_path / "source"
    storage.create_vault(directory, OWNER, PASSPHRASE)
    stage = staged_backup.EncryptedBackupStage(tmp_path)
    try:
        stage.write((directory / "vault.db").read_bytes())
        stage.finish()
        stage._database.execute("DELETE FROM chunks WHERE id = 0")
        stage._database.commit()
        with pytest.raises((OSError, ValueError)):
            stage.copy_validated(tmp_path / "candidate.db", PASSPHRASE)
    finally:
        stage.close()


@contextmanager
def keyed_connection(directory):
    """Use the preceding on-disk format without running the current migration."""
    with closing(sqlcipher.connect(directory / "vault.db")) as db:
        db.set_key(PASSPHRASE)
        db.execute("PRAGMA cipher_compatibility = 4")
        yield db


@contextmanager
def staged_candidate(storage, content, parent, owner, passphrase):
    staged_backup = import_module("custom_components.trackatlas.staged_backup")
    stage = staged_backup.EncryptedBackupStage(parent)
    try:
        stage.write(content)
        stage.finish()
        with storage.restore_candidate_from_stage(
            stage, parent, owner, passphrase
        ) as candidate:
            yield candidate
    finally:
        stage.close()


@pytest.fixture
def legacy_vault(tmp_path):
    directory = tmp_path / "legacy"
    directory.mkdir()
    (directory / "owner").write_text(OWNER, encoding="ascii")
    with keyed_connection(directory) as db, db:
        db.execute("PRAGMA journal_mode = DELETE")
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE vault (owner TEXT NOT NULL)")
        db.execute("INSERT INTO vault VALUES (?)", (OWNER,))
        db.execute("PRAGMA user_version = 1")
    return directory


def test_v1_migrates_in_place_and_reopens_at_current_version(storage, legacy_vault):
    database = legacy_vault / "vault.db"
    original_inode = database.stat().st_ino
    with pytest.raises(sqlcipher.DatabaseError):
        storage.open_vault(legacy_vault, OWNER, "wrong synthetic passphrase")
    with keyed_connection(legacy_vault) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (1,)

    with closing(storage.open_vault(legacy_vault, OWNER, PASSPHRASE)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (
            storage.ACTIVITY_SCHEMA_VERSION,
        )
        assert db.execute("SELECT owner FROM vault").fetchone() == (OWNER,)
        assert db.execute("SELECT count(*) FROM activity").fetchone() == (0,)
    with closing(storage.open_vault(legacy_vault, OWNER, PASSPHRASE)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (
            storage.ACTIVITY_SCHEMA_VERSION,
        )
    assert database.stat().st_ino == original_inode


def test_failed_migration_rolls_back_schema_and_version(storage, legacy_vault):
    with keyed_connection(legacy_vault) as db, db:
        db.execute("CREATE TABLE activity_segment (sentinel TEXT)")
        db.execute("INSERT INTO activity_segment VALUES ('synthetic legacy row')")

    with pytest.raises(sqlcipher.OperationalError, match="activity_segment"):
        storage.open_vault(legacy_vault, OWNER, PASSPHRASE)

    with keyed_connection(legacy_vault) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (1,)
        assert db.execute(
            "SELECT name FROM sqlite_schema WHERE type = 'table'"
        ).fetchall() == [
            ("vault",),
            ("activity_segment",),
        ]
        assert db.execute("SELECT sentinel FROM activity_segment").fetchone() == (
            "synthetic legacy row",
        )
        with db:
            db.execute("DROP TABLE activity_segment")

    with closing(storage.open_vault(legacy_vault, OWNER, PASSPHRASE)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (
            storage.ACTIVITY_SCHEMA_VERSION,
        )
        assert db.execute("SELECT owner FROM vault").fetchone() == (OWNER,)


def test_failed_fingerprint_migration_leaves_v2_schema_intact(storage, legacy_vault):
    schema = import_module("custom_components.trackatlas.activity_schema")
    with keyed_connection(legacy_vault) as db, db:
        db.execute("BEGIN IMMEDIATE")
        schema.create_activity_schema(db)
        db.execute("INSERT INTO activity (id, name) VALUES ('old', 'Synthetic v2')")
        db.execute("CREATE INDEX activity_gpx_first_point ON vault(owner)")

    with pytest.raises(sqlcipher.OperationalError, match="activity_gpx_first_point"):
        storage.open_vault(legacy_vault, OWNER, PASSPHRASE)

    with keyed_connection(legacy_vault) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (2,)
        assert db.execute("SELECT id, name FROM activity").fetchone() == (
            "old",
            "Synthetic v2",
        )
        assert (
            db.execute(
                "SELECT name FROM sqlite_schema WHERE name = 'activity_gpx_fingerprint'"
            ).fetchone()
            is None
        )


@pytest.mark.parametrize("version", [0, 14])
def test_unsupported_version_leaves_encrypted_database_intact(
    storage, legacy_vault, version
):
    with keyed_connection(legacy_vault) as db:
        db.execute(f"PRAGMA user_version = {version}")
    database = legacy_vault / "vault.db"
    original = database.read_bytes()
    with pytest.raises(storage.VaultFormatError):
        storage.open_vault(legacy_vault, OWNER, PASSPHRASE)
    assert database.read_bytes() == original


def test_v12_corrects_only_tcx_durations_without_rewriting_originals(storage, tmp_path):
    directory = tmp_path / "vault"
    content = (ROOT / "tests" / "fixtures" / "synthetic.tcx").read_bytes()
    content = content.replace(b"2025-05-01T10:00:10Z", b"2025-05-01T10:02:00Z")
    storage.create_vault(directory, OWNER, PASSPHRASE)
    with closing(storage.open_vault(directory, OWNER, PASSPHRASE)) as database:
        ids = []
        storage.import_recording(
            database, "synthetic.tcx", content, None, None, None, ids, "tcx"
        )
        ride, indoor = ids
        with database:
            database.execute("PRAGMA user_version = 12")
            database.execute(
                "UPDATE activity_metrics SET elapsed_us = 50000000 "
                "WHERE activity_id = ?",
                (ride,),
            )
            database.execute(
                "INSERT INTO activity (id, name) VALUES ('gpx', 'Synthetic GPX')"
            )
            database.execute(
                "INSERT INTO activity_source VALUES (?, ?, ?, ?, ?)",
                ("gpx", "gpx", "synthetic.gpx", SOURCE, sha256(SOURCE).digest()),
            )
            database.execute(
                "INSERT INTO activity_metrics "
                "VALUES ('gpx', 0, 120000000, 170, 50000000, 1)"
            )

    with closing(storage.open_vault(directory, OWNER, PASSPHRASE)) as database:
        durations = dict(
            database.execute("SELECT activity_id, elapsed_us FROM activity_metrics")
        )
        assert durations == {ride: 120_000_000, indoor: 570_000_000, "gpx": 50_000_000}
        assert storage.read_original_activity(database, ride) == content
        assert storage.read_original_activity(database, indoor) == content
        assert storage.read_original_gpx(database, "gpx") == SOURCE


@pytest.mark.parametrize("version", range(1, 14))
def test_restore_candidate_migrates_each_supported_version_and_rebinds_owner(
    storage, legacy_vault, tmp_path, version
):
    migrations = (
        storage.create_activity_schema,
        storage.create_gpx_fingerprint_schema,
        storage.create_road_matching_schema,
        storage.create_road_attempt_schema,
        storage.create_map_cache_schema,
        storage.create_elevation_cache_schema,
        storage.create_poster_style_schema,
        storage.create_road_screen_cache_schema,
        storage.create_road_preference_schema,
        storage.create_tcx_schema,
        storage.create_attached_source_schema,
        storage.correct_tcx_elapsed_durations,
    )
    with keyed_connection(legacy_vault) as database, database:
        for migrate in migrations[: version - 1]:
            migrate(database)
        if version >= 2:
            database.execute(
                "INSERT INTO activity (id, name) VALUES ('old', 'Synthetic activity')"
            )
            database.execute(
                "INSERT INTO activity_source VALUES (?, ?, ?, ?, ?)",
                ("old", "gpx", "synthetic.gpx", SOURCE, sha256(SOURCE).digest()),
            )
    source = legacy_vault / "vault.db"
    original = source.read_bytes()
    with staged_candidate(
        storage, original, tmp_path, "destinationowner", PASSPHRASE
    ) as candidate:
        assert storage.read_owner(candidate) == "destinationowner"
        assert SOURCE not in (candidate / "vault.db").read_bytes()
        with closing(
            storage.open_vault(candidate, "destinationowner", PASSPHRASE)
        ) as db:
            assert db.execute("PRAGMA user_version").fetchone() == (
                storage.ACTIVITY_SCHEMA_VERSION,
            )
            if version >= 2:
                assert db.execute("SELECT content FROM activity_source").fetchone() == (
                    SOURCE,
                )
        with pytest.raises(storage.VaultFormatError):
            storage.open_vault(candidate, OWNER, PASSPHRASE)
    assert not candidate.exists()
    assert source.read_bytes() == original


@pytest.mark.parametrize(
    "failure",
    ["wrong_key", "old", "new", "migration", "trigger", "corrupt"],
)
def test_restore_candidate_failure_preserves_backup_and_existing_vault(
    storage, legacy_vault, tmp_path, failure
):
    with keyed_connection(legacy_vault) as database, database:
        if failure in ("old", "new"):
            version = 0 if failure == "old" else 10
            database.execute(f"PRAGMA user_version = {version}")
        if failure == "migration":
            database.execute("CREATE TABLE activity_segment (sentinel TEXT)")
        if failure == "trigger":
            database.execute(
                "CREATE TRIGGER unexpected BEFORE UPDATE ON vault BEGIN "
                "SELECT RAISE(ABORT, 'unexpected'); END"
            )
    source = legacy_vault / "vault.db"
    if failure == "corrupt":
        source.write_bytes(bytes(4096) + source.read_bytes()[4096:])
    original = source.read_bytes()
    destination = tmp_path / "existing"
    storage.create_vault(destination, "destinationowner", PASSPHRASE)
    existing = (destination / "vault.db").read_bytes()
    passphrase = "wrong synthetic passphrase" if failure == "wrong_key" else PASSPHRASE
    with pytest.raises((ValueError, storage.VaultFormatError, sqlcipher.DatabaseError)):
        with staged_candidate(
            storage, original, tmp_path, "destinationowner", passphrase
        ):
            pytest.fail("invalid backup was accepted")
    assert source.read_bytes() == original
    assert (destination / "vault.db").read_bytes() == existing
    assert list(tmp_path.glob(".trackatlas-restore-*")) == []


def test_restore_candidate_keeps_migration_journal_encrypted(
    storage, legacy_vault, tmp_path, monkeypatch
):
    with keyed_connection(legacy_vault) as database, database:
        storage.create_activity_schema(database)
        database.execute(
            "INSERT INTO activity (id, name) VALUES ('old', 'synthetic secret name')"
        )
        database.execute(
            "INSERT INTO activity_source VALUES (?, ?, ?, ?, ?)",
            ("old", "gpx", "synthetic.gpx", SOURCE, sha256(SOURCE).digest()),
        )
    migrate = storage.create_gpx_fingerprint_schema
    examined = []

    def inspect_migration(database):
        migrate(database)
        database.execute("UPDATE activity SET name = 'changed' WHERE id = 'old'")
        candidate = next(tmp_path.glob(".trackatlas-restore-*"))
        files = [path for path in candidate.iterdir() if path.is_file()]
        assert any(path.name == "vault.db-journal" for path in files)
        for path in files:
            data = path.read_bytes()
            assert SOURCE not in data
            assert b"synthetic secret name" not in data
        examined.extend(files)

    monkeypatch.setattr(storage, "create_gpx_fingerprint_schema", inspect_migration)
    source = legacy_vault / "vault.db"
    with staged_candidate(
        storage, source.read_bytes(), tmp_path, "destinationowner", PASSPHRASE
    ):
        assert examined


def test_restore_candidate_is_cleaned_up_if_caller_fails(
    storage, legacy_vault, tmp_path
):
    source = legacy_vault / "vault.db"
    original = source.read_bytes()
    with pytest.raises(RuntimeError, match="synthetic failure"):
        with staged_candidate(
            storage, original, tmp_path, "destinationowner", PASSPHRASE
        ) as candidate:
            assert candidate.exists()
            raise RuntimeError("synthetic failure")
    assert not candidate.exists()
    assert source.read_bytes() == original


def test_restore_upload_publishes_rebound_vault_and_retains_replaced_vault(
    storage, legacy_vault, tmp_path
):
    source = (legacy_vault / "vault.db").read_bytes()
    destination = tmp_path / "destination"
    storage.create_vault(destination, "destinationowner", PASSPHRASE)
    original = (destination / "vault.db").read_bytes()
    with staged_candidate(
        storage, source, tmp_path, "destinationowner", PASSPHRASE
    ) as candidate:
        storage.publish_restore_candidate(
            candidate, destination, "destinationowner", replace=True
        )
    with closing(storage.open_vault(destination, "destinationowner", PASSPHRASE)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (
            storage.ACTIVITY_SCHEMA_VERSION,
        )
    archives = list(tmp_path.glob(".trackatlas-recovery-*"))
    assert len(archives) == 1
    assert (archives[0] / "vault.db").read_bytes() == original
    assert (legacy_vault / "vault.db").read_bytes() == source
    assert not list(tmp_path.glob(".trackatlas-upload-*"))
    assert not list(tmp_path.glob(".trackatlas-restore-*"))


@pytest.mark.parametrize("stage", [1, 2])
def test_restore_publication_failure_recovers_previous_vault(
    storage, legacy_vault, tmp_path, monkeypatch, stage
):
    destination = tmp_path / "destination"
    storage.create_vault(destination, "destinationowner", PASSPHRASE)
    original = (destination / "vault.db").read_bytes()
    source = bytearray((legacy_vault / "vault.db").read_bytes())
    with staged_candidate(
        storage, source, tmp_path, "destinationowner", PASSPHRASE
    ) as candidate:
        sync_directory = storage._sync_directory
        calls = 0

        def fail_once(path):
            nonlocal calls
            calls += 1
            if calls == stage:
                raise OSError("synthetic synchronization failure")
            sync_directory(path)

        monkeypatch.setattr(storage, "_sync_directory", fail_once)
        with pytest.raises(OSError):
            storage.publish_restore_candidate(
                candidate, destination, "destinationowner", replace=True
            )
    assert (destination / "vault.db").read_bytes() == original
    assert not (tmp_path / ".destination.restore-previous").exists()


def test_restart_recovery_restores_previous_vault_and_preserves_candidate(
    storage, legacy_vault, tmp_path
):
    destination = tmp_path / "destination"
    storage.create_vault(destination, "destinationowner", PASSPHRASE)
    original = (destination / "vault.db").read_bytes()
    source = bytearray((legacy_vault / "vault.db").read_bytes())
    with staged_candidate(
        storage, source, tmp_path, "destinationowner", PASSPHRASE
    ) as candidate:
        destination.rename(tmp_path / ".destination.restore-previous")
        candidate.rename(destination)
        storage.recover_interrupted_restore(destination, "destinationowner")
    assert (destination / "vault.db").read_bytes() == original
    archives = list(tmp_path.glob(".trackatlas-recovery-*"))
    assert len(archives) == 1
    with closing(storage.open_vault(archives[0], "destinationowner", PASSPHRASE)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (
            storage.ACTIVITY_SCHEMA_VERSION,
        )


@pytest.mark.parametrize("stage", [1, 2, 3])
def test_process_interruption_preserves_vaults_during_replacement(
    storage, legacy_vault, tmp_path, stage
):
    destination = tmp_path / "destination"
    storage.create_vault(destination, "destinationowner", PASSPHRASE)
    with closing(storage.open_vault(destination, "destinationowner", PASSPHRASE)) as db:
        with db:
            db.execute(
                "INSERT INTO activity (id, name) VALUES (?, ?)",
                ("old", "synthetic private name"),
            )
    original = (destination / "vault.db").read_bytes()
    source = legacy_vault / "vault.db"
    backup = source.read_bytes()
    script = """
import os
import sys
from pathlib import Path
from custom_components.trackatlas import storage
from custom_components.trackatlas.staged_backup import EncryptedBackupStage
source, parent, destination = map(Path, sys.argv[1:4])
stage = int(sys.argv[4])
upload = EncryptedBackupStage(parent)
upload.write(source.read_bytes())
upload.finish()
with storage.restore_candidate_from_stage(
    upload, parent, "destinationowner", "synthetic M03 vault passphrase"
) as candidate:
    sync_directory = storage._sync_directory
    calls = 0
    def interrupt(path):
        global calls
        sync_directory(path)
        calls += 1
        if calls == stage:
            os._exit(91)
    storage._sync_directory = interrupt
    storage.publish_restore_candidate(
        candidate, destination, "destinationowner", replace=True
    )
"""
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            script,
            str(source),
            str(tmp_path),
            str(destination),
            str(stage),
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
        timeout=30,
    )
    assert result.returncode == 91, result.stderr.decode(errors="replace")
    storage.recover_interrupted_restore(destination, "destinationowner")
    if stage < 3:
        assert (destination / "vault.db").read_bytes() == original
    else:
        archives = list(tmp_path.glob(".trackatlas-recovery-*"))
        assert len(archives) == 1
        assert (archives[0] / "vault.db").read_bytes() == original
    assert source.read_bytes() == backup
    for path in tmp_path.glob(".trackatlas-*/*"):
        if path.is_file():
            assert b"synthetic private name" not in path.read_bytes()


def test_corrupt_encrypted_database_is_not_recreated(storage, tmp_path):
    directory = tmp_path / "vault"
    storage.create_vault(directory, OWNER, PASSPHRASE)
    database = directory / "vault.db"
    damaged = bytes(4096) + database.read_bytes()[4096:]
    database.write_bytes(damaged)
    with pytest.raises(sqlcipher.DatabaseError):
        storage.open_vault(directory, OWNER, PASSPHRASE)
    assert database.read_bytes() == damaged
    assert (directory / "owner").read_text(encoding="ascii") == OWNER


def test_activity_schema_preserves_original_and_enforces_relationships(
    storage, tmp_path
):
    directory = tmp_path / "vault"
    storage.create_vault(directory, OWNER, PASSPHRASE)
    with closing(storage.open_vault(directory, OWNER, PASSPHRASE)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (
            storage.ACTIVITY_SCHEMA_VERSION,
        )
        with db:
            db.execute("INSERT INTO activity (id, name) VALUES ('a', 'Synthetic')")
            db.execute(
                "INSERT INTO activity_source VALUES (?, ?, ?, ?, ?)",
                ("a", "gpx", "synthetic.gpx", SOURCE, sha256(SOURCE).digest()),
            )
            db.execute("INSERT INTO activity_track VALUES ('a', 0)")
            db.executemany(
                "INSERT INTO activity_segment VALUES ('a', 0, ?)", [(0,), (1,)]
            )
            db.executemany(
                """
                INSERT INTO activity_point (
                    activity_id, track_index, segment_index, point_index,
                    latitude, longitude, recorded_at_us
                ) VALUES ('a', 0, ?, 0, 0, 0, ?)
                """,
                [(0, None), (1, 123)],
            )
            db.execute(
                "INSERT INTO tag VALUES ('test-tag', 'Synthetic tag', 'synthetic tag')"
            )
            db.execute("INSERT INTO activity_tag VALUES ('a', 'test-tag')")

        with pytest.raises(sqlcipher.IntegrityError), db:
            db.execute(
                "INSERT INTO activity (id, name) VALUES ('duplicate', 'Duplicate')"
            )
            db.execute(
                "INSERT INTO activity_source VALUES (?, ?, ?, ?, ?)",
                ("duplicate", "gpx", "copy.gpx", SOURCE, sha256(SOURCE).digest()),
            )
        assert db.execute("SELECT id FROM activity").fetchall() == [("a",)]
        with pytest.raises(sqlcipher.IntegrityError), db:
            db.execute("INSERT INTO activity_segment VALUES ('a', 1, 0)")
        with pytest.raises(sqlcipher.IntegrityError), db:
            db.execute("UPDATE activity SET rating = 6 WHERE id = 'a'")
        with pytest.raises(sqlcipher.IntegrityError), db:
            db.execute("DELETE FROM tag WHERE id = 'test-tag'")
        with pytest.raises(sqlcipher.IntegrityError), db:
            db.execute("INSERT INTO activity_tag VALUES ('a', 'test-tag')")
        with pytest.raises(sqlcipher.IntegrityError, match="immutable"), db:
            db.execute(
                "UPDATE activity_source SET content = ? WHERE activity_id = 'a'",
                (b"other",),
            )

        with db:
            db.execute(
                "UPDATE activity SET name = 'Renamed synthetic activity' WHERE id = 'a'"
            )
        assert db.execute("SELECT content FROM activity_source").fetchone() == (SOURCE,)
        assert db.execute(
            "SELECT segment_index, recorded_at_us FROM activity_point "
            "ORDER BY segment_index"
        ).fetchall() == [(0, None), (1, 123)]

        with db:
            db.execute("DELETE FROM activity WHERE id = 'a'")
        for table in (
            "activity_source",
            "activity_track",
            "activity_segment",
            "activity_point",
            "activity_tag",
        ):
            assert db.execute(f"SELECT count(*) FROM {table}").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM tag").fetchone() == (1,)
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []


def test_process_exit_recovers_committed_data_and_discards_partial_activity(
    storage, tmp_path
):
    directory = tmp_path / "vault"
    storage.create_vault(directory, OWNER, PASSPHRASE)
    with closing(storage.open_vault(directory, OWNER, PASSPHRASE)) as db, db:
        db.execute(
            "INSERT INTO activity (id, name) VALUES (?, ?)",
            ("committed", "Original synthetic name"),
        )
        db.execute(
            "INSERT INTO activity_source VALUES (?, ?, ?, ?, ?)",
            ("committed", "gpx", "synthetic.gpx", SOURCE, sha256(SOURCE).digest()),
        )
    database = directory / "vault.db"
    committed_bytes = database.read_bytes()

    # Small page cache and a large synthetic payload force dirty pages to disk
    # before the process exits without closing the connection.
    writer = """
import os
import sys
from hashlib import sha256
from pathlib import Path
from custom_components.trackatlas.storage import open_vault

db = open_vault(Path(sys.argv[1]), "syntheticowner", "synthetic M03 vault passphrase")
db.execute("PRAGMA cache_size = 3")
db.execute("BEGIN IMMEDIATE")
db.execute(
    "UPDATE activity SET name = ? WHERE id = 'committed'",
    ("TRACKATLAS_INTERRUPTED_NAME",),
)
db.execute("INSERT INTO activity (id, name) VALUES ('interrupted', 'Interrupted')")
content = b"TRACKATLAS_SYNTHETIC_INTERRUPTED_SOURCE" * 32768
db.execute(
    "INSERT INTO activity_source VALUES (?, ?, ?, ?, ?)",
    ("interrupted", "gpx", "interrupted.gpx", content, sha256(content).digest()),
)
db.execute("INSERT INTO activity_track VALUES ('interrupted', 0)")
os._exit(79)
"""
    result = subprocess.run(
        [sys.executable, "-B", "-c", writer, str(directory)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 79, result.stderr
    journal = directory / "vault.db-journal"
    assert journal.stat().st_size > 512
    assert database.read_bytes() != committed_bytes
    for artifact in (database, journal):
        data = artifact.read_bytes()
        assert SOURCE not in data
        assert b"TRACKATLAS_INTERRUPTED_NAME" not in data
        assert b"TRACKATLAS_SYNTHETIC_INTERRUPTED_SOURCE" not in data
        assert PASSPHRASE.encode() not in data

    with closing(storage.open_vault(directory, OWNER, PASSPHRASE)) as db:
        assert db.execute("SELECT id, name FROM activity").fetchall() == [
            ("committed", "Original synthetic name"),
        ]
        assert db.execute("SELECT content FROM activity_source").fetchall() == [
            (SOURCE,)
        ]
        assert db.execute("SELECT count(*) FROM activity_track").fetchone() == (0,)
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert db.execute("PRAGMA cipher_integrity_check").fetchall() == []
    assert not journal.exists()
    with (
        closing(sqlite3.connect(database)) as unkeyed,
        pytest.raises(sqlite3.DatabaseError),
    ):
        unkeyed.execute("SELECT content FROM activity_source")


def test_display_geometry_has_a_deterministic_bound(storage, tmp_path):
    query = import_module("custom_components.trackatlas.activity_query")
    directory = tmp_path / "vault"
    storage.create_vault(directory, OWNER, PASSPHRASE)
    with closing(storage.open_vault(directory, OWNER, PASSPHRASE)) as db:
        with db:
            db.execute("INSERT INTO activity (id, name) VALUES ('map', 'Synthetic')")
            db.execute(
                "INSERT INTO activity_source VALUES (?, ?, ?, ?, ?)",
                ("map", "gpx", "synthetic-map.gpx", SOURCE, sha256(SOURCE).digest()),
            )
            db.execute("INSERT INTO activity_track VALUES ('map', 0)")
            db.execute("INSERT INTO activity_segment VALUES ('map', 0, 0)")
            db.executemany(
                """
                INSERT INTO activity_point (
                    activity_id, track_index, segment_index, point_index,
                    latitude, longitude
                ) VALUES ('map', 0, 0, ?, 0, ?)
                """,
                [(index, index / 1000) for index in range(2500)],
            )
        filters = {
            "search": "",
            "groups": {"category": [], "equipment": [], "tag": []},
            "missing": set(),
            "rating": None,
            "favorite": False,
            "period": "all",
            "anchor": None,
            "start": None,
            "end": None,
        }
        page = query.list_activities(
            db, filters, None, UTC, date(2026, 12, 18), include_map=True
        )
        (segment,) = page["map"]["routes"]["map"]
        assert len(segment) <= query.OVERVIEW_POINTS_PER_ACTIVITY
        assert segment[0] == (0, 0)
        assert segment[-1] == (0, 2.499)
        repeated = query.list_activities(
            db, filters, None, UTC, date(2026, 12, 18), include_map=True
        )
        assert repeated["map"] == page["map"]
        assert page["map"]["truncated"] is False
        assert db.execute("SELECT COUNT(*) FROM activity_point").fetchone() == (2500,)


def test_v5_backfills_bounds_without_parsing_or_replacing_original(storage, tmp_path):
    query = import_module("custom_components.trackatlas.activity_query")
    directory = tmp_path / "vault"
    storage.create_vault(directory, OWNER, PASSPHRASE)
    with keyed_connection(directory) as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        for table in (
            "activity_segment_bounds",
            "activity_overview",
            "activity_speed_cache",
            "activity_map_speed_bound",
            "activity_elevation_cache",
            "poster_style",
            "activity_road_screen_cache",
        ):
            db.execute(f"DROP TABLE {table}")
        db.execute("DROP TABLE activity_road_preference")
        db.execute("PRAGMA user_version = 5")
        db.execute("INSERT INTO activity (id, name) VALUES ('old', 'Synthetic v5')")
        db.execute(
            "INSERT INTO activity_source VALUES (?, ?, ?, ?, ?)",
            ("old", "gpx", "original.gpx", SOURCE, sha256(SOURCE).digest()),
        )
        db.execute("INSERT INTO activity_track VALUES ('old', 0)")
        db.execute("INSERT INTO activity_segment VALUES ('old', 0, 0)")
        db.executemany(
            """
            INSERT INTO activity_point
                (activity_id, track_index, segment_index, point_index,
                 latitude, longitude)
            VALUES ('old', 0, 0, ?, 0, ?)
            """,
            [(0, 179.97), (1, -179.97)],
        )

    with closing(storage.open_vault(directory, OWNER, PASSPHRASE)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (
            storage.ACTIVITY_SCHEMA_VERSION,
        )
        assert storage.read_original_gpx(db, "old") == SOURCE
        assert db.execute(
            "SELECT min_lat, max_lat, min_lon, max_lon FROM activity_segment_bounds"
        ).fetchone() == (0, 0, -180, 180)
        assert query.activity_map(db, [{"id": "old"}], detail=(0, 179.99, 5, 5))[
            "routes"
        ] == {"old": [[(0, 179.97), (0, -179.97)]]}


def test_v6_migration_adds_elevation_cache_without_changing_original(storage, tmp_path):
    directory = tmp_path / "vault"
    storage.create_vault(directory, OWNER, PASSPHRASE)
    with keyed_connection(directory) as db, db:
        db.execute("DROP TABLE activity_elevation_cache")
        db.execute("DROP TABLE poster_style")
        db.execute("DROP TABLE activity_road_screen_cache")
        db.execute("DROP TABLE activity_road_preference")
        db.execute("PRAGMA user_version = 6")
        db.execute("INSERT INTO activity (id, name) VALUES ('old', 'Synthetic v6')")
        db.execute(
            "INSERT INTO activity_source VALUES (?, ?, ?, ?, ?)",
            ("old", "gpx", "original.gpx", SOURCE, sha256(SOURCE).digest()),
        )

    with closing(storage.open_vault(directory, OWNER, PASSPHRASE)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (
            storage.ACTIVITY_SCHEMA_VERSION,
        )
        assert db.execute(
            "SELECT name FROM sqlite_schema WHERE name = 'activity_elevation_cache'"
        ).fetchone() == ("activity_elevation_cache",)
        assert storage.read_original_gpx(db, "old") == SOURCE


def test_v7_migration_adds_poster_styles_without_changing_original(storage, tmp_path):
    directory = tmp_path / "vault"
    storage.create_vault(directory, OWNER, PASSPHRASE)
    with keyed_connection(directory) as db, db:
        db.execute("DROP TABLE poster_style")
        db.execute("DROP TABLE activity_road_screen_cache")
        db.execute("DROP TABLE activity_road_preference")
        db.execute("PRAGMA user_version = 7")
        db.execute("INSERT INTO activity (id, name) VALUES ('old', 'Synthetic v7')")
        db.execute(
            "INSERT INTO activity_source VALUES (?, ?, ?, ?, ?)",
            ("old", "gpx", "original.gpx", SOURCE, sha256(SOURCE).digest()),
        )
    with closing(storage.open_vault(directory, OWNER, PASSPHRASE)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (
            storage.ACTIVITY_SCHEMA_VERSION,
        )
        assert db.execute("SELECT COUNT(*) FROM poster_style").fetchone() == (0,)
        assert storage.read_original_gpx(db, "old") == SOURCE


def test_failed_v7_poster_style_migration_rolls_back(storage, tmp_path, monkeypatch):
    directory = tmp_path / "vault"
    storage.create_vault(directory, OWNER, PASSPHRASE)
    with keyed_connection(directory) as db, db:
        db.execute("DROP TABLE poster_style")
        db.execute("DROP TABLE activity_road_screen_cache")
        db.execute("DROP TABLE activity_road_preference")
        db.execute("PRAGMA user_version = 7")
        db.execute("INSERT INTO activity (id, name) VALUES ('old', 'Synthetic v7')")

    original = storage.create_poster_style_schema

    def fail_after_schema(database):
        original(database)
        raise storage.VaultFormatError

    monkeypatch.setattr(storage, "create_poster_style_schema", fail_after_schema)
    with pytest.raises(storage.VaultFormatError):
        storage.open_vault(directory, OWNER, PASSPHRASE)
    with keyed_connection(directory) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (7,)
        assert db.execute("SELECT name FROM activity WHERE id = 'old'").fetchone() == (
            "Synthetic v7",
        )
        assert (
            db.execute(
                "SELECT name FROM sqlite_schema WHERE name = 'poster_style'"
            ).fetchone()
            is None
        )


def test_v8_migration_adds_road_screen_cache_without_changing_original(
    storage, tmp_path
):
    directory = tmp_path / "vault"
    storage.create_vault(directory, OWNER, PASSPHRASE)
    with keyed_connection(directory) as db, db:
        db.execute("DROP TABLE activity_road_screen_cache")
        db.execute("DROP TABLE activity_road_preference")
        db.execute("PRAGMA user_version = 8")
        db.execute("INSERT INTO activity (id, name) VALUES ('old', 'Synthetic v8')")
        db.execute(
            "INSERT INTO activity_source VALUES (?, ?, ?, ?, ?)",
            ("old", "gpx", "original.gpx", SOURCE, sha256(SOURCE).digest()),
        )

    with closing(storage.open_vault(directory, OWNER, PASSPHRASE)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (
            storage.ACTIVITY_SCHEMA_VERSION,
        )
        assert db.execute(
            "SELECT COUNT(*) FROM activity_road_screen_cache"
        ).fetchone() == (0,)
        assert storage.read_original_gpx(db, "old") == SOURCE


def test_failed_v8_road_screen_migration_rolls_back(storage, tmp_path, monkeypatch):
    directory = tmp_path / "vault"
    storage.create_vault(directory, OWNER, PASSPHRASE)
    with keyed_connection(directory) as db, db:
        db.execute("DROP TABLE activity_road_screen_cache")
        db.execute("DROP TABLE activity_road_preference")
        db.execute("PRAGMA user_version = 8")
        db.execute("INSERT INTO activity (id, name) VALUES ('old', 'Synthetic v8')")

    original = storage.create_road_screen_cache_schema

    def fail_after_schema(database):
        original(database)
        raise storage.VaultFormatError

    monkeypatch.setattr(storage, "create_road_screen_cache_schema", fail_after_schema)
    with pytest.raises(storage.VaultFormatError):
        storage.open_vault(directory, OWNER, PASSPHRASE)
    with keyed_connection(directory) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (8,)
        assert db.execute("SELECT name FROM activity WHERE id = 'old'").fetchone() == (
            "Synthetic v8",
        )
        assert (
            db.execute(
                "SELECT name FROM sqlite_schema WHERE name = ?",
                ("activity_road_screen_cache",),
            ).fetchone()
            is None
        )


def test_v9_migration_preserves_existing_matches_and_starts_without_profiles(
    storage, tmp_path
):
    road = import_module("custom_components.trackatlas.road_matching")
    directory = tmp_path / "vault"
    storage.create_vault(directory, OWNER, PASSPHRASE)
    with keyed_connection(directory) as db, db:
        db.execute("DROP TABLE activity_road_preference")
        db.execute("PRAGMA user_version = 9")
        db.execute("INSERT INTO activity (id, name) VALUES ('old', 'Synthetic v9')")
        db.execute(
            "INSERT INTO activity_source VALUES (?, ?, ?, ?, ?)",
            ("old", "gpx", "original.gpx", SOURCE, sha256(SOURCE).digest()),
        )
        db.execute("INSERT INTO activity_track VALUES ('old', 0)")
        db.execute("INSERT INTO activity_segment VALUES ('old', 0, 0)")
        db.execute(
            "INSERT INTO activity_road_match VALUES ('old', 0, 0, 'auto', ?)",
            ("[[[0,0],[0,0.001]]]",),
        )

    with closing(storage.open_vault(directory, OWNER, PASSPHRASE)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (
            storage.ACTIVITY_SCHEMA_VERSION,
        )
        assert road.road_preference(db, "old") == ("pending", 0)
        assert road.has_road_match(db, "old", "auto")
        assert storage.read_original_gpx(db, "old") == SOURCE
