"""Bounded nationwide pavement snapshots from the fixed public WFS.

This module does not run on startup. A package operation must explicitly
request a collection and year. No user coordinates or credentials are sent.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import re
import shutil
import stat
import tempfile
import time
import xml.etree.ElementTree as ET
from collections.abc import Callable
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from threading import Event
from typing import Any
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

ENDPOINT = "https://avoinapi.vaylapilvi.fi/vaylatiedot/ows"
LICENSE = "https://creativecommons.org/licenses/by/4.0/"
FAMILIES = {
    "roads": "paallystystyot_tiet",
    "cycling": "paallystystyot_kavelyn_ja_pyorailyn_vaylat",
    "gravel": "paallystetty_tie_soratieksi",
}
MAX_BYTES = 32 * 1024 * 1024
MAX_PAGE_BYTES = 8 * 1024 * 1024
SPACE_RESERVE = 256 * 1024 * 1024
MAX_FEATURES = 30_000
MAX_POSITIONS = 500_000
PAGE_SIZE = 500
NUMERIC_FIELDS = {"fid", "tienumero", "ajorata", "aosa", "aet", "losa", "let"}
TEXT_FIELDS = {
    "nimi",
    "kaista",
    "kaistapituus",
    "kohteen_aloitus",
    "paallystys_valmis",
    "tiemerkinta_valmis",
    "kohde_valmis",
    "elinvoimakeskus_fi",
    "ely_fi",
    "maakunta_fi",
    "kunta_fi",
    "kohteen_aloitus_date",
    "paallystys_valmis_date",
    "tiemerkinta_valmis_date",
    "kohde_valmis_date",
    "aikataulu_paivitetty_viimeksi",
    "urakan_tunnus",
    "paallystetyomenetelma",
}
Fetch = Callable[..., bytes]


class RefreshCancelled(ValueError):
    """The operator cancelled a source refresh before publication."""


class RejectRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def source_fetch(cancel: Event) -> Fetch:
    """Provide one bounded connection budget for a complete explicit refresh."""
    deadline = time.monotonic() + 300
    opener = build_opener(ProxyHandler({}), RejectRedirect())

    def check() -> None:
        if cancel.is_set():
            raise RefreshCancelled("Refresh cancelled")
        if time.monotonic() >= deadline:
            raise TimeoutError("Source refresh timed out")

    def fetch(**params: str | int) -> bytes:
        check()
        query = urlencode({"service": "WFS", "version": "2.0.0", **params})
        request = Request(
            f"{ENDPOINT}?{query}",
            headers={
                "User-Agent": "TrackAtlas-pavement",
                "Accept-Encoding": "identity",
            },
        )
        with opener.open(
            request, timeout=min(20, deadline - time.monotonic())
        ) as response:
            result = bytearray()
            while True:
                check()
                # read1 avoids waiting to fill a large buffer on a slow server.
                chunk = response.read1(64 * 1024)
                if not chunk:
                    break
                result.extend(chunk)
                if len(result) > MAX_PAGE_BYTES:
                    raise ValueError("Source response exceeds limit")
            check()
            return bytes(result)

    return fetch


def xml_response(raw: bytes) -> ET.Element:
    # Reject DTDs/entities, including encodings that obscure ASCII declarations.
    if len(raw) > MAX_PAGE_BYTES:
        raise ValueError("Oversized WFS XML")
    decoded = raw.decode("utf-8-sig")
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)", decoded, re.I):
        raise ValueError("Unsupported WFS XML")
    try:
        return ET.fromstring(decoded)
    except ET.ParseError as error:
        raise ValueError("Invalid WFS XML") from error


def discover_layer(fetch: Fetch, kind: str, year: int) -> tuple[str, str]:
    if kind not in FAMILIES or type(year) is not int or not 2024 <= year <= 2099:
        raise ValueError("Unsupported pavement collection")
    prefix = f"hanketiedot:{FAMILIES[kind]}_"
    root = xml_response(fetch(request="GetCapabilities"))
    if root.tag.rsplit("}", 1)[-1] != "WFS_Capabilities":
        raise ValueError("Invalid WFS capabilities")
    matches = []
    for layer in root.findall(".//{*}FeatureType"):
        name = layer.findtext("{*}Name", "")
        title = layer.findtext("{*}Title", "")
        if re.fullmatch(re.escape(prefix) + r"[a-z0-9_]+", name) and re.search(
            rf"\b{year}\b", title
        ):
            matches.append((name, title))
    if len(matches) != 1:
        raise ValueError("Missing or ambiguous source collection year")
    return matches[0]


def feature_count(fetch: Fetch, layer: str) -> int:
    root = xml_response(fetch(request="GetFeature", typeNames=layer, resultType="hits"))
    if root.tag.rsplit("}", 1)[-1] != "FeatureCollection":
        raise ValueError("Invalid WFS count")
    count_text = root.attrib.get("numberMatched", "")
    if not re.fullmatch(r"[0-9]{1,6}", count_text):
        raise ValueError("Invalid WFS count")
    count = int(count_text)
    if not 0 < count <= MAX_FEATURES:
        raise ValueError("Empty or oversized source collection")
    return count


def validate_feature(feature: Any, layer: str) -> tuple[int, int]:
    if (
        not isinstance(feature, dict)
        or feature.get("type") != "Feature"
        or set(feature)
        - {"type", "id", "geometry", "properties", "geometry_name", "bbox"}
    ):
        raise ValueError("Invalid source feature")
    properties = feature.get("properties")
    if (
        not isinstance(properties, dict)
        or set(properties) - NUMERIC_FIELDS - TEXT_FIELDS
    ):
        raise ValueError("Unsupported pavement properties")
    for key in NUMERIC_FIELDS:
        value = properties.get(key)
        if value is not None and (
            type(value) is not int or not 0 <= value <= 2**53 - 1
        ):
            raise ValueError("Invalid numeric pavement property")
    for key in TEXT_FIELDS:
        value = properties.get(key)
        if value is not None and (not isinstance(value, str) or len(value) > 4096):
            raise ValueError("Invalid text pavement property")
    fid = properties.get("fid")
    if (
        fid is None
        or properties.get("tienumero") is None
        or feature.get("id") != f"{layer.split(':')[1]}.{fid}"
    ):
        raise ValueError("Invalid pavement identifier")
    geometry = feature.get("geometry")
    if not isinstance(geometry, dict) or set(geometry) != {"type", "coordinates"}:
        raise ValueError("Missing pavement geometry")
    coordinates = geometry.get("coordinates")
    lines: Any
    if geometry.get("type") == "LineString":
        lines = [coordinates]
    elif geometry.get("type") == "MultiLineString":
        lines = coordinates
    else:
        raise ValueError("Unsupported pavement geometry")
    if not isinstance(lines, list) or not lines:
        raise ValueError("Empty pavement geometry")
    positions = 0
    for line in lines:
        if not isinstance(line, list) or len(line) < 2:
            raise ValueError("Invalid pavement line")
        for point in line:
            if (
                not isinstance(point, list)
                or len(point) != 2
                or not all(type(value) in (int, float) for value in point)
                or not 18 <= point[0] <= 33
                or not 59 <= point[1] <= 71
            ):
                raise ValueError("Invalid Finnish WGS84 position")
            positions += 1
    return fid, positions


def encode(data: Any) -> bytes:
    return json.dumps(
        data, ensure_ascii=False, allow_nan=False, separators=(",", ":"), sort_keys=True
    ).encode()


def download_snapshot(fetch: Fetch, kind: str, year: int, cancel: Event) -> bytes:
    """Validate all pages before returning a self-contained, checksummed snapshot."""
    layer, title = discover_layer(fetch, kind, year)
    expected = feature_count(fetch, layer)
    features: list[dict[str, Any]] = []
    last_fid = -1
    positions = 0
    downloaded = 0
    while len(features) < expected:
        if cancel.is_set():
            raise RefreshCancelled("Refresh cancelled")
        raw = fetch(
            request="GetFeature",
            typeNames=layer,
            outputFormat="application/json",
            srsName="EPSG:4326",
            startIndex=len(features),
            count=PAGE_SIZE,
            sortBy="fid A",
        )
        downloaded += len(raw)
        if downloaded > MAX_BYTES:
            raise ValueError("Source collection exceeds byte limit")
        page = json.loads(raw)
        if not isinstance(page, dict) or page.get("type") != "FeatureCollection":
            raise ValueError("Invalid WFS page")
        crs = page.get("crs")
        if crs is not None and crs != {
            "type": "name",
            "properties": {"name": "urn:ogc:def:crs:EPSG::4326"},
        }:
            raise ValueError("Unexpected coordinate system")
        batch = page.get("features")
        if not isinstance(batch, list) or not 0 < len(batch) <= PAGE_SIZE:
            raise ValueError("Empty or oversized WFS page")
        for feature in batch:
            fid, point_count = validate_feature(feature, layer)
            positions += point_count
            if fid <= last_fid or positions > MAX_POSITIONS:
                raise ValueError("Unordered, duplicate or oversized source features")
            last_fid = fid
            features.append(feature)
        if len(features) > expected:
            raise ValueError("Source count changed")
    if (
        discover_layer(fetch, kind, year) != (layer, title)
        or feature_count(fetch, layer) != expected
    ):
        raise ValueError("Source collection changed during refresh")
    collection = {"type": "FeatureCollection", "features": features}
    metadata = {
        "schema": 1,
        "kind": kind,
        "year": year,
        "layer": layer,
        "title": title,
        "source": "Väylävirasto",
        "endpoint": ENDPOINT,
        "license": LICENSE,
        "retrieved_utc": datetime.now(timezone.utc).isoformat(),
        "feature_count": expected,
        "sha256": hashlib.sha256(encode(collection)).hexdigest(),
    }
    result = encode({**collection, "pavement": metadata})
    if len(result) > MAX_BYTES:
        raise ValueError("Encoded snapshot exceeds byte limit")
    if cancel.is_set():
        raise RefreshCancelled("Refresh cancelled")
    return result


def read_snapshot(path: Path, kind: str, year: int) -> bytes:
    """Verify local snapshot identity, contents and checksum before reuse."""
    if kind not in FAMILIES or type(year) is not int or not 2024 <= year <= 2099:
        raise ValueError("Unsupported pavement collection")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= MAX_BYTES:
            raise ValueError("Invalid local pavement file")
        payload = stream.read(MAX_BYTES + 1)
    if len(payload) != info.st_size:
        raise ValueError("Local pavement file changed")
    data = json.loads(payload)
    if not isinstance(data, dict) or set(data) != {"type", "features", "pavement"}:
        raise ValueError("Invalid local pavement snapshot")
    metadata = data.pop("pavement")
    if (
        not isinstance(metadata, dict)
        or metadata.get("schema") != 1
        or metadata.get("kind") != kind
        or metadata.get("year") != year
        or metadata.get("endpoint") != ENDPOINT
        or metadata.get("source") != "Väylävirasto"
        or metadata.get("license") != LICENSE
        or not isinstance(metadata.get("layer"), str)
        or not re.fullmatch(
            rf"hanketiedot:{FAMILIES[kind]}_[a-z0-9_]+", metadata["layer"]
        )
        or not isinstance(metadata.get("title"), str)
        or not re.search(rf"\b{year}\b", metadata["title"])
        or not isinstance(metadata.get("retrieved_utc"), str)
        or not isinstance(metadata.get("sha256"), str)
        or data.get("type") != "FeatureCollection"
        or not isinstance(data["features"], list)
        or not 0 < len(data["features"]) <= MAX_FEATURES
        or metadata.get("feature_count") != len(data["features"])
    ):
        raise ValueError("Invalid local pavement metadata")
    retrieved = datetime.fromisoformat(metadata["retrieved_utc"])
    if retrieved.tzinfo is None or retrieved.utcoffset() != timezone.utc.utcoffset(
        None
    ):
        raise ValueError("Invalid retrieval timestamp")
    if hashlib.sha256(encode(data)).hexdigest() != metadata["sha256"]:
        raise ValueError("Local pavement checksum mismatch")
    last_fid = -1
    positions = 0
    for feature in data["features"]:
        fid, count = validate_feature(feature, metadata["layer"])
        positions += count
        if fid <= last_fid or positions > MAX_POSITIONS:
            raise ValueError("Invalid local pavement feature order or size")
        last_fid = fid
    return payload


def atomic_write(path: Path, payload: bytes) -> None:
    """Leave the previous file intact until a complete staged file is durable."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, filename = tempfile.mkstemp(prefix=".pavement-", dir=path.parent)
    temporary = Path(filename)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        temporary.unlink(missing_ok=True)


def refresh_snapshot(
    root: Path,
    kind: str,
    year: int,
    cancel: Event,
    fetch: Fetch | None = None,
    before_publish: Callable[[], None] | None = None,
) -> Path:
    """Publish one independent family/year; keep all accepted other years."""
    payload = download_snapshot(fetch or source_fetch(cancel), kind, year, cancel)
    target = root / kind / f"{year}.geojson"
    if cancel.is_set():
        raise RefreshCancelled("Refresh cancelled")
    target.parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(target.parent).free < SPACE_RESERVE + 2 * MAX_BYTES:
        raise OSError("Insufficient pavement cache space")
    if before_publish is not None:
        before_publish()
    if target.exists() or target.is_symlink():
        previous = read_snapshot(target, kind, year)
        atomic_write(target.with_suffix(".previous"), previous)
    if cancel.is_set():
        raise RefreshCancelled("Refresh cancelled")
    atomic_write(target, payload)
    return target


def current_year() -> int:
    """Collection aliases follow Finland's calendar, not UTC."""
    from zoneinfo import ZoneInfo

    return datetime.now(ZoneInfo("Europe/Helsinki")).year


def snapshot_path(root: Path, kind: str, year: int) -> Path:
    if (
        kind not in FAMILIES
        or type(year) is not int
        or not 2024 <= year <= current_year()
    ):
        raise ValueError("Unsupported pavement collection")
    return root / kind / f"{year}.geojson"


def snapshot_info(path: Path, kind: str, year: int) -> dict[str, Any]:
    """Describe only verified local data; never fetch from the source here."""
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode):
            return {"state": "invalid", "year": year}
        return dict(
            _snapshot_info(
                path,
                kind,
                year,
                info.st_ino,
                info.st_size,
                info.st_mtime_ns,
                info.st_ctime_ns,
            )
        )
    except FileNotFoundError:
        return {"state": "missing", "year": year}
    except (OSError, ValueError, TypeError, RecursionError, OverflowError):
        return {"state": "invalid", "year": year}


@lru_cache(maxsize=32)
def _snapshot_info(
    path: Path, kind: str, year: int, inode: int, size: int, mtime: int, ctime: int
) -> dict[str, Any]:
    """Cache only small verified metadata, keyed by local file identity."""
    payload = read_snapshot(path, kind, year)
    metadata = json.loads(payload)["pavement"]
    return {
        "state": "installed",
        "year": year,
        "data_version": hashlib.sha256(payload).hexdigest(),
        "archive_bytes": len(payload),
        "retrieved_utc": metadata["retrieved_utc"],
        "feature_count": metadata["feature_count"],
    }


def snapshot_rows(root: Path) -> list[dict[str, Any]]:
    """One independent family, with separate current and historical years."""
    year = current_year()
    rows = []
    for kind in FAMILIES:
        years = {year, year - 1}
        for path in (root / kind).glob("*.geojson"):
            if re.fullmatch(r"20\d{2}", path.stem) and 2024 <= int(path.stem) <= year:
                years.add(int(path.stem))
        entries = []
        for source_year in sorted(years, reverse=True):
            if source_year < 2024:
                continue
            path = snapshot_path(root, kind, source_year)
            entry = snapshot_info(path, kind, source_year)
            previous = snapshot_info(path.with_suffix(".previous"), kind, source_year)
            if previous["state"] == "installed":
                entry["previous"] = previous
            try:
                attempt_path = path.with_suffix(".attempt")
                fd = os.open(attempt_path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                with os.fdopen(fd, "rb") as stream:
                    info = os.fstat(stream.fileno())
                    if not stat.S_ISREG(info.st_mode) or info.st_size > 2048:
                        raise ValueError("Invalid attempt record")
                    attempt = json.loads(stream.read(2049))
                if (
                    isinstance(attempt, dict)
                    and set(attempt) == {"state", "at"}
                    and attempt["state"]
                    in ("failed", "cancelled", "succeeded", "running")
                    and isinstance(attempt["at"], str)
                    and len(attempt["at"]) <= 64
                ):
                    entry["attempt"] = attempt
            except (OSError, ValueError, TypeError, RecursionError):
                pass
            entries.append(entry)
        active = next(
            (entry for entry in entries if entry["state"] == "installed"), None
        )
        rows.append({"kind": kind, "years": entries, "active": active})
    return rows


def record_attempt(path: Path, state: str) -> None:
    atomic_write(
        path.with_suffix(".attempt"),
        encode({"state": state, "at": datetime.now(timezone.utc).isoformat()}),
    )


def change_snapshot(
    root: Path,
    kind: str,
    year: int,
    action: str,
    expected_current: str | None,
    cancel: Event,
    expected_candidate: str | None = None,
    before_publish: Callable[[], None] | None = None,
) -> None:
    """Apply a version-checked explicit operation under the companion writer gate."""
    path = snapshot_path(root, kind, year)
    info = snapshot_info(path, kind, year)
    if info["state"] == "invalid" or info.get("data_version") != expected_current:
        raise ValueError("Local pavement version changed or is invalid")
    if action == "source_refresh":
        record_attempt(path, "running")
        try:
            refresh_snapshot(root, kind, year, cancel, before_publish=before_publish)
        except RefreshCancelled:
            record_attempt(path, "cancelled")
            raise
        except (
            OSError,
            ValueError,
            TypeError,
            RecursionError,
            OverflowError,
            http.client.HTTPException,
        ):
            record_attempt(path, "failed")
            raise
        record_attempt(path, "succeeded")
    elif action == "source_remove":
        if info["state"] != "installed":
            raise ValueError("Pavement snapshot not installed")
        path.with_suffix(".previous").unlink(missing_ok=True)
        path.with_suffix(".attempt").unlink(missing_ok=True)
        path.unlink()
    elif action == "source_restore":
        previous = read_snapshot(path.with_suffix(".previous"), kind, year)
        if (
            info["state"] != "installed"
            or hashlib.sha256(previous).hexdigest() != expected_candidate
        ):
            raise ValueError("Pavement recovery version changed")
        # Keep the retained snapshot intact until replacement succeeds.
        atomic_write(path, previous)
        path.with_suffix(".previous").unlink(missing_ok=True)
    else:
        raise ValueError("Unsupported pavement operation")
