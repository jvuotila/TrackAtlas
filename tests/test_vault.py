"""TrackAtlas vault checks through Home Assistant's authenticated HTTP server."""

import asyncio
import json
import sqlite3
from contextlib import closing
from datetime import timedelta
from importlib import import_module
from pathlib import Path
from threading import Event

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
    for invalid in ("nl", "", True, None, ["fi"]):
        response = await owner.post(URL, json=preference | {"language": invalid})
        assert response.status == 400
    for language in ("et", "sv", "nb", "da", "de", "fr", "es", "pl", "el", "it"):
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

    assert await hass.async_add_executor_job(check_schema_version) == (9,)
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
