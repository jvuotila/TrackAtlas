"""Loopback-only Finland basemap preview using a verified local public archive."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
import zipfile
import zlib
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import BoundedSemaphore
from typing import Any

CACHE = Path("/data/map_cache/planner-finland")
DIGIROAD_CACHE = CACHE.with_name("planner-digiroad")
OVERVIEW_CACHE = CACHE.with_name("planner-overview")
TERRAIN_CACHE = CACHE.with_name("planner-terrain")
RELIEF_CACHE = CACHE.with_name("planner-relief")
SEA_CACHE = CACHE.with_name("planner-sea")
PACKAGE_FILES = {
    "overview": ("overview.json", "overview.zip"),
    "terrain": ("terrain.json", "contours.pmtiles"),
    "relief": ("relief.json", "relief.pmtiles"),
    "sea": ("sea.json", "sea.pmtiles"),
    "base": ("map.json", "finland.pmtiles"),
    "digiroad": ("digiroad.json", "digiroad.pmtiles"),
}
IMPORT = Path("/share/trackatlas-map-import")
MAX_RANGE = 8 * 1024 * 1024
MAX_MANIFEST = 64 * 1024
RANGE = re.compile(r"bytes=(\d{1,12})-(\d{1,12})")
REQUESTS = BoundedSemaphore(4)


CONDITION_TILE = re.compile(r"condition-([89])-(\d{1,3})-(\d{1,3})\.mvt")


def is_condition_tile(name: str) -> bool:
    match = CONDITION_TILE.fullmatch(name)
    if not match:
        return False
    zoom, x, y = map(int, match.groups())
    return x < (1 << zoom) and y < (1 << zoom)


def validate_overview(path: Path) -> None:
    """Bound ZIP contents; never extract or serve arbitrary member names."""
    if path.stat().st_size > 256 * 1024 * 1024:
        raise ValueError("Overview too large")
    with zipfile.ZipFile(path) as archive:
        members = archive.infolist()
        names = {member.filename for member in members}
        if (
            sum(member.file_size for member in members) > 512 * 1024 * 1024
            or len(members) > 4096
            or len(names) != len(members)
            or not {"barriers.geojson", "condition-empty.mvt"} <= names
        ):
            raise ValueError("Invalid overview inventory")
        for member in members:
            if (
                member.file_size > MAX_RANGE
                or member.compress_type
                not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                or member.flag_bits & 1
                or (
                    member.filename not in {"barriers.geojson", "condition-empty.mvt"}
                    and not is_condition_tile(member.filename)
                )
            ):
                raise ValueError("Invalid overview member")
        try:
            if archive.testzip() is not None:
                raise ValueError("Invalid overview checksum")
        except (zlib.error, EOFError) as error:
            raise ValueError("Invalid overview compression") from error


def read_manifest(path: Path, kind: str = "base") -> dict[str, Any]:
    """Accept only the known Finland map schema and fixed archive identity."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError("Invalid manifest")
        raw = stream.read(MAX_MANIFEST + 1)
    if len(raw) > MAX_MANIFEST:
        raise ValueError("Manifest too large")
    manifest = json.loads(raw)
    if not isinstance(manifest, dict):
        raise ValueError("Invalid manifest")
    archive = manifest["archive"]
    if (
        type(archive["bytes"]) is not int
        or not 127 <= archive["bytes"] <= 20_000_000_000
        or not re.fullmatch(r"[a-f0-9]{64}", archive["sha256"])
    ):
        raise ValueError("Invalid archive identity")
    if kind == "base":
        if (
            manifest["region"] != "finland"
            or manifest["schema"]["version"] != 5
            or archive["filename"] != "map_cache/finland.pmtiles"
        ):
            raise ValueError("Unsupported Finland map manifest")
    elif kind == "digiroad":
        if (
            manifest["region"] != "Finland"
            or manifest["schema"] != 1
            or manifest["format"] != "pmtiles"
            or manifest["status"] != "public-candidate-not-for-production"
            or not re.fullmatch(r"[a-f0-9]{64}", manifest["osm_source"]["sha256"])
        ):
            raise ValueError("Unsupported Digiroad manifest")
    elif kind == "overview":
        if (
            manifest["region"] != "Finland"
            or manifest["schema"] != 1
            or manifest["format"] != "zip"
            or archive["bytes"] > 256 * 1024 * 1024
            or not re.fullmatch(r"[a-f0-9]{64}", manifest["base_sha256"])
            or not re.fullmatch(r"[a-f0-9]{64}", manifest["digiroad_sha256"])
        ):
            raise ValueError("Unsupported overview manifest")
    elif kind in ("terrain", "relief"):
        if (
            manifest["region"] != "Finland"
            or manifest["format"] != "pmtiles"
            or manifest["snapshot"] != 2019
            or manifest["vertical_datum"] != "N2000"
            or manifest["license"] != "CC BY 4.0"
            or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", manifest["retrieved"])
            or (kind == "terrain" and manifest["interval_m"] != 5)
            or (kind == "relief" and manifest["schema"] != 1)
        ):
            raise ValueError("Unsupported KM10 manifest")
    elif kind == "sea":
        if (
            manifest["region"] != "Finland"
            or manifest["format"] != "pmtiles"
            or manifest["schema"] != 1
            or manifest["license"] != "ODbL"
        ):
            raise ValueError("Unsupported sea manifest")
    else:
        raise ValueError("Unknown map package")
    return manifest


def archive_info(cache: Path, kind: str = "base") -> dict[str, Any]:
    """Inspect only the fixed verified package, never an arbitrary path."""
    if cache.is_symlink() or not cache.is_dir():
        raise ValueError("Invalid cache directory")
    manifest_name, archive_name = PACKAGE_FILES[kind]
    manifest = read_manifest(cache / manifest_name, kind)
    path = cache / archive_name
    if path.is_symlink() or not path.is_file():
        raise ValueError("Invalid archive")
    if path.stat().st_size != manifest["archive"]["bytes"]:
        raise ValueError("Archive size mismatch")
    with path.open("rb") as stream:
        if not (
            stream.read(8).startswith(b"PK\x03\x04")
            if kind == "overview"
            else stream.read(8) == b"PMTiles\x03"
        ):
            raise ValueError("Invalid PMTiles header")
    return manifest


def condition_retrieved(manifest: dict[str, Any]) -> str | None:
    """Return a verified ISO retrieval timestamp, not a measurement date."""
    try:
        value = manifest["sources"]["condition"]["last_retrieved"]
        if not isinstance(value, str) or len(value) > 40:
            return None
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is None:
            return None
        return parsed.isoformat()
    except (KeyError, TypeError, ValueError):
        return None


def check_osm_source(manifest: dict[str, Any], base: dict[str, Any]) -> None:
    """Never display matched road data against an unrelated OSM snapshot."""
    expected = base["source"]
    actual = manifest["osm_source"]
    if actual["sha256"] != expected["sha256"] or actual["bytes"] != expected["bytes"]:
        raise ValueError("Digiroad OSM snapshot differs from basemap")


def check_base(manifest: dict[str, Any], base: dict[str, Any], kind: str) -> None:
    if kind == "overview":
        if manifest["base_sha256"] != base["archive"]["sha256"]:
            raise ValueError("Overview differs from basemap")
    else:
        check_osm_source(manifest, base)


def install_once(
    source: Path, cache: Path, kind: str = "base", base: dict[str, Any] | None = None
) -> bool:
    """Copy a manually staged package, verify it, and publish atomically."""
    if kind in ("digiroad", "overview") and base is None:
        raise ValueError("Digiroad requires the installed basemap identity")
    if cache.exists() or cache.is_symlink():
        manifest = archive_info(cache, kind)
        if base is not None:
            check_base(manifest, base, kind)
        return False
    if source.is_symlink():
        raise ValueError("Invalid import directory")
    manifest_name, archive_name = PACKAGE_FILES[kind]
    if not (source / manifest_name).is_file() or not (source / archive_name).is_file():
        return False
    manifest = read_manifest(source / manifest_name, kind)
    if base is not None:
        check_base(manifest, base, kind)
    expected = manifest["archive"]
    cache.parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(cache.parent).free < expected["bytes"] + 256 * 1024 * 1024:
        raise ValueError("Insufficient free space")
    with tempfile.TemporaryDirectory(
        prefix=".planner-import-", dir=cache.parent
    ) as temp:
        staging = Path(temp)
        digest = hashlib.sha256()
        size = 0
        # Reject symlinks, special files and incomplete copies.
        fd = os.open(source / archive_name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with (
            os.fdopen(fd, "rb") as incoming,
            (staging / archive_name).open("xb") as out,
        ):
            if not stat.S_ISREG(os.fstat(incoming.fileno()).st_mode):
                raise ValueError("Expected a regular public archive")
            while chunk := incoming.read(1024 * 1024):
                size += len(chunk)
                if size > expected["bytes"]:
                    raise ValueError("Archive exceeds manifest size")
                digest.update(chunk)
                out.write(chunk)
            out.flush()
            os.fsync(out.fileno())
        if size != expected["bytes"] or digest.hexdigest() != expected["sha256"]:
            raise ValueError("Archive checksum mismatch")
        (staging / manifest_name).write_text(json.dumps(manifest), encoding="utf-8")
        archive_info(staging, kind)
        if kind == "overview":
            validate_overview(staging / archive_name)
        staging.rename(cache)
    return True


def parse_range(value: str, size: int) -> tuple[int, int]:
    """Accept only a bounded, single explicit byte range."""
    match = RANGE.fullmatch(value)
    if not match:
        raise ValueError("Range required")
    start, end = map(int, match.groups())
    if not 0 <= start <= end < size or end - start + 1 > MAX_RANGE:
        raise ValueError("Range outside archive or too large")
    return start, end


class Handler(BaseHTTPRequestHandler):
    """Fixed public paths; no client-supplied file names or external requests."""

    def log_message(self, *_args: Any) -> None:
        """Do not record viewport-related requests."""

    def do_GET(self) -> None:
        if not REQUESTS.acquire(blocking=False):
            self.send_error(503)
            return
        try:
            self._get()
        finally:
            REQUESTS.release()

    def _get(self) -> None:
        name = self.path.removeprefix("/")
        if name in ("overview-status", "barriers-overview") or is_condition_tile(name):
            self._overview(name)
            return
        resources = {
            "/status": (CACHE, "base", True),
            "/finland.pmtiles": (CACHE, "base", False),
            "/digiroad-status": (DIGIROAD_CACHE, "digiroad", True),
            "/digiroad.pmtiles": (DIGIROAD_CACHE, "digiroad", False),
            "/terrain-status": (TERRAIN_CACHE, "terrain", True),
            "/contours.pmtiles": (TERRAIN_CACHE, "terrain", False),
            "/relief-status": (RELIEF_CACHE, "relief", True),
            "/relief.pmtiles": (RELIEF_CACHE, "relief", False),
            "/sea-status": (SEA_CACHE, "sea", True),
            "/sea.pmtiles": (SEA_CACHE, "sea", False),
        }
        if self.path not in resources:
            self.send_error(404)
            return
        cache, kind, is_status = resources[self.path]
        try:
            manifest = archive_info(cache, kind)
            if kind == "digiroad":
                check_osm_source(manifest, archive_info(CACHE))
        except (OSError, ValueError, KeyError, TypeError):
            self.send_error(404)
            return
        if is_status:
            body = json.dumps(
                {
                    "region": "finland",
                    "schema": manifest["schema"]["version"] if kind == "base" else 1,
                    "bytes": manifest["archive"]["bytes"],
                    "sha256": manifest["archive"]["sha256"],
                    **(
                        {"condition_retrieved": condition_retrieved(manifest)}
                        if kind == "digiroad"
                        else {}
                    ),
                }
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
        else:
            size = manifest["archive"]["bytes"]
            try:
                start, end = parse_range(self.headers.get("Range", ""), size)
            except ValueError:
                self.send_error(416)
                return
            with (cache / PACKAGE_FILES[kind][1]).open("rb") as stream:
                stream.seek(start)
                body = stream.read(end - start + 1)
            if len(body) != end - start + 1:
                self.send_error(503)
                return
            self.send_response(206)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Accept-Ranges", "bytes")
        self._write(body)

    def _overview(self, name: str) -> None:
        try:
            manifest = archive_info(OVERVIEW_CACHE, "overview")
            base = archive_info(CACHE)
            check_base(manifest, base, "overview")
            try:
                digiroad = archive_info(DIGIROAD_CACHE, "digiroad")
                check_osm_source(digiroad, base)
                condition = manifest["digiroad_sha256"] == digiroad["archive"]["sha256"]
            except (OSError, ValueError, KeyError, TypeError):
                condition = False
            if name == "overview-status":
                body = json.dumps(
                    {
                        "region": "finland",
                        "schema": 1,
                        "barriers": True,
                        "condition": condition,
                    }
                ).encode()
                content_type = "application/json"
            else:
                if name != "barriers-overview" and not condition:
                    self.send_error(404)
                    return
                member = "barriers.geojson" if name == "barriers-overview" else name
                with zipfile.ZipFile(OVERVIEW_CACHE / "overview.zip") as archive:
                    if member not in archive.namelist() and is_condition_tile(member):
                        member = "condition-empty.mvt"
                    if archive.getinfo(member).file_size > MAX_RANGE:
                        raise ValueError("Overview member too large")
                    body = archive.read(member)
                content_type = "application/octet-stream"
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            zipfile.BadZipFile,
            zlib.error,
            EOFError,
        ):
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self._write(body)

    def _write(self, body: bytes) -> None:
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass


if __name__ == "__main__":
    try:
        if install_once(IMPORT, CACHE):
            print(
                "TrackAtlas Finland basemap installed and checksum verified.",
                flush=True,
            )
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(
            f"TrackAtlas basemap import failed: {type(error).__name__}. "
            "Check staging and free space.",
            flush=True,
        )
    try:
        if install_once(IMPORT, DIGIROAD_CACHE, "digiroad", archive_info(CACHE)):
            print("TrackAtlas Digiroad installed and checksum verified.", flush=True)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"TrackAtlas Digiroad unavailable: {type(error).__name__}.", flush=True)
    try:
        if install_once(IMPORT, OVERVIEW_CACHE, "overview", archive_info(CACHE)):
            print("TrackAtlas overview installed and checksum verified.", flush=True)
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as error:
        print(f"TrackAtlas overview unavailable: {type(error).__name__}.", flush=True)
    for kind, cache in (
        ("terrain", TERRAIN_CACHE),
        ("relief", RELIEF_CACHE),
        ("sea", SEA_CACHE),
    ):
        try:
            if install_once(IMPORT, cache, kind):
                print(f"TrackAtlas {kind} installed and checksum verified.", flush=True)
        except (OSError, ValueError, KeyError, TypeError) as error:
            print(f"TrackAtlas {kind} unavailable: {type(error).__name__}.", flush=True)
    ThreadingHTTPServer(("127.0.0.1", 8003), Handler).serve_forever()
