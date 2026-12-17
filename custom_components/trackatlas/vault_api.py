"""Authenticated Home Assistant view for TrackAtlas vault setup."""

import asyncio
import json
from ipaddress import IPv4Address, IPv6Address, ip_address, ip_network
from re import fullmatch
from urllib.parse import unquote

from aiohttp import web
from homeassistant.components.http.const import KEY_HASS_USER
from homeassistant.helpers.http import KEY_HASS, HomeAssistantView

from .gpx import MAX_GPX_BYTES
from .storage import MAX_SOURCE_ROWID, ImportResult
from .vault import IDLE_MINUTES, Transport, Vault, VaultError, VaultRuntime, VaultStatus

MAX_REQUEST_BYTES = 4096
MAX_PASSPHRASE_BYTES = 256
MIN_PASSPHRASE_LENGTH = 8
MAX_ACTIVE_UPLOADS = 2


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


async def _vault(request: web.Request) -> Vault:
    entries = request.app[KEY_HASS].config_entries.async_loaded_entries("trackatlas")
    if not entries:
        raise VaultError("not_loaded", 503)
    runtime: VaultRuntime = entries[0].runtime_data
    return await runtime.async_vault(request[KEY_HASS_USER].id)


def _response(data: object, status: int = 200) -> web.Response:
    return web.json_response(data, status=status, headers={"Cache-Control": "no-store"})


class VaultView(HomeAssistantView):
    """Expose only setup and lock operations through Home Assistant auth."""

    url = "/api/trackatlas/vault"
    name = "api:trackatlas:vault"
    requires_auth = True

    def _status(self, status: VaultStatus, transport: Transport) -> web.Response:
        return _response({**status, "transport": transport})

    async def get(self, request: web.Request) -> web.Response:
        """Return the vault state to its active owner."""
        try:
            vault = await _vault(request)
            status = await vault.async_status(request[KEY_HASS_USER].id)
        except VaultError as error:
            return _response({"error": error.code}, error.status)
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
            return _response({"error": "invalid_request"}, 400)
        try:
            async with asyncio.timeout(5):
                data = json.loads(await request.content.readexactly(length))
        except ValueError, RecursionError, asyncio.IncompleteReadError, TimeoutError:
            return _response({"error": "invalid_request"}, 400)
        if not isinstance(data, dict):
            return _response({"error": "invalid_request"}, 400)
        # Keep the executor operation owned by HA even if the browser disconnects.
        task = request.app[KEY_HASS].async_create_task(self._apply(request, data))
        return await asyncio.shield(task)

    async def _apply(
        self, request: web.Request, data: dict[str, object]
    ) -> web.Response:
        try:
            vault = await _vault(request)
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
                    return _response({"error": "invalid_passphrase"}, 400)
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
            return _response({"error": error.code}, error.status)
        return _response({"error": "invalid_request"}, 400)


class GPXImportView(HomeAssistantView):
    """Accept one bounded GPX body for a preview or an encrypted import."""

    url = "/api/trackatlas/import"
    _preview_url = "/api/trackatlas/preview"
    extra_urls = [_preview_url]
    name = "api:trackatlas:import"
    requires_auth = True

    def __init__(self) -> None:
        self._active_uploads = 0

    async def post(self, request: web.Request) -> web.Response:
        """Read at most one declared body into memory without form/file spooling."""
        length = request.content_length
        if (
            length is None
            or length <= 0
            or request.content_type != "application/octet-stream"
            or "Content-Encoding" in request.headers
        ):
            return _response({"error": "invalid_gpx"}, 400)
        if length > MAX_GPX_BYTES:
            return _response({"error": "import_too_large"}, 413)
        try:
            filename = unquote(
                request.headers.get("X-TrackAtlas-Filename", ""), errors="strict"
            )
        except UnicodeError:
            return _response({"error": "invalid_gpx"}, 400)
        if (
            not filename.strip()
            or len(filename) > 255
            or not filename.isprintable()
            or "/" in filename
            or "\\" in filename
        ):
            return _response({"error": "invalid_gpx"}, 400)
        if self._active_uploads >= MAX_ACTIVE_UPLOADS:
            return _response({"error": "import_busy"}, 429)
        self._active_uploads += 1
        # The HA-owned task keeps the DB operation and its lock alive if the
        # browser disconnects during the executor job.
        task = request.app[KEY_HASS].async_create_task(
            self._upload(request, filename, length)
        )
        return await asyncio.shield(task)

    async def _upload(
        self, request: web.Request, filename: str, length: int
    ) -> web.Response:
        async def read_body() -> bytes:
            async with asyncio.timeout(15):
                return await request.content.readexactly(length)

        try:
            vault = await _vault(request)
            result = await vault.async_upload_gpx(
                request[KEY_HASS_USER].id,
                _classify_transport(request),
                filename,
                read_body,
                preview=request.path == self._preview_url,
            )
        except VaultError as error:
            return _response({"error": error.code}, error.status)
        except asyncio.IncompleteReadError, ConnectionError, TimeoutError:
            return _response({"error": "import_interrupted"}, 400)
        finally:
            self._active_uploads -= 1
        if isinstance(result, ImportResult):
            return _response(
                {"result": result}, 201 if result == ImportResult.IMPORTED else 200
            )
        return _response({"preview": result})


async def _read_activity_id(request: web.Request) -> str | None:
    """Read one opaque activity ID from a bounded request body."""
    length = request.content_length
    if (
        length is None
        or not 0 < length <= 128
        or request.content_type != "application/json"
        or "Content-Encoding" in request.headers
    ):
        return None
    try:
        async with asyncio.timeout(5):
            data = json.loads(await request.content.readexactly(length))
    except ValueError, asyncio.IncompleteReadError, TimeoutError:
        return None
    if not isinstance(data, dict) or data.keys() != {"id"}:
        return None
    activity_id = data["id"]
    if not isinstance(activity_id, str) or not fullmatch(r"[a-f0-9]{32}", activity_id):
        return None

    return activity_id


class GPXFilesView(HomeAssistantView):
    """Return one page of filenames for the authenticated and unlocked owner."""

    url = "/api/trackatlas/files"
    name = "api:trackatlas:files"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        cursor = request.query.get("before")
        before = None
        if cursor is not None:
            if not (cursor.isascii() and cursor.isdecimal() and len(cursor) <= 19):
                return _response({"error": "invalid_request"}, 400)
            before = int(cursor)
            if not 0 < before <= MAX_SOURCE_ROWID:
                return _response({"error": "invalid_request"}, 400)

        # Retain vault serialization if the browser leaves mid-query.
        task = request.app[KEY_HASS].async_create_task(self._list(request, before))
        return await asyncio.shield(task)

    async def post(self, request: web.Request) -> web.Response:
        """Calculate metrics for an existing import without reading its source."""
        activity_id = await _read_activity_id(request)
        if activity_id is None:
            return _response({"error": "invalid_request"}, 400)
        task = request.app[KEY_HASS].async_create_task(
            self._calculate_metrics(request, activity_id)
        )
        return await asyncio.shield(task)

    async def _calculate_metrics(
        self, request: web.Request, activity_id: str
    ) -> web.Response:
        try:
            vault = await _vault(request)
            await vault.async_calculate_gpx_metrics(
                request[KEY_HASS_USER].id, _classify_transport(request), activity_id
            )
            return _response({"result": "calculated"})
        except VaultError as error:
            return _response({"error": error.code}, error.status)

    async def _list(self, request: web.Request, before: int | None) -> web.Response:
        try:
            vault = await _vault(request)
            page = await vault.async_list_gpx_files(
                request[KEY_HASS_USER].id, _classify_transport(request), before
            )
            return _response(page)
        except VaultError as error:
            return _response({"error": error.code}, error.status)


class GPXExportView(HomeAssistantView):
    """Stream an explicitly requested original source as a plaintext download."""

    url = "/api/trackatlas/export"
    name = "api:trackatlas:export"
    requires_auth = True

    def __init__(self) -> None:
        self._active_exports = 0

    async def post(self, request: web.Request) -> web.StreamResponse:
        """Accept only a small opaque identifier in the request body."""
        activity_id = await _read_activity_id(request)
        if activity_id is None:
            return _response({"error": "invalid_request"}, 400)
        if self._active_exports >= 2:
            return _response({"error": "export_busy"}, 429)
        self._active_exports += 1
        # The task must own the connection mutex even if the request is cancelled.
        task = request.app[KEY_HASS].async_create_task(
            self._export(request, activity_id)
        )
        return await asyncio.shield(task)

    async def _export(
        self, request: web.Request, activity_id: str
    ) -> web.StreamResponse:
        stream = web.StreamResponse(
            headers={
                "Cache-Control": "no-store",
                "Content-Type": "application/octet-stream",
                "Content-Disposition": "attachment",
                "X-Content-Type-Options": "nosniff",
            }
        )

        async def send(content: bytes) -> None:
            stream.content_length = len(content)
            async with asyncio.timeout(10):
                await stream.prepare(request)
                for offset in range(0, len(content), 64 * 1024):
                    await stream.write(content[offset : offset + 64 * 1024])
                await stream.write_eof()

        try:
            vault = await _vault(request)
            await vault.async_export_gpx(
                request[KEY_HASS_USER].id,
                _classify_transport(request),
                activity_id,
                send,
            )
        except VaultError as error:
            return _response({"error": error.code}, error.status)
        except ConnectionError, TimeoutError:
            if not stream.prepared:
                return _response({"error": "export_failed"}, 503)
            if request.transport is not None:
                request.transport.close()
        finally:
            self._active_exports -= 1
        return stream
