"""Public basemap installation and bounded range validation."""

import hashlib
import json
from pathlib import Path
from runpy import run_path

import pytest

MODULE = run_path(
    str(
        Path(__file__).parents[1]
        / "custom_components/trackatlas/valhalla_finland/public_map.py"
    )
)
proxy_range = run_path(
    str(Path(__file__).parents[1] / "custom_components/trackatlas/public_map_api.py")
)["parse_range"]
install_once = MODULE["install_once"]
archive_info = MODULE["archive_info"]
parse_range = MODULE["parse_range"]


def stage(directory: Path, payload: bytes) -> Path:
    directory.mkdir()
    (directory / "finland.pmtiles").write_bytes(payload)
    (directory / "map.json").write_text(
        json.dumps(
            {
                "region": "finland",
                "schema": {"version": 5},
                "archive": {
                    "filename": "map_cache/finland.pmtiles",
                    "bytes": len(payload),
                    "sha256": hashlib.sha256(payload).hexdigest(),
                },
            }
        )
    )
    return directory


def test_install_and_reuse(tmp_path):
    payload = b"PMTiles\x03" + bytes(200)
    source = stage(tmp_path / "import", payload)
    cache = tmp_path / "map_cache" / "planner-finland"
    assert install_once(source, cache)
    inode = (cache / "finland.pmtiles").stat().st_ino
    (source / "finland.pmtiles").write_bytes(b"bad")
    assert not install_once(source, cache)
    assert (cache / "finland.pmtiles").stat().st_ino == inode
    assert (cache / "finland.pmtiles").read_bytes() == payload
    assert archive_info(cache)["region"] == "finland"


def test_corrupt_archive_never_published(tmp_path):
    source = stage(tmp_path / "import", b"PMTiles\x03" + bytes(200))
    (source / "finland.pmtiles").write_bytes(b"PMTiles\x03" + bytes([1]) * 200)
    cache = tmp_path / "map_cache" / "planner-finland"
    with pytest.raises(ValueError, match="checksum"):
        install_once(source, cache)
    assert not cache.exists()
    assert not list(cache.parent.glob(".planner-import-*"))


def test_symlink_manifest_rejected(tmp_path):
    source = stage(tmp_path / "import", b"PMTiles\x03" + bytes(200))
    manifest = source / "map.json"
    manifest.rename(tmp_path / "manifest")
    manifest.symlink_to(tmp_path / "manifest")
    with pytest.raises(OSError):
        install_once(source, tmp_path / "cache")


@pytest.mark.parametrize(
    "header",
    ["", "bytes=-12", "bytes=0-", "bytes=0-1,4-5", "bytes=5-3", "bytes=0-99999999"],
)
def test_invalid_ranges(header):
    assert proxy_range(header) is None
    with pytest.raises(ValueError):
        parse_range(header, 200)


def test_valid_ranges():
    assert proxy_range("bytes=0-127") == (0, 127)
    assert parse_range("bytes=0-127", 200) == (0, 127)
    with pytest.raises(ValueError):
        parse_range("bytes=199-200", 200)


def test_handler_serves_only_exact_range(tmp_path, monkeypatch):
    from io import BytesIO
    from unittest.mock import Mock

    payload = b"PMTiles\x03" + bytes(range(200))
    source = stage(tmp_path / "import", payload)
    cache = tmp_path / "cache"
    assert install_once(source, cache)

    handler_type = MODULE["Handler"]
    monkeypatch.setitem(handler_type._get.__globals__, "CACHE", cache)
    handler = handler_type.__new__(handler_type)
    handler.path = "/finland.pmtiles"
    handler.headers = {"Range": "bytes=8-17"}
    handler.send_response = Mock()
    handler.send_header = Mock()
    handler.end_headers = Mock()
    handler.send_error = Mock()
    handler.wfile = BytesIO()
    handler.do_GET()
    handler.send_response.assert_called_once_with(206)
    handler.send_header.assert_any_call("Content-Range", "bytes 8-17/208")
    assert handler.wfile.getvalue() == bytes(range(10))

    handler.headers = {}
    handler.do_GET()
    handler.send_error.assert_called_once_with(416)
    handler.path = "/../finland.pmtiles"
    handler.do_GET()
    handler.send_error.assert_called_with(404)


def test_busy_range_waits_for_an_available_reader(monkeypatch):
    from threading import BoundedSemaphore, Event, Thread
    from unittest.mock import Mock

    handler_type = MODULE["Handler"]
    readers = BoundedSemaphore(1)
    pending = BoundedSemaphore(2)
    waiting = Event()

    def acquire_reader(*, timeout):
        waiting.set()
        return readers.acquire(timeout=timeout)

    reader_limit = Mock()
    reader_limit.acquire.side_effect = acquire_reader
    reader_limit.release.side_effect = readers.release
    monkeypatch.setitem(handler_type.do_GET.__globals__, "REQUESTS", reader_limit)
    monkeypatch.setitem(handler_type.do_GET.__globals__, "PENDING_REQUESTS", pending)
    handler = handler_type.__new__(handler_type)
    handler._get = Mock()
    handler.send_error = Mock()

    # Simulate one preceding request that is still finishing its range.
    readers.acquire()
    worker = Thread(target=handler.do_GET)
    worker.start()
    try:
        assert waiting.wait(1)
    finally:
        readers.release()
        worker.join(2)
    assert not worker.is_alive()
    handler._get.assert_called_once_with()
    handler.send_error.assert_not_called()

    # A full pending queue must reject extra work without starting a read.
    handler._get.reset_mock()
    pending.acquire()
    pending.acquire()
    try:
        handler.do_GET()
        handler.send_error.assert_called_once_with(503)
        handler._get.assert_not_called()
    finally:
        pending.release()
        pending.release()


@pytest.mark.parametrize(
    "resource",
    [
        "finland.pmtiles",
        "digiroad.pmtiles",
        "hillshade.pmtiles",
        "hillshade-status",
        "barriers-overview",
        "condition-8-145-70.mvt",
        "package-inventory",
    ],
)
async def test_proxy_forwards_only_bounded_range_and_no_credentials(
    monkeypatch, socket_enabled, resource
):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from aiohttp import web
    from aiohttp.test_utils import TestServer

    namespace = run_path(
        str(
            Path(__file__).parents[1] / "custom_components/trackatlas/public_map_api.py"
        )
    )
    view = namespace["PublicMapView"]()
    monkeypatch.setitem(
        view.post.__globals__,
        "catalog_headers",
        AsyncMock(
            return_value={
                "X-TrackAtlas-Management": "a" * 64,
                "X-TrackAtlas-Catalog": "2",
            }
        ),
    )
    requests = []
    is_range = resource.endswith(".pmtiles")

    async def upstream(request):
        requests.append(request.headers)
        return web.Response(
            status=206 if is_range else 200,
            body=b"1234",
            headers={"Content-Range": "bytes 8-11/208"} if is_range else {},
        )

    upstream_app = web.Application()
    upstream_app.router.add_get(f"/{resource}", upstream)

    class Request:
        headers = {"Range": "bytes=8-11", "Authorization": "Bearer synthetic"}

        def __getitem__(self, _key):
            return SimpleNamespace(id="synthetic")

    user = SimpleNamespace(is_active=True, system_generated=False, is_admin=True)
    hass = SimpleNamespace(
        auth=SimpleNamespace(async_get_user=AsyncMock(return_value=user)),
        config_entries=SimpleNamespace(async_loaded_entries=lambda _: [object()]),
        data={},
    )
    request = Request()
    request.app = {namespace["KEY_HASS"]: hass}
    async with TestServer(upstream_app) as server:
        monkeypatch.setitem(
            view.get.__globals__, "_ORIGIN", str(server.make_url("/")).rstrip("/")
        )
        result = await view.get(request, resource)
        assert result.status == (206 if is_range else 200)
        assert result.body == b"1234"
        assert result.content_type == (
            "application/json"
            if resource in ("package-inventory", "hillshade-status")
            else "application/octet-stream"
        )
        if is_range:
            assert result.headers["Content-Range"] == "bytes 8-11/208"
            assert requests[0]["Range"] == "bytes=8-11"
        else:
            assert "Range" not in requests[0]
        assert "Authorization" not in requests[0]

        if resource == "package-inventory":
            user.is_admin = False
            result = await view.get(request, resource)
            assert result.status == 403
            assert len(requests) == 1
        user.is_active = False
        result = await view.get(request, resource)
        assert result.status == 403
        assert len(requests) == 1
        assert view.requires_auth


def stage_digiroad(directory: Path, payload: bytes, osm_sha: str = "a" * 64) -> Path:
    directory.mkdir(exist_ok=True)
    (directory / "digiroad.pmtiles").write_bytes(payload)
    (directory / "digiroad.json").write_text(
        json.dumps(
            {
                "region": "Finland",
                "schema": 1,
                "format": "pmtiles",
                "status": "public-candidate-not-for-production",
                "osm_source": {"sha256": osm_sha, "bytes": 1234},
                "archive": {
                    "bytes": len(payload),
                    "sha256": hashlib.sha256(payload).hexdigest(),
                },
            }
        )
    )
    return directory


def test_digiroad_independent_install_and_reuse(tmp_path):
    payload = b"PMTiles\x03" + bytes(200)
    base = stage(tmp_path / "base-stage", payload)
    cache = tmp_path / "cache" / "planner-finland"
    assert install_once(base, cache)
    base_manifest = archive_info(cache)
    base_manifest["source"] = {"sha256": "a" * 64, "bytes": 1234}
    base_inode = (cache / "finland.pmtiles").stat().st_ino
    source = stage_digiroad(tmp_path / "digiroad-stage", payload)
    optional = cache.with_name("planner-digiroad")
    assert install_once(source, optional, "digiroad", base_manifest)
    inode = (optional / "digiroad.pmtiles").stat().st_ino
    (source / "digiroad.pmtiles").write_bytes(b"corrupt")
    assert not install_once(source, optional, "digiroad", base_manifest)
    assert (optional / "digiroad.pmtiles").stat().st_ino == inode
    assert (cache / "finland.pmtiles").stat().st_ino == base_inode
    assert archive_info(optional, "digiroad")["schema"] == 1


def test_digiroad_wrong_snapshot_never_installed(tmp_path):
    source = stage_digiroad(tmp_path / "stage", b"PMTiles\x03" + bytes(200), "b" * 64)
    cache = tmp_path / "cache"
    with pytest.raises(ValueError, match="snapshot"):
        install_once(
            source, cache, "digiroad", {"source": {"sha256": "a" * 64, "bytes": 1234}}
        )
    assert not cache.exists()


def test_corrupt_digiroad_never_installed(tmp_path):
    source = stage_digiroad(tmp_path / "stage", b"PMTiles\x03" + bytes(200))
    (source / "digiroad.pmtiles").write_bytes(b"PMTiles\x03" + bytes([1]) * 200)
    cache = tmp_path / "cache"
    with pytest.raises(ValueError, match="checksum"):
        install_once(
            source, cache, "digiroad", {"source": {"sha256": "a" * 64, "bytes": 1234}}
        )
    assert not cache.exists()


def test_digiroad_status_range_and_snapshot_guard(tmp_path, monkeypatch):
    from io import BytesIO
    from unittest.mock import Mock

    base = stage(tmp_path / "base-stage", b"PMTiles\x03" + bytes(200))
    manifest_path = base / "map.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["source"] = {"sha256": "a" * 64, "bytes": 1234}
    manifest_path.write_text(json.dumps(manifest))
    base_cache = tmp_path / "cache" / "planner-finland"
    assert install_once(base, base_cache)
    source = stage_digiroad(tmp_path / "digiroad-stage", b"PMTiles\x03" + bytes(200))
    optional = base_cache.with_name("planner-digiroad")
    handler_type = MODULE["Handler"]
    monkeypatch.setitem(handler_type._get.__globals__, "CACHE", base_cache)
    monkeypatch.setitem(handler_type._get.__globals__, "DIGIROAD_CACHE", optional)
    handler = handler_type.__new__(handler_type)
    handler.send_response = Mock()
    handler.send_header = Mock()
    handler.end_headers = Mock()
    handler.send_error = Mock()
    handler.wfile = BytesIO()
    handler.path = "/digiroad-status"
    handler.do_GET()
    handler.send_error.assert_called_once_with(404)
    assert install_once(source, optional, "digiroad", archive_info(base_cache))
    handler.do_GET()
    handler.send_response.assert_called_once_with(200)
    assert json.loads(handler.wfile.getvalue())["schema"] == 1
    handler.wfile = BytesIO()
    handler.path = "/digiroad.pmtiles"
    handler.headers = {"Range": "bytes=0-7"}
    handler.do_GET()
    handler.send_response.assert_called_with(206)
    assert handler.wfile.getvalue() == b"PMTiles\x03"
    manifest["source"]["sha256"] = "b" * 64
    (base_cache / "map.json").write_text(json.dumps(manifest))
    handler.path = "/digiroad-status"
    handler.do_GET()
    assert handler.send_error.call_count == 2


def stage_overview(directory, base_sha, digiroad_sha, extra=None):
    import zipfile

    directory.mkdir()
    path = directory / "overview.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            "barriers.geojson", b'{"type":"FeatureCollection","features":[]}'
        )
        archive.writestr("condition-empty.mvt", b"empty")
        archive.writestr("condition-8-145-70.mvt", b"tile")
        if extra:
            archive.writestr(extra, b"unexpected")
    (directory / "overview.json").write_text(
        json.dumps(
            {
                "region": "Finland",
                "schema": 1,
                "format": "zip",
                "base_sha256": base_sha,
                "digiroad_sha256": digiroad_sha,
                "archive": {
                    "bytes": path.stat().st_size,
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                },
            }
        )
    )
    return directory


def test_overview_retention_and_resource_guard(tmp_path, monkeypatch):
    from io import BytesIO
    from unittest.mock import Mock

    base = stage(tmp_path / "base", b"PMTiles\x03" + bytes(200))
    manifest = archive_info(base)
    manifest["source"] = {"sha256": "a" * 64, "bytes": 1234}
    (base / "map.json").write_text(json.dumps(manifest))
    digiroad = stage_digiroad(tmp_path / "digiroad", b"PMTiles\x03" + bytes([1]) * 200)
    source = stage_overview(
        tmp_path / "stage",
        manifest["archive"]["sha256"],
        archive_info(digiroad, "digiroad")["archive"]["sha256"],
    )
    cache = tmp_path / "overview"
    assert install_once(source, cache, "overview", manifest)
    inode = (cache / "overview.zip").stat().st_ino
    (source / "overview.zip").unlink()
    assert not install_once(source, cache, "overview", manifest)
    assert (cache / "overview.zip").stat().st_ino == inode
    handler_type = MODULE["Handler"]
    for key, value in (
        ("CACHE", base),
        ("DIGIROAD_CACHE", digiroad),
        ("OVERVIEW_CACHE", cache),
    ):
        monkeypatch.setitem(handler_type._get.__globals__, key, value)
    handler = handler_type.__new__(handler_type)
    handler.send_response = Mock()
    handler.send_header = Mock()
    handler.end_headers = Mock()
    handler.send_error = Mock()
    handler.headers = {}

    def get(path):
        handler.path = path
        handler.wfile = BytesIO()
        handler.do_GET()
        return handler.wfile.getvalue()

    assert json.loads(get("/overview-status"))["condition"]
    assert get("/condition-8-145-70.mvt") == b"tile"
    assert get("/condition-9-0-0.mvt") == b"empty"
    assert json.loads(get("/barriers-overview"))["type"] == "FeatureCollection"
    get("/condition-8-256-0.mvt")
    handler.send_error.assert_called_with(404)
    (digiroad / "digiroad.json").unlink()
    assert not json.loads(get("/overview-status"))["condition"]
    assert get("/condition-8-145-70.mvt") == b""
    handler.send_error.assert_called_with(404)
    assert get("/barriers-overview")


def test_overview_rejects_unexpected_members_and_base(tmp_path):
    base = {"archive": {"sha256": "a" * 64}}
    source = stage_overview(tmp_path / "stage", "a" * 64, "b" * 64, "../bad")
    cache = tmp_path / "cache"
    with pytest.raises(ValueError, match="member"):
        install_once(source, cache, "overview", base)
    assert not cache.exists()
    with pytest.raises(ValueError, match="basemap"):
        install_once(source, cache, "overview", {"archive": {"sha256": "c" * 64}})


@pytest.mark.parametrize("kind", ["terrain", "relief", "sea"])
def test_optional_terrain_package_install_and_reuse(tmp_path, kind):
    manifest_name, archive_name = MODULE["PACKAGE_FILES"][kind]
    source = tmp_path / "import"
    source.mkdir()
    payload = b"PMTiles\x03" + bytes(200)
    (source / archive_name).write_bytes(payload)
    manifest = {
        "region": "Finland",
        "format": "pmtiles",
        "schema": 1,
        "snapshot": 2019,
        "vertical_datum": "N2000",
        "interval_m": 5,
        "retrieved": "2026-12-29",
        "license": "ODbL" if kind == "sea" else "CC BY 4.0",
        "archive": {
            "bytes": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
        },
    }
    (source / manifest_name).write_text(json.dumps(manifest))
    root = tmp_path / "map_cache"
    cache = root / MODULE["PACKAGE_DIRECTORIES"][kind]
    assert install_once(source, cache, kind)
    assert archive_info(cache, kind) == manifest
    row = next(
        row
        for row in MODULE["package_inventory"](root)["packages"]
        if row["kind"] == kind
    )
    assert row["provenance"] == {
        "license": manifest["license"],
        "retrieved": manifest["retrieved"],
    }
    (source / archive_name).unlink()
    assert not install_once(source, cache, kind)


def test_condition_retrieval_date_is_optional_and_validated():
    extract = MODULE["condition_retrieved"]
    assert extract({}) is None
    for value in ("invalid", "2026-12-29", None, 123):
        assert extract({"sources": {"condition": {"last_retrieved": value}}}) is None
    value = "2026-12-29T22:01:21.689470+00:00"
    assert extract({"sources": {"condition": {"last_retrieved": value}}}) == value


def test_package_inventory_is_read_only_when_missing(tmp_path):
    root = tmp_path / "absent-cache"
    result = MODULE["package_inventory"](root)
    assert result["inventory_version"] == 1
    assert result["free_bytes"] is None
    assert {row["id"] for row in result["packages"]} == {
        "finland.base",
        "finland.digiroad",
        "finland.overview",
        "finland.sea",
        "finland.relief",
        "finland.terrain",
        "finland.hillshade",
    }
    assert all(row["state"] == "missing" for row in result["packages"])
    assert not root.exists()


def test_inventory_distinguishes_compatibility_and_preserves_packages(tmp_path):
    root = tmp_path / "cache"
    root.mkdir()
    payload = b"PMTiles\x03" + bytes(200)
    base = stage(root / "planner-finland", payload)
    metadata = archive_info(base)
    metadata["source"] = {"sha256": "a" * 64, "bytes": 1234}
    (base / "map.json").write_text(json.dumps(metadata))
    digiroad = stage_digiroad(root / "planner-digiroad", payload, "b" * 64)
    digiroad_manifest = archive_info(digiroad, "digiroad")
    overview = stage_overview(
        root / "planner-overview",
        metadata["archive"]["sha256"],
        digiroad_manifest["archive"]["sha256"],
    )
    (root / "planner-sea").mkdir()  # Incomplete package, not missing.
    (root / "planner-terrain").symlink_to(base, target_is_directory=True)
    before = {path: path.stat().st_mtime_ns for path in root.rglob("*")}

    def entries():
        result = MODULE["package_inventory"](root)
        assert result["free_bytes"] > 0
        return {row["kind"]: row for row in result["packages"]}

    rows = entries()
    assert rows["base"]["state"] == "installed"
    assert rows["base"]["archive_bytes"] == len(payload)
    assert rows["base"]["data_version"] == hashlib.sha256(payload).hexdigest()
    assert rows["base"]["schema_version"] == 5
    assert rows["digiroad"]["state"] == "incompatible"
    assert rows["digiroad"]["dependencies"] == ["finland.base"]
    assert rows["overview"]["state"] == "installed"
    assert rows["overview"]["barriers_available"]
    assert not rows["overview"]["condition_available"]
    assert rows["relief"]["state"] == "missing"
    assert rows["sea"]["state"] == "invalid"
    assert rows["terrain"]["state"] == "invalid"
    assert before == {path: path.stat().st_mtime_ns for path in root.rglob("*")}

    digiroad_manifest["osm_source"]["sha256"] = "a" * 64
    (digiroad / "digiroad.json").write_text(json.dumps(digiroad_manifest))
    rows = entries()
    assert rows["digiroad"]["state"] == "installed"
    assert rows["overview"]["condition_available"]
    (base / "map.json").unlink()
    rows = entries()
    assert rows["base"]["state"] == "invalid"
    assert rows["overview"]["state"] == "incompatible"
    assert not rows["overview"]["barriers_available"]
    assert overview.is_dir() and digiroad.is_dir()


@pytest.mark.parametrize("hillshade_supported", [False, True])
def test_inventory_http_endpoint_returns_fixed_contract(
    tmp_path, monkeypatch, hillshade_supported
):
    from io import BytesIO
    from unittest.mock import Mock

    handler_type = MODULE["Handler"]
    monkeypatch.setitem(
        handler_type._get.__globals__, "CACHE", tmp_path / "planner-finland"
    )
    handler = handler_type.__new__(handler_type)
    handler.path = "/package-inventory"
    handler.headers = {"X-TrackAtlas-Hillshade": "1"} if hillshade_supported else {}
    handler.send_response = Mock()
    handler.send_header = Mock()
    handler.end_headers = Mock()
    handler.wfile = BytesIO()
    handler.do_GET()
    handler.send_response.assert_called_once_with(200)
    result = json.loads(handler.wfile.getvalue())
    assert len(result["packages"]) == (7 if hillshade_supported else 6)
    assert all(row["state"] == "missing" for row in result["packages"])
    assert not list(tmp_path.iterdir())


def test_staged_candidates_are_read_only_and_check_dependencies_and_space(
    tmp_path, monkeypatch
):
    from types import SimpleNamespace

    root = tmp_path / "cache"
    root.mkdir()
    payload = b"PMTiles\x03" + bytes(200)
    source = stage(tmp_path / "import", payload)
    stage_digiroad(source, payload)
    (source / "sea.json").write_text("{}")
    inventory = MODULE["package_inventory"]
    monkeypatch.setattr(
        MODULE["shutil"], "disk_usage", lambda _: SimpleNamespace(free=1_000_000_000)
    )

    def entries():
        return {row["kind"]: row for row in inventory(root, source)["packages"]}

    rows = entries()
    assert rows["base"]["staged"]["state"] == "ready"
    assert (
        rows["base"]["staged"]["required_free_bytes"]
        == len(payload) + 256 * 1024 * 1024
    )
    assert rows["digiroad"]["staged"]["state"] == "incompatible"
    assert rows["sea"]["staged"]["state"] == "invalid"
    assert rows["terrain"]["staged"]["state"] == "missing"
    assert not list(root.iterdir())
    base = stage(root / "planner-finland", payload)
    manifest = archive_info(base)
    manifest["source"] = {"sha256": "a" * 64, "bytes": 1234}
    (base / "map.json").write_text(json.dumps(manifest))
    assert entries()["base"]["staged"]["state"] == "same"
    assert entries()["digiroad"]["staged"]["state"] == "ready"
    monkeypatch.setattr(
        MODULE["shutil"], "disk_usage", lambda _: SimpleNamespace(free=1)
    )
    assert entries()["digiroad"]["staged"]["state"] == "insufficient_space"
    assert entries()["base"]["staged"]["state"] == "same"
    assert list(root.iterdir()) == [base]


def test_staged_base_reports_other_packages_that_would_become_incompatible(tmp_path):
    root = tmp_path / "cache"
    root.mkdir()
    base = stage(root / "planner-finland", b"PMTiles\x03" + bytes(200))
    manifest = archive_info(base)
    manifest["source"] = {"sha256": "a" * 64, "bytes": 1234}
    (base / "map.json").write_text(json.dumps(manifest))
    digiroad = stage_digiroad(root / "planner-digiroad", b"PMTiles\x03" + bytes(200))
    stage_overview(
        root / "planner-overview",
        manifest["archive"]["sha256"],
        archive_info(digiroad, "digiroad")["archive"]["sha256"],
    )
    candidate = stage(tmp_path / "import", b"PMTiles\x03" + bytes([1]) * 200)
    candidate_manifest = archive_info(candidate)
    candidate_manifest["source"] = {"sha256": "b" * 64, "bytes": 1234}
    (candidate / "map.json").write_text(json.dumps(candidate_manifest))
    rows = {
        row["kind"]: row
        for row in MODULE["package_inventory"](root, candidate)["packages"]
    }
    assert rows["base"]["staged"]["affected_packages"] == [
        "finland.digiroad",
        "finland.overview",
    ]
    assert all(
        rows[kind]["state"] == "installed" for kind in ("base", "digiroad", "overview")
    )


def test_staged_archive_rejects_symlink_and_fifo_without_reading(tmp_path):
    import os

    root = tmp_path / "cache"
    root.mkdir()
    source = stage(tmp_path / "import", b"PMTiles\x03" + bytes(200))
    archive = source / "finland.pmtiles"
    real_file = tmp_path / "real.pmtiles"
    archive.rename(real_file)
    archive.symlink_to(real_file)

    def state():
        rows = MODULE["package_inventory"](root, source)["packages"]
        return next(row for row in rows if row["kind"] == "base")["staged"]["state"]

    assert state() == "invalid"
    archive.unlink()
    os.mkfifo(archive)
    assert state() == "invalid"
    assert not list(root.iterdir())


def test_approved_changes_preserve_previous_archive_and_removal(tmp_path):
    change = MODULE["change_package"]
    cache = tmp_path / "map_cache"
    source = stage(tmp_path / "source", b"PMTiles\x03" + bytes(200))
    old_sha = archive_info(source)["archive"]["sha256"]
    change(cache, source, "base", "install", None, old_sha)
    active = cache / "planner-finland"
    old = (active / "finland.pmtiles").read_bytes()
    candidate = stage(tmp_path / "candidate", b"PMTiles\x03" + bytes([1]) * 200)
    new_sha = archive_info(candidate)["archive"]["sha256"]
    with pytest.raises(ValueError, match="Candidate"):
        change(cache, candidate, "base", "update", old_sha, old_sha)
    (candidate / "finland.pmtiles").write_bytes(b"PMTiles\x03" + bytes([2]) * 200)
    with pytest.raises(ValueError, match="checksum"):
        change(cache, candidate, "base", "update", old_sha, new_sha)
    assert (active / "finland.pmtiles").read_bytes() == old
    (candidate / "finland.pmtiles").write_bytes(b"PMTiles\x03" + bytes([1]) * 200)
    change(cache, candidate, "base", "update", old_sha, new_sha)
    assert archive_info(active)["archive"]["sha256"] == new_sha
    with pytest.raises(ValueError, match="Installed version"):
        change(cache, candidate, "base", "remove", old_sha, None)
    change(cache, candidate, "base", "remove", new_sha, None)
    assert not active.exists()
    assert MODULE["managed_marker"](cache, "base").is_file()
    assert candidate.exists()
    MODULE["recover_package_changes"](cache)
    assert not active.exists()


def test_interrupted_replacement_is_recovered(tmp_path):
    cache = tmp_path / "map_cache"
    cache.mkdir()
    rollback = stage(cache / ".rollback-base", b"PMTiles\x03" + bytes(200))
    MODULE["recover_package_changes"](cache)
    active = cache / "planner-finland"
    assert active.is_dir()
    assert not rollback.exists()
    assert archive_info(active)["archive"]["bytes"] == 208


def test_generation_pin_rejects_stale_and_unpinned_managed_reads(tmp_path, monkeypatch):
    from io import BytesIO
    from unittest.mock import Mock

    cache = tmp_path / "map_cache"
    source = stage(tmp_path / "source", b"PMTiles\x03" + bytes(200))
    version = archive_info(source)["archive"]["sha256"]
    MODULE["change_package"](cache, source, "base", "install", None, version)
    handler_type = MODULE["Handler"]
    monkeypatch.setitem(
        handler_type._get.__globals__, "CACHE", cache / "planner-finland"
    )
    handler = handler_type.__new__(handler_type)
    handler.path = "/finland.pmtiles"
    handler.send_response = Mock()
    handler.send_header = Mock()
    handler.end_headers = Mock()
    handler.send_error = Mock()
    handler.wfile = BytesIO()
    for headers in (
        {"Range": "bytes=0-7"},
        {"Range": "bytes=0-7", "If-Match": '"' + "f" * 64 + '"'},
    ):
        handler.headers = headers
        handler.do_GET()
        handler.send_error.assert_called_with(412)
        assert not handler.wfile.getvalue()
    handler.headers = {"Range": "bytes=0-7", "If-Match": f'"{version}"'}
    handler.do_GET()
    handler.send_response.assert_called_once_with(206)
    assert handler.wfile.getvalue() == b"PMTiles\x03"


def test_management_requires_explicit_key_and_rejects_untrusted_commands(monkeypatch):
    from io import BytesIO
    from unittest.mock import Mock

    handler_type = MODULE["Handler"]
    globals_ = handler_type.do_POST.__globals__
    handler = handler_type.__new__(handler_type)
    handler.path = "/package-operation"
    handler.headers = {"X-TrackAtlas-Management": "a" * 64}
    handler.send_error = Mock()
    monkeypatch.setitem(globals_, "MANAGEMENT_KEY", None)
    handler.do_POST()
    handler.send_error.assert_called_once_with(403)
    monkeypatch.setitem(globals_, "MANAGEMENT_KEY", "b" * 64)
    handler.do_POST()
    handler.send_error.assert_called_with(403)
    handler.headers = {
        "X-TrackAtlas-Management": "b" * 64,
        "Content-Type": "application/json",
    }
    handler.connection = Mock()
    for payload in (
        b'{"kind":"../base","action":"remove","expected_current":null,"expected_candidate":null}',
        b'{"kind":"base","action":"remove","expected_current":null,"expected_candidate":null,"path":"/data"}',
        b"{}",
    ):
        handler.rfile = BytesIO(payload)
        handler.headers["Content-Length"] = str(len(payload))
        handler.do_POST()
        handler.send_error.assert_called_with(400)


async def test_management_proxy_rechecks_admin_and_never_forwards_ha_credentials(
    monkeypatch, socket_enabled
):
    from asyncio import Lock
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from aiohttp import web
    from aiohttp.test_utils import TestServer

    namespace = run_path(
        str(
            Path(__file__).parents[1] / "custom_components/trackatlas/public_map_api.py"
        )
    )
    view = namespace["PublicMapView"]()
    monkeypatch.setitem(
        view.post.__globals__,
        "catalog_headers",
        AsyncMock(
            return_value={
                "X-TrackAtlas-Management": "a" * 64,
                "X-TrackAtlas-Catalog": "2",
            }
        ),
    )
    requests = []

    async def upstream(request):
        requests.append((request.headers, await request.json()))
        return web.json_response(
            {"state": "running", "kind": "base", "action": "install"}, status=202
        )

    app = web.Application()
    app.router.add_post("/package-operation", upstream)
    user = SimpleNamespace(is_active=True, system_generated=False, is_admin=False)
    hass = SimpleNamespace(
        auth=SimpleNamespace(async_get_user=AsyncMock(return_value=user)),
        config_entries=SimpleNamespace(async_loaded_entries=lambda _: [object()]),
        data={namespace["MANAGEMENT_KEY"]: "a" * 64},
    )
    command = {
        "kind": "base",
        "action": "install",
        "expected_current": None,
        "expected_candidate": "b" * 64,
    }
    payload = json.dumps(command).encode()

    class Request:
        method = "POST"
        headers = {"Authorization": "Bearer synthetic"}
        content_type = "application/json"
        content_length = len(payload)
        content = SimpleNamespace(readexactly=AsyncMock(return_value=payload))

        def __getitem__(self, _key):
            return SimpleNamespace(id="synthetic")

    request = Request()
    request.app = {namespace["KEY_HASS"]: hass}
    async with TestServer(app) as server:
        monkeypatch.setitem(
            view._operation.__globals__,
            "_ORIGIN",
            str(server.make_url("/")).rstrip("/"),
        )
        assert (await view.post(request, "package-operation")).status == 403
        assert not requests
        user.is_admin = True
        lock = hass.data.setdefault(namespace["_OPERATION_LOCK"], Lock())
        async with lock:
            assert (await view.post(request, "package-operation")).status == 409
            assert not requests
        assert (await view.post(request, "package-operation")).status == 202
        headers, body = requests[0]
        assert headers["X-TrackAtlas-Management"] == "a" * 64
        assert "Authorization" not in headers
        assert body == command
        user.is_active = False
        assert (await view.post(request, "package-operation")).status == 403
        assert len(requests) == 1


def test_base_removal_requires_explicit_dependent_removal(tmp_path):
    change = MODULE["change_package"]
    cache = tmp_path / "cache"
    source = stage(tmp_path / "base", b"PMTiles\x03" + bytes(200))
    manifest = archive_info(source)
    manifest["source"] = {"sha256": "a" * 64, "bytes": 1234}
    (source / "map.json").write_text(json.dumps(manifest))
    base_version = manifest["archive"]["sha256"]
    change(cache, source, "base", "install", None, base_version)
    digiroad = stage_digiroad(tmp_path / "digiroad", b"PMTiles\x03" + bytes([1]) * 200)
    digiroad_version = archive_info(digiroad, "digiroad")["archive"]["sha256"]
    change(cache, digiroad, "digiroad", "install", None, digiroad_version)
    with pytest.raises(ValueError, match="dependent"):
        change(cache, source, "base", "remove", base_version, None)
    assert (cache / "planner-finland").exists()
    assert (cache / "planner-digiroad").exists()
    change(cache, digiroad, "digiroad", "remove", digiroad_version, None)
    change(cache, source, "base", "remove", base_version, None)
    assert not (cache / "planner-finland").exists()


def test_authenticated_local_operation_runs_background_job(tmp_path, monkeypatch):
    from io import BytesIO
    from threading import Event
    from unittest.mock import Mock

    handler_type = MODULE["Handler"]
    globals_ = handler_type.do_POST.__globals__
    source = stage(tmp_path / "source", b"PMTiles\x03" + bytes(200))
    cache = tmp_path / "map_cache" / "planner-finland"
    version = archive_info(source)["archive"]["sha256"]
    monkeypatch.setitem(globals_, "CACHE", cache)
    monkeypatch.setitem(globals_, "IMPORT", source)
    monkeypatch.setitem(globals_, "MANAGEMENT_KEY", "a" * 64)
    monkeypatch.setitem(globals_, "OPERATION", {"state": "idle"})
    completed = Event()
    original = globals_["run_package_operation"]

    def worker(command, *args):
        try:
            original(command, *args)
        finally:
            completed.set()

    monkeypatch.setitem(globals_, "run_package_operation", worker)
    handler = handler_type.__new__(handler_type)
    handler.path = "/package-operation"
    payload = json.dumps(
        {
            "kind": "base",
            "action": "install",
            "expected_current": None,
            "expected_candidate": version,
        }
    ).encode()
    handler.headers = {
        "X-TrackAtlas-Management": "a" * 64,
        "Content-Type": "application/json",
        "Content-Length": str(len(payload)),
    }
    handler.connection = Mock()
    handler.send_response = Mock()
    handler.send_header = Mock()
    handler.end_headers = Mock()
    handler.send_error = Mock()
    handler.rfile = BytesIO(payload)
    handler.wfile = BytesIO()
    handler.do_POST()
    handler.send_response.assert_called_once_with(202)
    assert json.loads(handler.wfile.getvalue())["state"] == "running"
    assert completed.wait(5)
    assert archive_info(cache)["archive"]["sha256"] == version
    handler.wfile = BytesIO()
    handler.do_GET()
    assert json.loads(handler.wfile.getvalue())["state"] == "succeeded"


def catalog_fixture(tmp_path, payload):
    source = stage(tmp_path / "source", payload)
    entry = {
        "id": "finland.base",
        "path": "/releases/finland.pmtiles",
        "manifest": archive_info(source),
        "source_date": "2026-12-30",
        "license": "ODbL",
        "attribution": "Synthetic test data",
    }
    raw = json.dumps({"catalog_version": 1, "packages": [entry]}).encode()
    (source / "catalog.json").write_bytes(raw)
    return source, entry, hashlib.sha256(raw).hexdigest()


def test_catalog_is_pinned_and_rejects_arbitrary_paths(tmp_path):
    source, entry, pin = catalog_fixture(tmp_path, b"PMTiles\x03" + bytes(200))
    load = MODULE["load_catalog"]
    assert load(source, pin, "https://maps.example.org") == {"base": entry}
    with pytest.raises(ValueError, match="checksum"):
        load(source, "a" * 64, "https://maps.example.org")
    with pytest.raises(ValueError, match="origin"):
        load(source, pin, "http://maps.example.org")
    for path in ("//other.example.org/asset", "/../asset", "/file?secret=x"):
        entry["path"] = path
        raw = json.dumps({"catalog_version": 1, "packages": [entry]}).encode()
        (source / "catalog.json").write_bytes(raw)
        with pytest.raises(ValueError, match="path"):
            load(source, hashlib.sha256(raw).hexdigest(), "https://maps.example.org")


def test_catalog_preview_is_read_only(tmp_path):
    source, entry, pin = catalog_fixture(tmp_path, b"PMTiles\x03" + bytes(200))
    cache = tmp_path / "cache"
    cache.mkdir()
    inventory = MODULE["package_inventory"](cache)
    entries = MODULE["load_catalog"](source, pin, "https://maps.example.org")
    MODULE["catalog_preview"](cache, inventory, entries)
    base = next(row for row in inventory["packages"] if row["kind"] == "base")
    assert base["catalog"]["state"] == "ready"
    assert (
        base["catalog"]["required_free_bytes"]
        == 2 * entry["manifest"]["archive"]["bytes"] + MODULE["IMPORT_RESERVE"]
    )
    assert not list(cache.iterdir())


def test_download_pause_resume_and_checksum(tmp_path):
    from io import BytesIO
    from threading import Event

    payload = b"PMTiles\x03" + bytes(2 * 1024 * 1024)
    _, entry, _ = catalog_fixture(tmp_path, payload)
    cache = tmp_path / "cache"
    cache.mkdir()
    cancel = Event()
    requests = []

    class Response(BytesIO):
        pass

    class Transport:
        def open(self, request, timeout):
            requests.append(request)
            offset = (
                int(request.get_header("Range")[6:-1])
                if request.has_header("Range")
                else 0
            )
            response = Response(payload[offset:])
            response.status = 206 if offset else 200
            response.headers = {"Content-Length": str(len(payload) - offset)}
            if offset:
                response.headers["Content-Range"] = (
                    f"bytes {offset}-{len(payload) - 1}/{len(payload)}"
                )
            return response

    def stop_after_chunk(received, _total):
        if received:
            cancel.set()

    download = MODULE["download_archive"]
    with pytest.raises(MODULE["DownloadPaused"]):
        download(
            cache,
            "base",
            entry,
            "https://maps.example.org",
            cancel,
            stop_after_chunk,
            opener=Transport(),
        )
    assert MODULE["partial_bytes"](cache, "base", entry["manifest"]) == 1024 * 1024
    cancel.clear()
    directory = download(
        cache,
        "base",
        entry,
        "https://maps.example.org",
        cancel,
        lambda *_: None,
        opener=Transport(),
    )
    assert requests[1].get_header("Range") == "bytes=1048576-"
    assert requests[1].full_url == "https://maps.example.org/releases/finland.pmtiles"
    assert (
        archive_info(directory)["archive"]["sha256"]
        == hashlib.sha256(payload).hexdigest()
    )
    assert archive_info(directory)["distribution"]["license"] == "ODbL"
    (directory / "finland.pmtiles").write_bytes(
        b"PMTiles\x03" + bytes([1]) * (len(payload) - 8)
    )
    with pytest.raises(ValueError, match="checksum"):
        download(
            cache,
            "base",
            entry,
            "https://maps.example.org",
            cancel,
            lambda *_: None,
            opener=Transport(),
        )
    assert (directory / "finland.pmtiles").stat().st_size == 0


def test_catalog_operation_installs_only_approved_archive(tmp_path, monkeypatch):
    from io import BytesIO

    payload = b"PMTiles\x03" + bytes(200)
    source, entry, pin = catalog_fixture(tmp_path, payload)
    cache = tmp_path / "cache"
    cache.mkdir()
    run = MODULE["run_catalog_download"]
    globals_ = run.__globals__
    monkeypatch.setitem(globals_, "CACHE", cache / "planner-finland")
    monkeypatch.setitem(globals_, "IMPORT", source)
    monkeypatch.setitem(globals_, "CATALOG_PIN", pin)
    monkeypatch.setitem(globals_, "CATALOG_ORIGIN", "https://maps.example.org")
    monkeypatch.setitem(globals_, "OPERATION", {})
    original = globals_["download_archive"]
    calls = []

    class Response(BytesIO):
        status = 200
        headers = {"Content-Length": str(len(payload))}

    class Transport:
        def open(self, request, timeout):
            calls.append(request.full_url)
            return Response(payload)

    def transfer(*args):
        return original(*args, opener=Transport())

    monkeypatch.setitem(globals_, "download_archive", transfer)
    command = {
        "kind": "base",
        "action": "download",
        "expected_current": None,
        "expected_candidate": "a" * 64,
    }
    with pytest.raises(ValueError, match="changed"):
        run(command)
    assert not calls
    command["expected_candidate"] = entry["manifest"]["archive"]["sha256"]
    run(command)
    assert calls == ["https://maps.example.org/releases/finland.pmtiles"]
    assert archive_info(cache / "planner-finland")["distribution"]["license"] == "ODbL"
    assert not (cache / "planner-digiroad").exists()
    assert not list((cache / ".catalog-downloads").iterdir())
    with pytest.raises(ValueError, match="not ready"):
        run(command)
    assert len(calls) == 1


def test_rollback_selection_survives_cache_loss_and_download_cleanup(tmp_path):
    change = MODULE["change_package"]
    cache = tmp_path / "map_cache"
    source = stage(tmp_path / "old", b"PMTiles\x03" + bytes(200))
    old = archive_info(source)["archive"]["sha256"]
    candidate = stage(tmp_path / "new", b"PMTiles\x03" + bytes([1]) * 200)
    new = archive_info(candidate)["archive"]["sha256"]
    change(cache, source, "base", "install", None, old)
    change(cache, candidate, "base", "update", old, new)
    inventory = MODULE["package_inventory"]

    def base():
        return next(
            row for row in inventory(cache)["packages"] if row["kind"] == "base"
        )

    assert base()["previous"]["data_version"] == old
    assert base()["desired_version"] == new
    change(cache, candidate, "base", "rollback", new, old)
    assert base()["data_version"] == old
    assert base()["previous"]["data_version"] == new
    partial = MODULE["download_directory"](cache, "base", new)
    partial.mkdir(parents=True)
    (partial / "finland.pmtiles").write_bytes(b"partial")
    assert base()["downloads"] == [{"data_version": new, "archive_bytes": 7}]
    change(cache, candidate, "base", "discard_download", old, new)
    assert not partial.exists()
    change(cache, candidate, "base", "discard_previous", old, new)
    assert base()["previous"]["state"] == "missing"
    import shutil

    shutil.rmtree(cache)
    MODULE["recover_package_changes"](cache)
    assert base()["restore_required"]
    assert base()["desired_version"] == old


def test_recovery_retains_old_generation_after_publication(tmp_path):
    cache = tmp_path / "map_cache"
    cache.mkdir()
    old = stage(cache / ".rollback-base", b"PMTiles\x03" + bytes(200))
    version = archive_info(old)["archive"]["sha256"]
    stage(cache / "planner-finland", b"PMTiles\x03" + bytes([1]) * 200)
    MODULE["recover_package_changes"](cache)
    assert archive_info(cache / ".previous-base")["archive"]["sha256"] == version
    assert not old.exists()


def test_recovery_quarantines_corrupt_published_candidate(tmp_path):
    cache = tmp_path / "map_cache"
    cache.mkdir()
    old = stage(cache / ".rollback-base", b"PMTiles\x03" + bytes(200))
    old_version = archive_info(old)["archive"]["sha256"]
    active = stage(cache / "planner-finland", b"PMTiles\x03" + bytes([1]) * 200)
    (active / "finland.pmtiles").write_bytes(b"PMTiles\x03" + bytes([2]) * 200)
    MODULE["recover_package_changes"](cache)
    assert archive_info(active)["archive"]["sha256"] == old_version
    assert (cache / ".failed-base").is_dir()


def test_acceptance_restart_preserves_all_packages_and_restores_only_on_approval(
    tmp_path, monkeypatch
):
    """Synthetic storage regression: not a real Supervisor backup or CI result."""
    import shutil
    from unittest.mock import Mock

    data = tmp_path / "data"
    cache = data / "map_cache"
    source = stage(tmp_path / "import", b"PMTiles\x03" + bytes(200))
    base = archive_info(source)
    base["source"] = {"sha256": "a" * 64, "bytes": 1234}
    (source / "map.json").write_text(json.dumps(base))
    stage_digiroad(source, b"PMTiles\x03" + bytes([1]) * 200)
    digiroad = archive_info(source, "digiroad")
    overview = stage_overview(
        tmp_path / "overview",
        base["archive"]["sha256"],
        digiroad["archive"]["sha256"],
    )
    for file in overview.iterdir():
        shutil.copyfile(file, source / file.name)
    for kind in ("sea", "relief", "terrain"):
        manifest_name, archive_name = MODULE["PACKAGE_FILES"][kind]
        payload = b"PMTiles\x03" + bytes([2]) * 200
        (source / archive_name).write_bytes(payload)
        (source / manifest_name).write_text(
            json.dumps(
                {
                    "region": "Finland",
                    "format": "pmtiles",
                    "schema": 1,
                    "snapshot": 2019,
                    "vertical_datum": "N2000",
                    "interval_m": 5,
                    "retrieved": "2026-12-29",
                    "license": "ODbL" if kind == "sea" else "CC BY 4.0",
                    "archive": {
                        "bytes": len(payload),
                        "sha256": hashlib.sha256(payload).hexdigest(),
                    },
                }
            )
        )

    stage_hillshade(source)
    initialize = MODULE["initialize_packages"]
    network = Mock(side_effect=AssertionError("Unexpected provider connection"))
    monkeypatch.setitem(initialize.__globals__, "build_opener", network)
    initialize(cache, source)
    evidence = MODULE["acceptance_evidence"]
    before = evidence(cache, "finland")
    assert all(row["state"] == "installed" for row in before["packages"])
    assert before["packages"][2]["condition_available"]
    assert all(
        row["data_version"] == row["desired_version"] for row in before["packages"]
    )

    # An idle startup must not call even the local staged importer. This also
    # covers a stale/corrupt share while the installed archives remain valid.
    acquire = Mock(side_effect=AssertionError("Unexpected package acquisition"))
    with monkeypatch.context() as patch:
        patch.setitem(initialize.__globals__, "install_once", acquire)
        (source / "digiroad.pmtiles").write_bytes(b"corrupt")
        initialize(cache, source)
        after = evidence(cache, "finland")
        assert after["files"] == before["files"]
        assert after["packages"] == before["packages"]
        acquire.assert_not_called()

    # Simulate restore of only the small settings/markers, with cache excluded.
    restored = tmp_path / "restored"
    shutil.copytree(data, restored, ignore=shutil.ignore_patterns("map_cache"))
    restored_cache = restored / "map_cache"
    initialize(restored_cache, source)
    assert not restored_cache.exists()
    missing = evidence(restored_cache, "finland")
    assert all(
        row["state"] == "missing" and row["restore_required"]
        for row in missing["packages"]
    )
    MODULE["change_package"](
        restored_cache, source, "base", "install", None, base["archive"]["sha256"]
    )
    rows = {row["kind"]: row for row in evidence(restored_cache, "finland")["packages"]}
    assert rows["base"]["state"] == "installed"
    assert not rows["base"]["restore_required"]
    assert rows["digiroad"]["restore_required"]
    network.assert_not_called()


def test_acceptance_missing_optional_stale_share_and_invalid_metadata(tmp_path):
    source = stage(tmp_path / "import", b"PMTiles\x03" + bytes(200))
    cache = tmp_path / "map_cache"
    initialize = MODULE["initialize_packages"]
    initialize(cache, source)
    before = MODULE["acceptance_evidence"](cache, "finland")
    stage_digiroad(source, b"PMTiles\x03" + bytes([1]) * 200)
    # A missing optional package is not silently acquired on software restart,
    # even with a staged local archive. An invalid optional path is isolated.
    (cache / "planner-terrain").symlink_to(tmp_path / "absent")
    initialize(cache, source)
    rows = {row["kind"]: row for row in MODULE["package_inventory"](cache)["packages"]}
    assert rows["base"]["state"] == "installed"
    assert rows["digiroad"]["state"] == "missing"
    assert rows["terrain"]["state"] == "invalid"
    assert (
        MODULE["evidence_file"](cache / "planner-finland", "finland.pmtiles")
        == (before["files"]["planner-finland/finland.pmtiles"])
    )
    with pytest.raises(OSError):
        MODULE["acceptance_evidence"](cache, "finland")


def test_acceptance_evidence_rejects_arbitrary_graph_paths(tmp_path):
    with pytest.raises(ValueError, match="Invalid graph selection"):
        MODULE["acceptance_evidence"](tmp_path, "../private")


def test_acceptance_independent_digiroad_update_low_space_and_rollback(
    tmp_path, monkeypatch
):
    from types import SimpleNamespace

    source = stage(tmp_path / "import", b"PMTiles\x03" + bytes(200))
    base = archive_info(source)
    base["source"] = {"sha256": "a" * 64, "bytes": 1234}
    (source / "map.json").write_text(json.dumps(base))
    stage_digiroad(source, b"PMTiles\x03" + bytes([1]) * 200)
    cache = tmp_path / "map_cache"
    initialize = MODULE["initialize_packages"]
    initialize(cache, source)
    evidence = MODULE["acceptance_evidence"]
    baseline = evidence(cache, "finland")["files"]
    old_sha = archive_info(cache / "planner-digiroad", "digiroad")["archive"]["sha256"]
    candidate = stage_digiroad(
        tmp_path / "candidate", b"PMTiles\x03" + bytes([2]) * 200
    )
    new_sha = archive_info(candidate, "digiroad")["archive"]["sha256"]
    change = MODULE["change_package"]

    with monkeypatch.context() as patch:
        patch.setattr(MODULE["shutil"], "disk_usage", lambda _: SimpleNamespace(free=1))
        with pytest.raises(ValueError, match="Candidate not ready"):
            change(cache, candidate, "digiroad", "update", old_sha, new_sha)
    assert evidence(cache, "finland")["files"] == baseline
    change(cache, candidate, "digiroad", "update", old_sha, new_sha)
    after = evidence(cache, "finland")["files"]

    def unrelated(files):
        return {
            name: info
            for name, info in files.items()
            if not name.startswith(("planner-digiroad/", ".previous-digiroad/"))
        }

    assert unrelated(after) == unrelated(baseline)
    assert after["planner-digiroad/digiroad.pmtiles"]["sha256"] == new_sha
    assert after[".previous-digiroad/digiroad.pmtiles"]["sha256"] == old_sha
    change(cache, source, "digiroad", "rollback", new_sha, old_sha)
    rolled_back = evidence(cache, "finland")["files"]
    assert unrelated(rolled_back) == unrelated(baseline)
    assert rolled_back["planner-digiroad/digiroad.pmtiles"]["sha256"] == old_sha


def test_restart_does_not_replace_backed_up_selection(tmp_path):
    cache = tmp_path / "map_cache"
    cache.mkdir()
    stage(cache / "planner-finland", b"PMTiles\x03" + bytes(200))
    MODULE["write_selection"](cache, "base", "b" * 64)
    MODULE["initialize_packages"](cache, tmp_path / "import")
    entry = MODULE["package_inventory"](cache)["packages"][0]
    assert entry["desired_version"] == "b" * 64
    assert entry["restore_required"]
    MODULE["write_selection"](cache, "base", None)
    MODULE["initialize_packages"](cache, tmp_path / "import")
    entry = MODULE["package_inventory"](cache)["packages"][0]
    assert entry["desired_version"] is None
    assert entry["removed_selection_mismatch"]


def test_corrupt_optional_journal_isolated_and_quarantine_guarded(tmp_path, capsys):
    cache = tmp_path / "map_cache"
    cache.mkdir()
    stage(cache / "planner-finland", b"PMTiles\x03" + bytes(200))
    journal = cache / ".rollback-sea"
    journal.mkdir()
    (journal / "sea.json").write_text("invalid")
    MODULE["initialize_packages"](cache, tmp_path / "import")
    assert "sea recovery requires inspection" in capsys.readouterr().out
    rows = {r["kind"]: r for r in MODULE["package_inventory"](cache)["packages"]}
    assert rows["base"]["state"] == "installed"
    assert rows["sea"]["state"] == "invalid"
    token = rows["sea"]["damage_token"]
    (journal / "sea.json").write_text("changed")
    change = MODULE["change_package"]
    with pytest.raises(ValueError, match="changed since approval"):
        change(cache, tmp_path, "sea", "quarantine", token, None)
    rows = {r["kind"]: r for r in MODULE["package_inventory"](cache)["packages"]}
    change(cache, tmp_path, "sea", "quarantine", rows["sea"]["damage_token"], None)
    assert not journal.exists()
    assert list(cache.glob(".quarantine-sea-*/.rollback-sea/sea.json"))
    assert MODULE["package_inventory"](cache)["packages"][0]["state"] == "installed"


def test_quarantine_damaged_active_retains_previous_for_restore(tmp_path):
    cache = tmp_path / "map_cache"
    change = MODULE["change_package"]
    old = stage(tmp_path / "old", b"PMTiles\x03" + bytes(200))
    new = stage(tmp_path / "new", b"PMTiles\x03" + bytes([1]) * 200)
    old_sha = archive_info(old)["archive"]["sha256"]
    new_sha = archive_info(new)["archive"]["sha256"]
    change(cache, old, "base", "install", None, old_sha)
    change(cache, new, "base", "update", old_sha, new_sha)
    (cache / "planner-finland" / "map.json").write_text("invalid")
    entry = MODULE["package_inventory"](cache)["packages"][0]
    change(cache, new, "base", "quarantine", entry["damage_token"], None)
    assert list(cache.glob(".quarantine-base-*/planner-finland/map.json"))
    change(cache, new, "base", "rollback", None, old_sha)
    assert archive_info(cache / "planner-finland")["archive"]["sha256"] == old_sha


def test_operation_returns_sanitized_checksum_failure(tmp_path, monkeypatch, capsys):
    source = stage(tmp_path / "source", b"PMTiles\x03" + bytes(200))
    version = archive_info(source)["archive"]["sha256"]
    (source / "finland.pmtiles").write_bytes(b"PMTiles\x03" + bytes([1]) * 200)
    cache = tmp_path / "map_cache"
    globals_ = MODULE["run_package_operation"].__globals__
    operation = {"state": "running"}
    monkeypatch.setitem(globals_, "CACHE", cache / "planner-finland")
    monkeypatch.setitem(globals_, "IMPORT", source)
    monkeypatch.setitem(globals_, "OPERATION", operation)
    MODULE["run_package_operation"](
        {
            "kind": "base",
            "action": "install",
            "expected_current": None,
            "expected_candidate": version,
        }
    )
    assert operation == {"state": "failed", "failure_code": "checksum"}
    assert str(tmp_path) not in capsys.readouterr().out


def signed_release(manifest, order, **changes):
    return {
        "id": "finland.base",
        "release": order,
        "schema": 5,
        "capabilities": ["map-catalog-v2"],
        "minimum_trackatlas": None,
        "minimum_valhalla": None,
        "path": f"/releases/base-{order}.pmtiles",
        "manifest": manifest,
        "source_date": "2026-12-29",
        "license": "ODbL",
        "attribution": "OpenStreetMap contributors",
    } | changes


def test_signed_catalog_refresh_rejects_tampering_expiry_and_replay(tmp_path):
    import base64
    from io import BytesIO

    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    public = key.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    source = stage(tmp_path / "source", b"PMTiles\x03" + bytes(200))
    release = signed_release(archive_info(source), 1)
    payload = {
        "catalog_version": 2,
        "sequence": 2,
        "expires_at": "2099-01-01T00:00:00Z",
        "packages": [release],
    }
    requests = []

    def envelope(data, *, tamper=False):
        exact = json.dumps(data).encode()
        signature = key.sign(exact, ec.ECDSA(hashes.SHA256()))
        return json.dumps(
            {
                "payload": base64.b64encode(exact + (b" " if tamper else b"")).decode(),
                "signature": base64.b64encode(signature).decode(),
            }
        ).encode()

    class Response(BytesIO):
        status = 200
        headers = {}

    class Transport:
        def __init__(self, raw):
            self.raw = raw

        def open(self, request, timeout):
            requests.append(request.full_url)
            assert not request.has_header("Authorization")
            return Response(self.raw)

    catalog = MODULE["SignedCatalog"]("https://maps.example.org", public, tmp_path)
    catalog.refresh(opener=Transport(envelope(payload)))
    assert catalog.snapshot() == ("ready", payload)
    catalog.refresh(opener=Transport(envelope(payload, tamper=True)))
    assert catalog.snapshot() == ("invalid", None)
    catalog.refresh(
        opener=Transport(envelope(payload | {"expires_at": "2000-01-01T00:00:00Z"}))
    )
    assert catalog.snapshot() == ("expired", None)
    restarted = MODULE["SignedCatalog"]("https://maps.example.org", public, tmp_path)
    restarted.refresh(opener=Transport(envelope(payload | {"sequence": 1})))
    assert restarted.snapshot() == ("invalid", None)
    restarted.refresh(opener=Transport(envelope(payload)))
    assert restarted.snapshot() == ("ready", payload)
    assert requests == ["https://maps.example.org/catalog.json"] * 5


def test_signed_release_selection_counts_only_compatible_newer_installed_packages(
    tmp_path,
):
    cache = tmp_path / "cache"
    cache.mkdir()
    old = stage(tmp_path / "old", b"PMTiles\x03" + bytes(200))
    new = stage(tmp_path / "new", b"PMTiles\x03" + bytes([1]) * 200)
    future = stage(tmp_path / "future", b"PMTiles\x03" + bytes([2]) * 200)
    assert install_once(old, cache / "planner-finland")
    old_release = signed_release(archive_info(old), 1)
    new_release = signed_release(archive_info(new), 2)
    future_release = signed_release(
        archive_info(future), 3, minimum_trackatlas="2.0.0", minimum_valhalla="2.0.0"
    )
    unknown = signed_release(archive_info(future), 4, id="finland.unknown")
    catalog = {"packages": [future_release, old_release, new_release, unknown]}
    inventory = MODULE["package_inventory"](cache)
    inventory["free_bytes"] = 10**10
    selected = MODULE["select_signed_releases"](
        cache, inventory, catalog, "1.0.0", "1.6.1"
    )
    assert selected == {"base": new_release}
    assert inventory["update_count"] == 1
    assert inventory["packages"][0]["update_state"] == "available"
    # Unknown installed order must never be treated as an older release.
    inventory = MODULE["package_inventory"](cache)
    inventory["free_bytes"] = 10**10
    selected = MODULE["select_signed_releases"](
        cache, inventory, {"packages": [new_release]}, "1.0.0", "1.6.1"
    )
    assert selected == {}
    assert inventory["update_count"] == 0
    assert inventory["packages"][0]["update_state"] == "unknown_order"
    # Development versions cannot satisfy a numeric minimum.
    inventory = MODULE["package_inventory"](cache)
    inventory["free_bytes"] = 10**10
    selected = MODULE["select_signed_releases"](
        cache,
        inventory,
        {"packages": [old_release, future_release]},
        "b7833e7",
        "1.6.1",
    )
    assert selected == {}
    assert inventory["update_count"] == 0
    assert inventory["packages"][0]["update_state"] == "blocked"


def test_verified_local_update_deduplicates_and_rechecks_catalog_before_publication(
    tmp_path, monkeypatch
):
    cache = tmp_path / "cache"
    cache.mkdir()
    old = stage(tmp_path / "old", b"PMTiles\x03" + bytes(200))
    new = stage(tmp_path / "new", b"PMTiles\x03" + bytes([1]) * 200)
    assert install_once(old, cache / "planner-finland")
    old_release = signed_release(archive_info(old), 1)
    new_release = signed_release(archive_info(new), 2)
    catalog = {"packages": [old_release, new_release]}
    update = MODULE["run_verified_local_update"]
    globals_ = update.__globals__
    monkeypatch.setitem(globals_, "CACHE", cache / "planner-finland")
    monkeypatch.setitem(globals_, "IMPORT", new)

    class Catalog:
        status = "ready"

        def snapshot(self):
            return self.status, catalog if self.status == "ready" else None

    trusted = Catalog()
    monkeypatch.setitem(globals_, "SIGNED_CATALOG", trusted)
    inventory = MODULE["package_inventory"](cache, new)
    inventory["free_bytes"] = 10**10
    selected = MODULE["select_signed_releases"](cache, inventory, catalog, None, None)
    assert selected == {"base": new_release}
    assert inventory["update_count"] == 1
    assert inventory["packages"][0]["staged"]["confirmed_update"]
    command = {
        "kind": "base",
        "action": "verified_local_update",
        "expected_current": old_release["manifest"]["archive"]["sha256"],
        "expected_candidate": new_release["manifest"]["archive"]["sha256"],
    }
    original = globals_["install_once"]

    def expire_during_copy(*args, **kwargs):
        result = original(*args, **kwargs)
        trusted.status = "expired"
        return result

    monkeypatch.setitem(globals_, "install_once", expire_during_copy)
    with pytest.raises(ValueError, match="before publication"):
        update(command, True, None)
    assert (
        archive_info(cache / "planner-finland")["archive"]["sha256"]
        == command["expected_current"]
    )
    trusted.status = "ready"
    monkeypatch.setitem(globals_, "install_once", original)
    update(command, True, None)
    assert (
        archive_info(cache / "planner-finland")["archive"]["sha256"]
        == command["expected_candidate"]
    )


def test_relief_distribution_pilot_installs_signed_release(tmp_path, monkeypatch):
    import subprocess
    from io import BytesIO

    source = tmp_path / "source"
    source.mkdir()
    payload = b"PMTiles\x03" + bytes(200)
    (source / "relief.pmtiles").write_bytes(payload)
    manifest = {
        "region": "Finland",
        "format": "pmtiles",
        "schema": 1,
        "snapshot": 2019,
        "vertical_datum": "N2000",
        "grid_m": 250,
        "retrieved": "2026-12-29",
        "license": "CC BY 4.0",
        "archive": {
            "bytes": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
        },
    }
    (source / "relief.json").write_text(json.dumps(manifest))
    key = tmp_path / "pilot.pem"
    subprocess.run(
        [
            "openssl",
            "ecparam",
            "-name",
            "prime256v1",
            "-genkey",
            "-noout",
            "-out",
            str(key),
        ],
        check=True,
    )
    prepare = run_path(
        str(Path(__file__).parents[1] / "scripts/prepare_relief_distribution_pilot.py")
    )["prepare"]
    published = tmp_path / "published"
    public = prepare(source, published, key, 1, "2099-01-01T00:00:00Z")
    assert {path.name for path in published.iterdir()} == {"catalog.json", "releases"}

    cache = tmp_path / "cache"
    cache.mkdir()
    requests = []

    class Response(BytesIO):
        status = 200

        def __init__(self, data):
            super().__init__(data)
            self.headers = {"Content-Length": str(len(data))}

    class Transport:
        def open(self, request, timeout):
            requests.append(request.full_url)
            assert request.full_url.startswith("https://maps.example.org/")
            assert not request.has_header("Authorization")
            relative = request.full_url.removeprefix("https://maps.example.org/")
            return Response((published / relative).read_bytes())

    origin = "https://maps.example.org"
    catalog = MODULE["SignedCatalog"](
        origin, MODULE["catalog_public_key"](public), cache
    )
    catalog.refresh(opener=Transport())
    state, verified = catalog.snapshot()
    assert state == "ready"
    assert len(verified["packages"]) == 1
    entry = verified["packages"][0]
    run = MODULE["run_catalog_download"]
    globals_ = run.__globals__
    monkeypatch.setitem(globals_, "CACHE", cache / "planner-finland")
    monkeypatch.setitem(globals_, "IMPORT", tmp_path / "empty-import")
    monkeypatch.setitem(globals_, "SIGNED_CATALOG", catalog)
    monkeypatch.setitem(globals_, "OPERATION", {})
    original = globals_["download_archive"]

    def transfer(*args):
        return original(*args, opener=Transport())

    monkeypatch.setitem(globals_, "download_archive", transfer)
    inventory = MODULE["package_inventory"](cache)
    entries, _ = MODULE["current_catalog"](inventory, True, None)
    assert set(entries) == {"relief"}
    assert requests == [origin + "/catalog.json"]
    run(
        {
            "kind": "relief",
            "expected_current": None,
            "expected_candidate": manifest["archive"]["sha256"],
        },
        True,
    )
    assert requests == [origin + "/catalog.json", origin + entry["path"]]
    installed = cache / "planner-relief"
    assert (installed / "relief.pmtiles").read_bytes() == payload
    assert archive_info(installed, "relief")["distribution"]["license"] == "CC BY 4.0"
    assert len(list(cache.glob("planner-*"))) == 1
    assert not list((cache / ".catalog-downloads").iterdir())

    # A modified archive cannot be prepared or signed for distribution.
    (source / "relief.pmtiles").write_bytes(b"PMTiles\x03" + bytes([1]) * 200)
    with pytest.raises(ValueError, match="checksum"):
        prepare(source, tmp_path / "bad", key, 2, "2099-01-01T00:00:00Z")
    assert not (tmp_path / "bad").exists()


def stage_hillshade(source, *, tile_type=2, revision=0, **changes):
    source.mkdir(exist_ok=True)
    payload = bytearray(b"PMTiles\x03" + bytes(200))
    payload[99:102] = bytes((tile_type, 8, 11))
    payload[-1] = revision
    manifest = {
        "schema": 1,
        "status": "finland-preview",
        "source": "Maanmittauslaitos Rinnevarjoste",
        "license": "https://creativecommons.org/licenses/by/4.0/",
        "changes": "mosaicked, cropped, reprojected and resampled",
        "format": "pmtiles",
        "resolution_m": 32,
        "delivered": "2027-01-01",
        "bounds": [19.0, 59.4, 31.7, 70.2],
        "tile_size": 256,
        "min_zoom": 8,
        "max_zoom": 11,
        "archive": {
            "bytes": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
        },
        **changes,
    }
    (source / "hillshade.json").write_text(json.dumps(manifest))
    (source / "hillshade.pmtiles").write_bytes(payload)
    return manifest


def test_hillshade_install_and_catalog_compatibility(tmp_path):
    source = tmp_path / "import"
    manifest = stage_hillshade(source)
    root = tmp_path / "cache"
    cache = root / "planner-hillshade"
    assert install_once(source, cache, "hillshade")
    assert archive_info(cache, "hillshade") == manifest
    row = next(
        row
        for row in MODULE["package_inventory"](root)["packages"]
        if row["kind"] == "hillshade"
    )
    assert row["state"] == "installed"
    assert row["dependencies"] == []
    assert row["provenance"]["delivered"] == "2027-01-01"
    release = {
        "schema": 1,
        "capabilities": ["map-catalog-v2"],
        "minimum_trackatlas": None,
        "minimum_valhalla": None,
        "manifest": manifest,
    }
    assert not MODULE["compatible_release"](release, "hillshade", None, None)
    release["capabilities"].append("hillshade-png-v1")
    assert MODULE["compatible_release"](release, "hillshade", None, None)


@pytest.mark.parametrize(
    "changes",
    [
        {"status": "regional-preview"},
        {"resolution_m": 8},
        {"delivered": "2027-02-30"},
        {"tile_type": 1},
        {"max_zoom": 13},
        {"bounds": [24, 60, 25, 61]},
    ],
)
def test_hillshade_rejects_wrong_pilot_or_raster(tmp_path, changes):
    source = tmp_path / "import"
    stage_hillshade(source, **changes)
    cache = tmp_path / "cache"
    with pytest.raises(ValueError):
        install_once(source, cache, "hillshade")
    assert not cache.exists()


def test_hillshade_update_range_restore_and_removal(tmp_path, monkeypatch):
    from io import BytesIO
    from unittest.mock import Mock

    root = tmp_path / "cache"
    source = tmp_path / "import"
    old = stage_hillshade(source)["archive"]["sha256"]
    change = MODULE["change_package"]
    change(root, source, "hillshade", "install", None, old)
    new = stage_hillshade(source, revision=1)["archive"]["sha256"]
    change(root, source, "hillshade", "update", old, new)
    cache = root / "planner-hillshade"
    handler_type = MODULE["Handler"]
    monkeypatch.setitem(handler_type._get.__globals__, "HILLSHADE_CACHE", cache)
    handler = handler_type.__new__(handler_type)
    handler.path = "/hillshade-status"
    handler.headers = {}
    handler.send_response = Mock()
    handler.send_header = Mock()
    handler.send_error = Mock()
    handler.end_headers = Mock()
    handler.wfile = BytesIO()
    handler.do_GET()
    assert json.loads(handler.wfile.getvalue())["delivered"] == "2027-01-01"
    handler.path = "/hillshade.pmtiles"
    handler.headers = {"Range": "bytes=0-7", "If-Match": f'"{old}"'}
    handler.do_GET()
    handler.send_error.assert_called_once_with(412)
    handler.wfile = BytesIO()
    handler.headers["If-Match"] = f'"{new}"'
    handler.do_GET()
    handler.send_response.assert_called_with(206)
    assert handler.wfile.getvalue() == b"PMTiles\x03"
    change(root, source, "hillshade", "rollback", new, old)
    assert archive_info(cache, "hillshade")["archive"]["sha256"] == old
    change(root, source, "hillshade", "remove", old, None)
    assert not cache.exists()


def test_direct_source_commands_are_separate_from_signed_catalog():
    parse = MODULE["parse_command"]
    command = {
        "kind": "pavement-roads",
        "action": "source_refresh",
        "expected_current": None,
        "expected_candidate": None,
        "source_year": 2025,
    }
    assert parse(json.dumps(command).encode()) == command
    for invalid in (
        command | {"kind": "base"},
        command | {"action": "download"},
        command | {"source_year": "../2025"},
        command | {"source_year": True},
        command | {"expected_candidate": "a" * 64},
        command | {"url": "https://example.test/"},
    ):
        with pytest.raises(ValueError):
            parse(json.dumps(invalid).encode())


def test_pavement_data_is_pinned_to_verified_local_generation(tmp_path, monkeypatch):
    from io import BytesIO
    from unittest.mock import Mock

    handler_type = MODULE["Handler"]
    globals_ = handler_type._get.__globals__
    source = globals_["pavement_source"]
    monkeypatch.setitem(globals_, "CACHE", tmp_path / "planner-finland")
    collection = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "id": "paallystystyot_tiet_edellinen_vuosi.1",
                "properties": {"fid": 1, "tienumero": 54},
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[24, 60], [24.01, 60.01]],
                },
            }
        ],
    }
    metadata = {
        "schema": 1,
        "kind": "roads",
        "year": 2026,
        "layer": "hanketiedot:paallystystyot_tiet_edellinen_vuosi",
        "title": "Synthetic 2026",
        "source": "Väylävirasto",
        "endpoint": source.ENDPOINT,
        "license": source.LICENSE,
        "retrieved_utc": "2027-01-01T00:00:00Z",
        "feature_count": 1,
        "sha256": hashlib.sha256(source.encode(collection)).hexdigest(),
    }
    payload = source.encode(collection | {"pavement": metadata})
    source.atomic_write(tmp_path / "pavement/roads/2026.geojson", payload)
    handler = handler_type.__new__(handler_type)
    handler.headers = {}
    handler.send_response = Mock()
    handler.send_header = Mock()
    handler.end_headers = Mock()
    handler.send_error = Mock()
    handler.wfile = BytesIO()
    handler.path = "/pavement-status"
    handler.do_GET()
    status = json.loads(handler.wfile.getvalue())
    version = status["families"][0]["active"]["data_version"]
    assert version == hashlib.sha256(payload).hexdigest()
    assert status["families"][1]["active"] is None
    handler.path = "/pavement-roads"
    handler.do_GET()
    handler.send_error.assert_called_once_with(412)
    handler.headers = {"If-Match": f'"{version}"'}
    handler.wfile = BytesIO()
    handler.do_GET()
    assert handler.wfile.getvalue() == payload
    handler.path = "/pavement-cycling"
    handler.do_GET()
    handler.send_error.assert_called_with(404)


def test_schema_two_overview_accepts_only_fixed_reference_members(tmp_path):
    import zipfile

    path = tmp_path / "overview.zip"
    members = {
        "barriers.geojson": b"{}",
        "condition-empty.mvt": b"",
        "condition-ref-054.json": b"[]",
    }
    with zipfile.ZipFile(path, "w") as archive:
        for name, value in members.items():
            archive.writestr(name, value)
    with pytest.raises(ValueError, match="member"):
        MODULE["validate_overview"](path, 1)
    MODULE["validate_overview"](path, 2)
    with zipfile.ZipFile(path, "a") as archive:
        archive.writestr("condition-ref-999.json", b"[]")
    with pytest.raises(ValueError, match="member"):
        MODULE["validate_overview"](path, 2)


def test_condition_estimate_payload_recalculates_on_source_version_and_date(
    tmp_path, monkeypatch
):
    import zipfile
    from datetime import date

    handler = MODULE["Handler"]
    source = handler._get.__globals__["pavement_source"]
    module = handler._get.__globals__["condition_estimate"]
    calculate = MODULE["estimated_condition_payload"]
    calculate.cache_clear()
    reference = {
        "road": 54,
        "aosa": 1,
        "aet": 100,
        "losa": 1,
        "let": 200,
        "lane": 11,
        "condition": 2,
        "osm_id": "w123",
        "observed": "",
        "coordinates": [[24.5, 60.8], [24.501, 60.8]],
    }
    works = {
        "pavement": {"kind": "roads", "year": 2026},
        "features": [
            {
                "geometry": {
                    "type": "LineString",
                    "coordinates": reference["coordinates"],
                },
                "properties": {
                    "tienumero": 54,
                    "ajorata": 0,
                    "aosa": 1,
                    "aet": 0,
                    "losa": 1,
                    "let": 300,
                    "kaista": lane,
                    "paallystys_valmis_date": "2026-09-10Z",
                },
            }
            for lane in sorted(module.MAIN_LANES)
        ],
    }
    body = json.dumps(works).encode()
    versions = (("roads", 2026, hashlib.sha256(body).hexdigest()),)
    monkeypatch.setattr(source, "read_snapshot", lambda *_: body)
    path = tmp_path / "overview.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(module.reference_member(54), json.dumps([reference]))
    try:
        assert not json.loads(
            calculate(path, "overview", tmp_path, versions, date(2026, 9, 10))
        )["features"]
        estimate = json.loads(
            calculate(path, "overview", tmp_path, versions, date(2026, 9, 11))
        )
        assert estimate["features"][0]["properties"]["condition"] == 2
        assert estimate["features"][0]["properties"]["estimated_condition"] == 4
        # Removing the input generation must not return the cached estimate.
        assert not json.loads(
            calculate(path, "overview", tmp_path, (), date(2026, 9, 11))
        )["features"]
        with pytest.raises(ValueError, match="generation"):
            calculate(
                path,
                "overview",
                tmp_path,
                (("roads", 2026, "a" * 64),),
                date(2026, 9, 11),
            )
    finally:
        calculate.cache_clear()


@pytest.mark.parametrize(
    ("schema", "pin_matches", "has_gravel", "generation_changes", "status"),
    [
        (1, True, True, False, 404),
        (2, False, True, False, 412),
        (2, True, False, False, 404),
        (2, True, True, True, 412),
        (2, True, True, False, 200),
    ],
)
def test_condition_estimate_endpoint_requires_compatible_current_evidence(
    monkeypatch, tmp_path, schema, pin_matches, has_gravel, generation_changes, status
):
    from io import BytesIO
    from unittest.mock import Mock

    handler_type = MODULE["Handler"]
    globals_ = handler_type._condition_estimate.__globals__
    digiroad = {"schema": schema, "archive": {"sha256": "d" * 64}}
    overview = {
        "schema": schema,
        "archive": {"sha256": "a" * 64},
        "digiroad_sha256": "d" * 64,
    }
    monkeypatch.setitem(globals_, "CACHE", tmp_path / "base")
    monkeypatch.setitem(globals_, "recovery_pending", lambda *_: False)
    monkeypatch.setitem(
        globals_,
        "archive_info",
        lambda _, kind="base": {"base": {}, "digiroad": digiroad, "overview": overview}[
            kind
        ],
    )
    monkeypatch.setitem(globals_, "check_base", lambda *_: None)
    monkeypatch.setitem(globals_, "check_osm_source", lambda *_: None)
    generations = (("roads", 2026, "r" * 64),)
    if has_gravel:
        generations += (("gravel", 2026, "g" * 64),)
    read_generations = Mock(
        side_effect=[generations, () if generation_changes else generations]
    )
    monkeypatch.setitem(globals_, "condition_generations", read_generations)
    body = b'{"type":"FeatureCollection","features":[]}'
    calculate = Mock(return_value=body)
    monkeypatch.setitem(globals_, "estimated_condition_payload", calculate)
    handler = handler_type.__new__(handler_type)
    handler.headers = {"If-Match": '"' + ("a" if pin_matches else "b") * 64 + '"'}
    handler.send_response = Mock()
    handler.send_error = Mock()
    handler.send_header = Mock()
    handler.end_headers = Mock()
    handler.wfile = BytesIO()
    handler._condition_estimate()
    if status == 200:
        handler.send_response.assert_called_once_with(200)
        handler.send_error.assert_not_called()
        assert handler.wfile.getvalue() == body
    else:
        handler.send_error.assert_called_once_with(status)
        assert not handler.wfile.getvalue()
    if status == 200 or generation_changes:
        calculate.assert_called_once()
    else:
        calculate.assert_not_called()
