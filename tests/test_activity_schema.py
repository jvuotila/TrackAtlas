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


@contextmanager
def keyed_connection(directory):
    """Use the preceding on-disk format without running the current migration."""
    with closing(sqlcipher.connect(directory / "vault.db")) as db:
        db.set_key(PASSPHRASE)
        db.execute("PRAGMA cipher_compatibility = 4")
        yield db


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


def test_v1_migrates_in_place_and_reopens_as_v9(storage, legacy_vault):
    database = legacy_vault / "vault.db"
    original_inode = database.stat().st_ino
    with pytest.raises(sqlcipher.DatabaseError):
        storage.open_vault(legacy_vault, OWNER, "wrong synthetic passphrase")
    with keyed_connection(legacy_vault) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (1,)

    with closing(storage.open_vault(legacy_vault, OWNER, PASSPHRASE)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (9,)
        assert db.execute("SELECT owner FROM vault").fetchone() == (OWNER,)
        assert db.execute("SELECT count(*) FROM activity").fetchone() == (0,)
    with closing(storage.open_vault(legacy_vault, OWNER, PASSPHRASE)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (9,)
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
        assert db.execute("PRAGMA user_version").fetchone() == (9,)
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


@pytest.mark.parametrize("version", [0, 10])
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
        assert db.execute("PRAGMA user_version").fetchone() == (9,)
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
        assert db.execute("PRAGMA user_version").fetchone() == (9,)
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
        db.execute("PRAGMA user_version = 6")
        db.execute("INSERT INTO activity (id, name) VALUES ('old', 'Synthetic v6')")
        db.execute(
            "INSERT INTO activity_source VALUES (?, ?, ?, ?, ?)",
            ("old", "gpx", "original.gpx", SOURCE, sha256(SOURCE).digest()),
        )

    with closing(storage.open_vault(directory, OWNER, PASSPHRASE)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (9,)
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
        db.execute("PRAGMA user_version = 7")
        db.execute("INSERT INTO activity (id, name) VALUES ('old', 'Synthetic v7')")
        db.execute(
            "INSERT INTO activity_source VALUES (?, ?, ?, ?, ?)",
            ("old", "gpx", "original.gpx", SOURCE, sha256(SOURCE).digest()),
        )
    with closing(storage.open_vault(directory, OWNER, PASSPHRASE)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (9,)
        assert db.execute("SELECT COUNT(*) FROM poster_style").fetchone() == (0,)
        assert storage.read_original_gpx(db, "old") == SOURCE


def test_failed_v7_poster_style_migration_rolls_back(storage, tmp_path, monkeypatch):
    directory = tmp_path / "vault"
    storage.create_vault(directory, OWNER, PASSPHRASE)
    with keyed_connection(directory) as db, db:
        db.execute("DROP TABLE poster_style")
        db.execute("DROP TABLE activity_road_screen_cache")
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
        db.execute("PRAGMA user_version = 8")
        db.execute("INSERT INTO activity (id, name) VALUES ('old', 'Synthetic v8')")
        db.execute(
            "INSERT INTO activity_source VALUES (?, ?, ?, ?, ?)",
            ("old", "gpx", "original.gpx", SOURCE, sha256(SOURCE).digest()),
        )

    with closing(storage.open_vault(directory, OWNER, PASSPHRASE)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (9,)
        assert db.execute(
            "SELECT COUNT(*) FROM activity_road_screen_cache"
        ).fetchone() == (0,)
        assert storage.read_original_gpx(db, "old") == SOURCE


def test_failed_v8_road_screen_migration_rolls_back(storage, tmp_path, monkeypatch):
    directory = tmp_path / "vault"
    storage.create_vault(directory, OWNER, PASSPHRASE)
    with keyed_connection(directory) as db, db:
        db.execute("DROP TABLE activity_road_screen_cache")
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
