"""Exercise TrackAtlas through Home Assistant's HTTP and WebSocket APIs."""

import re
from io import BytesIO
from zipfile import ZipFile

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers.translation import async_get_translations
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")


DOMAIN = "trackatlas"
FLOW_URL = "/api/config/config_entries/flow"
STATUS_COMMAND = "trackatlas/foundation_status"


def test_frontend_version_changes_when_any_public_asset_changes(tmp_path):
    from custom_components.trackatlas import _frontend_asset_version

    assets = {}
    for name in ("panel.js", "local-map/package-inventory.mjs", "locales/fi.json"):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("original")
        assets[name] = path

    version = _frontend_asset_version(assets)
    assert version == _frontend_asset_version(dict(reversed(list(assets.items()))))
    for path in assets.values():
        path.write_text("changed")
        assert _frontend_asset_version(assets) != version
        path.write_text("original")
        assert _frontend_asset_version(assets) == version


@pytest.mark.parametrize(
    ("language", "title"),
    [
        ("en", "Set up TrackAtlas"),
        ("fi", "Ota TrackAtlas käyttöön"),
        ("sv", "Konfigurera TrackAtlas"),
        ("de", "Set up TrackAtlas"),
        ("nb", "Set up TrackAtlas"),
    ],
)
async def test_translations_are_loaded_by_home_assistant(hass, language, title):
    translations = await async_get_translations(hass, language, "config", [DOMAIN])
    assert translations["component.trackatlas.config.step.user.title"] == title


async def test_removed_language_preferences_migrate_without_changing_other_options(
    hass,
):
    users = {
        "germanuser": {"language": "de", "idle_minutes": 30},
        "swedishuser": {"language": "sv"},
        "finnishuser": {"language": "fi"},
        "automaticuser": {"language": "auto"},
        "unsetuser": {"idle_minutes": 15},
    }
    entry = MockConfigEntry(
        domain=DOMAIN, data={}, options={"language": "it", "vault_users": users}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)

    expected_users = users | {"germanuser": {"language": "en", "idle_minutes": 30}}
    assert entry.options == {"language": "en", "vault_users": expected_users}
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert entry.options == {"language": "en", "vault_users": expected_users}


async def test_first_ui_setup_and_lifecycle(
    hass, hass_client, hass_ws_client, hass_read_only_access_token
):
    """First install, unload, load and remove without restarting the HTTP server."""
    assert await async_setup_component(hass, "frontend", {})
    client = await hass_client()
    readonly = await hass_client(hass_read_only_access_token)
    denied = await readonly.post(FLOW_URL, json={"handler": DOMAIN})
    assert denied.status == 401

    form = await client.post(FLOW_URL, json={"handler": DOMAIN})
    assert form.status == 200
    flow = await form.json()
    assert flow["type"] == "form"
    assert flow["step_id"] == "user"

    submitted = await client.post(f"{FLOW_URL}/{flow['flow_id']}", json={})
    assert submitted.status == 200
    assert (await submitted.json())["type"] == "create_entry"
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    assert entry.state is ConfigEntryState.LOADED
    assert not entry.data and not entry.options

    duplicate = await client.post(FLOW_URL, json={"handler": DOMAIN})
    assert (await duplicate.json())["reason"] == "single_instance_allowed"
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1

    websocket = await hass_ws_client()
    await websocket.send_json_auto_id({"type": "get_panels"})
    panels = (await websocket.receive_json())["result"]
    module = panels[DOMAIN]["config"]["_panel_custom"]["module_url"]
    assert re.fullmatch(r"/trackatlas-assets/[a-f0-9]{64}/panel\.js", module)
    asset_base = module.rsplit("/", 1)[0]
    asset = await client.get(module)
    assert asset.status == 200
    assert "javascript" in asset.content_type
    assert 'customElements.define("trackatlas-panel"' in await asset.text()
    map_asset = await client.get(f"{asset_base}/activity-map.js")
    assert map_asset.status == 200 and "javascript" in map_asset.content_type
    assert "class ActivityMap" in await map_asset.text()
    palette_asset = await client.get(f"{asset_base}/route-colors.js")
    assert palette_asset.status == 200 and "javascript" in palette_asset.content_type
    assert "export const routeColors" in await palette_asset.text()
    gradient_asset = await client.get(f"{asset_base}/speed-gradient.js")
    assert gradient_asset.status == 200 and "javascript" in gradient_asset.content_type
    assert "speedGradientColor" in await gradient_asset.text()
    layout_asset = await client.get(f"{asset_base}/panel-layout.js")
    assert layout_asset.status == 200 and "javascript" in layout_asset.content_type
    assert "PANEL_LAYOUT_STYLES" in await layout_asset.text()
    for language in ("en", "fi", "sv"):
        language_asset = await client.get(f"{asset_base}/locales/{language}.json")
        assert language_asset.status == 200
        assert language_asset.content_type == "application/json"
        resource = await language_asset.json()
        assert resource["panel"]["reports"]
        assert resource["poster"]["title"]
    for removed in ("et", "nb", "da", "de", "fr", "es", "pl", "el", "it"):
        assert (await client.get(f"{asset_base}/locales/{removed}.json")).status == 404
    pig = await client.get(f"{asset_base}/ajolasipossu.svg")
    assert pig.status == 200 and pig.content_type == "image/svg+xml"
    assert "<svg" in await pig.text()
    logo = await client.get(f"{asset_base}/trackatlas-icon.png")
    assert logo.status == 200 and logo.content_type == "image/png"

    preview_asset = await client.get(f"{asset_base}/local-map/preview.mjs")
    assert preview_asset.status == 200 and "javascript" in preview_asset.content_type
    assert "fetchWithAuth" in await preview_asset.text()
    for name in (
        "package-inventory.mjs",
        "pavement-style.mjs",
        "maplibre-gl.js",
        "maplibre-gl.css",
        "pmtiles.js",
    ):
        resource = await client.get(f"{asset_base}/local-map/{name}")
        assert resource.status == 200
    assert (await client.get("/trackatlas-assets/panel.js")).status == 404
    assert (await client.get(f"{asset_base}/not-public.py")).status == 404
    missing_range = await client.get("/api/trackatlas/public-map/finland.pmtiles")
    assert missing_range.status == 416
    invalid_resource = await client.get("/api/trackatlas/public-map/not-a-map")
    assert invalid_resource.status == 404

    setup = await client.get("/trackatlas-assets/valhalla-finland.zip")
    assert setup.status == 200 and setup.content_type == "application/zip"
    assert 'filename="valhalla-finland.zip"' in setup.headers["Content-Disposition"]
    with ZipFile(BytesIO(await setup.read())) as archive:
        assert set(archive.namelist()) == {
            "valhalla_finland/config.yaml",
            "valhalla_finland/Dockerfile",
            "valhalla_finland/run.sh",
            "valhalla_finland/map_cache.py",
            "valhalla_finland/graph_lifecycle.py",
            "valhalla_finland/public_map.py",
            "valhalla_finland/pavement_source.py",
            "valhalla_finland/condition_estimate.py",
        }
        run_script = archive.read("valhalla_finland/run.sh")
        assert b"download.geofabrik.de/europe/" in run_script
        assert b"tcp://127.0.0.1:8002" in run_script
        assert b"python3 /map_cache.py" in run_script
        assert b"/data/map_cache/" in run_script
        assert b"backup_exclude:" in archive.read("valhalla_finland/config.yaml")

    selected = await client.get(
        "/trackatlas-assets/valhalla-finland.zip?countries=finland,sweden,estonia"
    )
    assert selected.status == 200
    with ZipFile(BytesIO(await selected.read())) as archive:
        config = archive.read("valhalla_finland/config.yaml")
        assert b'countries: ["estonia", "finland", "sweden"]' in config
    invalid = await client.get(
        "/trackatlas-assets/valhalla-finland.zip?countries=other"
    )
    assert invalid.status == 400

    await websocket.send_json_auto_id({"type": STATUS_COMMAND})
    assert (await websocket.receive_json())["success"]

    assert await hass.config_entries.async_unload(entry.entry_id)
    await websocket.send_json_auto_id({"type": "get_panels"})
    assert DOMAIN not in (await websocket.receive_json())["result"]
    await websocket.send_json_auto_id({"type": STATUS_COMMAND})
    assert (await websocket.receive_json())["error"]["code"] == "not_loaded"

    assert await hass.config_entries.async_setup(entry.entry_id)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    await websocket.send_json_auto_id({"type": STATUS_COMMAND})
    assert (await websocket.receive_json())["success"]

    await hass.config_entries.async_remove(entry.entry_id)
    await websocket.send_json_auto_id({"type": "get_panels"})
    assert DOMAIN not in (await websocket.receive_json())["result"]
    await websocket.send_json_auto_id({"type": STATUS_COMMAND})
    assert (await websocket.receive_json())["error"]["code"] == "not_loaded"


async def test_sidebar_metadata_and_status_allow_authenticated_non_admins(
    hass, hass_ws_client, hass_client_no_auth, hass_read_only_access_token
):
    """Verify permission checks at the transport, independently of panel visibility."""
    entry = MockConfigEntry(domain=DOMAIN)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    websocket = await hass_ws_client(access_token=hass_read_only_access_token)
    await websocket.send_json_auto_id({"type": "get_panels"})
    assert DOMAIN in (await websocket.receive_json())["result"]
    await websocket.send_json_auto_id({"type": STATUS_COMMAND})
    assert (await websocket.receive_json())["success"]

    client = await hass_client_no_auth()
    async with client.ws_connect("/api/websocket") as anonymous:
        assert (await anonymous.receive_json())["type"] == "auth_required"
        await anonymous.send_json({"type": STATUS_COMMAND, "id": 1})
        assert (await anonymous.receive_json())["type"] == "auth_invalid"
