"""Authenticated Home Assistant view for TrackAtlas vault setup."""

import asyncio
import json
from ipaddress import ip_address

from aiohttp import web
from homeassistant.components.http.const import KEY_HASS_USER
from homeassistant.helpers.http import KEY_HASS, HomeAssistantView

from .vault import IDLE_MINUTES, Vault, VaultError

MAX_REQUEST_BYTES = 4096
MAX_PASSPHRASE_BYTES = 256
MIN_PASSPHRASE_LENGTH = 16


def _secure_transport(request: web.Request) -> bool:
    """Accept TLS (including HA trusted proxies) or direct loopback."""
    if request.secure:
        return True
    if request.remote is None:
        return False
    try:
        return ip_address(request.remote).is_loopback and request.url.host in {
            "localhost",
            "127.0.0.1",
            "::1",
        }
    except ValueError:
        return False


def _valid_passphrase(value: object) -> bool:
    if (
        not isinstance(value, str)
        or len(value) < MIN_PASSPHRASE_LENGTH
        or not value.strip()
        or "\x00" in value
        # SQLCipher recognizes these prefixes as raw-key syntax.
        or value[:2].lower() == "x'"
    ):
        return False
    try:
        return len(value.encode("utf-8")) <= MAX_PASSPHRASE_BYTES
    except UnicodeEncodeError:
        return False


class VaultView(HomeAssistantView):
    """Expose only setup and lock operations through Home Assistant auth."""

    url = "/api/trackatlas/vault"
    name = "api:trackatlas:vault"
    requires_auth = True

    def _runtime(self, request: web.Request) -> Vault:
        entries = request.app[KEY_HASS].config_entries.async_loaded_entries(
            "trackatlas"
        )
        if not entries:
            raise VaultError("not_loaded", 503)
        vault: Vault = entries[0].runtime_data
        return vault

    def _response(self, data: object, status: int = 200) -> web.Response:
        return web.json_response(
            data, status=status, headers={"Cache-Control": "no-store"}
        )

    async def get(self, request: web.Request) -> web.Response:
        """Return the vault state to its active owner."""
        try:
            status = await self._runtime(request).async_status(
                request[KEY_HASS_USER].id
            )
        except VaultError as error:
            return self._response({"error": error.code}, error.status)
        return self._response(status)

    async def post(self, request: web.Request) -> web.Response:
        """Read a small JSON body without passing secrets through config flows."""
        length = request.content_length
        if (
            length is None
            or not 0 < length <= MAX_REQUEST_BYTES
            or request.content_type != "application/json"
            or "Content-Encoding" in request.headers
        ):
            return self._response({"error": "invalid_request"}, 400)
        try:
            async with asyncio.timeout(5):
                data = json.loads(await request.content.readexactly(length))
        except ValueError, RecursionError, asyncio.IncompleteReadError, TimeoutError:
            return self._response({"error": "invalid_request"}, 400)
        if not isinstance(data, dict):
            return self._response({"error": "invalid_request"}, 400)
        # Keep the executor operation owned by HA even if the browser disconnects.
        task = request.app[KEY_HASS].async_create_task(self._apply(request, data))
        return await asyncio.shield(task)

    async def _apply(
        self, request: web.Request, data: dict[str, object]
    ) -> web.Response:
        try:
            vault = self._runtime(request)
            user_id = request[KEY_HASS_USER].id
            action = data.get("action")
            if action == "lock" and data.keys() == {"action"}:
                return self._response(await vault.async_lock(user_id))

            if action == "set_idle" and data.keys() == {"action", "minutes"}:
                minutes = data["minutes"]
                if type(minutes) is int and minutes in IDLE_MINUTES:
                    return self._response(await vault.async_set_idle(user_id, minutes))

            if action in ("initialize", "unlock"):
                if not _secure_transport(request):
                    return self._response({"error": "secure_transport"}, 400)
                passphrase = data.get("passphrase")
                if not isinstance(passphrase, str) or not _valid_passphrase(passphrase):
                    return self._response({"error": "invalid_passphrase"}, 400)
                if action == "unlock" and data.keys() == {"action", "passphrase"}:
                    return self._response(await vault.async_unlock(user_id, passphrase))
                if (
                    action == "initialize"
                    and data.keys() == {"action", "passphrase", "confirm", "own_vault"}
                    and data["own_vault"] is True
                    and passphrase == data["confirm"]
                ):
                    return self._response(
                        await vault.async_initialize(user_id, passphrase)
                    )
        except VaultError as error:
            return self._response({"error": error.code}, error.status)
        return self._response({"error": "invalid_request"}, 400)
