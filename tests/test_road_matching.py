"""Authenticated local road matching with synthetic Valhalla responses."""

from importlib import import_module

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer
from test_gpx_import import (
    EXPORT_URL,
    VAULT_URL,
    activity_filters,
    initialize,
    saved_activities,
    timed_gpx,
    unlock,
    upload,
)
from test_gpx_import import entry as entry


def polyline6(points: list[tuple[float, float]]) -> str:
    """Encode the synthetic matched path in Valhalla's wire format."""
    previous = (0, 0)
    output = []
    for lat, lon in points:
        current = (round(lat * 1e6), round(lon * 1e6))
        for value, last in zip(current, previous, strict=True):
            delta = value - last
            code = (delta << 1) ^ (delta >> 31)
            while code >= 32:
                output.append(chr((code & 31) + 95))
                code >>= 5
            output.append(chr(code + 63))
        previous = current
    return "".join(output)


async def test_loopback_matching_drives_both_map_modes_preserving_originals(
    hass, entry, hass_client, hass_client_no_auth, monkeypatch
):
    module = import_module("custom_components.trackatlas.road_matching")
    client = await hass_client()
    anonymous = await hass_client_no_auth()
    source = timed_gpx(
        b"".join(
            f'<trkpt lat="0.00010" lon="{index / 1000}"/>'.encode()
            for index in range(4)
        )
    )
    await initialize(client)
    await unlock(client)
    assert (await upload(client, source)).status == 201
    activity_id = (await saved_activities(client))[0]["id"]
    road_url = "/api/trackatlas/road-match"
    road_request = {"id": activity_id, "profile": "auto"}
    road = [(0.0, 0.0), (0.00005, 0.0015), (0.0, 0.003)]
    calls = []

    async def trace(request):
        payload = await request.json()
        calls.append(payload)
        assert request.query_string == "" and request.path == "/trace_attributes"
        assert "confidence_score" in payload["filters"]["attributes"]
        return web.json_response(
            {
                "confidence_score": 0.98 if payload["costing"] == "auto" else 0.3,
                "shape": polyline6(road),
                "matched_points": [
                    {"lat": 0, "lon": point["lon"], "type": "matched"}
                    for point in payload["shape"]
                ],
            }
        )

    matcher = web.Application()
    matcher.router.add_post("/trace_attributes", trace)
    async with TestServer(matcher) as server:
        hass.data[module.ROAD_MATCH_PORT] = server.port
        assert (await anonymous.post(road_url, json=road_request)).status == 401
        assert (await client.post(road_url, json=road_request)).status == 503
        assert not calls
        preference = {"action": "set_road_matching", "enabled": True}
        assert (await client.post(VAULT_URL, json=preference)).status == 200

        response = await client.post(road_url, json=road_request)
        assert response.status == 200
        assert await response.json() == {"result": "matched"}
        assert len(calls) == 1 and calls[0]["costing"] == "auto"
        assert [point["lon"] for point in calls[0]["shape"]] == [0, 0.001, 0.002, 0.003]
        cached = await client.post(road_url, json=road_request)
        assert await cached.json() == {"result": "cached"}
        assert len(calls) == 1
        rejected = await client.post(
            road_url, json=road_request | {"profile": "bicycle"}
        )
        assert await rejected.json() == {"result": "unmatched"}

        assert (await client.post(VAULT_URL, json={"action": "lock"})).status == 200
        assert (await client.post(road_url, json=road_request)).status == 409
        await unlock(client)
        map_url = "/api/trackatlas/activity-map"
        route_query = {"filters": activity_filters(), "mode": "routes"}
        for query in (
            route_query,
            route_query | {"detail": [0, 0, 1, 100]},
            route_query | {"mode": "heatmap"},
            route_query | {"mode": "heatmap", "detail": [0, 0, 1, 100]},
        ):
            layer = await (await client.post(map_url, json=query)).json()
            assert layer["road_status"] == {
                activity_id: {"auto": "matched", "bicycle": "unmatched"}
            }
            geometry = (
                layer["heat"][0] if "heat" in layer else layer["routes"][activity_id]
            )
            assert geometry == [[list(road[0]), list(road[-1])]]
        for mode in ("routes", "heatmap"):
            close = route_query | {"mode": mode, "detail": [0, 0, 0.25, 0.5]}
            layer = await (await client.post(map_url, json=close)).json()
            geometry = (
                layer["heat"][0] if mode == "heatmap" else layer["routes"][activity_id]
            )
            assert geometry == [[list(point) for point in road]]
        assert (
            await (await client.post(EXPORT_URL, json={"id": activity_id})).read()
            == source
        )
        # Importing a new track does not call Valhalla or mark it attempted.
        new_track = timed_gpx(
            b'<trkpt lat="0.002" lon="0"/><trkpt lat="0.002" lon="0.001"/>'
        )
        call_count = len(calls)
        assert (await upload(client, new_track)).status == 201
        assert len(calls) == call_count
        new_id = next(
            row["id"]
            for row in await saved_activities(client)
            if row["id"] != activity_id
        )
        query_module = import_module("custom_components.trackatlas.activity_query")
        monkeypatch.setattr(query_module, "MAP_INPUT_LIMIT", 4)
        for mode in ("routes", "heatmap"):
            response = await client.post(map_url, json=route_query | {"mode": mode})
            limited = await response.json()
            assert limited["truncated"]
            assert new_id not in limited["road_status"]
            expected = [[0.002, 0], [0.002, 0.001]]
            if mode == "routes":
                assert limited["routes"][new_id] == [expected]
                assert activity_id in limited["routes"]
            else:
                assert [expected] in limited["heat"]
                assert len(limited["heat"]) == 2

        assert await hass.config_entries.async_reload(entry.entry_id)
        await unlock(client)
        reloaded = await (await client.post(map_url, json=route_query)).json()
        assert reloaded["road_status"][activity_id]["bicycle"] == "unmatched"
        assert new_id in reloaded["routes"]

        assert (
            await client.post(VAULT_URL, json=preference | {"enabled": False})
        ).status == 200
        original = await (await client.post(map_url, json=route_query)).json()
        assert original["routes"][activity_id] == [[[0.00010, 0], [0.00010, 0.003]]]


@pytest.mark.parametrize("reason", ["gap", "far", "invalid_shape"])
def test_matcher_rejects_bad_geometry(hass, enable_custom_integrations, reason):
    module = import_module("custom_components.trackatlas.road_matching")
    points = [(0.0, 0.0), (0.0, 0.001)]
    response = {
        "confidence_score": 0.98,
        "shape": polyline6(points),
        "matched_points": [
            {"lat": lat, "lon": lon, "type": "matched"} for lat, lon in points
        ],
    }
    if reason == "gap":
        response["matched_points"][1]["end_route_discontinuity"] = True
    elif reason == "far":
        response["matched_points"][1]["lat"] = 1
    else:
        response["shape"] = "~"
    assert module.matched_path(response, points) == []
