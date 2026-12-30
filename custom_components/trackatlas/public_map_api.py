"""Authenticated bounded proxy for the local public Finland basemap."""

import asyncio
import re

from aiohttp import ClientError, ClientSession, ClientTimeout, DummyCookieJar, web
from homeassistant.components.http.const import KEY_HASS_USER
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
    "sea.pmtiles",
)
_LIMIT_KEY = "trackatlas_public_map_requests"


def parse_range(value: str) -> tuple[int, int] | None:
    """Reject full, multiple, suffix and unbounded archive reads."""
    match = _RANGE.fullmatch(value)
    if not match:
        return None
    start, end = map(int, match.groups())
    if start > end or end - start + 1 > _MAX_RANGE:
        return None
    return start, end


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
        if not hass.config_entries.async_loaded_entries("trackatlas"):
            return web.Response(status=503)
        tile = _CONDITION_TILE.fullmatch(resource)
        condition_tile = False
        if tile:
            zoom, x, y = map(int, tile.groups())
            condition_tile = x < (1 << zoom) and y < (1 << zoom)
        is_binary = resource == "barriers-overview" or condition_tile
        if not is_binary and resource not in (
            "status",
            *_ARCHIVES,
            "digiroad-status",
            "overview-status",
            "terrain-status",
            "relief-status",
            "sea-status",
        ):
            return web.Response(status=404)
        byte_range = None
        headers = {}
        if resource in _ARCHIVES:
            byte_range = parse_range(request.headers.get("Range", ""))
            if byte_range is None:
                return web.Response(status=416)
            headers["Range"] = f"bytes={byte_range[0]}-{byte_range[1]}"
        limit = hass.data.setdefault(_LIMIT_KEY, asyncio.Semaphore(4))
        try:
            async with (
                asyncio.timeout(12),
                limit,
                ClientSession(
                    timeout=ClientTimeout(total=10),
                    cookie_jar=DummyCookieJar(),
                    trust_env=False,
                    auto_decompress=False,
                ) as session,
            ):
                async with session.get(
                    f"{_ORIGIN}/{resource}", headers=headers, allow_redirects=False
                ) as response:
                    if response.status == 404:
                        return web.Response(status=404)
                    expected = 200 if byte_range is None else 206
                    if response.status != expected:
                        return web.Response(status=503)
                    output_headers = {"Cache-Control": "no-store"}
                    maximum = _MAX_RANGE if is_binary else 4096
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
