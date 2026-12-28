"""Synthetic GPX tests through the authenticated HA import path."""

import asyncio
import json
from contextlib import closing
from datetime import UTC, date
from hashlib import sha256
from importlib import import_module
from pathlib import Path
from threading import Event
from urllib.parse import quote

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

VAULT_URL = "/api/trackatlas/vault"
IMPORT_URL = "/api/trackatlas/import"
PREVIEW_URL = "/api/trackatlas/preview"
FILES_URL = "/api/trackatlas/files"
METADATA_URL = "/api/trackatlas/metadata"
CLASSIFICATIONS_URL = "/api/trackatlas/classifications"
BULK_URL = "/api/trackatlas/bulk-classifications"
ACTIVITY_LIST_URL = "/api/trackatlas/activity-list"
EXPORT_URL = "/api/trackatlas/export"
PASSPHRASE = "synthetic M04 vault passphrase"
FILENAME = "synthetic café.gpx"
FIXTURE = Path(__file__).with_name("fixtures") / "synthetic.gpx"
GPX_START = b'<gpx xmlns="http://www.topografix.com/GPX/1/1" version="1.1">'
GPX_END = b"</gpx>"


@pytest.fixture
async def entry(hass, enable_custom_integrations):
    entry = MockConfigEntry(domain="trackatlas")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    return entry


@pytest.fixture
def storage(entry):
    return import_module("custom_components.trackatlas.storage")


async def initialize(client):
    response = await client.post(
        VAULT_URL,
        json={
            "action": "initialize",
            "passphrase": PASSPHRASE,
            "confirm": PASSPHRASE,
            "own_vault": True,
        },
    )
    assert response.status == 200


async def unlock(client):
    response = await client.post(
        VAULT_URL, json={"action": "unlock", "passphrase": PASSPHRASE}
    )
    assert response.status == 200


def upload(client, payload, *, endpoint=IMPORT_URL, **headers):
    return client.post(
        endpoint,
        data=payload,
        headers={
            "Content-Type": "application/octet-stream",
            "X-TrackAtlas-Filename": quote(FILENAME),
            **headers,
        },
    )


async def test_import_preserves_original_bytes_and_segment_boundaries(
    hass, entry, storage, hass_client, hass_admin_user, caplog
):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    source = FIXTURE.read_bytes().replace(b"\n", b"\r\n")
    response = await upload(client, source)
    assert response.status == 201
    assert response.headers["Cache-Control"] == "no-store"
    assert await response.json() == {"result": "imported"}

    # Lock the real runtime before independently opening its on-disk vault.
    assert (await client.post(VAULT_URL, json={"action": "lock"})).status == 200
    directory = Path(
        hass.config.path(".storage", "trackatlas_vaults", hass_admin_user.id)
    )
    assert (
        b"TRACKATLAS_SYNTHETIC_GPX_TRACK" not in (directory / "vault.db").read_bytes()
    )
    assert FILENAME.encode() not in (directory / "vault.db").read_bytes()
    assert FILENAME not in caplog.text
    assert "TRACKATLAS_SYNTHETIC_GPX_TRACK" not in caplog.text

    def inspect_vault():
        with closing(
            storage.open_vault(directory, hass_admin_user.id, PASSPHRASE)
        ) as db:
            assert db.execute(
                "SELECT filename, content, sha256 FROM activity_source"
            ).fetchone() == (FILENAME, source, sha256(source).digest())
            recorded_start, recorded_end, distance, elapsed = db.execute(
                """
                SELECT recorded_start_us, recorded_end_us, distance_m, elapsed_us
                FROM activity_metrics
                """
            ).fetchone()
            assert recorded_start == 1577836800000000
            assert recorded_end is None and elapsed is None
            assert distance == pytest.approx(110.574, abs=0.002)
            assert db.execute(
                """
                SELECT track_index, segment_index, point_index,
                       latitude, longitude, elevation_m, recorded_at_us
                FROM activity_point ORDER BY track_index, segment_index, point_index
                """
            ).fetchall() == [
                (0, 0, 0, 0.0, 0.0, 12.5, 1577836800000000),
                (0, 0, 1, 0.001, 0.0, None, 1577836801123456),
                (0, 1, 0, 0.0, 25.0, None, None),
                (1, 0, 0, -0.001, -25.0, -4.0, None),
            ]

    await hass.async_add_executor_job(inspect_vault)


async def test_duplicate_is_vault_scoped_and_survives_reload(
    hass, entry, hass_client, hass_read_only_access_token
):
    owner = await hass_client()
    second_user = await hass_client(hass_read_only_access_token)
    for client in (owner, second_user):
        await initialize(client)
        await unlock(client)

    payload = FIXTURE.read_bytes()
    assert (await upload(owner, payload)).status == 201
    response = await upload(owner, payload, **{"X-TrackAtlas-Filename": "renamed.gpx"})
    assert response.status == 200
    assert await response.json() == {"result": "duplicate"}
    assert (await upload(second_user, payload)).status == 201

    assert await hass.config_entries.async_reload(entry.entry_id)
    await unlock(owner)
    assert await (await upload(owner, payload)).json() == {"result": "duplicate"}


@pytest.mark.parametrize(
    "payload",
    [
        b"<gpx>",
        GPX_START + b"<rte><rtept lat='0' lon='0'/></rte>" + GPX_END,
        GPX_START + b"<trk><trkseg/></trk>" + GPX_END,
        GPX_START + b"<trk><trkseg><trkpt lat='91' lon='0'/></trkseg></trk>" + GPX_END,
        GPX_START + b"<trk><trkseg><trkpt lat='0' lon='NaN'/></trkseg></trk>" + GPX_END,
        GPX_START + b"<trk><trkseg><trkpt lat='0' lon='0'><ele>inf</ele>"
        b"</trkpt></trkseg></trk>" + GPX_END,
        GPX_START + b"<trk><trkseg><trkpt lat='0' lon='0'><time>2020-01-01"
        b"T00:00:00</time></trkpt></trkseg></trk>" + GPX_END,
        b"<!DOCTYPE gpx [<!ENTITY ext SYSTEM 'file:///does-not-exist'>]>"
        + GPX_START
        + b"<trk><name>&ext;</name></trk>"
        + GPX_END,
        ("<!DOCTYPE gpx>" + (GPX_START + GPX_END).decode()).encode("utf-16"),
        GPX_START + b"<ext>" * 33 + b"</ext>" * 33 + GPX_END,
        GPX_START + b"<ext/>" * 600_000 + GPX_END,
        GPX_START
        + b"<trk><trkseg>"
        + b"<trkpt lat='0' lon='0'/>" * 150_001
        + b"</trkseg></trk>"
        + GPX_END,
        GPX_START
        + b"<trk>"
        + b"<trkseg><trkpt lat='0' lon='0'/></trkseg>" * 4_097
        + b"</trk>"
        + GPX_END,
        GPX_START + b"<trk><name>" + b"x" * 4097 + b"</name></trk>" + GPX_END,
    ],
    ids=[
        "malformed",
        "route-only",
        "empty-segment",
        "out-of-range",
        "nonfinite-coordinate",
        "nonfinite-elevation",
        "missing-offset",
        "external-entity",
        "utf16-doctype",
        "depth-limit",
        "element-limit",
        "point-limit",
        "segment-limit",
        "field-limit",
    ],
)
def test_parser_rejects_invalid_files(storage, payload):
    gpx = import_module("custom_components.trackatlas.gpx")
    with pytest.raises(gpx.GPXError):
        gpx.parse_gpx(payload)


def test_gpx_10_and_missing_measurements_are_supported(storage):
    gpx = import_module("custom_components.trackatlas.gpx")
    result = gpx.parse_gpx(
        b'<gpx xmlns="http://www.topografix.com/GPX/1/0" version="1.0">'
        b"<trk><name> </name><trkseg><trkpt lat='0' lon='0'/></trkseg></trk></gpx>"
    )
    point = result.tracks[0][0][0]
    assert result.name is None
    assert point.elevation_m is None and point.recorded_at_us is None


async def test_upload_limits_auth_and_transport(
    entry, hass_client, hass_client_no_auth
):
    owner = await hass_client()
    anonymous = await hass_client_no_auth()
    source = FIXTURE.read_bytes()
    assert (await upload(anonymous, source)).status == 401
    await initialize(owner)
    assert (await upload(owner, source)).status == 409
    await unlock(owner)

    response = await upload(owner, b"0" * (16 * 1024 * 1024 + 1))
    assert response.status == 413
    assert await response.json() == {"error": "import_too_large"}
    assert (await upload(owner, b"<gpx>")).status == 400
    too_deep = GPX_START + b"<ext>" * 33 + b"</ext>" * 33 + GPX_END
    response = await upload(owner, too_deep)
    assert response.status == 413
    assert await response.json() == {"error": "gpx_limits"}
    assert (
        await upload(owner, source, **{"Content-Encoding": "identity"})
    ).status == 400
    assert (
        await upload(owner, source, **{"Content-Type": "multipart/form-data"})
    ).status == 400
    assert (
        await upload(owner, source, **{"X-TrackAtlas-Filename": "..%2Fname.gpx"})
    ).status == 400
    assert (await upload(owner, source, Host="trackatlas.example")).status == 400
    assert (await upload(owner, source)).status == 201


async def test_large_imports_at_both_limits_in_two_vaults(
    hass,
    entry,
    storage,
    hass_client,
    hass_admin_user,
    hass_read_only_user,
    hass_read_only_access_token,
):
    first = await hass_client()
    second = await hass_client(hass_read_only_access_token)
    for client in (first, second):
        await initialize(client)
        await unlock(client)

    # Realistic timed points plus a synthetic extension at the byte boundary.
    point = (
        b"<trkpt lat='0.001' lon='0.002'><ele>1</ele>"
        b"<time>2020-01-01T00:00:00Z</time></trkpt>"
    )
    second_point = point.replace(b"lat='0.001'", b"lat='0.003'")
    geometry = (
        GPX_START
        + b"<trk><trkseg>"
        + (point + second_point) * 75_000
        + b"</trkseg></trk>"
    )
    extension_start = b"<extensions><synthetic xmlns='urn:trackatlas:test'>"
    extension_end = b"</synthetic></extensions>" + GPX_END
    size = 16 * 1024 * 1024
    padding = size - len(geometry) - len(extension_start) - len(extension_end)
    payload = geometry + extension_start + b"x" * padding + extension_end
    assert len(payload) == size

    responses = await asyncio.gather(upload(first, payload), upload(second, payload))
    assert [(response.status, await response.json()) for response in responses] == [
        (201, {"result": "imported"}),
        (201, {"result": "imported"}),
    ]

    page = await (await first.get(FILES_URL)).json()
    (file,) = page["files"]
    assert file["metrics_ready"]
    assert file["distance_m"] > 0
    assert file["elapsed_us"] == 0
    response = await first.post(EXPORT_URL, json={"id": file["id"]})
    assert response.status == 200
    assert await response.read() == payload

    for client in (first, second):
        assert (await client.post(VAULT_URL, json={"action": "lock"})).status == 200

    def inspect_vaults():
        for user in (hass_admin_user, hass_read_only_user):
            directory = Path(hass.config.path(".storage", "trackatlas_vaults", user.id))
            with closing(storage.open_vault(directory, user.id, PASSPHRASE)) as db:
                assert db.execute("SELECT count(*) FROM activity_point").fetchone() == (
                    150_000,
                )
                assert db.execute(
                    "SELECT length(content) FROM activity_source"
                ).fetchone() == (size,)

    await hass.async_add_executor_job(inspect_vaults)


async def test_lock_during_upload_prevents_write_after_reunlock(entry, hass_client):
    owner = await hass_client()
    await initialize(owner)
    await unlock(owner)
    source = FIXTURE.read_bytes()
    reading = asyncio.Event()
    release = asyncio.Event()

    async def delayed_source():
        midpoint = len(source) // 2
        yield source[:midpoint]
        reading.set()
        await release.wait()
        yield source[midpoint:]

    async with asyncio.TaskGroup() as tasks:
        attempt = tasks.create_task(
            upload(owner, delayed_source(), **{"Content-Length": str(len(source))})
        )
        await asyncio.wait_for(reading.wait(), timeout=5)
        # One upload holds the read slot. Give the server an observable
        # response proving it has entered the read before changing lock state.
        assert (await upload(owner, source)).status == 429
        assert (await owner.post(VAULT_URL, json={"action": "lock"})).status == 200
        await unlock(owner)
        release.set()
    response = attempt.result()
    assert response.status == 409
    assert await response.json() == {"error": "import_interrupted"}
    assert (await upload(owner, source)).status == 201


@pytest.mark.parametrize("table", ["activity_point", "activity_metrics"])
def test_sql_failure_rolls_back_original_geometry_and_metrics(storage, tmp_path, table):
    directory = tmp_path / "synthetic"
    storage.create_vault(directory, "testowner", PASSPHRASE)
    with closing(storage.open_vault(directory, "testowner", PASSPHRASE)) as db:
        with db:
            db.execute(
                f"""
                CREATE TRIGGER synthetic_write_failure BEFORE INSERT ON {table}
                BEGIN SELECT RAISE(ABORT, 'test fault'); END
                """
            )
        with pytest.raises(storage.STORAGE_ERRORS):
            storage.import_gpx(db, FILENAME, FIXTURE.read_bytes())
        for name in (
            "activity",
            "activity_source",
            "activity_track",
            "activity_segment",
            "activity_point",
            "activity_metrics",
        ):
            assert db.execute(f"SELECT count(*) FROM {name}").fetchone() == (0,)
        with db:
            db.execute("DROP TRIGGER synthetic_write_failure")
        assert storage.import_gpx(db, FILENAME, FIXTURE.read_bytes()) == "imported"


async def test_saved_files_are_private_and_reappear_after_unlock(
    hass,
    entry,
    hass_client,
    hass_client_no_auth,
    hass_read_only_access_token,
):
    owner = await hass_client()
    other = await hass_client(hass_read_only_access_token)
    anonymous = await hass_client_no_auth()
    assert (await anonymous.get(FILES_URL)).status == 401
    for client in (owner, other):
        await initialize(client)
        assert (await client.get(FILES_URL)).status == 409
        await unlock(client)
    assert (await (await owner.get(FILES_URL)).json()) == {
        "files": [],
        "next_cursor": None,
    }
    assert (await upload(owner, FIXTURE.read_bytes())).status == 201
    response = await owner.get(FILES_URL)
    assert response.status == 200
    assert response.headers["Cache-Control"] == "no-store"
    page = await response.json()
    assert page["next_cursor"] is None
    (saved,) = page["files"]
    assert saved["filename"] == FILENAME
    assert len(saved["id"]) == 32
    assert (await (await other.get(FILES_URL)).json()) == {
        "files": [],
        "next_cursor": None,
    }
    assert (
        await owner.get(FILES_URL, headers={"Host": "trackatlas.example"})
    ).status == 400
    assert (await owner.post(VAULT_URL, json={"action": "lock"})).status == 200
    response = await owner.get(FILES_URL)
    assert response.status == 409
    assert await response.json() == {"error": "vault_locked"}
    assert await hass.config_entries.async_reload(entry.entry_id)
    await unlock(owner)
    assert (await (await owner.get(FILES_URL)).json()) == {
        "files": [saved],
        "next_cursor": None,
    }


async def test_saved_file_pages_are_bounded_and_newest_first(entry, hass_client):
    owner = await hass_client()
    await initialize(owner)
    await unlock(owner)
    source = FIXTURE.read_bytes()
    for index in range(51):
        response = await upload(
            owner,
            source + b"\n" * index,
            **{"X-TrackAtlas-Filename": f"synthetic-{index}.gpx"},
        )
        assert response.status == 201

    page = await (await owner.get(FILES_URL)).json()
    assert [file["filename"] for file in page["files"]] == [
        f"synthetic-{index}.gpx" for index in range(50, 0, -1)
    ]
    assert page["next_cursor"]
    response = await owner.get(FILES_URL, params={"before": page["next_cursor"]})
    last_page = await response.json()
    assert [file["filename"] for file in last_page["files"]] == ["synthetic-0.gpx"]
    assert last_page["next_cursor"] is None
    for cursor in ("-1", "9223372036854775808", "invalid"):
        assert (await owner.get(FILES_URL, params={"before": cursor})).status == 400

    ordered = await query_activities(owner)
    assert [row["id"] for row in ordered["files"]] == [
        row["id"] for row in page["files"]
    ]
    next_page = await query_activities(owner, before=ordered["next_cursor"])
    assert [row["id"] for row in next_page["files"]] == [
        row["id"] for row in last_page["files"]
    ]
    assert next_page["next_cursor"] is None


async def test_original_export_preserves_bytes_and_checks_owner_lock_and_transport(
    entry,
    hass_client,
    hass_client_no_auth,
    hass_read_only_access_token,
):
    owner = await hass_client()
    other = await hass_client(hass_read_only_access_token)
    anonymous = await hass_client_no_auth()
    for client in (owner, other):
        await initialize(client)
        await unlock(client)
    source = FIXTURE.read_bytes().replace(b"\n", b"\r\n")
    assert (await upload(owner, source)).status == 201
    page = await (await owner.get(FILES_URL)).json()
    request = {"id": page["files"][0]["id"]}

    assert (await anonymous.post(EXPORT_URL, json=request)).status == 401
    denied = await other.post(EXPORT_URL, json=request)
    assert denied.status == 404
    assert await denied.json() == {"error": "file_not_found"}
    assert (await owner.post(EXPORT_URL, json={"id": "../synthetic.gpx"})).status == 400
    assert (
        await owner.post(
            EXPORT_URL, json=request, headers={"Host": "trackatlas.example"}
        )
    ).status == 400

    response = await owner.post(EXPORT_URL, json=request)
    assert response.status == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Content-Disposition"] == "attachment"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.content_type == "application/octet-stream"
    assert await response.read() == source

    assert (await owner.post(VAULT_URL, json={"action": "lock"})).status == 200
    response = await owner.post(EXPORT_URL, json=request)
    assert response.status == 409
    assert await response.json() == {"error": "vault_locked"}
    assert "Content-Disposition" not in response.headers


async def test_existing_gpx_gets_metrics_without_reimport(
    hass,
    entry,
    storage,
    hass_client,
    hass_admin_user,
    hass_read_only_access_token,
):
    owner = await hass_client()
    other = await hass_client(hass_read_only_access_token)
    for client in (owner, other):
        await initialize(client)
        await unlock(client)
    source = FIXTURE.read_bytes().replace(
        b"<ele>-4</ele>", b"<ele>-4</ele><time>2020-01-01T02:00:00Z</time>"
    )
    assert (await upload(owner, source)).status == 201
    page = await (await owner.get(FILES_URL)).json()
    activity_id = page["files"][0]["id"]
    request = {"id": activity_id}
    assert (await owner.post(VAULT_URL, json={"action": "lock"})).status == 200

    def simulate_older_import():
        directory = Path(
            hass.config.path(".storage", "trackatlas_vaults", hass_admin_user.id)
        )
        with (
            closing(
                storage.open_vault(directory, hass_admin_user.id, PASSPHRASE)
            ) as db,
            db,
        ):
            db.execute(
                "DELETE FROM activity_metrics WHERE activity_id = ?", (activity_id,)
            )

    await hass.async_add_executor_job(simulate_older_import)
    assert (await owner.post(FILES_URL, json=request)).status == 409
    assert (await other.post(FILES_URL, json=request)).status == 404

    await unlock(owner)
    page = await (await owner.get(FILES_URL)).json()
    assert not page["files"][0]["metrics_ready"]
    for _ in range(2):
        response = await owner.post(FILES_URL, json=request)
        assert response.status == 200
        assert response.headers["Cache-Control"] == "no-store"
    page = await (await owner.get(FILES_URL)).json()
    (file,) = page["files"]
    assert file["metrics_ready"]
    assert file["distance_m"] == pytest.approx(110.574, abs=0.002)
    assert file["elapsed_us"] == 7_200_000_000
    response = await owner.post(EXPORT_URL, json=request)
    assert await response.read() == source


TIMED_POINT_A = (
    b"<trkpt lat='0' lon='0'><ele>0</ele><time>2020-01-01T00:00:00Z</time></trkpt>"
)
TIMED_POINT_B = (
    b"<trkpt lat='0.001' lon='0.002'><ele>3</ele>"
    b"<time>2020-01-01T00:00:05Z</time></trkpt>"
)


def timed_gpx(points=TIMED_POINT_A + TIMED_POINT_B):
    return GPX_START + b"<trk><trkseg>" + points + b"</trkseg></trk>" + GPX_END


def equivalent_timed_gpx():
    return (
        timed_gpx()
        .replace(b"<trk>", b"<trk><name>Reformatted synthetic track</name>\r\n")
        .replace(b"lat='0' lon='0'", b"lon='-0.00' lat='0.000'")
        .replace(b"<ele>0</ele>", b"<ele>-0.000</ele>")
        .replace(b"2020-01-01T00:00:05Z", b"2020-01-01T02:00:05+02:00")
    )


async def test_normalized_duplicate_keeps_the_first_original_in_its_own_vault(
    hass,
    entry,
    hass_client,
    hass_read_only_access_token,
):
    owner = await hass_client()
    other = await hass_client(hass_read_only_access_token)
    for client in (owner, other):
        await initialize(client)
        await unlock(client)
    original, variant = timed_gpx(), equivalent_timed_gpx()
    assert original != variant
    assert (await upload(owner, original)).status == 201
    assert await (await upload(owner, original)).json() == {"result": "duplicate"}
    response = await upload(
        owner, variant, **{"X-TrackAtlas-Filename": "same-track.gpx"}
    )
    assert response.status == 200
    assert await response.json() == {"result": "normalized_duplicate"}
    assert (await upload(other, variant)).status == 201

    assert await hass.config_entries.async_reload(entry.entry_id)
    await unlock(owner)
    assert await (await upload(owner, variant)).json() == {
        "result": "normalized_duplicate"
    }
    page = await (await owner.get(FILES_URL)).json()
    (file,) = page["files"]
    assert file["filename"] == FILENAME
    response = await owner.post(EXPORT_URL, json={"id": file["id"]})
    assert await response.read() == original


@pytest.mark.parametrize(
    "different",
    [
        timed_gpx().replace(b"0.001", b"0.001001"),
        timed_gpx().replace(b"<ele>3</ele>", b""),
        timed_gpx().replace(b"00:00:05Z", b"00:00:06Z"),
        timed_gpx().replace(b"</trkpt><trkpt", b"</trkpt></trkseg><trkseg><trkpt"),
        timed_gpx().replace(
            b"</trkpt><trkpt", b"</trkpt></trkseg></trk><trk><trkseg><trkpt"
        ),
        timed_gpx(TIMED_POINT_B + TIMED_POINT_A),
    ],
    ids=["coordinate", "elevation", "timestamp", "segment", "track", "point-order"],
)
def test_distinct_normalized_tracks_are_not_skipped(storage, tmp_path, different):
    directory = tmp_path / "synthetic"
    storage.create_vault(directory, "testowner", PASSPHRASE)
    with closing(storage.open_vault(directory, "testowner", PASSPHRASE)) as db:
        assert storage.import_gpx(db, FILENAME, timed_gpx()) == "imported"
        assert storage.import_gpx(db, "different.gpx", different) == "imported"
        assert db.execute("SELECT COUNT(*) FROM activity_source").fetchone() == (2,)


@pytest.mark.parametrize(
    "source",
    [
        timed_gpx().replace(b"<time>2020-01-01T00:00:05Z</time>", b""),
        timed_gpx()
        .replace(b"<time>2020-01-01T00:00:05Z</time>", b"")
        .replace(b"<time>2020-01-01T00:00:00Z</time>", b""),
        timed_gpx().replace(b"00:00:05Z", b"00:00:00Z"),
        timed_gpx(TIMED_POINT_B + TIMED_POINT_A),
    ],
    ids=["one-missing", "both-missing", "same-instant", "backwards"],
)
def test_unreliably_timed_tracks_use_only_exact_byte_duplicates(
    storage, tmp_path, source
):
    directory = tmp_path / "synthetic"
    storage.create_vault(directory, "testowner", PASSPHRASE)
    with closing(storage.open_vault(directory, "testowner", PASSPHRASE)) as db:
        assert storage.import_gpx(db, FILENAME, source) == "imported"
        assert storage.import_gpx(db, "copy.gpx", source) == "duplicate"
        assert storage.import_gpx(db, "reformatted.gpx", source + b"\n") == "imported"
        assert db.execute("SELECT digest FROM activity_gpx_fingerprint").fetchall() == [
            (None,),
            (None,),
        ]


async def test_v2_upgrade_finds_legacy_match_without_replacing_source(
    hass,
    entry,
    storage,
    hass_client,
    hass_admin_user,
):
    owner = await hass_client()
    await initialize(owner)
    await unlock(owner)
    original = timed_gpx()
    assert (await upload(owner, original)).status == 201
    assert (await owner.post(VAULT_URL, json={"action": "lock"})).status == 200

    def simulate_v2():
        directory = Path(
            hass.config.path(".storage", "trackatlas_vaults", hass_admin_user.id)
        )
        with (
            closing(
                storage.open_vault(directory, hass_admin_user.id, PASSPHRASE)
            ) as db,
            db,
        ):
            db.execute("BEGIN IMMEDIATE")
            db.execute("DROP TABLE activity_map_speed_bound")
            db.execute("DROP TABLE activity_speed_cache")
            db.execute("DROP TABLE activity_overview")
            db.execute("DROP TABLE activity_segment_bounds")
            db.execute("DROP TABLE activity_road_unmatched")
            db.execute("DROP TABLE activity_road_match")
            db.execute("DROP TABLE activity_gpx_fingerprint")
            db.execute("DROP INDEX activity_gpx_first_point")
            db.execute("DROP TABLE poster_style")
            db.execute("DROP TABLE activity_road_screen_cache")
            db.execute("DROP TABLE activity_road_preference")
            db.execute("PRAGMA user_version = 2")

    await hass.async_add_executor_job(simulate_v2)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await unlock(owner)
    response = await upload(owner, equivalent_timed_gpx())
    assert response.status == 200
    assert await response.json() == {"result": "normalized_duplicate"}
    page = await (await owner.get(FILES_URL)).json()
    (file,) = page["files"]
    response = await owner.post(EXPORT_URL, json={"id": file["id"]})
    assert await response.read() == original


def test_legacy_comparisons_are_bounded_and_resume_on_retry(storage, tmp_path):
    directory = tmp_path / "synthetic"
    storage.create_vault(directory, "testowner", PASSPHRASE)
    with closing(storage.open_vault(directory, "testowner", PASSPHRASE)) as db:
        for index in range(1, 10):
            variant = timed_gpx().replace(b"0.002", f"0.00{index}".encode())
            assert storage.import_gpx(db, f"older-{index}.gpx", variant) == "imported"

        with db:
            db.execute("DELETE FROM activity_gpx_fingerprint")
        distinct = timed_gpx().replace(b"0.002", b"0.02")
        assert storage.import_gpx(db, FILENAME, distinct) == "duplicate_check_pending"
        assert db.execute(
            "SELECT COUNT(*) FROM activity_gpx_fingerprint"
        ).fetchone() == (8,)
        assert db.execute("SELECT COUNT(*) FROM activity_source").fetchone() == (9,)

        assert storage.import_gpx(db, FILENAME, distinct) == "imported"
        assert db.execute("SELECT COUNT(*) FROM activity_source").fetchone() == (10,)
        assert db.execute(
            "SELECT COUNT(*) FROM activity_gpx_fingerprint"
        ).fetchone() == (10,)


async def test_preview_reports_synthetic_summary_without_writing_to_the_vault(
    hass,
    entry,
    hass_client,
    hass_client_no_auth,
    hass_admin_user,
):
    await hass.config.async_set_time_zone("UTC")
    owner = await hass_client()
    anonymous = await hass_client_no_auth()
    source = FIXTURE.read_bytes()
    assert (await upload(anonymous, source, endpoint=PREVIEW_URL)).status == 401
    await initialize(owner)
    assert (await upload(owner, source, endpoint=PREVIEW_URL)).status == 409
    await unlock(owner)

    database = Path(
        hass.config.path(
            ".storage", "trackatlas_vaults", hass_admin_user.id, "vault.db"
        )
    )
    before = database.read_bytes()
    response = await upload(owner, source, endpoint=PREVIEW_URL)
    assert response.status == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert await response.json() == {
        "preview": {
            "name": "TRACKATLAS_SYNTHETIC_GPX_TRACK",
            "tracks": 2,
            "segments": 3,
            "points": 4,
            "distance_m": pytest.approx(110.574, abs=0.002),
            "elapsed_us": None,
            "gpx_year": "2020",
        }
    }
    assert database.read_bytes() == before
    assert await (await owner.get(FILES_URL)).json() == {
        "files": [],
        "next_cursor": None,
    }
    assert (await upload(owner, source)).status == 201


async def test_preview_rejects_bad_transport_and_invalid_or_large_source(
    entry, hass_client
):
    owner = await hass_client()
    await initialize(owner)
    await unlock(owner)
    source = FIXTURE.read_bytes()
    for payload, headers, expected in (
        (source, {"Host": "trackatlas.example"}, 400),
        (b"<gpx>", {}, 400),
        (b"x" * (16 * 1024 * 1024 + 1), {}, 413),
    ):
        response = await upload(owner, payload, endpoint=PREVIEW_URL, **headers)
        assert response.status == expected
        assert "preview" not in await response.json()
    assert await (await owner.get(FILES_URL)).json() == {
        "files": [],
        "next_cursor": None,
    }


async def test_edit_activity_metadata_preserves_original_and_recorded_data(
    hass, entry, storage, hass_client, hass_admin_user, caplog
):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    source = FIXTURE.read_bytes()
    assert (await upload(client, source)).status == 201
    activity_id = (await (await client.get(FILES_URL)).json())["files"][0]["id"]
    selection = {"id": activity_id}
    directory = Path(
        hass.config.path(".storage", "trackatlas_vaults", hass_admin_user.id)
    )

    def recorded_rows():
        with closing(
            storage.open_vault(directory, hass_admin_user.id, PASSPHRASE)
        ) as db:
            return [
                db.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()
                for table in (
                    "activity_source",
                    "activity_track",
                    "activity_segment",
                    "activity_point",
                    "activity_metrics",
                    "activity_gpx_fingerprint",
                )
            ]

    before = await hass.async_add_executor_job(recorded_rows)
    response = await client.post(METADATA_URL, json=selection)
    assert response.status == 200 and response.headers["Cache-Control"] == "no-store"
    original = await response.json()
    assert original["revision"] == 1
    assert original["rating"] is None and original["date_override"] is None
    changed = {
        "name": "  TRACKATLAS_SYNTHETIC_RENAME  ",
        "notes": "<b>Synthetic notes</b>\nSecond line",
        "rating": 5,
        "favorite": True,
        "date_override": "2024-02-29",
        "revision": 1,
    }
    response = await client.put(METADATA_URL, json=selection | changed)
    assert response.status == 200 and response.headers["Cache-Control"] == "no-store"
    saved = original | changed | {"name": changed["name"].strip(), "revision": 2}
    assert (await (await client.post(METADATA_URL, json=selection)).json()) == saved

    stale = await client.put(METADATA_URL, json=selection | original)
    assert stale.status == 409
    assert await stale.json() == {"error": "metadata_stale"}
    assert (await (await client.post(METADATA_URL, json=selection)).json()) == saved

    page = await (await client.get(FILES_URL)).json()
    assert page["files"][0]["name"] == saved["name"]
    assert page["files"][0]["filename"] == FILENAME
    assert "notes" not in page["files"][0]
    assert (await (await client.post(EXPORT_URL, json=selection)).read()) == source
    assert await hass.async_add_executor_job(recorded_rows) == before

    assert await hass.config_entries.async_reload(entry.entry_id)
    assert (await client.post(METADATA_URL, json=selection)).status == 409
    await unlock(client)
    assert (await (await client.post(METADATA_URL, json=selection)).json()) == saved
    cleared = saved | {
        "notes": None,
        "rating": None,
        "favorite": False,
        "date_override": None,
    }
    assert (await client.put(METADATA_URL, json=selection | cleared)).status == 200
    assert (await (await client.post(METADATA_URL, json=selection)).json()) == (
        cleared | {"revision": 3}
    )
    assert await hass.async_add_executor_job(recorded_rows) == before
    for private_text in (saved["name"], saved["notes"]):
        assert private_text not in caplog.text
        assert private_text.encode() not in (directory / "vault.db").read_bytes()


async def test_activity_metadata_rejects_bad_fields_and_access(
    entry, hass_client, hass_client_no_auth, hass_read_only_access_token, monkeypatch
):
    owner = await hass_client()
    guest = await hass_client(hass_read_only_access_token)
    anonymous = await hass_client_no_auth()
    await initialize(owner)
    await unlock(owner)
    assert (await upload(owner, FIXTURE.read_bytes())).status == 201
    activity_id = (await (await owner.get(FILES_URL)).json())["files"][0]["id"]
    selection = {"id": activity_id}
    original = await (await owner.post(METADATA_URL, json=selection)).json()
    update = selection | original

    for changes in (
        {"name": "  "},
        {"name": "x" * 256},
        {"notes": "x" * 2001},
        {"notes": "\ud800"},
        {"notes": "synthetic\x00notes"},
        {"rating": True},
        {"rating": 1.0},
        {"rating": 6},
        {"favorite": 1},
        {"date_override": "2025-02-29"},
        {"date_override": "20240229"},
        {"revision": False},
        {"recorded_at_us": 0},
        {"id": "invalid"},
        {"notes": "x" * (32 * 1024)},
    ):
        response = await owner.put(METADATA_URL, json=update | changes)
        assert response.status == 400
        assert await response.json() == {"error": "metadata_invalid"}
    assert (await (await owner.post(METADATA_URL, json=selection)).json()) == original

    assert (await anonymous.post(METADATA_URL, json=selection)).status == 401
    assert (await anonymous.put(METADATA_URL, json=update)).status == 401
    await initialize(guest)
    await unlock(guest)
    assert (await guest.post(METADATA_URL, json=selection)).status == 404
    assert (await guest.put(METADATA_URL, json=update)).status == 404
    vault_api = import_module("custom_components.trackatlas.vault_api")
    with monkeypatch.context() as patch:
        patch.setattr(
            vault_api, "_classify_transport", lambda _: vault_api.Transport.OTHER_HTTP
        )
        for method, body in ((owner.post, selection), (owner.put, update)):
            response = await method(METADATA_URL, json=body)
            assert response.status == 400
            assert await response.json() == {"error": "secure_transport"}
    assert (await owner.post(VAULT_URL, json={"action": "lock"})).status == 200
    assert (await owner.post(METADATA_URL, json=selection)).status == 409
    assert (await owner.put(METADATA_URL, json=update)).status == 409


def classification(kind, name, **overrides):
    return {"kind": kind, "id": None, "name": name} | overrides


async def create_classification(client, kind, name, **options):
    body = classification(kind, name, **options)
    response = await client.post(CLASSIFICATIONS_URL, json=body)
    assert response.status == 200
    assert response.headers["Cache-Control"] == "no-store"
    return body | await response.json()


async def test_equipment_last_used_uses_latest_effective_date(
    hass, entry, storage, hass_admin_user, hass_client, hass_client_no_auth
):
    await hass.config.async_set_time_zone("America/New_York")
    client = await hass_client()
    anonymous = await hass_client_no_auth()
    await initialize(client)
    await unlock(client)
    sources = {
        "first.gpx": timed_gpx().replace(
            b"2020-01-01T00:00:00Z", b"2024-03-11T03:59:59Z"
        ),
        "second.gpx": timed_gpx().replace(
            b"2020-01-01T00:00:00Z", b"2024-03-12T10:00:00Z"
        ),
        "undated.gpx": timed_gpx().replace(TIMED_POINT_A, b"<trkpt lat='0' lon='0'/>"),
    }
    for filename, source in sources.items():
        assert (
            await upload(client, source, **{"X-TrackAtlas-Filename": filename})
        ).status == 201
    files = {row["filename"]: row for row in await saved_activities(client)}
    used = await create_classification(client, "equipment", "Used")
    shared = await create_classification(client, "equipment", "Shared")
    undated = await create_classification(client, "equipment", "Undated")
    unused = await create_classification(client, "equipment", "Unused")
    category = await create_classification(client, "category", "Category")
    for filename, ids, override in (
        ("first.gpx", [used["id"], shared["id"]], None),
        ("second.gpx", [used["id"]], "2024-03-09"),
        ("undated.gpx", [undated["id"]], None),
    ):
        selection = {"id": files[filename]["id"]}
        metadata = await (await client.post(METADATA_URL, json=selection)).json()
        metadata["associations"]["equipment"] = ids
        assert (
            await client.put(
                METADATA_URL,
                json=metadata | selection | {"date_override": override},
            )
        ).status == 200

    url = CLASSIFICATIONS_URL + "?include_last_used=1"

    async def catalog():
        response = await client.get(url)
        assert response.status == 200
        assert response.headers["Cache-Control"] == "no-store"
        return {item["id"]: item for item in (await response.json())["items"]}

    result = await catalog()
    assert result[used["id"]]["last_used_date"] == "2024-03-10"
    assert result[shared["id"]]["last_used_date"] == "2024-03-10"
    assert result[undated["id"]]["last_used_date"] is None
    assert result[undated["id"]]["usage_count"] == 1
    assert result[unused["id"]]["last_used_date"] is None
    assert result[unused["id"]]["usage_count"] == 0
    assert "last_used_date" not in result[category["id"]]
    legacy = await (await client.get(CLASSIFICATIONS_URL)).json()
    assert all("last_used_date" not in item for item in legacy["items"])

    directory = Path(
        hass.config.path(".storage", "trackatlas_vaults", hass_admin_user.id)
    )

    def remove_legacy_metrics():
        with (
            closing(
                storage.open_vault(directory, hass_admin_user.id, PASSPHRASE)
            ) as db,
            db,
        ):
            db.execute(
                "DELETE FROM activity_metrics WHERE activity_id = ?",
                (files["first.gpx"]["id"],),
            )

    await hass.async_add_executor_job(remove_legacy_metrics)
    assert (await catalog())[shared["id"]]["last_used_date"] == "2024-03-10"
    await query_activities(client, period="day", anchor="2020-01-01")
    assert (await catalog())[used["id"]]["last_used_date"] == "2024-03-10"

    selection = {"id": files["second.gpx"]["id"]}
    metadata = await (await client.post(METADATA_URL, json=selection)).json()
    assert (
        await client.put(
            METADATA_URL, json=metadata | selection | {"date_override": "2025-01-01"}
        )
    ).status == 200
    assert (await catalog())[used["id"]]["last_used_date"] == "2025-01-01"
    metadata = await (await client.post(METADATA_URL, json=selection)).json()
    metadata["associations"]["equipment"] = []
    assert (await client.put(METADATA_URL, json=metadata | selection)).status == 200
    assert (await catalog())[used["id"]]["last_used_date"] == "2024-03-10"
    first = {"id": files["first.gpx"]["id"]}
    first_metadata = await (await client.post(METADATA_URL, json=first)).json()
    assert (
        await client.delete(
            FILES_URL,
            json=first | {"revision": first_metadata["revision"], "confirm": True},
        )
    ).status == 200
    assert (await catalog())[used["id"]]["last_used_date"] is None
    assert (await anonymous.get(url)).status == 401
    invalid = await client.get(CLASSIFICATIONS_URL + "?include_last_used=invalid")
    assert invalid.status == 400
    assert (await client.post(VAULT_URL, json={"action": "lock"})).status == 200
    assert (await client.get(url)).status == 409


async def test_name_only_classifications_confirm_detach_and_preserve_activities(
    hass, entry, hass_client
):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    source = FIXTURE.read_bytes()
    assert (await upload(client, source)).status == 201
    activity_id = (await (await client.get(FILES_URL)).json())["files"][0]["id"]
    payload = {"id": activity_id}
    metadata = await (await client.post(METADATA_URL, json=payload)).json()
    category = await create_classification(client, "category", "  Synthetic   Route ")
    second_category = await create_classification(client, "category", "Synthetic other")
    equipment = await create_classification(client, "equipment", "Synthetic Route")
    second_equipment = await create_classification(client, "equipment", "Synthetic kit")
    tag = await create_classification(client, "tag", "Synthetic label")
    second_tag = await create_classification(client, "tag", "Synthetic weekend")
    duplicate = await client.post(
        CLASSIFICATIONS_URL, json=classification("category", "Ｓｙｎｔｈｅｔｉｃ route")
    )
    assert duplicate.status == 409
    assert await duplicate.json() == {"error": "classification_duplicate"}
    expected_links = {
        "category": sorted([category["id"], second_category["id"]]),
        "equipment": sorted([equipment["id"], second_equipment["id"]]),
        "tag": sorted([tag["id"], second_tag["id"]]),
    }
    assert (
        await client.put(
            METADATA_URL, json=payload | metadata | {"associations": expected_links}
        )
    ).status == 200

    updated = category | {"name": "Synthetic renamed route"}
    assert (await client.post(CLASSIFICATIONS_URL, json=updated)).status == 200
    for label in (updated, equipment, tag):
        denied = await client.delete(
            CLASSIFICATIONS_URL, json={"kind": label["kind"], "id": label["id"]}
        )
        assert denied.status == 409
        assert await denied.json() == {"error": "classification_in_use"}

    assert await hass.config_entries.async_reload(entry.entry_id)
    await unlock(client)
    response = await client.get(CLASSIFICATIONS_URL)
    assert response.status == 200
    assert response.headers["Cache-Control"] == "no-store"
    catalog = {item["id"]: item for item in (await response.json())["items"]}
    assert catalog[category["id"]] == updated | {"usage_count": 1}
    assert catalog[equipment["id"]] == equipment | {"usage_count": 1}
    assert catalog[tag["id"]] == tag | {"usage_count": 1}
    metadata = await (await client.post(METADATA_URL, json=payload)).json()
    assert metadata["associations"] == expected_links
    assert metadata["revision"] == 2

    request = {"kind": "tag", "id": tag["id"], "confirmed_usage": 2}
    assert (await client.delete(CLASSIFICATIONS_URL, json=request)).status == 409
    assert (
        await client.delete(CLASSIFICATIONS_URL, json=request | {"confirmed_usage": 1})
    ).status == 200
    assert (
        await client.delete(CLASSIFICATIONS_URL, json={"kind": "tag", "id": tag["id"]})
    ).status == 404
    assert (await (await client.post(EXPORT_URL, json=payload)).read()) == source
    final = await (await client.post(METADATA_URL, json=payload)).json()
    assert final["associations"] == expected_links | {"tag": [second_tag["id"]]}
    assert final["revision"] == 3


async def test_category_track_color_overrides_default_and_survives_reload(
    hass, entry, hass_client
):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    assert (await upload(client, FIXTURE.read_bytes())).status == 201
    activity_id = (await saved_activities(client))[0]["id"]
    selection = {"id": activity_id}
    metadata = await (await client.post(METADATA_URL, json=selection)).json()
    alpha = await create_classification(client, "category", "Alpine", color="#be123c")
    second = await create_classification(
        client, "category", "Woodland", color="#047857"
    )
    for category, icon in ((alpha, "ski"), (second, "hiking")):
        assert (
            await client.post(CLASSIFICATIONS_URL, json=category | {"icon": icon})
        ).status == 200
    for kind, icon in (("tag", "ski"), ("category", "<svg>")):
        invalid = classification(kind, "Invalid icon") | {"icon": icon}
        assert (await client.post(CLASSIFICATIONS_URL, json=invalid)).status == 400
    for kind, color in (("tag", "#123456"), ("category", "red")):
        invalid = classification(kind, "Invalid color", color=color)
        assert (await client.post(CLASSIFICATIONS_URL, json=invalid)).status == 400
    assert (
        await client.put(
            METADATA_URL,
            json=metadata
            | selection
            | {
                "associations": {
                    "category": [second["id"], alpha["id"]],
                    "equipment": [],
                    "tag": [],
                }
            },
        )
    ).status == 200
    # Name-only updates from older clients preserve the color.
    rename = {"kind": "category", "id": alpha["id"], "name": "Alpine ride"}
    assert (await client.post(CLASSIFICATIONS_URL, json=rename)).status == 200
    assert await hass.config_entries.async_reload(entry.entry_id)
    await unlock(client)

    activity = (await query_activities(client))["files"][0]
    assert activity["route_color"] == "#BE123C"
    assert activity["category_icon"] == "ski"
    assert activity["category_icons"] == {"Alpine ride": "ski", "Woodland": "hiking"}
    for category, expected in ((rename, "hiking"), (second, None)):
        assert (
            await client.post(CLASSIFICATIONS_URL, json=category | {"icon": None})
        ).status == 200
        assert (await query_activities(client))["files"][0].get(
            "category_icon"
        ) == expected
    assert "category_icons" not in (await query_activities(client))["files"][0]

    url = "/api/trackatlas/activity-map"
    query = {"filters": activity_filters(), "mode": "routes"}
    routes = await (await client.post(url, json=query)).json()
    assert routes["route_colors"] == {activity_id: "#BE123C"}
    heat = await (await client.post(url, json=query | {"mode": "heatmap"})).json()
    assert "route_colors" not in heat
    for category, expected in ((rename, {activity_id: "#047857"}), (second, None)):
        assert (
            await client.post(CLASSIFICATIONS_URL, json=category | {"color": None})
        ).status == 200
        routes = await (await client.post(url, json=query)).json()
        assert routes.get("route_colors") == expected
        activity = (await query_activities(client))["files"][0]
        expected_color = next(iter(expected.values())) if expected else None
        assert activity.get("route_color") == expected_color


async def test_association_rollback_and_classification_vault_isolation(
    entry, hass_client, hass_client_no_auth, hass_read_only_access_token
):
    owner = await hass_client()
    other = await hass_client(hass_read_only_access_token)
    anonymous = await hass_client_no_auth()
    for client in (owner, other):
        await initialize(client)
        await unlock(client)
        assert (await upload(client, FIXTURE.read_bytes())).status == 201
    category = await create_classification(owner, "category", "Synthetic category")
    tag = await create_classification(owner, "tag", "Synthetic private tag")
    unavailable = await create_classification(
        other, "equipment", "Synthetic foreign kit"
    )
    other_tag = await create_classification(other, "tag", "Synthetic private tag")
    assert (await anonymous.get(CLASSIFICATIONS_URL)).status == 401
    assert (await anonymous.post(CLASSIFICATIONS_URL, json=tag)).status == 401
    assert (await (await other.get(CLASSIFICATIONS_URL)).json()) == {
        "items": [unavailable | {"usage_count": 0}, other_tag | {"usage_count": 0}]
    }
    assert (
        await other.post(
            CLASSIFICATIONS_URL, json=tag | {"name": "Synthetic foreign rename"}
        )
    ).status == 404
    assert (
        await other.delete(CLASSIFICATIONS_URL, json={"kind": "tag", "id": tag["id"]})
    ).status == 404
    payload = {"id": (await (await owner.get(FILES_URL)).json())["files"][0]["id"]}
    current = await (await owner.post(METADATA_URL, json=payload)).json()
    for links in (
        {"category": [category["id"]], "equipment": [unavailable["id"]], "tag": []},
        {"category": [category["id"]], "equipment": [], "tag": [other_tag["id"]]},
    ):
        result = await owner.put(
            METADATA_URL,
            json=payload
            | current
            | {"name": "Synthetic failed edit", "associations": links},
        )
        assert result.status == 409
        assert await result.json() == {"error": "classification_unavailable"}
        assert (await (await owner.post(METADATA_URL, json=payload)).json()) == current
    for links in (
        {"category": [category["id"], category["id"]], "equipment": [], "tag": []},
        {"category": [], "equipment": [], "tag": ["invalid"]},
        {"category": [], "equipment": []},
    ):
        assert (
            await owner.put(
                METADATA_URL, json=payload | current | {"associations": links}
            )
        ).status == 400
    assert (
        await owner.post(
            CLASSIFICATIONS_URL,
            json=classification("tag", "Synthetic", description="Legacy field"),
        )
    ).status == 400
    assert (await owner.post(VAULT_URL, json={"action": "lock"})).status == 200
    assert (await owner.get(CLASSIFICATIONS_URL)).status == 409
    assert (await owner.post(CLASSIFICATIONS_URL, json=tag)).status == 409


async def saved_activities(client):
    return (await (await client.get(FILES_URL)).json())["files"]


def bulk_edit(activities, kind, operation, labels, *, confirm=False):
    return {
        "activities": {row["id"]: row["revision"] for row in activities},
        "kind": kind,
        "operation": operation,
        "labels": labels,
        "confirm": confirm,
    }


async def test_bulk_add_remove_replace_preserves_other_links_and_original_gpx(
    hass, entry, hass_client
):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    sources = {}
    for index in range(3):
        filename = f"synthetic-{index}.gpx"
        content = FIXTURE.read_bytes() + f"<!-- synthetic {index} -->".encode()
        sources[filename] = content
        assert (
            await upload(
                client, content, Host="127.0.0.1", **{"X-TrackAtlas-Filename": filename}
            )
        ).status == 201
    baseline = await saved_activities(client)
    selected = baseline[:2]
    selected_ids = {row["id"] for row in selected}
    category = (await create_classification(client, "category", "Synthetic category"))[
        "id"
    ]
    equipment = (await create_classification(client, "equipment", "Synthetic bicycle"))[
        "id"
    ]
    tag = (await create_classification(client, "tag", "Synthetic tag"))["id"]
    second_tag = (await create_classification(client, "tag", "Synthetic replacement"))[
        "id"
    ]

    payload = {
        "activities": {row["id"]: row["revision"] for row in selected},
        "operation": "add",
        "labels_by_kind": {
            "category": [category],
            "equipment": [equipment],
            "tag": [tag],
        },
        "confirm": False,
    }
    response = await client.post(BULK_URL, json=payload)
    assert response.status == 200 and response.headers["Cache-Control"] == "no-store"
    assert set((await response.json())["changed"]) == selected_ids
    selected = (await saved_activities(client))[:2]

    no_change = await client.post(
        BULK_URL, json=bulk_edit(selected, "tag", "add", [tag])
    )
    assert await no_change.json() == {"changed": []}
    assert (await saved_activities(client))[:2] == selected

    for kind, operation, labels in (
        ("category", "remove", [category]),
        ("tag", "replace", [second_tag]),
        ("equipment", "replace", []),
    ):
        payload = bulk_edit(selected, kind, operation, labels)
        assert (await client.post(BULK_URL, json=payload)).status == 400
        response = await client.post(BULK_URL, json=payload | {"confirm": True})
        assert response.status == 200
        assert set((await response.json())["changed"]) == selected_ids
        selected = (await saved_activities(client))[:2]

    assert await hass.config_entries.async_reload(entry.entry_id)
    await unlock(client)
    for row in await saved_activities(client):
        selection = {"id": row["id"]}
        metadata = await (await client.post(METADATA_URL, json=selection)).json()
        expected_tags = [second_tag] if row["id"] in selected_ids else []
        assert metadata["associations"] == {
            "category": [],
            "equipment": [],
            "tag": expected_tags,
        }
        assert metadata["revision"] == (5 if expected_tags else 1)
        assert (
            await (await client.post(EXPORT_URL, json=selection)).read()
        ) == sources[row["filename"]]


async def test_bulk_save_rolls_back_after_link_failure_and_rejects_stale(
    entry, hass_client, monkeypatch
):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    for suffix in (b"", b"<!-- second synthetic track -->"):
        assert (await upload(client, FIXTURE.read_bytes() + suffix)).status == 201
    first, second = await saved_activities(client)
    target = await create_classification(client, "category", "Synthetic replacement")
    keep = await create_classification(client, "category", "Synthetic other")
    label_ids = [target["id"], keep["id"]]
    response = await client.post(
        BULK_URL, json=bulk_edit([first], "category", "add", label_ids)
    )
    assert response.status == 200
    current = await saved_activities(client)
    gear = await create_classification(client, "equipment", "Synthetic gear")
    classifications = import_module("custom_components.trackatlas.classifications")
    write = classifications._write_links

    def fail_equipment(connection, activity_id, kind, existing, links):
        if kind == "equipment":
            raise classifications.ClassificationError("classification_unavailable")
        return write(connection, activity_id, kind, existing, links)

    with monkeypatch.context() as patch:
        patch.setattr(classifications, "_write_links", fail_equipment)
        refused = await client.post(
            BULK_URL,
            json={
                "activities": {row["id"]: row["revision"] for row in current},
                "operation": "replace",
                "labels_by_kind": {
                    "category": [target["id"]],
                    "equipment": [gear["id"]],
                },
                "confirm": True,
            },
        )
    assert refused.status == 409
    assert await refused.json() == {"error": "classification_unavailable"}
    assert await saved_activities(client) == current
    for row, expected in zip(current, (sorted(label_ids), []), strict=True):
        view = await client.post(METADATA_URL, json={"id": row["id"]})
        associations = (await view.json())["associations"]
        assert associations["category"] == expected
        assert associations["equipment"] == []

    stale = await client.post(
        BULK_URL,
        json=bulk_edit(
            [second, first], "category", "remove", [target["id"]], confirm=True
        ),
    )
    assert stale.status == 409
    assert await stale.json() == {"error": "bulk_stale"}
    assert await saved_activities(client) == current

    old = await (await client.post(METADATA_URL, json={"id": first["id"]})).json()
    response = await client.post(
        BULK_URL,
        json=bulk_edit(current, "category", "remove", [target["id"]], confirm=True),
    )
    assert (await response.json())["changed"] == [first["id"]]
    response = await client.put(METADATA_URL, json={"id": first["id"]} | old)
    assert response.status == 409 and await response.json() == {
        "error": "metadata_stale"
    }


async def test_bulk_request_bounds_and_cross_vault_isolation(
    entry, hass_client, hass_client_no_auth, hass_read_only_access_token
):
    client = await hass_client()
    other = await hass_client(hass_read_only_access_token)
    for owner in (client, other):
        await initialize(owner)
        await unlock(owner)
        assert (await upload(owner, FIXTURE.read_bytes())).status == 201
    label = (await create_classification(client, "tag", "Synthetic private tag"))["id"]
    selected = await saved_activities(client)
    other_activities = await saved_activities(other)
    payload = bulk_edit(selected, "tag", "add", [label])
    anonymous = await hass_client_no_auth()
    assert (await anonymous.post(BULK_URL, json=payload)).status == 401
    assert (await other.post(BULK_URL, json=payload)).status == 409
    foreign_label = await other.post(
        BULK_URL, json=bulk_edit(other_activities, "tag", "add", [label])
    )
    assert foreign_label.status == 409
    assert await foreign_label.json() == {"error": "classification_unavailable"}
    for invalid in (
        {"activities": {}},
        {"activities": {f"{index:032x}": 1 for index in range(1_001)}},
        {"activities": {selected[0]["id"]: True}},
        {"labels": [label, label]},
        {"labels": [f"{index:032x}" for index in range(51)]},
        {"labels": []},
        {"kind": "activity"},
        {"operation": "delete"},
        {"operation": "remove", "confirm": "yes"},
    ):
        response = await client.post(BULK_URL, json=payload | invalid)
        assert response.status == 400
        assert await response.json() == {"error": "bulk_invalid"}
    assert await saved_activities(client) == selected
    assert await saved_activities(other) == other_activities
    max_selection = {f"{index:032x}": 2**53 - 2 for index in range(1_000)}
    response = await client.post(BULK_URL, json=payload | {"activities": max_selection})
    assert response.status == 409 and await response.json() == {"error": "bulk_stale"}
    response = await client.post(
        "/api/trackatlas/bulk-delete",
        json={
            "activities": [
                {"id": activity_id, "revision": revision}
                for activity_id, revision in max_selection.items()
            ],
            "confirm": True,
        },
    )
    assert response.status == 409 and await response.json() == {"error": "delete_stale"}
    assert (await client.post(VAULT_URL, json={"action": "lock"})).status == 200
    response = await client.post(BULK_URL, json=payload)
    assert response.status == 409 and await response.json() == {"error": "vault_locked"}


async def test_confirmed_activity_delete_cascades_and_preserves_shared_records(
    hass, entry, storage, hass_client, hass_admin_user
):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    retained = FIXTURE.read_bytes()
    removed = timed_gpx()
    assert (await upload(client, retained)).status == 201
    assert (
        await upload(
            client, removed, **{"X-TrackAtlas-Filename": "synthetic-delete.gpx"}
        )
    ).status == 201
    selected = await saved_activities(client)
    target, survivor = selected
    target_id = target["id"]
    for kind in ("category", "equipment", "tag"):
        label = await create_classification(client, kind, "Shared synthetic " + kind)
        response = await client.post(
            BULK_URL, json=bulk_edit(selected, kind, "add", [label["id"]])
        )
        assert response.status == 200
        selected = await saved_activities(client)

    before_labels = await (await client.get(CLASSIFICATIONS_URL)).json()
    survivor_before = await (
        await client.post(METADATA_URL, json={"id": survivor["id"]})
    ).json()
    assert (await (await upload(client, equivalent_timed_gpx())).json()) == {
        "result": "normalized_duplicate"
    }
    request = {"id": target_id, "revision": selected[0]["revision"], "confirm": True}
    response = await client.delete(FILES_URL, json=request)
    assert response.status == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert await response.json() == {"result": "deleted"}
    assert (await client.delete(FILES_URL, json=request)).status == 404
    assert (await client.post(EXPORT_URL, json={"id": target_id})).status == 404
    assert (await client.post(METADATA_URL, json={"id": target_id})).status == 404
    assert (await client.post(FILES_URL, json={"id": target_id})).status == 404
    assert await saved_activities(client) == [selected[1]]
    actual_labels = await (await client.get(CLASSIFICATIONS_URL)).json()
    assert actual_labels["items"] == [
        item | {"usage_count": item["usage_count"] - 1}
        for item in before_labels["items"]
    ]
    assert (
        await (await client.post(METADATA_URL, json={"id": survivor["id"]})).json()
    ) == (survivor_before)

    directory = Path(
        hass.config.path(".storage", "trackatlas_vaults", hass_admin_user.id)
    )

    def verify_cascade():
        with closing(
            storage.open_vault(directory, hass_admin_user.id, PASSPHRASE)
        ) as db:
            assert db.execute("SELECT id FROM activity").fetchall() == [
                (survivor["id"],)
            ]
            for table in (
                "activity_source",
                "activity_track",
                "activity_segment",
                "activity_point",
                "activity_metrics",
                "activity_gpx_fingerprint",
                "activity_category",
                "activity_equipment",
                "activity_tag",
            ):
                assert db.execute(
                    f"SELECT DISTINCT activity_id FROM {table}"
                ).fetchall() == [(survivor["id"],)]
            assert db.execute("PRAGMA foreign_key_check").fetchall() == []

    await hass.async_add_executor_job(verify_cascade)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await unlock(client)
    assert await saved_activities(client) == [selected[1]]
    assert (
        await (await client.post(EXPORT_URL, json={"id": survivor["id"]})).read()
    ) == retained
    assert (await upload(client, equivalent_timed_gpx())).status == 201


async def test_activity_delete_requires_current_revision_confirmation_and_vault_access(
    entry, hass_client, hass_client_no_auth, hass_read_only_access_token, monkeypatch
):
    client = await hass_client()
    other = await hass_client(hass_read_only_access_token)
    for owner in (client, other):
        await initialize(owner)
        await unlock(owner)
        assert (await upload(owner, FIXTURE.read_bytes())).status == 201
    target = (await saved_activities(client))[0]
    other_target = (await saved_activities(other))[0]
    request = {"id": target["id"], "revision": target["revision"], "confirm": True}
    for invalid in (
        {"confirm": False},
        {"confirm": 1},
        {"revision": True},
        {"id": "../synthetic.gpx"},
        {"unexpected": True},
    ):
        result = await client.delete(FILES_URL, json=request | invalid)
        assert result.status == 400
        assert await result.json() == {"error": "delete_invalid"}
    result = await client.delete(FILES_URL, json={"id": target["id"], "revision": 1})
    assert result.status == 400

    anonymous = await hass_client_no_auth()
    assert (await anonymous.delete(FILES_URL, json=request)).status == 401
    assert (await other.delete(FILES_URL, json=request)).status == 404
    assert (
        await client.delete(FILES_URL, json=request | {"id": other_target["id"]})
    ).status == 404
    vault_api = import_module("custom_components.trackatlas.vault_api")
    with monkeypatch.context() as patch:
        patch.setattr(
            vault_api, "_classify_transport", lambda _: vault_api.Transport.OTHER_HTTP
        )
        result = await client.delete(FILES_URL, json=request)
        assert result.status == 400 and await result.json() == {
            "error": "secure_transport"
        }

    selection = {"id": target["id"]}
    current = await (await client.post(METADATA_URL, json=selection)).json()
    updated = current | selection | {"name": "New synthetic name"}
    assert (await client.put(METADATA_URL, json=updated)).status == 200
    result = await client.delete(FILES_URL, json=request)
    assert result.status == 409 and await result.json() == {"error": "delete_stale"}
    assert (await saved_activities(client))[0]["name"] == updated["name"]
    assert await saved_activities(other) == [other_target]
    assert (await client.post(VAULT_URL, json={"action": "lock"})).status == 200
    result = await client.delete(FILES_URL, json=request | {"revision": 2})
    assert result.status == 409 and await result.json() == {"error": "vault_locked"}


async def test_delete_rollback_preserves_export_and_dependent_rows(
    hass, entry, storage, hass_client, hass_admin_user
):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    source = timed_gpx()
    assert (await upload(client, source)).status == 201
    (activity,) = await saved_activities(client)
    directory = Path(
        hass.config.path(".storage", "trackatlas_vaults", hass_admin_user.id)
    )

    def interrupt_delete():
        with (
            closing(
                storage.open_vault(directory, hass_admin_user.id, PASSPHRASE)
            ) as db,
            db,
        ):
            db.execute(
                """
                CREATE TRIGGER synthetic_interrupt_delete
                BEFORE DELETE ON activity_point WHEN OLD.point_index = 1
                BEGIN SELECT RAISE(ABORT, 'synthetic rollback'); END
                """
            )

    await hass.async_add_executor_job(interrupt_delete)
    response = await client.delete(
        FILES_URL,
        json={"id": activity["id"], "revision": activity["revision"], "confirm": True},
    )
    assert response.status == 503
    assert await response.json() == {"error": "delete_failed"}
    assert await saved_activities(client) == [activity]
    assert (
        await (await client.post(EXPORT_URL, json={"id": activity["id"]})).read()
    ) == source
    assert (await (await upload(client, equivalent_timed_gpx())).json()) == {
        "result": "normalized_duplicate"
    }

    def check_points():
        with closing(
            storage.open_vault(directory, hass_admin_user.id, PASSPHRASE)
        ) as db:
            assert db.execute(
                "SELECT point_index FROM activity_point ORDER BY point_index"
            ).fetchall() == [(0,), (1,)]
            assert db.execute("PRAGMA foreign_key_check").fetchall() == []

    await hass.async_add_executor_job(check_points)


def activity_filters(**overrides):
    return {
        "search": "",
        "groups": {"category": [], "equipment": [], "tag": []},
        "missing": [],
        "rating": None,
        "favorite": False,
        "period": "all",
        "anchor": None,
        "start": None,
        "end": None,
    } | overrides


async def query_activities(client, *, before=None, recorded_calendar=False, **filters):
    result = await client.post(
        ACTIVITY_LIST_URL,
        json={
            "filters": activity_filters(**filters),
            "before": before,
            "recorded_calendar": recorded_calendar,
        },
    )
    assert result.status == 200 and result.headers["Cache-Control"] == "no-store"
    return await result.json()


async def test_activity_filters_use_effective_local_dates_across_dst(
    hass, entry, storage, hass_admin_user, hass_client
):
    await hass.config.async_set_time_zone("America/New_York")
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    for name, instant in {
        "first": "2024-03-10T05:00:00Z",
        "last": "2024-03-11T03:59:59Z",
        "next": "2024-03-11T04:00:00Z",
        "override": "2024-03-12T10:00:00Z",
    }.items():
        source = timed_gpx().replace(b"2020-01-01T00:00:00Z", instant.encode())
        assert (
            await upload(client, source, **{"X-TrackAtlas-Filename": name + ".gpx"})
        ).status == 201
    assert (
        await upload(
            client,
            timed_gpx().replace(TIMED_POINT_A, b"<trkpt lat='0' lon='0'/>"),
            **{"X-TrackAtlas-Filename": "undated.gpx"},
        )
    ).status == 201
    files = {row["filename"]: row for row in await saved_activities(client)}
    selection = {"id": files["override.gpx"]["id"]}
    metadata = await (await client.post(METADATA_URL, json=selection)).json()
    assert (
        await client.put(
            METADATA_URL, json=metadata | selection | {"date_override": "2024-03-10"}
        )
    ).status == 200

    # An older retained GPX may have no metrics row until metrics are requested.
    directory = Path(
        hass.config.path(".storage", "trackatlas_vaults", hass_admin_user.id)
    )

    def remove_legacy_metrics():
        with (
            closing(
                storage.open_vault(directory, hass_admin_user.id, PASSPHRASE)
            ) as db,
            db,
        ):
            db.execute(
                "DELETE FROM activity_metrics WHERE activity_id = ?",
                (files["first.gpx"]["id"],),
            )

    await hass.async_add_executor_job(remove_legacy_metrics)

    def names(page):
        return [row["filename"] for row in page["files"]]

    assert names(await query_activities(client)) == [
        "next.gpx",
        "last.gpx",
        "override.gpx",
        "first.gpx",
        "undated.gpx",
    ]
    day = await query_activities(client, period="day", anchor="2024-03-10")
    assert set(names(day)) == {"first.gpx", "last.gpx", "override.gpx"}
    assert {row["effective_date"] for row in day["files"]} == {"2024-03-10"}
    dated = {row["filename"]: row for row in day["files"]}
    assert dated["override.gpx"]["gpx_date"] == "2024-03-12"
    assert dated["first.gpx"]["gpx_date"] == "2024-03-10"
    (undated,) = (await query_activities(client, period="undated"))["files"]
    assert undated["gpx_date"] is None

    assert day["calendar"] == {
        "anchor": "2024-03-10",
        "start": "2024-03-10",
        "end": "2024-03-10",
        "previous": "2024-03-09",
        "next": "2024-03-11",
    }
    assert names(
        await query_activities(client, period="week", anchor="2024-03-11")
    ) == ["next.gpx"]
    for period in ("month", "year"):
        assert (
            len(
                (await query_activities(client, period=period, anchor="2024-03-10"))[
                    "files"
                ]
            )
            == 4
        )
    custom = await query_activities(
        client, period="custom", start="2024-03-11", end="2024-03-11"
    )
    assert names(custom) == ["next.gpx"]
    assert names(await query_activities(client, period="undated")) == ["undated.gpx"]


async def test_activity_filters_combine_dimensions_and_require_unlocked_owner(
    entry, hass_client, hass_client_no_auth, hass_read_only_access_token
):
    client = await hass_client()
    other = await hass_client(hass_read_only_access_token)
    for owner in (client, other):
        await initialize(owner)
        await unlock(owner)
    for index in range(4):
        source = FIXTURE.read_bytes() + f"<!-- synthetic search {index} -->".encode()
        assert (
            await upload(
                client, source, **{"X-TrackAtlas-Filename": f"synthetic-{index}.gpx"}
            )
        ).status == 201
    rows = {row["filename"]: row for row in await saved_activities(client)}
    category_a = (await create_classification(client, "category", "Synthetic A"))["id"]
    category_b = (await create_classification(client, "category", "Synthetic B"))["id"]
    equipment = (await create_classification(client, "equipment", "Synthetic kit"))[
        "id"
    ]
    saved_tag = await create_classification(client, "tag", "Synthetic labeled")
    tag = saved_tag["id"]
    assert (await client.post(CLASSIFICATIONS_URL, json=saved_tag)).status == 200
    for index, categories in enumerate(
        ([category_a], [category_b], [category_a, category_b], [])
    ):
        selection = {"id": rows[f"synthetic-{index}.gpx"]["id"]}
        old = await (await client.post(METADATA_URL, json=selection)).json()
        update = (
            old
            | selection
            | {
                "name": f"Synthetic activity {index}",
                "notes": "Synthetic Straße" if index == 0 else None,
                "favorite": index in (0, 3),
                "rating": index + 2 if index < 3 else None,
                "associations": {
                    "category": categories,
                    "equipment": [equipment] if index in (0, 2) else [],
                    "tag": [tag] if index == 2 else [],
                },
            }
        )
        assert (await client.put(METADATA_URL, json=update)).status == 200

    def filenames(page):
        return {row["filename"] for row in page["files"]}

    scope = {"category": [category_a, category_b], "equipment": [equipment], "tag": []}
    assert filenames(await query_activities(client, groups=scope)) == {
        "synthetic-0.gpx",
        "synthetic-2.gpx",
    }
    assert filenames(await query_activities(client, groups=scope, rating=4)) == {
        "synthetic-2.gpx"
    }
    assert filenames(await query_activities(client, groups=scope, favorite=True)) == {
        "synthetic-0.gpx"
    }
    assert filenames(await query_activities(client, search="STRASSE")) == {
        "synthetic-0.gpx"
    }
    assert filenames(await query_activities(client, rating="unrated")) == {
        "synthetic-3.gpx"
    }
    scope = {"category": [category_b], "equipment": [], "tag": []}
    assert filenames(
        await query_activities(client, groups=scope, missing=["category"])
    ) == {
        "synthetic-1.gpx",
        "synthetic-2.gpx",
        "synthetic-3.gpx",
    }
    assert filenames(await query_activities(client, missing=["tag", "equipment"])) == {
        "synthetic-1.gpx",
        "synthetic-3.gpx",
    }
    selected = await query_activities(
        client, groups={"category": [], "equipment": [], "tag": [tag]}
    )
    (row,) = selected["files"]
    assert row["labels"] == {
        "category": ["Synthetic A", "Synthetic B"],
        "equipment": ["Synthetic kit"],
        "tag": ["Synthetic labeled"],
    }
    assert (await query_activities(other))["files"] == []
    request = {"filters": activity_filters(), "before": None}
    anonymous = await hass_client_no_auth()
    assert (await anonymous.post(ACTIVITY_LIST_URL, json=request)).status == 401
    for invalid in (
        {"period": "custom", "start": "2024-03-12", "end": "2024-03-11"},
        {"period": "week", "anchor": "2026-02-29"},
        {"rating": True},
        {"missing": ["wrong"]},
        {"search": "x" * 256},
    ):
        result = await client.post(
            ACTIVITY_LIST_URL, json=request | {"filters": activity_filters(**invalid)}
        )
        assert result.status == 400 and await result.json() == {
            "error": "filters_invalid"
        }
    unfiltered = await (await client.post(ACTIVITY_LIST_URL, json=request)).json()
    speed_filtered = await client.post(
        ACTIVITY_LIST_URL,
        json=request | {"filters": activity_filters(speed_range=[20, 40])},
    )
    assert speed_filtered.status == 200
    assert [file["id"] for file in (await speed_filtered.json())["files"]] == [
        file["id"] for file in unfiltered["files"]
    ]
    assert (
        await client.post(ACTIVITY_LIST_URL, json=request | {"before": "1:0:bad"})
    ).status == 400
    assert (await client.post(VAULT_URL, json={"action": "lock"})).status == 200
    assert (await client.post(ACTIVITY_LIST_URL, json=request)).status == 409


async def test_map_geometry_uses_filtered_unlocked_activity_page(
    entry, hass_client, hass_client_no_auth
):
    client = await hass_client()
    request = {"filters": activity_filters(), "before": None, "include_map": True}
    anonymous = await hass_client_no_auth()
    assert (await anonymous.post(ACTIVITY_LIST_URL, json=request)).status == 401
    await initialize(client)
    assert (await client.post(ACTIVITY_LIST_URL, json=request)).status == 409
    await unlock(client)
    assert (await upload(client, FIXTURE.read_bytes())).status == 201

    response = await client.post(ACTIVITY_LIST_URL, json=request)
    assert response.status == 200 and response.headers["Cache-Control"] == "no-store"
    page = await response.json()
    (file,) = page["files"]
    assert page["map"] == {
        "routes": {file["id"]: [[[0, 0], [0.001, 0]], [[0, 25]], [[-0.001, -25]]]},
        "truncated": False,
    }
    response = await client.post(
        ACTIVITY_LIST_URL,
        json=request | {"filters": activity_filters(search="unmatched")},
    )
    assert (await response.json())["map"] == {"routes": {}, "truncated": False}
    assert "map" not in await query_activities(client)
    assert (
        await client.post(ACTIVITY_LIST_URL, json=request | {"include_map": "true"})
    ).status == 400
    assert (await client.post(VAULT_URL, json={"action": "lock"})).status == 200
    assert (await client.post(ACTIVITY_LIST_URL, json=request)).status == 409


async def test_zoom_detail_keeps_local_vertices_and_recording_gaps(entry, hass_client):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    vertices = b"".join(
        f'<trkpt lat="{0.00005 if index == 601 else 0}" '
        f'lon="{index / 100000:.5f}"/>'.encode()
        for index in range(1200)
    )
    source = (
        GPX_START
        + b"<trk><trkseg>"
        + vertices
        + b"</trkseg><trkseg>"
        + b'<trkpt lat="0.0000" lon="0.00600"/><trkpt lat="0.0005" lon="0.00601"/>'
        + b"</trkseg></trk>"
        + GPX_END
    )
    assert (await upload(client, source)).status == 201
    url = "/api/trackatlas/activity-map"
    overview = {"mode": "routes", "filters": activity_filters()}
    result = await (await client.post(url, json=overview)).json()
    activity_id = result["files"][0]["id"]
    assert [0.00005, 0.00601] not in result["routes"][activity_id][0]
    detail = overview | {"detail": [0, 0.006, 0.25, 1]}
    response = await client.post(url, json=detail)
    assert response.status == 200 and response.headers["Cache-Control"] == "no-store"
    local = await response.json()
    first, second = local["routes"][activity_id]
    assert [0.00005, 0.00601] in first
    assert len(first) < 1200
    assert second == [[0, 0.006], [0.0005, 0.00601]]
    assert local["activity_count"] == 1

    heat_overview = await (
        await client.post(url, json=overview | {"mode": "heatmap"})
    ).json()
    assert heat_overview["heat"] == [result["routes"][activity_id]]
    heat_detail = await (
        await client.post(url, json=detail | {"mode": "heatmap"})
    ).json()
    assert heat_detail["heat"] == [[first, second]]
    assert "spacing_m" not in heat_detail
    assert (await client.post(url, json=detail | {"detail": [91, 0, 1]})).status == 400
    assert (
        await (await client.post(EXPORT_URL, json={"id": activity_id})).read() == source
    )

    # At the same viewport, Fast omits the small bend while High keeps it.
    quality_action = {"action": "set_map_quality", "quality": "fast"}
    quality_view = detail | {"detail": [0, 0.006, 0.25, 8]}
    balanced = await (await client.post(url, json=quality_view)).json()
    assert [0.00005, 0.00601] not in balanced["routes"][activity_id][0]
    fast_view = detail | {"detail": [0, 0.006, 0.25, 4]}
    balanced_fine = await (await client.post(url, json=fast_view)).json()
    assert [0.00005, 0.00601] in balanced_fine["routes"][activity_id][0]
    assert (await client.post(VAULT_URL, json=quality_action)).status == 200
    for mode in ("routes", "heatmap"):
        response = await client.post(url, json=fast_view | {"mode": mode})
        layer = await response.json()
        shapes = layer["heat"][0] if mode == "heatmap" else layer["routes"][activity_id]
        assert [0.00005, 0.00601] not in shapes[0]
        assert shapes[1] == second

    response = await client.post(VAULT_URL, json=quality_action | {"quality": "high"})
    assert response.status == 200
    high = await (await client.post(url, json=quality_view)).json()
    assert [0.00005, 0.00601] in high["routes"][activity_id][0]


async def test_zoom_detail_keeps_visible_runs_when_output_is_limited(
    entry, hass_client, monkeypatch
):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    vertices = b"".join(
        f'<trkpt lat="{0.00005 * (index % 2)}" lon="{index / 100000:.5f}"/>'.encode()
        for index in range(100)
    )
    source = (
        GPX_START
        + b"<trk><trkseg>"
        + vertices
        + b"</trkseg><trkseg>"
        + b'<trkpt lat="0.001" lon="0"/><trkpt lat="0.001" lon="0.001"/>'
        + b"</trkseg></trk>"
        + GPX_END
    )
    assert (await upload(client, source)).status == 201
    query = import_module("custom_components.trackatlas.activity_query")
    monkeypatch.setattr(query, "DETAIL_POINTS_PER_ACTIVITY", 12)
    request = {"filters": activity_filters(), "detail": [0, 0, 0.25, 0.1]}
    url = "/api/trackatlas/activity-map"

    routes = await (await client.post(url, json=request | {"mode": "routes"})).json()
    assert routes["truncated"]
    ((first, last),) = routes["routes"].values()
    assert first[0] == [0, 0] and first[-1] == [0.00005, 0.00099]
    assert last == [[0.001, 0], [0.001, 0.001]]
    assert len(first) + len(last) <= 12
    heat = await (await client.post(url, json=request | {"mode": "heatmap"})).json()
    assert heat["heat"] == [[first, last]]


async def test_zoom_detail_keeps_sparse_crossings(entry, hass_client):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    crossing = [[0, -0.02], [0, 0.02]]
    source = timed_gpx(b'<trkpt lat="0" lon="-0.02"/><trkpt lat="0" lon="0.02"/>')
    assert (await upload(client, source)).status == 201
    request = {"filters": activity_filters(), "detail": [0, 0, 0.25]}
    url = "/api/trackatlas/activity-map"

    routes = await (await client.post(url, json=request | {"mode": "routes"})).json()
    assert list(routes["routes"].values()) == [[crossing]]
    heat = await (await client.post(url, json=request | {"mode": "heatmap"})).json()
    assert heat["heat"] == [[crossing]]

    outside = await (
        await client.post(
            url, json=request | {"mode": "routes", "detail": [1, 0, 0.25]}
        )
    ).json()
    assert outside["routes"] == {}


async def test_map_view_survives_reload_until_the_vault_locks(
    entry, hass_client, hass_client_no_auth
):
    client = await hass_client()
    anonymous = await hass_client_no_auth()
    url = "/api/trackatlas/activity-map"
    defaults = {"filters": activity_filters(), "mode": "routes"}
    restore = defaults | {"view": "restore"}
    assert (await anonymous.post(url, json=restore)).status == 401
    await initialize(client)
    assert (await client.post(url, json=restore)).status == 409
    await unlock(client)
    filters = activity_filters(
        period="custom", start="2024-01-01", end="2025-12-31", rating_range=[2, 4]
    )
    selected = {"filters": filters, "mode": "heatmap"}
    assert (await client.post(url, json=selected | {"view": "remember"})).status == 200
    assert (await client.post(url, json=defaults)).status == 200

    restored = await client.post(url, json=restore)
    assert restored.status == 200 and restored.headers["Cache-Control"] == "no-store"
    data = await restored.json()
    assert data["view"] == selected and "heat" in data
    assert (await client.post(VAULT_URL, json={"action": "lock"})).status == 200
    assert (await client.post(url, json=restore)).status == 409

    await unlock(client)
    current = await (await client.post(url, json=restore)).json()
    assert current["view"] == defaults and "routes" in current


async def test_cached_map_results_are_cleared_on_lock(
    hass, entry, hass_client, hass_admin_user, monkeypatch
):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    assert (await upload(client, FIXTURE.read_bytes())).status == 201
    query = import_module("custom_components.trackatlas.activity_query")
    original = query.activity_map
    calls = []

    def count_geometry(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(query, "activity_map", count_geometry)
    request = {"filters": activity_filters(), "mode": "routes"}
    url = "/api/trackatlas/activity-map"
    first = await (await client.post(url, json=request)).json()
    assert await (await client.post(url, json=request)).json() == first
    assert len(calls) == 1
    vault = await entry.runtime_data.async_vault(hass_admin_user.id)
    assert vault._map_cache._entries

    assert (await client.post(VAULT_URL, json={"action": "lock"})).status == 200
    assert not vault._map_cache._entries
    assert vault._map_cache._connection is None
    assert (await client.post(url, json=request)).status == 409
    await unlock(client)
    assert await (await client.post(url, json=request)).json() == first
    assert len(calls) == 2


async def test_cancelled_map_finishes_before_lock_clears_its_cache(
    hass, entry, hass_client, hass_admin_user, monkeypatch
):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    assert (await upload(client, FIXTURE.read_bytes())).status == 201
    vault_module = import_module("custom_components.trackatlas.vault")
    vault = await entry.runtime_data.async_vault(hass_admin_user.id)
    original = vault_module.library_map
    started = asyncio.Event()
    release = Event()
    loop = asyncio.get_running_loop()

    def paused_map(*args):
        loop.call_soon_threadsafe(started.set)
        if not release.wait(10):
            raise TimeoutError("synthetic map did not resume")
        return original(*args)

    monkeypatch.setattr(vault_module, "library_map", paused_map)
    attempt = asyncio.create_task(
        vault.async_library_map(
            hass_admin_user.id,
            vault_module.Transport.SECURE,
            activity_filters(missing=set()),
            False,
        )
    )
    try:
        await asyncio.wait_for(started.wait(), 10)
        attempt.cancel()
        lock = asyncio.create_task(
            vault.async_lock(hass_admin_user.id, vault_module.Transport.SECURE)
        )
        await asyncio.sleep(0)
        assert not lock.done()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await attempt
        await lock
    finally:
        release.set()
    assert not vault._map_cache._entries
    assert vault._database is None


@pytest.mark.parametrize("bulk", [False, True])
async def test_deletion_immediately_discards_cached_map_data(
    hass, entry, hass_client, hass_admin_user, bulk
):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    assert (await upload(client, FIXTURE.read_bytes())).status == 201
    (activity,) = (await query_activities(client))["files"]
    response = await client.post(
        "/api/trackatlas/activity-map",
        json={"filters": activity_filters(), "mode": "routes"},
    )
    assert response.status == 200
    vault = await entry.runtime_data.async_vault(hass_admin_user.id)
    assert vault._map_cache._entries
    target = {"id": activity["id"], "revision": activity["revision"]}
    if bulk:
        response = await client.post(
            "/api/trackatlas/bulk-delete",
            json={"activities": [target], "confirm": True},
        )
    else:
        response = await client.delete(FILES_URL, json=target | {"confirm": True})
    assert response.status == 200
    assert not vault._map_cache._entries


async def test_library_route_and_heatmap_selection_is_not_paginated(
    entry, hass_client, hass_client_no_auth, monkeypatch
):
    client = await hass_client()
    url = "/api/trackatlas/activity-map"
    request = {"filters": activity_filters(), "mode": "routes"}
    anonymous = await hass_client_no_auth()
    assert (await anonymous.post(url, json=request)).status == 401
    await initialize(client)
    assert (await client.post(url, json=request)).status == 409
    await unlock(client)

    for index in range(51):
        synthetic = timed_gpx().replace(b"0.002", f"0.002{index:03d}".encode())
        filename = f"synthetic-route-{index:02}.gpx"
        assert (
            await upload(client, synthetic, **{"X-TrackAtlas-Filename": filename})
        ).status == 201
    page = await query_activities(client)
    assert len(page["files"]) == 50 and page["next_cursor"]

    response = await client.post(url, json=request)
    assert response.status == 200 and response.headers["Cache-Control"] == "no-store"
    library = await response.json()
    assert library["activity_count"] == 51 and len(library["routes"]) == 51
    assert {file["id"] for file in library["files"]} == set(library["routes"])
    assert not library["activities_limited"] and not library["truncated"]

    query = import_module("custom_components.trackatlas.activity_query")
    with monkeypatch.context() as limits:
        limits.setattr(query, "MAP_ACTIVITY_LIMIT", 50)
        response = await client.post(url, json=request)
        bounded = await response.json()
        assert bounded["activities_limited"] and bounded["activity_count"] == 50
        assert bounded["library_count"] == 51
        assert len(bounded["routes"]) == 50

    response = await client.post(url, json=request | {"mode": "heatmap"})
    heat_layer = await response.json()
    assert heat_layer["heat"] == list(library["routes"].values())
    assert not heat_layer["truncated"]

    filters = activity_filters(search="synthetic-route-00")
    response = await client.post(url, json={"filters": filters, "mode": "heatmap"})
    assert response.status == 200 and response.headers["Cache-Control"] == "no-store"
    heatmap = await response.json()
    assert heatmap["activity_count"] == 1
    (activity_segments,) = heatmap["heat"]
    assert activity_segments
    assert all(len(segment) >= 2 for segment in activity_segments)
    assert all(len(point) == 2 for segment in activity_segments for point in segment)
    assert "routes" not in heatmap
    assert (await client.post(url, json=request | {"mode": "invalid"})).status == 400
    assert (await client.post(VAULT_URL, json={"action": "lock"})).status == 200
    assert (await client.post(url, json=request | {"mode": "heatmap"})).status == 409


async def test_recorded_calendar_pagination_and_year_tags(
    hass, entry, hass_client, monkeypatch
):
    await hass.config.async_set_time_zone("Europe/Helsinki")
    client = await hass_client()
    await initialize(client)
    assert (
        await client.post(CLASSIFICATIONS_URL, json={"action": "tag_years"})
    ).status == 409
    await unlock(client)
    await create_classification(client, "tag", "2024")
    samples = [
        ("january.gpx", b"2025-01-03T00", True),
        ("late.gpx", b"2025-02-24T00", False),
        ("previous.gpx", b"2023-12-31T23", True),
        ("early.gpx", b"2025-02-02T00", True),
    ]
    for filename, stamp, tag_year in samples:
        headers = {"X-TrackAtlas-Filename": filename}
        content = timed_gpx().replace(b"2020-01-01T00", stamp)
        preview = await upload(client, content, endpoint=PREVIEW_URL, **headers)
        assert preview.status == 200
        year = "2024" if filename == "previous.gpx" else "2025"
        assert (await preview.json())["preview"]["gpx_year"] == year
        if tag_year:
            headers["X-TrackAtlas-Tag-By-Year"] = "true"
        assert (await upload(client, content, **headers)).status == 201
    ordered = (await query_activities(client, recorded_calendar=True))["files"]
    assert [row["filename"] for row in ordered] == [
        "early.gpx",
        "late.gpx",
        "january.gpx",
        "previous.gpx",
    ]
    filtered = (await query_activities(client, search="gpx"))["files"]
    assert [row["filename"] for row in filtered] == [
        "late.gpx",
        "early.gpx",
        "january.gpx",
        "previous.gpx",
    ]
    assert [
        row["filename"]
        for row in sorted(
            ordered,
            key=lambda row: tuple(map(int, row["effective_order"])),
            reverse=True,
        )
    ] == [row["filename"] for row in filtered]
    assert [row["labels"]["tag"] for row in ordered] == [
        ["2025"],
        [],
        ["2025"],
        ["2024"],
    ]
    result = await client.post(CLASSIFICATIONS_URL, json={"action": "tag_years"})
    assert await result.json() == {"changed": 1}
    after = (await query_activities(client, recorded_calendar=True))["files"]
    assert after[1]["labels"]["tag"] == ["2025"]
    assert after[1]["revision"] == ordered[1]["revision"] + 1
    assert await (
        await client.post(CLASSIFICATIONS_URL, json={"action": "tag_years"})
    ).json() == {"changed": 0}
    monkeypatch.setattr(
        import_module("custom_components.trackatlas.activity_query"), "GPX_PAGE_SIZE", 1
    )
    first = await query_activities(client, recorded_calendar=True)
    second = await query_activities(
        client, recorded_calendar=True, before=first["next_cursor"]
    )
    third = await query_activities(
        client, recorded_calendar=True, before=second["next_cursor"]
    )
    assert first["files"] + second["files"] + third["files"] == after[:3]


async def test_year_tag_limit_rolls_back_import(entry, hass_client, monkeypatch):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    module = import_module("custom_components.trackatlas.classifications")
    monkeypatch.setattr(module, "MAX_CLASSIFICATIONS", 1)
    await create_classification(client, "tag", "Synthetic existing tag")
    response = await upload(client, timed_gpx(), **{"X-TrackAtlas-Tag-By-Year": "true"})
    assert response.status == 422 and await response.json() == {
        "error": "classification_limit"
    }
    assert not await saved_activities(client)
    assert (await upload(client, timed_gpx())).status == 201


async def test_import_display_name_preserves_original_filename_and_bytes(
    entry, hass_client
):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    source = FIXTURE.read_bytes().replace(b"\n", b"\r\n")
    filename = "14.02.2025 Beeline Synthetic hills.gpx"
    headers = {
        "X-TrackAtlas-Filename": quote(filename),
        "X-TrackAtlas-Activity-Name": quote("Synthetic hills"),
    }
    assert (await upload(client, source, endpoint=PREVIEW_URL, **headers)).status == 400
    assert (
        await upload(
            client, source, **(headers | {"X-TrackAtlas-Activity-Name": "%00"})
        )
    ).status == 400
    assert (await upload(client, source, **headers)).status == 201
    (activity,) = (await query_activities(client))["files"]
    assert activity["name"] == "Synthetic hills" and activity["filename"] == filename
    original = await client.post(EXPORT_URL, json={"id": activity["id"]})
    assert original.status == 200 and await original.read() == source


async def test_bulk_edit_and_delete_more_than_200_activities(entry, hass_client):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    source = timed_gpx()
    for index in range(201):
        synthetic = source.replace(b"0.002", f"0.002{index:03d}".encode())
        assert (await upload(client, synthetic)).status == 201

    activities = []
    before = None
    while True:
        page = await query_activities(client, before=before)
        activities.extend(page["files"])
        before = page["next_cursor"]
        if before is None:
            break
    assert len(activities) == 201
    gear = (await create_classification(client, "equipment", "Synthetic gear"))["id"]
    response = await client.post(
        BULK_URL, json=bulk_edit(activities, "equipment", "add", [gear])
    )
    assert response.status == 200
    assert set((await response.json())["changed"]) == {row["id"] for row in activities}

    targets = [{"id": row["id"], "revision": row["revision"] + 1} for row in activities]
    response = await client.post(
        "/api/trackatlas/bulk-delete", json={"activities": targets, "confirm": True}
    )
    assert response.status == 200
    assert await response.json() == {"deleted": 201}
    assert (await query_activities(client))["files"] == []


async def test_bulk_delete_review_and_stale_selections_are_atomic(entry, hass_client):
    client = await hass_client()
    await initialize(client)
    url = "/api/trackatlas/bulk-delete"
    filters = activity_filters(search="Match")
    assert (await client.post(url, json={"filters": filters})).status == 409
    await unlock(client)
    for index, name in enumerate(("Match one", "Match two", "Keep this"), 1):
        source = timed_gpx().replace(b"2020-01-01T00", f"2025-01-0{index}T00".encode())
        assert (
            await upload(client, source, **{"X-TrackAtlas-Activity-Name": quote(name)})
        ).status == 201
    selected = (await query_activities(client, search="Match"))["files"]
    targets = [{"id": row["id"], "revision": row["revision"]} for row in selected]
    assert (await client.post(url, json={"activities": targets})).status == 400
    stale = [targets[0], targets[1] | {"revision": targets[1]["revision"] + 1}]
    conflict = await client.post(url, json={"activities": stale, "confirm": True})
    assert conflict.status == 409 and await conflict.json() == {"error": "delete_stale"}
    assert (await query_activities(client, search="Match"))["files"] == selected
    reviewed = await (await client.post(url, json={"filters": filters})).json()
    assert reviewed["count"] == 2
    source = timed_gpx().replace(b"2020-01-01T00", b"2025-01-04T00")
    assert (
        await upload(client, source, **{"X-TrackAtlas-Activity-Name": "Match%20three"})
    ).status == 201
    confirm = {"filters": filters, "token": reviewed["token"], "confirm": True}
    assert (await client.post(url, json=confirm)).status == 409
    assert len((await query_activities(client, search="Match"))["files"]) == 3
    assert await (
        await client.post(url, json={"activities": targets, "confirm": True})
    ).json() == {"deleted": 2}
    latest = await (await client.post(url, json={"filters": filters})).json()
    assert latest["count"] == 1
    assert await (
        await client.post(url, json=confirm | {"token": latest["token"]})
    ).json() == {"deleted": 1}
    (remaining,) = (await query_activities(client))["files"]
    assert remaining["name"] == "Keep this"


async def test_activity_speeds_exclude_pauses_and_missing_times(entry, hass_client):
    client = await hass_client()
    await initialize(client)
    request = {"id": "0" * 32, "speed": True}
    assert (await client.post(FILES_URL, json=request)).status == 409
    await unlock(client)
    points = []
    for longitude, seconds in (
        (0.0, 0),
        (0.001, 4),
        (0.001, 14),  # Stationary pause.
        (0.00101, 24),  # GPS drift below 1 km/h.
        (0.00201, 34),
        (0.00301, 154),  # A long gap with no evidence of continuous movement.
        (0.00401, 154),  # Equal timestamps cannot produce an interval speed.
        (0.00501, None),
    ):
        timestamp = ""
        if seconds is not None:
            minute, second = divmod(seconds, 60)
            timestamp = f"<time>2020-01-01T00:{minute:02d}:{second:02d}Z</time>"
        points.append(f"<trkpt lat='0' lon='{longitude}'>{timestamp}</trkpt>")
    assert (await upload(client, timed_gpx("".join(points).encode()))).status == 201
    (file,) = await saved_activities(client)
    response = await client.post(FILES_URL, json=request | {"id": file["id"]})
    assert response.status == 200 and response.headers["Cache-Control"] == "no-store"
    speeds = await response.json()
    assert speeds["moving_average_kmh"] == pytest.approx(57.186, abs=0.01)
    # The sparse recording needs a longer peak window than the fastest single leg.
    assert speeds["top_speed_kmh"] == pytest.approx(20.215, abs=0.01)
    diagnostics = speeds["diagnostics"]
    assert diagnostics["raw_max_mps"] * 3.6 == pytest.approx(100.075, abs=0.01)
    assert diagnostics["filtered_top_mps"] * 3.6 == pytest.approx(
        speeds["top_speed_kmh"]
    )
    assert diagnostics["p99_mps"] > 0
    assert diagnostics["segment_count"] == 1
    assert diagnostics["dropped_spike_count"] == 0
    assert diagnostics["multi_regime"] is False
    gradient_response = await client.post(
        FILES_URL, json=request | {"id": file["id"], "gradient": True}
    )
    assert gradient_response.status == 200
    gradient = await gradient_response.json()
    assert gradient["moving_average_kmh"] == speeds["moving_average_kmh"]
    assert gradient["moving_time_s"] == 14
    assert gradient["speed_legs"]
    assert all(
        leg[5] / gradient["moving_average_kmh"] == pytest.approx(leg[4])
        for leg in gradient["speed_legs"]
    )
    ordinary_speeds = await (
        await client.post(FILES_URL, json=request | {"id": file["id"]})
    ).json()
    assert "speed_legs" not in ordinary_speeds
    assert (await client.post(FILES_URL, json=request)).status == 404
    assert (await client.post(FILES_URL, json=request | {"speed": False})).status == 400


async def test_equipment_report_is_lazy_current_and_respects_private_access(
    hass,
    entry,
    storage,
    hass_client,
    hass_client_no_auth,
    hass_admin_user,
    hass_read_only_access_token,
):
    client = await hass_client()
    anonymous = await hass_client_no_auth()
    other_user = await hass_client(hass_read_only_access_token)
    url = "/api/trackatlas/usage-report"
    query = {
        "mode": "month",
        "kind": "equipment",
        "category": None,
        "tag": None,
        "period": None,
    }
    assert (await anonymous.post(url, json=query)).status == 401
    await initialize(client)
    assert (await client.post(url, json=query)).status == 409
    await unlock(client)
    assert (await other_user.post(url, json=query)).status in (403, 409)
    await hass.config.async_set_time_zone("UTC")

    timed = timed_gpx()
    untimed = timed_gpx(b"<trkpt lat='1' lon='1'/><trkpt lat='1' lon='1.001'/>")
    older = timed_gpx().replace(b"2020-01-01", b"2018-03-01")
    for source in (timed, untimed, older):
        assert (await upload(client, source)).status == 201
    files = (await query_activities(client))["files"]
    timed_file = next(file for file in files if file["gpx_date"] == "2020-01-01")
    untimed_file = next(file for file in files if file["gpx_date"] is None)
    undated = timed_gpx(b"<trkpt lat='2' lon='2'/><trkpt lat='2' lon='2.001'/>")
    assert (await upload(client, undated)).status == 201
    category = await create_classification(client, "category", "Synthetic cycling")
    gravel = await create_classification(client, "tag", "Synthetic gravel")
    first = await create_classification(client, "equipment", "Synthetic bike")
    second = await create_classification(client, "equipment", "Synthetic shoes")
    for kind, labels, selected in (
        ("category", [category["id"]], [timed_file, untimed_file]),
        ("equipment", [first["id"], second["id"]], [timed_file]),
        ("tag", [gravel["id"]], [timed_file]),
    ):
        current = await saved_activities(client)
        selected_ids = {row["id"] for row in selected}
        selected = [row for row in current if row["id"] in selected_ids]
        assert (
            await client.post(BULK_URL, json=bulk_edit(selected, kind, "add", labels))
        ).status == 200
    selection = {"id": untimed_file["id"]}
    metadata = await (await client.post(METADATA_URL, json=selection)).json()
    assert (
        await client.put(
            METADATA_URL,
            json=selection | metadata | {"date_override": "2020-01-15"},
        )
    ).status == 200

    directory = Path(
        hass.config.path(".storage", "trackatlas_vaults", hass_admin_user.id)
    )

    def cache_count():
        with closing(
            storage.open_vault(directory, hass_admin_user.id, PASSPHRASE)
        ) as db:
            return db.execute("SELECT count(*) FROM activity_speed_cache").fetchone()[0]

    assert await hass.async_add_executor_job(cache_count) == 0
    response = await client.post(url, json=query)
    assert response.status == 200 and response.headers["Cache-Control"] == "no-store"
    report = await response.json()
    assert report["periods"] == ["2020-01", "2018-03"]
    assert report["period"] == "2020-01"
    assert report["undated_count"] == 1
    assert report["totals"]["activity_count"] == 2
    assert report["totals"]["moving_time_s"] == pytest.approx(5)
    assert report["totals"]["moving_time_count"] == 1
    rows = {row["name"]: row for row in report["rows"]}
    assert set(rows) == {"Synthetic bike", "Synthetic shoes"}
    assert rows["Synthetic bike"]["moving_time_s"] == pytest.approx(5)
    assert rows["Synthetic shoes"]["moving_time_s"] == pytest.approx(5)
    assert await hass.async_add_executor_job(cache_count) == 2

    def remove_legacy_moving_time():
        with (
            closing(
                storage.open_vault(directory, hass_admin_user.id, PASSPHRASE)
            ) as db,
            db,
        ):
            raw = db.execute(
                "SELECT result FROM activity_speed_cache WHERE activity_id = ?",
                (timed_file["id"],),
            ).fetchone()[0]
            old_result = json.loads(raw)
            del old_result["moving_time_s"]
            db.execute(
                "UPDATE activity_speed_cache SET result = ? WHERE activity_id = ?",
                (json.dumps(old_result), timed_file["id"]),
            )

    await hass.async_add_executor_job(remove_legacy_moving_time)
    refreshed = await (await client.post(url, json=query)).json()
    assert refreshed["totals"]["moving_time_s"] == pytest.approx(5)
    only_labels = await (
        await client.post(
            url, json=query | {"category": category["id"], "tag": gravel["id"]}
        )
    ).json()
    assert only_labels["category"] == category["id"]
    assert only_labels["tag"] == gravel["id"]
    assert only_labels["totals"]["activity_count"] == 1

    def report_on(today, mode="month"):
        module = import_module("custom_components.trackatlas.reports")
        with closing(
            storage.open_vault(directory, hass_admin_user.id, PASSPHRASE)
        ) as db:
            return module.usage_report(
                db, UTC, today, mode, "equipment", None, None, None
            )

    assert (await hass.async_add_executor_job(report_on, date(2019, 2, 1)))[
        "period"
    ] == "2018-03"
    assert (await hass.async_add_executor_job(report_on, date(2020, 1, 1)))[
        "period"
    ] == "2020-01"
    latest_year = await hass.async_add_executor_job(report_on, date(2019, 2, 1), "year")
    assert latest_year["period"] == "2020"
    assert latest_year["years"] == ["2020", "2018"]
    assert latest_year["months"] == ["2020-01", "2018-03"]
    assert latest_year["totals"]["activity_count"] == 2

    walking = await create_classification(client, "category", "Synthetic walking")
    holiday = await create_classification(client, "tag", "Synthetic holiday")
    timed_current = next(
        row for row in await saved_activities(client) if row["id"] == timed_file["id"]
    )
    assert (
        await client.post(
            BULK_URL, json=bulk_edit([timed_current], "tag", "add", [holiday["id"]])
        )
    ).status == 200
    filtered = await (
        await client.post(
            url, json=query | {"category": category["id"], "mode": "year"}
        )
    ).json()
    assert filtered["periods"] == ["2020"]
    assert filtered["totals"]["activity_count"] == 2
    assert filtered["undated_count"] == 0
    tagged = await (
        await client.post(url, json=query | {"kind": "tag", "tag": gravel["id"]})
    ).json()
    assert tagged["totals"]["activity_count"] == 1
    assert {row["name"] for row in tagged["rows"]} == {
        "Synthetic gravel",
        "Synthetic holiday",
    }
    all_tags = await (await client.post(url, json=query | {"kind": "tag"})).json()
    assert {row["name"] for row in all_tags["rows"]} == {
        "Synthetic gravel",
        "Synthetic holiday",
        None,
    }
    equipment_tags = await (
        await client.post(
            url,
            json=query
            | {
                "kind": "tag",
                "category": category["id"],
                "equipment": first["id"],
            },
        )
    ).json()
    assert equipment_tags["equipment"] == first["id"]
    assert equipment_tags["totals"]["activity_count"] == 1
    assert equipment_tags["periods"] == ["2020-01"]
    assert {row["name"] for row in equipment_tags["rows"]} == {
        "Synthetic gravel",
        "Synthetic holiday",
    }
    assert {item["id"] for item in equipment_tags["equipment_options"]} == {
        first["id"],
        second["id"],
    }
    no_equipment_match = await (
        await client.post(url, json=query | {"kind": "tag", "equipment": "0" * 32})
    ).json()
    assert no_equipment_match["periods"] == []
    assert no_equipment_match["totals"]["activity_count"] == 0
    category_and_equipment = await (
        await client.post(
            url,
            json=query
            | {
                "kind": "tag",
                "category": walking["id"],
                "equipment": first["id"],
            },
        )
    ).json()
    assert category_and_equipment["years"] == []
    assert category_and_equipment["months"] == []
    assert category_and_equipment["totals"]["activity_count"] == 0
    assert (await client.post(url, json=query | {"equipment": 123})).status == 400
    assert (await client.post(url, json=query | {"mode": "week"})).status == 400
    assert (await client.post(url, json=query | {"period": "2020-13"})).status == 400

    metadata = await (await client.post(METADATA_URL, json=selection)).json()
    assert (
        await client.put(
            METADATA_URL, json=selection | metadata | {"date_override": "2019-02-01"}
        )
    ).status == 200
    updated = await (await client.post(url, json=query)).json()
    assert updated["periods"] == ["2020-01", "2019-02", "2018-03"]
    assert updated["totals"]["activity_count"] == 1
    current = next(
        file
        for file in await saved_activities(client)
        if file["id"] == timed_file["id"]
    )
    assert (
        await client.delete(
            FILES_URL,
            json={
                "id": current["id"],
                "revision": current["revision"],
                "confirm": True,
            },
        )
    ).status == 200
    after_delete = await (await client.post(url, json=query)).json()
    assert after_delete["period"] == "2019-02"
    assert after_delete["periods"] == ["2019-02", "2018-03"]
    assert after_delete["totals"]["activity_count"] == 1
    assert after_delete["rows"] == []
    for month in ("02", "03"):
        source = timed_gpx().replace(b"2020-01-01", f"2020-{month}-01".encode())
        assert (await upload(client, source)).status == 201
    annual = await (
        await client.post(url, json=query | {"mode": "year", "period": "2020"})
    ).json()
    assert annual["totals"]["activity_count"] == 2
    assert annual["months"][:2] == ["2020-03", "2020-02"]
    monthly = await (await client.post(url, json=query | {"period": "2020-02"})).json()
    assert monthly["totals"]["activity_count"] == 1
    all_years = await (
        await client.post(url, json=query | {"mode": "year", "period": "all"})
    ).json()
    assert all_years["period"] == "all"
    assert all_years["totals"]["activity_count"] == 4
    assert all_years["undated_count"] == 1
    assert (await client.post(url, json=query | {"period": "all"})).status == 400
    assert (await client.post(VAULT_URL, json={"action": "lock"})).status == 200
    assert (await client.post(url, json=query)).status == 409


async def test_equipment_report_includes_activities_across_all_list_pages(
    entry, hass_client
):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    for index in range(52):
        latitude = f"{index / 1000:.3f}"
        points = (
            f"<trkpt lat='{latitude}' lon='0'><time>2020-06-01T12:00:00Z</time></trkpt>"
            f"<trkpt lat='{latitude}' lon='0.001'>"
            "<time>2020-06-01T12:00:05Z</time></trkpt>"
        ).encode()
        assert (await upload(client, timed_gpx(points))).status == 201
    equipment = await create_classification(client, "equipment", "Synthetic bike")
    first_page = await query_activities(client)
    last_page = await query_activities(client, before=first_page["next_cursor"])
    selected = [first_page["files"][0], last_page["files"][0]]
    assert (
        await client.post(
            BULK_URL, json=bulk_edit(selected, "equipment", "add", [equipment["id"]])
        )
    ).status == 200
    response = await client.post(
        "/api/trackatlas/usage-report",
        json={
            "mode": "year",
            "kind": "equipment",
            "category": None,
            "tag": None,
            "period": "2020",
        },
    )
    assert response.status == 200
    report = await response.json()
    assert report["periods"] == ["2020"]
    assert report["totals"]["activity_count"] == 52
    assert len(report["rows"]) == 1
    assert report["rows"][0]["id"] == equipment["id"]
    assert report["rows"][0]["activity_count"] == 2


async def test_season_highlights_use_single_activity_maxima(
    hass, entry, hass_client, hass_client_no_auth, hass_read_only_access_token
):
    client = await hass_client()
    anonymous = await hass_client_no_auth()
    other_user = await hass_client(hass_read_only_access_token)
    detail_request = {"id": "0" * 32, "detail": True}
    assert (await anonymous.post(FILES_URL, json=detail_request)).status == 401
    await initialize(client)
    assert (await client.post(FILES_URL, json=detail_request)).status == 409
    await unlock(client)
    assert (await other_user.post(FILES_URL, json=detail_request)).status in (403, 409)
    assert (await client.post(FILES_URL, json=detail_request)).status == 404
    await hass.config.async_set_time_zone("UTC")
    bike = await create_classification(client, "equipment", "Synthetic bike")
    shoes = await create_classification(client, "equipment", "Synthetic shoes")
    unknown = await create_classification(client, "equipment", "Synthetic unknown")
    files = []
    for day, spacing, seconds, height in (
        ("2020-01-01", 0.001, 10, 4),
        ("2020-01-02", 0.002, 30, 8),
        ("2019-01-01", 0.003, 10, 12),
        ("2020-01-03", 0.004, 10, 16),
    ):
        points = b"".join(
            (
                f"<trkpt lat='0' lon='{index * spacing}'>"
                f"<ele>{100 + index * height}</ele>"
                f"<time>{day}T00:{index * seconds // 60:02d}:"
                f"{index * seconds % 60:02d}Z</time></trkpt>"
            ).encode()
            for index in range(3)
        )
        assert (await upload(client, timed_gpx(points))).status == 201
        existing_ids = {row["id"] for row in files}
        activities = await saved_activities(client)
        files.append(next(row for row in activities if row["id"] not in existing_ids))
    untimed = timed_gpx(b"<trkpt lat='1' lon='1'/><trkpt lat='1' lon='1.001'/>")
    assert (await upload(client, untimed)).status == 201
    existing_ids = {row["id"] for row in files}
    untimed_file = next(
        row for row in await saved_activities(client) if row["id"] not in existing_ids
    )
    metadata = await (
        await client.post(METADATA_URL, json={"id": untimed_file["id"]})
    ).json()
    assert (
        await client.put(
            METADATA_URL,
            json={"id": untimed_file["id"]}
            | metadata
            | {"date_override": "2020-03-01"},
        )
    ).status == 200
    for file, name in zip(
        files[:2], ("Synthetic short", "Synthetic long"), strict=True
    ):
        selection = {"id": file["id"]}
        metadata = await (await client.post(METADATA_URL, json=selection)).json()
        assert (
            await client.put(METADATA_URL, json=selection | metadata | {"name": name})
        ).status == 200
    for file, labels in (
        (files[0], [bike["id"], shoes["id"]]),
        (files[1], [bike["id"]]),
        (files[2], [bike["id"]]),
        (untimed_file, [unknown["id"], bike["id"]]),
    ):
        current = next(
            row for row in await saved_activities(client) if row["id"] == file["id"]
        )
        assert (
            await client.post(
                BULK_URL, json=bulk_edit([current], "equipment", "add", labels)
            )
        ).status == 200

    url = "/api/trackatlas/usage-report"
    query = {
        "kind": "highlights",
        "mode": "year",
        "category": None,
        "tag": None,
        "equipment": None,
        "period": "2020",
        "metric": "distance",
    }
    cold_elevation = await (
        await client.post(url, json=query | {"metric": "elevation"})
    ).json()
    cold_rows = {row["name"]: row["value"] for row in cold_elevation["rows"]}
    assert cold_rows["Synthetic bike"] == pytest.approx(16)
    assert cold_rows["Synthetic unknown"] is None
    activity_values = {}
    for file in files[:2]:
        details = await (
            await client.post(
                FILES_URL, json={"id": file["id"], "speed": True, "gradient": True}
            )
        ).json()
        activity_values[file["id"]] = details
    await client.post(url, json=query)
    latest = {row["id"]: row for row in (await query_activities(client))["files"]}
    for metric, expected, winner in (
        ("distance", max(latest[file["id"]]["distance_m"] for file in files[:2]), 1),
        ("duration", 60_000_000, 1),
        (
            "speed",
            max(
                activity_values[file["id"]]["moving_average_kmh"] for file in files[:2]
            ),
            0,
        ),
        ("elevation", 16, 1),
    ):
        response = await client.post(url, json=query | {"metric": metric})
        assert response.status == 200
        report = await response.json()
        rows = {row["name"]: row for row in report["rows"]}
        assert set(rows) == {"Synthetic bike", "Synthetic shoes", "Synthetic unknown"}
        assert rows["Synthetic bike"]["value"] == pytest.approx(expected)
        assert rows["Synthetic bike"]["activity_id"] == files[winner]["id"]
        assert rows["Synthetic bike"]["activity_name"] == (
            "Synthetic short" if winner == 0 else "Synthetic long"
        )
        if metric in ("speed", "duration", "elevation"):
            assert rows["Synthetic unknown"]["value"] is None
            assert rows["Synthetic unknown"]["activity_id"] is None
            assert rows["Synthetic unknown"]["activity_name"] is None
    assert rows["Synthetic shoes"]["value"] == pytest.approx(8)
    detail = await (
        await client.post(FILES_URL, json={"id": files[1]["id"], "detail": True})
    ).json()
    assert detail["name"] == "Synthetic long"
    assert detail["id"] == files[1]["id"]
    assert detail["metrics_ready"] is True
    assert detail["labels"]["equipment"] == ["Synthetic bike"]
    previous_year = await (
        await client.post(url, json=query | {"period": "2019"})
    ).json()
    assert {row["name"] for row in previous_year["rows"]} == {"Synthetic bike"}
    for invalid in (
        {"metric": "invalid"},
        {"mode": "month"},
        {"period": "all"},
        {"category": bike["id"]},
        {"metric": None},
    ):
        assert (await client.post(url, json=query | invalid)).status == 400


async def test_activity_detail_returns_smoothed_elevation_profile(entry, hass_client):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    recorded_points = b"".join(
        (
            f"<trkpt lat='0' lon='{index * 0.001}'>"
            f"<ele>{100 + index * 4}</ele>"
            f"<time>2020-01-01T00:00:{index * 10:02d}Z</time></trkpt>"
        ).encode()
        for index in range(4)
    )
    assert (await upload(client, timed_gpx(recorded_points))).status == 201
    (file,) = await saved_activities(client)

    response = await client.post(
        FILES_URL, json={"id": file["id"], "speed": True, "gradient": True}
    )
    assert response.status == 200
    details = await response.json()
    elevation = details["elevation"]
    speed = details["speed_profile"]
    assert speed["duration_s"] == 30
    origin = speed["time_origin_us"]
    assert speed["chart_intervals_us"] == [[origin, origin + 30_000_000]]
    assert [point[0] for point in speed["paths"][0]] == [0, 10, 20, 30]
    assert [point[1] for point in speed["paths"][0]] == pytest.approx(
        [details["moving_average_kmh"]] * 4
    )
    assert elevation["gain_m"] == 12
    assert elevation["loss_m"] == 0
    assert elevation["distance_m"] > 0
    assert len(elevation["profile"]) == 1
    assert [point[1] for point in elevation["profile"][0]] == [100, 104, 108, 112]
    assert elevation["coordinates"] == [[[0, index * 0.001] for index in range(4)]]


async def test_poster_data_requires_unlocked_vault_and_matches_activity_metrics(
    entry, hass_client, hass_client_no_auth, hass_read_only_access_token
):
    client = await hass_client()
    await initialize(client)
    request = {"id": "0" * 32, "poster": True}
    assert (await client.post(FILES_URL, json=request)).status == 409
    await unlock(client)
    recorded_points = b"".join(
        (
            f"<trkpt lat='0' lon='{index * 0.001}'>"
            f"<ele>{100 + index * 4}</ele>"
            f"<time>2020-01-01T00:00:{index * 10:02d}Z</time></trkpt>"
        ).encode()
        for index in range(4)
    )
    assert (await upload(client, timed_gpx(recorded_points))).status == 201
    (file,) = await saved_activities(client)
    anonymous = await hass_client_no_auth()
    assert (
        await anonymous.post(FILES_URL, json=request | {"id": file["id"]})
    ).status == 401
    other = await hass_client(hass_read_only_access_token)
    await initialize(other)
    await unlock(other)
    assert (
        await other.post(FILES_URL, json=request | {"id": file["id"]})
    ).status == 404
    poster = await client.post(FILES_URL, json=request | {"id": file["id"]})
    assert poster.status == 200 and poster.headers["Cache-Control"] == "no-store"
    result = await poster.json()
    detail = await (
        await client.post(
            FILES_URL, json={"id": file["id"], "speed": True, "gradient": True}
        )
    ).json()
    assert result["moving_average_kmh"] == detail["moving_average_kmh"]
    assert result["top_speed_kmh"] == detail["top_speed_kmh"]
    assert result["speed_legs"] == detail["speed_legs"]
    assert result["elevation"] == detail["elevation"]
    assert result["distance_m"] == pytest.approx(file["distance_m"])
    assert result["elapsed_us"] == file["elapsed_us"] == 30_000_000
    assert result["moving_time_s"] == 30
    assert result["start"] == [0, 0]
    assert result["end"] == [0, 0.003]
    assert len(result["paths"]) == 1
    assert (await client.post(FILES_URL, json=request)).status == 404
    missing_time = timed_gpx(b"<trkpt lat='1' lon='1'/><trkpt lat='1' lon='1.001'/>")
    assert (await upload(client, missing_time)).status == 201
    missing_file = next(
        row for row in await saved_activities(client) if row["id"] != file["id"]
    )
    missing_poster = await client.post(
        FILES_URL, json=request | {"id": missing_file["id"]}
    )
    assert (await missing_poster.json())["elapsed_us"] is None


async def test_poster_exposes_timestamped_pause_candidates(hass, entry, hass_client):
    await hass.config.async_set_time_zone("Europe/Helsinki")
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    points = b"".join(
        (
            f"<trkpt lat='0' lon='{index * 0.001}'><time>{timestamp}</time></trkpt>"
        ).encode()
        for index, timestamp in enumerate(
            (
                "2020-01-01T21:00:00Z",
                "2020-01-01T22:30:00Z",
                "2020-01-02T03:00:00Z",
                "2020-01-02T09:00:00Z",
                "2020-01-02T10:00:00Z",
            )
        )
    )
    assert (await upload(client, timed_gpx(points))).status == 201
    (file,) = await saved_activities(client)
    response = await client.post(FILES_URL, json={"id": file["id"], "poster": True})
    assert response.status == 200
    result = await response.json()
    assert result["pause_candidates"] == [
        [5_400_000_000, 0, 0, 0, 0.001],
        [16_200_000_000, 0, 0.001, 0, 0.002],
        [21_600_000_000, 0, 0.002, 0, 0.003],
        [3_600_000_000, 0, 0.003, 0, 0.004],
    ]


async def test_poster_gradient_does_not_restore_screened_display_gaps(
    entry, hass_client
):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    points = b"".join(
        (
            f"<trkpt lat='0' lon='{index * 0.1}'>"
            f"<time>2020-01-01T00:0{index}:00Z</time></trkpt>"
        ).encode()
        for index in range(4)
    )
    assert (await upload(client, timed_gpx(points))).status == 201
    (file,) = await saved_activities(client)
    request = {"id": file["id"]}
    poster = await (
        await client.post(FILES_URL, json=request | {"poster": True})
    ).json()
    detail = await (
        await client.post(FILES_URL, json=request | {"speed": True, "gradient": True})
    ).json()
    assert detail["speed_legs"]
    assert poster["paths"] == []
    assert poster["speed_legs"] == []


async def test_map_rejects_focus_activity_filter_bypass(entry, hass_client):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    assert (await upload(client, FIXTURE.read_bytes())).status == 201
    (activity,) = await saved_activities(client)

    response = await client.post(
        "/api/trackatlas/activity-map",
        json={
            "mode": "routes",
            "filters": activity_filters(search="no matching activity"),
            "focus_activity_id": activity["id"],
        },
    )
    assert response.status == 400


async def test_map_focus_returns_only_a_matching_activity(entry, hass_client):
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    assert (await upload(client, FIXTURE.read_bytes())).status == 201
    (activity,) = await saved_activities(client)

    response = await client.post(
        "/api/trackatlas/activity-map",
        json={
            "mode": "routes",
            "filters": activity_filters(),
            "detail": [-50, 100, 0.1, 0.01],
            "focus_activity_id": activity["id"],
        },
    )
    result = await response.json()

    assert response.status == 200
    assert list(result["routes"]) == [activity["id"]]
    assert result["truncated"] is False


async def test_speed_filter_uses_timed_edges_before_simplifying(entry, hass_client):
    client = await hass_client()
    await initialize(client)
    url = "/api/trackatlas/activity-map"
    request = {"mode": "routes", "filters": activity_filters()}
    bounds = request | {"speed_bounds": True}
    assert (await client.post(url, json=bounds)).status == 409
    await unlock(client)

    points = []
    for index, seconds in enumerate((0, 4, 14, 18, None, 22, 24)):
        timestamp = (
            f"<time>2020-01-01T00:00:{seconds:02d}Z</time>"
            if seconds is not None
            else ""
        )
        points.append(f"<trkpt lat='0' lon='{index / 1000}'>{timestamp}</trkpt>")
    # A geographically distant segment must never connect to the preceding one.
    points.append("</trkseg><trkseg><trkpt lat='0' lon='1'/>")
    assert (await upload(client, timed_gpx("".join(points).encode()))).status == 201

    status = await client.post(url, json=bounds)
    assert status.status == 200 and status.headers["Cache-Control"] == "no-store"
    # The raw 201 km/h leg after a missing timestamp does not set the slider ceiling.
    assert await status.json() == {"speed_max": 71, "truncated": False}
    assert await (
        await client.post(
            url, json=bounds | {"filters": activity_filters(search="absent")}
        )
    ).json() == {"speed_max": None, "truncated": False}

    full = await (await client.post(url, json=request)).json()
    activity_id = full["files"][0]["id"]
    assert "speed_max" not in full
    assert full["routes"][activity_id] == [[[0, 0], [0, 0.006]], [[0, 1]]]

    selected = request | {"filters": activity_filters(speed_range=[100, 120])}
    response = await client.post(url, json=selected | {"view": "remember"})
    assert response.status == 200
    paths = [[[0, 0], [0, 0.001]], [[0, 0.002], [0, 0.003]]]
    filtered = await response.json()
    assert filtered["routes"] == full["routes"]
    assert filtered["activity_count"] == 1
    restored = await (await client.post(url, json=request | {"view": "restore"})).json()
    assert restored["routes"] == full["routes"]
    assert restored["view"]["filters"]["speed_range"] == [100, 120]
    heatmap = await (await client.post(url, json=selected | {"mode": "heatmap"})).json()
    assert heatmap["heat"] == [paths]
    unmatched = await (
        await client.post(
            url, json=selected | {"filters": activity_filters(speed_range=[500, 600])}
        )
    ).json()
    assert unmatched["routes"] == {}
    assert unmatched["activity_count"] == 0
    focused = await client.post(
        url,
        json={
            "mode": "routes",
            "filters": activity_filters(speed_range=[500, 600]),
            "focus_activity_id": activity_id,
        },
    )
    assert focused.status == 400
    assert await focused.json() == {"error": "speed_no_match"}
    assert (
        await client.post(
            url, json=selected | {"filters": activity_filters(speed_range=[120, 100])}
        )
    ).status == 400
    assert (
        await client.post(
            url, json=selected | {"filters": activity_filters(speed_range=[True, 120])}
        )
    ).status == 400
    assert (
        await client.post(ACTIVITY_LIST_URL, json={"filters": selected["filters"]})
    ).status == 400


async def test_map_month_bounds_and_rating_range_match_overlay_totals(
    hass, entry, hass_client
):
    await hass.config.async_set_time_zone("UTC")
    client = await hass_client()
    await initialize(client)
    await unlock(client)
    for stamp, rating in (
        (b"2023-02-01T00", None),
        (b"2024-06-05T00", 3),
        (b"2025-11-12T00", 5),
    ):
        assert (
            await upload(client, timed_gpx().replace(b"2020-01-01T00", stamp))
        ).status == 201
        if rating is not None:
            selection = {"id": (await saved_activities(client))[0]["id"]}
            metadata = await (await client.post(METADATA_URL, json=selection)).json()
            assert (
                await client.put(
                    METADATA_URL, json=metadata | selection | {"rating": rating}
                )
            ).status == 200
    url = "/api/trackatlas/activity-map"
    filters = activity_filters(
        period="custom", start="2024-01-01", end="2025-12-31", rating_range=[2, 4]
    )
    for mode in ("routes", "heatmap"):
        response = await client.post(url, json={"mode": mode, "filters": filters})
        assert response.status == 200
        data = await response.json()
        assert data["month_bounds"] == ["2023-02", "2025-11"]
        assert data["activity_count"] == 1
        assert data["library_count"] == 3
        (shown,) = data["files"]
        assert shown["rating"] == 3
        assert data["distance_m"] == shown["distance_m"]
        assert data["elapsed_us"] == shown["elapsed_us"]
        assert data["routes" if mode == "routes" else "heat"]
    options = {"mode": "routes", "filters": filters, "date_months": True}
    response = await client.post(url, json=options)
    assert response.status == 200 and response.headers["Cache-Control"] == "no-store"
    assert await response.json() == {"date_months": ["2024-06"]}
    narrowed = filters | {"start": "2025-01-01"}
    response = await client.post(url, json=options | {"filters": narrowed})
    assert await response.json() == {"date_months": ["2024-06"]}
    no_dates = narrowed | {"rating_range": [4, 4]}
    response = await client.post(url, json=options | {"filters": no_dates})
    assert await response.json() == {"date_months": []}
    response = await client.post(url, json=options | {"speed_bounds": True})
    assert response.status == 400
    invalid = await client.post(
        url, json={"mode": "routes", "filters": activity_filters(rating_range=[5, 0])}
    )
    assert invalid.status == 400
