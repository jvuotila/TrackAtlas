"""Authenticated Home Assistant view for TrackAtlas vault setup."""

import asyncio
import json
from ipaddress import IPv4Address, IPv6Address, ip_address, ip_network

from aiohttp import web
from homeassistant.components.http.const import KEY_HASS_USER
from homeassistant.helpers.http import KEY_HASS, HomeAssistantView

from .vault import IDLE_MINUTES, Transport, Vault, VaultError, VaultRuntime, VaultStatus

MAX_REQUEST_BYTES = 4096
MAX_PASSPHRASE_BYTES = 256
MIN_PASSPHRASE_LENGTH = 8


PRIVATE_NETWORKS = tuple(
    ip_network(prefix)
    for prefix in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7")
)
LOOPBACK_NAMES = {"localhost", "127.0.0.1", "::1"}


def _address(value: str) -> IPv4Address | IPv6Address:
    address = ip_address(value)
    if isinstance(address, IPv6Address) and address.ipv4_mapped is not None:
        return address.ipv4_mapped
    return address


def _is_private_address(host: str) -> bool:
    try:
        address = _address(host)
    except ValueError:
        return False
    return any(address in network for network in PRIVATE_NETWORKS)


def _classify_transport(request: web.Request) -> Transport:
    """Use HA's effective peer and the actual socket, never raw proxy headers."""
    if request.secure:
        return Transport.SECURE
    if request.transport is None or request.remote is None:
        return Transport.OTHER_HTTP
    peer = request.transport.get_extra_info("peername")
    if not isinstance(peer, tuple) or not peer or not isinstance(peer[0], str):
        return Transport.OTHER_HTTP
    try:
        remote = _address(request.remote)
        direct_peer = _address(peer[0])
        host = (request.url.host or "").lower().rstrip(".")
    except ValueError:
        return Transport.OTHER_HTTP
    if remote.is_loopback and direct_peer.is_loopback and host in LOOPBACK_NAMES:
        return Transport.SECURE
    if (
        remote == direct_peer
        and not any(
            header in request.headers
            for header in ("Forwarded", "X-Forwarded-For", "X-Forwarded-Proto")
        )
        and any(remote in network for network in PRIVATE_NETWORKS)
        and (host.endswith((".local", ".home.arpa")) or _is_private_address(host))
    ):
        return Transport.LOCAL_HTTP
    return Transport.OTHER_HTTP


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

    async def _vault(self, request: web.Request) -> Vault:
        entries = request.app[KEY_HASS].config_entries.async_loaded_entries(
            "trackatlas"
        )
        if not entries:
            raise VaultError("not_loaded", 503)
        runtime: VaultRuntime = entries[0].runtime_data
        return await runtime.async_vault(request[KEY_HASS_USER].id)

    def _response(self, data: object, status: int = 200) -> web.Response:
        return web.json_response(
            data, status=status, headers={"Cache-Control": "no-store"}
        )

    def _status(self, status: VaultStatus, transport: Transport) -> web.Response:
        return self._response({**status, "transport": transport})

    async def get(self, request: web.Request) -> web.Response:
        """Return the vault state to its active owner."""
        try:
            vault = await self._vault(request)
            status = await vault.async_status(request[KEY_HASS_USER].id)
        except VaultError as error:
            return self._response({"error": error.code}, error.status)
        return self._status(status, _classify_transport(request))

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
            vault = await self._vault(request)
            user_id = request[KEY_HASS_USER].id
            action = data.get("action")
            transport = _classify_transport(request)
            if action == "lock" and data.keys() == {"action"}:
                return self._status(
                    await vault.async_lock(user_id, transport), transport
                )

            if action == "set_idle" and data.keys() == {"action", "minutes"}:
                minutes = data["minutes"]
                if type(minutes) is int and minutes in IDLE_MINUTES:
                    return self._status(
                        await vault.async_set_idle(user_id, minutes, transport),
                        transport,
                    )

            if action == "set_local_http" and data.keys() == {
                "action",
                "allow_local_http",
            }:
                enabled = data["allow_local_http"]
                if isinstance(enabled, bool):
                    return self._status(
                        await vault.async_set_local_http(user_id, transport, enabled),
                        transport,
                    )

            if action in ("initialize", "unlock"):
                passphrase = data.get("passphrase")
                if not isinstance(passphrase, str) or not _valid_passphrase(passphrase):
                    return self._response({"error": "invalid_passphrase"}, 400)
                if action == "unlock" and data.keys() == {"action", "passphrase"}:
                    return self._status(
                        await vault.async_unlock(user_id, passphrase, transport),
                        transport,
                    )
                if (
                    action == "initialize"
                    and data.keys()
                    in (
                        {"action", "passphrase", "confirm", "own_vault"},
                        {
                            "action",
                            "passphrase",
                            "confirm",
                            "own_vault",
                            "allow_local_http",
                        },
                    )
                    and data["own_vault"] is True
                    and passphrase == data["confirm"]
                ):
                    local_http = data.get("allow_local_http", False)
                    if isinstance(local_http, bool):
                        return self._status(
                            await vault.async_initialize(
                                user_id, passphrase, transport, local_http=local_http
                            ),
                            transport,
                        )
        except VaultError as error:
            return self._response({"error": error.code}, error.status)
        return self._response({"error": "invalid_request"}, 400)
