"""TrackAtlas foundation integration."""

from pathlib import Path
from typing import Any

from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.components.websocket_api.connection import ActiveConnection
from homeassistant.components.websocket_api.decorators import (
    require_admin,
    websocket_command,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

DOMAIN = "trackatlas"
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PANEL_MODULE_URL = "/trackatlas-assets/panel.js"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register process-wide resources once, including when added via the UI."""
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(
                PANEL_MODULE_URL,
                str(Path(__file__).parent / "frontend" / "panel.js"),
                cache_headers=False,
            )
        ]
    )
    websocket_api.async_register_command(hass, websocket_foundation_status)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Add the panel while the single config entry is loaded."""
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=DOMAIN,
        webcomponent_name="trackatlas-panel",
        sidebar_title="TrackAtlas",
        sidebar_icon="mdi:map-marker-path",
        module_url=PANEL_MODULE_URL,
        require_admin=True,
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Remove the sidebar panel on unload, reload, or removal."""
    frontend.async_remove_panel(hass, DOMAIN)
    return True


@callback
@require_admin
@websocket_command({"type": "trackatlas/foundation_status"})
def websocket_foundation_status(
    hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> None:
    """Confirm that the authenticated admin reached a loaded foundation panel."""
    if not hass.config_entries.async_loaded_entries(DOMAIN):
        connection.send_error(msg["id"], "not_loaded", "TrackAtlas is not loaded")
        return
    connection.send_result(msg["id"])
