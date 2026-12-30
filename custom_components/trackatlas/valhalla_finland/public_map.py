"""Loopback-only Finland basemap preview using a verified local public archive."""

import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import BoundedSemaphore
from typing import Any

CACHE = Path("/data/map_cache/planner-finland")
IMPORT = Path("/share/trackatlas-map-import")
MAX_RANGE = 8 * 1024 * 1024
MAX_MANIFEST = 64 * 1024
RANGE = re.compile(r"bytes=(\d{1,12})-(\d{1,12})")
REQUESTS = BoundedSemaphore(4)


def read_manifest(path: Path) -> dict[str, Any]:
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
        manifest["region"] != "finland"
        or manifest["schema"]["version"] != 5
        or archive["filename"] != "map_cache/finland.pmtiles"
        or type(archive["bytes"]) is not int
        or not 127 <= archive["bytes"] <= 20_000_000_000
        or not re.fullmatch(r"[a-f0-9]{64}", archive["sha256"])
    ):
        raise ValueError("Unsupported Finland map manifest")
    return manifest


def archive_info(cache: Path) -> dict[str, Any]:
    """Inspect only the fixed verified package, never an arbitrary path."""
    if cache.is_symlink() or not cache.is_dir():
        raise ValueError("Invalid cache directory")
    manifest = read_manifest(cache / "map.json")
    path = cache / "finland.pmtiles"
    if path.is_symlink() or not path.is_file():
        raise ValueError("Invalid archive")
    if path.stat().st_size != manifest["archive"]["bytes"]:
        raise ValueError("Archive size mismatch")
    with path.open("rb") as stream:
        if stream.read(8) != b"PMTiles\x03":
            raise ValueError("Invalid PMTiles header")
    return manifest


def install_once(source: Path, cache: Path) -> bool:
    """Copy a manually staged package, verify it, and publish atomically."""
    if cache.exists() or cache.is_symlink():
        archive_info(cache)
        return False
    if source.is_symlink():
        raise ValueError("Invalid import directory")
    if (
        not (source / "map.json").is_file()
        or not (source / "finland.pmtiles").is_file()
    ):
        return False
    manifest = read_manifest(source / "map.json")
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
        fd = os.open(
            source / "finland.pmtiles", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        )
        with (
            os.fdopen(fd, "rb") as incoming,
            (staging / "finland.pmtiles").open("xb") as out,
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
        (staging / "map.json").write_text(json.dumps(manifest), encoding="utf-8")
        archive_info(staging)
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
        if self.path not in ("/status", "/finland.pmtiles"):
            self.send_error(404)
            return
        try:
            manifest = archive_info(CACHE)
        except (OSError, ValueError, KeyError, TypeError):
            self.send_error(404)
            return
        if self.path == "/status":
            body = json.dumps(
                {
                    "region": "finland",
                    "schema": manifest["schema"]["version"],
                    "bytes": manifest["archive"]["bytes"],
                    "sha256": manifest["archive"]["sha256"],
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
            with (CACHE / "finland.pmtiles").open("rb") as stream:
                stream.seek(start)
                body = stream.read(end - start + 1)
            if len(body) != end - start + 1:
                self.send_error(503)
                return
            self.send_response(206)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Accept-Ranges", "bytes")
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
    ThreadingHTTPServer(("127.0.0.1", 8003), Handler).serve_forever()
