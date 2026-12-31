"""Software version discovery must not infer identity from display names."""

from pathlib import Path
from runpy import run_path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from homeassistant.helpers import entity_registry

MODULE = run_path(
    str(Path(__file__).parents[1] / "custom_components/trackatlas/software_versions.py")
)
LOCAL_SLUG = MODULE["LOCAL_SLUG"]
STORE_SLUG = MODULE["STORE_SLUG"]
TRACKATLAS_REPOSITORY_ID = MODULE["TRACKATLAS_REPOSITORY_ID"]
software_versions = MODULE["software_versions"]

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")


def set_update(hass, platform, unique_id, installed, latest, state="on", **attrs):
    registry = entity_registry.async_get(hass)
    entry = registry.async_get_or_create(
        "update", platform, unique_id, suggested_object_id="trackatlas_update"
    )
    hass.states.async_set(
        entry.entity_id,
        state,
        {
            "friendly_name": "Valhalla for TrackAtlas",
            "installed_version": installed,
            "latest_version": latest,
            **attrs,
        },
    )
    return entry


async def test_exact_native_identity_and_commit_version(hass):
    set_update(hass, "hacs", "unrelated", "9.0", "10.0")
    set_update(hass, "hassio", "other_valhalla_finland_version_latest", "8", "9")
    set_update(hass, "hacs", TRACKATLAS_REPOSITORY_ID, "d976767", "cf968de")
    set_update(hass, "hassio", f"{STORE_SLUG}_version_latest", "1.6.1", "1.6.2")
    result = await software_versions(hass)
    assert result["trackatlas"] == {
        "provider": "hacs",
        "installed_version": "d976767",
        "latest_version": "cf968de",
        "status": "update_available",
    }
    assert result["trackatlas_running_version"] == "0.1.0-alpha.1"
    assert result["valhalla"] == {
        "provider": "supervisor",
        "installed_version": "1.6.1",
        "latest_version": "1.6.2",
        "status": "update_available",
    }


async def test_manifest_fallback_does_not_invent_update_status(hass):
    set_update(hass, "hacs", TRACKATLAS_REPOSITORY_ID, None, "cf968de")
    result = await software_versions(hass)
    assert result["trackatlas"]["installed_version"] == "0.1.0-alpha.1"
    assert result["trackatlas"]["status"] == "unknown"


async def test_no_provider_and_duplicate_slug_fail_closed(hass):
    absent = await software_versions(hass)
    assert absent["trackatlas"]["provider"] == "manifest"
    assert absent["trackatlas"]["status"] == "unknown"
    assert absent["valhalla"]["status"] == "unknown"
    set_update(hass, "hassio", f"{LOCAL_SLUG}_version_latest", "1.6.0", "1.6.1")
    local = await software_versions(hass)
    assert local["valhalla"]["provider"] == "local"
    assert local["valhalla"]["latest_version"] is None
    set_update(hass, "hassio", f"{STORE_SLUG}_version_latest", "1.6.1", "1.6.2")
    assert (await software_versions(hass))["valhalla"]["status"] == "ambiguous"


@pytest.mark.parametrize(
    ("state", "installed", "latest", "progress", "expected"),
    [
        ("off", "1.6.1", "1.6.1", False, "up_to_date"),
        ("off", "1.6.1", "1.6.2", False, "unknown"),
        ("on", "1.6.1", "1.6.2", True, "in_progress"),
        ("on", "1.6.1", "1.6.2", 0, "in_progress"),
        ("unavailable", "1.6.1", "1.6.2", False, "unavailable"),
        ("on", "1.6.1", None, False, "unknown"),
    ],
)
async def test_native_state_is_not_guessed(
    hass, state, installed, latest, progress, expected
):
    set_update(
        hass,
        "hassio",
        f"{STORE_SLUG}_version_latest",
        installed,
        latest,
        state,
        in_progress=progress,
    )
    assert (await software_versions(hass))["valhalla"]["status"] == expected


async def test_versions_endpoint_admin_only(monkeypatch):
    view = MODULE["SoftwareVersionsView"]()
    user = SimpleNamespace(is_active=True, system_generated=False, is_admin=False)
    hass = SimpleNamespace(
        auth=SimpleNamespace(async_get_user=AsyncMock(return_value=user)),
        config_entries=SimpleNamespace(async_loaded_entries=lambda _: [object()]),
    )

    class Request:
        app = {MODULE["KEY_HASS"]: hass}

        def __getitem__(self, _key):
            return SimpleNamespace(id="synthetic")

    resolve = AsyncMock(return_value={"trackatlas": {"provider": "manifest"}})
    monkeypatch.setitem(view.get.__globals__, "software_versions", resolve)
    assert (await view.get(Request())).status == 403
    resolve.assert_not_awaited()
    user.is_admin = True
    response = await view.get(Request())
    assert response.status == 200
    assert response.headers["Cache-Control"] == "no-store"
    resolve.assert_awaited_once_with(hass)
    user.is_active = False
    assert (await view.get(Request())).status == 403
    assert view.requires_auth


@pytest.mark.parametrize(
    ("target", "platform", "identity", "features"),
    [
        ("trackatlas", "hacs", TRACKATLAS_REPOSITORY_ID, 3),
        ("valhalla", "hassio", f"{STORE_SLUG}_version_latest", 1),
    ],
)
async def test_native_target_requires_exact_versions_and_idle(
    hass, target, platform, identity, features
):
    async def install(_call):
        pass

    hass.services.async_register("update", "install", install)
    hass.data[MODULE["MANAGEMENT_KEY"]] = "a" * 64
    entry = set_update(
        hass,
        platform,
        identity,
        "1",
        "2",
        supported_features=features,
        in_progress=False,
        auto_update=False,
    )
    command = {"target": target, "expected_current": "1", "expected_latest": "2"}
    assert MODULE["_approved_target"](hass, command).entity_id == entry.entity_id
    assert target in (await software_versions(hass))["update_targets"]
    assert MODULE["_approved_target"](hass, {**command, "expected_latest": "3"}) is None
    state = hass.states.get(entry.entity_id)
    for attrs in (
        {"in_progress": True},
        {"auto_update": True},
        {"supported_features": 0},
    ):
        hass.states.async_set(entry.entity_id, "on", {**state.attributes, **attrs})
        assert MODULE["_approved_target"](hass, command) is None
    hass.states.async_set(entry.entity_id, "on", state.attributes)
    if target == "valhalla":
        hass.data.pop(MODULE["MANAGEMENT_KEY"])
        assert MODULE["_approved_target"](hass, command) is None
        hass.data[MODULE["MANAGEMENT_KEY"]] = "a" * 64
        set_update(hass, "hassio", f"{LOCAL_SLUG}_version_latest", "1", "2")
        assert MODULE["_approved_target"](hass, command) is None


@pytest.mark.parametrize("target", ["trackatlas", "valhalla"])
async def test_dispatch_is_explicit_serialized_and_reauthorized(monkeypatch, target):
    import asyncio
    import json

    view = MODULE["SoftwareVersionsView"]()
    user = SimpleNamespace(
        id="synthetic", is_active=True, system_generated=False, is_admin=True
    )
    command = {"target": target, "expected_current": "1", "expected_latest": "2"}
    payload = json.dumps(command).encode()
    tasks = []
    state = SimpleNamespace(entity_id="update.exact")
    approved = AsyncMock()
    service = AsyncMock()

    def create_task(coro, _name):
        tasks.append(asyncio.create_task(coro))

    hass = SimpleNamespace(
        auth=SimpleNamespace(async_get_user=AsyncMock(return_value=user)),
        config_entries=SimpleNamespace(async_loaded_entries=lambda _: [object()]),
        data={},
        services=SimpleNamespace(async_call=service),
        async_create_task=create_task,
    )
    request = type(
        "Request",
        (),
        {
            "app": {MODULE["KEY_HASS"]: hass},
            "content_type": "application/json",
            "content_length": len(payload),
            "content": SimpleNamespace(readexactly=AsyncMock(return_value=payload)),
            "__getitem__": lambda self, key: user,
        },
    )()
    monkeypatch.setitem(view.post.__globals__, "_approved_target", lambda *_: state)
    monkeypatch.setitem(view.post.__globals__, "_package_idle", approved)
    approved.return_value = False
    if target == "valhalla":
        assert (await view.post(request)).status == 409
        assert not tasks
    approved.return_value = True
    user.is_admin = False
    assert (await view.post(request)).status == 403
    user.is_admin = True
    assert (await view.post(request)).status == 202
    assert (await view.post(request)).status == 409
    await tasks.pop()
    args, kwargs = service.await_args
    expected = {"entity_id": "update.exact"}
    if target == "trackatlas":
        expected["version"] = "2"
    assert args == ("update", "install", expected)
    assert kwargs["blocking"] is True
    assert kwargs["context"].user_id == user.id
    assert hass.data[MODULE["JOB_KEY"]]["state"] == "completed"
    assert not hass.data[MODULE["OPERATION_LOCK"]].locked()
    service.reset_mock()
    assert (await view.post(request)).status == 202
    user.is_admin = False
    await tasks.pop()
    service.assert_not_awaited()
    assert hass.data[MODULE["JOB_KEY"]]["state"] == "rejected"
    assert not hass.data[MODULE["OPERATION_LOCK"]].locked()
    user.is_admin = True
    service.side_effect = RuntimeError("private failure")
    assert (await view.post(request)).status == 202
    await tasks.pop()
    assert hass.data[MODULE["JOB_KEY"]] == {"target": target, "state": "failed"}
    assert not hass.data[MODULE["OPERATION_LOCK"]].locked()


@pytest.mark.parametrize(
    "payload",
    [
        {"target": "other", "expected_current": "1", "expected_latest": "2"},
        {"target": "valhalla", "expected_current": "1", "expected_latest": "1"},
        {
            "target": "valhalla",
            "expected_current": "1",
            "expected_latest": "2",
            "entity_id": "update.other",
        },
    ],
)
def test_untrusted_update_command_is_rejected(payload):
    assert MODULE["_parse_command"](payload) is None


async def test_package_idle_requires_authenticated_bounded_local_response(
    monkeypatch, socket_enabled
):
    from aiohttp import web
    from aiohttp.test_utils import TestServer

    response = {"state": "idle"}
    requests = []

    async def upstream(request):
        requests.append(request.headers)
        return web.json_response(response)

    app = web.Application()
    app.router.add_get("/package-operation", upstream)
    hass = SimpleNamespace(data={MODULE["MANAGEMENT_KEY"]: "a" * 64})
    check = MODULE["_package_idle"]
    async with TestServer(app) as server:
        monkeypatch.setitem(
            check.__globals__, "_ORIGIN", str(server.make_url("/")).rstrip("/")
        )
        assert await check(hass)
        assert requests[0]["X-TrackAtlas-Management"] == "a" * 64
        assert "Authorization" not in requests[0]
        for state in ("running", "unknown", None):
            response["state"] = state
            assert not await check(hass)
        response.update(state="idle", oversized="x" * 1024)
        assert not await check(hass)
        hass.data.clear()
        assert not await check(hass)
        assert len(requests) == 5
