"""Synthetic FIT and mixed archive coverage through the authorized import API."""

import json
from base64 import b64decode
from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path
from struct import pack
from urllib.parse import quote
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from fitdecode.utils import compute_crc
from test_gpx_import import (
    BULK_URL,
    EXPORT_URL,
    FILES_URL,
    PREVIEW_URL,
    VAULT_URL,
    bulk_edit,
    create_classification,
    initialize,
    saved_activities,
    timed_gpx,
    unlock,
    upload,
)
from test_gpx_import import entry as entry

_FIXTURES = Path(__file__).parent / "fixtures"


def _fit_activity(
    *,
    creator_name: bytes | None = None,
    file_device: bool = True,
    distance_centimeters: int = 10_000,
    profile_age: int | None = None,
    calories: int | None = None,
    max_speed_mps: int = 50,
    record_speed: bool = False,
):
    """Build a cycling activity with an explicit ten-minute timer stop."""
    stamp = 1_100_000_000
    body = bytearray()

    def define(local, global_number, fields):
        body.extend(pack("<BBBH", 0x40 | local, 0, 0, global_number))
        body.append(len(fields))
        for field in fields:
            body.extend(bytes(field))

    def message(local, layout, *values):
        body.append(local)
        body.extend(pack("<" + layout, *values))

    if file_device:
        define(0, 0, [(0, 1, 0), (1, 2, 0x84), (2, 2, 0x84)])
        message(0, "BHH", 4, 1, 2713)
    else:
        define(0, 0, [(0, 1, 0)])
        message(0, "B", 4)
    if profile_age is not None:
        define(5, 3, [(1, 1, 0), (2, 1, 2), (3, 1, 2), (4, 2, 0x84)])
        message(5, "BBBH", 1, profile_age, 180, 800)
    define(4, 23, [(0, 1, 2), (27, 24, 7)])
    message(4, "B24s", 1, b"Synthetic sensor")
    if creator_name:
        message(4, "B24s", 0, creator_name)
    define(1, 21, [(253, 4, 0x86), (0, 1, 0), (1, 1, 0)])
    define(
        2,
        20,
        [
            (253, 4, 0x86),
            (0, 4, 0x85),
            (1, 4, 0x85),
            (2, 2, 0x84),
            (3, 1, 2),
            (4, 1, 2),
            (13, 1, 1),
            (73, 4, 0x86),
        ],
    )
    define(
        3,
        18,
        [
            (2, 4, 0x86),
            (7, 4, 0x86),
            (8, 4, 0x86),
            (9, 4, 0x86),
            (5, 1, 0),
            (57, 1, 1),
            (11, 2, 0x84),
            (15, 2, 0x84),
        ],
    )
    sample_layout = "IiiHBBbI"
    message(1, "IBB", stamp, 0, 0)
    for index, seconds in enumerate((0, 1, 2, 603, 604, 605)):
        if index == 3:
            if record_speed:
                message(
                    2,
                    sample_layout,
                    stamp + 3,
                    0x7FFFFFFF,
                    0x7FFFFFFF,
                    65535,
                    255,
                    255,
                    127,
                    0,
                )
            message(1, "IBB", stamp + 3, 0, 4)
            message(1, "IBB", stamp + 603, 0, 0)
        message(
            2,
            sample_layout,
            stamp + seconds,
            0,
            index * 10000,
            3000 + 5 * index,
            0 if index == 0 else 134,
            70,
            9 + index,
            3_000 if record_speed else 0xFFFFFFFF,
        )
    if record_speed:
        message(
            2,
            sample_layout,
            stamp + 606,
            0x7FFFFFFF,
            0x7FFFFFFF,
            65535,
            255,
            255,
            127,
            0,
        )
    message(1, "IBB", stamp + 606, 0, 4)
    message(
        3,
        "IIIIBbHH",
        stamp,
        606_750 if record_speed else 606_000,
        6_000,
        distance_centimeters,
        2,
        11,
        65535 if calories is None else calories,
        max_speed_mps * 1000,
    )
    header = pack("<BBHI4s", 12, 0x10, 2100, len(body), b".FIT")
    return header + body + pack("<H", compute_crc(header + body))


def _zip(entries):
    buffer = BytesIO()
    with ZipFile(buffer, "w", compression=ZIP_DEFLATED) as archive:
        for name, body in entries:
            archive.writestr(name, body)
    return buffer.getvalue()


async def test_reports_include_gpx_tcx_and_fit(hass, entry, hass_client):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    await hass.config.async_set_time_zone("UTC")
    for filename, content in (
        ("ride.gpx", (_FIXTURES / "synthetic.gpx").read_bytes()),
        ("workout.tcx", (_FIXTURES / "synthetic.tcx").read_bytes()),
        ("ride.fit", _fit_activity()),
    ):
        assert (
            await upload(client, content, **{"X-TrackAtlas-Filename": filename})
        ).status == 201
    activities = await saved_activities(client)
    equipment = await create_classification(client, "equipment", "Synthetic bike")
    assert (
        await client.post(
            BULK_URL, json=bulk_edit(activities, "equipment", "add", [equipment["id"]])
        )
    ).status == 200

    url = "/api/trackatlas/usage-report"
    query = {"mode": "year", "category": None, "tag": None, "period": "all"}
    for kind in ("equipment", "tag"):
        response = await client.post(url, json=query | {"kind": kind})
        assert response.status == 200
        report = await response.json()
        assert report["years"] == ["2025", "2024", "2020"]
        assert report["months"] == ["2025-05", "2024-11", "2020-01"]
        assert report["totals"]["activity_count"] == 4
    monthly = await client.post(
        url, json=query | {"kind": "equipment", "mode": "month", "period": "2025-05"}
    )
    assert monthly.status == 200
    assert (await monthly.json())["totals"]["activity_count"] == 2

    for year, metric, expected in (
        ("2024", "distance", 100),
        ("2024", "duration", 606_000_000),
        ("2025", "distance", 900),
    ):
        response = await client.post(
            url, json=query | {"kind": "highlights", "period": year, "metric": metric}
        )
        assert response.status == 200
        (winner,) = (await response.json())["rows"]
        assert winner["value"] == expected
        detail = await client.post(
            FILES_URL, json={"id": winner["activity_id"], "detail": True}
        )
        assert detail.status == 200
        assert (await detail.json())["id"] == winner["activity_id"]


async def _preview(client, name, content):
    return await upload(
        client, content, endpoint=PREVIEW_URL, **{"X-TrackAtlas-Filename": name}
    )


async def test_fit_round_trip_and_timer_temperature(entry, hass_client):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    content = _fit_activity()
    response = await _preview(client, "synthetic.fit", content)
    assert response.status == 200
    preview = (await response.json())["preview"]
    assert preview["format"] == "fit"
    (activity,) = preview["activities"]
    assert activity["segments"] == 2
    assert activity["elapsed_us"] == 606_000_000
    assert "temperature" in activity["measurements"]

    headers = {"X-TrackAtlas-Filename": "synthetic.fit"}
    first = await upload(client, content, **headers)
    assert first.status == 201
    (activity_id,) = (await first.json())["activity_ids"]
    assert (await upload(client, content, **headers)).status == 200
    assert [row["id"] for row in await saved_activities(client)] == [activity_id]
    detail = await client.post(
        FILES_URL, json={"id": activity_id, "speed": True, "gradient": True}
    )
    assert detail.status == 200
    result = await detail.json()
    stats = result["tcx"]
    assert stats["reported_top_speed_mps"] == 50
    assert stats["reported_top_speed_format"] == "FIT"
    assert result["top_speed_kmh"] != 180
    assert stats["measurement_sources"]["reported_top_speed_mps"] == "recorded"
    assert stats["measurement_sources"]["heartRate.average"] == "samples"
    assert stats["device_name"] == "Edge 1030"
    assert stats["average_temperature_c"] == 11
    assert stats["timer_duration_s"] == 6
    origin = stats["time_origin_us"]
    assert stats["timer_intervals_us"] == [
        [origin, origin + 3_000_000],
        [origin + 603_000_000, origin + 606_000_000],
    ]
    assert stats["sensors"]["temperature"]["paths"] == [
        [[0, 9], [1, 10], [2, 11]],
        [[603, 12], [604, 13], [605, 14]],
    ]
    assert stats["sensors"]["heartRate"]["paths"][0] == [[1, 134], [2, 134]]
    original = await client.post(EXPORT_URL, json={"id": activity_id})
    assert original.status == 200
    assert await original.read() == content
    corrupt = content[:-1] + bytes([content[-1] ^ 0xFF])
    assert (await _preview(client, "broken.fit", corrupt)).status == 400
    assert (await _preview(client, "wrong.gpx", content)).status == 400


@pytest.mark.parametrize(
    ("profile_age", "calories", "expected"),
    [
        (40, 100, 99.855833),
        (None, 100, None),
        (255, 100, None),
        (40, None, None),
        (40, 0, None),
    ],
)
async def test_fit_calorie_estimate_requires_complete_profile_and_total(
    entry, hass_client, profile_age, calories, expected
):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    imported = await upload(
        client,
        _fit_activity(profile_age=profile_age, calories=calories),
        **{"X-TrackAtlas-Filename": "synthetic.fit"},
    )
    assert imported.status == 201
    (activity_id,) = (await imported.json())["activity_ids"]
    detail = await client.post(
        FILES_URL, json={"id": activity_id, "speed": True, "gradient": True}
    )
    stats = (await detail.json())["tcx"]
    assert stats.get("total_calories") == calories
    assert "active_calories" not in stats
    assert "resting_calories_estimate" not in stats
    assert "user_profile" not in stats
    if expected is None:
        assert "estimated_active_calories" not in stats
    else:
        assert stats["estimated_active_calories"] == pytest.approx(expected)
        assert stats["measurement_sources"]["estimated_active_calories"] == "estimate"


@pytest.mark.parametrize("creator_name", [None, b"Synthetic cycle computer"])
async def test_fit_device_info_uses_creator_and_ignores_accessories(
    entry, hass_client, creator_name
):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    imported = await upload(
        client,
        _fit_activity(creator_name=creator_name, file_device=False),
        **{"X-TrackAtlas-Filename": "synthetic.fit"},
    )
    assert imported.status == 201
    (activity_id,) = (await imported.json())["activity_ids"]
    detail = await client.post(
        FILES_URL, json={"id": activity_id, "speed": True, "gradient": True}
    )
    assert detail.status == 200
    stats = (await detail.json())["tcx"]
    if creator_name is None:
        assert "device_name" not in stats
    else:
        assert stats["device_name"] == creator_name.decode()


@pytest.mark.parametrize("record_speed", [False, True])
async def test_attach_fit_preserves_primary_and_exports_both_originals(
    entry, hass_client, record_speed
):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    start = datetime(1989, 12, 31, tzinfo=UTC) + timedelta(seconds=1_100_000_000)
    end = start + timedelta(seconds=605)
    geometry = timed_gpx(
        (
            f"<trkpt lat='0' lon='0'><time>{start.isoformat()}</time></trkpt>"
            f"<trkpt lat='0' lon='0.00419'><time>{end.isoformat()}</time></trkpt>"
        ).encode()
    )
    assert (await upload(client, geometry)).status == 201
    (saved,) = await saved_activities(client)
    activity_id = saved["id"]
    recording = _fit_activity(distance_centimeters=47_000, record_speed=record_speed)
    preview = await _preview(client, "supplement.fit", recording)
    (member,) = (await preview.json())["preview"]["activities"]
    assert [match["id"] for match in member["possible_matches"]] == [activity_id]

    def attach(target):
        return upload(
            client,
            recording,
            **{
                "X-TrackAtlas-Filename": "supplement.fit",
                "X-TrackAtlas-Import-Choices": quote(
                    json.dumps({"attach_to": [target]})
                ),
            },
        )

    assert (await attach("0" * 32)).status == 422
    before = await client.post(
        FILES_URL, json={"id": activity_id, "speed": True, "gradient": True}
    )
    response = await attach(activity_id)
    assert response.status == 201 and (await response.json())["result"] == "attached"
    assert (await attach(activity_id)).status == 200
    assert (
        await upload(client, recording, **{"X-TrackAtlas-Filename": "other.fit"})
    ).status == 200
    assert await saved_activities(client) == [saved]

    after = await client.post(
        FILES_URL, json={"id": activity_id, "speed": True, "gradient": True}
    )
    details = await after.json()
    original_details = await before.json()
    assert "fit_elapsed_s" not in original_details
    assert details["fit_elapsed_s"] == (606.75 if record_speed else 606)
    assert details["moving_time_s"] == (
        4 if record_speed else original_details["moving_time_s"]
    )
    for key in ("moving_average_kmh", "top_speed_kmh", "speed_profile"):
        assert details[key] == original_details[key]
    assert details["tcx"]["device_name"] == "Edge 1030"
    temperature = details["tcx"]["sensors"]["temperature"]
    assert temperature["source_filename"] == "supplement.fit"
    assert temperature["timing"]["timer_duration_s"] == 6
    (source,) = details["attached_sources"]
    assert source["filename"] == "supplement.fit"
    primary = await client.post(EXPORT_URL, json={"id": activity_id})
    attached = await client.post(
        EXPORT_URL, json={"id": activity_id, "source_id": source["id"]}
    )
    assert await primary.read() == geometry
    assert await attached.read() == recording
    assert (
        await client.post(EXPORT_URL, json={"id": "0" * 32, "source_id": source["id"]})
    ).status == 404
    await client.post(VAULT_URL, json={"action": "lock"})
    assert (
        await client.post(
            EXPORT_URL, json={"id": activity_id, "source_id": source["id"]}
        )
    ).status == 409
    await unlock(client)
    reopened = await client.post(
        FILES_URL, json={"id": activity_id, "speed": True, "gradient": True}
    )
    reopened_details = await reopened.json()
    assert reopened_details["fit_elapsed_s"] == details["fit_elapsed_s"]
    assert reopened_details["moving_time_s"] == details["moving_time_s"]
    assert (
        await client.delete(
            FILES_URL,
            json={
                "id": activity_id,
                "revision": saved["revision"],
                "confirm": True,
            },
        )
    ).status == 200
    assert (
        await upload(client, recording, **{"X-TrackAtlas-Filename": "other.fit"})
    ).status == 201


async def test_zip_preview_counts_members_and_rejects_bad_entries(entry, hass_client):
    client = await hass_client()
    await initialize(client)
    payload = _zip(
        [
            ("Garmin/ride.fit", _fit_activity()),
            ("route.gpx", (_FIXTURES / "synthetic.gpx").read_bytes()),
            ("workout.tcx", (_FIXTURES / "synthetic.tcx").read_bytes()),
            ("notes.txt", b"unrelated"),
            ("../escape.fit", _fit_activity()),
            ("broken.fit", b"not FIT"),
        ]
    )
    assert (await _preview(client, "export.zip", payload)).status == 409
    await unlock(client)
    unpacked = await _preview(client, "export.zip", payload)
    assert unpacked.headers["Cache-Control"] == "no-store"
    assert unpacked.status == 200
    result = (await unpacked.json())["preview"]
    assert result["file_count"] == 6
    files = {file["name"]: file for file in result["files"]}
    assert files["notes.txt"]["error"] == "invalid_gpx"
    assert files["escape.fit"]["error"] == "invalidArchive"
    for name in ("ride.fit", "route.gpx", "workout.tcx", "broken.fit"):
        response = await _preview(client, name, b64decode(files[name]["data"]))
        assert response.status == (400 if name == "broken.fit" else 200)
    assert await saved_activities(client) == []

    within_limit = _zip([(f"{i}.fit", b"data") for i in range(500)])
    result = (await (await _preview(client, "batch.zip", within_limit)).json())[
        "preview"
    ]
    assert result["file_count"] == len(result["files"]) == 500

    limit = _zip([(f"{i}.fit", b"data") for i in range(501)])
    result = (await (await _preview(client, "batch.zip", limit)).json())["preview"]
    assert result == {"format": "zip", "file_count": 501, "files": []}
    assert (await _preview(client, "invalid.zip", b"not a zip")).status == 400

    damaged = BytesIO()
    with ZipFile(damaged, "w") as archive:
        archive.writestr("damaged.fit", b"unmodified member bytes")
        archive.writestr("valid.fit", _fit_activity())
    altered = damaged.getvalue().replace(
        b"unmodified member bytes", b"overwritten member crc!"
    )
    damaged_preview = await _preview(client, "partly-damaged.zip", altered)
    result = (await damaged_preview.json())["preview"]
    assert result["files"][0] == {"name": "damaged.fit", "error": "invalidArchive"}
    assert b64decode(result["files"][1]["data"]) == _fit_activity()
