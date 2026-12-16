"""TrackAtlas vault checks through Home Assistant's authenticated HTTP server."""

import asyncio
import sqlite3
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from shutil import copytree

import pytest
from homeassistant.auth import GROUP_ID_ADMIN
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


async def test_idle_deadline_is_independent_of_status_reads(hass, entry, hass_client):
    owner = await hass_client()
    assert (await initialize(owner)).status == 200
    assert (await owner.post(URL, json=unlock_body())).status == 200
    response = await owner.post(URL, json={"action": "set_idle", "minutes": 5})
    assert (await response.json())["idle_minutes"] == 5
    started = dt_util.utcnow()

    async_fire_time_changed(hass, started + timedelta(minutes=4))
    await get_state(owner, "unlocked")
    async_fire_time_changed(hass, started + timedelta(minutes=6))
    await hass.async_block_till_done()
    await get_state(owner, "locked")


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


async def test_closed_vault_snapshot_preserves_synthetic_data(hass, entry, tmp_path):
    """A closed test copy remains encrypted and can be reopened correctly."""
    from importlib import import_module

    def check_closed_copy():
        storage = import_module("custom_components.trackatlas.storage")
        directory = tmp_path / "source"
        storage.create_vault(directory, "syntheticowner", PASSPHRASE)
        with closing(storage.open_vault(directory, "syntheticowner", PASSPHRASE)) as db:
            with db:
                db.execute("CREATE TABLE synthetic (payload TEXT)")
                db.execute("INSERT INTO synthetic VALUES (?)", (MARKER,))

        restored = copytree(directory, tmp_path / "restored")
        assert MARKER.encode() not in (restored / "vault.db").read_bytes()
        with pytest.raises(sqlcipher.DatabaseError):
            storage.open_vault(restored, "syntheticowner", "wrong synthetic passphrase")
        with closing(storage.open_vault(restored, "syntheticowner", PASSPHRASE)) as db:
            assert db.execute("SELECT payload FROM synthetic").fetchone() == (MARKER,)
            assert db.execute("PRAGMA cipher_integrity_check").fetchall() == []

    await hass.async_add_executor_job(check_closed_copy)
