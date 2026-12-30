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


@pytest.mark.parametrize(
    "resource",
    [
        "finland.pmtiles",
        "digiroad.pmtiles",
        "barriers-overview",
        "condition-8-145-70.mvt",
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

    user = SimpleNamespace(is_active=True, system_generated=False)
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
        assert result.content_type == "application/octet-stream"
        if is_range:
            assert result.headers["Content-Range"] == "bytes 8-11/208"
            assert requests[0]["Range"] == "bytes=8-11"
        else:
            assert "Range" not in requests[0]
        assert "Authorization" not in requests[0]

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
    cache = tmp_path / kind
    assert install_once(source, cache, kind)
    assert archive_info(cache, kind) == manifest
    (source / archive_name).unlink()
    assert not install_once(source, cache, kind)


def test_condition_retrieval_date_is_optional_and_validated():
    extract = MODULE["condition_retrieved"]
    assert extract({}) is None
    for value in ("invalid", "2026-12-29", None, 123):
        assert extract({"sources": {"condition": {"last_retrieved": value}}}) is None
    value = "2026-12-29T22:01:21.689470+00:00"
    assert extract({"sources": {"condition": {"last_retrieved": value}}}) == value
