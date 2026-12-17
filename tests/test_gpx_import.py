"""Synthetic GPX tests through the authenticated HA import path."""

import asyncio
from contextlib import closing
from hashlib import sha256
from importlib import import_module
from pathlib import Path
from urllib.parse import quote

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

VAULT_URL = "/api/trackatlas/vault"
IMPORT_URL = "/api/trackatlas/import"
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


def upload(client, payload, **headers):
    return client.post(
        IMPORT_URL,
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
    geometry = GPX_START + b"<trk><trkseg>" + point * 150_000 + b"</trkseg></trk>"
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


def test_sql_failure_rolls_back_source_and_geometry(storage, tmp_path):
    directory = tmp_path / "synthetic"
    storage.create_vault(directory, "testowner", PASSPHRASE)
    with closing(storage.open_vault(directory, "testowner", PASSPHRASE)) as db:
        with db:
            db.execute(
                """
                CREATE TRIGGER synthetic_write_failure BEFORE INSERT ON activity_point
                WHEN NEW.segment_index = 1 BEGIN SELECT RAISE(ABORT, 'test fault'); END
                """
            )
        with pytest.raises(storage.STORAGE_ERRORS):
            storage.import_gpx(db, FILENAME, FIXTURE.read_bytes())
        for table in (
            "activity",
            "activity_source",
            "activity_track",
            "activity_segment",
            "activity_point",
        ):
            assert db.execute(f"SELECT count(*) FROM {table}").fetchone() == (0,)
        with db:
            db.execute("DROP TRIGGER synthetic_write_failure")
        assert storage.import_gpx(db, FILENAME, FIXTURE.read_bytes())
