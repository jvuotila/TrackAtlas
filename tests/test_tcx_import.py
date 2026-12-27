"""TCX preview, authenticated import and original export through the real vault."""

import json
from pathlib import Path
from urllib.parse import quote

import pytest
from test_gpx_import import (
    EXPORT_URL,
    FILES_URL,
    PREVIEW_URL,
    VAULT_URL,
    activity_filters,
    initialize,
    saved_activities,
    unlock,
    upload,
)
from test_gpx_import import entry as entry

_TCX_START = b'<TrainingCenterDatabase xmlns="http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2">'
_TCX_END = b"</TrainingCenterDatabase>"

TCX = (Path(__file__).parent / "fixtures" / "synthetic.tcx").read_bytes()


def tcx_upload(client, payload=TCX, *, preview=False, choices=None):
    """Send an original TCX body alongside optional explicit import choices."""
    headers = {"X-TrackAtlas-Filename": "synthetic.tcx"}
    if choices is not None:
        headers["X-TrackAtlas-Import-Choices"] = quote(json.dumps(choices), safe="")
    if preview:
        return upload(client, payload, endpoint=PREVIEW_URL, **headers)
    return upload(client, payload, **headers)


async def test_tcx_preview_and_multiactivity_import_preserve_original(
    entry, hass_client, hass
):
    client = await hass_client()
    await initialize(client)
    assert (await tcx_upload(client, preview=True)).status == 409
    await unlock(client)

    response = await tcx_upload(client, preview=True)
    assert response.status == 200
    preview = (await response.json())["preview"]
    assert preview["format"] == "tcx"
    assert len(preview["activities"]) == 2
    ride, run = preview["activities"]
    assert ride["sport"] == "Biking"
    assert ride["has_route"] and ride["points"] == 2
    assert ride["measurements"] == ["cadence", "elevation"]
    assert not run["has_route"] and run["measurements"] == ["heartRate"]
    assert run["distance_m"] == 900 and run["elapsed_us"] == 570_000_000
    assert await saved_activities(client) == []

    result = await tcx_upload(
        client,
        choices={
            "new_category": "Synthetic cycling",
            "profile": "bicycle",
            "overrides": {"1": {"profile": "never", "category": None}},
        },
    )
    assert result.status == 201
    ride_id, run_id = (await result.json())["activity_ids"]
    assert len({ride_id, run_id}) == 2
    files = {file["id"]: file for file in await saved_activities(client)}
    assert files[ride_id]["name"] == "synthetic (1)"
    assert files[run_id]["distance_m"] == 900
    categories = await (await client.get("/api/trackatlas/classifications")).json()
    assert [item["name"] for item in categories["items"]] == ["Synthetic cycling"]
    for activity_id in (ride_id, run_id):
        response = await client.post(EXPORT_URL, json={"id": activity_id})
        assert await response.read() == TCX

    map_result = await client.post(
        "/api/trackatlas/activity-map",
        json={"filters": activity_filters(), "mode": "routes"},
    )
    assert map_result.status == 200
    routes = (await map_result.json())["routes"]
    assert ride_id in routes and run_id not in routes
    detail = await client.post(
        "/api/trackatlas/files", json={"id": run_id, "speed": True}
    )
    assert detail.status == 200
    assert (await tcx_upload(client)).status == 200
    assert len(await saved_activities(client)) == 2
    deleted = await client.delete(
        FILES_URL,
        json={
            "id": ride_id,
            "revision": files[ride_id]["revision"],
            "confirm": True,
        },
    )
    assert deleted.status == 200
    response = await client.post(EXPORT_URL, json={"id": run_id})
    assert await response.read() == TCX
    await client.post(VAULT_URL, json={"action": "lock"})
    assert (await client.post(EXPORT_URL, json={"id": run_id})).status == 409


async def test_tcx_rejects_bad_choices_without_creating_any_members(entry, hass_client):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    response = await tcx_upload(
        client,
        choices={
            "new_category": "Do not retain this on failure",
            "overrides": {"1": {"category": "f" * 32}},
        },
    )
    assert response.status == 422
    assert await saved_activities(client) == []
    categories = await (await client.get("/api/trackatlas/classifications")).json()
    assert categories["items"] == []
    assert (await tcx_upload(client)).status == 201


@pytest.mark.parametrize(
    ("payload", "outcome"),
    [
        (_TCX_START + b"<Courses><Course/></Courses>" + _TCX_END, "tcxUnsupported"),
        (b'<!DOCTYPE TCX [<!ENTITY x "x">]>' + TCX, "invalid_gpx"),
        (TCX.replace(b"<LatitudeDegrees>60", b"<LatitudeDegrees>160"), "invalid_gpx"),
        (TCX.replace(b"<Id>2025-05", b"<Id>invalid-05"), "invalid_gpx"),
    ],
)
async def test_tcx_rejects_invalid_recordings(entry, hass_client, payload, outcome):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    response = await tcx_upload(client, payload, preview=True)
    assert response.status == 400
    assert (await response.json())["error"] == outcome
    assert await saved_activities(client) == []
