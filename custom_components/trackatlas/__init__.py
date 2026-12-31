"""TrackAtlas foundation integration."""

from pathlib import Path
from typing import Any

import voluptuous as vol
from homeassistant.auth import EVENT_USER_REMOVED, EVENT_USER_UPDATED
from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.components.websocket_api.connection import ActiveConnection
from homeassistant.components.websocket_api.decorators import (
    websocket_command,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.typing import ConfigType

from .public_map_api import MANAGEMENT_KEY, PublicMapView
from .road_matching import ROAD_MATCH_PORT
from .road_setup import RoadSetupDownloadView
from .software_versions import SoftwareVersionsView
from .vault import PANEL_LANGUAGES, VaultRuntime
from .vault_api import (
    ActivityBulkDeleteView,
    ActivityListView,
    ActivityMapView,
    ActivityMetadataView,
    BulkActivityView,
    ClassificationsView,
    GPXExportView,
    GPXFilesView,
    GPXImportView,
    PosterStylesView,
    RoadMatchingView,
    UsageReportView,
    VaultBackupExportProgressView,
    VaultBackupExportView,
    VaultBackupRestoreProgressView,
    VaultBackupRestoreView,
    VaultView,
)

DOMAIN = "trackatlas"
CONFIG_SCHEMA = vol.Schema(
    {
        vol.Optional(DOMAIN): {
            vol.Optional("map_management_key"): vol.Match(r"^[0-9a-f]{64}$"),
            vol.Optional("road_match_port"): vol.All(
                vol.Coerce(int), vol.Range(min=1024, max=65535)
            ),
        }
    },
    extra=vol.ALLOW_EXTRA,
)
PANEL_MODULE_URL = "/trackatlas-assets/panel.js"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register process-wide resources once, including when added via the UI."""
    if port := config.get(DOMAIN, {}).get("road_match_port"):
        hass.data[ROAD_MATCH_PORT] = port
    if key := config.get(DOMAIN, {}).get("map_management_key"):
        hass.data[MANAGEMENT_KEY] = key
    frontend_path = Path(__file__).parent / "frontend"
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(
                PANEL_MODULE_URL, str(frontend_path / "panel.js"), cache_headers=False
            ),
            StaticPathConfig(
                "/trackatlas-assets/activity-map.js",
                str(frontend_path / "activity-map.js"),
                cache_headers=False,
            ),
            StaticPathConfig(
                "/trackatlas-assets/route-colors.js",
                str(frontend_path / "route-colors.js"),
                cache_headers=False,
            ),
            StaticPathConfig(
                "/trackatlas-assets/speed-gradient.js",
                str(frontend_path / "speed-gradient.js"),
                cache_headers=False,
            ),
            StaticPathConfig(
                "/trackatlas-assets/panel-layout.js",
                str(frontend_path / "panel-layout.js"),
                cache_headers=False,
            ),
            StaticPathConfig(
                "/trackatlas-assets/poster.js",
                str(frontend_path / "poster.js"),
                cache_headers=False,
            ),
            *(
                StaticPathConfig(
                    f"/trackatlas-assets/locales/{language}.json",
                    str(frontend_path / "locales" / f"{language}.json"),
                    cache_headers=False,
                )
                for language in PANEL_LANGUAGES
                if language != "auto"
            ),
            StaticPathConfig(
                "/trackatlas-assets/ajolasipossu.svg",
                str(frontend_path / "ajolasipossu.svg"),
                cache_headers=False,
            ),
            StaticPathConfig(
                "/trackatlas-assets/trackatlas-icon.png",
                str(frontend_path.parent / "brand" / "icon.png"),
                cache_headers=False,
            ),
            *[
                StaticPathConfig(
                    f"/trackatlas-assets/local-map/{name}",
                    str(frontend_path / "local-map" / name),
                    cache_headers=False,
                )
                for name in (
                    "preview.mjs",
                    "style.mjs",
                    "barriers.mjs",
                    "digiroad-style.mjs",
                    "terrain-style.mjs",
                    "package-inventory.mjs",
                    "maplibre-gl.js",
                    "maplibre-gl.css",
                    "pmtiles.js",
                    "MAPLIBRE-LICENSE.txt",
                    "PMTILES-LICENSE.txt",
                    "FFLATE-LICENSE.txt",
                )
            ],
        ]
    )
    hass.http.register_view(PublicMapView)
    hass.http.register_view(SoftwareVersionsView)
    hass.http.register_view(VaultView)
    hass.http.register_view(GPXImportView)
    hass.http.register_view(GPXFilesView)
    hass.http.register_view(PosterStylesView)
    hass.http.register_view(ActivityMetadataView)
    hass.http.register_view(ActivityListView)
    hass.http.register_view(UsageReportView)
    hass.http.register_view(ActivityBulkDeleteView)
    hass.http.register_view(ActivityMapView)
    hass.http.register_view(RoadMatchingView)
    hass.http.register_view(RoadSetupDownloadView)
    hass.http.register_view(BulkActivityView)
    hass.http.register_view(ClassificationsView)
    hass.http.register_view(GPXExportView)
    backup_export = VaultBackupExportView()
    hass.http.register_view(backup_export)
    hass.http.register_view(VaultBackupExportProgressView(backup_export._progress))
    backup_restore = VaultBackupRestoreView()
    hass.http.register_view(backup_restore)
    hass.http.register_view(VaultBackupRestoreProgressView(backup_restore._progress))
    websocket_api.async_register_command(hass, websocket_foundation_status)
    return True


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry[VaultRuntime]
) -> bool:
    """Add the panel while the single config entry is loaded."""
    vault = VaultRuntime(hass, entry)
    await vault.async_load()
    entry.runtime_data = vault
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=DOMAIN,
        webcomponent_name="trackatlas-panel",
        sidebar_title="TrackAtlas",
        sidebar_icon="mdi:map-marker-path",
        module_url=PANEL_MODULE_URL,
        require_admin=False,
    )
    for event_type in (EVENT_USER_UPDATED, EVENT_USER_REMOVED):
        entry.async_on_unload(
            hass.bus.async_listen(event_type, vault.async_owner_changed)
        )

    async def stop(_: Event) -> None:
        await vault.async_shutdown()

    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, stop))
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: ConfigEntry[VaultRuntime]
) -> bool:
    """Remove the sidebar panel on unload, reload, or removal."""
    await entry.runtime_data.async_shutdown()
    frontend.async_remove_panel(hass, DOMAIN)
    return True


@callback
@websocket_command({"type": "trackatlas/foundation_status"})
def websocket_foundation_status(
    hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> None:
    """Confirm that the authenticated user reached a loaded foundation panel."""
    if not hass.config_entries.async_loaded_entries(DOMAIN):
        connection.send_error(msg["id"], "not_loaded", "TrackAtlas is not loaded")
        return
    connection.send_result(msg["id"])
