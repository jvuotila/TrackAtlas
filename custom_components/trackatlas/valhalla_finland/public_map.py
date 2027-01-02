"""Loopback-only Finland basemap preview using a verified local public archive."""

from __future__ import annotations

import base64
import errno
import hashlib
import hmac
import http.client
import importlib.util
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import zipfile
import zlib
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date, datetime, timezone
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import BoundedSemaphore, Condition, Event, Lock, Thread
from typing import Any
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from zoneinfo import ZoneInfo

# Companion and standalone test harness both load the fixed sibling file,
# without importing Home Assistant or relying on the caller's module path.
pavement_spec = importlib.util.spec_from_file_location(
    "pavement_source", Path(__file__).with_name("pavement_source.py")
)
if pavement_spec is None or pavement_spec.loader is None:
    raise RuntimeError("Missing pavement source module")
pavement_source = importlib.util.module_from_spec(pavement_spec)
pavement_spec.loader.exec_module(pavement_source)

condition_spec = importlib.util.spec_from_file_location(
    "condition_estimate", Path(__file__).with_name("condition_estimate.py")
)
if condition_spec is None or condition_spec.loader is None:
    raise RuntimeError("Missing condition estimate module")
condition_estimate = importlib.util.module_from_spec(condition_spec)
condition_spec.loader.exec_module(condition_estimate)

# Stable public identities are independent of software versions and cache paths.
PACKAGE_DIRECTORIES = {
    "base": "planner-finland",
    "digiroad": "planner-digiroad",
    "overview": "planner-overview",
    "sea": "planner-sea",
    "relief": "planner-relief",
    "hillshade": "planner-hillshade",
    "terrain": "planner-terrain",
}

CACHE = Path("/data/map_cache") / PACKAGE_DIRECTORIES["base"]
DIGIROAD_CACHE = CACHE.with_name(PACKAGE_DIRECTORIES["digiroad"])
OVERVIEW_CACHE = CACHE.with_name(PACKAGE_DIRECTORIES["overview"])
TERRAIN_CACHE = CACHE.with_name(PACKAGE_DIRECTORIES["terrain"])
RELIEF_CACHE = CACHE.with_name(PACKAGE_DIRECTORIES["relief"])
HILLSHADE_CACHE = CACHE.with_name(PACKAGE_DIRECTORIES["hillshade"])
SEA_CACHE = CACHE.with_name(PACKAGE_DIRECTORIES["sea"])
PAVEMENT_READ = BoundedSemaphore(1)
ESTIMATE_READ = BoundedSemaphore(1)
PAVEMENT_KINDS = {f"pavement-{kind}": kind for kind in pavement_source.FAMILIES}
PACKAGE_FILES = {
    "overview": ("overview.json", "overview.zip"),
    "terrain": ("terrain.json", "contours.pmtiles"),
    "relief": ("relief.json", "relief.pmtiles"),
    "hillshade": ("hillshade.json", "hillshade.pmtiles"),
    "sea": ("sea.json", "sea.pmtiles"),
    "base": ("map.json", "finland.pmtiles"),
    "digiroad": ("digiroad.json", "digiroad.pmtiles"),
}
IMPORT = Path("/share/trackatlas-map-import")
MAX_RANGE = 8 * 1024 * 1024
MAX_MANIFEST = 64 * 1024
RANGE = re.compile(r"bytes=(\d{1,12})-(\d{1,12})")
REQUESTS = BoundedSemaphore(4)
# Permit a small bounded queue for cancelled/replaced viewport requests.
PENDING_REQUESTS = BoundedSemaphore(8)
PACKAGE_WRITER = Lock()
PACKAGE_ACCESS = Condition()
ACTIVE_READERS = 0
PUBLISHING = False
SHA256 = re.compile(r"[0-9a-f]{64}")
MANAGEMENT_KEY: str | None = None
OPERATION_LOCK = Lock()
OPERATION: dict[str, Any] = {"state": "idle"}
COMMAND_LIMIT = 1024
CATALOG_PIN: str | None = None
CATALOG_ORIGIN: str | None = None
CATALOG_CONFIG_INVALID = False
CATALOG_LIMIT = 512 * 1024
DOWNLOAD_CANCEL = Event()
SIGNED_CATALOG: SignedCatalog | None = None
APP_VERSION: str | None = None
CATALOG_SCHEMA = {
    "base": 5,
    "digiroad": 1,
    "overview": 1,
    "sea": 1,
    "relief": 1,
    "hillshade": 1,
    "terrain": 1,
}
# Fixed P-256 SubjectPublicKeyInfo header; OpenSSL validates the point and signature.
CATALOG_KEY_PREFIX = bytes.fromhex(
    "3059301306072a8648ce3d020106082a8648ce3d03010703420004"
)


@contextmanager
def package_read() -> Iterator[None]:
    """Allow parallel range requests; defer new ones during publication."""
    global ACTIVE_READERS
    with PACKAGE_ACCESS:
        PACKAGE_ACCESS.wait_for(lambda: not PUBLISHING)
        ACTIVE_READERS += 1
    try:
        yield
    finally:
        with PACKAGE_ACCESS:
            ACTIVE_READERS -= 1
            if ACTIVE_READERS == 0:
                PACKAGE_ACCESS.notify_all()


@contextmanager
def package_publish() -> Iterator[None]:
    """The single writer waits for in-flight reads only at publication."""
    global PUBLISHING
    with PACKAGE_ACCESS:
        PUBLISHING = True
        PACKAGE_ACCESS.wait_for(lambda: ACTIVE_READERS == 0)
    try:
        yield
    finally:
        with PACKAGE_ACCESS:
            PUBLISHING = False
            PACKAGE_ACCESS.notify_all()


def load_management_key(options: Path) -> str | None:
    try:
        key = json.loads(options.read_text(encoding="utf-8")).get("map_management_key")
        return key if isinstance(key, str) and SHA256.fullmatch(key) else None
    except (OSError, ValueError, AttributeError):
        return None


def parse_command(raw: bytes) -> dict[str, Any]:
    command = json.loads(raw)
    if not isinstance(command, dict):
        raise ValueError("Invalid command")
    fields = {"kind", "action", "expected_current", "expected_candidate"}
    kind = command.get("kind")
    if not isinstance(kind, str):
        raise ValueError("Invalid package")
    if kind in PAVEMENT_KINDS:
        if (
            set(command) != fields | {"source_year"}
            or command["action"]
            not in (
                "source_refresh",
                "source_remove",
                "source_restore",
                "source_cancel",
            )
            or type(command["source_year"]) is not int
            or not 2024 <= command["source_year"] <= pavement_source.current_year()
            or (
                command["action"] != "source_restore"
                and command["expected_candidate"] is not None
            )
        ):
            raise ValueError("Invalid source operation")
    elif (
        set(command) != fields
        or kind not in PACKAGE_DIRECTORIES
        or command["action"]
        not in (
            "install",
            "update",
            "remove",
            "download",
            "verified_local_update",
            "cancel",
            "rollback",
            "discard_previous",
            "discard_download",
            "quarantine",
        )
    ):
        raise ValueError("Invalid package operation")
    for field in ("expected_current", "expected_candidate"):
        value = command[field]
        if value is not None and (
            not isinstance(value, str) or not SHA256.fullmatch(value)
        ):
            raise ValueError("Invalid version")
    return command


class PackageFailure(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def begin_pavement_publication() -> None:
    """Cancellation is allowed only until the atomic publication begins."""
    with OPERATION_LOCK:
        if DOWNLOAD_CANCEL.is_set():
            raise pavement_source.RefreshCancelled("Refresh cancelled")
        OPERATION["phase"] = "installing"


def run_package_operation(
    command: dict[str, Any],
    catalog_capable: bool = False,
    trackatlas_version: str | None = None,
) -> None:
    failure = None
    try:
        if command["kind"] in PAVEMENT_KINDS:
            pavement_source.change_snapshot(
                CACHE.parent / "pavement",
                PAVEMENT_KINDS[command["kind"]],
                command["source_year"],
                command["action"],
                command["expected_current"],
                DOWNLOAD_CANCEL,
                command["expected_candidate"],
                begin_pavement_publication,
            )
        elif command["action"] == "download":
            run_catalog_download(command, catalog_capable, trackatlas_version)
        elif command["action"] == "verified_local_update":
            run_verified_local_update(command, catalog_capable, trackatlas_version)
        else:
            change_package(CACHE.parent, IMPORT, **command)
    except (DownloadPaused, pavement_source.RefreshCancelled):
        state = "paused"
    except PackageFailure as error:
        state, failure = "failed", error.code
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        RecursionError,
        OverflowError,
        zipfile.BadZipFile,
        http.client.HTTPException,
    ) as error:
        state = "failed"
        if isinstance(error, OSError) and error.errno == errno.ENOSPC:
            failure = "space"
        elif (
            command["action"] in ("download", "source_refresh")
            and OPERATION.get("phase") == "downloading"
        ):
            failure = "transfer"
        elif isinstance(error, OSError):
            failure = "storage"
        else:
            failure = "invalid"
    else:
        state = "succeeded"
    with OPERATION_LOCK:
        OPERATION["state"] = state
        if failure is not None:
            OPERATION["failure_code"] = failure
            print(
                f"TrackAtlas {command['kind']} package operation failed: {failure}.",
                flush=True,
            )


CONDITION_TILE = re.compile(r"condition-([89])-(\d{1,3})-(\d{1,3})\.mvt")


def is_condition_tile(name: str) -> bool:
    match = CONDITION_TILE.fullmatch(name)
    if not match:
        return False
    zoom, x, y = map(int, match.groups())
    return x < (1 << zoom) and y < (1 << zoom)


def validate_overview(path: Path, schema: int = 1) -> None:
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
                    and not (
                        schema == 2
                        and condition_estimate.is_reference_member(member.filename)
                    )
                )
            ):
                raise ValueError("Invalid overview member")
        if schema == 2 and not any(
            condition_estimate.is_reference_member(name) for name in names
        ):
            raise ValueError("Missing condition references")
        try:
            if archive.testzip() is not None:
                raise ValueError("Invalid overview checksum")
        except (zlib.error, EOFError) as error:
            raise ValueError("Invalid overview compression") from error


def read_manifest(
    path: Path, kind: str = "base", *, directory_fd: int | None = None
) -> dict[str, Any]:
    """Accept only the known Finland map schema and fixed archive identity."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory_fd)
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError("Invalid manifest")
        raw = stream.read(MAX_MANIFEST + 1)
    if len(raw) > MAX_MANIFEST:
        raise ValueError("Manifest too large")
    return validate_manifest(json.loads(raw), kind)


def validate_manifest(manifest: Any, kind: str) -> dict[str, Any]:
    """Validate embedded and local package manifests identically."""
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
            or type(manifest["schema"]) is not int
            or manifest["schema"] not in (1, 2)
            or manifest["format"] != "pmtiles"
            or manifest["status"] != "public-candidate-not-for-production"
            or not re.fullmatch(r"[a-f0-9]{64}", manifest["osm_source"]["sha256"])
        ):
            raise ValueError("Unsupported Digiroad manifest")
        if manifest["schema"] == 2:
            sequence = manifest["condition_sequence"]
            if (
                type(sequence["bytes"]) is not int
                or not 1 <= sequence["bytes"] <= 20_000_000_000
                or not SHA256.fullmatch(sequence["sha256"])
            ):
                raise ValueError("Invalid condition sequence identity")
    elif kind == "overview":
        if (
            manifest["region"] != "Finland"
            or type(manifest["schema"]) is not int
            or manifest["schema"] not in (1, 2)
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
    elif kind == "hillshade":
        # The accepted national pilot manifest is the production schema 1 format.
        if (
            manifest["schema"] != 1
            or manifest["status"] != "finland-preview"
            or manifest["format"] != "pmtiles"
            or manifest["source"] != "Maanmittauslaitos Rinnevarjoste"
            or manifest["license"] != "https://creativecommons.org/licenses/by/4.0/"
            or manifest["changes"] != "mosaicked, cropped, reprojected and resampled"
            or manifest["resolution_m"] != 32
            or manifest["tile_size"] != 256
            or manifest["bounds"] != [19.0, 59.4, 31.7, 70.2]
            or manifest["min_zoom"] != 8
            or manifest["max_zoom"] != 11
            or archive["bytes"] > 2 * 1024**3
            or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", manifest["delivered"])
        ):
            raise ValueError("Unsupported Finland hillshade manifest")
        datetime.strptime(manifest["delivered"], "%Y-%m-%d")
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
    """Inspect fixed files relative to an open directory; never follow links."""
    directory_fd = os.open(cache, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        manifest_name, archive_name = PACKAGE_FILES[kind]
        manifest = read_manifest(Path(manifest_name), kind, directory_fd=directory_fd)
        fd = os.open(
            archive_name,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
            dir_fd=directory_fd,
        )
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode):
                raise ValueError("Invalid archive")
            if info.st_size != manifest["archive"]["bytes"]:
                raise ValueError("Archive size mismatch")
            if not (
                stream.read(8).startswith(b"PK\x03\x04")
                if kind == "overview"
                else stream.read(8) == b"PMTiles\x03"
            ):
                raise ValueError("Invalid PMTiles header")
            if kind == "hillshade":
                stream.seek(99)
                # PMTiles v3 tile type PNG (2), minimum zoom 8, maximum zoom 11.
                if stream.read(3) != bytes((2, 8, 11)):
                    raise ValueError("Invalid hillshade PNG tile type or zoom range")
        return manifest
    finally:
        os.close(directory_fd)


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
        raise PackageFailure("dependency", "Digiroad OSM snapshot differs from basemap")


def check_base(manifest: dict[str, Any], base: dict[str, Any], kind: str) -> None:
    if kind == "overview":
        if manifest["base_sha256"] != base["archive"]["sha256"]:
            raise PackageFailure("dependency", "Overview differs from basemap")
    else:
        check_osm_source(manifest, base)


def recovery_pending(cache_root: Path, kind: str) -> bool:
    return any(
        path.exists() or path.is_symlink()
        for path in (cache_root / f".rollback-{kind}", cache_root / f".removed-{kind}")
    )


def damaged_generation(cache_root: Path, kind: str) -> str:
    """Guard approval against replacement of damaged fixed files."""
    identity: list[tuple[int, int, int, int, int, int] | None] = []
    for path in (
        cache_root / PACKAGE_DIRECTORIES[kind],
        cache_root / f".rollback-{kind}",
        cache_root / f".removed-{kind}",
    ):
        for item in (
            path,
            *(
                path / name
                for name in PACKAGE_FILES[kind]
                if path.is_dir() and not path.is_symlink()
            ),
        ):
            try:
                info = item.lstat()
            except FileNotFoundError:
                identity.append(None)
            else:
                identity.append(
                    (
                        info.st_dev,
                        info.st_ino,
                        info.st_mode,
                        info.st_size,
                        info.st_mtime_ns,
                        info.st_ctime_ns,
                    )
                )
    return hashlib.sha256(json.dumps(identity).encode()).hexdigest()


def package_inventory(cache_root: Path, source: Path | None = None) -> dict[str, Any]:
    """Inspect installed public packages without import, network or cache writes.

    This is a lightweight inventory, not a fresh full-archive checksum scan.
    Paths are supplied by the host; the returned contract is host-independent.
    The existing installation path verifies all bytes before publication.
    """
    packages: list[dict[str, Any]] = []
    manifests: dict[str, dict[str, Any]] = {}
    entries: dict[str, dict[str, Any]] = {}
    for kind, directory in PACKAGE_DIRECTORIES.items():
        cache = cache_root / directory
        entry: dict[str, Any] = {
            "id": f"finland.{kind}",
            "kind": kind,
            "region": "finland",
            "state": "missing",
            "dependencies": ["finland.base"]
            if kind in ("digiroad", "overview")
            else [],
            "archive_bytes": None,
            "data_version": None,
            "schema_version": None,
        }
        entries[kind] = entry
        packages.append(entry)
        try:
            if recovery_pending(cache_root, kind):
                raise PackageFailure("recovery", "Package recovery required")
            if not cache.exists() and not cache.is_symlink():
                continue
            manifest = archive_info(cache, kind)
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            entry["state"] = "invalid"
            try:
                entry["damage_token"] = damaged_generation(cache_root, kind)
            except OSError:
                pass
            continue
        manifests[kind] = manifest
        entry.update(
            state="installed",
            archive_bytes=manifest["archive"]["bytes"],
            data_version=manifest["archive"]["sha256"],
            schema_version=manifest["schema"]["version"]
            if kind == "base"
            else manifest["schema"]
            if kind in ("digiroad", "overview")
            else 1,
        )
        distribution = manifest.get("distribution")
        if isinstance(distribution, dict) and all(
            isinstance(distribution.get(field), str) and len(distribution[field]) <= 500
            for field in ("source_date", "license", "attribution")
        ):
            entry["provenance"] = {
                field: distribution[field]
                for field in ("source_date", "license", "attribution")
            }
        else:
            provenance = {
                field: manifest[field]
                for field in ("license", "retrieved", "attribution")
                if isinstance(manifest.get(field), str) and len(manifest[field]) <= 500
            }
            if provenance:
                entry["provenance"] = provenance
        if kind == "hillshade":
            entry.setdefault("provenance", {}).update(
                delivered=manifest["delivered"],
                attribution=(
                    "Maanmittauslaitos – Rinnevarjoste 32 m, " + manifest["changes"]
                ),
            )
        if kind == "digiroad":
            entry["condition_retrieved"] = condition_retrieved(manifest)
        if kind in ("terrain", "relief"):
            entry["source_snapshot_year"] = manifest["snapshot"]

    for kind in ("digiroad", "overview"):
        if kind not in manifests:
            continue
        try:
            check_base(manifests[kind], manifests["base"], kind)
        except (KeyError, ValueError, TypeError):
            entries[kind]["state"] = "incompatible"

    # The overview can still provide gates when its condition source is stale.
    overview = entries["overview"]
    overview["barriers_available"] = overview["state"] == "installed"
    overview["condition_available"] = (
        overview["barriers_available"]
        and entries["digiroad"]["state"] == "installed"
        and manifests["overview"]["digiroad_sha256"]
        == manifests["digiroad"]["archive"]["sha256"]
    )
    try:
        free_bytes = shutil.disk_usage(cache_root).free
    except OSError:
        free_bytes = None
    for kind, entry in entries.items():
        if source is not None:
            entry["staged"] = staged_package(source, kind, entry, manifests, free_bytes)
        previous = cache_root / f".previous-{kind}"
        entry["previous"] = staged_package(previous, kind, entry, manifests, free_bytes)
        entry["downloads"] = retained_downloads(cache_root, kind)
        try:
            selection = read_selection(cache_root, kind)
        except (OSError, ValueError):
            entry["selection_invalid"] = True
        else:
            if selection is not None:
                entry["desired_version"] = selection["selected"]
                entry["restore_required"] = (
                    selection["selected"] is not None
                    and entry["data_version"] != selection["selected"]
                )
                if selection["selected"] is None and entry["state"] != "missing":
                    entry["removed_selection_mismatch"] = True
    return {"inventory_version": 1, "free_bytes": free_bytes, "packages": packages}


# Reserve the same amount of working space as the verified local importer.
IMPORT_RESERVE = 256 * 1024 * 1024


def staged_package(
    source: Path,
    kind: str,
    installed: dict[str, Any],
    manifests: dict[str, dict[str, Any]],
    free_bytes: int | None,
) -> dict[str, Any]:
    """Preview a fixed local candidate without copying or hashing the archive."""
    result: dict[str, Any] = {"state": "missing"}
    manifest_name, archive_name = PACKAGE_FILES[kind]
    try:
        paths = (source / manifest_name, source / archive_name)
        if source.is_symlink():
            raise ValueError("Invalid import directory")
        if not any(path.exists() or path.is_symlink() for path in paths):
            return result
        manifest = archive_info(source, kind)
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return {"state": "invalid"}
    return candidate_preview(kind, manifest, installed, manifests, free_bytes)


def candidate_preview(
    kind: str,
    manifest: dict[str, Any],
    installed: dict[str, Any],
    manifests: dict[str, dict[str, Any]],
    free_bytes: int | None,
    *,
    downloaded_bytes: int | None = None,
) -> dict[str, Any]:
    result: dict[str, Any] = {}
    archive = manifest["archive"]
    result.update(
        archive_bytes=archive["bytes"],
        data_version=archive["sha256"],
        required_free_bytes=archive["bytes"] + IMPORT_RESERVE,
    )
    if downloaded_bytes is not None:
        result["downloaded_bytes"] = downloaded_bytes
        result["required_free_bytes"] += archive["bytes"] - downloaded_bytes
    if kind in ("digiroad", "overview"):
        try:
            check_base(manifest, manifests["base"], kind)
        except (KeyError, ValueError, TypeError):
            result["state"] = "incompatible"
            return result
    if kind == "base":
        affected = []
        for dependent in ("digiroad", "overview"):
            if dependent not in manifests:
                continue
            try:
                check_base(manifests[dependent], manifest, dependent)
            except (KeyError, ValueError, TypeError):
                affected.append(f"finland.{dependent}")
        result["affected_packages"] = affected
    if kind == "overview":
        try:
            digiroad = manifests["digiroad"]
            check_osm_source(digiroad, manifests["base"])
            result["condition_available"] = (
                manifest["digiroad_sha256"] == digiroad["archive"]["sha256"]
            )
        except (KeyError, ValueError, TypeError):
            result["condition_available"] = False
    if (
        installed["state"] == "installed"
        and installed["data_version"] == archive["sha256"]
    ):
        result["state"] = "same"
    elif free_bytes is None or free_bytes < result["required_free_bytes"]:
        result["state"] = "insufficient_space"
    else:
        result["state"] = "ready"
    return result


class DownloadPaused(Exception):
    """The operator stopped the transfer before publication."""


class RejectRedirect(HTTPRedirectHandler):
    def redirect_request(
        self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> None:
        return None


def catalog_origin(value: Any) -> str:
    """Only an explicitly configured HTTPS origin is trusted."""
    if not isinstance(value, str) or not re.fullmatch(
        r"https://[a-zA-Z0-9](?:[a-zA-Z0-9.-]{0,251}[a-zA-Z0-9])?", value
    ):
        raise ValueError("Invalid catalog origin")
    hostname = urlsplit(value).hostname
    if (
        not hostname
        or not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,63}", hostname)
        or hostname.endswith(".localhost")
    ):
        raise ValueError("Invalid catalog host")
    return value


def load_catalog(source: Path, pin: str, origin: str) -> dict[str, dict[str, Any]]:
    """Read an operator-pinned local catalog, without any network request."""
    catalog_origin(origin)
    if not SHA256.fullmatch(pin):
        raise ValueError("Invalid catalog pin")
    directory_fd = os.open(source, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fd = os.open(
            "catalog.json",
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
            dir_fd=directory_fd,
        )
        with os.fdopen(fd, "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ValueError("Invalid catalog file")
            raw = stream.read(CATALOG_LIMIT + 1)
    finally:
        os.close(directory_fd)
    if len(raw) > CATALOG_LIMIT or not hmac.compare_digest(
        hashlib.sha256(raw).hexdigest(), pin
    ):
        raise ValueError("Catalog checksum mismatch")
    catalog = json.loads(raw)
    if (
        not isinstance(catalog, dict)
        or set(catalog) != {"catalog_version", "packages"}
        or catalog["catalog_version"] != 1
    ):
        raise ValueError("Unsupported catalog")
    entries = catalog["packages"]
    if not isinstance(entries, list) or not 1 <= len(entries) <= len(PACKAGE_FILES):
        raise ValueError("Invalid catalog entries")
    result = {}
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != {
            "id",
            "path",
            "manifest",
            "source_date",
            "license",
            "attribution",
        }:
            raise ValueError("Invalid catalog entry")
        kind = entry["id"]
        if not isinstance(kind, str) or not kind.startswith("finland."):
            raise ValueError("Invalid package ID")
        kind = kind.removeprefix("finland.")
        if kind not in PACKAGE_FILES or kind in result:
            raise ValueError("Duplicate or unknown package")
        path = entry["path"]
        if (
            not isinstance(path, str)
            or len(path) > 512
            or not re.fullmatch(r"/[A-Za-z0-9._/-]+", path)
            or any(segment in ("", ".", "..") for segment in path[1:].split("/"))
        ):
            raise ValueError("Invalid release path")
        for field in ("license", "attribution", "source_date"):
            value = entry[field]
            if not isinstance(value, str) or not value.strip() or len(value) > 500:
                raise ValueError("Missing release provenance")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", entry["source_date"]):
            raise ValueError("Invalid source date")
        datetime.fromisoformat(entry["source_date"])
        manifest = validate_manifest(entry["manifest"], kind)
        if kind in ("digiroad", "overview") and manifest["schema"] != 1:
            raise ValueError("Unsupported legacy catalog schema")
        if len(json.dumps(manifest).encode()) > MAX_MANIFEST - 8192:
            raise ValueError("Manifest too large")
        result[kind] = entry
    return result


def stable_version(value: Any) -> tuple[int, ...] | None:
    """Only explicit stable release versions are ordered; Git hashes are not."""
    if isinstance(value, str) and re.fullmatch(r"v?\d{1,8}\.\d{1,8}\.\d{1,8}", value):
        return tuple(map(int, value.removeprefix("v").split(".")))
    return None


def catalog_public_key(value: str) -> bytes:
    if not isinstance(value, str) or len(value) > 256:
        raise ValueError("Invalid catalog public key")
    key = base64.b64decode(value, validate=True)
    if len(key) != len(CATALOG_KEY_PREFIX) + 64 or not key.startswith(
        CATALOG_KEY_PREFIX
    ):
        raise ValueError("Expected a P-256 public key")
    return key


def signed_payload(raw: bytes, public_key: bytes) -> tuple[dict[str, Any], str]:
    """Verify exact payload bytes with the already shipped OpenSSL executable."""
    if len(raw) > CATALOG_LIMIT:
        raise ValueError("Catalog too large")
    envelope = json.loads(raw)
    if not isinstance(envelope, dict) or set(envelope) != {"payload", "signature"}:
        raise ValueError("Invalid signed catalog envelope")
    payload = base64.b64decode(envelope["payload"], validate=True)
    signature = base64.b64decode(envelope["signature"], validate=True)
    if not 8 <= len(signature) <= 72:
        raise ValueError("Invalid P-256 signature")
    with tempfile.TemporaryDirectory(prefix="trackatlas-catalog-") as directory:
        folder = Path(directory)
        (folder / "key.der").write_bytes(public_key)
        (folder / "signature").write_bytes(signature)
        (folder / "payload").write_bytes(payload)
        result = subprocess.run(
            [
                "openssl",
                "dgst",
                "-sha256",
                "-keyform",
                "DER",
                "-verify",
                str(folder / "key.der"),
                "-signature",
                str(folder / "signature"),
                str(folder / "payload"),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
            check=False,
        )
        if result.returncode:
            raise ValueError("Catalog signature invalid")
    catalog = json.loads(payload)
    if (
        not isinstance(catalog, dict)
        or set(catalog) != {"catalog_version", "sequence", "expires_at", "packages"}
        or type(catalog["catalog_version"]) is not int
        or catalog["catalog_version"] != 2
    ):
        raise ValueError("Unsupported signed catalog")
    if (
        type(catalog["sequence"]) is not int
        or not 1 <= catalog["sequence"] <= 2**53 - 1
    ):
        raise ValueError("Invalid catalog sequence")
    if not isinstance(catalog["expires_at"], str) or not re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", catalog["expires_at"]
    ):
        raise ValueError("Invalid catalog expiration")
    if (
        not isinstance(catalog["packages"], list)
        or not 1 <= len(catalog["packages"]) <= 128
    ):
        raise ValueError("Invalid signed catalog packages")
    seen_orders = set()
    seen_hashes = set()
    for entry in catalog["packages"]:
        if not isinstance(entry, dict) or set(entry) != {
            "id",
            "release",
            "schema",
            "capabilities",
            "minimum_trackatlas",
            "minimum_valhalla",
            "path",
            "manifest",
            "source_date",
            "license",
            "attribution",
        }:
            raise ValueError("Invalid signed release")
        identity = entry["id"]
        release = entry["release"]
        if not isinstance(identity, str) or not re.fullmatch(
            r"[a-z0-9.-]{1,80}", identity
        ):
            raise ValueError("Invalid package identity")
        if type(release) is not int or not 1 <= release <= 2**53 - 1:
            raise ValueError("Invalid release order")
        if type(entry["schema"]) is not int or entry["schema"] < 1:
            raise ValueError("Invalid release schema")
        capabilities = entry["capabilities"]
        if (
            not isinstance(capabilities, list)
            or not capabilities
            or len(capabilities) > 16
            or not all(
                isinstance(capability, str)
                and re.fullmatch(r"[a-z0-9.-]{1,64}", capability)
                for capability in capabilities
            )
        ):
            raise ValueError("Invalid release capabilities")
        for field in ("minimum_trackatlas", "minimum_valhalla"):
            if entry[field] is not None and stable_version(entry[field]) is None:
                raise ValueError("Invalid minimum release version")
        path = entry["path"]
        if (
            not isinstance(path, str)
            or len(path) > 512
            or not re.fullmatch(r"/[A-Za-z0-9._/-]+", path)
            or any(segment in ("", ".", "..") for segment in path[1:].split("/"))
        ):
            raise ValueError("Invalid release path")
        for field in ("source_date", "license", "attribution"):
            if (
                not isinstance(entry[field], str)
                or not entry[field].strip()
                or len(entry[field]) > 500
            ):
                raise ValueError("Invalid release provenance")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", entry["source_date"]):
            raise ValueError("Invalid release source date")
        datetime.fromisoformat(entry["source_date"])
        manifest = entry["manifest"]
        archive = manifest["archive"]
        digest = archive["sha256"]
        if (
            not isinstance(digest, str)
            or not SHA256.fullmatch(digest)
            or type(archive["bytes"]) is not int
            or not 127 <= archive["bytes"] <= 20_000_000_000
        ):
            raise ValueError("Invalid release data identity")
        if len(json.dumps(manifest).encode()) > MAX_MANIFEST - 8192:
            raise ValueError("Manifest too large")
        if (identity, release) in seen_orders or (identity, digest) in seen_hashes:
            raise ValueError("Duplicate release order or archive identity")
        seen_orders.add((identity, release))
        seen_hashes.add((identity, digest))
    return catalog, hashlib.sha256(payload).hexdigest()


def catalog_expired(catalog: dict[str, Any]) -> bool:
    expires = datetime.strptime(catalog["expires_at"], "%Y-%m-%dT%H:%M:%SZ").replace(
        tzinfo=timezone.utc
    )
    return expires <= datetime.now(timezone.utc)


class SignedCatalog:
    """Opt-in bounded public metadata refresh; no artifact transfer or private data."""

    def __init__(self, origin: str, public_key: bytes, state_dir: Path):
        self.origin = catalog_origin(origin)
        self.public_key = public_key
        identity = hashlib.sha256(origin.encode() + public_key).hexdigest()
        self.checkpoint = state_dir / f".map-catalog-trust-{identity}.json"
        self.lock = Lock()
        self.refresh_requested = Event()
        self.catalog: dict[str, Any] | None = None
        self.status = "checking"
        self.last_attempt = 0.0

    def refresh(self, *, opener: Any = None) -> None:
        with self.lock:
            self.status = "checking"
            self.catalog = None
            self.last_attempt = time.monotonic()
        try:
            transport = opener or build_opener(ProxyHandler({}), RejectRedirect())
            request = Request(
                self.origin + "/catalog.json",
                headers={
                    "Accept-Encoding": "identity",
                    "User-Agent": "TrackAtlas-map-catalog",
                },
            )
            with transport.open(request, timeout=10) as response:
                if (
                    response.status != 200
                    or response.headers.get("Content-Encoding", "identity")
                    != "identity"
                ):
                    raise ValueError("Unexpected catalog response")
                deadline = time.monotonic() + 20
                buffer = bytearray()
                while len(buffer) <= CATALOG_LIMIT:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("Catalog response exceeded deadline")
                    chunk = response.read1(min(65536, CATALOG_LIMIT + 1 - len(buffer)))
                    if not chunk:
                        break
                    buffer.extend(chunk)
                raw = bytes(buffer)
            catalog, digest = signed_payload(raw, self.public_key)
            if catalog_expired(catalog):
                with self.lock:
                    self.status = "expired"
                return
            try:
                with self.checkpoint.open(encoding="utf-8") as checkpoint:
                    previous = json.loads(checkpoint.read(1025))
                if not isinstance(previous, dict) or set(previous) != {
                    "sequence",
                    "digest",
                }:
                    raise ValueError("Invalid catalog checkpoint")
            except FileNotFoundError:
                previous = None
            if previous is not None and (
                type(previous["sequence"]) is not int
                or not isinstance(previous["digest"], str)
                or not SHA256.fullmatch(previous["digest"])
                or catalog["sequence"] < previous["sequence"]
                or (
                    catalog["sequence"] == previous["sequence"]
                    and digest != previous["digest"]
                )
            ):
                raise ValueError("Catalog replay or conflicting sequence")
            # Atomically persist the high-water mark, independent of the map cache.
            with tempfile.NamedTemporaryFile(
                mode="w", dir=self.checkpoint.parent, delete=False
            ) as output:
                temporary = Path(output.name)
                try:
                    json.dump(
                        {"sequence": catalog["sequence"], "digest": digest}, output
                    )
                    output.flush()
                    os.fsync(output.fileno())
                    os.replace(temporary, self.checkpoint)
                    sync_directory(self.checkpoint.parent)
                finally:
                    temporary.unlink(missing_ok=True)
            with self.lock:
                self.catalog = catalog
                self.status = "ready"
        except (
            ValueError,
            KeyError,
            TypeError,
            RecursionError,
            subprocess.SubprocessError,
        ):
            with self.lock:
                self.status = "invalid"
        except (OSError, http.client.HTTPException):
            with self.lock:
                self.status = "unavailable"

    def run(self) -> None:
        while True:
            self.refresh_requested.clear()
            self.refresh()
            # One request per day, with bounded retries when explicitly requested.
            self.refresh_requested.wait(86400)

    def request_refresh(self) -> None:
        with self.lock:
            if self.status == "checking" or time.monotonic() - self.last_attempt < 30:
                return
            self.status = "checking"
            self.catalog = None
        self.refresh_requested.set()

    def snapshot(self) -> tuple[str, dict[str, Any] | None]:
        with self.lock:
            if self.catalog is not None and catalog_expired(self.catalog):
                return "expired", None
            return self.status, self.catalog


def compatible_release(
    entry: dict[str, Any],
    kind: str,
    trackatlas_version: str | None,
    app_version: str | None,
) -> bool:
    capabilities = {"map-catalog-v2"}
    if kind == "hillshade":
        capabilities.add("hillshade-png-v1")
    if (
        entry["schema"] != CATALOG_SCHEMA[kind]
        or set(entry["capabilities"]) != capabilities
    ):
        return False
    for actual, field in (
        (trackatlas_version, "minimum_trackatlas"),
        (app_version, "minimum_valhalla"),
    ):
        required = entry[field]
        if required is not None:
            current, minimum = stable_version(actual), stable_version(required)
            if current is None or minimum is None or current < minimum:
                return False
    try:
        manifest = validate_manifest(entry["manifest"], kind)
        if kind in ("digiroad", "overview") and manifest["schema"] != entry["schema"]:
            return False
    except (ValueError, KeyError, TypeError):
        return False
    return True


def matches_release_manifest(manifest: dict[str, Any], entry: dict[str, Any]) -> bool:
    """Compare the exact package metadata, including provenance if present."""
    expected = dict(entry["manifest"])
    if "distribution" in manifest:
        expected["distribution"] = {
            field: entry[field] for field in ("source_date", "license", "attribution")
        }
    return manifest == expected


def select_signed_releases(
    cache_root: Path,
    inventory: dict[str, Any],
    catalog: dict[str, Any],
    trackatlas_version: str | None,
    app_version: str | None,
) -> dict[str, dict[str, Any]]:
    """Select the newest compatible release by signed order, not archive hash."""
    manifests = {
        row["kind"]: archive_info(
            cache_root / PACKAGE_DIRECTORIES[row["kind"]], row["kind"]
        )
        for row in inventory["packages"]
        if row["state"] in ("installed", "incompatible")
    }
    selected = {}
    count = 0
    for row in inventory["packages"]:
        kind = row["kind"]
        releases = [entry for entry in catalog["packages"] if entry["id"] == row["id"]]
        installed = next(
            (
                entry
                for entry in releases
                if entry["manifest"]["archive"]["sha256"] == row["data_version"]
            ),
            None,
        )
        if row["state"] not in ("installed", "missing"):
            continue
        if row["state"] == "installed" and installed is None:
            if releases:
                row["update_state"] = "unknown_order"
            continue
        newer = sorted(
            (
                entry
                for entry in releases
                if installed is None or entry["release"] > installed["release"]
            ),
            key=lambda entry: entry["release"],
            reverse=True,
        )
        if kind == "base" and any(
            item["kind"] in ("digiroad", "overview") and item["state"] == "invalid"
            for item in inventory["packages"]
        ):
            if newer:
                row["update_state"] = "blocked"
            continue
        local_ready = False
        for entry in newer:
            if not compatible_release(entry, kind, trackatlas_version, app_version):
                continue
            manifest = entry["manifest"]
            staged = row.get("staged", {})
            if (
                installed is not None
                and staged.get("state") == "ready"
                and not staged.get("affected_packages")
                and staged.get("data_version") == manifest["archive"]["sha256"]
            ):
                try:
                    local_manifest = archive_info(IMPORT, kind)
                    if matches_release_manifest(local_manifest, entry):
                        local_ready = True
                        staged["confirmed_update"] = True
                except (OSError, ValueError, KeyError, TypeError):
                    pass
            if kind in selected:
                continue
            try:
                downloaded = partial_bytes(cache_root, kind, manifest)
            except (OSError, ValueError):
                continue
            preview = candidate_preview(
                kind,
                manifest,
                row,
                manifests,
                inventory["free_bytes"],
                downloaded_bytes=downloaded,
            )
            if preview["state"] == "incompatible" or preview.get("affected_packages"):
                continue
            selected[kind] = entry
            row["catalog"] = preview | {
                field: entry[field]
                for field in ("source_date", "license", "attribution")
            }
        if installed is not None:
            if local_ready or row.get("catalog", {}).get("state") == "ready":
                row["update_state"] = "available"
                count += 1
            elif newer:
                row["update_state"] = "blocked"
    inventory["update_count"] = count
    return selected


def download_directory(cache_root: Path, kind: str, version: str) -> Path:
    return cache_root / ".catalog-downloads" / f"{kind}-{version}"


def partial_bytes(cache_root: Path, kind: str, manifest: dict[str, Any]) -> int:
    archive = manifest["archive"]
    directory = download_directory(cache_root, kind, archive["sha256"])
    if directory.parent.is_symlink() or directory.is_symlink():
        raise ValueError("Unsafe download directory")
    path = directory / PACKAGE_FILES[kind][1]
    try:
        info = path.lstat()
    except FileNotFoundError:
        return 0
    if not stat.S_ISREG(info.st_mode) or info.st_size > archive["bytes"]:
        raise ValueError("Invalid partial archive")
    return info.st_size


def catalog_preview(
    cache_root: Path, inventory: dict[str, Any], entries: dict[str, dict[str, Any]]
) -> None:
    manifests = {}
    for row in inventory["packages"]:
        if row["state"] in ("installed", "incompatible"):
            manifests[row["kind"]] = archive_info(
                cache_root / PACKAGE_DIRECTORIES[row["kind"]], row["kind"]
            )
    previews = {}
    for row in inventory["packages"]:
        kind = row["kind"]
        if kind not in entries:
            continue
        entry = entries[kind]
        manifest = entry["manifest"]
        try:
            downloaded = partial_bytes(cache_root, kind, manifest)
        except (OSError, ValueError):
            previews[kind] = {"state": "invalid"}
            continue
        candidate = candidate_preview(
            kind,
            manifest,
            row,
            manifests,
            inventory["free_bytes"],
            downloaded_bytes=downloaded,
        )
        candidate.update(
            source_date=entry["source_date"],
            license=entry["license"],
            attribution=entry["attribution"],
        )
        if row["state"] not in ("missing", "installed"):
            candidate["state"] = "incompatible"
        if kind == "base" and any(
            item["kind"] in ("digiroad", "overview") and item["state"] == "invalid"
            for item in inventory["packages"]
        ):
            candidate["state"] = "incompatible"
        previews[kind] = candidate
    for row in inventory["packages"]:
        if row["kind"] in previews:
            row["catalog"] = previews[row["kind"]]


def download_archive(
    cache_root: Path,
    kind: str,
    entry: dict[str, Any],
    origin: str,
    cancel: Event,
    progress: Any,
    *,
    opener: Any = None,
) -> Path:
    """Resume one selected archive, verify all bytes before staging its manifest."""
    manifest = dict(entry["manifest"])
    manifest["distribution"] = {
        field: entry[field] for field in ("source_date", "license", "attribution")
    }
    archive = manifest["archive"]
    total, version = archive["bytes"], archive["sha256"]
    directory = download_directory(cache_root, kind, version)
    offset = partial_bytes(cache_root, kind, manifest)
    if shutil.disk_usage(cache_root).free < 2 * total - offset + IMPORT_RESERVE:
        raise PackageFailure("space", "Insufficient free space")
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / PACKAGE_FILES[kind][1]
    flags = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK
    fd = os.open(path, flags, 0o600)
    with os.fdopen(fd, "r+b") as output:
        info = os.fstat(output.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size != offset:
            raise ValueError("Partial archive changed")
        output.seek(offset)
        progress(offset, total)
        if offset < total:
            headers = {
                "Accept-Encoding": "identity",
                "User-Agent": "TrackAtlas-map-packages",
            }
            if offset:
                headers["Range"] = f"bytes={offset}-"
            request = Request(catalog_origin(origin) + entry["path"], headers=headers)
            # Never forward credentials, honor ambient proxies or follow redirects.
            transport = opener or build_opener(ProxyHandler({}), RejectRedirect())
            if cancel.is_set():
                raise DownloadPaused
            with transport.open(request, timeout=15) as response:
                if (
                    response.status != (206 if offset else 200)
                    or response.headers.get("Content-Length") != str(total - offset)
                    or response.headers.get("Content-Encoding", "identity")
                    != "identity"
                    or (
                        offset
                        and response.headers.get("Content-Range")
                        != f"bytes {offset}-{total - 1}/{total}"
                    )
                ):
                    raise PackageFailure("transfer", "Unexpected download response")
                try:
                    while offset < total:
                        if cancel.is_set():
                            raise DownloadPaused
                        chunk = response.read1(min(1024 * 1024, total - offset))
                        if not chunk:
                            raise PackageFailure("transfer", "Incomplete download")
                        output.write(chunk)
                        offset += len(chunk)
                        progress(offset, total)
                finally:
                    output.flush()
                    os.fsync(output.fileno())
        if cancel.is_set():
            raise DownloadPaused
        output.seek(0)
        digest = hashlib.sha256()
        while chunk := output.read(1024 * 1024):
            if cancel.is_set():
                raise DownloadPaused
            digest.update(chunk)
        if not hmac.compare_digest(digest.hexdigest(), version):
            # A corrupt completed partial cannot be resumed safely.
            output.truncate(0)
            output.flush()
            os.fsync(output.fileno())
            raise PackageFailure("checksum", "Downloaded archive checksum mismatch")
    manifest_path = directory / PACKAGE_FILES[kind][0]
    # The cache is host-owned. A manifest is written only after verification.
    fd = os.open(
        manifest_path,
        os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | os.O_NONBLOCK,
        0o600,
    )
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError("Invalid staging manifest")
        json.dump(manifest, stream)
        stream.flush()
        os.fsync(stream.fileno())
    archive_info(directory, kind)
    return directory


def current_catalog(
    inventory: dict[str, Any], capable: bool, trackatlas_version: str | None
) -> tuple[dict[str, dict[str, Any]], str | None]:
    """Apply the configured catalog trust mode, without fetching artifacts."""
    inventory["update_count"] = 0
    if SIGNED_CATALOG is not None:
        state, catalog = SIGNED_CATALOG.snapshot()
        inventory["update_discovery"] = state if capable else "unsupported"
        if catalog is None or not capable:
            return {}, None
        entries = select_signed_releases(
            CACHE.parent, inventory, catalog, trackatlas_version, APP_VERSION
        )
        inventory["catalog_state"] = "ready"
        inventory["catalog_origin"] = SIGNED_CATALOG.origin
        return entries, SIGNED_CATALOG.origin
    inventory["update_discovery"] = "disabled"
    if CATALOG_PIN and CATALOG_ORIGIN:
        entries = load_catalog(IMPORT, CATALOG_PIN, CATALOG_ORIGIN)
        catalog_preview(CACHE.parent, inventory, entries)
        inventory["catalog_state"] = "ready"
        inventory["catalog_origin"] = CATALOG_ORIGIN
        return entries, CATALOG_ORIGIN
    inventory["catalog_state"] = "invalid" if CATALOG_CONFIG_INVALID else "disabled"
    if CATALOG_CONFIG_INVALID:
        inventory["update_discovery"] = "invalid"
    return {}, None


def run_verified_local_update(
    command: dict[str, Any], catalog_capable: bool, trackatlas_version: str | None
) -> None:
    """A signed local release is still explicitly authorized and verified on copy."""
    if SIGNED_CATALOG is None or not catalog_capable:
        raise PackageFailure("stale", "Signed catalog unavailable")
    state, catalog = SIGNED_CATALOG.snapshot()
    if state != "ready" or catalog is None:
        raise PackageFailure("stale", "Signed catalog unavailable")
    kind = command["kind"]
    inventory = package_inventory(CACHE.parent, IMPORT)
    select_signed_releases(
        CACHE.parent, inventory, catalog, trackatlas_version, APP_VERSION
    )
    row = next(item for item in inventory["packages"] if item["kind"] == kind)
    staged = row.get("staged", {})
    if (
        row["data_version"] != command["expected_current"]
        or staged.get("data_version") != command["expected_candidate"]
        or staged.get("confirmed_update") is not True
    ):
        raise PackageFailure("stale", "Signed local update changed")
    entry = next(
        entry
        for entry in catalog["packages"]
        if entry["id"] == row["id"]
        and entry["manifest"]["archive"]["sha256"] == command["expected_candidate"]
    )

    def validate_publication(candidate: Path) -> None:
        assert SIGNED_CATALOG is not None
        current_state, current_catalog = SIGNED_CATALOG.snapshot()
        manifest = archive_info(candidate, kind)
        if (
            current_state != "ready"
            or current_catalog != catalog
            or not matches_release_manifest(manifest, entry)
        ):
            raise PackageFailure(
                "stale", "Signed local update changed before publication"
            )

    change_package(
        CACHE.parent,
        IMPORT,
        kind,
        "update",
        command["expected_current"],
        command["expected_candidate"],
        before_publish=validate_publication,
    )


def run_catalog_download(
    command: dict[str, Any],
    catalog_capable: bool = False,
    trackatlas_version: str | None = None,
) -> None:
    cache_root = CACHE.parent
    cache_root.mkdir(parents=True, exist_ok=True)
    inventory = package_inventory(cache_root)
    entries, origin = current_catalog(inventory, catalog_capable, trackatlas_version)
    kind = command["kind"]
    if origin is None or kind not in entries:
        raise PackageFailure("stale", "Catalog candidate unavailable")
    entry = entries[kind]
    version = entry["manifest"]["archive"]["sha256"]
    if version != command["expected_candidate"]:
        raise PackageFailure("stale", "Catalog candidate changed")
    row = next(item for item in inventory["packages"] if item["kind"] == kind)
    if (
        row["data_version"] != command["expected_current"]
        or row["catalog"]["state"] != "ready"
        or row["catalog"].get("affected_packages")
    ):
        reason = {
            "insufficient_space": "space",
            "incompatible": "dependency",
            "invalid": "invalid",
        }.get(row["catalog"]["state"], "stale")
        raise PackageFailure(reason, "Catalog candidate not ready")

    def progress(received: int, total: int) -> None:
        with OPERATION_LOCK:
            OPERATION.update(downloaded_bytes=received, download_bytes=total)

    directory = download_archive(
        cache_root, kind, entry, origin, DOWNLOAD_CANCEL, progress
    )
    with OPERATION_LOCK:
        if DOWNLOAD_CANCEL.is_set():
            raise DownloadPaused
        OPERATION["phase"] = "installing"
    # Revalidate trust, ordering and compatibility before installation.
    catalog_at_install = (
        SIGNED_CATALOG.snapshot()[1] if SIGNED_CATALOG is not None else None
    )
    latest_inventory = package_inventory(cache_root)
    latest, latest_origin = current_catalog(
        latest_inventory, catalog_capable, trackatlas_version
    )
    latest_row = next(
        item for item in latest_inventory["packages"] if item["kind"] == kind
    )
    if (
        latest_origin != origin
        or latest.get(kind) != entry
        or latest_row["data_version"] != command["expected_current"]
        or latest_row.get("catalog", {}).get("state") != "ready"
        or latest_row["catalog"].get("affected_packages")
    ):
        raise PackageFailure("stale", "Catalog candidate changed before installation")

    def validate_publication(candidate: Path) -> None:
        if not matches_release_manifest(archive_info(candidate, kind), entry):
            raise PackageFailure(
                "stale", "Downloaded manifest changed before publication"
            )
        if SIGNED_CATALOG is not None:
            state, catalog = SIGNED_CATALOG.snapshot()
            if (
                state != "ready"
                or catalog is None
                or catalog != catalog_at_install
                or entry not in catalog["packages"]
            ):
                raise PackageFailure(
                    "stale", "Catalog trust changed before publication"
                )
        elif (
            not CATALOG_PIN
            or load_catalog(IMPORT, CATALOG_PIN, origin).get(kind) != entry
        ):
            raise PackageFailure(
                "stale", "Catalog candidate changed before publication"
            )

    change_package(
        cache_root,
        directory,
        kind,
        "update" if row["data_version"] else "install",
        command["expected_current"],
        version,
        before_publish=validate_publication,
    )
    try:
        shutil.rmtree(directory)
    except OSError:
        print("TrackAtlas verified download cleanup pending.", flush=True)


def install_once(
    source: Path,
    cache: Path,
    kind: str = "base",
    base: dict[str, Any] | None = None,
    *,
    expected_sha: str | None = None,
) -> bool:
    """Copy a manually staged package, verify it, and publish atomically."""
    if kind in ("digiroad", "overview") and base is None:
        raise PackageFailure(
            "dependency", "Digiroad requires the installed basemap identity"
        )
    if cache.exists() or cache.is_symlink():
        manifest = archive_info(cache, kind)
        if base is not None:
            check_base(manifest, base, kind)
        return False
    if source.is_symlink():
        raise ValueError("Invalid import directory")
    manifest_name, archive_name = PACKAGE_FILES[kind]
    # Open both fixed files relative to the same directory descriptor. A
    # replacement of the share directory during copying cannot redirect reads.
    try:
        source_fd = os.open(source, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return False
    try:
        manifest = read_manifest(Path(manifest_name), kind, directory_fd=source_fd)
        fd = os.open(
            archive_name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=source_fd
        )
    except FileNotFoundError:
        return False
    finally:
        os.close(source_fd)
    with os.fdopen(fd, "rb") as incoming:
        if not stat.S_ISREG(os.fstat(incoming.fileno()).st_mode):
            raise ValueError("Expected a regular public archive")
        if base is not None:
            check_base(manifest, base, kind)
        expected = manifest["archive"]
        if expected_sha is not None and expected["sha256"] != expected_sha:
            raise PackageFailure("stale", "Candidate changed since approval")
        cache.parent.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(cache.parent).free < expected["bytes"] + IMPORT_RESERVE:
            raise PackageFailure("space", "Insufficient free space")
        with tempfile.TemporaryDirectory(
            prefix=".planner-import-", dir=cache.parent
        ) as temp:
            staging = Path(temp)
            digest = hashlib.sha256()
            size = 0
            with (staging / archive_name).open("xb") as out:
                while chunk := incoming.read(1024 * 1024):
                    size += len(chunk)
                    if size > expected["bytes"]:
                        raise PackageFailure(
                            "checksum", "Archive exceeds manifest size"
                        )
                    digest.update(chunk)
                    out.write(chunk)
                out.flush()
                os.fsync(out.fileno())
            if size != expected["bytes"] or digest.hexdigest() != expected["sha256"]:
                raise PackageFailure("checksum", "Archive checksum mismatch")
            (staging / manifest_name).write_text(json.dumps(manifest), encoding="utf-8")
            archive_info(staging, kind)
            if kind == "overview":
                validate_overview(staging / archive_name, manifest["schema"])
            staging.rename(cache)
    return True


def sync_directory(path: Path) -> None:
    """Persist directory renames on the Linux appliance filesystem."""
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def managed_marker(cache_root: Path, kind: str) -> Path:
    return cache_root.parent / f".trackatlas-managed-{kind}"


def read_selection(cache_root: Path, kind: str) -> dict[str, Any] | None:
    marker = managed_marker(cache_root, kind)
    if marker.is_symlink():
        raise ValueError("Unsafe management marker")
    try:
        raw = marker.read_bytes()
    except FileNotFoundError:
        return None
    if not raw:  # Marker from RP02.4.2.
        return None
    result = json.loads(raw)
    if not isinstance(result, dict) or set(result) != {"version", "selected"}:
        raise ValueError("Invalid package selection")
    selected = result["selected"]
    if result["version"] != 1 or (
        selected is not None
        and (not isinstance(selected, str) or not SHA256.fullmatch(selected))
    ):
        raise ValueError("Invalid package selection")
    return result


def write_selection(cache_root: Path, kind: str, version: str | None) -> None:
    marker = managed_marker(cache_root, kind)
    if marker.is_symlink():
        raise ValueError("Unsafe management marker")
    with tempfile.NamedTemporaryFile(dir=marker.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(json.dumps({"version": 1, "selected": version}).encode())
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(temporary, marker)
            sync_directory(marker.parent)
        finally:
            temporary.unlink(missing_ok=True)


def rotate_previous(cache_root: Path, kind: str) -> None:
    rollback = cache_root / f".rollback-{kind}"
    previous = cache_root / f".previous-{kind}"
    if previous.is_symlink():
        raise ValueError("Unsafe previous package")
    if previous.exists():
        shutil.rmtree(previous)
    rollback.rename(previous)
    sync_directory(cache_root)


def retained_downloads(cache_root: Path, kind: str) -> list[dict[str, Any]]:
    root = cache_root / ".catalog-downloads"
    if root.is_symlink() or not root.is_dir():
        return []
    downloads = []
    for path in sorted(root.glob(f"{kind}-*")):
        version = path.name.removeprefix(f"{kind}-")
        if not SHA256.fullmatch(version) or path.is_symlink() or not path.is_dir():
            continue
        try:
            info = (path / PACKAGE_FILES[kind][1]).lstat()
        except OSError:
            continue
        if stat.S_ISREG(info.st_mode):
            downloads.append({"data_version": version, "archive_bytes": info.st_size})
    return downloads


def verify_recovery_archive(path: Path, kind: str) -> None:
    """Rehash interrupted generations only, not every ordinary startup."""
    manifest = archive_info(path, kind)
    fd = os.open(path / PACKAGE_FILES[kind][1], os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as stream:
        digest = hashlib.sha256()
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    if digest.hexdigest() != manifest["archive"]["sha256"]:
        raise ValueError("Recovery checksum mismatch")


def recover_package_changes(cache_root: Path) -> None:
    """Finish journaled publication, without downloading missing selections."""
    if not cache_root.exists():
        return
    for kind, directory in PACKAGE_DIRECTORIES.items():
        try:
            active = cache_root / directory
            rollback = cache_root / f".rollback-{kind}"
            removed = cache_root / f".removed-{kind}"
            if (
                rollback.is_symlink()
                or removed.is_symlink()
                or (removed.exists() and (active.exists() or rollback.exists()))
            ):
                raise ValueError("Unsafe package recovery directory")
            if active.is_symlink():
                if rollback.exists() or removed.exists():
                    raise ValueError("Unsafe package recovery directory")
                # An unrelated invalid optional package must not prevent startup.
                continue
            if rollback.exists():
                if not active.exists():
                    verify_recovery_archive(rollback, kind)
                    rollback.rename(active)
                    sync_directory(cache_root)
                else:
                    # The candidate was verified before publication; only the
                    # interrupted journal is rotated, never a missing candidate.
                    try:
                        verify_recovery_archive(active, kind)
                    except (OSError, ValueError, KeyError, TypeError):
                        failed = cache_root / f".failed-{kind}"
                        if failed.exists() or failed.is_symlink():
                            raise ValueError("Package recovery requires inspection")
                        verify_recovery_archive(rollback, kind)
                        active.rename(failed)
                        rollback.rename(active)
                        sync_directory(cache_root)
                    else:
                        verify_recovery_archive(rollback, kind)
                        write_selection(
                            cache_root,
                            kind,
                            archive_info(active, kind)["archive"]["sha256"],
                        )
                        rotate_previous(cache_root, kind)
            if removed.exists():
                write_selection(cache_root, kind, None)
                shutil.rmtree(removed)
                sync_directory(cache_root)
            if active.exists() and managed_marker(cache_root, kind).exists():
                try:
                    manifest = archive_info(active, kind)
                except (OSError, ValueError, KeyError, TypeError, RecursionError):
                    continue
                selected = manifest["archive"]["sha256"]
                try:
                    selection = read_selection(cache_root, kind)
                except (OSError, ValueError):
                    continue
                if selection is None:
                    write_selection(cache_root, kind, selected)
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            RecursionError,
            zipfile.BadZipFile,
        ):
            print(f"TrackAtlas {kind} recovery requires inspection.", flush=True)
    for prefix in (".planner-change-", ".planner-import-"):
        for path in cache_root.glob(prefix + "*"):
            if path.is_dir() and not path.is_symlink():
                try:
                    shutil.rmtree(path)
                except OSError:
                    print(
                        "TrackAtlas package scratch cleanup requires inspection.",
                        flush=True,
                    )


def change_package(
    cache_root: Path,
    source: Path,
    kind: str,
    action: str,
    expected_current: str | None,
    expected_candidate: str | None,
    *,
    before_publish: Callable[[Path], None] | None = None,
) -> None:
    """Execute one approved local change; no transport or HA dependencies.

    Callers must authenticate and authorize the operator before invoking this
    function. The cache and source roots are host-owned, never client input.
    """
    if kind not in PACKAGE_DIRECTORIES or action not in (
        "install",
        "update",
        "remove",
        "rollback",
        "discard_previous",
        "discard_download",
        "quarantine",
    ):
        raise ValueError("Unsupported package operation")
    if (action == "install" and expected_current is not None) or (
        action in ("update", "remove") and expected_current is None
    ):
        raise ValueError("Expected current version required")
    if (action in ("remove", "quarantine")) != (expected_candidate is None):
        raise ValueError("Expected candidate version required")
    for version in (expected_current, expected_candidate):
        if version is not None and not SHA256.fullmatch(version):
            raise ValueError("Invalid version")
    with PACKAGE_WRITER:
        cache_root.mkdir(parents=True, exist_ok=True)
        inventory = package_inventory(cache_root, source)
        entries = {entry["kind"]: entry for entry in inventory["packages"]}
        entry = entries[kind]
        if action == "quarantine":
            if (
                entry["state"] != "invalid"
                or not expected_current
                or entry.get("damage_token") != expected_current
            ):
                raise PackageFailure(
                    "stale", "Damaged generation changed since approval"
                )
            if kind == "base" and any(
                entries[dependent]["state"] != "missing"
                for dependent in ("digiroad", "overview")
            ):
                raise PackageFailure("dependency", "Remove dependent packages first")
            # Keep damaged data separate; never replace the verified previous version.
            if not managed_marker(cache_root, kind).exists():
                write_selection(cache_root, kind, None)
            with package_publish():
                if damaged_generation(cache_root, kind) != expected_current:
                    raise PackageFailure(
                        "stale", "Damaged generation changed since approval"
                    )
                quarantine = Path(
                    tempfile.mkdtemp(prefix=f".quarantine-{kind}-", dir=cache_root)
                )
                for name in (
                    f".rollback-{kind}",
                    f".removed-{kind}",
                    PACKAGE_DIRECTORIES[kind],
                ):
                    path = cache_root / name
                    if path.exists() or path.is_symlink():
                        path.rename(quarantine / name)
                        sync_directory(quarantine)
                        sync_directory(cache_root)
            return
        allowed = (
            ("missing", "installed", "incompatible")
            if action in ("remove", "discard_previous", "discard_download")
            else ("missing", "installed")
        )
        if entry["state"] not in allowed:
            raise ValueError("Invalid or incompatible installed package")
        if entry["data_version"] != expected_current:
            raise PackageFailure("stale", "Installed version changed since approval")
        previous = cache_root / f".previous-{kind}"
        if action in ("discard_previous", "discard_download"):
            if action == "discard_previous":
                if entry["previous"].get("data_version") != expected_candidate:
                    raise ValueError("Previous version changed since approval")
                target = previous
            else:
                if not any(
                    row["data_version"] == expected_candidate
                    for row in entry["downloads"]
                ):
                    raise ValueError("Download changed since approval")
                assert expected_candidate is not None
                target = download_directory(cache_root, kind, expected_candidate)
                if target.parent.is_symlink():
                    raise ValueError("Unsafe download directory")
            if target.is_symlink():
                raise ValueError("Unsafe retained directory")
            shutil.rmtree(target)
            sync_directory(target.parent)
            return
        if action != "remove":
            candidate = entry["previous"] if action == "rollback" else entry["staged"]
            if action == "rollback":
                source = previous
            if (
                candidate["state"] != "ready"
                or candidate["data_version"] != expected_candidate
            ):
                reason = {
                    "insufficient_space": "space",
                    "incompatible": "dependency",
                    "invalid": "invalid",
                }.get(candidate["state"], "stale")
                raise PackageFailure(
                    reason, "Candidate not ready or changed since approval"
                )
            if candidate.get("affected_packages") or (
                kind == "base"
                and any(
                    entries[dependent]["state"] == "invalid"
                    for dependent in ("digiroad", "overview")
                )
            ):
                raise PackageFailure(
                    "dependency", "Remove incompatible dependent packages first"
                )
        if (
            kind == "base"
            and action == "remove"
            and any(
                entries[dependent]["state"] != "missing"
                for dependent in ("digiroad", "overview")
            )
        ):
            raise PackageFailure("dependency", "Remove dependent packages first")
        active = cache_root / PACKAGE_DIRECTORIES[kind]
        rollback = cache_root / f".rollback-{kind}"
        removed = cache_root / f".removed-{kind}"
        if any(path.exists() or path.is_symlink() for path in (rollback, removed)):
            raise PackageFailure("recovery", "Package recovery required")
        base = (
            archive_info(cache_root / PACKAGE_DIRECTORIES["base"])
            if kind in ("digiroad", "overview") and action != "remove"
            else None
        )
        with tempfile.TemporaryDirectory(
            prefix=".planner-change-", dir=cache_root
        ) as temp:
            candidate_path = Path(temp) / "candidate"
            if action != "remove":
                if not install_once(
                    source, candidate_path, kind, base, expected_sha=expected_candidate
                ):
                    raise ValueError("Candidate missing")
                # Ensure both archive and manifest are durable before publication.
                with (candidate_path / PACKAGE_FILES[kind][0]).open("rb") as manifest:
                    os.fsync(manifest.fileno())
                sync_directory(candidate_path)
                if kind == "base":
                    verified = archive_info(candidate_path)
                    for dependent in ("digiroad", "overview"):
                        if entries[dependent]["state"] != "missing":
                            check_base(
                                archive_info(
                                    cache_root / PACKAGE_DIRECTORIES[dependent],
                                    dependent,
                                ),
                                verified,
                                dependent,
                            )
            # Persist opt-out from automatic first-install before any publication.
            marker = managed_marker(cache_root, kind)
            if marker.is_symlink():
                raise ValueError("Unsafe management marker")
            if not marker.exists():
                with marker.open("xb") as stream:
                    stream.flush()
                    os.fsync(stream.fileno())
                sync_directory(marker.parent)
            with package_publish():
                if before_publish is not None:
                    before_publish(candidate_path)
                if action == "remove":
                    active.rename(removed)
                    sync_directory(cache_root)
                else:
                    if expected_current is not None:
                        active.rename(rollback)
                        sync_directory(cache_root)
                    try:
                        candidate_path.rename(active)
                    except OSError:
                        if rollback.exists():
                            rollback.rename(active)
                            sync_directory(cache_root)
                        raise
                    sync_directory(cache_root)
                # Finish recovery journals before releasing inventory readers.
                try:
                    write_selection(cache_root, kind, expected_candidate)
                    if rollback.exists():
                        rotate_previous(cache_root, kind)
                    elif action == "rollback" and previous.exists():
                        # Restored after removal; avoid keeping an identical copy.
                        shutil.rmtree(previous)
                    if removed.exists():
                        shutil.rmtree(removed)
                    sync_directory(cache_root)
                except OSError:
                    # The operation has been published durably. Cleanup is retried
                    # on startup; don't misreport the committed change as failed.
                    print("TrackAtlas package cleanup pending restart.", flush=True)


def parse_range(value: str, size: int) -> tuple[int, int]:
    """Accept only a bounded, single explicit byte range."""
    match = RANGE.fullmatch(value)
    if not match:
        raise ValueError("Range required")
    start, end = map(int, match.groups())
    if not 0 <= start <= end < size or end - start + 1 > MAX_RANGE:
        raise ValueError("Range outside archive or too large")
    return start, end


def condition_generations(root: Path) -> tuple[tuple[str, int, str], ...]:
    """Pin all current historical road/conversion inputs, not just the newest."""
    rows = pavement_source.snapshot_rows(root)
    relevant = [row for row in rows if row["kind"] in ("roads", "gravel")]
    if any(entry["state"] == "invalid" for row in relevant for entry in row["years"]):
        raise ValueError("Invalid pavement evidence")
    return tuple(
        (row["kind"], entry["year"], entry["data_version"])
        for row in relevant
        for entry in row["years"]
        if entry["state"] == "installed"
    )


@lru_cache(maxsize=1)
def estimated_condition_payload(
    overview_path: Path,
    overview_version: str,
    root: Path,
    versions: tuple[tuple[str, int, str], ...],
    today: date,
) -> bytes:
    """Only public local inputs; the cache key changes on source mutations/date."""
    deadline = time.monotonic() + 45
    collections = []
    total = 0
    for kind, year, version in versions:
        body = pavement_source.read_snapshot(
            pavement_source.snapshot_path(root, kind, year), kind, year
        )
        if hashlib.sha256(body).hexdigest() != version:
            raise ValueError("Pavement generation changed")
        total += len(body)
        if total > 64 * 1024 * 1024:
            raise ValueError("Historical pavement data exceeds estimate budget")
        collections.append(json.loads(body))
    works = condition_estimate.works_by_road(collections)
    features = []
    payload_bytes = 0
    with zipfile.ZipFile(overview_path) as archive:
        members = {condition_estimate.reference_member(road) for road in works}
        for member in sorted(members & set(archive.namelist())):
            if archive.getinfo(member).file_size > MAX_RANGE:
                raise ValueError("Condition references exceed member limit")
            references = json.loads(archive.read(member))
            if not isinstance(references, list):
                raise ValueError("Invalid condition references")
            for reference in references:
                if time.monotonic() > deadline:
                    raise ValueError("Condition estimate time budget exceeded")
                if not condition_estimate.valid_reference(reference, member):
                    raise ValueError("Invalid condition reference")
                if reference["road"] not in works:
                    continue
                feature = condition_estimate.estimate(
                    reference, works[reference["road"]], today
                )
                if feature:
                    features.append(feature)
                    payload_bytes += len(json.dumps(feature, separators=(",", ":")))
                    if (
                        len(features) > condition_estimate.MAX_ESTIMATES
                        or payload_bytes > 24 * 1024 * 1024
                    ):
                        raise ValueError("Condition estimate exceeds resource limit")
    return json.dumps(
        {
            "type": "FeatureCollection",
            "features": features,
            "overview_sha256": overview_version,
            "date": today.isoformat(),
        },
        separators=(",", ":"),
    ).encode()


class Handler(BaseHTTPRequestHandler):
    """Fixed public paths; no client-supplied file names or external requests."""

    timeout = 10

    def log_message(self, *_args: Any) -> None:
        """Do not record viewport-related requests."""

    def _authorized_management(self) -> bool:
        supplied = self.headers.get("X-TrackAtlas-Management", "")
        return (
            MANAGEMENT_KEY is not None
            and SHA256.fullmatch(supplied) is not None
            and hmac.compare_digest(supplied, MANAGEMENT_KEY)
        )

    def _json(self, body: dict[str, Any], status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self._write(json.dumps(body).encode())

    def do_POST(self) -> None:
        if self.path == "/package-catalog-refresh":
            if not self._authorized_management():
                self.send_error(403)
                return
            if (
                SIGNED_CATALOG is None
                or self.headers.get("X-TrackAtlas-Catalog") != "2"
            ):
                self.send_error(404)
                return
            SIGNED_CATALOG.request_refresh()
            self._json({"state": "checking"}, 202)
            return
        if self.path != "/package-operation":
            self.send_error(404)
            return
        if not self._authorized_management():
            self.send_error(403)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if (
                not 0 < length <= COMMAND_LIMIT
                or self.headers.get("Content-Type") != "application/json"
            ):
                raise ValueError("Invalid request")
            self.connection.settimeout(5)
            command = parse_command(self.rfile.read(length))
        except (OSError, ValueError, TypeError, RecursionError):
            self.send_error(400)
            return
        if (
            command["kind"] == "hillshade"
            and self.headers.get("X-TrackAtlas-Hillshade") != "1"
        ):
            self.send_error(403)
            return
        if (
            command["kind"] in PAVEMENT_KINDS
            and self.headers.get("X-TrackAtlas-Pavement") != "1"
        ):
            self.send_error(403)
            return
        with OPERATION_LOCK:
            if command["action"] in ("cancel", "source_cancel"):
                if (
                    OPERATION["state"] != "running"
                    or OPERATION.get("phase") != "downloading"
                    or command["kind"] != OPERATION.get("kind")
                    or command["expected_candidate"] != OPERATION.get("data_version")
                    or command.get("source_year") != OPERATION.get("source_year")
                    or (
                        command["action"] == "source_cancel"
                        and OPERATION.get("action") != "source_refresh"
                    )
                ):
                    self.send_error(409)
                    return
                DOWNLOAD_CANCEL.set()
                result = dict(OPERATION)
                self._json(result, 202)
                return
            if OPERATION["state"] == "running":
                self.send_error(409)
                return
            DOWNLOAD_CANCEL.clear()
            OPERATION.clear()
            OPERATION.update(
                state="running",
                kind=command["kind"],
                action=command["action"],
                data_version=command["expected_candidate"],
                phase="downloading"
                if command["action"] in ("download", "source_refresh")
                else "installing",
            )
            if "source_year" in command:
                OPERATION["source_year"] = command["source_year"]
            Thread(
                target=run_package_operation,
                args=(
                    command,
                    self.headers.get("X-TrackAtlas-Catalog") == "2",
                    self.headers.get("X-TrackAtlas-Version"),
                ),
                daemon=True,
            ).start()
            result = dict(OPERATION)
        self._json(result, 202)

    def do_GET(self) -> None:
        if not PENDING_REQUESTS.acquire(blocking=False):
            self.send_error(503)
            return
        try:
            # Rapid panning can cancel a proxy request while the companion
            # is still finishing its range. Avoid rejecting the next tile
            # immediately, without increasing parallel disk reads.
            if not REQUESTS.acquire(timeout=0.75):
                self.send_error(503)
                return
            try:
                with package_read():
                    self._get()
            finally:
                REQUESTS.release()
        finally:
            PENDING_REQUESTS.release()

    def _get(self) -> None:
        name = self.path.removeprefix("/")
        if name == "package-operation":
            if not self._authorized_management():
                self.send_error(403)
                return
            with OPERATION_LOCK:
                result = dict(OPERATION)
            self._json(result)
            return
        if name == "condition-estimate":
            if not ESTIMATE_READ.acquire(blocking=False):
                self.send_error(503)
                return
            try:
                self._condition_estimate()
            finally:
                ESTIMATE_READ.release()
            return
        if name == "pavement-status" or name in PAVEMENT_KINDS:
            if not PAVEMENT_READ.acquire(blocking=False):
                self.send_error(503)
                return
            try:
                self._pavement(name)
            finally:
                PAVEMENT_READ.release()
            return
        if name in ("package-inventory", "package-updates"):
            if name == "package-updates" and not self._authorized_management():
                self.send_error(403)
                return
            inventory = package_inventory(CACHE.parent, IMPORT)
            # Older integrations require exactly the original six package rows.
            if self.headers.get("X-TrackAtlas-Hillshade") != "1":
                inventory["packages"] = [
                    row for row in inventory["packages"] if row["kind"] != "hillshade"
                ]
            inventory["management_enabled"] = self._authorized_management()
            if inventory["management_enabled"]:
                with OPERATION_LOCK:
                    inventory["operation"] = dict(OPERATION)
                try:
                    current_catalog(
                        inventory,
                        self.headers.get("X-TrackAtlas-Catalog") == "2",
                        self.headers.get("X-TrackAtlas-Version"),
                    )
                    if inventory["operation"].get("state") == "running":
                        inventory["update_count"] = 0
                except (OSError, ValueError, TypeError, KeyError, RecursionError):
                    inventory["catalog_state"] = "invalid"
                    inventory["update_discovery"] = "invalid"
                    inventory["update_count"] = 0
            if name == "package-updates":
                self._json(
                    {
                        "update_count": inventory.get("update_count", 0),
                        "update_discovery": inventory.get(
                            "update_discovery", "disabled"
                        ),
                    }
                )
                return
            if self.headers.get("X-TrackAtlas-Pavement") == "1":
                if not PAVEMENT_READ.acquire(blocking=False):
                    self.send_error(503)
                    return
                try:
                    inventory["pavement"] = pavement_source.snapshot_rows(
                        CACHE.parent / "pavement"
                    )
                finally:
                    PAVEMENT_READ.release()
            body = json.dumps(inventory).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self._write(body)
            return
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
            "/hillshade-status": (HILLSHADE_CACHE, "hillshade", True),
            "/hillshade.pmtiles": (HILLSHADE_CACHE, "hillshade", False),
            "/sea-status": (SEA_CACHE, "sea", True),
            "/sea.pmtiles": (SEA_CACHE, "sea", False),
        }
        if self.path not in resources:
            self.send_error(404)
            return
        cache, kind, is_status = resources[self.path]
        try:
            if recovery_pending(cache.parent, kind) or (
                kind == "digiroad" and recovery_pending(cache.parent, "base")
            ):
                raise PackageFailure("recovery", "Package recovery required")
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
                    "schema": manifest["schema"]["version"]
                    if kind == "base"
                    else manifest["schema"]
                    if kind in ("digiroad", "overview")
                    else 1,
                    "bytes": manifest["archive"]["bytes"],
                    "sha256": manifest["archive"]["sha256"],
                    **(
                        {"delivered": manifest["delivered"]}
                        if kind == "hillshade"
                        else {}
                    ),
                    **(
                        {
                            "condition_retrieved": condition_retrieved(manifest),
                            "base_sha256": archive_info(CACHE)["archive"]["sha256"],
                        }
                        if kind == "digiroad"
                        else {}
                    ),
                }
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
        else:
            version = manifest["archive"]["sha256"]
            supplied = self.headers.get("If-Match")
            if (supplied is not None and supplied != f'"{version}"') or (
                supplied is None and managed_marker(cache.parent, kind).exists()
            ):
                self.send_error(412)
                return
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
            self.send_header("ETag", f'"{version}"')
        self._write(body)

    def _pavement(self, name: str) -> None:
        root = CACHE.parent / "pavement"
        rows = pavement_source.snapshot_rows(root)
        if name == "pavement-status":
            self._json(
                {
                    "schema": 1,
                    "families": [
                        {"kind": row["kind"], "active": row["active"]} for row in rows
                    ],
                }
            )
            return
        kind = PAVEMENT_KINDS[name]
        selected = next(row["active"] for row in rows if row["kind"] == kind)
        if selected is None:
            self.send_error(404)
            return
        if self.headers.get("If-Match") != f'"{selected["data_version"]}"':
            self.send_error(412)
            return
        try:
            body = pavement_source.read_snapshot(
                pavement_source.snapshot_path(root, kind, selected["year"]),
                kind,
                selected["year"],
            )
        except (OSError, ValueError, TypeError, RecursionError, OverflowError):
            self.send_error(404)
            return
        # A concurrent publication may have replaced the file after status lookup.
        if hashlib.sha256(body).hexdigest() != selected["data_version"]:
            self.send_error(412)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self._write(body)

    def _condition_estimate(self) -> None:
        try:
            if any(
                recovery_pending(CACHE.parent, kind)
                for kind in ("base", "digiroad", "overview")
            ):
                raise ValueError("Package recovery required")
            overview = archive_info(OVERVIEW_CACHE, "overview")
            digiroad = archive_info(DIGIROAD_CACHE, "digiroad")
            base = archive_info(CACHE)
            check_base(overview, base, "overview")
            check_osm_source(digiroad, base)
            if (
                overview["schema"] != 2
                or digiroad["schema"] != 2
                or overview["digiroad_sha256"] != digiroad["archive"]["sha256"]
            ):
                raise ValueError("Incompatible condition references")
            version = overview["archive"]["sha256"]
            if self.headers.get("If-Match") != f'"{version}"':
                self.send_error(412)
                return
            root = CACHE.parent / "pavement"
            generations = condition_generations(root)
            # Gravel conversion coverage is needed to rule out contradictions.
            road_years = {year for kind, year, _ in generations if kind == "roads"}
            gravel_years = {year for kind, year, _ in generations if kind == "gravel"}
            if not road_years or not road_years <= gravel_years:
                self.send_error(404)
                return
            body = estimated_condition_payload(
                OVERVIEW_CACHE / "overview.zip",
                version,
                root,
                generations,
                datetime.now(ZoneInfo("Europe/Helsinki")).date(),
            )
            # Source publication is atomic but not blocked by a long calculation.
            # Do not send an estimate from a superseded generation.
            if condition_generations(root) != generations:
                self.send_error(412)
                return
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            RecursionError,
            OverflowError,
            zipfile.BadZipFile,
        ):
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self._write(body)

    def _overview(self, name: str) -> None:
        try:
            if any(
                recovery_pending(CACHE.parent, kind) for kind in ("base", "overview")
            ):
                raise PackageFailure("recovery", "Package recovery required")
            manifest = archive_info(OVERVIEW_CACHE, "overview")
            base = archive_info(CACHE)
            check_base(manifest, base, "overview")
            try:
                if recovery_pending(CACHE.parent, "digiroad"):
                    raise PackageFailure("recovery", "Package recovery required")
                digiroad = archive_info(DIGIROAD_CACHE, "digiroad")
                check_osm_source(digiroad, base)
                condition = manifest["digiroad_sha256"] == digiroad["archive"]["sha256"]
            except (OSError, ValueError, KeyError, TypeError):
                condition = False
            if name == "overview-status":
                body = json.dumps(
                    {
                        "region": "finland",
                        "schema": manifest["schema"],
                        "sha256": manifest["archive"]["sha256"],
                        "base_sha256": manifest["base_sha256"],
                        "condition_estimate": condition
                        and manifest["schema"] == 2
                        and digiroad["schema"] == 2,
                        "digiroad_sha256": manifest["digiroad_sha256"],
                        "barriers": True,
                        "condition": condition,
                    }
                ).encode()
                content_type = "application/json"
            else:
                version = manifest["archive"]["sha256"]
                supplied = self.headers.get("If-Match")
                if (supplied is not None and supplied != f'"{version}"') or (
                    supplied is None
                    and managed_marker(OVERVIEW_CACHE.parent, "overview").exists()
                ):
                    self.send_error(412)
                    return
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


def initialize_packages(cache_root: Path, source: Path) -> None:
    """Adopt existing archives; only an unused installation auto-imports staging."""
    recover_package_changes(cache_root)
    # Once any map package has been selected, restarting (including after a
    # backup restore) is never an implicit instruction to acquire another.
    managed = any(
        managed_marker(cache_root, kind).exists()
        or managed_marker(cache_root, kind).is_symlink()
        for kind in PACKAGE_DIRECTORIES
    )
    existing = any(
        (cache_root / directory).exists() or (cache_root / directory).is_symlink()
        for directory in PACKAGE_DIRECTORIES.values()
    )
    initial_import = (
        not managed
        and not existing
        and not any(recovery_pending(cache_root, kind) for kind in PACKAGE_DIRECTORIES)
    )
    for kind, directory in PACKAGE_DIRECTORIES.items():
        cache = cache_root / directory
        marker = managed_marker(cache_root, kind)
        if marker.exists() or marker.is_symlink() or recovery_pending(cache_root, kind):
            continue
        try:
            if initial_import:
                base = (
                    archive_info(cache_root / PACKAGE_DIRECTORIES["base"])
                    if kind in ("digiroad", "overview")
                    else None
                )
                if install_once(source, cache, kind, base):
                    label = "Finland basemap" if kind == "base" else kind
                    print(
                        f"TrackAtlas {label} installed and checksum verified.",
                        flush=True,
                    )
            if cache.exists():
                manifest = archive_info(cache, kind)
                write_selection(cache_root, kind, manifest["archive"]["sha256"])
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            RecursionError,
            zipfile.BadZipFile,
        ) as error:
            print(f"TrackAtlas {kind} unavailable: {type(error).__name__}.", flush=True)


def evidence_file(directory: Path, filename: str) -> dict[str, Any]:
    """Record identity and full digest of a fixed, public regular file."""
    try:
        dir_fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return {"state": "missing"}
    try:
        try:
            fd = os.open(
                filename, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd
            )
        except FileNotFoundError:
            return {"state": "missing"}
        with os.fdopen(fd, "rb") as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode):
                raise ValueError("Expected public regular file")
            digest = hashlib.sha256()
            while chunk := stream.read(1024 * 1024):
                digest.update(chunk)
            after = os.fstat(stream.fileno())
            if (
                before.st_size != after.st_size
                or before.st_mtime_ns != after.st_mtime_ns
                or before.st_ctime_ns != after.st_ctime_ns
            ):
                raise ValueError("File changed during evidence collection")
            return {
                "state": "present",
                "bytes": before.st_size,
                "allocated_bytes": before.st_blocks * 512,
                "inode": before.st_ino,
                "mtime_ns": before.st_mtime_ns,
                "sha256": digest.hexdigest(),
            }
    finally:
        os.close(dir_fd)


def acceptance_evidence(cache_root: Path, selection: str) -> dict[str, Any]:
    """Explicit, read-only diagnostic; never opens private or arbitrary paths."""
    countries = selection.split("-")
    if countries != sorted(set(countries)) or not set(countries) <= {
        "estonia",
        "finland",
        "norway",
        "sweden",
    }:
        raise ValueError("Invalid graph selection")
    if cache_root.is_symlink():
        raise ValueError("Invalid public cache")
    files = {}
    for kind, directory in PACKAGE_DIRECTORIES.items():
        for prefix in (directory, f".previous-{kind}"):
            for name in PACKAGE_FILES[kind]:
                files[f"{prefix}/{name}"] = evidence_file(cache_root / prefix, name)
    for prefix in (selection, f".graph-previous-{selection}"):
        for name in (
            "valhalla_tiles.tar",
            "valhalla.json",
            "selected.osm.pbf",
            "finland-latest.osm.pbf",
            "graph-source.sha256",
        ):
            files[f"{prefix}/{name}"] = evidence_file(cache_root / prefix, name)
    inventory = package_inventory(cache_root)
    return {
        "evidence_version": 1,
        "graph_selection": selection,
        "files": files,
        "packages": inventory["packages"],
        "free_bytes": inventory["free_bytes"],
    }


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--evidence":
        print(json.dumps(acceptance_evidence(CACHE.parent, sys.argv[2]), indent=2))
        raise SystemExit(0)
    if len(sys.argv) != 1:
        raise SystemExit("Usage: public_map.py [--evidence COUNTRY-SELECTION]")
    MANAGEMENT_KEY = load_management_key(Path("/data/options.json"))
    try:
        options = json.loads(Path("/data/options.json").read_text(encoding="utf-8"))
        if options.get("map_catalog_auto_refresh") is True:
            key = catalog_public_key(options.get("map_catalog_public_key", ""))
            SIGNED_CATALOG = SignedCatalog(
                options.get("map_catalog_origin"), key, Path("/data")
            )
            Thread(target=SIGNED_CATALOG.run, daemon=True).start()
        pin = options.get("map_catalog_sha256", "")
        if SIGNED_CATALOG is None and isinstance(pin, str) and SHA256.fullmatch(pin):
            CATALOG_ORIGIN = catalog_origin(options.get("map_catalog_origin"))
            CATALOG_PIN = pin
    except (OSError, ValueError, AttributeError, TypeError):
        CATALOG_CONFIG_INVALID = True
        print(
            "TrackAtlas catalog configuration invalid: check map_catalog_sha256 "
            "and map_catalog_origin (HTTPS origin without path).",
            flush=True,
        )
    try:
        version_line = re.search(
            r"^version:\s*[\"\']?(v?\d+\.\d+\.\d+)[\"\']?\s*$",
            Path("/trackatlas-app-config.yaml").read_text(),
            re.MULTILINE,
        )
        APP_VERSION = version_line.group(1) if version_line else None
    except OSError:
        APP_VERSION = None
    initialize_packages(CACHE.parent, IMPORT)
    ThreadingHTTPServer(("127.0.0.1", 8003), Handler).serve_forever()
