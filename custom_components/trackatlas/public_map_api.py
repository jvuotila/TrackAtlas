"""Authenticated bounded proxy for the local public Finland basemap."""

import asyncio
import json
import re

from aiohttp import ClientError, ClientSession, ClientTimeout, DummyCookieJar, web
from homeassistant.components.http.const import KEY_HASS_USER
from homeassistant.core import HomeAssistant
from homeassistant.helpers.http import KEY_HASS, HomeAssistantView

_MAX_RANGE = 8 * 1024 * 1024
_RANGE = re.compile(r"bytes=(\d{1,12})-(\d{1,12})")
_CONTENT_RANGE = re.compile(r"bytes (\d{1,12})-(\d{1,12})/(\d{1,12})")
_ORIGIN = "http://127.0.0.1:8003"
_CONDITION_TILE = re.compile(r"condition-([89])-(\d{1,3})-(\d{1,3})\.mvt")
_ARCHIVES = (
    "finland.pmtiles",
    "digiroad.pmtiles",
    "contours.pmtiles",
    "relief.pmtiles",
    "hillshade.pmtiles",
    "sea.pmtiles",
)
_PAVEMENT = ("pavement-roads", "pavement-cycling", "pavement-gravel")
_PAVEMENT_LIMIT = 32 * 1024 * 1024
_VERSION = re.compile(r'"[0-9a-f]{64}"')
MANAGEMENT_KEY = "trackatlas_map_management_key"
_LIMIT_KEY = "trackatlas_public_map_requests"
# Shared with software_versions.py to prevent overlapping host-local changes.
_OPERATION_LOCK = "trackatlas_software_package_lock"


def parse_range(value: str) -> tuple[int, int] | None:
    """Reject full, multiple, suffix and unbounded archive reads."""
    match = _RANGE.fullmatch(value)
    if not match:
        return None
    start, end = map(int, match.groups())
    if start > end or end - start + 1 > _MAX_RANGE:
        return None
    return start, end


async def catalog_headers(hass: HomeAssistant, key: str) -> dict[str, str]:
    """Advertise this running integration's capability, never client assertions."""
    from .software_versions import software_versions

    headers = {
        "X-TrackAtlas-Management": key,
        "X-TrackAtlas-Catalog": "2",
        "X-TrackAtlas-Hillshade": "1",
        "X-TrackAtlas-Pavement": "1",
    }
    versions = await software_versions(hass)
    running = versions["trackatlas_running_version"]
    installed = versions["trackatlas"]
    if (
        isinstance(running, str)
        and re.fullmatch(r"\d{1,8}\.\d{1,8}\.\d{1,8}", running)
        and isinstance(installed, dict)
        and installed.get("provider") == "hacs"
        and installed.get("installed_version") in (running, "v" + running)
        and installed.get("status") in ("up_to_date", "update_available")
    ):
        headers["X-TrackAtlas-Version"] = running
    return headers


class PublicMapView(HomeAssistantView):
    """Offer public map bytes only through authenticated HA access."""

    url = "/api/trackatlas/public-map/{resource}"
    name = "api:trackatlas:public-map"
    requires_auth = True

    async def get(self, request: web.Request, resource: str) -> web.Response:
        """Serve the fixed status and range endpoints, never forward credentials."""
        hass = request.app[KEY_HASS]
        user = await hass.auth.async_get_user(request[KEY_HASS_USER].id)
        if not user or not user.is_active or user.system_generated:
            return web.Response(status=403)
        # Package inventory exposes host storage, not merely public map tiles.
        if (
            resource in ("package-inventory", "package-operation", "package-updates")
            and not user.is_admin
        ):
            return web.Response(status=403)
        if not hass.config_entries.async_loaded_entries("trackatlas"):
            return web.Response(status=503)
        if resource == "package-operation":
            return await self._operation(request)
        tile = _CONDITION_TILE.fullmatch(resource)
        condition_tile = False
        if tile:
            zoom, x, y = map(int, tile.groups())
            condition_tile = x < (1 << zoom) and y < (1 << zoom)
        is_binary = resource == "barriers-overview" or condition_tile
        if not is_binary and resource not in (
            "status",
            "package-inventory",
            "package-updates",
            *_ARCHIVES,
            "digiroad-status",
            "overview-status",
            "terrain-status",
            "relief-status",
            "hillshade-status",
            "sea-status",
            "pavement-status",
            "condition-estimate",
            *_PAVEMENT,
        ):
            return web.Response(status=404)
        byte_range = None
        headers = {}
        if resource in ("package-inventory", "package-updates"):
            headers["X-TrackAtlas-Hillshade"] = "1"
            headers["X-TrackAtlas-Pavement"] = "1"
            if key := hass.data.get(MANAGEMENT_KEY):
                headers.update(await catalog_headers(hass, key))
            elif resource == "package-updates":
                return web.Response(status=403)
        if resource in _ARCHIVES:
            byte_range = parse_range(request.headers.get("Range", ""))
            if byte_range is None:
                return web.Response(status=416)
            headers["Range"] = f"bytes={byte_range[0]}-{byte_range[1]}"
        if (
            resource in _ARCHIVES
            or is_binary
            or resource in _PAVEMENT
            or resource == "condition-estimate"
        ):
            version = request.headers.get("If-Match")
            if version is not None:
                if not _VERSION.fullmatch(version):
                    return web.Response(status=400)
                headers["If-Match"] = version
            elif resource in _PAVEMENT or resource == "condition-estimate":
                return web.Response(status=400)
        if resource == "condition-estimate":
            limit = hass.data.setdefault(
                "trackatlas_condition_estimate_requests", asyncio.Semaphore(1)
            )
        elif resource in _PAVEMENT or resource == "pavement-status":
            limit = hass.data.setdefault(
                "trackatlas_pavement_requests", asyncio.Semaphore(1)
            )
        else:
            limit = hass.data.setdefault(_LIMIT_KEY, asyncio.Semaphore(4))
        timeout = 60 if resource == "condition-estimate" else 10
        try:
            async with (
                asyncio.timeout(timeout + 2),
                limit,
                ClientSession(
                    timeout=ClientTimeout(total=timeout),
                    cookie_jar=DummyCookieJar(),
                    trust_env=False,
                    auto_decompress=False,
                ) as session,
            ):
                async with session.get(
                    f"{_ORIGIN}/{resource}", headers=headers, allow_redirects=False
                ) as response:
                    if response.status in (404, 412):
                        return web.Response(status=response.status)
                    expected = 200 if byte_range is None else 206
                    if response.status != expected:
                        return web.Response(status=503)
                    output_headers = {"Cache-Control": "no-store"}
                    if byte_range is not None and (
                        etag := response.headers.get("ETag")
                    ):
                        if not _VERSION.fullmatch(etag) or (
                            "If-Match" in headers and headers["If-Match"] != etag
                        ):
                            return web.Response(status=502)
                        output_headers["ETag"] = etag
                    maximum = _MAX_RANGE if is_binary else 4096
                    if resource == "package-inventory":
                        maximum = 64 * 1024
                    if resource in _PAVEMENT or resource == "condition-estimate":
                        maximum = _PAVEMENT_LIMIT
                    if resource == "pavement-status":
                        maximum = 16 * 1024
                    if byte_range is not None:
                        content_range = response.headers.get("Content-Range", "")
                        match = _CONTENT_RANGE.fullmatch(content_range)
                        if (
                            not match
                            or tuple(map(int, match.groups()[:2])) != byte_range
                        ):
                            return web.Response(status=502)
                        if int(match.group(3)) <= byte_range[1]:
                            return web.Response(status=502)
                        maximum = byte_range[1] - byte_range[0] + 1
                        output_headers.update(
                            {
                                "Content-Range": content_range,
                                "Accept-Ranges": "bytes",
                            }
                        )
                    # Reject overlong/malformed upstream messages before allocating.
                    if (
                        response.content_length is None
                        or response.content_length > maximum
                    ):
                        return web.Response(status=502)
                    body = bytearray()
                    async for chunk in response.content.iter_chunked(64 * 1024):
                        body.extend(chunk)
                        if len(body) > maximum:
                            return web.Response(status=502)
                    if len(body) != response.content_length or (
                        byte_range is not None and len(body) != maximum
                    ):
                        return web.Response(status=502)
                    if resource in _PAVEMENT:
                        # Validate the advertised generation across the local proxy.
                        from hashlib import sha256

                        digest = await hass.async_add_executor_job(
                            lambda: sha256(body).hexdigest()
                        )
                        if f'"{digest}"' != headers["If-Match"]:
                            return web.Response(status=502)
                    return web.Response(
                        status=expected,
                        body=bytes(body),
                        headers=output_headers,
                        content_type="application/json"
                        if byte_range is None and not is_binary
                        else "application/octet-stream",
                    )
        except ClientError, TimeoutError:
            return web.Response(status=503, headers={"Cache-Control": "no-store"})

    async def post(self, request: web.Request, resource: str) -> web.Response:
        """Only an active HA administrator may authorize a package mutation."""
        if resource not in ("package-operation", "package-catalog-refresh"):
            return web.Response(status=404)
        hass = request.app[KEY_HASS]
        user = await hass.auth.async_get_user(request[KEY_HASS_USER].id)
        if not user or not user.is_active or user.system_generated or not user.is_admin:
            return web.Response(status=403)
        if not hass.config_entries.async_loaded_entries("trackatlas"):
            return web.Response(status=503)
        if resource == "package-catalog-refresh":
            if request.content_length not in (0, None):
                return web.Response(status=400)
            return await self._operation(request, resource)
        lock = hass.data.setdefault(_OPERATION_LOCK, asyncio.Lock())
        if lock.locked():
            return web.Response(status=409)
        async with lock:
            return await self._operation(request)

    async def _operation(
        self, request: web.Request, resource: str = "package-operation"
    ) -> web.Response:
        key = request.app[KEY_HASS].data.get(MANAGEMENT_KEY)
        if not key:
            return web.Response(status=403)
        body = None
        if request.method == "POST" and resource == "package-operation":
            length = request.content_length
            if (
                request.content_type != "application/json"
                or length is None
                or not 0 < length <= 1024
            ):
                return web.Response(status=400)
            try:
                async with asyncio.timeout(5):
                    body = await request.content.readexactly(length)
                command = json.loads(body)
                fields = {"kind", "action", "expected_current", "expected_candidate"}
                if not isinstance(command, dict):
                    return web.Response(status=400)
                if command.get("kind") in _PAVEMENT:
                    if set(command) != fields | {"source_year"}:
                        return web.Response(status=400)
                elif set(command) != fields:
                    return web.Response(status=400)
            except (
                ValueError,
                RecursionError,
                asyncio.IncompleteReadError,
                TimeoutError,
            ):
                return web.Response(status=400)
        headers = await catalog_headers(request.app[KEY_HASS], key)
        headers["Content-Type"] = "application/json"
        try:
            async with ClientSession(
                timeout=ClientTimeout(total=10),
                cookie_jar=DummyCookieJar(),
                trust_env=False,
                auto_decompress=False,
            ) as session:
                async with session.request(
                    request.method,
                    f"{_ORIGIN}/{resource}",
                    headers=headers,
                    data=body,
                    allow_redirects=False,
                ) as response:
                    if response.status not in (200, 202):
                        return web.Response(
                            status=response.status
                            if response.status in (400, 403, 404, 409)
                            else 503
                        )
                    if (
                        response.content_length is None
                        or response.content_length > 1024
                    ):
                        return web.Response(status=502)
                    result = await response.content.readexactly(response.content_length)
                    return web.Response(
                        status=response.status,
                        body=result,
                        content_type="application/json",
                        headers={"Cache-Control": "no-store"},
                    )
        except ClientError, TimeoutError, asyncio.IncompleteReadError:
            return web.Response(status=503)
