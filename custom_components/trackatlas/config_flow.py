"""UI setup for the TrackAtlas foundation."""

from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult

from . import DOMAIN


class TrackAtlasConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up a single foundation entry without collecting private data."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the setup confirmation and create an empty config entry."""
        if user_input is None:
            return self.async_show_form(step_id="user")
        return self.async_create_entry(title="TrackAtlas", data={})
