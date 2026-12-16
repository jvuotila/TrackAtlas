"""Exercise a candidate SQLCipher wheel in a temporary synthetic vault."""

import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlcipher3 import dbapi2 as sqlcipher

MARKER = "TRACKATLAS_SYNTHETIC_PROBE_" * 100
SYNTHETIC_KEY = "TrackAtlas synthetic password for test artifacts only"


def assert_unreadable(database: Path) -> None:
    """Check that the marker is absent and incorrect readers cannot query it."""
    assert b"TRACKATLAS_SYNTHETIC_PROBE_" not in database.read_bytes()
    with closing(sqlcipher.connect(database)) as wrong_key:
        wrong_key.execute("PRAGMA key = 'incorrect synthetic password'")
        try:
            wrong_key.execute("SELECT payload FROM probe").fetchone()
        except sqlcipher.DatabaseError:
            pass
        else:
            raise AssertionError("Wrong passphrase read the database")

    with closing(sqlite3.connect(database)) as plaintext:
        try:
            plaintext.execute("SELECT payload FROM probe").fetchone()
        except sqlite3.DatabaseError:
            pass
        else:
            raise AssertionError("Ordinary SQLite read the database")


def probe(journal_mode: str, parent: Path | None = None) -> str:
    """Test encrypted persistence and examine a live journal or WAL."""
    if not __debug__:
        raise RuntimeError("Run the SQLCipher probe with assertions enabled")
    with TemporaryDirectory(prefix=".trackatlas-synthetic-", dir=parent) as directory:
        database = Path(directory) / "probe.db"
        with closing(sqlcipher.connect(database)) as connection:
            connection.execute(f"PRAGMA key = '{SYNTHETIC_KEY}'")
            (cipher_version,) = connection.execute("PRAGMA cipher_version").fetchone()
            assert cipher_version.startswith("4.")
            connection.execute("PRAGMA temp_store = MEMORY")
            assert connection.execute("PRAGMA temp_store").fetchone() == (2,)
            assert connection.execute(
                f"PRAGMA journal_mode = {journal_mode}"
            ).fetchone() == (journal_mode,)
            connection.execute("CREATE TABLE probe (payload TEXT)")
            connection.execute("INSERT INTO probe VALUES (?)", (MARKER,))
            connection.commit()

            if journal_mode == "delete":
                connection.execute("UPDATE probe SET payload = ?", ("not committed",))
                journal = database.with_suffix(".db-journal")
            else:
                journal = database.with_suffix(".db-wal")
            artifacts = tuple(Path(directory).iterdir())
            assert journal in artifacts and journal.stat().st_size
            for artifact in artifacts:
                assert b"TRACKATLAS_SYNTHETIC_PROBE_" not in artifact.read_bytes(), (
                    artifact.name
                )
            connection.rollback()
            artifact_names = ", ".join(sorted(artifact.name for artifact in artifacts))

        assert_unreadable(database)
        with closing(sqlcipher.connect(database)) as reopened:
            reopened.execute(f"PRAGMA key = '{SYNTHETIC_KEY}'")
            assert reopened.execute("SELECT payload FROM probe").fetchone() == (MARKER,)
            assert reopened.execute("PRAGMA cipher_integrity_check").fetchall() == []
        return (
            f"SQLCipher {cipher_version}, {journal_mode}: "
            f"{artifact_names}, checks passed"
        )


if __name__ == "__main__":
    print(probe("delete"))
    print(probe("wal"))
