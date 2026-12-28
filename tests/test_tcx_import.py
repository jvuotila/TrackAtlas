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


async def test_tcx_elapsed_duration_includes_pauses_and_keeps_lap_timer(
    entry, hass_client
):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    content = TCX.replace(b"2025-05-01T10:00:10Z", b"2025-05-01T10:02:00Z")

    preview = await tcx_upload(client, content, preview=True)
    activities = (await preview.json())["preview"]["activities"]
    assert activities[0]["elapsed_us"] == 120_000_000
    assert activities[1]["elapsed_us"] == 570_000_000

    imported = await tcx_upload(client, content)
    assert imported.status == 201
    ride_id, _ = (await imported.json())["activity_ids"]
    ride = next(
        file for file in await saved_activities(client) if file["id"] == ride_id
    )
    assert ride["elapsed_us"] == 120_000_000
    response = await client.post(
        FILES_URL, json={"id": ride_id, "speed": True, "gradient": True}
    )
    assert (await response.json())["tcx"]["laps"][0]["elapsed_us"] == 50_000_000


async def test_tcx_preview_and_multiactivity_import_preserve_original(
    entry, hass_client, hass
):
    client = await hass_client()
    await initialize(client)
    assert (await tcx_upload(client, preview=True)).status == 409
    await unlock(client)

    content = TCX.replace(
        b"<DistanceMeters>170</DistanceMeters>",
        b"<DistanceMeters>170</DistanceMeters><MaximumSpeed>11.5</MaximumSpeed>",
        1,
    )
    response = await tcx_upload(client, content, preview=True)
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
        content,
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
        assert await response.read() == content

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
    assert ride_details["reported_top_speed_mps"] == 11.5
    assert ride_details["reported_top_speed_format"] == "TCX"
    assert "reported_top_speed_mps" not in indoor
    assert "1234" not in json.dumps(ride_details)
    assert ride_details["sensors"] == {
        "cadence": {
            "average": 80,
            "maximum": 80,
            "paths": [[[0, 80]]],
            "coordinates": [[[60, 24]]],
        }
    }
    assert (await tcx_upload(client, content)).status == 200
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
    assert await response.read() == content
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
    (match,) = ride["possible_matches"]
    assert match["name"] == "saved.gpx" and match["format"] == "gpx"
    assert match["can_attach"]
    assert "possible_matches" not in run
    assert len(await saved_activities(client)) == 2

    assert (await tcx_upload(client, recording)).status == 201
    response = await upload(client, nearby, endpoint=PREVIEW_URL)
    (match,) = (await response.json())["preview"]["possible_matches"]
    assert match["name"] == "synthetic (1)" and match["format"] == "tcx"
    assert match["can_attach"]


async def test_multiactivity_attachment_is_atomic_and_shares_original(
    entry, hass_client
):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    points = (
        b"<trkpt lat='60' lon='24'><time>2025-05-01T10:00:00Z</time></trkpt>"
        b"<trkpt lat='60.0015' lon='24.0015'>"
        b"<time>2025-05-01T10:00:50Z</time></trkpt>"
    )
    for date in (b"2025-05-01", b"2025-05-02"):
        assert (
            await upload(client, timed_gpx(points.replace(b"2025-05-01", date)))
        ).status == 201
    ride = TCX[
        TCX.index(b'<Activity Sport="Biking">') : TCX.index(b"</Activity>")
        + len(b"</Activity>")
    ]
    ride = ride.replace(b"60.0005", b"60.0015").replace(b"24.0005", b"24.0015")
    ride = ride.replace(b"10:00:10Z", b"10:00:50Z")
    content = (
        _TCX_START
        + b"<Activities>"
        + ride
        + ride.replace(b"2025-05-01", b"2025-05-02")
        + b"</Activities>"
        + _TCX_END
    )
    preview = await tcx_upload(client, content, preview=True)
    members = (await preview.json())["preview"]["activities"]
    first, second = [member["possible_matches"][0]["id"] for member in members]

    assert (
        await tcx_upload(client, content, choices={"attach_to": [first, "0" * 32]})
    ).status == 422
    response = await tcx_upload(client, content, choices={"attach_to": [first, second]})
    assert response.status == 201 and (await response.json())["result"] == "attached"
    first_detail = await client.post(
        FILES_URL, json={"id": first, "speed": True, "gradient": True}
    )
    second_detail = await client.post(
        FILES_URL, json={"id": second, "speed": True, "gradient": True}
    )
    source = (await first_detail.json())["attached_sources"][0]
    assert (await second_detail.json())["attached_sources"] == [source]
    assert (
        await client.delete(
            FILES_URL, json={"id": first, "revision": 1, "confirm": True}
        )
    ).status == 200
    downloaded = await client.post(
        EXPORT_URL, json={"id": second, "source_id": source["id"]}
    )
    assert downloaded.status == 200 and await downloaded.read() == content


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
def test_tcx_heart_rate_joins_brief_dropouts_and_keeps_long_ones():
    tcx_details = import_module("custom_components.trackatlas.tcx").tcx_details
    start = datetime(2025, 1, 1, tzinfo=UTC)
    samples = []
    for seconds, heart_rate in [
        (0, 130),
        (1, 0),
        (3, 140),
        (8, None),
        (18, 150),
        (120, 146),
        (125, 144),
    ]:
        timestamp = (start + timedelta(seconds=seconds)).isoformat()
        heart_rate_xml = (
            f"<HeartRateBpm><Value>{heart_rate}</Value></HeartRateBpm>"
            if heart_rate is not None
            else ""
        )
        samples.append(
            f"<Trackpoint><Time>{timestamp}</Time>{heart_rate_xml}"
            "<Cadence>0</Cadence></Trackpoint>"
        )
    source = (
        _TCX_START
        + b'<Activities><Activity Sport="Biking"><Lap><Track>'
        + "".join(samples).encode()
        + b"</Track></Lap></Activity></Activities>"
        + _TCX_END
    )

    details = tcx_details(source, 0)

    assert details["sensors"]["heartRate"] == {
        "average": 142,
        "maximum": 150,
        "paths": [[(0, 130), (3, 140)], [(18, 150)], [(120, 146), (125, 144)]],
    }
    assert details["sensors"]["cadence"]["average"] == 0
    origin = details["time_origin_us"]
    assert details["chart_intervals_us"] == [
        (origin, origin + 18_000_000),
        (origin + 120_000_000, origin + 125_000_000),
    ]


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
