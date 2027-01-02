"""TrackAtlas vault checks through Home Assistant's authenticated HTTP server."""

import asyncio
import errno
import json
import os
import sqlite3
from contextlib import closing
from datetime import timedelta
from hashlib import sha256
from importlib import import_module
from pathlib import Path
from threading import Event

import pytest
from aiohttp import FormData
from homeassistant.auth import GROUP_ID_ADMIN
from homeassistant.backup_restore import RESTORE_BACKUP_FILE, restore_backup
from homeassistant.components.backup.manager import CoreBackupReaderWriter
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    MockUser,
    async_fire_time_changed,
)
from sqlcipher3 import dbapi2 as sqlcipher

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")

URL = "/api/trackatlas/vault"
BACKUP_EXPORT_URL = "/api/trackatlas/backup/export"
BACKUP_RESTORE_URL = "/api/trackatlas/backup/restore"
PASSPHRASE = "synthetic-only café vault test ' passphrase"
MARKER = "TRACKATLAS_SYNTHETIC_VAULT_DATA"


@pytest.fixture
async def entry(hass, enable_custom_integrations):
    entry = MockConfigEntry(domain="trackatlas", data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    return entry


async def get_state(client, expected):
    response = await client.get(URL)
    assert response.status == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert (await response.json())["state"] == expected


async def initialize(client, **overrides):
    data = {
        "action": "initialize",
        "own_vault": True,
        "passphrase": PASSPHRASE,
        "confirm": PASSPHRASE,
    }
    return await client.post(URL, json=data | overrides)


def unlock_body(passphrase=PASSPHRASE):
    return {"action": "unlock", "passphrase": passphrase}


@pytest.fixture
def vault_path(hass, hass_admin_user):
    return Path(hass.config.path(".storage", "trackatlas_vaults", hass_admin_user.id))


async def test_owner_setup_and_reload_leave_existing_vault_locked(
    hass, entry, hass_client, caplog, vault_path
):
    """Existing empty entries can bootstrap a vault without storing credentials."""
    client = await hass_client()
    await get_state(client, "uninitialized")
    assert (await initialize(client, own_vault=False)).status == 400
    assert (await initialize(client, confirm="different synthetic value")).status == 400
    assert (await initialize(client)).status == 200
    assert not entry.data and not entry.options

    database = vault_path / "vault.db"
    assert not database.read_bytes().startswith(b"SQLite format 3")
    with closing(sqlite3.connect(database)) as plaintext:
        with pytest.raises(sqlite3.DatabaseError):
            plaintext.execute("SELECT owner FROM vault").fetchone()

    await get_state(client, "locked")
    assert (await client.post(URL, json=unlock_body())).status == 200
    await get_state(client, "unlocked")
    assert await hass.config_entries.async_reload(entry.entry_id)
    await get_state(client, "locked")
    assert (await client.post(URL, json=unlock_body())).status == 200
    assert (await client.post(URL, json={"action": "lock"})).status == 200
    await get_state(client, "locked")

    assert (await initialize(client)).status == 409
    assert PASSPHRASE not in caplog.text
    for artifact in database.parent.iterdir():
        assert PASSPHRASE.encode() not in artifact.read_bytes()

    await hass.config_entries.async_remove(entry.entry_id)
    assert database.is_file()
    replacement = MockConfigEntry(domain="trackatlas", data={})
    replacement.add_to_hass(hass)
    assert await hass.config_entries.async_setup(replacement.entry_id)
    await get_state(client, "locked")


async def test_named_poster_styles_require_unlocked_owner_and_survive_reload(
    hass,
    entry,
    hass_client,
    hass_client_no_auth,
    hass_read_only_access_token,
    vault_path,
):
    styles_url = "/api/trackatlas/poster-styles"
    owner = await hass_client()
    anonymous = await hass_client_no_auth()
    other = await hass_client(hass_read_only_access_token)
    assert (await anonymous.post(styles_url, json={"action": "list"})).status == 401
    assert (await initialize(owner)).status == 200
    assert (await owner.post(styles_url, json={"action": "list"})).status == 409
    assert (await owner.post(URL, json=unlock_body())).status == 200
    marker = "SYNTHETIC_POSTER_STYLE_PRIVATE"
    create = {
        "action": "save",
        "name": marker,
        "settings": {"margin": 80, "duration": True, "frameLighten": 35},
        "overwrite": False,
    }
    assert (await owner.post(styles_url, json=create)).status == 200
    replacement = create | {
        "settings": {"margin": 120, "duration": True, "frameLighten": 35}
    }
    assert (await owner.post(styles_url, json=replacement)).status == 409
    response = await owner.post(styles_url, json={"action": "list"})
    assert (await response.json())["result"] == [
        {
            "name": marker,
            "settings": {"margin": 80, "duration": True, "frameLighten": 35},
        }
    ]
    assert (
        await owner.post(styles_url, json=replacement | {"overwrite": True})
    ).status == 200
    assert (
        await owner.post(styles_url, json=create | {"settings": {"title": "private"}})
    ).status == 400
    assert (await other.post(styles_url, json={"action": "list"})).status != 200
    assert (await initialize(other)).status == 200
    assert (await other.post(URL, json=unlock_body())).status == 200
    response = await other.post(styles_url, json={"action": "list"})
    assert (await response.json())["result"] == []
    assert (
        await other.post(styles_url, json=create | {"settings": {"margin": 90}})
    ).status == 200
    await hass.config_entries.async_reload(entry.entry_id)
    assert (await owner.post(styles_url, json={"action": "list"})).status == 409
    assert (await owner.post(URL, json=unlock_body())).status == 200
    response = await owner.post(styles_url, json={"action": "list"})
    assert response.headers["Cache-Control"] == "no-store"
    assert (await response.json())["result"] == [
        {
            "name": marker,
            "settings": {"margin": 120, "duration": True, "frameLighten": 35},
        }
    ]
    assert (await owner.post(URL, json={"action": "lock"})).status == 200
    for artifact in vault_path.iterdir():
        assert marker.encode() not in artifact.read_bytes()
    assert (await owner.post(URL, json=unlock_body())).status == 200
    assert (
        await owner.post(styles_url, json={"action": "delete", "name": marker})
    ).status == 200
    response = await owner.post(styles_url, json={"action": "list"})
    assert (await response.json())["result"] == []
    assert (await owner.post(URL, json={"action": "lock"})).status == 200


async def test_vault_accepts_eight_character_passphrase(entry, hass_client):
    owner = await hass_client()
    short = "abc123!"
    minimum = "abc123!?"
    response = await initialize(owner, passphrase=short, confirm=short)
    assert response.status == 400
    assert (await response.json())["error"] == "invalid_passphrase"
    await get_state(owner, "uninitialized")

    assert (await initialize(owner, passphrase=minimum, confirm=minimum)).status == 200
    assert (await owner.post(URL, json=unlock_body(minimum))).status == 200
    await get_state(owner, "unlocked")


async def test_abandon_locked_vault_preserves_encrypted_data_and_other_user(
    hass,
    entry,
    hass_client,
    hass_client_no_auth,
    hass_read_only_access_token,
    hass_admin_user,
    vault_path,
):
    storage = import_module("custom_components.trackatlas.storage")
    owner = await hass_client()
    other = await hass_client(hass_read_only_access_token)
    anonymous = await hass_client_no_auth()
    assert (await initialize(owner)).status == 200
    assert (await initialize(other)).status == 200
    assert (await owner.post(URL, json=unlock_body())).status == 200
    assert (
        await owner.post(URL, json={"action": "set_osm_consent", "allow_osm": True})
    ).status == 200
    vault = await entry.runtime_data.async_vault(hass_admin_user.id)

    def write_marker():
        with vault._database:
            vault._database.execute("CREATE TABLE synthetic_data (content TEXT)")
            vault._database.execute("INSERT INTO synthetic_data VALUES (?)", (MARKER,))

    await hass.async_add_executor_job(write_marker)
    request = {"action": "abandon", "confirm": True}
    assert (await anonymous.post(URL, json=request)).status == 401
    assert (await owner.post(URL, json=request)).status == 409
    assert (await owner.post(URL, json={"action": "lock"})).status == 200
    assert (await owner.post(URL, json={"action": "abandon"})).status == 400
    assert (await owner.post(URL, json=request | {"confirm": False})).status == 400
    assert (await owner.post(URL, json=request)).status == 200
    await get_state(owner, "uninitialized")
    assert (await (await owner.get(URL)).json())["osm_allowed"] is False
    await get_state(other, "locked")
    assert not vault_path.exists()
    archives = list(vault_path.parent.glob(".trackatlas-recovery-*"))
    assert len(archives) == 1
    assert MARKER.encode() not in (archives[0] / "vault.db").read_bytes()

    def read_archive():
        with closing(
            storage.open_vault(archives[0], hass_admin_user.id, PASSPHRASE)
        ) as db:
            return db.execute("SELECT content FROM synthetic_data").fetchone()

    assert await hass.async_add_executor_job(read_archive) == (MARKER,)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await get_state(owner, "uninitialized")
    assert (await initialize(owner)).status == 200
    assert (await owner.post(URL, json=unlock_body())).status == 200
    assert (await other.post(URL, json=unlock_body())).status == 200
    assert await hass.async_add_executor_job(read_archive) == (MARKER,)


async def test_abandon_rejects_wrong_owner_transport_and_uncertain_failure(
    hass,
    entry,
    hass_client,
    hass_admin_user,
    hass_read_only_user,
    connection_policy,
    monkeypatch,
    vault_path,
):
    vault_module = import_module("custom_components.trackatlas.vault")
    owner = await hass_client()
    connection_policy("secure")
    assert (await initialize(owner)).status == 200
    vault = await entry.runtime_data.async_vault(hass_admin_user.id)
    with pytest.raises(vault_module.VaultError) as error:
        await vault.async_abandon(hass_read_only_user.id, vault_module.Transport.SECURE)
    assert error.value.code == "forbidden"
    connection_policy("other_http")
    response = await owner.post(URL, json={"action": "abandon", "confirm": True})
    assert response.status == 400
    assert (await response.json())["error"] == "secure_transport"
    assert vault_path.exists()
    connection_policy("secure")

    def archive_then_fail(*args, **kwargs):
        vault_module_original(*args, **kwargs)
        raise OSError("synthetic failure after publication")

    vault_module_original = vault_module.archive_vault
    monkeypatch.setattr(vault_module, "archive_vault", archive_then_fail)
    response = await owner.post(URL, json={"action": "abandon", "confirm": True})
    assert response.status == 503
    assert (await response.json())["error"] == "abandon_uncertain"
    assert (await owner.get(URL)).status == 503
    assert len(list(vault_path.parent.glob(".trackatlas-recovery-*"))) == 1
    assert await hass.config_entries.async_reload(entry.entry_id)
    await get_state(owner, "uninitialized")


async def test_abandon_legacy_vault_does_not_replace_another_vault(
    hass,
    entry,
    hass_client,
    hass_admin_user,
    vault_path,
):
    storage = import_module("custom_components.trackatlas.storage")
    legacy = Path(hass.config.path(".storage", "trackatlas_vault"))
    await hass.async_add_executor_job(
        storage.create_vault, legacy, hass_admin_user.id, PASSPHRASE
    )
    await hass.async_add_executor_job(
        storage.create_vault, vault_path, hass_admin_user.id, PASSPHRASE
    )
    assert await hass.config_entries.async_reload(entry.entry_id)
    owner = await hass_client()
    response = await owner.post(URL, json={"action": "abandon", "confirm": True})
    assert (await response.json())["error"] == "abandon_uncertain"
    assert legacy.exists() and vault_path.exists()
    assert not list(legacy.parent.glob(".trackatlas-recovery-*"))


async def test_abandon_legacy_vault_and_start_over_after_reload(
    hass,
    entry,
    hass_client,
    hass_admin_user,
    vault_path,
):
    storage = import_module("custom_components.trackatlas.storage")
    legacy = Path(hass.config.path(".storage", "trackatlas_vault"))
    await hass.async_add_executor_job(
        storage.create_vault, legacy, hass_admin_user.id, PASSPHRASE
    )
    assert await hass.config_entries.async_reload(entry.entry_id)
    owner = await hass_client()
    assert (
        await owner.post(URL, json={"action": "abandon", "confirm": True})
    ).status == 200
    assert not legacy.exists()
    assert len(list(legacy.parent.glob(".trackatlas-recovery-*"))) == 1
    assert await hass.config_entries.async_reload(entry.entry_id)
    await get_state(owner, "uninitialized")
    assert (await initialize(owner)).status == 200
    assert vault_path.exists()
    assert await hass.config_entries.async_reload(entry.entry_id)
    await get_state(owner, "locked")


async def test_cancelled_abandon_waits_for_archive_and_fails_closed(
    hass,
    entry,
    hass_client,
    hass_admin_user,
    monkeypatch,
    vault_path,
):
    vault_module = import_module("custom_components.trackatlas.vault")
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    vault = await entry.runtime_data.async_vault(hass_admin_user.id)
    started, release = Event(), Event()
    original = vault_module.archive_vault

    def paused_archive(*args, **kwargs):
        started.set()
        if not release.wait(5):
            raise TimeoutError("synthetic archive did not resume")
        original(*args, **kwargs)

    monkeypatch.setattr(vault_module, "archive_vault", paused_archive)
    task = asyncio.create_task(
        vault.async_abandon(hass_admin_user.id, vault_module.Transport.SECURE)
    )
    try:
        assert await hass.async_add_executor_job(started.wait, 5)
        task.cancel()
        await asyncio.sleep(0)
        assert not task.done()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert not vault_path.exists()
        assert len(list(vault_path.parent.glob(".trackatlas-recovery-*"))) == 1
        assert (await owner.get(URL)).status == 503
    finally:
        release.set()


async def test_archive_list_restore_and_delete_are_owner_scoped(
    hass,
    entry,
    hass_client,
    hass_read_only_access_token,
    hass_admin_user,
    vault_path,
):
    owner = await hass_client()
    other = await hass_client(hass_read_only_access_token)
    assert (await initialize(owner)).status == 200
    assert (await owner.post(URL, json=unlock_body())).status == 200
    vault = await entry.runtime_data.async_vault(hass_admin_user.id)

    def write_marker():
        with vault._database:
            vault._database.execute("CREATE TABLE synthetic_archive (content TEXT)")
            vault._database.execute(
                "INSERT INTO synthetic_archive VALUES (?)", (MARKER,)
            )

    await hass.async_add_executor_job(write_marker)
    assert (await owner.post(URL, json={"action": "lock"})).status == 200
    assert (
        await owner.post(URL, json={"action": "abandon", "confirm": True})
    ).status == 200
    listing = {"action": "list_archives", "allow_local_http": False}
    archives = (await (await owner.post(URL, json=listing)).json())["archives"]
    assert len(archives) == 1
    archive_id = archives[0]["id"]
    assert (await (await other.post(URL, json=listing)).json())["archives"] == []
    assert (await initialize(other)).status == 200
    assert (await other.post(URL, json=unlock_body())).status == 200
    assert (await initialize(owner)).status == 200
    restore = {
        "action": "restore_archive",
        "id": archive_id,
        "passphrase": "wrong synthetic passphrase",
        "replace": True,
        "allow_local_http": False,
    }
    response = await other.post(URL, json=restore | {"passphrase": PASSPHRASE})
    assert (await response.json())["error"] == "restore_invalid"
    await get_state(other, "unlocked")
    delete = {"action": "delete_archive", "id": archive_id, "confirm": True}
    assert (await other.post(URL, json=delete)).status == 503
    response = await owner.post(URL, json=restore)
    assert (await response.json())["error"] == "restore_invalid"
    await get_state(owner, "locked")
    vault._retry_after = 0
    response = await owner.post(URL, json=restore | {"passphrase": PASSPHRASE})
    assert response.status == 200
    await get_state(owner, "locked")
    archives_after = (await (await owner.post(URL, json=listing)).json())["archives"]
    assert len(archives_after) == 2
    assert archive_id in {archive["id"] for archive in archives_after}
    assert (await owner.post(URL, json=unlock_body())).status == 200

    def read_marker():
        return vault._database.execute(
            "SELECT content FROM synthetic_archive"
        ).fetchone()

    assert await hass.async_add_executor_job(read_marker) == (MARKER,)
    assert (await owner.post(URL, json=delete | {"confirm": False})).status == 400
    assert (await owner.post(URL, json=delete | {"id": "../vault"})).status == 503
    assert (await owner.post(URL, json=delete)).status == 200
    assert vault_path.exists()
    remaining = (await (await owner.post(URL, json=listing)).json())["archives"]
    assert len(remaining) == 1 and remaining[0]["id"] != archive_id


async def test_archive_restores_without_an_existing_vault(
    hass, entry, hass_client, hass_admin_user, vault_path
):
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    assert (
        await owner.post(URL, json={"action": "abandon", "confirm": True})
    ).status == 200
    listing = {"action": "list_archives", "allow_local_http": False}
    archive_id = (await (await owner.post(URL, json=listing)).json())["archives"][0][
        "id"
    ]
    response = await owner.post(
        URL,
        json={
            "action": "restore_archive",
            "id": archive_id,
            "passphrase": PASSPHRASE,
            "replace": False,
            "allow_local_http": False,
        },
    )
    assert response.status == 200
    assert (await response.json())["state"] == "locked"
    assert vault_path.exists()
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert (await owner.post(URL, json=unlock_body())).status == 200
    archives = (await (await owner.post(URL, json=listing)).json())["archives"]
    assert len(archives) == 1


async def test_cancelled_archive_preparation_leaves_active_vault_unchanged(
    hass, entry, hass_client, hass_admin_user, monkeypatch, vault_path
):
    vault_module = import_module("custom_components.trackatlas.vault")
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    assert (
        await owner.post(URL, json={"action": "abandon", "confirm": True})
    ).status == 200
    listing = {"action": "list_archives", "allow_local_http": False}
    archive_id = (await (await owner.post(URL, json=listing)).json())["archives"][0][
        "id"
    ]
    assert (await initialize(owner)).status == 200
    before = (vault_path / "vault.db").read_bytes()
    vault = await entry.runtime_data.async_vault(hass_admin_user.id)
    started, release = Event(), Event()
    original = vault_module.prepare_archived_vault

    def paused_prepare(*args, **kwargs):
        started.set()
        if not release.wait(5):
            raise TimeoutError("synthetic archive preparation did not resume")
        return original(*args, **kwargs)

    monkeypatch.setattr(vault_module, "prepare_archived_vault", paused_prepare)
    task = asyncio.create_task(
        vault.async_restore_archive(
            hass_admin_user.id,
            PASSPHRASE,
            vault_module.Transport.SECURE,
            archive_id,
            replace=True,
            local_http=False,
        )
    )
    try:
        assert await hass.async_add_executor_job(started.wait, 5)
        task.cancel()
        await asyncio.sleep(0)
        assert not task.done()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert (vault_path / "vault.db").read_bytes() == before
        archives = (await (await owner.post(URL, json=listing)).json())["archives"]
        assert len(archives) == 1
        assert not list(vault_path.parent.glob(".trackatlas-restore-*"))
    finally:
        release.set()


@pytest.mark.parametrize("extra_file", ["unexpected", "vault.db-wal"])
async def test_archive_restore_rejects_unexpected_files_and_preserves_both_vaults(
    hass, entry, hass_client, vault_path, extra_file
):
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    assert (
        await owner.post(URL, json={"action": "abandon", "confirm": True})
    ).status == 200
    listing = {"action": "list_archives", "allow_local_http": False}
    archive_id = (await (await owner.post(URL, json=listing)).json())["archives"][0][
        "id"
    ]
    archive = next(vault_path.parent.glob(".trackatlas-recovery-*"))
    (archive / extra_file).write_text("synthetic", encoding="utf-8")
    assert (await initialize(owner)).status == 200
    before = (vault_path / "vault.db").read_bytes()
    response = await owner.post(
        URL,
        json={
            "action": "restore_archive",
            "id": archive_id,
            "passphrase": PASSPHRASE,
            "replace": True,
            "allow_local_http": False,
        },
    )
    assert (await response.json())["error"] == "restore_invalid"
    assert (vault_path / "vault.db").read_bytes() == before
    assert (archive / extra_file).read_text(encoding="utf-8") == "synthetic"
    assert not list(vault_path.parent.glob(".trackatlas-restore-*"))


async def test_archive_restore_reports_unavailable_backend(
    entry, hass_client, vault_path, monkeypatch
):
    staged_backup = import_module("custom_components.trackatlas.staged_backup")
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    assert (
        await owner.post(URL, json={"action": "abandon", "confirm": True})
    ).status == 200
    listing = {"action": "list_archives", "allow_local_http": False}
    archive_id = (await (await owner.post(URL, json=listing)).json())["archives"][0][
        "id"
    ]
    assert (await initialize(owner)).status == 200
    before = (vault_path / "vault.db").read_bytes()

    def unavailable(*args):
        raise OSError("synthetic missing SQLCipher interface")

    monkeypatch.setattr(staged_backup.ctypes, "CDLL", unavailable)
    response = await owner.post(
        URL,
        json={
            "action": "restore_archive",
            "id": archive_id,
            "passphrase": PASSPHRASE,
            "replace": True,
            "allow_local_http": False,
        },
    )
    assert response.status == 503
    assert (await response.json())["error"] == "restore_unavailable"
    assert (vault_path / "vault.db").read_bytes() == before
    assert not list(vault_path.parent.glob(".trackatlas-restore-*"))


async def test_archive_restore_rejects_plaintext_without_leaving_staging(
    entry, hass_client, vault_path
):
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    assert (
        await owner.post(URL, json={"action": "abandon", "confirm": True})
    ).status == 200
    listing = {"action": "list_archives", "allow_local_http": False}
    archive_id = (await (await owner.post(URL, json=listing)).json())["archives"][0][
        "id"
    ]
    archive = next(vault_path.parent.glob(".trackatlas-recovery-*"))
    plaintext = b"synthetic untrusted archive content"
    (archive / "vault.db").write_bytes(plaintext)
    assert (await initialize(owner)).status == 200
    before = (vault_path / "vault.db").read_bytes()
    response = await owner.post(
        URL,
        json={
            "action": "restore_archive",
            "id": archive_id,
            "passphrase": PASSPHRASE,
            "replace": True,
            "allow_local_http": False,
        },
    )
    assert (await response.json())["error"] == "restore_invalid"
    assert (archive / "vault.db").read_bytes() == plaintext
    assert (vault_path / "vault.db").read_bytes() == before
    assert not list(vault_path.parent.glob(".trackatlas-upload-*"))
    assert not list(vault_path.parent.glob(".trackatlas-restore-*"))


async def test_archive_restore_publication_failure_is_reported_as_uncertain(
    hass, entry, hass_client, monkeypatch, vault_path
):
    vault_module = import_module("custom_components.trackatlas.vault")
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    assert (
        await owner.post(URL, json={"action": "abandon", "confirm": True})
    ).status == 200
    listing = {"action": "list_archives", "allow_local_http": False}
    archive_id = (await (await owner.post(URL, json=listing)).json())["archives"][0][
        "id"
    ]
    assert (await initialize(owner)).status == 200
    publish = vault_module.publish_restore_candidate

    def publish_then_fail(*args, **kwargs):
        publish(*args, **kwargs)
        raise OSError("synthetic uncertain publication")

    monkeypatch.setattr(vault_module, "publish_restore_candidate", publish_then_fail)
    response = await owner.post(
        URL,
        json={
            "action": "restore_archive",
            "id": archive_id,
            "passphrase": PASSPHRASE,
            "replace": True,
            "allow_local_http": False,
        },
    )
    assert (await response.json())["error"] == "restore_uncertain"
    assert (await owner.get(URL)).status == 503
    assert len(list(vault_path.parent.glob(".trackatlas-recovery-*"))) == 2
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert (await owner.post(URL, json=unlock_body())).status == 200


def test_encrypted_backup_contains_committed_vault_without_plaintext(tmp_path):
    storage = import_module("custom_components.trackatlas.storage")
    owner = "syntheticowner"
    directory = tmp_path / "source"
    backup_path = tmp_path / "backup.db"
    source_gpx = (Path(__file__).parent / "fixtures" / "synthetic.gpx").read_bytes()
    storage.create_vault(directory, owner, PASSPHRASE)
    with closing(storage.open_vault(directory, owner, PASSPHRASE)) as database:
        assert (
            storage.import_gpx(database, "synthetic.gpx", source_gpx)
            == storage.ImportResult.IMPORTED
        )
        with database:
            database.execute("CREATE TABLE synthetic_data (content TEXT)")
            database.execute("INSERT INTO synthetic_data VALUES (?)", (MARKER,))
        storage.write_encrypted_backup(
            database, directory, owner, PASSPHRASE, backup_path
        )
        with database:
            database.execute("DELETE FROM synthetic_data")

    assert MARKER.encode() not in backup_path.read_bytes()
    assert b"TRACKATLAS_SYNTHETIC_GPX_TRACK" not in backup_path.read_bytes()
    assert PASSPHRASE.encode() not in backup_path.read_bytes()
    assert backup_path.stat().st_mode & 0o777 == 0o600
    with closing(sqlite3.connect(backup_path)) as plaintext:
        with pytest.raises(sqlite3.DatabaseError):
            plaintext.execute("SELECT content FROM synthetic_data").fetchone()
    with closing(sqlcipher.connect(backup_path)) as wrong:
        wrong.set_key("incorrect synthetic passphrase")
        with pytest.raises(sqlcipher.DatabaseError):
            wrong.execute("SELECT content FROM synthetic_data").fetchone()
    with closing(sqlcipher.connect(backup_path)) as restored:
        restored.set_key(PASSPHRASE)
        assert restored.execute("SELECT content FROM synthetic_data").fetchone() == (
            MARKER,
        )
        assert restored.execute("SELECT owner FROM vault").fetchone() == (owner,)
        assert restored.execute("SELECT content FROM activity_source").fetchone() == (
            source_gpx,
        )


def test_encrypted_backup_preserves_existing_files_and_cleans_up_on_error(
    tmp_path, monkeypatch
):
    storage = import_module("custom_components.trackatlas.storage")
    owner = "syntheticowner"
    directory = tmp_path / "source"
    backup_path = tmp_path / "backup.db"
    storage.create_vault(directory, owner, PASSPHRASE)
    with closing(storage.open_vault(directory, owner, PASSPHRASE)) as database:
        with pytest.raises(storage.STORAGE_ERRORS):
            storage.write_encrypted_backup(
                database,
                directory,
                owner,
                "incorrect synthetic passphrase",
                backup_path,
            )
        assert not backup_path.exists()
        backup_path.write_bytes(b"existing backup")
        with pytest.raises(FileExistsError):
            storage.write_encrypted_backup(
                database, directory, owner, PASSPHRASE, backup_path
            )
        assert backup_path.read_bytes() == b"existing backup"
        database.execute("BEGIN")
        with pytest.raises(storage.VaultFormatError):
            storage.write_encrypted_backup(
                database, directory, owner, PASSPHRASE, tmp_path / "transaction.db"
            )
        database.rollback()
        failed = tmp_path / "failed.db"

        def fail_connection(*args):
            raise sqlcipher.DatabaseError("synthetic snapshot failure")

        monkeypatch.setattr(storage, "verify_vault_passphrase", lambda *args: None)
        monkeypatch.setattr(storage, "_connect", fail_connection)
        with pytest.raises(sqlcipher.DatabaseError):
            storage.write_encrypted_backup(
                database, directory, owner, PASSPHRASE, failed
            )
        assert not failed.exists()


async def test_backup_export_requires_owner_and_streams_encrypted_snapshot(
    hass,
    entry,
    hass_client,
    hass_client_no_auth,
    hass_read_only_access_token,
    hass_admin_user,
    vault_path,
    tmp_path,
    caplog,
):
    owner = await hass_client()
    anonymous = await hass_client_no_auth()
    other = await hass_client(hass_read_only_access_token)
    body = {"passphrase": PASSPHRASE}
    assert (await anonymous.post(BACKUP_EXPORT_URL, json=body)).status == 401
    assert (await initialize(owner)).status == 200
    assert (await owner.post(BACKUP_EXPORT_URL, json=body)).status == 409
    assert (await owner.post(URL, json=unlock_body())).status == 200
    assert (await other.post(BACKUP_EXPORT_URL, json=body)).status == 409
    response = await owner.post(BACKUP_EXPORT_URL, json=body | {"extra": True})
    assert response.status == 400

    source = (Path(__file__).parent / "fixtures" / "synthetic.gpx").read_bytes()
    response = await owner.post(
        "/api/trackatlas/import",
        data=source,
        headers={
            "Content-Type": "application/octet-stream",
            "X-TrackAtlas-Filename": "synthetic.gpx",
        },
    )
    assert response.status == 201
    response = await owner.post(BACKUP_EXPORT_URL, json=body)
    assert response.status == 200
    assert response.headers["Cache-Control"] == "no-store"
    expected_date = dt_util.now().strftime("%Y-%m-%d")
    assert response.headers["Content-Disposition"] == (
        f'attachment; filename="{expected_date}_trackatlas_backup.db"'
    )
    content = await response.read()
    assert b"TRACKATLAS_SYNTHETIC_GPX_TRACK" not in content
    assert PASSPHRASE.encode() not in content
    backup = tmp_path / "download.db"
    backup.write_bytes(content)
    with closing(sqlcipher.connect(backup)) as database:
        database.set_key(PASSPHRASE)
        assert database.execute("SELECT owner FROM vault").fetchone() == (
            hass_admin_user.id,
        )
        assert database.execute("SELECT content FROM activity_source").fetchone() == (
            source,
        )
    await hass.async_block_till_done()
    assert list(vault_path.parent.glob(".trackatlas-export-*")) == []
    assert PASSPHRASE not in caplog.text
    wrong = {"passphrase": "wrong synthetic passphrase"}
    assert (await owner.post(BACKUP_EXPORT_URL, json=wrong)).status == 403
    assert (await owner.post(BACKUP_EXPORT_URL, json=body)).status == 429


async def test_cancelled_backup_export_finishes_before_vault_is_closed(
    entry, hass_client, hass_admin_user, vault_path, monkeypatch
):
    vault_module = import_module("custom_components.trackatlas.vault")
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    assert (await owner.post(URL, json=unlock_body())).status == 200
    vault = await entry.runtime_data.async_vault(hass_admin_user.id)
    original_backup = vault_module.create_temporary_encrypted_backup
    started = asyncio.Event()
    release = Event()
    loop = asyncio.get_running_loop()

    def paused_backup(*args):
        loop.call_soon_threadsafe(started.set)
        if not release.wait(10):
            raise TimeoutError("synthetic backup did not resume")
        return original_backup(*args)

    async def send(_path, _authorize):
        pytest.fail("cancelled backup must not be sent")

    monkeypatch.setattr(
        vault_module, "create_temporary_encrypted_backup", paused_backup
    )
    backup = asyncio.create_task(
        vault.async_export_backup(
            hass_admin_user.id, PASSPHRASE, vault_module.Transport.SECURE, send
        )
    )
    try:
        await asyncio.wait_for(started.wait(), 10)
        backup.cancel()
        lock = asyncio.create_task(
            vault.async_lock(hass_admin_user.id, vault_module.Transport.SECURE)
        )
        await asyncio.sleep(0)
        assert not lock.done()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await backup
        await lock
    finally:
        release.set()
    assert list(vault_path.parent.glob(".trackatlas-export-*")) == []
    await get_state(owner, "locked")


async def test_backup_export_sends_complete_encrypted_snapshot(entry, hass_client):
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    assert (await owner.post(URL, json=unlock_body())).status == 200
    response = await owner.post(BACKUP_EXPORT_URL, json={"passphrase": PASSPHRASE})
    assert response.status == 200
    assert len(await response.read()) > 128


async def test_backup_export_requires_allowed_transport(
    entry, hass_client, connection_policy
):
    owner = await hass_client()
    connection_policy("secure")
    assert (await initialize(owner)).status == 200
    assert (await owner.post(URL, json=unlock_body())).status == 200
    for transport in ("local_http", "other_http"):
        connection_policy(transport)
        response = await owner.post(BACKUP_EXPORT_URL, json={"passphrase": PASSPHRASE})
        assert response.status == 400
        assert await response.json() == {"error": "secure_transport"}


@pytest.mark.parametrize("phase", ["creating", "checking"])
async def test_backup_export_progress_is_owner_scoped_and_transient(
    entry,
    hass_client,
    hass_read_only_access_token,
    monkeypatch,
    phase,
    connection_policy,
):
    vault_module = import_module("custom_components.trackatlas.vault")
    owner = await hass_client()
    other = await hass_client(hass_read_only_access_token)
    connection_policy("secure")
    assert (await initialize(owner)).status == 200
    assert (await owner.post(URL, json=unlock_body())).status == 200
    original = vault_module.create_temporary_encrypted_backup
    started = asyncio.Event()
    release = Event()
    loop = asyncio.get_running_loop()
    progress_id = "a" * 32

    def paused_backup(database, directory, user_id, passphrase, progress):
        def report(current_phase, completed, total):
            progress(current_phase, completed, total)
            if current_phase == phase and completed > 0 and not release.is_set():
                loop.call_soon_threadsafe(started.set)
                if not release.wait(10):
                    raise TimeoutError("synthetic progress did not resume")

        return original(database, directory, user_id, passphrase, report)

    monkeypatch.setattr(
        vault_module, "create_temporary_encrypted_backup", paused_backup
    )
    task = asyncio.create_task(
        owner.post(
            BACKUP_EXPORT_URL,
            json={"passphrase": PASSPHRASE, "progress_id": progress_id},
        )
    )
    try:
        await asyncio.wait_for(started.wait(), 10)
        endpoint = f"{BACKUP_EXPORT_URL}/progress"
        progress = await owner.post(endpoint, json={"progress_id": progress_id})
        assert progress.status == 200
        assert progress.headers["Cache-Control"] == "no-store"
        result = await progress.json()
        assert result["phase"] == phase
        assert 0 < result["completed"] <= result["total"]
        denied = await other.post(endpoint, json={"progress_id": progress_id})
        assert denied.status == 404
        malformed = await owner.post(endpoint, json={"progress_id": "invalid"})
        assert malformed.status == 400
        connection_policy("other_http")
        insecure = await owner.post(endpoint, json={"progress_id": progress_id})
        assert insecure.status == 400
        assert await insecure.json() == {"error": "secure_transport"}
        connection_policy("secure")
        release.set()
        response = await task
        assert response.status == 200
        await response.read()
        for _ in range(100):
            progress = await owner.post(endpoint, json={"progress_id": progress_id})
            if progress.status == 404:
                break
            await asyncio.sleep(0.01)
        assert progress.status == 404
    finally:
        release.set()


async def test_backup_export_reports_failure_and_removes_temporary_files(
    entry, hass_client, vault_path, monkeypatch
):
    storage = import_module("custom_components.trackatlas.storage")
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    assert (await owner.post(URL, json=unlock_body())).status == 200

    def fail_backup(*args):
        raise sqlcipher.DatabaseError("synthetic snapshot failure")

    monkeypatch.setattr(storage, "write_encrypted_backup", fail_backup)
    progress_id = "b" * 32
    response = await owner.post(
        BACKUP_EXPORT_URL,
        json={"passphrase": PASSPHRASE, "progress_id": progress_id},
    )
    assert response.status == 503
    assert await response.json() == {"error": "export_failed"}
    assert list(vault_path.parent.glob(".trackatlas-export-*")) == []
    progress = await owner.post(
        f"{BACKUP_EXPORT_URL}/progress", json={"progress_id": progress_id}
    )
    assert progress.status == 404
    await get_state(owner, "unlocked")


async def test_backup_export_checks_owner_during_transfer(
    entry, hass_client, hass_admin_user, vault_path, monkeypatch
):
    vault_module = import_module("custom_components.trackatlas.vault")
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    assert (await owner.post(URL, json=unlock_body())).status == 200
    vault = await entry.runtime_data.async_vault(hass_admin_user.id)

    async def no_longer_eligible(_user_id):
        return False

    async def send(_path, authorize):
        monkeypatch.setattr(vault, "_is_eligible_user", no_longer_eligible)
        await authorize()

    with pytest.raises(vault_module.VaultError) as error:
        await vault.async_export_backup(
            hass_admin_user.id, PASSPHRASE, vault_module.Transport.SECURE, send
        )
    assert error.value.code == "forbidden"
    assert list(vault_path.parent.glob(".trackatlas-export-*")) == []
    assert vault._database is None


def backup_upload(
    content,
    *,
    passphrase=PASSPHRASE,
    replace=False,
    local_http=False,
    metadata_extra=None,
):
    form = FormData()
    form.add_field(
        "metadata",
        json.dumps(
            {
                "passphrase": passphrase,
                "replace": replace,
                "allow_local_http": local_http,
                **(metadata_extra or {}),
            }
        ),
    )
    form.add_field(
        "backup", content, filename="backup.db", content_type="application/octet-stream"
    )
    return form


async def test_recovery_setup_reset_and_archive_restore(
    hass, entry, hass_client, hass_admin_user, vault_path, caplog
):
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    assert (await owner.post(URL, json=unlock_body())).status == 200
    started = await owner.post(URL, json={"action": "start_recovery_setup"})
    assert started.status == 200
    pending = await started.json()
    key, identifier = pending["recovery_key"], pending["id"]
    assert len(key) == 64
    for path in vault_path.iterdir():
        assert key.encode() not in path.read_bytes()
    finish = {
        "action": "finish_recovery_setup",
        "id": identifier,
        "passphrase": PASSPHRASE,
        "confirm": True,
    }
    assert (await owner.post(URL, json=finish | {"confirm": False})).status == 400
    response = await owner.post(URL, json=finish)
    assert response.status == 200
    assert (await response.json())["recovery_configured"] is True
    await get_state(owner, "locked")
    assert (await owner.post(URL, json=unlock_body())).status == 200
    assert (
        await owner.post(URL, json={"action": "start_recovery_setup"})
    ).status == 409
    assert (await owner.post(URL, json={"action": "lock"})).status == 200
    replacement = "synthetic replacement passphrase"
    reset = {
        "action": "reset_passphrase",
        "recovery_key": key,
        "new": replacement,
        "confirm": replacement,
    }
    assert (
        await owner.post(URL, json=reset | {"recovery_key": "0" * 64})
    ).status == 403
    vault = await entry.runtime_data.async_vault(hass_admin_user.id)
    vault._retry_after = 0
    assert (await owner.post(URL, json=reset)).status == 200
    assert (await owner.post(URL, json=unlock_body(replacement))).status == 200
    listing = {"action": "list_archives", "allow_local_http": False}
    before = (await (await owner.post(URL, json=listing)).json())["archives"]
    assert (await owner.post(URL, json={"action": "lock"})).status == 200
    assert (
        await owner.post(URL, json={"action": "abandon", "confirm": True})
    ).status == 200
    after = (await (await owner.post(URL, json=listing)).json())["archives"]
    new_ids = {archive["id"] for archive in after} - {
        archive["id"] for archive in before
    }
    assert len(new_ids) == 1
    restored = await owner.post(
        URL,
        json={
            "action": "restore_archive",
            "id": new_ids.pop(),
            "passphrase": replacement,
            "replace": False,
            "allow_local_http": False,
        },
    )
    assert restored.status == 200
    assert (await restored.json())["recovery_configured"] is True
    assert (await owner.post(URL, json=unlock_body(replacement))).status == 200
    assert key not in caplog.text
    assert replacement not in caplog.text
    for path in vault_path.parent.rglob("*"):
        if path.is_file():
            contents = path.read_bytes()
            assert key.encode() not in contents
            assert replacement.encode() not in contents


async def test_recovery_setup_requires_unlock_and_rejects_stale_requests(
    hass, entry, hass_client, hass_admin_user
):
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    assert (
        await owner.post(URL, json={"action": "start_recovery_setup"})
    ).status == 409
    assert (await owner.post(URL, json=unlock_body())).status == 200
    first = await (
        await owner.post(URL, json={"action": "start_recovery_setup"})
    ).json()
    second = await (
        await owner.post(URL, json={"action": "start_recovery_setup"})
    ).json()
    finish = {
        "action": "finish_recovery_setup",
        "id": first["id"],
        "passphrase": PASSPHRASE,
        "confirm": True,
    }
    assert (await owner.post(URL, json=finish)).status == 409
    assert (
        await owner.post(
            URL, json={"action": "cancel_recovery_setup", "id": second["id"]}
        )
    ).status == 200
    assert (await owner.post(URL, json=finish | {"id": second["id"]})).status == 409
    await get_state(owner, "unlocked")
    vault = await entry.runtime_data.async_vault(hass_admin_user.id)
    assert vault._pending_recovery is None


async def test_recovery_operations_are_scoped_to_the_authenticated_owner(
    entry, hass_client, hass_client_no_auth, hass_read_only_access_token
):
    owner = await hass_client()
    other = await hass_client(hass_read_only_access_token)
    anonymous = await hass_client_no_auth()
    assert (await initialize(owner)).status == 200
    assert (await owner.post(URL, json=unlock_body())).status == 200
    start = {"action": "start_recovery_setup"}
    assert (await anonymous.post(URL, json=start)).status == 401
    assert (await other.post(URL, json=start)).status == 409
    pending = await (await owner.post(URL, json=start)).json()
    finish = {
        "action": "finish_recovery_setup",
        "id": pending["id"],
        "passphrase": PASSPHRASE,
        "confirm": True,
    }
    assert (await other.post(URL, json=finish)).status == 409
    assert (
        await other.post(
            URL, json={"action": "cancel_recovery_setup", "id": pending["id"]}
        )
    ).status == 200
    assert (await owner.post(URL, json=finish)).status == 200
    replacement = "synthetic replacement passphrase"
    reset = {
        "action": "reset_passphrase",
        "recovery_key": pending["recovery_key"],
        "new": replacement,
        "confirm": replacement,
    }
    assert (await other.post(URL, json=reset)).status == 409
    assert (await owner.post(URL, json=reset)).status == 200
    assert (await owner.post(URL, json=unlock_body(replacement))).status == 200


@pytest.mark.parametrize("use_recovery", [False, True])
async def test_recovery_backup_restores_and_exports_through_vault_api(
    hass, entry, hass_client, hass_admin_user, use_recovery
):
    recovery_slots = import_module("custom_components.trackatlas.recovery_slots")
    recovery_backup = import_module("custom_components.trackatlas.recovery_backup")
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    assert (await owner.post(URL, json=unlock_body())).status == 200
    vault = await entry.runtime_data.async_vault(hass_admin_user.id)

    def create_backup():
        prepared = recovery_slots.prepare_recovery_vault(
            vault._database, vault.directory, hass_admin_user.id, PASSPHRASE
        )
        try:
            candidate = Path(prepared.temporary.name)
            with closing(
                recovery_slots.open_recovery_vault(
                    candidate, hass_admin_user.id, PASSPHRASE, recovery=False
                )
            ) as database:
                backup = recovery_backup.create_recovery_backup(
                    database, candidate, hass_admin_user.id, PASSPHRASE
                )
            try:
                return (
                    Path(backup.name) / "backup"
                ).read_bytes(), prepared.recovery_key
            finally:
                backup.cleanup()
        finally:
            prepared.temporary.cleanup()

    contents, recovery_key = await hass.async_add_executor_job(create_backup)
    new_passphrase = "synthetic recovered passphrase"
    response = await owner.post(
        BACKUP_RESTORE_URL,
        data=backup_upload(
            contents,
            passphrase=recovery_key if use_recovery else PASSPHRASE,
            replace=True,
            metadata_extra=(
                {
                    "recovery": True,
                    "new_passphrase": new_passphrase,
                    "confirm": new_passphrase,
                }
                if use_recovery
                else None
            ),
        ),
    )
    assert response.status == 200
    assert (await response.json())["recovery_configured"] is True
    assert await hass.config_entries.async_reload(entry.entry_id)
    password = new_passphrase if use_recovery else PASSPHRASE
    assert (await owner.post(URL, json=unlock_body(password))).status == 200
    export = await owner.post(BACKUP_EXPORT_URL, json={"passphrase": password})
    assert export.status == 200
    assert (await export.read()).startswith(recovery_backup.MAGIC)


@pytest.mark.parametrize(
    "phase", ["restore_checking", "restore_copying", "restore_preparing"]
)
async def test_restore_progress_is_owner_scoped_and_transient(
    entry, hass_client, hass_read_only_access_token, monkeypatch, phase
):
    api = import_module("custom_components.trackatlas.vault_api")
    owner = await hass_client()
    other = await hass_client(hass_read_only_access_token)
    assert (await initialize(owner)).status == 200
    assert (await owner.post(URL, json=unlock_body())).status == 200
    export = await owner.post(BACKUP_EXPORT_URL, json={"passphrase": PASSPHRASE})
    backup = await export.read()
    progress_id = "d" * 32
    started = asyncio.Event()
    release = Event()
    loop = asyncio.get_running_loop()
    update = api._BackupProgress.update

    def paused_update(progress, current_phase, completed, total):
        update(progress, current_phase, completed, total)
        if current_phase == phase and completed > 0 and not release.is_set():
            loop.call_soon_threadsafe(started.set)
            if not release.wait(10):
                raise TimeoutError("synthetic restore did not resume")

    monkeypatch.setattr(api._BackupProgress, "update", paused_update)
    restore = asyncio.create_task(
        owner.post(
            BACKUP_RESTORE_URL,
            data=backup_upload(
                backup,
                replace=True,
                metadata_extra={"progress_id": progress_id, "backup_size": len(backup)},
            ),
        )
    )
    endpoint = f"{BACKUP_RESTORE_URL}/progress"
    try:
        await asyncio.wait_for(started.wait(), 10)
        response = await owner.post(endpoint, json={"progress_id": progress_id})
        assert response.status == 200
        assert response.headers["Cache-Control"] == "no-store"
        detail = await response.json()
        assert detail["phase"] == phase
        assert 0 < detail["completed"] <= detail["total"]
        assert (
            await other.post(endpoint, json={"progress_id": progress_id})
        ).status == 404
        assert (await owner.post(endpoint, json={"progress_id": "bad"})).status == 400
        release.set()
        response = await restore
        assert response.status == 200
        assert (
            await owner.post(endpoint, json={"progress_id": progress_id})
        ).status == (404)
    finally:
        release.set()


async def test_restore_progress_rejects_mismatched_size_without_replacement(
    entry, hass_client, vault_path
):
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    original = (vault_path / "vault.db").read_bytes()
    progress_id = "e" * 32
    response = await owner.post(
        BACKUP_RESTORE_URL,
        data=backup_upload(
            original,
            replace=True,
            metadata_extra={
                "progress_id": progress_id,
                "backup_size": len(original) + 1,
            },
        ),
    )
    assert response.status == 400
    assert (await response.json())["error"] == "invalid_request"
    assert (vault_path / "vault.db").read_bytes() == original
    progress = await owner.post(
        f"{BACKUP_RESTORE_URL}/progress", json={"progress_id": progress_id}
    )
    assert progress.status == 404
    assert not list(vault_path.parent.glob(".trackatlas-upload-*"))


async def test_restore_upload_progress_counts_received_bytes(
    entry, hass_client, monkeypatch, connection_policy
):
    staged_backup = import_module("custom_components.trackatlas.staged_backup")
    owner = await hass_client()
    connection_policy("secure")
    assert (await initialize(owner)).status == 200
    assert (await owner.post(URL, json=unlock_body())).status == 200
    export = await owner.post(BACKUP_EXPORT_URL, json={"passphrase": PASSPHRASE})
    backup = await export.read()
    progress_id = "f" * 32
    started = asyncio.Event()
    release = Event()
    loop = asyncio.get_running_loop()
    write = staged_backup.EncryptedBackupStage.write
    writes = 0

    def paused_write(stage, chunk):
        nonlocal writes
        writes += 1
        if writes == 2:
            loop.call_soon_threadsafe(started.set)
            if not release.wait(10):
                raise TimeoutError("synthetic upload did not resume")
        return write(stage, chunk)

    monkeypatch.setattr(staged_backup.EncryptedBackupStage, "write", paused_write)
    restore = asyncio.create_task(
        owner.post(
            BACKUP_RESTORE_URL,
            data=backup_upload(
                backup,
                replace=True,
                metadata_extra={"progress_id": progress_id, "backup_size": len(backup)},
            ),
        )
    )
    endpoint = f"{BACKUP_RESTORE_URL}/progress"
    try:
        await asyncio.wait_for(started.wait(), 10)
        response = await owner.post(endpoint, json={"progress_id": progress_id})
        assert response.status == 200
        progress = await response.json()
        assert progress["phase"] == "restore_uploading"
        assert 0 < progress["completed"] < progress["total"] == len(backup)
        connection_policy("other_http")
        response = await owner.post(endpoint, json={"progress_id": progress_id})
        assert response.status == 400
        assert await response.json() == {"error": "secure_transport"}
        connection_policy("secure")
        release.set()
        assert (await restore).status == 200
    finally:
        release.set()


async def test_restore_progress_supports_explicit_local_http_setup(
    entry, hass_client, hass_read_only_access_token, monkeypatch, connection_policy
):
    api = import_module("custom_components.trackatlas.vault_api")
    source = await hass_client()
    destination = await hass_client(hass_read_only_access_token)
    connection_policy("secure")
    assert (await initialize(source)).status == 200
    assert (await source.post(URL, json=unlock_body())).status == 200
    export = await source.post(BACKUP_EXPORT_URL, json={"passphrase": PASSPHRASE})
    backup = await export.read()
    progress_id = "a" * 32
    started = asyncio.Event()
    release = Event()
    loop = asyncio.get_running_loop()
    update = api._BackupProgress.update

    def paused_update(progress, phase, completed, total):
        update(progress, phase, completed, total)
        if phase == "restore_checking" and completed == 1 and not release.is_set():
            loop.call_soon_threadsafe(started.set)
            if not release.wait(10):
                raise TimeoutError("synthetic restore did not resume")

    monkeypatch.setattr(api._BackupProgress, "update", paused_update)
    connection_policy("local_http")
    restore = asyncio.create_task(
        destination.post(
            BACKUP_RESTORE_URL,
            data=backup_upload(
                backup,
                local_http=True,
                metadata_extra={"progress_id": progress_id, "backup_size": len(backup)},
            ),
        )
    )
    endpoint = f"{BACKUP_RESTORE_URL}/progress"
    try:
        await asyncio.wait_for(started.wait(), 10)
        response = await destination.post(endpoint, json={"progress_id": progress_id})
        assert response.status == 200
        assert (await response.json())["phase"] == "restore_checking"
        assert (
            await source.post(endpoint, json={"progress_id": progress_id})
        ).status == 404
        release.set()
        assert (await restore).status == 200
    finally:
        release.set()


@pytest.mark.skipif(
    os.environ.get("TRACKATLAS_LARGE_BACKUP_TEST") != "1",
    reason="Large synthetic backup test is explicitly enabled",
)
async def test_large_portable_backup_through_http(
    hass,
    entry,
    hass_client,
    hass_admin_user,
    hass_read_only_access_token,
    hass_read_only_user,
    tmp_path,
    monkeypatch,
):
    source = await hass_client()
    destination = await hass_client(hass_read_only_access_token)
    assert (await initialize(source)).status == 200
    assert (await source.post(URL, json=unlock_body())).status == 200
    vault = await entry.runtime_data.async_vault(hass_admin_user.id)
    storage = import_module("custom_components.trackatlas.storage")
    chunk_size = 1024 * 1024
    count = int(os.environ.get("TRACKATLAS_LARGE_BACKUP_MIB", "320"))

    def populate():
        with closing(
            storage.open_vault(vault.directory, hass_admin_user.id, PASSPHRASE)
        ) as db:
            with db:
                for index in range(count):
                    activity_id = f"synthetic-{index}"
                    content = bytes([index % 256]) * chunk_size + index.to_bytes(
                        2, "big"
                    )
                    db.execute(
                        "INSERT INTO activity (id, name) VALUES (?, ?)",
                        (activity_id, activity_id),
                    )
                    db.execute(
                        "INSERT INTO activity_source VALUES (?, ?, ?, ?, ?)",
                        (
                            activity_id,
                            "gpx",
                            "synthetic.gpx",
                            content,
                            sha256(content).digest(),
                        ),
                    )

    await hass.async_add_executor_job(populate)
    export = await source.post(
        BACKUP_EXPORT_URL,
        json={"passphrase": PASSPHRASE, "progress_id": "c" * 32},
    )
    assert export.status == 200
    backup_path = tmp_path / "synthetic-encrypted-backup.db"
    with backup_path.open("wb") as file:
        async for chunk in export.content.iter_chunked(1024 * 1024):
            file.write(chunk)
    assert backup_path.stat().st_size > count * chunk_size
    api = import_module("custom_components.trackatlas.vault_api")
    update = api._BackupProgress.update
    reported = []

    def capture_progress(progress, phase, completed, total):
        update(progress, phase, completed, total)
        if phase in ("restore_checking", "restore_copying", "restore_preparing"):
            reported.append((phase, completed, total))

    monkeypatch.setattr(api._BackupProgress, "update", capture_progress)
    with backup_path.open("rb") as file:
        response = await destination.post(
            BACKUP_RESTORE_URL,
            data=backup_upload(
                file,
                metadata_extra={
                    "progress_id": "d" * 32,
                    "backup_size": backup_path.stat().st_size,
                },
            ),
        )
    assert response.status == 200
    assert (await response.json())["state"] == "locked"
    copy_updates = [
        (completed, total)
        for phase, completed, total in reported
        if phase == "restore_copying" and total > 0
    ]
    assert any(0 < completed < total for completed, total in copy_updates)
    assert copy_updates[-1][0] == copy_updates[-1][1]
    assert [
        completed for phase, completed, _ in reported if phase == "restore_preparing"
    ] == list(range(8))
    assert (await destination.post(URL, json=unlock_body())).status == 200
    restored = await entry.runtime_data.async_vault(hass_read_only_user.id)

    def verify():
        with closing(
            storage.open_vault(restored.directory, hass_read_only_user.id, PASSPHRASE)
        ) as db:
            return db.execute(
                "SELECT count(*), sum(length(content)) FROM activity_source"
            ).fetchone()

    assert await hass.async_add_executor_job(verify) == (
        count,
        count * (chunk_size + 2),
    )


async def test_portable_backup_restores_to_another_user_and_requires_confirmation(
    entry,
    hass_client,
    hass_client_no_auth,
    hass_read_only_access_token,
    hass_read_only_user,
    hass_admin_user,
    alternate_admin,
):
    owner = await hass_client()
    destination = await hass_client(hass_read_only_access_token)
    anonymous = await hass_client_no_auth()
    assert (await initialize(owner)).status == 200
    assert (await owner.post(URL, json=unlock_body())).status == 200
    source = (Path(__file__).parent / "fixtures" / "synthetic.gpx").read_bytes()
    response = await owner.post(
        "/api/trackatlas/import",
        data=source,
        headers={
            "Content-Type": "application/octet-stream",
            "X-TrackAtlas-Filename": "synthetic.gpx",
        },
    )
    assert response.status == 201
    files = await (await owner.get("/api/trackatlas/files")).json()
    activity_id = files["files"][0]["id"]
    selection = {"id": activity_id}
    response = await owner.post("/api/trackatlas/metadata", json=selection)
    assert response.status == 200
    metadata = await response.json()
    response = await owner.put(
        "/api/trackatlas/metadata",
        json=selection
        | metadata
        | {
            "name": "Synthetic restored activity",
            "notes": "Synthetic restored notes",
            "favorite": True,
            "rating": 4,
        },
    )
    assert response.status == 200
    response = await owner.post("/api/trackatlas/metadata", json=selection)
    assert response.status == 200
    saved_metadata = await response.json()
    assert saved_metadata["name"] == "Synthetic restored activity"
    assert saved_metadata["notes"] == "Synthetic restored notes"
    assert saved_metadata["favorite"] is True
    assert saved_metadata["rating"] == 4
    response = await owner.post(BACKUP_EXPORT_URL, json={"passphrase": PASSPHRASE})
    backup = await response.read()
    response = await anonymous.post(BACKUP_RESTORE_URL, data=backup_upload(backup))
    assert response.status == 401
    response = await destination.post(BACKUP_RESTORE_URL, data=backup_upload(backup))
    assert response.status == 200
    assert (await response.json())["state"] == "locked"
    response = await destination.post("/api/trackatlas/metadata", json=selection)
    assert response.status == 409
    assert (await destination.post(URL, json=unlock_body())).status == 200
    destination_vault = await entry.runtime_data.async_vault(hass_read_only_user.id)
    assert destination_vault.owner == hass_read_only_user.id
    response = await destination.get("/api/trackatlas/files")
    assert response.status == 200
    restored_file = (await response.json())["files"][0]
    assert restored_file["filename"] == "synthetic.gpx"
    response = await destination.post(
        "/api/trackatlas/export", json={"id": restored_file["id"]}
    )
    assert response.status == 200
    assert await response.read() == source
    response = await destination.post("/api/trackatlas/metadata", json=selection)
    assert response.status == 200
    assert await response.json() == saved_metadata
    assert (await initialize(alternate_admin)).status == 200
    assert (await alternate_admin.post(URL, json=unlock_body())).status == 200
    assert (
        await alternate_admin.post("/api/trackatlas/metadata", json=selection)
    ).status == 404
    anonymous_response = await anonymous.post(
        "/api/trackatlas/metadata", json=selection
    )
    assert anonymous_response.status == 401
    response = await destination.put(
        "/api/trackatlas/metadata",
        json=selection | saved_metadata | {"notes": "Synthetic destination-only notes"},
    )
    assert response.status == 200
    response = await destination.post(
        URL, json={"action": "set_osm_consent", "allow_osm": True}
    )
    assert response.status == 200
    assert (await response.json())["osm_allowed"] is True
    response = await destination.post(BACKUP_RESTORE_URL, data=backup_upload(backup))
    assert response.status == 409
    response = await destination.post(
        BACKUP_RESTORE_URL, data=backup_upload(backup, replace=True)
    )
    assert response.status == 200
    result = await response.json()
    assert result["state"] == "locked"
    assert result["osm_allowed"] is False
    assert (await destination.post(URL, json=unlock_body())).status == 200
    response = await destination.post("/api/trackatlas/metadata", json=selection)
    assert response.status == 200
    assert await response.json() == saved_metadata
    archives = list(destination_vault.directory.parent.glob(".trackatlas-recovery-*"))
    assert len(archives) == 1
    assert (
        b"TRACKATLAS_SYNTHETIC_GPX_TRACK" not in (archives[0] / "vault.db").read_bytes()
    )
    assert backup


async def test_portable_restore_local_http_requires_explicit_setup_consent(
    entry, hass_client, hass_read_only_access_token, connection_policy
):
    source = await hass_client()
    destination = await hass_client(hass_read_only_access_token)
    connection_policy("secure")
    assert (await initialize(source)).status == 200
    assert (await source.post(URL, json=unlock_body())).status == 200
    response = await source.post(BACKUP_EXPORT_URL, json={"passphrase": PASSPHRASE})
    backup = await response.read()
    connection_policy("local_http")
    response = await destination.post(BACKUP_RESTORE_URL, data=backup_upload(backup))
    assert response.status == 400
    assert (await response.json())["error"] == "secure_transport"
    response = await destination.post(
        BACKUP_RESTORE_URL, data=backup_upload(backup, local_http=True)
    )
    assert response.status == 200
    assert (await response.json())["local_http_enabled"] is True
    assert (await destination.post(URL, json=unlock_body())).status == 200


async def test_portable_restore_rejects_wrong_password_and_plaintext(
    entry, hass_client, vault_path
):
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    assert (await owner.post(URL, json=unlock_body())).status == 200
    response = await owner.post(BACKUP_EXPORT_URL, json={"passphrase": PASSPHRASE})
    backup = await response.read()
    original = (vault_path / "vault.db").read_bytes()
    response = await owner.post(
        BACKUP_RESTORE_URL,
        data=backup_upload(
            backup, passphrase="wrong synthetic passphrase", replace=True
        ),
    )
    assert response.status == 400
    assert (await response.json())["error"] == "restore_invalid"
    assert (vault_path / "vault.db").read_bytes() == original
    assert list(vault_path.parent.glob(".trackatlas-upload-*")) == []


@pytest.mark.parametrize("damage", ["corrupt", "truncated"])
async def test_damaged_backup_restore_preserves_existing_activity(
    entry, hass_client, vault_path, damage
):
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    assert (await owner.post(URL, json=unlock_body())).status == 200
    source = (Path(__file__).parent / "fixtures" / "synthetic.gpx").read_bytes()
    response = await owner.post(
        "/api/trackatlas/import",
        data=source,
        headers={
            "Content-Type": "application/octet-stream",
            "X-TrackAtlas-Filename": "synthetic.gpx",
        },
    )
    assert response.status == 201
    files = await (await owner.get("/api/trackatlas/files")).json()
    activity_id = files["files"][0]["id"]
    response = await owner.post(BACKUP_EXPORT_URL, json={"passphrase": PASSPHRASE})
    assert response.status == 200
    backup = bytearray(await response.read())
    if damage == "corrupt":
        backup[-100] ^= 0x55
    else:
        del backup[-1:]
    original = (vault_path / "vault.db").read_bytes()

    response = await owner.post(
        BACKUP_RESTORE_URL, data=backup_upload(bytes(backup), replace=True)
    )
    assert response.status == 400
    assert (await response.json())["error"] == "restore_invalid"
    assert (vault_path / "vault.db").read_bytes() == original
    assert not list(vault_path.parent.glob(".trackatlas-upload-*"))
    assert not list(vault_path.parent.glob(".trackatlas-restore-*"))
    assert not list(vault_path.parent.glob(".trackatlas-recovery-*"))
    response = await owner.post("/api/trackatlas/export", json={"id": activity_id})
    assert response.status == 200
    assert await response.read() == source


@pytest.mark.parametrize("version", [1, 12, 13])
async def test_portable_restore_checks_backup_schema_before_publication(
    entry, hass_client, hass_admin_user, vault_path, tmp_path, version
):
    source = tmp_path / "legacy.db"
    with closing(sqlcipher.connect(source)) as database, database:
        database.set_key(PASSPHRASE)
        database.execute("CREATE TABLE vault (owner TEXT NOT NULL)")
        database.execute("INSERT INTO vault VALUES ('oldsyntheticowner')")
        database.execute(f"PRAGMA user_version = {version}")
    backup = source.read_bytes()
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    before = (vault_path / "vault.db").read_bytes()
    response = await owner.post(
        BACKUP_RESTORE_URL, data=backup_upload(backup, replace=True)
    )
    if version >= 12:
        assert response.status == 400
        assert (vault_path / "vault.db").read_bytes() == before
        assert not list(vault_path.parent.glob(".trackatlas-recovery-*"))
    else:
        assert response.status == 200
        assert (await response.json())["state"] == "locked"
        assert (await owner.post(URL, json=unlock_body())).status == 200
        vault = await entry.runtime_data.async_vault(hass_admin_user.id)
        with closing(
            import_module("custom_components.trackatlas.storage").open_vault(
                vault.directory, hass_admin_user.id, PASSPHRASE
            )
        ) as database:
            assert database.execute("PRAGMA user_version").fetchone() == (13,)
    assert source.read_bytes() == backup


async def test_portable_restore_plaintext_never_creates_disk_staging(
    entry, hass_client, vault_path
):
    owner = await hass_client()
    plaintext = b"synthetic untrusted private content"
    response = await owner.post(BACKUP_RESTORE_URL, data=backup_upload(plaintext))
    assert response.status == 400
    assert (await response.json())["error"] == "restore_invalid"
    assert not vault_path.exists()
    assert not list(vault_path.parent.glob(".trackatlas-upload-*"))
    assert not list(vault_path.parent.glob(".trackatlas-restore-*"))


async def test_portable_restore_reports_unavailable_backend(
    entry, hass_client, vault_path, monkeypatch
):
    staged_backup = import_module("custom_components.trackatlas.staged_backup")
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    content = (vault_path / "vault.db").read_bytes()

    def unavailable(*args):
        raise OSError("synthetic missing SQLCipher interface")

    monkeypatch.setattr(staged_backup.ctypes, "CDLL", unavailable)
    response = await owner.post(
        BACKUP_RESTORE_URL, data=backup_upload(content, replace=True)
    )
    assert response.status == 503
    assert (await response.json())["error"] == "restore_unavailable"
    assert (vault_path / "vault.db").read_bytes() == content


async def test_restore_upload_timeout_does_not_replace_vault(
    entry, hass_client, vault_path, monkeypatch
):
    api = import_module("custom_components.trackatlas.vault_api")
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    content = (vault_path / "vault.db").read_bytes()
    real_timeout = asyncio.timeout
    real_read = api.BodyPartReader.read_chunk

    def short_upload_timeout(seconds):
        return real_timeout(0.001 if seconds == 60 else seconds)

    async def slow_backup_read(part, *args, **kwargs):
        if part.name == "backup":
            await asyncio.sleep(0.05)
        return await real_read(part, *args, **kwargs)

    monkeypatch.setattr(api.asyncio, "timeout", short_upload_timeout)
    monkeypatch.setattr(api.BodyPartReader, "read_chunk", slow_backup_read)
    response = await owner.post(
        BACKUP_RESTORE_URL, data=backup_upload(content, replace=True)
    )
    assert response.status == 400
    assert (await response.json())["error"] == "import_interrupted"
    assert (vault_path / "vault.db").read_bytes() == content
    assert not list(vault_path.parent.glob(".trackatlas-recovery-*"))


async def test_restore_publication_timeout_reports_uncertain_and_keeps_old_vault(
    entry, hass_client, vault_path, monkeypatch
):
    vault_module = import_module("custom_components.trackatlas.vault")
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    original = (vault_path / "vault.db").read_bytes()
    publish = vault_module.publish_restore_candidate

    def publish_then_fail(*args, **kwargs):
        publish(*args, **kwargs)
        raise TimeoutError("synthetic post-publication error")

    monkeypatch.setattr(vault_module, "publish_restore_candidate", publish_then_fail)
    response = await owner.post(
        BACKUP_RESTORE_URL, data=backup_upload(original, replace=True)
    )
    assert response.status == 503
    assert (await response.json())["error"] == "restore_uncertain"
    archives = list(vault_path.parent.glob(".trackatlas-recovery-*"))
    assert len(archives) == 1
    assert (archives[0] / "vault.db").read_bytes() == original


async def test_restore_rejects_extra_parts(entry, hass_client, vault_path):
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    original = (vault_path / "vault.db").read_bytes()
    extra = backup_upload(original, replace=True)
    extra.add_field("unexpected", "value")
    response = await owner.post(BACKUP_RESTORE_URL, data=extra)
    assert response.status == 400
    assert (await response.json())["error"] == "invalid_request"
    assert (vault_path / "vault.db").read_bytes() == original
    assert not list(vault_path.parent.glob(".trackatlas-recovery-*"))


@pytest.mark.parametrize("operation", ["write", "copy_validated"])
async def test_restore_storage_failure_preserves_existing_vault(
    entry, hass_client, vault_path, monkeypatch, operation
):
    staged_backup = import_module("custom_components.trackatlas.staged_backup")
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    original = (vault_path / "vault.db").read_bytes()

    def disk_full(*args):
        raise OSError(errno.ENOSPC, "synthetic disk full")

    monkeypatch.setattr(staged_backup.EncryptedBackupStage, operation, disk_full)
    response = await owner.post(
        BACKUP_RESTORE_URL, data=backup_upload(original, replace=True)
    )
    assert response.status == 503
    assert (await response.json())["error"] == "restore_failed"
    assert (vault_path / "vault.db").read_bytes() == original
    assert not list(vault_path.parent.glob(".trackatlas-upload-*"))
    assert not list(vault_path.parent.glob(".trackatlas-restore-*"))
    assert not list(vault_path.parent.glob(".trackatlas-recovery-*"))


async def test_restore_stage_cleanup_failure_removes_candidate(
    entry, hass_client, vault_path, monkeypatch
):
    staged_backup = import_module("custom_components.trackatlas.staged_backup")
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    original = (vault_path / "vault.db").read_bytes()
    close = staged_backup.EncryptedBackupStage.close

    def fail_after_cleanup(stage):
        close(stage)
        raise OSError("synthetic cleanup failure")

    monkeypatch.setattr(staged_backup.EncryptedBackupStage, "close", fail_after_cleanup)
    response = await owner.post(
        BACKUP_RESTORE_URL, data=backup_upload(original, replace=True)
    )
    assert response.status == 503
    assert (await response.json())["error"] == "restore_failed"
    assert (vault_path / "vault.db").read_bytes() == original
    assert not list(vault_path.parent.glob(".trackatlas-restore-*"))
    assert not list(vault_path.parent.glob(".trackatlas-recovery-*"))


async def test_restore_sqlcipher_disk_full_is_not_reported_as_invalid_backup(
    entry, hass_client, vault_path, monkeypatch
):
    staged_backup = import_module("custom_components.trackatlas.staged_backup")
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    original = (vault_path / "vault.db").read_bytes()

    def disk_full(*args):
        error = sqlcipher.OperationalError("synthetic disk full")
        error.sqlite_errorcode = sqlite3.SQLITE_FULL
        raise error

    monkeypatch.setattr(staged_backup.EncryptedBackupStage, "copy_validated", disk_full)
    response = await owner.post(
        BACKUP_RESTORE_URL, data=backup_upload(original, replace=True)
    )
    assert response.status == 503
    assert (await response.json())["error"] == "restore_failed"
    assert (vault_path / "vault.db").read_bytes() == original
    assert not list(vault_path.parent.glob(".trackatlas-restore-*"))


async def test_cancelled_publication_finishes_and_requires_recovery(
    entry, hass_client, hass_admin_user, vault_path, monkeypatch
):
    vault_module = import_module("custom_components.trackatlas.vault")
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    original = (vault_path / "vault.db").read_bytes()
    vault = await entry.runtime_data.async_vault(hass_admin_user.id)
    publish = vault_module.publish_restore_candidate
    started = asyncio.Event()
    release = Event()
    loop = asyncio.get_running_loop()

    def paused_publish(*args, **kwargs):
        loop.call_soon_threadsafe(started.set)
        if not release.wait(10):
            raise TimeoutError("synthetic publication did not resume")
        publish(*args, **kwargs)

    async def read(stage):
        await entry.runtime_data.hass.async_add_executor_job(stage.write, original)

    monkeypatch.setattr(vault_module, "publish_restore_candidate", paused_publish)
    restore = asyncio.create_task(
        vault.async_restore_backup(
            hass_admin_user.id,
            PASSPHRASE,
            vault_module.Transport.SECURE,
            read,
            replace=True,
        )
    )
    try:
        await asyncio.wait_for(started.wait(), 10)
        restore.cancel()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await restore
    finally:
        release.set()
    assert not vault.available
    archives = list(vault_path.parent.glob(".trackatlas-recovery-*"))
    assert len(archives) == 1
    assert (archives[0] / "vault.db").read_bytes() == original


async def test_cancelled_restore_finishes_preparation_without_replacement(
    entry, hass_client, hass_admin_user, vault_path, monkeypatch
):
    vault_module = import_module("custom_components.trackatlas.vault")
    staged_backup = import_module("custom_components.trackatlas.staged_backup")
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    assert (await owner.post(URL, json=unlock_body())).status == 200
    response = await owner.post(BACKUP_EXPORT_URL, json={"passphrase": PASSPHRASE})
    content = await response.read()
    original = (vault_path / "vault.db").read_bytes()
    vault = await entry.runtime_data.async_vault(hass_admin_user.id)
    verify = staged_backup.EncryptedBackupStage.copy_validated
    started = asyncio.Event()
    release = Event()
    loop = asyncio.get_running_loop()

    def paused_verify(*args):
        loop.call_soon_threadsafe(started.set)
        if not release.wait(10):
            raise TimeoutError("synthetic validation did not resume")
        verify(*args)

    async def read(stage):
        await entry.runtime_data.hass.async_add_executor_job(stage.write, content)

    monkeypatch.setattr(
        staged_backup.EncryptedBackupStage, "copy_validated", paused_verify
    )
    restore = asyncio.create_task(
        vault.async_restore_backup(
            hass_admin_user.id,
            PASSPHRASE,
            vault_module.Transport.SECURE,
            read,
            replace=True,
        )
    )
    try:
        await asyncio.wait_for(started.wait(), 10)
        restore.cancel()
        lock = asyncio.create_task(
            vault.async_lock(hass_admin_user.id, vault_module.Transport.SECURE)
        )
        await asyncio.sleep(0)
        assert not lock.done()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await restore
        await lock
    finally:
        release.set()
    assert (vault_path / "vault.db").read_bytes() == original
    assert not list(vault_path.parent.glob(".trackatlas-upload-*"))
    assert not list(vault_path.parent.glob(".trackatlas-restore-*"))
    await get_state(owner, "locked")


async def test_vault_reload_recovers_interrupted_restore(
    entry, hass_client, vault_path
):
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    original = (vault_path / "vault.db").read_bytes()
    previous = vault_path.parent / f".{vault_path.name}.restore-previous"
    vault_path.rename(previous)
    await entry.runtime_data.async_shutdown()
    vault_module = import_module("custom_components.trackatlas.vault")
    runtime = vault_module.VaultRuntime(entry.runtime_data.hass, entry)
    await runtime.async_load()
    entry.runtime_data = runtime
    await get_state(owner, "locked")
    assert (vault_path / "vault.db").read_bytes() == original
    assert not previous.exists()


async def test_change_passphrase_preserves_encrypted_data_and_old_backup(
    hass,
    entry,
    hass_client,
    hass_client_no_auth,
    hass_admin_user,
    vault_path,
    caplog,
    tmp_path,
):
    owner = await hass_client()
    anonymous = await hass_client_no_auth()
    new_passphrase = "synthetic new café passphrase ' value"
    change = {
        "action": "change_passphrase",
        "current": PASSPHRASE,
        "new": new_passphrase,
        "confirm": new_passphrase,
    }
    assert (await anonymous.post(URL, json=change)).status == 401
    assert (await initialize(owner)).status == 200
    assert (await owner.post(URL, json=change)).status == 409
    assert (await owner.post(URL, json=unlock_body())).status == 200
    styles_url = "/api/trackatlas/poster-styles"
    style = {
        "action": "save",
        "name": MARKER,
        "settings": {"duration": True},
        "overwrite": False,
    }
    assert (await owner.post(styles_url, json=style)).status == 200
    assert (await owner.post(URL, json={"action": "lock"})).status == 200
    backup = tmp_path / "old-backup"
    backup.mkdir()
    for file in vault_path.iterdir():
        if file.is_file():
            (backup / file.name).write_bytes(file.read_bytes())
    assert (await owner.post(URL, json=unlock_body())).status == 200
    assert (await owner.post(URL, json=change | {"confirm": "different"})).status == 400
    assert (
        await owner.post(URL, json=change | {"new": "short", "confirm": "short"})
    ).status == 400
    assert (
        await owner.post(URL, json=change | {"current": "wrong synthetic value"})
    ).status == 403
    assert (await owner.post(URL, json=change)).status == 429
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert (await owner.post(URL, json=unlock_body())).status == 200
    assert (await owner.post(URL, json=change)).status == 200
    await get_state(owner, "unlocked")
    response = await owner.post(styles_url, json={"action": "list"})
    assert (await response.json())["result"] == [
        {"name": MARKER, "settings": {"duration": True}}
    ]
    assert (await owner.post(URL, json={"action": "lock"})).status == 200
    assert (await owner.post(URL, json=unlock_body())).status == 403
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert (await owner.post(URL, json=unlock_body(new_passphrase))).status == 200
    response = await owner.post(styles_url, json={"action": "list"})
    assert (await response.json())["result"][0]["name"] == MARKER
    assert (await owner.post(URL, json={"action": "lock"})).status == 200
    storage = import_module("custom_components.trackatlas.storage")
    with closing(storage.open_vault(backup, hass_admin_user.id, PASSPHRASE)):
        pass
    for artifact in vault_path.iterdir():
        assert MARKER.encode() not in artifact.read_bytes()
        assert PASSPHRASE.encode() not in artifact.read_bytes()
        assert new_passphrase.encode() not in artifact.read_bytes()
    assert PASSPHRASE not in caplog.text and new_passphrase not in caplog.text
    assert not entry.data and not entry.options


async def test_failed_passphrase_change_locks_vault(entry, hass_client, monkeypatch):
    vault_module = import_module("custom_components.trackatlas.vault")

    def fail_change(*args):
        raise sqlcipher.DatabaseError("synthetic failure")

    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    assert (await owner.post(URL, json=unlock_body())).status == 200
    monkeypatch.setattr(vault_module, "change_vault_passphrase", fail_change)
    response = await owner.post(
        URL,
        json={
            "action": "change_passphrase",
            "current": PASSPHRASE,
            "new": "synthetic new passphrase",
            "confirm": "synthetic new passphrase",
        },
    )
    assert response.status == 503
    assert (await response.json())["error"] == "passphrase_change_uncertain"
    await get_state(owner, "locked")
    assert (await owner.post(URL, json=unlock_body())).status == 200


async def test_passphrase_change_can_succeed_before_verification_error(
    entry, hass_client, monkeypatch
):
    vault_module = import_module("custom_components.trackatlas.vault")
    original_change = vault_module.change_vault_passphrase

    def fail_after_change(*args):
        original_change(*args)
        raise sqlcipher.DatabaseError("synthetic verification failure")

    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    assert (await owner.post(URL, json=unlock_body())).status == 200
    monkeypatch.setattr(vault_module, "change_vault_passphrase", fail_after_change)
    new_passphrase = "synthetic replacement passphrase"
    response = await owner.post(
        URL,
        json={
            "action": "change_passphrase",
            "current": PASSPHRASE,
            "new": new_passphrase,
            "confirm": new_passphrase,
        },
    )
    assert response.status == 503
    assert (await response.json())["error"] == "passphrase_change_uncertain"
    await get_state(owner, "locked")
    assert (await owner.post(URL, json=unlock_body(new_passphrase))).status == 200


async def test_passphrase_change_respects_user_and_transport(
    entry, hass_client, alternate_admin, connection_policy
):
    owner = await hass_client()
    connection_policy("secure")
    assert (await initialize(owner)).status == 200
    assert (await owner.post(URL, json=unlock_body())).status == 200
    change = {
        "action": "change_passphrase",
        "current": PASSPHRASE,
        "new": "synthetic replacement passphrase",
        "confirm": "synthetic replacement passphrase",
    }
    assert (await alternate_admin.post(URL, json=change)).status == 409
    connection_policy("other_http")
    response = await owner.post(URL, json=change)
    assert response.status == 400
    assert (await response.json())["error"] == "secure_transport"
    connection_policy("local_http")
    assert (await owner.post(URL, json=change)).status == 400
    connection_policy("secure")
    assert (await owner.post(URL, json={"action": "lock"})).status == 200
    assert (await owner.post(URL, json=unlock_body())).status == 200


async def test_cancelled_passphrase_change_finishes_before_vault_is_closed(
    hass, entry, hass_client, hass_admin_user, monkeypatch
):
    vault_module = import_module("custom_components.trackatlas.vault")
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    assert (await owner.post(URL, json=unlock_body())).status == 200
    vault = await entry.runtime_data.async_vault(hass_admin_user.id)
    original_change = vault_module.change_vault_passphrase
    started = asyncio.Event()
    release = Event()
    loop = asyncio.get_running_loop()

    def paused_change(*args):
        loop.call_soon_threadsafe(started.set)
        if not release.wait(10):
            raise TimeoutError("synthetic rekey did not resume")
        original_change(*args)

    monkeypatch.setattr(vault_module, "change_vault_passphrase", paused_change)
    change = asyncio.create_task(
        vault.async_change_passphrase(
            hass_admin_user.id,
            PASSPHRASE,
            "synthetic replacement passphrase",
            vault_module.Transport.SECURE,
        )
    )
    try:
        await asyncio.wait_for(started.wait(), 10)
        change.cancel()
        lock = asyncio.create_task(
            vault.async_lock(hass_admin_user.id, vault_module.Transport.SECURE)
        )
        await asyncio.sleep(0)
        assert not lock.done()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await change
        await lock
    finally:
        release.set()
    await get_state(owner, "locked")
    assert (
        await owner.post(URL, json=unlock_body("synthetic replacement passphrase"))
    ).status == 200


async def test_wrong_passphrase_throttles_and_never_replaces_vault(
    hass, entry, hass_client, vault_path
):
    client = await hass_client()
    assert (await initialize(client)).status == 200
    database = vault_path / "vault.db"
    original = database.read_bytes()
    response = await client.post(URL, json=unlock_body("wrong synthetic passphrase"))
    assert response.status == 403
    assert (await response.json())["error"] == "unlock_failed"
    assert (await client.post(URL, json=unlock_body())).status == 429
    await get_state(client, "locked")
    assert database.read_bytes() == original

    assert await hass.config_entries.async_reload(entry.entry_id)
    assert (await client.post(URL, json=unlock_body())).status == 200


@pytest.fixture
async def alternate_admin(hass, hass_client):
    admin_group = await hass.auth.async_get_group(GROUP_ID_ADMIN)
    other_admin = MockUser(groups=[admin_group]).add_to_hass(hass)
    refresh = await hass.auth.async_create_refresh_token(
        other_admin, "http://localhost/"
    )
    return await hass_client(hass.auth.async_create_access_token(refresh))


async def test_simultaneous_setup_for_one_user_creates_only_one_vault(
    entry, hass_client
):
    first = await hass_client()
    second = await hass_client()
    results = await asyncio.gather(initialize(first), initialize(second))
    assert sorted(result.status for result in results) == [200, 409]
    await get_state(first, "locked")
    assert not entry.data and not entry.options


async def test_accounts_have_isolated_vaults(
    hass,
    entry,
    hass_client,
    hass_client_no_auth,
    hass_read_only_access_token,
    alternate_admin,
    hass_admin_user,
):
    owner = await hass_client()
    regular = await hass_client(hass_read_only_access_token)
    anonymous = await hass_client_no_auth()
    other_passphrase = "different synthetic passphrase"

    assert (await initialize(anonymous)).status == 401
    results = await asyncio.gather(
        initialize(owner),
        initialize(regular, passphrase=other_passphrase, confirm=other_passphrase),
    )
    assert [result.status for result in results] == [200, 200]
    await get_state(alternate_admin, "uninitialized")
    assert (await alternate_admin.post(URL, json=unlock_body())).status == 409
    assert (await regular.post(URL, json=unlock_body())).status == 403
    assert (await owner.post(URL, json=unlock_body())).status == 200
    await get_state(regular, "locked")

    assert (
        await regular.post(URL, json={"action": "lock", "user_id": hass_admin_user.id})
    ).status == 400
    assert (await regular.post(URL, json={"action": "lock"})).status == 200
    await get_state(owner, "unlocked")
    assert (
        await owner.post(URL, json={"action": "set_idle", "minutes": 1440})
    ).status == 200

    assert await hass.config_entries.async_reload(entry.entry_id)
    await get_state(owner, "locked")
    await get_state(regular, "locked")
    assert (await (await owner.get(URL)).json())["idle_minutes"] == 1440
    assert (await (await regular.get(URL)).json())["idle_minutes"] == 15
    assert (await regular.post(URL, json=unlock_body(other_passphrase))).status == 200
    await get_state(owner, "locked")


async def test_map_framing_preferences_persist_in_the_owners_vault(
    hass, entry, hass_client
):
    owner = await hass_client()
    await initialize(owner)
    action = {"action": "set_map_framing", "radius_km": 75, "fit": True}
    assert (await owner.post(URL, json=action)).status == 409
    assert (await owner.post(URL, json=unlock_body())).status == 200
    invalid = action | {"radius_km": 0}
    assert (await owner.post(URL, json=invalid)).status == 400
    response = await owner.post(URL, json=action)
    status = await response.json()
    assert status["map_radius_km"] == 75 and status["map_fit"] is True
    quality = {"action": "set_map_quality", "quality": "fast"}
    assert (await owner.post(URL, json=quality | {"quality": "ultra"})).status == 400
    assert (await (await owner.post(URL, json=quality)).json())["map_quality"] == "fast"
    assert await hass.config_entries.async_reload(entry.entry_id)
    status = await (await owner.get(URL)).json()
    assert status["map_radius_km"] == 75 and status["map_fit"] is True
    assert status["state"] == "locked"
    assert status["map_quality"] == "fast"
    assert (await owner.post(URL, json=quality | {"quality": "high"})).status == 409


async def test_heatmap_style_is_validated_and_persists_per_owner(
    hass, entry, hass_client, hass_read_only_access_token
):
    owner = await hass_client()
    regular = await hass_client(hass_read_only_access_token)
    action = {
        "action": "set_heatmap_style",
        "start": "#2563eb",
        "end": None,
        "steps": 6,
    }
    await initialize(owner)
    assert (await owner.post(URL, json=action)).status == 409
    assert (await owner.post(URL, json=unlock_body())).status == 200
    for invalid in ({"steps": -1}, {"steps": 11}, {"steps": True}, {"end": "red"}):
        assert (await owner.post(URL, json=action | invalid)).status == 400
    response = await owner.post(URL, json=action)
    assert response.status == 200
    assert (await response.json())["heatmap_style"] == {
        "start": "#2563EB",
        "end": None,
        "steps": 6,
    }
    assert (
        await owner.post(
            URL,
            json={
                "action": "set_track_highlight",
                "color": "#00897b",
                "thickness": 3,
                "shadow_radius": 0,
            },
        )
    ).status == 400
    assert await hass.config_entries.async_reload(entry.entry_id)
    await initialize(regular)
    other_status = await (await regular.get(URL)).json()
    assert "heatmap_style" not in other_status
    assert "track_highlight" not in other_status
    status = await (await owner.get(URL)).json()
    assert status["heatmap_style"]["steps"] == 6
    assert "track_highlight" not in status


async def test_planner_active_preference_is_validated_and_persists_per_owner(
    hass, entry, hass_client, hass_read_only_access_token
):
    owner = await hass_client()
    regular = await hass_client(hass_read_only_access_token)
    action = {"action": "set_planner_active", "active": True}
    await initialize(owner)
    assert (await (await owner.get(URL)).json())["planner_active"] is False
    assert (await owner.post(URL, json=action)).status == 409
    assert (await owner.post(URL, json=unlock_body())).status == 200
    for invalid in (1, "true", None):
        assert (await owner.post(URL, json=action | {"active": invalid})).status == 400
    assert (await (await owner.post(URL, json=action)).json())["planner_active"] is True
    assert await hass.config_entries.async_reload(entry.entry_id)
    await initialize(regular)
    assert (await (await regular.get(URL)).json())["planner_active"] is False
    assert (await (await owner.get(URL)).json())["planner_active"] is True
    assert (await owner.post(URL, json=unlock_body())).status == 200
    response = await owner.post(URL, json=action | {"active": False})
    assert (await response.json())["planner_active"] is False


async def test_planner_layers_are_validated_and_persist_per_owner(
    hass, entry, hass_client, hass_read_only_access_token
):
    owner = await hass_client()
    regular = await hass_client(hass_read_only_access_token)
    layers = {
        "gates": True,
        "dark": True,
        "condition": False,
        "hillshade": False,
        "terrain": True,
    }
    action = {"action": "set_planner_layers", **layers}
    await initialize(owner)
    assert "planner_layers" not in await (await owner.get(URL)).json()
    assert (await owner.post(URL, json=action)).status == 409
    assert (await owner.post(URL, json=unlock_body())).status == 200
    for invalid in (
        action | {"gates": 1},
        action | {"dark": None},
        action | {"terrain": "false"},
        action | {"coverage": True},
        {key: value for key, value in action.items() if key != "hillshade"},
    ):
        assert (await owner.post(URL, json=invalid)).status == 400
    response = await owner.post(URL, json=action)
    assert response.status == 200
    assert (await response.json())["planner_layers"] == layers
    pavement = {
        "pavement_roads": True,
        "pavement_cycling": False,
        "pavement_gravel": True,
    }
    assert (await owner.post(URL, json=action | {"pavement_roads": True})).status == 400
    response = await owner.post(URL, json=action | pavement)
    assert response.status == 200
    layers.update(pavement)
    assert (await response.json())["planner_layers"] == layers
    response = await owner.post(URL, json=action)
    assert (await response.json())["planner_layers"] == layers
    assert await hass.config_entries.async_reload(entry.entry_id)
    await initialize(regular)
    assert "planner_layers" not in await (await regular.get(URL)).json()
    assert (await (await owner.get(URL)).json())["planner_layers"] == layers
    assert (await owner.post(URL, json=action)).status == 409


async def test_panel_language_is_validated_and_persists_per_owner(
    hass, entry, hass_client, hass_read_only_access_token
):
    owner = await hass_client()
    regular = await hass_client(hass_read_only_access_token)
    preference = {"action": "set_language", "language": "fi"}
    await initialize(owner)
    assert (await (await owner.get(URL)).json())["language"] == "auto"
    assert (await owner.post(URL, json=preference)).status == 409
    assert (await owner.post(URL, json=unlock_body())).status == 200
    for invalid in (
        "nl",
        "et",
        "nb",
        "da",
        "de",
        "fr",
        "es",
        "pl",
        "el",
        "it",
        "",
        True,
        None,
        ["fi"],
    ):
        response = await owner.post(URL, json=preference | {"language": invalid})
        assert response.status == 400
    for language in ("en", "sv"):
        response = await owner.post(URL, json=preference | {"language": language})
        assert (await response.json())["language"] == language
    assert (await (await owner.post(URL, json=preference)).json())["language"] == "fi"
    await initialize(regular)
    assert (await (await regular.get(URL)).json())["language"] == "auto"
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert (await (await owner.get(URL)).json())["language"] == "fi"
    assert (await owner.post(URL, json=preference)).status == 409
    assert (await owner.post(URL, json=unlock_body())).status == 200
    response = await owner.post(URL, json=preference | {"language": "auto"})
    assert (await response.json())["language"] == "auto"
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert (await (await owner.get(URL)).json())["language"] == "auto"


async def test_removed_track_highlight_options_are_cleaned_on_load(hass, entry):
    legacy_style = {
        "color": "#00897B",
        "thickness": 3,
        "shadow_radius": 4,
    }
    hass.config_entries.async_update_entry(
        entry,
        options={
            "track_highlight": legacy_style,
            "vault_users": {
                "legacy-user": {
                    "idle_minutes": 30,
                    "map_radius_km": 75,
                    "track_highlight": legacy_style,
                }
            },
        },
    )

    assert await hass.config_entries.async_reload(entry.entry_id)

    assert "track_highlight" not in entry.options
    assert entry.options["vault_users"]["legacy-user"] == {
        "idle_minutes": 30,
        "map_radius_km": 75,
    }


async def test_top_speed_display_limit_is_validated_and_persists_per_owner(
    hass, entry, hass_client, hass_read_only_access_token
):
    owner = await hass_client()
    regular = await hass_client(hass_read_only_access_token)
    preference = {"action": "set_top_speed_limit", "limit_kmh": 140, "enabled": False}
    await initialize(owner)
    assert (await owner.post(URL, json=preference)).status == 409
    assert (await owner.post(URL, json=unlock_body())).status == 200
    for invalid in (-1, True, 120.5, 2**53):
        response = await owner.post(URL, json=preference | {"limit_kmh": invalid})
        assert response.status == 400
    invalid = await owner.post(URL, json=preference | {"enabled": 1})
    assert invalid.status == 400
    response = await owner.post(URL, json=preference)
    assert response.status == 200
    saved = await response.json()
    assert saved["top_speed_display_limit_kmh"] == 140
    assert saved["top_speed_display_limit_enabled"] is False
    assert await hass.config_entries.async_reload(entry.entry_id)
    status = await (await owner.get(URL)).json()
    assert status["top_speed_display_limit_kmh"] == 140
    assert status["top_speed_display_limit_enabled"] is False
    await initialize(regular)
    assert "top_speed_display_limit_kmh" not in await (await regular.get(URL)).json()


async def test_osm_consent_is_per_owner_and_survives_reload(
    hass, entry, hass_client, hass_read_only_access_token
):
    owner = await hass_client()
    regular = await hass_client(hass_read_only_access_token)
    enable = {"action": "set_osm_consent", "allow_osm": True}
    revoke = {"action": "set_osm_consent", "allow_osm": False}

    assert (await initialize(owner)).status == 200
    assert (await owner.post(URL, json=enable)).status == 409
    await get_state(owner, "locked")
    assert (await (await owner.get(URL)).json())["osm_allowed"] is False
    assert (await owner.post(URL, json=unlock_body())).status == 200
    response = await owner.post(URL, json=enable)
    assert response.status == 200
    assert (await response.json())["osm_allowed"] is True

    assert await hass.config_entries.async_reload(entry.entry_id)
    await get_state(owner, "locked")
    assert (await initialize(regular)).status == 200
    assert (await regular.post(URL, json=unlock_body())).status == 200
    assert (await (await regular.get(URL)).json())["osm_allowed"] is False

    response = await owner.post(URL, json=unlock_body())
    assert response.status == 200
    assert (await response.json())["osm_allowed"] is True
    response = await owner.post(URL, json=revoke)
    assert response.status == 200
    assert (await response.json())["osm_allowed"] is False


async def test_upgrade_preserves_legacy_vault(
    hass, entry, hass_client, hass_admin_user, hass_read_only_access_token
):
    directory = Path(hass.config.path(".storage", "trackatlas_vault"))

    def write_v1_vault():
        directory.mkdir(parents=True)
        (directory / "owner").write_text(hass_admin_user.id, encoding="ascii")
        with closing(sqlcipher.connect(directory / "vault.db")) as db, db:
            db.set_key(PASSPHRASE)
            db.execute("PRAGMA cipher_compatibility = 4")
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE vault (owner TEXT NOT NULL)")
            db.execute("INSERT INTO vault VALUES (?)", (hass_admin_user.id,))
            db.execute("PRAGMA user_version = 1")

    await hass.async_add_executor_job(write_v1_vault)
    hass.config_entries.async_update_entry(
        entry, options={"idle_minutes": 30, "allow_local_http": True}
    )
    assert await hass.config_entries.async_reload(entry.entry_id)
    owner = await hass_client()
    regular = await hass_client(hass_read_only_access_token)
    status = await (await owner.get(URL)).json()
    assert status["state"] == "locked"
    assert status["idle_minutes"] == 30
    assert status["local_http_enabled"] is True
    assert (await owner.post(URL, json=unlock_body())).status == 200

    def check_schema_version():
        with closing(sqlcipher.connect(directory / "vault.db")) as db:
            db.set_key(PASSPHRASE)
            db.execute("PRAGMA cipher_compatibility = 4")
            return db.execute("PRAGMA user_version").fetchone()

    assert await hass.async_add_executor_job(check_schema_version) == (13,)
    await get_state(regular, "uninitialized")
    assert (await initialize(regular)).status == 200
    assert (await (await regular.get(URL)).json())["local_http_enabled"] is False
    assert (directory / "vault.db").is_file()


async def test_deactivated_owner_is_locked_after_reactivation(
    hass, entry, hass_client, hass_admin_user
):
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    assert (await owner.post(URL, json=unlock_body())).status == 200
    await hass.auth.async_update_user(hass_admin_user, is_active=False)
    await hass.async_block_till_done()
    assert (await owner.get(URL)).status in (401, 403)
    await hass.auth.async_update_user(hass_admin_user, is_active=True)
    await hass.async_block_till_done()
    refresh = await hass.auth.async_create_refresh_token(
        hass_admin_user, "http://localhost/"
    )
    reauthenticated = await hass_client(hass.auth.async_create_access_token(refresh))
    await get_state(reauthenticated, "locked")


@pytest.mark.parametrize("minutes", [5, 1440, 10080, 43200])
async def test_idle_deadline_is_independent_of_status_reads(
    hass, entry, hass_client, minutes
):
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    assert (await owner.post(URL, json=unlock_body())).status == 200
    response = await owner.post(URL, json={"action": "set_idle", "minutes": minutes})
    assert response.status == 200
    assert (await response.json())["idle_minutes"] == minutes
    started = dt_util.utcnow()

    async_fire_time_changed(hass, started + timedelta(minutes=minutes - 1))
    await get_state(owner, "unlocked")
    async_fire_time_changed(hass, started + timedelta(minutes=minutes + 1))
    await hass.async_block_till_done()
    await get_state(owner, "locked")


async def test_never_lock_on_inactivity_does_not_skip_reload_lock(
    hass, entry, hass_client
):
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    assert (await owner.post(URL, json=unlock_body())).status == 200
    response = await owner.post(URL, json={"action": "set_idle", "minutes": 0})
    assert response.status == 200
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(days=31))
    await hass.async_block_till_done()
    await get_state(owner, "unlocked")

    assert await hass.config_entries.async_reload(entry.entry_id)
    status = await (await owner.get(URL)).json()
    assert status["state"] == "locked"
    assert status["idle_minutes"] == 0


async def test_remote_plain_http_cannot_submit_vault_credentials(entry, hass_client):
    owner = await hass_client()
    response = await owner.post(
        URL, headers={"Host": "trackatlas.example"}, json=unlock_body()
    )
    assert response.status == 400
    assert (await response.json())["error"] == "secure_transport"
    await get_state(owner, "uninitialized")


async def test_missing_database_does_not_allow_implicit_recreation(
    hass, entry, hass_client, vault_path
):
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    directory = vault_path
    (directory / "vault.db").rename(directory / "saved-vault.db")
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert (await owner.get(URL)).status == 503
    assert (await initialize(owner)).status == 503
    assert not (directory / "vault.db").exists()


@pytest.mark.parametrize(
    "during_import", [False, True], ids=["closed", "during-import"]
)
async def test_core_backup_restores_committed_gpx(
    hass, entry, hass_client, vault_path, monkeypatch, during_import
):
    """Core restore recovers the committed GPX even with a hot journal."""
    client = await hass_client()
    assert (await initialize(client)).status == 200
    assert (await client.post(URL, json=unlock_body())).status == 200
    assert await async_setup_component(hass, "backup", {})
    await hass.async_block_till_done()

    storage = import_module("custom_components.trackatlas.storage")
    source = (Path(__file__).with_name("fixtures") / "synthetic.gpx").read_bytes()
    database = vault_path / "vault.db"
    journal = vault_path / "vault.db-journal"
    backup_password = "synthetic-only Core backup password"

    async def upload(filename, content):
        return await client.post(
            "/api/trackatlas/import",
            data=content,
            headers={
                "Content-Type": "application/octet-stream",
                "X-TrackAtlas-Filename": filename,
            },
        )

    assert (await upload("committed.gpx", source)).status == 201
    committed_bytes = database.read_bytes()
    pending_source = source + b"<!--" + MARKER.encode() * 4096 + b"-->"
    pending = None
    release = Event()
    paused = asyncio.Event()
    loop = asyncio.get_running_loop()
    if during_import:
        vault = import_module("custom_components.trackatlas.vault")
        import_gpx = vault.import_gpx
        insert_metrics = storage._insert_metrics

        def import_with_small_cache(connection, filename, content):
            # Force writes to disk before commit so the archive needs the journal.
            connection.execute("PRAGMA cache_size = 3")
            return import_gpx(connection, filename, content)

        def pause_before_commit(connection, activity_id, metrics):
            insert_metrics(connection, activity_id, metrics)
            loop.call_soon_threadsafe(paused.set)
            assert release.wait(20), "backup did not finish during the paused import"

        monkeypatch.setattr(vault, "import_gpx", import_with_small_cache)
        monkeypatch.setattr(storage, "_insert_metrics", pause_before_commit)
        pending = asyncio.create_task(upload("pending.gpx", pending_source))
    else:
        assert (await client.post(URL, json={"action": "lock"})).status == 200

    try:
        archived_files = {database.name: committed_bytes}
        if pending is not None:
            await asyncio.wait_for(paused.wait(), timeout=10)
            assert not pending.done()
            archived_files = {
                database.name: database.read_bytes(),
                journal.name: journal.read_bytes(),
            }
            assert archived_files[database.name] != committed_bytes
            assert len(archived_files[journal.name]) > 512

        writer = CoreBackupReaderWriter(hass)
        _, task = await writer.async_create_backup(
            agent_ids=[],
            backup_name="TrackAtlas synthetic recovery",
            extra_metadata={},
            include_addons=None,
            include_all_addons=False,
            include_database=False,
            include_folders=None,
            include_homeassistant=True,
            on_progress=lambda _: None,
            password=backup_password,
        )
        backup = await task
        if pending is not None:
            assert not pending.done()
    finally:
        release.set()
        if pending is not None:
            assert (await pending).status == 201

    archive = Path(hass.config.path("tmp_backups", f"{backup.backup.backup_id}.tar"))
    target = Path(hass.config.path("synthetic-restored-config"))

    def check_restored_vault():
        target.mkdir()
        (target / RESTORE_BACKUP_FILE).write_text(
            json.dumps(
                {
                    "path": str(archive),
                    "password": backup_password,
                    "remove_after_restore": False,
                    "restore_database": False,
                    "restore_homeassistant": True,
                }
            ),
            encoding="utf-8",
        )
        assert restore_backup(str(target))
        assert not (target / RESTORE_BACKUP_FILE).exists()
        restored = target / ".storage" / "trackatlas_vaults" / vault_path.name
        owner = storage.read_owner(vault_path)
        assert storage.read_owner(restored) == owner
        for filename, original_bytes in archived_files.items():
            assert (restored / filename).read_bytes() == original_bytes
        for artifact in restored.iterdir():
            data = artifact.read_bytes()
            assert MARKER.encode() not in data
            assert b"TRACKATLAS_SYNTHETIC_GPX_TRACK" not in data
            assert PASSPHRASE.encode() not in data

        with pytest.raises(sqlcipher.DatabaseError):
            storage.open_vault(restored, owner, backup_password)
        with closing(storage.open_vault(restored, owner, PASSPHRASE)) as db:
            assert db.execute(
                "SELECT filename, content FROM activity_source"
            ).fetchall() == [("committed.gpx", source)]
            for table, rows in (
                ("activity", 1),
                ("activity_track", 2),
                ("activity_segment", 3),
                ("activity_point", 4),
                ("activity_metrics", 1),
                ("activity_gpx_fingerprint", 1),
            ):
                assert db.execute(f"SELECT count(*) FROM {table}").fetchone() == (rows,)
            assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
            assert db.execute("PRAGMA foreign_key_check").fetchall() == []
            assert db.execute("PRAGMA cipher_integrity_check").fetchall() == []
        assert not (restored / journal.name).exists()

    try:
        assert backup.backup.protected
        await hass.async_add_executor_job(check_restored_vault)
    finally:
        await backup.release_stream()


@pytest.mark.parametrize(
    ("remote", "peer", "host", "headers", "expected"),
    [
        ("192.168.68.50", "192.168.68.50", "192.168.68.76", {}, "local_http"),
        ("192.168.68.50", "192.168.68.50", "homeassistant.local", {}, "local_http"),
        ("fd00::20", "fd00::20", "[fd00::33]", {}, "local_http"),
        ("192.168.68.50", "192.168.68.50", "ha.example.com", {}, "other_http"),
        ("203.0.113.8", "203.0.113.8", "homeassistant.local", {}, "other_http"),
        ("192.168.68.50", "203.0.113.8", "homeassistant.local", {}, "other_http"),
        (
            "192.168.68.50",
            "192.168.68.50",
            "homeassistant.local",
            {"X-Forwarded-For": "192.168.68.50"},
            "other_http",
        ),
        ("127.0.0.1", "127.0.0.1", "localhost:8123", {}, "secure"),
    ],
)
async def test_transport_uses_direct_peer_and_private_host(
    entry,
    remote,
    peer,
    host,
    headers,
    expected,
):
    from importlib import import_module
    from unittest.mock import Mock

    from aiohttp.test_utils import make_mocked_request

    api = import_module("custom_components.trackatlas.vault_api")
    transport = Mock()
    transport.get_extra_info.side_effect = lambda name: (
        (peer, 8123) if name == "peername" else None
    )
    request = make_mocked_request(
        "GET", URL, headers={"Host": host, **headers}, transport=transport
    ).clone(remote=remote)
    assert api._classify_transport(request) == expected
    assert api._classify_transport(request.clone(scheme="https")) == "secure"


@pytest.fixture
def connection_policy(entry, monkeypatch):
    """Supply private/public peer categories while retaining real HTTP auth."""
    from importlib import import_module

    api = import_module("custom_components.trackatlas.vault_api")
    peer = api.Transport.LOCAL_HTTP

    def change_peer(value):
        nonlocal peer
        peer = api.Transport(value)

    monkeypatch.setattr(api, "_classify_transport", lambda request: peer)
    return change_peer


@pytest.mark.parametrize(
    "published", [False, True], ids=["before-rename", "after-rename"]
)
async def test_vault_setup_io_failure_recovers_on_reload(
    hass, entry, hass_client, connection_policy, monkeypatch, published, vault_path
):
    """A failed publication leaves either no vault or a complete locked vault."""
    owner = await hass_client()
    directory = vault_path
    storage = import_module("custom_components.trackatlas.storage")
    sync_directory = storage._sync_directory

    def fail_directory_sync(path):
        failed_sync = (
            path == directory.parent
            if published
            else path.name.startswith(".trackatlas-init-")
        )
        if failed_sync:
            raise OSError("synthetic setup I/O failure")
        sync_directory(path)

    with monkeypatch.context() as fault:
        fault.setattr(storage, "_sync_directory", fail_directory_sync)
        response = await initialize(owner, allow_local_http=True)

    assert response.status == 503
    assert (await response.json())["error"] == "vault_unavailable"
    assert directory.exists() is published
    assert not list(directory.parent.glob(".trackatlas-init-*"))
    assert not entry.options
    assert (await owner.get(URL)).status == 503

    assert await hass.config_entries.async_reload(entry.entry_id)
    response = await owner.get(URL)
    assert response.status == 200
    status = await response.json()
    assert status["local_http_enabled"] is False
    if not published:
        assert status["state"] == "uninitialized"
        assert (await initialize(owner, allow_local_http=True)).status == 200
        await get_state(owner, "locked")
        return

    assert status["state"] == "locked"
    ciphertext = (directory / "vault.db").read_bytes()
    assert PASSPHRASE.encode() not in ciphertext
    assert (await owner.post(URL, json=unlock_body())).status == 400
    connection_policy("secure")
    assert (await initialize(owner)).status == 409
    assert (await owner.post(URL, json=unlock_body())).status == 200
    assert (directory / "vault.db").read_bytes() == ciphertext


async def test_lan_setup_requires_opt_in_and_policy_survives_reload(
    hass, entry, hass_client, connection_policy, vault_path
):
    owner = await hass_client()
    response = await initialize(owner)
    assert response.status == 400
    assert (await response.json())["error"] == "secure_transport"
    assert not entry.options

    response = await initialize(owner, allow_local_http=True)
    assert response.status == 200
    assert (await response.json())["local_http_enabled"] is True
    assert entry.options["vault_users"][vault_path.name]["allow_local_http"] is True
    assert PASSPHRASE not in repr(entry.options)
    database = vault_path / "vault.db"
    assert not database.read_bytes().startswith(b"SQLite format 3")
    with closing(sqlite3.connect(database)) as plaintext:
        with pytest.raises(sqlite3.DatabaseError):
            plaintext.execute("SELECT owner FROM vault").fetchone()

    assert await hass.config_entries.async_reload(entry.entry_id)
    response = await owner.get(URL)
    assert (await response.json())["local_http_enabled"] is True
    connection_policy("other_http")
    response = await owner.post(URL, json=unlock_body())
    assert response.status == 400
    assert (await response.json())["error"] == "secure_transport"

    connection_policy("local_http")
    assert (await owner.post(URL, json=unlock_body())).status == 200


async def test_lan_policy_is_per_user_and_disabling_locks_vault(
    entry, hass_client, alternate_admin, connection_policy
):
    owner = await hass_client()
    connection_policy("secure")
    assert (await initialize(owner)).status == 200
    enable = {"action": "set_local_http", "allow_local_http": True}
    disable = {"action": "set_local_http", "allow_local_http": False}

    connection_policy("other_http")
    assert (await owner.post(URL, json=enable)).status == 400
    connection_policy("local_http")
    assert (await alternate_admin.post(URL, json=enable)).status == 409
    assert (await owner.post(URL, json=unlock_body())).status == 400
    assert (await owner.post(URL, json=enable)).status == 200
    assert (await alternate_admin.post(URL, json=unlock_body())).status == 400
    assert (await owner.post(URL, json=unlock_body())).status == 200

    assert (await alternate_admin.post(URL, json=disable)).status == 409
    response = await owner.post(URL, json=disable)
    assert response.status == 200
    status = await response.json()
    assert status["state"] == "locked"
    assert status["local_http_enabled"] is False
    assert not entry.options
    assert (await owner.post(URL, json=unlock_body())).status == 400
    connection_policy("secure")
    assert (await owner.post(URL, json=unlock_body())).status == 200
