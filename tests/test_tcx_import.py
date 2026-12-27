"""TCX preview, authenticated import and original export through the real vault."""

import json
from datetime import UTC, datetime, timedelta
from importlib import import_module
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
    timed_gpx,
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
        FILES_URL, json={"id": run_id, "speed": True, "gradient": True}
    )
    assert detail.status == 200
    indoor = (await detail.json())["tcx"]
    assert "device_name" not in indoor
    assert indoor["sensors"] == {
        "heartRate": {"average": 145, "maximum": 145, "paths": [[[0, 145]]]}
    }
    assert indoor["laps"] == [
        {
            "number": 1,
            "distance_m": 900,
            "elapsed_us": 570_000_000,
            "averages": {"heartRate": 145},
        }
    ]
    detail = await client.post(
        FILES_URL, json={"id": ride_id, "speed": True, "gradient": True}
    )
    ride_details = (await detail.json())["tcx"]
    assert ride_details["device_name"] == "Edge 1030"
    assert "1234" not in json.dumps(ride_details)
    assert ride_details["sensors"] == {
        "cadence": {
            "average": 80,
            "maximum": 80,
            "paths": [[[0, 80]]],
            "coordinates": [[[60, 24]]],
        }
    }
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
    locked = await client.post(
        FILES_URL, json={"id": run_id, "speed": True, "gradient": True}
    )
    assert locked.status == 409
    assert "tcx" not in await locked.json()


async def test_cross_format_preview_checks_route_and_recording_time(entry, hass_client):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    # GPX has wall-clock time, whereas the TCX lap reports only active time.
    points = (
        b"<trkpt lat='60' lon='24'><time>2025-05-01T10:00:00Z</time></trkpt>"
        b"<trkpt lat='60.0015' lon='24.0015'>"
        b"<time>2025-05-01T10:10:00Z</time></trkpt>"
    )
    nearby = timed_gpx(points)
    different_route = timed_gpx(points.replace(b"24", b"26"))
    for filename, payload in (
        ("saved.gpx", nearby),
        ("different.gpx", different_route),
    ):
        assert (
            await upload(client, payload, **{"X-TrackAtlas-Filename": filename})
        ).status == 201
    recording = TCX.replace(b"60.0005", b"60.0015").replace(b"24.0005", b"24.0015")
    recording = recording.replace(b"10:00:10Z", b"10:10:00Z")
    response = await tcx_upload(client, recording, preview=True)
    assert response.status == 200
    ride, run = (await response.json())["preview"]["activities"]
    assert ride["possible_matches"] == [{"name": "saved.gpx", "format": "gpx"}]
    assert "possible_matches" not in run
    assert len(await saved_activities(client)) == 2

    assert (await tcx_upload(client, recording)).status == 201
    response = await upload(client, nearby, endpoint=PREVIEW_URL)
    assert (await response.json())["preview"]["possible_matches"] == [
        {"name": "synthetic (1)", "format": "tcx"}
    ]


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


@pytest.mark.usefixtures("hass", "enable_custom_integrations")
def test_tcx_power_gaps_and_summary_only_lap_values():
    tcx_details = import_module("custom_components.trackatlas.tcx").tcx_details
    source = (
        _TCX_START
        + b"""
    <Activities><Activity Sport="Biking"><Id>2025-01-01T10:00:00Z</Id>
    <Lap StartTime="2025-01-01T10:00:00Z">
    <Cadence>85</Cadence>
    <Track xmlns:ax="http://www.garmin.com/xmlschemas/ActivityExtension/v2">
      <Trackpoint><Time>2025-01-01T10:00:00Z</Time><Extensions>
        <ax:TPX><ax:Watts>0</ax:Watts></ax:TPX>
      </Extensions></Trackpoint>
      <Trackpoint><Time>2025-01-01T10:00:01Z</Time></Trackpoint>
      <Trackpoint><Time>2025-01-01T10:00:02Z</Time><Extensions>
        <ax:TPX><ax:Watts>220</ax:Watts></ax:TPX>
      </Extensions></Trackpoint>
      <Trackpoint><Time>2025-01-01T10:00:03Z</Time><Extensions>
        <ax:TPX><ax:Watts>260</ax:Watts></ax:TPX>
      </Extensions></Trackpoint>
    </Track></Lap></Activity></Activities>
    """
        + _TCX_END
    )
    result = tcx_details(source, 0)
    assert result["sensors"]["power"] == {
        "average": 160,
        "maximum": 260,
        "paths": [[(0, 0)], [(2, 220), (3, 260)]],
    }
    assert result["sensors"]["cadence"] == {"average": 85, "paths": []}
    assert "heartRate" not in result["sensors"]
    assert result["laps"] == [{"number": 1, "averages": {"cadence": 85, "power": 160}}]


@pytest.mark.usefixtures("hass", "enable_custom_integrations")
def test_tcx_chart_reduction_keeps_endpoints_peaks_and_recording_gaps():
    tcx_details = import_module("custom_components.trackatlas.tcx").tcx_details
    start = datetime(2025, 1, 1, tzinfo=UTC)
    samples = []
    for index in range(900):
        seconds = index if index < 450 else index + 90
        timestamp = (start + timedelta(seconds=seconds)).isoformat()
        cadence = 110 if index == 220 else 80
        samples.append(
            f"<Trackpoint><Time>{timestamp}</Time>"
            f"<Cadence>{cadence}</Cadence></Trackpoint>"
        )
    source = (
        _TCX_START
        + b'<Activities><Activity Sport="Biking"><Lap><Track>'
        + "".join(samples).encode()
        + b"</Track></Lap></Activity></Activities>"
        + _TCX_END
    )
    series = tcx_details(source, 0)["sensors"]["cadence"]
    first, second = series["paths"]
    assert series["average"] == pytest.approx((899 * 80 + 110) / 900)
    assert series["maximum"] == 110
    assert len(first) + len(second) <= 600
    assert first[0] == (0, 80) and second[-1] == (989, 80)
    assert first[-1][0] <= 449 and second[0][0] >= 540
    assert (220, 110) in first


@pytest.mark.usefixtures("hass", "enable_custom_integrations")
def test_tcx_energy_totals_and_signed_temperature_samples():
    tcx_details = import_module("custom_components.trackatlas.tcx").tcx_details
    before_laps = b'<Activities><Activity Sport="Biking">'
    after_laps = b"</Activity></Activities>"
    first_lap = b"""
    <Lap><Calories>200</Calories><Extensions xmlns:ex="urn:synthetic">
      <ex:ActiveCalories>150</ex:ActiveCalories>
    </Extensions><Track>
      <Trackpoint><Time>2025-01-01T10:00:00Z</Time><Extensions xmlns:ex="urn:synthetic">
        <ex:TemperatureCelsius>-6</ex:TemperatureCelsius>
      </Extensions></Trackpoint>
    </Track></Lap>
    """
    second_lap = b"""
    <Lap><Calories>0</Calories><Track>
      <Trackpoint><Time>2025-01-01T10:05:00Z</Time>
      <Extensions xmlns:gpxtpx="http://www.garmin.com/xmlschemas/TrackPointExtension/v1">
        <gpxtpx:TrackPointExtension><gpxtpx:atemp>2</gpxtpx:atemp></gpxtpx:TrackPointExtension>
      </Extensions></Trackpoint>
    </Track></Lap>
    """
    summary = (
        b'<Extensions xmlns:ex="urn:synthetic">'
        b"<ex:ActiveCalories>150</ex:ActiveCalories></Extensions>"
    )
    document = _TCX_START + before_laps + first_lap + second_lap
    result = tcx_details(document + summary + after_laps + _TCX_END, 0)
    assert result["total_calories"] == 200
    assert result["active_calories"] == 150
    assert result["average_temperature_c"] == -2
    assert result["sensors"]["temperature"]["paths"] == [[(0, -6)], [(300, 2)]]

    result = tcx_details(document + after_laps + _TCX_END, 0)
    assert result["total_calories"] == 200
    assert "active_calories" not in result

    incomplete = document.replace(b"<Calories>0</Calories>", b"")
    assert "total_calories" not in tcx_details(incomplete + after_laps + _TCX_END, 0)
