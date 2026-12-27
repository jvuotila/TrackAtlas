"""Synthetic FIT and mixed archive coverage through the authorized import API."""

from base64 import b64decode
from io import BytesIO
from pathlib import Path
from struct import pack
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from fitdecode.utils import compute_crc
from test_gpx_import import (
    EXPORT_URL,
    FILES_URL,
    PREVIEW_URL,
    initialize,
    saved_activities,
    unlock,
    upload,
)
from test_gpx_import import entry as entry

_FIXTURES = Path(__file__).parent / "fixtures"


def _fit_activity(*, creator_name: bytes | None = None, file_device: bool = True):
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
        ],
    )
    define(
        3,
        18,
        [(2, 4, 0x86), (7, 4, 0x86), (8, 4, 0x86), (9, 4, 0x86), (5, 1, 0), (57, 1, 1)],
    )
    message(1, "IBB", stamp, 0, 0)
    for index, seconds in enumerate((0, 1, 2, 603, 604, 605)):
        if index == 3:
            message(1, "IBB", stamp + 3, 0, 4)
            message(1, "IBB", stamp + 603, 0, 0)
        message(
            2,
            "IiiHBBb",
            stamp + seconds,
            0,
            index * 10000,
            3000 + 5 * index,
            0 if index == 0 else 134,
            70,
            9 + index,
        )
    message(1, "IBB", stamp + 606, 0, 4)
    message(3, "IIIIBb", stamp, 606_000, 6_000, 10_000, 2, 11)
    header = pack("<BBHI4s", 12, 0x10, 2100, len(body), b".FIT")
    return header + body + pack("<H", compute_crc(header + body))


def _zip(entries):
    buffer = BytesIO()
    with ZipFile(buffer, "w", compression=ZIP_DEFLATED) as archive:
        for name, body in entries:
            archive.writestr(name, body)
    return buffer.getvalue()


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
    stats = (await detail.json())["tcx"]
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
