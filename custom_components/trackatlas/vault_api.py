"""Authenticated Home Assistant view for TrackAtlas vault setup."""

import asyncio
import json
from collections.abc import Awaitable, Callable
from datetime import date
from ipaddress import IPv4Address, IPv6Address, ip_address, ip_network
from pathlib import Path
from re import fullmatch
from threading import Lock
from typing import cast
from urllib.parse import unquote

from aiohttp import BodyPartReader, web
from homeassistant.components.http.const import KEY_HASS_USER
from homeassistant.helpers.http import KEY_HASS, HomeAssistantView
from homeassistant.util import dt as dt_util

from .activity_query import (
    MAP_QUALITY_LEVELS,
    ActivityFilters,
    BulkDeleteRequest,
    MapDetail,
)
from .classifications import (
    MAX_ACTIVITY_LINKS,
    MAX_BULK_ACTIVITIES,
    MAX_CLASSIFICATIONS,
    BulkClassificationEdit,
    BulkOperation,
    ClassificationKind,
    category_color,
    category_icon,
)
from .gpx import MAX_GPX_BYTES
from .import_archive import MAX_ARCHIVE_BYTES
from .poster_styles import MAX_NAME_LENGTH, valid_settings
from .reports import HighlightMetric, ReportKind, ReportMode
from .road_matching import ROAD_PROFILES
from .staged_backup import EncryptedBackupStage
from .storage import MAX_SOURCE_ROWID, ActivityMetadata, ImportChoices, ImportResult
from .tcx import MAX_TCX_ACTIVITIES
from .vault import (
    IDLE_MINUTES,
    PANEL_LANGUAGES,
    Transport,
    Vault,
    VaultError,
    VaultRuntime,
    VaultStatus,
    parse_heatmap_style,
    parse_planner_layers,
    valid_top_speed_limit,
)

MAX_REQUEST_BYTES = 4096
MAX_PASSPHRASE_BYTES = 256
MIN_PASSPHRASE_LENGTH = 8
MAX_ACTIVE_UPLOADS = 2
# Allow JSON IDs and revisions for a full bulk selection, including whitespace.
MAX_BULK_REQUEST_BYTES = 96 * 1024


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
        data = await _read_json(request, MAX_REQUEST_BYTES)
        if data is None:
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

            if action == "start_recovery_setup" and data.keys() == {"action"}:
                return _response(
                    await vault.async_start_recovery_setup(user_id, transport)
                )

            if action == "cancel_recovery_setup" and data.keys() == {"action", "id"}:
                identifier = data["id"]
                if not isinstance(identifier, str) or not fullmatch(
                    r"[0-9a-f]{32}", identifier
                ):
                    return _response({"error": "invalid_request"}, 400)
                await vault.async_cancel_recovery_setup(user_id, transport, identifier)
                return _response({"cancelled": True})

            if action == "finish_recovery_setup" and data.keys() == {
                "action",
                "id",
                "passphrase",
                "confirm",
            }:
                identifier, passphrase = data["id"], data["passphrase"]
                if (
                    not isinstance(identifier, str)
                    or not fullmatch(r"[0-9a-f]{32}", identifier)
                    or not _valid_passphrase(passphrase)
                    or data["confirm"] is not True
                ):
                    return _response({"error": "invalid_request"}, 400)
                assert isinstance(passphrase, str)
                return self._status(
                    await vault.async_finish_recovery_setup(
                        user_id, transport, identifier, passphrase
                    ),
                    transport,
                )

            if action == "reset_passphrase" and data.keys() == {
                "action",
                "recovery_key",
                "new",
                "confirm",
            }:
                recovery_key, new = data["recovery_key"], data["new"]
                if (
                    not isinstance(recovery_key, str)
                    or not fullmatch(r"[0-9a-f]{64}", recovery_key)
                    or not _valid_passphrase(new)
                    or new != data["confirm"]
                ):
                    return _response({"error": "invalid_request"}, 400)
                assert isinstance(new, str)
                return self._status(
                    await vault.async_reset_passphrase(
                        user_id, transport, recovery_key, new
                    ),
                    transport,
                )

            if action == "abandon" and data.keys() == {"action", "confirm"}:
                if data["confirm"] is not True:
                    return _response({"error": "invalid_request"}, 400)
                return self._status(
                    await vault.async_abandon(user_id, transport), transport
                )

            if action == "list_archives" and data.keys() == {
                "action",
                "allow_local_http",
            }:
                local_http = data["allow_local_http"]
                if type(local_http) is not bool:
                    return _response({"error": "invalid_request"}, 400)
                return _response(
                    {
                        "archives": await vault.async_list_archives(
                            user_id, transport, local_http=local_http
                        )
                    }
                )

            if action == "delete_archive" and data.keys() == {
                "action",
                "id",
                "confirm",
            }:
                archive_id = data["id"]
                if not isinstance(archive_id, str) or data["confirm"] is not True:
                    return _response({"error": "invalid_request"}, 400)
                await vault.async_delete_archive(user_id, transport, archive_id)
                return _response({"deleted": True})

            if action == "restore_archive" and data.keys() == {
                "action",
                "id",
                "passphrase",
                "replace",
                "allow_local_http",
            }:
                archive_id, passphrase = data["id"], data["passphrase"]
                replace, local_http = data["replace"], data["allow_local_http"]
                if (
                    not isinstance(archive_id, str)
                    or not _valid_passphrase(passphrase)
                    or type(replace) is not bool
                    or type(local_http) is not bool
                ):
                    return _response({"error": "invalid_request"}, 400)
                assert isinstance(passphrase, str)
                return self._status(
                    await vault.async_restore_archive(
                        user_id,
                        passphrase,
                        transport,
                        archive_id,
                        replace=replace,
                        local_http=local_http,
                    ),
                    transport,
                )

            if action == "change_passphrase" and data.keys() == {
                "action",
                "current",
                "new",
                "confirm",
            }:
                current, new = data["current"], data["new"]
                if not _valid_passphrase(current) or not _valid_passphrase(new):
                    return _response({"error": "invalid_passphrase"}, 400)
                if new != data["confirm"]:
                    return _response({"error": "passphrase_mismatch"}, 400)
                assert isinstance(current, str) and isinstance(new, str)
                return self._status(
                    await vault.async_change_passphrase(
                        user_id, current, new, transport
                    ),
                    transport,
                )

            if action == "set_idle" and data.keys() == {"action", "minutes"}:
                minutes = data["minutes"]
                if type(minutes) is int and minutes in IDLE_MINUTES:
                    return self._status(
                        await vault.async_set_idle(user_id, minutes, transport),
                        transport,
                    )

            if action == "set_language" and data.keys() == {"action", "language"}:
                language = data["language"]
                if isinstance(language, str) and language in PANEL_LANGUAGES:
                    return self._status(
                        await vault.async_set_language(user_id, transport, language),
                        transport,
                    )

            if action == "set_osm_consent" and data.keys() == {"action", "allow_osm"}:
                allowed = data["allow_osm"]
                if isinstance(allowed, bool):
                    return self._status(
                        await vault.async_set_osm_consent(user_id, transport, allowed),
                        transport,
                    )

            if action == "set_map_framing" and data.keys() == {
                "action",
                "radius_km",
                "fit",
            }:
                radius, fit = data["radius_km"], data["fit"]
                if (
                    type(radius) is int
                    and 1 <= radius <= 1000
                    and isinstance(fit, bool)
                ):
                    return self._status(
                        await vault.async_set_map_framing(
                            user_id, transport, radius, fit
                        ),
                        transport,
                    )

            if action == "set_map_quality" and data.keys() == {"action", "quality"}:
                quality = data["quality"]
                if isinstance(quality, str) and quality in MAP_QUALITY_LEVELS:
                    return self._status(
                        await vault.async_set_map_quality(user_id, transport, quality),
                        transport,
                    )

            if action == "set_heatmap_style" and data.keys() == {
                "action",
                "start",
                "end",
                "steps",
            }:
                style = parse_heatmap_style(data["start"], data["end"], data["steps"])
                if style is not None:
                    return self._status(
                        await vault.async_set_heatmap_style(user_id, transport, style),
                        transport,
                    )

            if action == "set_planner_layers":
                layers = parse_planner_layers(
                    {key: value for key, value in data.items() if key != "action"}
                )
                if layers is not None:
                    return self._status(
                        await vault.async_set_planner_layers(
                            user_id, transport, layers
                        ),
                        transport,
                    )

            if action == "set_planner_active" and data.keys() == {"action", "active"}:
                active = data["active"]
                if isinstance(active, bool):
                    return self._status(
                        await vault.async_set_planner_active(
                            user_id, transport, active
                        ),
                        transport,
                    )

            if action == "set_top_speed_limit" and data.keys() == {
                "action",
                "limit_kmh",
                "enabled",
            }:
                limit, enabled = data["limit_kmh"], data["enabled"]
                if valid_top_speed_limit(limit) and isinstance(enabled, bool):
                    return self._status(
                        await vault.async_set_top_speed_limit(
                            user_id, transport, limit, enabled
                        ),
                        transport,
                    )

            if action == "set_road_matching" and data.keys() == {"action", "enabled"}:
                enabled = data["enabled"]
                if isinstance(enabled, bool):
                    return self._status(
                        await vault.async_set_road_matching(
                            user_id, transport, enabled
                        ),
                        transport,
                    )

            if action == "set_road_profile" and data.keys() == {"action", "profile"}:
                profile = data["profile"]
                if isinstance(profile, str) and profile in ROAD_PROFILES:
                    return self._status(
                        await vault.async_set_road_matching(
                            user_id, transport, profile=profile
                        ),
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


def _import_choices(encoded: str) -> ImportChoices:
    """Validate bounded client metadata supplied alongside the raw upload."""
    if len(encoded) > 7000:
        raise ValueError
    data = json.loads(unquote(encoded, errors="strict"))
    if not isinstance(data, dict) or data.keys() - {
        "category",
        "new_category",
        "profile",
        "overrides",
        "attach_to",
    }:
        raise ValueError
    if "attach_to" in data:
        raw_targets = data["attach_to"]
        if (
            data.keys() != {"attach_to"}
            or not isinstance(raw_targets, list)
            or not (1 <= len(raw_targets) <= MAX_TCX_ACTIVITIES)
        ):
            raise ValueError
        targets = [_activity_id(target) for target in raw_targets]
        if None in targets or len(set(targets)) != len(targets):
            raise ValueError
        return ImportChoices(
            attach_to=tuple(target for target in targets if target is not None)
        )
    category, new_name, profile = (
        data.get("category"),
        data.get("new_category"),
        data.get("profile"),
    )
    if category is not None and _activity_id(category) is None:
        raise ValueError
    if new_name is not None and (
        category is not None
        or not isinstance(new_name, str)
        or not new_name.strip()
        or len(new_name) > 100
        or not new_name.isprintable()
    ):
        raise ValueError
    profiles = (*ROAD_PROFILES, "pending", "never")
    if profile is not None and profile not in profiles:
        raise ValueError
    raw_overrides = data.get("overrides", {})
    if not isinstance(raw_overrides, dict) or len(raw_overrides) > MAX_TCX_ACTIVITIES:
        raise ValueError
    overrides: dict[int, dict[str, str | None]] = {}
    for key, choice in raw_overrides.items():
        if (
            not key.isascii()
            or not key.isdecimal()
            or len(key) > 2
            or int(key) >= MAX_TCX_ACTIVITIES
            or key != str(int(key))
            or not isinstance(choice, dict)
            or choice.keys() - {"category", "profile"}
            or (
                "category" in choice
                and choice["category"] is not None
                and _activity_id(choice["category"]) is None
            )
            or ("profile" in choice and choice["profile"] not in profiles)
        ):
            raise ValueError
        overrides[int(key)] = choice
    return ImportChoices(category, new_name, profile, overrides)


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
        archive = (
            filename.casefold().endswith(".zip") and request.path == self._preview_url
        )
        max_bytes = MAX_ARCHIVE_BYTES if archive else MAX_GPX_BYTES
        if length > max_bytes:
            return _response(
                {"error": "archiveTooLarge" if archive else "import_too_large"}, 413
            )
        year_tag = request.headers.get("X-TrackAtlas-Tag-By-Year")
        if year_tag is not None and (
            year_tag != "true" or request.path == self._preview_url
        ):
            return _response({"error": "invalid_request"}, 400)
        display_name = None
        if (
            encoded_name := request.headers.get("X-TrackAtlas-Activity-Name")
        ) is not None:
            try:
                display_name = unquote(encoded_name, errors="strict").strip()
            except UnicodeError:
                return _response({"error": "invalid_request"}, 400)
            if (
                request.path == self._preview_url
                or not display_name
                or len(display_name) > 255
                or not display_name.isprintable()
            ):
                return _response({"error": "invalid_request"}, 400)
        choices = None
        if (
            encoded_choices := request.headers.get("X-TrackAtlas-Import-Choices")
        ) is not None:
            if request.path == self._preview_url:
                return _response({"error": "invalid_request"}, 400)
            try:
                choices = _import_choices(encoded_choices)
                if choices.attach_to and (
                    year_tag is not None or display_name is not None
                ):
                    raise ValueError
            except ValueError, RecursionError:
                return _response({"error": "invalid_request"}, 400)
        if self._active_uploads >= MAX_ACTIVE_UPLOADS:
            return _response({"error": "import_busy"}, 429)
        self._active_uploads += 1
        # The HA-owned task keeps the DB operation and its lock alive if the
        # browser disconnects during the executor job.
        task = request.app[KEY_HASS].async_create_task(
            self._upload(
                request, filename, length, year_tag == "true", display_name, choices
            )
        )
        return await asyncio.shield(task)

    async def _upload(
        self,
        request: web.Request,
        filename: str,
        length: int,
        tag_by_year: bool,
        display_name: str | None,
        choices: ImportChoices | None,
    ) -> web.Response:
        async def read_body() -> bytes:
            async with asyncio.timeout(15):
                return await request.content.readexactly(length)

        imported: list[str] | None = (
            []
            if choices is not None or filename.casefold().endswith((".tcx", ".fit"))
            else None
        )
        try:
            vault = await _vault(request)
            result = await vault.async_upload_gpx(
                request[KEY_HASS_USER].id,
                _classify_transport(request),
                filename,
                read_body,
                preview=request.path == self._preview_url,
                tag_by_year=tag_by_year,
                display_name=display_name,
                choices=choices,
                imported=imported,
            )
        except VaultError as error:
            return _response({"error": error.code}, error.status)
        except asyncio.IncompleteReadError, ConnectionError, TimeoutError:
            return _response({"error": "import_interrupted"}, 400)
        finally:
            self._active_uploads -= 1
        if isinstance(result, ImportResult):
            return _response(
                {
                    "result": result,
                    **({"activity_ids": imported} if imported is not None else {}),
                },
                201
                if result in (ImportResult.IMPORTED, ImportResult.ATTACHED)
                else 200,
            )
        return _response({"preview": result})


async def _read_json(request: web.Request, limit: int) -> dict[str, object] | None:
    """Read a bounded JSON object without disk staging."""
    length = request.content_length
    if (
        length is None
        or not 0 < length <= limit
        or request.content_type != "application/json"
        or "Content-Encoding" in request.headers
    ):
        return None
    try:
        async with asyncio.timeout(5):
            data = json.loads(await request.content.readexactly(length))
    except ValueError, RecursionError, asyncio.IncompleteReadError, TimeoutError:
        return None
    return data if isinstance(data, dict) else None


def _activity_id(value: object) -> str | None:
    return (
        value if isinstance(value, str) and fullmatch(r"[a-f0-9]{32}", value) else None
    )


async def _read_activity_id(request: web.Request) -> str | None:
    """Read one opaque activity ID from a bounded request body."""
    data = await _read_json(request, 128)
    return (
        _activity_id(data["id"]) if data is not None and data.keys() == {"id"} else None
    )


def _editable_text(value: object, limit: int) -> bool:
    return (
        isinstance(value, str)
        and len(value) <= limit
        and "\x00" not in value
        and all(not "\ud800" <= char <= "\udfff" for char in value)
    )


def _parse_metadata(data: dict[str, object]) -> ActivityMetadata | None:
    if data.keys() - {"associations"} != {
        "id",
        "name",
        "notes",
        "rating",
        "favorite",
        "date_override",
        "revision",
    }:
        return None
    name = data["name"]
    notes = data["notes"]
    rating = data["rating"]
    favorite = data["favorite"]
    date_override = data["date_override"]
    revision = data["revision"]
    if (
        not isinstance(name, str)
        or not name.strip()
        or not _editable_text(name, 255)
        or (
            notes is not None
            and (not isinstance(notes, str) or not _editable_text(notes, 2000))
        )
        or (rating is not None and (type(rating) is not int or not 1 <= rating <= 5))
        or not isinstance(favorite, bool)
        or type(revision) is not int
        or not 1 <= revision < 2**53 - 1
    ):
        return None
    if date_override is not None:
        if not isinstance(date_override, str) or not fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}", date_override
        ):
            return None
        try:
            date.fromisoformat(date_override)
        except ValueError:
            return None
    metadata: ActivityMetadata = {
        "name": name.strip(),
        "notes": notes or None,
        "rating": rating,
        "favorite": favorite,
        "date_override": date_override,
        "revision": revision,
    }

    if "associations" in data:
        links = _parse_activity_links(data["associations"])
        if links is None:
            return None
        metadata["associations"] = links
    return metadata


def _parse_activity_links(
    raw: object, limit: int = MAX_ACTIVITY_LINKS
) -> dict[str, list[str]] | None:
    if not isinstance(raw, dict) or raw.keys() != set(ClassificationKind):
        return None
    links: dict[str, list[str]] = {}
    for kind in ClassificationKind:
        values = raw[kind]
        if not isinstance(values, list) or len(values) > limit:
            return None
        ids: list[str] = []
        for value in values:
            item_id = _activity_id(value)
            if item_id is None:
                return None
            ids.append(item_id)
        if len(set(ids)) != len(ids):
            return None
        links[kind.value] = ids
    return links


class PosterStylesView(HomeAssistantView):
    """Manage named styles in the authenticated owner's encrypted vault."""

    url = "/api/trackatlas/poster-styles"
    name = "api:trackatlas:poster-styles"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        data = await _read_json(request, 8192)
        if data is None:
            return _response({"error": "invalid_request"}, 400)
        action = data.get("action")
        name = data.get("name", "")
        settings = data.get("settings")
        overwrite = data.get("overwrite", False)
        if (
            not isinstance(action, str)
            or not isinstance(name, str)
            or not isinstance(overwrite, bool)
        ):
            return _response({"error": "invalid_request"}, 400)
        if action == "list":
            valid = data.keys() == {"action"}
        else:
            valid = (
                name == name.strip()
                and 0 < len(name) <= MAX_NAME_LENGTH
                and "\x00" not in name
                and (
                    (action == "delete" and data.keys() == {"action", "name"})
                    or (
                        action == "save"
                        and data.keys() == {"action", "name", "settings", "overwrite"}
                        and valid_settings(settings)
                    )
                )
            )
        if not valid:
            return _response({"error": "invalid_request"}, 400)
        if settings is not None and not isinstance(settings, dict):
            return _response({"error": "invalid_request"}, 400)
        task = request.app[KEY_HASS].async_create_task(
            self._apply(request, action, name, settings, overwrite)
        )
        return await asyncio.shield(task)

    async def _apply(
        self,
        request: web.Request,
        action: str,
        name: str,
        settings: dict[str, object] | None,
        overwrite: bool,
    ) -> web.Response:
        try:
            vault = await _vault(request)
            result = await vault.async_poster_styles(
                request[KEY_HASS_USER].id,
                _classify_transport(request),
                action,
                name,
                settings,
                overwrite,
            )
            return _response({"result": result})
        except VaultError as error:
            return _response({"error": error.code}, error.status)


class ActivityMetadataView(HomeAssistantView):
    """Read and save editable fields of an activity in the caller's vault."""

    url = "/api/trackatlas/metadata"
    name = "api:trackatlas:metadata"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        activity_id = await _read_activity_id(request)
        if activity_id is None:
            return _response({"error": "metadata_invalid"}, 400)
        return await self._process(request, activity_id, None)

    async def put(self, request: web.Request) -> web.Response:
        data = await _read_json(request, 32 * 1024)
        if data is None or (activity_id := _activity_id(data.get("id"))) is None:
            return _response({"error": "metadata_invalid"}, 400)
        update = _parse_metadata(data)
        if update is None:
            return _response({"error": "metadata_invalid"}, 400)
        return await self._process(request, activity_id, update)

    async def _process(
        self, request: web.Request, activity_id: str, update: ActivityMetadata | None
    ) -> web.Response:
        # Keep the executor job and its vault lock alive on browser disconnect.
        task = request.app[KEY_HASS].async_create_task(
            self._apply(request, activity_id, update)
        )
        return await asyncio.shield(task)

    async def _apply(
        self, request: web.Request, activity_id: str, update: ActivityMetadata | None
    ) -> web.Response:
        try:
            vault = await _vault(request)
            metadata = await vault.async_activity_metadata(
                request[KEY_HASS_USER].id,
                _classify_transport(request),
                activity_id,
                update,
            )
            return _response(metadata if metadata is not None else {"result": "saved"})
        except VaultError as error:
            return _response({"error": error.code}, error.status)


class ClassificationsView(HomeAssistantView):
    """Manage labels inside the authenticated user's encrypted vault."""

    url = "/api/trackatlas/classifications"
    name = "api:trackatlas:classifications"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        include_last_used = request.query.get("include_last_used")
        if include_last_used not in (None, "1"):
            return _response({"error": "classification_invalid"}, 400)
        return await self._process(
            request, None, None, None, include_last_used=include_last_used == "1"
        )

    async def post(self, request: web.Request) -> web.Response:
        return await self._change(request, delete=False)

    async def delete(self, request: web.Request) -> web.Response:
        return await self._change(request, delete=True)

    async def _change(self, request: web.Request, *, delete: bool) -> web.Response:
        data = await _read_json(request, 16 * 1024)
        if not delete and data == {"action": "tag_years"}:
            task = request.app[KEY_HASS].async_create_task(self._tag_years(request))
            return await asyncio.shield(task)
        raw_kind = data.get("kind") if data is not None else None
        if (
            data is None
            or not isinstance(raw_kind, str)
            or raw_kind not in tuple(ClassificationKind)
        ):
            return _response({"error": "classification_invalid"}, 400)
        kind = ClassificationKind(raw_kind)
        raw_id = data.get("id")
        item_id = _activity_id(raw_id)
        if raw_id is not None and item_id is None:
            return _response({"error": "classification_invalid"}, 400)
        if delete:
            usage = data.get("confirmed_usage", 0)
            if (
                data.keys() - {"kind", "id", "confirmed_usage"}
                or item_id is None
                or type(usage) is not int
                or not 0 <= usage <= MAX_SOURCE_ROWID
            ):
                return _response({"error": "classification_invalid"}, 400)
            return await self._process(request, kind, item_id, None, usage)
        name = data.get("name")
        required = {"kind", "id", "name"}
        raw_color = data.get("color")
        color = category_color(raw_color)
        raw_icon = data.get("icon")
        icon = category_icon(raw_icon)
        if (
            not required <= data.keys() <= required | {"color", "icon"}
            or (
                "color" in data
                and (
                    kind != ClassificationKind.CATEGORY
                    or (raw_color is not None and color is None)
                )
            )
            or (
                "icon" in data
                and (
                    kind != ClassificationKind.CATEGORY
                    or (raw_icon is not None and icon is None)
                )
            )
            or not isinstance(name, str)
            or not name.strip()
            or not _editable_text(name, 100)
        ):
            return _response({"error": "classification_invalid"}, 400)
        return await self._process(
            request,
            kind,
            item_id,
            name,
            color=(color or "") if "color" in data else None,
            icon=(icon or "") if "icon" in data else None,
        )

    async def _tag_years(self, request: web.Request) -> web.Response:
        try:
            vault = await _vault(request)
            changed = await vault.async_add_year_tags(
                request[KEY_HASS_USER].id, _classify_transport(request)
            )
            return _response({"changed": changed})
        except VaultError as error:
            return _response({"error": error.code}, error.status)

    async def _process(
        self,
        request: web.Request,
        kind: ClassificationKind | None,
        item_id: str | None,
        name: str | None,
        confirmed_usage: int = 0,
        *,
        color: str | None = None,
        icon: str | None = None,
        include_last_used: bool = False,
    ) -> web.Response:
        task = request.app[KEY_HASS].async_create_task(
            self._apply(
                request,
                kind,
                item_id,
                name,
                confirmed_usage,
                color=color,
                icon=icon,
                include_last_used=include_last_used,
            )
        )
        return await asyncio.shield(task)

    async def _apply(
        self,
        request: web.Request,
        kind: ClassificationKind | None,
        item_id: str | None,
        name: str | None,
        confirmed_usage: int = 0,
        *,
        color: str | None = None,
        icon: str | None = None,
        include_last_used: bool = False,
    ) -> web.Response:
        try:
            vault = await _vault(request)
            result = await vault.async_classifications(
                request[KEY_HASS_USER].id,
                _classify_transport(request),
                kind,
                item_id,
                name,
                confirmed_usage,
                color=color,
                icon=icon,
                include_last_used=include_last_used,
            )
            if isinstance(result, list):
                return _response({"items": result})
            return _response(
                {"id": result} if result is not None else {"result": "deleted"}
            )
        except VaultError as error:
            return _response({"error": error.code}, error.status)


def _parse_bulk_edit(data: dict[str, object]) -> BulkClassificationEdit | None:
    common_keys = {"activities", "operation", "confirm"}
    groups: object
    if data.keys() == common_keys | {"kind", "labels"}:
        kind = data["kind"]
        if not isinstance(kind, str):
            return None
        groups = {kind: data["labels"]}
    elif data.keys() == common_keys | {"labels_by_kind"}:
        groups = data["labels_by_kind"]
    else:
        return None
    operation = data["operation"]
    confirm = data["confirm"]
    activities = data["activities"]
    if (
        not isinstance(operation, str)
        or operation not in tuple(BulkOperation)
        or type(confirm) is not bool
        or (operation != BulkOperation.ADD and not confirm)
        or not isinstance(activities, dict)
        or not 1 <= len(activities) <= MAX_BULK_ACTIVITIES
        or not isinstance(groups, dict)
        or not 1 <= len(groups) <= len(ClassificationKind)
    ):
        return None
    revisions: dict[str, int] = {}
    for value, revision in activities.items():
        activity_id = _activity_id(value)
        if (
            activity_id is None
            or type(revision) is not int
            or not 1 <= revision < 2**53 - 1
        ):
            return None
        revisions[activity_id] = revision
    labels_by_kind: dict[ClassificationKind, set[str]] = {}
    for kind, labels in groups.items():
        if (
            not isinstance(kind, str)
            or kind not in tuple(ClassificationKind)
            or not isinstance(labels, list)
            or len(labels) > MAX_ACTIVITY_LINKS
            or (not labels and operation != BulkOperation.REPLACE)
        ):
            return None
        label_ids: set[str] = set()
        for value in labels:
            label_id = _activity_id(value)
            if label_id is None or label_id in label_ids:
                return None
            label_ids.add(label_id)
        labels_by_kind[ClassificationKind(kind)] = label_ids
    return {
        "activities": revisions,
        "operation": BulkOperation(operation),
        "labels_by_kind": labels_by_kind,
    }


class BulkActivityView(HomeAssistantView):
    """Apply classification changes to a reviewed set of vault activities."""

    url = "/api/trackatlas/bulk-classifications"
    name = "api:trackatlas:bulk-classifications"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        data = await _read_json(request, MAX_BULK_REQUEST_BYTES)
        edit = _parse_bulk_edit(data) if data is not None else None
        if edit is None:
            return _response({"error": "bulk_invalid"}, 400)
        task = request.app[KEY_HASS].async_create_task(self._apply(request, edit))
        return await asyncio.shield(task)

    async def _apply(
        self, request: web.Request, edit: BulkClassificationEdit
    ) -> web.Response:
        try:
            vault = await _vault(request)
            changed = await vault.async_bulk_activity_links(
                request[KEY_HASS_USER].id, _classify_transport(request), edit
            )
            return _response({"changed": changed})
        except VaultError as error:
            return _response({"error": error.code}, error.status)


def _optional_date(value: object) -> date | None:
    if value is None:
        return None
    if not isinstance(value, str) or not fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value
    ):
        raise ValueError
    return date.fromisoformat(value)


def _parse_filters(
    data: dict[str, object], *, allow_speed: bool = False
) -> ActivityFilters | None:
    required = {
        "search",
        "groups",
        "missing",
        "rating",
        "favorite",
        "period",
        "anchor",
        "start",
        "end",
    }
    allowed = required | {"rating_range"}
    if allow_speed:
        allowed.add("speed_range")
    if not required <= data.keys() <= allowed:
        return None
    search, missing, rating, favorite, period = (
        data["search"],
        data["missing"],
        data["rating"],
        data["favorite"],
        data["period"],
    )
    if (
        not isinstance(search, str)
        or not _editable_text(search, 255)
        or not isinstance(missing, list)
        or len(missing) > len(ClassificationKind)
        or any(
            not isinstance(kind, str) or kind not in tuple(ClassificationKind)
            for kind in missing
        )
        or (
            rating is not None
            and rating != "unrated"
            and (type(rating) is not int or not 1 <= rating <= 5)
        )
        or not isinstance(favorite, bool)
        or not isinstance(period, str)
        or period not in ("all", "undated", "day", "week", "month", "year", "custom")
    ):
        return None
    links = _parse_activity_links(data["groups"], MAX_CLASSIFICATIONS)
    if links is None:
        return None
    try:
        anchor, start, end = (
            _optional_date(data["anchor"]),
            _optional_date(data["start"]),
            _optional_date(data["end"]),
        )
    except ValueError:
        return None
    if period == "custom" and (start is None or end is None or start > end):
        return None
    filters: ActivityFilters = {
        "search": search.strip(),
        "groups": {ClassificationKind(kind): links[kind] for kind in links},
        "missing": {ClassificationKind(kind) for kind in missing},
        "rating": rating,
        "favorite": favorite,
        "period": period,
        "anchor": anchor,
        "start": start,
        "end": end,
    }
    if "rating_range" in data:
        bounds = data["rating_range"]
        if (
            not isinstance(bounds, list)
            or len(bounds) != 2
            or any(type(value) is not int for value in bounds)
            or not 0 <= bounds[0] <= bounds[1] <= 5
        ):
            return None
        filters["rating_range"] = (bounds[0], bounds[1])
    if "speed_range" in data:
        speeds = data["speed_range"]
        if (
            not isinstance(speeds, list)
            or len(speeds) != 2
            or any(type(value) is not int for value in speeds)
            or not 0 <= speeds[0] <= speeds[1] <= 2**53 - 1
        ):
            return None
        filters["speed_range"] = (speeds[0], speeds[1])
    return filters


def _parse_filter_cursor(
    value: object, recorded_calendar: bool
) -> tuple[int, int, int] | None:
    if value is None:
        return None
    rank_pattern = r"-?[0-9]{1,6}" if recorded_calendar else r"[01]"
    if not isinstance(value, str) or not fullmatch(
        rank_pattern + r":-?[0-9]{1,18}:[0-9]{1,19}", value
    ):
        raise ValueError
    rank, stamp, row_id = (int(part) for part in value.split(":"))
    if not 0 < row_id <= MAX_SOURCE_ROWID:
        raise ValueError
    if recorded_calendar and rank:
        year, month = divmod(-rank, 100)
        if not (1 <= year <= 9999 and 1 <= month <= 12):
            raise ValueError
    return rank, stamp, row_id


class UsageReportView(HomeAssistantView):
    """Generate an authenticated classification usage report on demand."""

    url = "/api/trackatlas/usage-report"
    name = "api:trackatlas:usage-report"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        data = await _read_json(request, MAX_REQUEST_BYTES)
        required = {"mode", "kind", "category", "tag", "period"}
        if (
            data is None
            or not required <= data.keys()
            or data.keys() - required - {"equipment", "metric"}
        ):
            return _response({"error": "filters_invalid"}, 400)
        mode, kind = data["mode"], data["kind"]
        category, tag, period = data["category"], data["tag"], data["period"]
        equipment = data.get("equipment")
        metric = data.get("metric")
        if (
            mode not in ("year", "month")
            or kind not in ("equipment", "tag", "highlights")
            or (
                kind == "highlights"
                and (
                    mode != "year"
                    or period == "all"
                    or category is not None
                    or tag is not None
                    or equipment is not None
                    or metric not in ("distance", "speed", "duration", "elevation")
                )
            )
            or (kind != "highlights" and metric is not None)
            or (category is not None and _activity_id(category) is None)
            or (tag is not None and _activity_id(tag) is None)
            or (equipment is not None and _activity_id(equipment) is None)
            or (
                period is not None
                and (
                    not isinstance(period, str)
                    or (
                        not (mode == "year" and period == "all")
                        and (
                            not fullmatch(
                                r"[0-9]{4}"
                                if mode == "year"
                                else r"[0-9]{4}-(0[1-9]|1[0-2])",
                                period,
                            )
                            or period.startswith("0000")
                        )
                    )
                )
            )
        ):
            return _response({"error": "filters_invalid"}, 400)
        task = request.app[KEY_HASS].async_create_task(
            self._report(
                request,
                mode,
                kind,
                _activity_id(category) if category is not None else None,
                _activity_id(tag) if tag is not None else None,
                period,
                _activity_id(equipment) if equipment is not None else None,
                cast(HighlightMetric | None, metric),
            )
        )
        return await asyncio.shield(task)

    async def _report(
        self,
        request: web.Request,
        mode: ReportMode,
        kind: ReportKind,
        category: str | None,
        tag: str | None,
        period: str | None,
        equipment: str | None,
        metric: HighlightMetric | None,
    ) -> web.Response:
        try:
            vault = await _vault(request)
            report = await vault.async_usage_report(
                request[KEY_HASS_USER].id,
                _classify_transport(request),
                mode,
                kind,
                category,
                tag,
                period,
                equipment,
                metric,
            )
            return _response(report)
        except VaultError as error:
            return _response({"error": error.code}, error.status)


class ActivityListView(HomeAssistantView):
    """Filter activities through a small authenticated, non-cacheable request."""

    url = "/api/trackatlas/activity-list"
    name = "api:trackatlas:activity-list"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        data = await _read_json(request, 12 * 1024)
        if (
            data is None
            or not {"filters", "before"}
            <= data.keys()
            <= {"filters", "before", "include_map", "recorded_calendar"}
            or not isinstance(data.get("include_map", False), bool)
            or not isinstance(data.get("recorded_calendar", False), bool)
            or not isinstance(data["filters"], dict)
        ):
            return _response({"error": "filters_invalid"}, 400)
        filters = _parse_filters(data["filters"], allow_speed=True)
        recorded_calendar = data.get("recorded_calendar") is True
        try:
            cursor = _parse_filter_cursor(data["before"], recorded_calendar)
        except ValueError:
            return _response({"error": "filters_invalid"}, 400)
        if filters is None:
            return _response({"error": "filters_invalid"}, 400)
        task = request.app[KEY_HASS].async_create_task(
            self._list(
                request,
                filters,
                cursor,
                data.get("include_map") is True,
                recorded_calendar,
            )
        )
        return await asyncio.shield(task)

    async def _list(
        self,
        request: web.Request,
        filters: ActivityFilters,
        cursor: tuple[int, int, int] | None,
        include_map: bool,
        recorded_calendar: bool,
    ) -> web.Response:
        try:
            vault = await _vault(request)
            page = await vault.async_filter_activities(
                request[KEY_HASS_USER].id,
                _classify_transport(request),
                filters,
                cursor,
                include_map,
                recorded_calendar,
            )
            return _response(page)
        except VaultError as error:
            return _response({"error": error.code}, error.status)


def _parse_bulk_delete(data: dict[str, object] | None) -> BulkDeleteRequest | None:
    if data is None:
        return None
    if data.keys() == {"activities", "confirm"} and data["confirm"] is True:
        rows = data["activities"]
        if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_BULK_ACTIVITIES:
            return None
        targets = {}
        for row in rows:
            if not isinstance(row, dict) or row.keys() != {"id", "revision"}:
                return None
            activity_id = _activity_id(row["id"])
            revision = row["revision"]
            if (
                activity_id is None
                or activity_id in targets
                or type(revision) is not int
                or not 0 < revision <= MAX_SOURCE_ROWID
            ):
                return None
            targets[activity_id] = revision
        return {"activities": targets, "filters": None, "token": None}
    token = None
    if data.keys() == {"filters", "token", "confirm"} and data["confirm"] is True:
        provided = data["token"]
        if not isinstance(provided, str) or not fullmatch(r"[a-f0-9]{64}", provided):
            return None
        token = provided
    elif data.keys() != {"filters"}:
        return None
    filters = (
        _parse_filters(data["filters"]) if isinstance(data["filters"], dict) else None
    )
    if filters is None:
        return None
    return {"activities": None, "filters": filters, "token": token}


class ActivityBulkDeleteView(HomeAssistantView):
    """Review or delete a selection inside the authenticated unlocked vault."""

    url = "/api/trackatlas/bulk-delete"
    name = "api:trackatlas:bulk-delete"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        data = await _read_json(request, MAX_BULK_REQUEST_BYTES)
        selection = _parse_bulk_delete(data)
        if selection is None:
            return _response({"error": "delete_invalid"}, 400)
        task = request.app[KEY_HASS].async_create_task(self._apply(request, selection))
        return await asyncio.shield(task)

    async def _apply(
        self, request: web.Request, selection: BulkDeleteRequest
    ) -> web.Response:
        try:
            vault = await _vault(request)
            deleted = await vault.async_bulk_delete(
                request[KEY_HASS_USER].id, _classify_transport(request), selection
            )
            return _response(deleted)
        except VaultError as error:
            return _response({"error": error.code}, error.status)


def _parse_map_detail(value: object) -> MapDetail | None:
    if not isinstance(value, list) or len(value) not in (3, 4):
        return None
    latitude, longitude, radius = value[:3]
    if (
        type(latitude) not in (int, float)
        or type(longitude) not in (int, float)
        or type(radius) not in (int, float)
        or not -90 <= latitude <= 90
        or not -180 <= longitude <= 180
        or not 0.1 <= radius <= 40_000
    ):
        return None
    # Accept the previous panel's three-value request during frontend upgrades.
    tolerance = value[3] if len(value) == 4 else radius * 1000 / 512
    if type(tolerance) not in (int, float) or not 0.01 <= tolerance <= 100_000:
        return None
    return latitude, longitude, radius, tolerance


class ActivityMapView(HomeAssistantView):
    """Serve the filtered library's bounded, zoom-simplified route or heatmap layer."""

    url = "/api/trackatlas/activity-map"
    name = "api:trackatlas:activity-map"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        data = await _read_json(request, 32 * 1024)
        focus_activity_id = (
            _activity_id(data.get("focus_activity_id"))
            if data is not None and "focus_activity_id" in data
            else None
        )
        if (
            data is None
            or not {"filters", "mode"}
            <= data.keys()
            <= {
                "filters",
                "mode",
                "view",
                "detail",
                "speed_bounds",
                "date_months",
                "focus_activity_id",
            }
            or (
                "focus_activity_id" in data
                and (
                    focus_activity_id is None
                    or data["mode"] != "routes"
                    or data.get("view") is not None
                    or data.get("speed_bounds") is True
                    or data.get("date_months") is True
                )
            )
            or ("speed_bounds" in data and data["speed_bounds"] is not True)
            or ("date_months" in data and data["date_months"] is not True)
            or (data.get("speed_bounds") and data.get("date_months"))
            or (
                (data.get("speed_bounds") or data.get("date_months"))
                and ("view" in data or "detail" in data)
            )
            or data.get("view") not in (None, "restore", "remember")
            or data["mode"] not in ("routes", "heatmap")
            or not isinstance(data["filters"], dict)
            or (filters := _parse_filters(data["filters"], allow_speed=True)) is None
        ):
            return _response({"error": "filters_invalid"}, 400)
        detail = _parse_map_detail(data.get("detail"))
        if "detail" in data and detail is None:
            return _response({"error": "filters_invalid"}, 400)
        task = request.app[KEY_HASS].async_create_task(
            self._map(
                request,
                filters,
                data["mode"] == "heatmap",
                restore=data.get("view") == "restore",
                remember=data.get("view") == "remember",
                detail=detail,
                speed_bounds=data.get("speed_bounds") is True,
                date_months=data.get("date_months") is True,
                focus_activity_id=focus_activity_id,
            )
        )
        return await asyncio.shield(task)

    async def _map(
        self,
        request: web.Request,
        filters: ActivityFilters,
        heatmap: bool,
        *,
        restore: bool,
        remember: bool,
        detail: MapDetail | None,
        speed_bounds: bool,
        date_months: bool,
        focus_activity_id: str | None,
    ) -> web.Response:
        try:
            vault = await _vault(request)
            result = await vault.async_library_map(
                request[KEY_HASS_USER].id,
                _classify_transport(request),
                filters,
                heatmap,
                restore=restore,
                remember=remember,
                detail=detail,
                speed_bounds=speed_bounds,
                date_months=date_months,
                focus_activity_id=focus_activity_id,
            )
            if focus_activity_id is not None:
                speed_no_match = result.pop("_speed_no_match", False)
                focus_matched = result.pop("_focus_matched", False)
                if focus_matched is not True:
                    if speed_no_match is True:
                        return _response({"error": "speed_no_match"}, 400)
                    return _response({"error": "filters_invalid"}, 400)
            return _response(result)
        except VaultError as error:
            return _response({"error": error.code}, error.status)


class RoadMatchingView(HomeAssistantView):
    """Match one explicitly selected activity against the host-local service."""

    url = "/api/trackatlas/road-match"
    name = "api:trackatlas:road-match"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        if set(request.query) - {"after", "id"}:
            return _response({"error": "invalid_request"}, 400)
        after = request.query.get("after", "")
        activity_id = request.query.get("id")
        if (after and not _activity_id(after)) or (
            activity_id is not None and (after or not _activity_id(activity_id))
        ):
            return _response({"error": "invalid_request"}, 400)
        task = request.app[KEY_HASS].async_create_task(
            self._read_queue(request, after, activity_id)
        )
        return await asyncio.shield(task)

    async def _read_queue(
        self, request: web.Request, after: str, activity_id: str | None
    ) -> web.Response:
        try:
            vault = await _vault(request)
            owner, transport = request[KEY_HASS_USER].id, _classify_transport(request)
            if activity_id:
                result = await vault.async_road_preference(
                    owner, transport, activity_id
                )
                return _response({"profile": result})
            return _response(await vault.async_road_queue(owner, transport, after))
        except VaultError as error:
            return _response({"error": error.code}, error.status)

    async def put(self, request: web.Request) -> web.Response:
        data = await _read_json(request, 48_000)
        if (
            data is None
            or data.keys() != {"ids", "profile"}
            or not isinstance(ids := data["ids"], list)
            or not 1 <= len(ids) <= 1000
            or not isinstance(profile := data["profile"], str)
            or profile not in (*ROAD_PROFILES, "pending", "never")
        ):
            return _response({"error": "invalid_request"}, 400)
        parsed_ids = [_activity_id(value) for value in ids]
        if None in parsed_ids or len(set(parsed_ids)) != len(parsed_ids):
            return _response({"error": "invalid_request"}, 400)
        task = request.app[KEY_HASS].async_create_task(
            self._set_profiles(
                request, [value for value in parsed_ids if value], profile
            )
        )
        return await asyncio.shield(task)

    async def _set_profiles(
        self, request: web.Request, ids: list[str], profile: str
    ) -> web.Response:
        try:
            vault = await _vault(request)
            await vault.async_set_road_preferences(
                request[KEY_HASS_USER].id, _classify_transport(request), ids, profile
            )
            return _response({"result": "saved"})
        except VaultError as error:
            return _response({"error": error.code}, error.status)

    async def post(self, request: web.Request) -> web.Response:
        data = await _read_json(request, MAX_REQUEST_BYTES)
        if (
            data is None
            or data.keys() != {"id", "profile"}
            or (activity_id := _activity_id(data["id"])) is None
            or not isinstance(profile := data["profile"], str)
            or profile not in ROAD_PROFILES
        ):
            return _response({"error": "invalid_request"}, 400)
        task = request.app[KEY_HASS].async_create_task(
            self._match(request, activity_id, profile)
        )
        return await asyncio.shield(task)

    async def _match(
        self, request: web.Request, activity_id: str, profile: str
    ) -> web.Response:
        try:
            vault = await _vault(request)
            outcome = await vault.async_match_activity(
                request[KEY_HASS_USER].id,
                _classify_transport(request),
                activity_id,
                profile,
            )
            return _response({"result": outcome})
        except VaultError as error:
            return _response({"error": error.code}, error.status)


class GPXFilesView(HomeAssistantView):
    """List saved activities, calculate metrics, and delete confirmed activities."""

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
        """Calculate activity metrics or read its speed summary."""
        data = await _read_json(request, 128)
        if data is None or (activity_id := _activity_id(data.get("id"))) is None:
            return _response({"error": "invalid_request"}, 400)
        if data.keys() == {"id", "poster"} and data["poster"] is True:
            task = request.app[KEY_HASS].async_create_task(
                self._poster(request, activity_id)
            )
            return await asyncio.shield(task)
        if data.keys() == {"id", "detail"} and data["detail"] is True:
            task = request.app[KEY_HASS].async_create_task(
                self._detail(request, activity_id)
            )
            return await asyncio.shield(task)
        include_gradient = (
            data.keys() == {"id", "speed", "gradient"}
            and data["speed"] is True
            and data["gradient"] is True
        )
        speed_only = include_gradient or (
            data.keys() == {"id", "speed"} and data["speed"] is True
        )
        if not speed_only and not include_gradient and data.keys() != {"id"}:
            return _response({"error": "invalid_request"}, 400)
        task = request.app[KEY_HASS].async_create_task(
            self._calculate_metrics(request, activity_id, speed_only, include_gradient)
        )
        return await asyncio.shield(task)

    async def _detail(self, request: web.Request, activity_id: str) -> web.Response:
        try:
            vault = await _vault(request)
            return _response(
                await vault.async_activity_detail(
                    request[KEY_HASS_USER].id,
                    _classify_transport(request),
                    activity_id,
                )
            )
        except VaultError as error:
            return _response({"error": error.code}, error.status)

    async def _poster(self, request: web.Request, activity_id: str) -> web.Response:
        try:
            vault = await _vault(request)
            return _response(
                await vault.async_poster_activity(
                    request[KEY_HASS_USER].id,
                    _classify_transport(request),
                    activity_id,
                )
            )
        except VaultError as error:
            return _response({"error": error.code}, error.status)

    async def delete(self, request: web.Request) -> web.Response:
        """Require confirmation and the revision reviewed by the owner."""
        data = await _read_json(request, 256)
        if (
            data is None
            or data.keys() != {"id", "revision", "confirm"}
            or data["confirm"] is not True
            or (activity_id := _activity_id(data["id"])) is None
            or type(revision := data["revision"]) is not int
            or not 1 <= revision < 2**53 - 1
        ):
            return _response({"error": "delete_invalid"}, 400)
        task = request.app[KEY_HASS].async_create_task(
            self._delete(request, activity_id, revision)
        )
        return await asyncio.shield(task)

    async def _delete(
        self, request: web.Request, activity_id: str, revision: int
    ) -> web.Response:
        try:
            vault = await _vault(request)
            await vault.async_delete_activity(
                request[KEY_HASS_USER].id,
                _classify_transport(request),
                activity_id,
                revision,
            )
            return _response({"result": "deleted"})
        except VaultError as error:
            return _response({"error": error.code}, error.status)

    async def _calculate_metrics(
        self,
        request: web.Request,
        activity_id: str,
        speed_only: bool,
        include_gradient: bool,
    ) -> web.Response:
        try:
            vault = await _vault(request)
            user_id = request[KEY_HASS_USER].id
            transport = _classify_transport(request)
            if speed_only:
                return _response(
                    await vault.async_activity_speeds(
                        user_id,
                        transport,
                        activity_id,
                        include_gradient=include_gradient,
                    )
                )
            await vault.async_calculate_activity_metrics(
                user_id, transport, activity_id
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
        data = await _read_json(request, 128)
        if data is None or data.keys() not in ({"id"}, {"id", "source_id"}):
            return _response({"error": "invalid_request"}, 400)
        activity_id = _activity_id(data["id"])
        source_id = _activity_id(data.get("source_id"))
        if activity_id is None or ("source_id" in data and source_id is None):
            return _response({"error": "invalid_request"}, 400)
        if self._active_exports >= 2:
            return _response({"error": "export_busy"}, 429)
        self._active_exports += 1
        # The task must own the connection mutex even if the request is cancelled.
        task = request.app[KEY_HASS].async_create_task(
            self._export(request, activity_id, source_id)
        )
        return await asyncio.shield(task)

    async def _export(
        self, request: web.Request, activity_id: str, source_id: str | None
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
                source_id,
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


class _BackupProgress:
    """Keep transient, owner-scoped progress shared with the executor thread."""

    def __init__(self, owner: str, *, local_http: bool = False) -> None:
        self.owner = owner
        self.local_http = local_http
        self._lock = Lock()
        self._state: tuple[str, int, int] = ("starting", 0, 0)

    def update(self, phase: str, completed: int, total: int) -> None:
        with self._lock:
            self._state = (phase, completed, total)

    def read(self) -> tuple[str, int, int]:
        with self._lock:
            return self._state


class VaultBackupExportView(HomeAssistantView):
    """Stream an explicitly requested encrypted vault snapshot."""

    url = "/api/trackatlas/backup/export"
    name = "api:trackatlas:backup:export"
    requires_auth = True

    def __init__(self) -> None:
        self._active_exports = 0
        self._progress: dict[str, _BackupProgress] = {}

    async def post(self, request: web.Request) -> web.StreamResponse:
        data = await _read_json(request, MAX_REQUEST_BYTES)
        if (
            data is None
            or data.keys() not in ({"passphrase"}, {"passphrase", "progress_id"})
            or not _valid_passphrase(data["passphrase"])
            or (
                "progress_id" in data
                and (
                    not isinstance(data["progress_id"], str)
                    or not fullmatch(r"[0-9a-f]{32}", data["progress_id"])
                )
            )
        ):
            return _response({"error": "invalid_request"}, 400)
        if self._active_exports >= 2:
            return _response({"error": "export_busy"}, 429)
        progress_id = data.get("progress_id")
        assert progress_id is None or isinstance(progress_id, str)
        if progress_id is not None and progress_id in self._progress:
            return _response({"error": "export_busy"}, 429)
        progress = _BackupProgress(request[KEY_HASS_USER].id)
        if progress_id is not None:
            self._progress[progress_id] = progress
        self._active_exports += 1
        assert isinstance(data["passphrase"], str)
        task = request.app[KEY_HASS].async_create_task(
            self._export(request, data["passphrase"], progress_id, progress)
        )
        return await asyncio.shield(task)

    async def _export(
        self,
        request: web.Request,
        passphrase: str,
        progress_id: str | None,
        progress: _BackupProgress,
    ) -> web.StreamResponse:
        filename = f"{dt_util.now():%Y-%m-%d}_trackatlas_backup.db"
        stream = web.StreamResponse(
            headers={
                "Cache-Control": "no-store",
                "Content-Type": "application/octet-stream",
                "Content-Disposition": f'attachment; filename="{filename}"',
                "X-Content-Type-Options": "nosniff",
            }
        )

        async def send(path: Path, authorize: Callable[[], Awaitable[None]]) -> None:
            hass = request.app[KEY_HASS]
            opening = asyncio.ensure_future(
                hass.async_add_executor_job(path.open, "rb")
            )
            try:
                file = await asyncio.shield(opening)
            except asyncio.CancelledError:
                file = await asyncio.shield(opening)
                await hass.async_add_executor_job(file.close)
                raise
            try:
                size = await hass.async_add_executor_job(path.stat)
                stream.content_length = size.st_size
                await authorize()
                async with asyncio.timeout(60):
                    await stream.prepare(request)
                while True:
                    reading = asyncio.ensure_future(
                        hass.async_add_executor_job(file.read, 65536)
                    )
                    try:
                        chunk = await asyncio.shield(reading)
                    except asyncio.CancelledError:
                        await asyncio.shield(reading)
                        raise
                    if not chunk:
                        break
                    await authorize()
                    async with asyncio.timeout(60):
                        await stream.write(chunk)
                await authorize()
                async with asyncio.timeout(60):
                    await stream.write_eof()
            finally:
                await hass.async_add_executor_job(file.close)

        try:
            vault = await _vault(request)
            await vault.async_export_backup(
                request[KEY_HASS_USER].id,
                passphrase,
                _classify_transport(request),
                send,
                progress.update if progress_id is not None else None,
            )
        except VaultError as error:
            if stream.prepared:
                if request.transport is not None:
                    request.transport.close()
                return stream
            return _response({"error": error.code}, error.status)
        except OSError, TimeoutError:
            if not stream.prepared:
                return _response({"error": "export_failed"}, 503)
            if request.transport is not None:
                request.transport.close()
        finally:
            if progress_id is not None:
                self._progress.pop(progress_id, None)
            self._active_exports -= 1
        return stream


class VaultBackupExportProgressView(HomeAssistantView):
    """Report only the authenticated owner's in-memory export progress."""

    url = "/api/trackatlas/backup/export/progress"
    name = "api:trackatlas:backup:export:progress"
    requires_auth = True

    def __init__(self, progress: dict[str, _BackupProgress]) -> None:
        self._progress = progress

    async def post(self, request: web.Request) -> web.Response:
        data = await _read_json(request, MAX_REQUEST_BYTES)
        if (
            data is None
            or data.keys() != {"progress_id"}
            or not isinstance(data["progress_id"], str)
            or not fullmatch(r"[0-9a-f]{32}", data["progress_id"])
        ):
            return _response({"error": "invalid_request"}, 400)
        progress = self._progress.get(data["progress_id"])
        user_id = request[KEY_HASS_USER].id
        if progress is None or progress.owner != user_id:
            return _response({"error": "not_found"}, 404)
        try:
            vault = await _vault(request)
            vault._require_transport(
                _classify_transport(request),
                setup_opt_in=progress.local_http and vault.owner is None,
            )
            if not await vault._is_eligible_user(user_id):
                raise VaultError("forbidden", 403)
            if not vault._active:
                raise VaultError("not_loaded", 503)
            if (vault.user_id or vault.owner) not in (None, user_id):
                raise VaultError("forbidden", 403)
            if not vault.available:
                raise VaultError("vault_unavailable", 503)
        except VaultError as error:
            return _response({"error": error.code}, error.status)
        if self._progress.get(data["progress_id"]) is not progress:
            return _response({"error": "not_found"}, 404)
        phase, completed, total = progress.read()
        return _response({"phase": phase, "completed": completed, "total": total})


class VaultBackupRestoreView(HomeAssistantView):
    """Receive a bounded backup without writing unvalidated bytes to disk."""

    url = "/api/trackatlas/backup/restore"
    name = "api:trackatlas:backup:restore"
    requires_auth = True

    def __init__(self) -> None:
        self._active_uploads = 0
        self._progress: dict[str, _BackupProgress] = {}

    async def post(self, request: web.Request) -> web.Response:
        length = request.content_length
        if (
            (length is not None and length <= 0)
            or request.content_type != "multipart/form-data"
            or "Content-Encoding" in request.headers
        ):
            return _response({"error": "invalid_request"}, 400)
        if self._active_uploads:
            return _response({"error": "import_busy"}, 429)
        self._active_uploads += 1
        task = request.app[KEY_HASS].async_create_task(self._restore(request))
        return await asyncio.shield(task)

    async def _restore(self, request: web.Request) -> web.Response:
        upload_complete = False
        progress_id: str | None = None
        try:
            async with asyncio.timeout(10):
                reader = await request.multipart()
                metadata_part = await reader.next()
                if (
                    not isinstance(metadata_part, BodyPartReader)
                    or metadata_part.name != "metadata"
                ):
                    raise VaultError("invalid_request", 400)
                metadata_bytes = bytearray()
                while chunk := await metadata_part.read_chunk():
                    metadata_bytes.extend(chunk)
                    if len(metadata_bytes) > MAX_REQUEST_BYTES:
                        raise VaultError("invalid_request", 400)
                try:
                    metadata = json.loads(metadata_bytes)
                except ValueError, UnicodeError, RecursionError:
                    raise VaultError("invalid_request", 400) from None
                if (
                    not isinstance(metadata, dict)
                    or not {"passphrase", "replace"} <= metadata.keys()
                    or not metadata.keys()
                    <= {
                        "passphrase",
                        "replace",
                        "allow_local_http",
                        "progress_id",
                        "backup_size",
                        "recovery",
                        "new_passphrase",
                        "confirm",
                    }
                    or not _valid_passphrase(metadata["passphrase"])
                    or type(metadata["replace"]) is not bool
                    or type(metadata.get("allow_local_http", False)) is not bool
                    or type(metadata.get("recovery", False)) is not bool
                    or (
                        metadata.get("recovery") is True
                        and (
                            not fullmatch(r"[0-9a-f]{64}", metadata["passphrase"])
                            or not _valid_passphrase(metadata.get("new_passphrase"))
                            or metadata.get("new_passphrase") != metadata.get("confirm")
                        )
                    )
                    or (
                        metadata.get("recovery", False) is False
                        and ("new_passphrase" in metadata or "confirm" in metadata)
                    )
                    or (
                        "progress_id" in metadata
                        and (
                            not isinstance(metadata["progress_id"], str)
                            or not fullmatch(r"[0-9a-f]{32}", metadata["progress_id"])
                        )
                    )
                    or (
                        "backup_size" in metadata
                        and (
                            type(metadata["backup_size"]) is not int
                            or metadata["backup_size"] <= 0
                        )
                    )
                ):
                    raise VaultError("invalid_request", 400)
                passphrase = metadata["passphrase"]
                assert isinstance(passphrase, str)
                new_passphrase = metadata.get("new_passphrase")
                assert new_passphrase is None or isinstance(new_passphrase, str)
                progress_id = metadata.get("progress_id")
                assert progress_id is None or isinstance(progress_id, str)
                backup_size = metadata.get("backup_size", 0)
                assert type(backup_size) is int
                progress = _BackupProgress(
                    request[KEY_HASS_USER].id,
                    local_http=metadata.get("allow_local_http", False),
                )
                if progress_id is not None:
                    self._progress[progress_id] = progress
                backup_part = await reader.next()
                if (
                    not isinstance(backup_part, BodyPartReader)
                    or backup_part.name != "backup"
                ):
                    raise VaultError("invalid_request", 400)

            async def read(stage: EncryptedBackupStage) -> None:
                nonlocal upload_complete
                if progress_id is not None:
                    progress.update("restore_uploading", 0, backup_size)
                while True:
                    async with asyncio.timeout(60):
                        chunk = await backup_part.read_chunk(size=65536)
                    if not chunk:
                        break
                    writing = asyncio.ensure_future(
                        request.app[KEY_HASS].async_add_executor_job(stage.write, chunk)
                    )
                    try:
                        await asyncio.shield(writing)
                    except asyncio.CancelledError:
                        await asyncio.shield(writing)
                        raise
                    if progress_id is not None:
                        progress.update("restore_uploading", stage.size, backup_size)
                async with asyncio.timeout(60):
                    extra_part = await reader.next()
                if (
                    not stage.size
                    or extra_part is not None
                    or (backup_size and stage.size != backup_size)
                ):
                    raise VaultError("invalid_request", 400)
                upload_complete = True

            vault = await _vault(request)
            status = await vault.async_restore_backup(
                request[KEY_HASS_USER].id,
                passphrase,
                _classify_transport(request),
                read,
                replace=metadata["replace"],
                local_http=metadata.get("allow_local_http", False),
                progress=progress.update if progress_id is not None else None,
                recovery=metadata.get("recovery", False),
                new_passphrase=new_passphrase,
            )
            return _response(status)
        except VaultError as error:
            return _response({"error": error.code}, error.status)
        except ValueError, asyncio.IncompleteReadError, ConnectionError, TimeoutError:
            if upload_complete:
                vault.available = False
                return _response({"error": "restore_uncertain"}, 503)
            return _response({"error": "import_interrupted"}, 400)
        finally:
            if progress_id is not None:
                self._progress.pop(progress_id, None)
            self._active_uploads -= 1


class VaultBackupRestoreProgressView(VaultBackupExportProgressView):
    """Report only the authenticated owner's in-memory restore progress."""

    url = "/api/trackatlas/backup/restore/progress"
    name = "api:trackatlas:backup:restore:progress"
