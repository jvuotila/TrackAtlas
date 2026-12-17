"""TrackAtlas vault checks through Home Assistant's authenticated HTTP server."""

import asyncio
import json
import sqlite3
from contextlib import closing
from datetime import timedelta
from importlib import import_module
from pathlib import Path

import pytest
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


async def test_owner_setup_and_reload_leave_existing_vault_locked(
    hass, entry, hass_client, caplog
):
    """Existing empty entries can bootstrap a vault without storing credentials."""
    client = await hass_client()
    await get_state(client, "uninitialized")
    assert (await initialize(client, own_vault=False)).status == 400
    assert (await initialize(client, confirm="different synthetic value")).status == 400
    assert (await initialize(client)).status == 200
    assert not entry.data and not entry.options

    database = Path(hass.config.path(".storage", "trackatlas_vault", "vault.db"))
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


async def test_wrong_passphrase_throttles_and_never_replaces_vault(
    hass, entry, hass_client
):
    client = await hass_client()
    assert (await initialize(client)).status == 200
    database = Path(hass.config.path(".storage", "trackatlas_vault", "vault.db"))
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


async def test_simultaneous_claims_bind_one_owner(entry, hass_client, alternate_admin):
    first = await hass_client()
    clients = (first, alternate_admin)
    results = await asyncio.gather(*(initialize(client) for client in clients))
    assert sorted(result.status for result in results) == [200, 403]
    for client, result in zip(clients, results, strict=True):
        status = await client.get(URL)
        assert status.status == result.status
    assert not entry.data and not entry.options


async def test_authentication_and_owner_permissions_even_for_other_admins(
    entry,
    hass_client,
    hass_client_no_auth,
    hass_read_only_access_token,
    alternate_admin,
):
    owner = await hass_client()
    other = alternate_admin
    readonly = await hass_client(hass_read_only_access_token)
    anonymous = await hass_client_no_auth()

    assert (await initialize(anonymous)).status == 401
    assert (await initialize(readonly)).status == 403
    assert (await initialize(owner)).status == 200
    for denied in (other, readonly):
        assert (await denied.get(URL)).status == 403
        assert (await denied.post(URL, json=unlock_body())).status == 403
        assert (await denied.post(URL, json={"action": "lock"})).status == 403
        assert (await initialize(denied)).status == 403
    assert (await owner.post(URL, json=unlock_body())).status == 200
    assert (await other.get(URL)).status == 403


async def test_revoked_owner_is_locked_even_if_admin_access_is_restored(
    hass, entry, hass_client, hass_admin_user
):
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    assert (await owner.post(URL, json=unlock_body())).status == 200
    await hass.auth.async_update_user(hass_admin_user, group_ids=[])
    await hass.async_block_till_done()
    assert (await owner.get(URL)).status == 403
    await hass.auth.async_update_user(hass_admin_user, group_ids=[GROUP_ID_ADMIN])
    await hass.async_block_till_done()
    await get_state(owner, "locked")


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
    hass, entry, hass_client
):
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    directory = Path(hass.config.path(".storage", "trackatlas_vault"))
    (directory / "vault.db").rename(directory / "saved-vault.db")
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert (await owner.get(URL)).status == 503
    assert (await initialize(owner)).status == 503
    assert not (directory / "vault.db").exists()


async def test_core_backup_restores_closed_encrypted_vault(hass, entry, hass_client):
    """Core's config backup and startup restore preserve the closed vault."""
    client = await hass_client()
    assert (await initialize(client)).status == 200
    await get_state(client, "locked")
    assert await async_setup_component(hass, "backup", {})
    await hass.async_block_till_done()

    directory = Path(hass.config.path(".storage", "trackatlas_vault"))
    backup_password = "synthetic-only Core backup password"

    def write_synthetic_record():
        storage = import_module("custom_components.trackatlas.storage")
        owner = storage.read_owner(directory)
        with closing(storage.open_vault(directory, owner, PASSPHRASE)) as db, db:
            db.execute("CREATE TABLE synthetic (payload TEXT)")
            db.execute("INSERT INTO synthetic VALUES (?)", (MARKER,))

    await hass.async_add_executor_job(write_synthetic_record)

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
    assert backup.backup.protected
    archive = Path(hass.config.path("tmp_backups", f"{backup.backup.backup_id}.tar"))
    target = Path(hass.config.path("synthetic-restored-config"))

    def check_restored_vault():
        storage = import_module("custom_components.trackatlas.storage")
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
        restored = target / ".storage" / "trackatlas_vault"
        owner = storage.read_owner(directory)
        assert storage.read_owner(restored) == owner
        assert (restored / "vault.db").read_bytes() == (
            directory / "vault.db"
        ).read_bytes()
        for artifact in restored.iterdir():
            data = artifact.read_bytes()
            assert MARKER.encode() not in data
            assert PASSPHRASE.encode() not in data

        with pytest.raises(sqlcipher.DatabaseError):
            storage.open_vault(restored, owner, backup_password)
        with closing(storage.open_vault(restored, owner, PASSPHRASE)) as db:
            assert db.execute("SELECT payload FROM synthetic").fetchone() == (MARKER,)
            assert db.execute("PRAGMA cipher_integrity_check").fetchall() == []

    try:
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
    hass, entry, hass_client, connection_policy, monkeypatch, published
):
    """A failed publication leaves either no vault or a complete locked vault."""
    owner = await hass_client()
    directory = Path(hass.config.path(".storage", "trackatlas_vault"))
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
    hass, entry, hass_client, connection_policy
):
    owner = await hass_client()
    response = await initialize(owner)
    assert response.status == 400
    assert (await response.json())["error"] == "secure_transport"
    assert not entry.options

    response = await initialize(owner, allow_local_http=True)
    assert response.status == 200
    assert (await response.json())["local_http_enabled"] is True
    assert entry.options["allow_local_http"] is True
    assert PASSPHRASE not in repr(entry.options)
    database = Path(hass.config.path(".storage", "trackatlas_vault", "vault.db"))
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


async def test_only_owner_can_enable_lan_and_disable_locks_vault(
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
    assert (await alternate_admin.post(URL, json=enable)).status == 403
    assert (await owner.post(URL, json=unlock_body())).status == 400
    assert (await owner.post(URL, json=enable)).status == 200
    assert (await alternate_admin.post(URL, json=unlock_body())).status == 403
    assert (await owner.post(URL, json=unlock_body())).status == 200

    assert (await alternate_admin.post(URL, json=disable)).status == 403
    response = await owner.post(URL, json=disable)
    assert response.status == 200
    status = await response.json()
    assert status["state"] == "locked"
    assert status["local_http_enabled"] is False
    assert "allow_local_http" not in entry.options
    assert (await owner.post(URL, json=unlock_body())).status == 400
    connection_policy("secure")
    assert (await owner.post(URL, json=unlock_body())).status == 200
