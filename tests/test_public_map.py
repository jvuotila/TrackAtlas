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


async def test_proxy_forwards_only_bounded_range_and_no_credentials(
    monkeypatch, socket_enabled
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

    async def upstream(request):
        requests.append(request.headers)
        return web.Response(
            status=206,
            body=b"1234",
            headers={"Content-Range": "bytes 8-11/208"},
        )

    upstream_app = web.Application()
    upstream_app.router.add_get("/finland.pmtiles", upstream)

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
        result = await view.get(request, "finland.pmtiles")
        assert result.status == 206
        assert result.body == b"1234"
        assert result.headers["Content-Range"] == "bytes 8-11/208"
        assert requests[0]["Range"] == "bytes=8-11"
        assert "Authorization" not in requests[0]

        user.is_active = False
        result = await view.get(request, "finland.pmtiles")
        assert result.status == 403
        assert len(requests) == 1
        assert view.requires_auth
