"""Discover and explicitly update approved native Home Assistant entities."""

import asyncio
import json
import logging
from typing import TypedDict

from aiohttp import ClientError, ClientSession, ClientTimeout, DummyCookieJar, web
from homeassistant.components.http.const import KEY_HASS_USER
from homeassistant.components.update import UpdateEntityFeature
from homeassistant.core import Context, HomeAssistant, State
from homeassistant.helpers import entity_registry
from homeassistant.helpers.http import KEY_HASS, HomeAssistantView
from homeassistant.loader import async_get_integration

# HACS uses the immutable GitHub repository ID, not the entity's name.
TRACKATLAS_REPOSITORY_ID = "1499202876"
# Supervisor derives this slug from the approved TrackAtlas-Apps repository.
STORE_SLUG = "b14f2bd8_valhalla_finland"
LOCAL_SLUG = "local_valhalla_finland"
# Also used by PublicMapView; serialize TrackAtlas-managed package mutations
# with software update dispatch and completion.
OPERATION_LOCK = "trackatlas_software_package_lock"
JOB_KEY = "trackatlas_software_update_job"
MANAGEMENT_KEY = "trackatlas_map_management_key"
_ORIGIN = "http://127.0.0.1:8003"
_LOGGER = logging.getLogger(__name__)


class UpdateCommand(TypedDict):
    target: str
    expected_current: str
    expected_latest: str


class SoftwareVersion(TypedDict):
    """Host-neutral version status; no update credentials or entity IDs."""

    provider: str
    installed_version: str | None
    latest_version: str | None
    status: str


def _version(value: object) -> str | None:
    if isinstance(value, str) and 0 < len(value) <= 128 and value.isprintable():
        return value
    return None


def _native_update(hass: HomeAssistant, platform: str, unique_id: str) -> State | None:
    registry = entity_registry.async_get(hass)
    entity_id = registry.async_get_entity_id("update", platform, unique_id)
    if entity_id is None:
        return None
    entry = registry.async_get(entity_id)
    if entry is None or entry.disabled:
        return None
    return hass.states.get(entity_id)


def _status(
    provider: str, state: State | None, fallback: str | None = None
) -> SoftwareVersion:
    installed = fallback
    latest = None
    status = "unknown"
    if state is not None:
        native_installed = _version(state.attributes.get("installed_version"))
        installed = native_installed or fallback
        if state.state in ("on", "off"):
            latest = _version(state.attributes.get("latest_version"))
            progress = state.attributes.get("in_progress")
            if progress is True or (
                isinstance(progress, (int, float))
                and not isinstance(progress, bool)
                and progress >= 0
            ):
                status = "in_progress"
            elif native_installed and latest:
                if state.state == "on" and installed != latest:
                    status = "update_available"
                elif state.state == "off" and installed == latest:
                    status = "up_to_date"
        else:
            status = "unavailable"
    return {
        "provider": provider,
        "installed_version": installed,
        "latest_version": latest,
        "status": status,
    }


def _update_target(hass: HomeAssistant, target: str) -> State | None:
    """Only exact identities, available native installs, and known idle state."""
    if target == "trackatlas":
        state = _native_update(hass, "hacs", TRACKATLAS_REPOSITORY_ID)
        required = UpdateEntityFeature.INSTALL | UpdateEntityFeature.SPECIFIC_VERSION
    elif target == "valhalla":
        registry = entity_registry.async_get(hass)
        # A registered legacy identity, even disabled, is not a safe cutover.
        if registry.async_get_entity_id(
            "update", "hassio", f"{LOCAL_SLUG}_version_latest"
        ):
            return None
        state = _native_update(hass, "hassio", f"{STORE_SLUG}_version_latest")
        required = UpdateEntityFeature.INSTALL
        if not hass.data.get(MANAGEMENT_KEY):
            return None
    else:
        return None
    if state is None or _status("", state)["status"] != "update_available":
        return None
    features = state.attributes.get("supported_features")
    if (
        not isinstance(features, int)
        or isinstance(features, bool)
        or features & required != required
        or state.attributes.get("in_progress") is not False
        or state.attributes.get("auto_update") is True
        or not hass.services.has_service("update", "install")
    ):
        return None
    return state


def _approved_target(hass: HomeAssistant, command: UpdateCommand) -> State | None:
    state = _update_target(hass, command["target"])
    if (
        state is None
        or state.attributes.get("installed_version") != command["expected_current"]
        or state.attributes.get("latest_version") != command["expected_latest"]
    ):
        return None
    return state


async def _package_idle(hass: HomeAssistant) -> bool:
    """Check the authenticated local package job, never send HA credentials."""
    key = hass.data.get(MANAGEMENT_KEY)
    if not key:
        return False
    try:
        async with (
            ClientSession(
                timeout=ClientTimeout(total=5),
                cookie_jar=DummyCookieJar(),
                trust_env=False,
                auto_decompress=False,
            ) as session,
            session.get(
                f"{_ORIGIN}/package-operation",
                headers={"X-TrackAtlas-Management": key},
                allow_redirects=False,
            ) as response,
        ):
            if (
                response.status != 200
                or response.content_length is None
                or not 0 < response.content_length <= 1024
            ):
                return False
            data = json.loads(
                await response.content.readexactly(response.content_length)
            )
            return isinstance(data, dict) and data.get("state") in (
                "idle",
                "succeeded",
                "failed",
                "paused",
            )
    except (
        ClientError,
        TimeoutError,
        ValueError,
        RecursionError,
        asyncio.IncompleteReadError,
    ):
        return False


async def _run_update(
    hass: HomeAssistant, command: UpdateCommand, user_id: str, lock: asyncio.Lock
) -> None:
    """Hold the host-local lock for the entire native service call."""
    job = hass.data[JOB_KEY]
    try:
        user = await hass.auth.async_get_user(user_id)
        state = _approved_target(hass, command)
        if (
            not user
            or not user.is_active
            or user.system_generated
            or not user.is_admin
            or state is None
            or not hass.config_entries.async_loaded_entries("trackatlas")
        ):
            job["state"] = "rejected"
            return
        service_data: dict[str, str] = {"entity_id": state.entity_id}
        if command["target"] == "trackatlas":
            service_data["version"] = command["expected_latest"]
        # Supervisor supports latest-only, not SPECIFIC_VERSION. Approval and
        # a final state check are mandatory; HA still selects its latest version.
        await hass.services.async_call(
            "update",
            "install",
            service_data,
            blocking=True,
            context=Context(user_id=user_id),
        )
        job["state"] = "completed"
    except asyncio.CancelledError:
        job["state"] = "unknown"
        raise
    except Exception:
        job["state"] = "failed"
        _LOGGER.warning(
            "TrackAtlas native software update did not complete successfully."
        )
    finally:
        lock.release()


def _parse_command(data: object) -> UpdateCommand | None:
    if (
        not isinstance(data, dict)
        or set(data) != {"target", "expected_current", "expected_latest"}
        or data.get("target") not in ("trackatlas", "valhalla")
    ):
        return None
    current = _version(data.get("expected_current"))
    latest = _version(data.get("expected_latest"))
    if current is None or latest is None or current == latest:
        return None
    return {
        "target": data["target"],
        "expected_current": current,
        "expected_latest": latest,
    }


async def software_versions(
    hass: HomeAssistant,
) -> dict[str, object]:
    """Resolve only approved native providers; missing providers remain unknown."""
    integration = await async_get_integration(hass, "trackatlas")
    running = str(integration.version) if integration.version is not None else None
    hacs = _native_update(hass, "hacs", TRACKATLAS_REPOSITORY_ID)
    store = _native_update(hass, "hassio", f"{STORE_SLUG}_version_latest")
    local = _native_update(hass, "hassio", f"{LOCAL_SLUG}_version_latest")
    trackatlas = _status("hacs" if hacs is not None else "manifest", hacs, running)
    if store is not None and local is not None:
        valhalla = _status("ambiguous", None)
        valhalla["status"] = "ambiguous"
    elif store is not None:
        valhalla = _status("supervisor", store)
    elif local is not None:
        valhalla = _status("local", local)
        # A local app must not be presented as a store-managed update.
        valhalla["latest_version"] = None
        valhalla["status"] = "unknown"
    else:
        valhalla = _status("unknown", None)
    lock = hass.data.get(OPERATION_LOCK)
    targets = (
        []
        if lock is not None and lock.locked()
        else [
            target
            for target in ("trackatlas", "valhalla")
            if _update_target(hass, target) is not None
        ]
    )
    return {
        "trackatlas": trackatlas,
        "trackatlas_running_version": running,
        "valhalla": valhalla,
        "update_targets": targets,
        "operation": dict(hass.data[JOB_KEY]) if JOB_KEY in hass.data else None,
    }


class SoftwareVersionsView(HomeAssistantView):
    """Expose versions and explicit native updates to active HA administrators."""

    url = "/api/trackatlas/software-versions"
    name = "api:trackatlas:software-versions"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        hass = request.app[KEY_HASS]
        user = await hass.auth.async_get_user(request[KEY_HASS_USER].id)
        if not user or not user.is_active or user.system_generated or not user.is_admin:
            return web.Response(status=403)
        if not hass.config_entries.async_loaded_entries("trackatlas"):
            return web.Response(status=503)
        return web.json_response(
            await software_versions(hass), headers={"Cache-Control": "no-store"}
        )

    async def post(self, request: web.Request) -> web.Response:
        hass = request.app[KEY_HASS]
        user = await hass.auth.async_get_user(request[KEY_HASS_USER].id)
        if not user or not user.is_active or user.system_generated or not user.is_admin:
            return web.Response(status=403)
        if not hass.config_entries.async_loaded_entries("trackatlas"):
            return web.Response(status=503)
        length = request.content_length
        if (
            request.content_type != "application/json"
            or length is None
            or not 0 < length <= 1024
        ):
            return web.Response(status=400)
        try:
            async with asyncio.timeout(5):
                command = _parse_command(
                    json.loads(await request.content.readexactly(length))
                )
        except ValueError, RecursionError, TimeoutError, asyncio.IncompleteReadError:
            return web.Response(status=400)
        if command is None:
            return web.Response(status=400)
        lock = hass.data.setdefault(OPERATION_LOCK, asyncio.Lock())
        if lock.locked():
            return web.Response(status=409)
        await lock.acquire()
        transferred = False
        try:
            if _approved_target(hass, command) is None:
                return web.Response(status=409)
            if command["target"] == "valhalla" and not await _package_idle(hass):
                return web.Response(status=409)
            if _approved_target(hass, command) is None:
                return web.Response(status=409)
            hass.data[JOB_KEY] = {"target": command["target"], "state": "running"}
            hass.async_create_task(
                _run_update(hass, command, user.id, lock),
                "TrackAtlas native software update",
            )
            transferred = True
            return web.json_response(
                {"state": "accepted"}, status=202, headers={"Cache-Control": "no-store"}
            )
        finally:
            if not transferred:
                lock.release()
