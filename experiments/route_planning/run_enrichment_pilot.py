"""RP02.3a public regional source acquisition and offline reconciliation.

Run on the development host; no private data, HA service or production changes.
"""

import argparse
import json
import shutil
import subprocess
import tempfile
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlencode, urljoin, urlsplit
from urllib.request import Request, urlopen

from experiments.route_planning.road_enrichment import (
    BOUNDS,
    RegionCapacityError,
    reconcile,
)
from experiments.route_planning.run_country_map import file_sha256

BASE = "https://avoinapi.vaylapilvi.fi/vaylatiedot/ogc/features/v1/collections/"
SOURCES = {
    "surface": "digiroad:dr_paallystetty_tie",
    "width": "digiroad:dr_leveys",
    "seasonal": "digiroad:dr_kelirikko",
    "condition": "tiestotiedot:paallysteiden_kunto",
    "gravel_class": "tiestotiedot:soratieluokka",
    "frost_inventory": "tiestotiedot:sorateiden_kelirikko",
}
MAX_BYTES = 16 * 1024 * 1024
MAX_FEATURES = 100_000
MAX_COLLECTION_BYTES = 64 * 1024 * 1024
MAX_PAGES = 100
BBOX = ",".join(map(str, BOUNDS))
# GeoServer can describe its default longitude/latitude GeoJSON with older
# EPSG:4326 names. Validate coordinate order separately from the query extent.
WGS84_NAMES = {
    "CRS84",
    "CRS:84",
    "OGC:CRS84",
    "URN:OGC:DEF:CRS:OGC::CRS84",
    "URN:OGC:DEF:CRS:OGC:1.3:CRS84",
    "HTTP://WWW.OPENGIS.NET/DEF/CRS/OGC/1.3/CRS84",
    "HTTP://WWW.OPENGIS.NET/DEF/CRS/OGC/0/CRS84",
    "EPSG:4326",
    "URN:OGC:DEF:CRS:EPSG::4326",
    "URN:OGC:DEF:CRS:EPSG:6.6:4326",
    "HTTP://WWW.OPENGIS.NET/DEF/CRS/EPSG/0/4326",
}


def read_json(url: str) -> dict:
    request = Request(
        url,
        headers={
            "Accept": "application/geo+json, application/json",
            "User-Agent": "TrackAtlas-public-data-pilot",
        },
    )
    with urlopen(request, timeout=60) as response:
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Public data response exceeded size limit")
    result = json.loads(raw)
    if not isinstance(result, dict):
        raise ValueError("Expected JSON object")
    return result


def page_url(base: str, link: str, bounds: tuple = BOUNDS) -> str:
    """Restrict pagination to the same fixed public collection and bbox."""
    target = urljoin(base, link)
    parsed, original = urlsplit(target), urlsplit(base)
    bbox = parse_qs(parsed.query).get("bbox", [])
    try:
        same_bbox = len(bbox) == 1 and tuple(map(float, bbox[0].split(","))) == bounds
    except ValueError:
        same_bbox = False
    if (
        parsed.scheme != "https"
        or parsed.netloc != original.netloc
        or unquote(parsed.path) != unquote(original.path)
        or not same_bbox
    ):
        raise ValueError("Unexpected pagination URL")
    return target


def declared_crs(page: dict) -> str | None:
    """Accept only known longitude/latitude GeoJSON declarations."""
    if "crs" not in page:
        return None  # RFC 7946 GeoJSON uses WGS84 longitude/latitude.
    crs = page["crs"]
    # GeoServer can explicitly return null CRS for an empty collection.
    # There are no coordinates to interpret; nonempty responses still need
    # a supported CRS. Pagination/completeness are checked by the caller.
    if crs is None and page.get("features") == []:
        returned = page.get("numberReturned", 0)
        if type(returned) is not int or returned != 0:
            raise ValueError("Inconsistent empty collection feature count")
        return None
    if isinstance(crs, dict) and crs.get("type") == "name":
        properties = crs.get("properties")
        if isinstance(properties, dict):
            name = properties.get("name")
            if isinstance(name, str) and name.upper() in WGS84_NAMES:
                return name
    raise ValueError(f"Unexpected coordinate reference system: {str(crs)[:300]}")


def validate_geometry(geometry: dict | None, bounds: tuple = BOUNDS) -> bool | None:
    """Validate WGS84 coordinates and report bbox overlap (None for null geometry)."""
    if geometry is None:
        return
    depths = {
        "Point": 0,
        "MultiPoint": 1,
        "LineString": 1,
        "MultiLineString": 2,
        "Polygon": 2,
        "MultiPolygon": 3,
    }
    if not isinstance(geometry, dict) or geometry.get("type") not in depths:
        raise ValueError("Unsupported source geometry")
    positions = [geometry.get("coordinates")]
    for _ in range(depths[geometry["type"]]):
        if not all(isinstance(item, list) for item in positions):
            raise ValueError("Invalid source geometry coordinates")
        positions = [child for item in positions for child in item]
    west, south, east, north = 180.0, 90.0, -180.0, -90.0
    if not positions:
        raise ValueError("Empty source geometry")
    for position in positions:
        if (
            not isinstance(position, list)
            or len(position) < 2
            or any(type(value) not in (int, float) for value in position[:2])
        ):
            raise ValueError("Invalid source geometry position")
        lon, lat = position[:2]
        if not (-180 <= lon <= 180 and -90 <= lat <= 90):
            raise ValueError("Expected finite WGS84 longitude/latitude coordinates")
        # A deliberately broad envelope around Finland detects reversed axes
        # even for features beyond the pilot rectangle. It is not a clip area.
        if 58 <= lon <= 72 and 18 <= lat <= 33:
            raise ValueError(f"Possible reversed CRS axes: {lon}, {lat}")
        west, south = min(west, lon), min(south, lat)
        east, north = max(east, lon), max(north, lat)
    # A provider may select features using a larger projected bounding box.
    # Retain those observations for provenance; reconciliation clips lines.
    return not (
        east < bounds[0] or north < bounds[1] or west > bounds[2] or south > bounds[3]
    )


def fetch_collection(
    collection: str, output: Path, bounds: tuple = BOUNDS, *, page_delay: float = 0
) -> dict:
    base = BASE + quote(collection, safe=":") + "/items"
    url = (
        base
        + "?"
        + urlencode(
            {
                "bbox": ",".join(map(str, bounds)),
                "limit": 1000,
                "f": "application/geo+json",
            }
        )
    )
    features = []
    seen_urls = set()
    seen_ids = set()
    crs_names = []
    geometry_counts = {"bbox_overlap": 0, "outside_bbox": 0, "null_geometry": 0}
    expected = None
    total_bytes = 0
    for _ in range(MAX_PAGES):
        if url in seen_urls:
            raise ValueError("Repeated pagination URL")
        seen_urls.add(url)
        if page_delay:
            time.sleep(page_delay)
        page = read_json(url)
        total_bytes += len(json.dumps(page).encode())
        if total_bytes > MAX_COLLECTION_BYTES:
            raise RegionCapacityError("Public collection exceeded size limit")
        if page.get("type") != "FeatureCollection" or not isinstance(
            page.get("features"), list
        ):
            raise ValueError("Expected GeoJSON FeatureCollection")
        # The default OGC API Features response is CRS84; never guess a
        # transformation from an unexpected CRS or swap axes silently.
        name = declared_crs(page)
        if name not in crs_names:
            crs_names.append(name)
        matched = page.get("numberMatched")
        if type(matched) is int:
            if expected is not None and matched != expected:
                raise ValueError("Collection changed during downloading")
            expected = matched
        for feature in page["features"]:
            identifier = feature.get("id")
            if identifier is None or identifier in seen_ids:
                raise ValueError("Missing or repeated source feature ID")
            seen_ids.add(identifier)
            if not isinstance(feature.get("properties"), dict):
                raise ValueError("Missing source properties")
            overlaps = validate_geometry(feature.get("geometry"), bounds)
            if overlaps is None:
                geometry_counts["null_geometry"] += 1
            elif overlaps:
                geometry_counts["bbox_overlap"] += 1
            else:
                geometry_counts["outside_bbox"] += 1
            features.append(feature)
        if len(features) > MAX_FEATURES:
            raise RegionCapacityError("Public pilot feature limit exceeded")
        next_links = [
            link["href"] for link in page.get("links", []) if link.get("rel") == "next"
        ]
        if not next_links:
            if expected is not None and expected != len(features):
                raise ValueError("Incomplete collection")
            if expected is None and len(page["features"]) >= 1000:
                raise ValueError("Collection completeness cannot be verified")
            output.write_text(
                json.dumps(
                    {"type": "FeatureCollection", "features": features},
                    ensure_ascii=False,
                )
            )
            return {
                "collection": collection,
                "query": base,
                "bbox": bounds,
                "declared_crs": crs_names,
                "retrieved_at": datetime.now(UTC).isoformat(),
                "features": len(features),
                "geometry_counts": geometry_counts,
                "bytes": output.stat().st_size,
                "sha256": file_sha256(output),
            }
        if len(next_links) != 1 or not page["features"]:
            raise ValueError("Invalid collection pagination")
        url = page_url(base, next_links[0], bounds)
    raise RegionCapacityError("Public pilot page limit exceeded")


def extract_osm(source: Path, cache: Path) -> None:
    # Same Osmium installation approach as RP01; public source mounted read-only.
    subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--memory",
            "4g",
            "--volume",
            f"{source}:/input/finland.osm.pbf:ro",
            "--volume",
            f"{cache}:/data",
            "debian:bookworm-slim",
            "sh",
            "-ec",
            "apt-get update && apt-get install -y --no-install-recommends osmium-tool; "
            f"osmium extract --strategy=complete_ways -b {BBOX} "
            "/input/finland.osm.pbf -o /data/region.osm.pbf; "
            "osmium tags-filter /data/region.osm.pbf w/highway -o /data/roads.osm.pbf; "
            "osmium export /data/roads.osm.pbf --geometry-types=linestring "
            "--add-unique-id=type_id --show-errors --stop-on-error "
            "-o /data/roads.geojson",
        ],
        check=True,
    )


def reuse_downloads(previous: Path, cache: Path, source_hash: str) -> dict:
    """Copy verified public downloads into a fresh pilot without network requests."""
    manifest = json.loads((previous / "sources.json").read_text())
    if manifest["bbox"] != list(BOUNDS) or manifest["osm_source_sha256"] != source_hash:
        raise ValueError("Previous pilot used different bounds or OSM input")
    saved_sources = manifest["sources"]
    if not saved_sources or not set(saved_sources).issubset(SOURCES):
        raise ValueError("Previous pilot has no usable source manifest")
    for name, metadata in saved_sources.items():
        original = previous / "map_cache" / f"{name}.geojson"
        if (
            metadata["collection"] != SOURCES[name]
            or metadata["bbox"] != list(BOUNDS)
            or original.stat().st_size != metadata["bytes"]
            or metadata["bytes"] > MAX_COLLECTION_BYTES
            or file_sha256(original) != metadata["sha256"]
        ):
            raise ValueError(f"Previous pilot source verification failed: {name}")
        destination = cache / original.name
        shutil.copyfile(original, destination)
        if file_sha256(destination) != metadata["sha256"]:
            raise ValueError(f"Copied pilot source verification failed: {name}")
        print(f"Reused regional {name}: {metadata['features']} features", flush=True)
    manifest["reused_downloads"] = True
    return manifest


def run(source: Path, work: Path, previous: Path | None = None) -> None:
    cache = work / "map_cache"
    cache.mkdir()
    started = time.monotonic()
    manifest = {
        "status": "pilot-not-validated",
        "source_notes": {
            "digiroad": "Vaylavirasto API snapshot; updates ended 2026-09-18; "
            "not verified identical to Fintraffic release 2/2026",
            "condition": "Provider metadata: status as of 2025-12-31",
            "license_review": "Candidate public data; no redistribution",
            "osm_license": "ODbL 1.0; OpenStreetMap contributors",
        },
        "bbox": BOUNDS,
        "osm_source_sha256": file_sha256(source),
        "sources": {},
        "errors": {},
    }
    if previous is not None:
        manifest = reuse_downloads(previous, cache, manifest["osm_source_sha256"])
    else:
        for name, collection in SOURCES.items():
            path = cache / f"{name}.geojson"
            print(f"Downloading regional {name}: {collection}", flush=True)
            try:
                metadata = fetch_collection(collection, path)
                manifest["sources"][name] = metadata
                counts = metadata["geometry_counts"]
                print(
                    f"  {metadata['features']} features "
                    f"({counts['bbox_overlap']} bbox overlap, "
                    f"{counts['outside_bbox']} outside bbox, "
                    f"{counts['null_geometry']} without geometry)",
                    flush=True,
                )
            except (OSError, ValueError, KeyError) as error:
                manifest["errors"][name] = str(error)
                print(f"  Unavailable: {error}", flush=True)
    (work / "sources.json").write_text(json.dumps(manifest, indent=2))
    layers = {
        name: json.loads((cache / f"{name}.geojson").read_text())["features"]
        for name in manifest["sources"]
    }
    if not layers:
        raise RuntimeError("No supplemental layer downloaded; see sources.json")
    print("Extracting public OSM roads", flush=True)
    extract_osm(source, cache)
    roads = json.loads((cache / "roads.geojson").read_text())["features"]
    print(f"Reconciling {len(roads)} OSM features", flush=True)
    report, features = reconcile(roads, layers)
    # Inspect actual API fields and class distributions before any UI mapping.
    field_profiles = {}
    for name, items in layers.items():
        fields = Counter(key for item in items for key in item["properties"])
        field_profiles[name] = {"fields_present": dict(fields)}
        for field in ("arvo", "kunto_lk", "kunto_lk_nro", "soratieluokka"):
            if field in fields:
                counts = Counter(str(item["properties"].get(field)) for item in items)
                field_profiles[name][field] = dict(counts.most_common(30))
    report["source_fields"] = field_profiles
    artifact = cache / "candidate.geojson"
    artifact.write_text(
        json.dumps(
            {"type": "FeatureCollection", "features": features}, ensure_ascii=False
        )
    )
    report.update(
        {
            "elapsed_seconds": round(time.monotonic() - started, 1),
            "cache_bytes": sum(
                item.stat().st_size for item in cache.iterdir() if item.is_file()
            ),
            "candidate_sha256": file_sha256(artifact),
            "status": "unvalidated-pilot",
            "unavailable_layers": list(manifest["errors"]),
            "reused_downloads": previous is not None,
        }
    )
    (work / "report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    print(f"Pilot retained at {work}; no production map or routing changed.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "finland_pbf", type=Path, help="Existing public Geofabrik OSM extract"
    )
    parser.add_argument(
        "--reuse-sources",
        type=Path,
        help="Reuse verified public downloads from a previous pilot directory",
    )
    args = parser.parse_args()
    source = args.finland_pbf.resolve(strict=True)
    if (
        not source.is_file()
        or source.stat().st_size == 0
        or not source.name.endswith(".osm.pbf")
    ):
        parser.error("Provide a nonempty public .osm.pbf file")
    work = Path(tempfile.mkdtemp(prefix="trackatlas-rp02-enrichment.", dir=Path.home()))
    print(f"RP02.3a working directory: {work}", flush=True)
    run(source, work, args.reuse_sources)


if __name__ == "__main__":
    main()
