"""RP02.3a nationwide public-data experiment; resumable, bounded local batches.

This produces candidate shards and coverage reports, not a production map.
Only public input files and fixed public geographic queries are used.
"""

import argparse
import fcntl
import gzip
import json
import resource
import shutil
import sqlite3
import subprocess
import sys
import time
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from experiments.route_planning.road_enrichment import (
    ROAD_TYPES,
    RegionCapacityError,
    reconcile,
)
from experiments.route_planning.run_enrichment_pilot import (
    MAX_COLLECTION_BYTES,
    SOURCES,
    fetch_collection,
    file_sha256,
    validate_geometry,
)

HERE = Path(__file__).resolve().parent
# Covers the verified Finland PBF extent, with room for border geometry.
BOUNDS = (19.0, 59.0, 32.0, 70.25)
HALO = 0.001  # At Finland's latitudes this exceeds the 10 m reciprocal search.
MIN_FREE_BYTES = 10_000_000_000
MAX_ROAD_BYTES = 64 * 1024 * 1024
PAGE_DELAY = 0.5
SAMPLE_REGIONS = {(24.5, 60.0), (24.5, 60.75), (27.0, 68.75)}


def regions():
    """Fixed half-degree by quarter-degree geographic cells."""
    for y in range(236, 281):
        for x in range(38, 64):
            yield (x / 2, y / 4, (x + 1) / 2, (y + 1) / 4)


def region_id(bounds):
    return "_".join(str(value) for value in bounds)


def padded(bounds):
    return tuple(
        round(value + offset, 6)
        for value, offset in zip(bounds, (-HALO, -HALO, HALO, HALO), strict=True)
    )


def write_json(path: Path, data: dict) -> None:
    partial = path.with_suffix(path.suffix + ".tmp")
    partial.write_text(json.dumps(data, indent=2) + "\n")
    partial.replace(path)


def file_record(path: Path) -> dict:
    return {"bytes": path.stat().st_size, "sha256": file_sha256(path)}


def verify_file(path: Path, record: dict) -> None:
    if not path.is_file() or file_record(path) != {
        "bytes": record["bytes"],
        "sha256": record["sha256"],
    }:
        raise ValueError(f"Cached artifact verification failed: {path}")


def build_road_index(sequence: Path, destination: Path) -> int:
    """Stream one Osmium export into a disk-backed bounding-box index."""
    building = destination.with_suffix(".building")
    building.unlink(missing_ok=True)
    count = 0
    with closing(sqlite3.connect(building)) as conn, conn:
        conn.executescript("""
            CREATE TABLE roads (id INTEGER PRIMARY KEY, osm_id TEXT UNIQUE NOT NULL,
                geojson TEXT NOT NULL, eligible INTEGER NOT NULL);
            CREATE VIRTUAL TABLE extent USING rtree(id, west, east, south, north);
        """)
        with sequence.open("rb") as stream:
            for raw in stream:
                if len(raw) > MAX_ROAD_BYTES:
                    raise ValueError("Oversized OSM road feature")
                feature = json.loads(raw.lstrip(b"\x1e"))
                geometry = feature["geometry"]
                if geometry["type"] != "LineString":
                    raise ValueError("Expected OSM line geometry")
                validate_geometry(geometry, BOUNDS)
                points = geometry["coordinates"]
                if len(points) < 2:
                    raise ValueError("Invalid OSM line")
                west, east = min(p[0] for p in points), max(p[0] for p in points)
                south, north = min(p[1] for p in points), max(p[1] for p in points)
                if not (
                    BOUNDS[0] <= west <= east < BOUNDS[2]
                    and BOUNDS[1] <= south <= north < BOUNDS[3]
                ):
                    raise ValueError("OSM road outside Finland processing extent")
                highway = feature["properties"].get("highway")
                count += 1
                conn.execute(
                    "INSERT INTO roads VALUES (?, ?, ?, ?)",
                    (
                        count,
                        feature["id"],
                        json.dumps(feature, separators=(",", ":")),
                        int(highway in ROAD_TYPES),
                    ),
                )
                conn.execute(
                    "INSERT INTO extent VALUES (?, ?, ?, ?, ?)",
                    (
                        count,
                        west,
                        east,
                        south,
                        north,
                    ),
                )
                if count % 100_000 == 0:
                    conn.commit()
                    print(f"Indexed {count:,} OSM lines", flush=True)
        if count == 0:
            raise ValueError("Empty OSM road export")
    building.replace(destination)
    return count


def extract_index(source: Path, cache: Path) -> dict:
    """One nationwide export, not hundreds of scans of the national PBF."""
    sequence = cache / "roads.geojsonseq"
    index = cache / "roads.sqlite"
    manifest = cache / "index.json"
    if manifest.exists():
        record = json.loads(manifest.read_text())
        verify_file(index, record)
        print(f"Reusing verified OSM index: {record['features']:,} lines", flush=True)
        return record
    sequence.unlink(missing_ok=True)
    (cache / "locations.dat").unlink(missing_ok=True)
    (cache / "roads.osm.pbf").unlink(missing_ok=True)
    print("Exporting nationwide OSM highways once (Docker, 4 GB limit)", flush=True)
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
            "osmium tags-filter /input/finland.osm.pbf w/highway "
            "-o /data/roads.osm.pbf; "
            "osmium export /data/roads.osm.pbf --geometry-types=linestring "
            "--add-unique-id=type_id --show-errors --stop-on-error "
            "--output-format=geojsonseq "
            "--index-type=sparse_file_array,/data/locations.dat "
            "-o /data/roads.geojsonseq",
        ],
        check=True,
    )
    count = build_road_index(sequence, index)
    record = {**file_record(index), "features": count}
    write_json(manifest, record)
    sequence.unlink()
    (cache / "locations.dat").unlink(missing_ok=True)
    (cache / "roads.osm.pbf").unlink()
    return record


# Spatial index is only an accelerator. Reconciliation clips original geometry.
OVERLAPS = "e.west <= ? AND e.east >= ? AND e.south <= ? AND e.north >= ?"


def region_roads(conn, bounds):
    west, south, east, north = padded(bounds)
    args = (east, west, north, south)
    roads = []
    size = 0
    for (raw,) in conn.execute(
        "SELECT r.geojson FROM extent e JOIN roads r ON r.id=e.id WHERE "
        + OVERLAPS
        + " ORDER BY r.id",
        args,
    ):
        size += len(raw.encode())
        if size > MAX_ROAD_BYTES:
            raise RegionCapacityError("OSM region exceeds byte limit")
        roads.append(json.loads(raw))
    return roads


def children(bounds):
    west, south, east, north = bounds
    mid_x, mid_y = (west + east) / 2, (south + north) / 2
    return [
        (west, south, mid_x, mid_y),
        (mid_x, south, east, mid_y),
        (west, mid_y, mid_x, north),
        (mid_x, mid_y, east, north),
    ]


def acquire_sources(root, bounds):
    """Checkpoint each complete collection, preserving raw unmodified values."""
    query_bounds = padded(bounds)
    layers, metadata = {}, {}
    for name, collection in SOURCES.items():
        path = root / f"{name}.geojson"
        checkpoint = root / f"{name}.json"
        if checkpoint.exists():
            record = json.loads(checkpoint.read_text())
            if record["collection"] != collection or record["bbox"] != list(
                query_bounds
            ):
                raise ValueError("Cached source has unexpected collection or extent")
            verify_file(path, record)
            print(f"  Reusing verified {name}", flush=True)
        else:
            print(f"  Downloading {name}", flush=True)
            record = fetch_collection(
                collection, path, query_bounds, page_delay=PAGE_DELAY
            )
            write_json(checkpoint, record)
        if record["bytes"] > MAX_COLLECTION_BYTES:
            raise RegionCapacityError("Source region exceeds byte limit")
        layers[name] = json.loads(path.read_text())["features"]
        metadata[name] = record
    return layers, metadata


def process_region(conn, bounds, cache):
    """Only a verified complete report marks a region finished."""
    root = cache / region_id(bounds)
    root.mkdir(exist_ok=True)
    report_path = root / "report.json"
    candidate = root / "candidate.geojson.gz"
    if report_path.exists():
        report = json.loads(report_path.read_text())
        if report["bbox"] != list(bounds):
            raise ValueError("Region report extent mismatch")
        if report["status"] == "empty":
            return [report]
        verify_file(candidate, report["candidate"])
        if set(report["sources"]) != set(SOURCES):
            raise ValueError("Incomplete region report")
        for name, record in report["sources"].items():
            verify_file(root / f"{name}.geojson", record)
        return [report]
    if (root / "split.json").exists():
        return [
            report
            for child in children(bounds)
            for report in process_region(conn, child, cache)
        ]
    if shutil.disk_usage(cache).free < MIN_FREE_BYTES:
        raise RuntimeError("Less than 10 GB free; free disk space before resuming")
    started = time.monotonic()
    try:
        roads = region_roads(conn, bounds)
        if not any(r["properties"].get("highway") in ROAD_TYPES for r in roads):
            report = {"bbox": bounds, "status": "empty"}
            write_json(report_path, report)
            return [report]
        print(f"Region {bounds}: {len(roads):,} OSM lines", flush=True)
        layers, metadata = acquire_sources(root, bounds)
        report, features = reconcile(roads, layers, bounds=bounds, compact=True)
    except RegionCapacityError:
        if bounds[2] - bounds[0] <= 0.0625:
            raise
        print("  Subdividing dense region", flush=True)
        write_json(root / "split.json", {"bbox": bounds})
        return [
            report
            for child in children(bounds)
            for report in process_region(conn, child, cache)
        ]
    partial = candidate.with_suffix(".tmp")
    with gzip.open(partial, "wt", encoding="utf-8", compresslevel=5) as stream:
        json.dump(
            {"type": "FeatureCollection", "features": features},
            stream,
            ensure_ascii=False,
            separators=(",", ":"),
        )
    partial.replace(candidate)
    report.update(
        {
            "bbox": bounds,
            "status": "candidate",
            "sources": metadata,
            "candidate": file_record(candidate),
            "candidate_features": len(features),
            "elapsed_seconds": round(time.monotonic() - started, 1),
        }
    )
    write_json(report_path, report)
    print(
        f"  Finished: {report['road_length_km'].get('total', 0):,.1f} km; "
        f"{len(features):,} merged candidate features",
        flush=True,
    )
    return [report]


def aggregate(reports):
    """Add clipped lengths, not feature counts or whole source-way lengths."""
    lengths = Counter()
    by_class, matching = defaultdict(Counter), defaultdict(Counter)
    candidate_bytes = 0
    for report in reports:
        if report["status"] == "empty":
            continue
        lengths.update(report["road_length_km"])
        for name, values in report["road_class_km"].items():
            by_class[name].update(values)
        for name, values in report["source_matching_km"].items():
            matching[name].update(values)
        candidate_bytes += report["candidate"]["bytes"]

    def rounded(values):
        return {key: round(value, 3) for key, value in values.items()}

    return {
        "road_length_km": rounded(lengths),
        "road_class_km": {name: rounded(v) for name, v in by_class.items()},
        "source_matching_km": {name: rounded(v) for name, v in matching.items()},
        "candidate_bytes": candidate_bytes,
        "leaf_regions": len(reports),
        "empty_regions": sum(r["status"] == "empty" for r in reports),
    }


# Exact original RP02.3a build. The empty-CRS fix changes only acceptance of
# empty responses, not index construction, existing nonempty downloads or
# reconciliation. Unknown processing versions remain incompatible.
PRE_EMPTY_CRS_FIX_CODE = {
    "road_enrichment.py": (
        "447086445d308d451eaa864f3d2872eb2e4f8fed1f9a65c8b61ae7d2e39c3966"
    ),
    "run_enrichment_pilot.py": (
        "2f31baf0b4feb558f42ea26c53fff97d4fe558e0f90c582f5cf88cb80ff57fca"
    ),
    "run_country_enrichment.py": (
        "9a08c9955be0a26d9357ab5fd390306a501fa49a7e3696bab05fabcd6c871720"
    ),
}


def ensure_plan(work: Path, plan: dict) -> None:
    """Allow only the documented empty-CRS checkpoint migration."""
    manifest = work / "plan.json"
    expected = json.loads(json.dumps(plan))
    if manifest.exists():
        previous = json.loads(manifest.read_text())
        if previous == expected:
            return
        if (
            previous == {**expected, "code": PRE_EMPTY_CRS_FIX_CODE}
            and expected["code"]["road_enrichment.py"]
            == PRE_EMPTY_CRS_FIX_CODE["road_enrichment.py"]
        ):
            # Index and source checksums are still verified before reuse.
            print("Resuming compatible checkpoint after empty-CRS fix", flush=True)
            write_json(manifest, plan)
            return
        raise ValueError(
            "OSM input or processing version changed; start a new work directory"
        )
    if any(p.name != ".lock" for p in work.iterdir()):
        raise ValueError("Use a new empty directory or a matching existing run")
    write_json(manifest, plan)


def run(source: Path, work: Path, sample: bool) -> None:
    plan = {
        "osm_source": file_record(source),
        "bounds": BOUNDS,
        "sources": SOURCES,
        "code": {
            name: file_sha256(HERE / name)
            for name in (
                "road_enrichment.py",
                "run_enrichment_pilot.py",
                "run_country_enrichment.py",
            )
        },
        "status": "public-candidate-not-for-production",
        "attribution": "OpenStreetMap contributors (ODbL); Digiroad/Fintraffic "
        "(CC BY 4.0); Väylävirasto road data (dataset licenses pending review)",
    }
    ensure_plan(work, plan)
    cache = work / "map_cache"
    cache.mkdir(exist_ok=True)
    if shutil.disk_usage(cache).free < MIN_FREE_BYTES:
        raise RuntimeError("Less than 10 GB free; free disk space before starting")
    started = time.monotonic()
    index = extract_index(source, cache)
    if file_record(source) != plan["osm_source"]:
        raise ValueError(
            "OSM input changed during indexing; start a new work directory"
        )
    chosen = [b for b in regions() if not sample or b[:2] in SAMPLE_REGIONS]
    reports = []
    with closing(
        sqlite3.connect((cache / "roads.sqlite").as_uri() + "?mode=ro", uri=True)
    ) as conn:
        for number, bounds in enumerate(chosen, 1):
            print(f"[{number}/{len(chosen)}] {bounds}", flush=True)
            reports.extend(process_region(conn, bounds, cache))
            summary = aggregate(reports)
            summary.update(
                {
                    "status": "sample" if sample else "in-progress",
                    "completed_root_regions": number,
                    "planned_root_regions": len(chosen),
                    "index_bytes": index["bytes"],
                }
            )
            write_json(
                work / ("sample-report.json" if sample else "country-report.json"),
                summary,
            )
    if file_record(source) != plan["osm_source"]:
        raise ValueError("OSM input changed during processing")
    # ru_maxrss is bytes on macOS, KiB on Linux.
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    summary.update(
        {
            "status": "sample-complete" if sample else "country-candidate-complete",
            "this_run_seconds": round(time.monotonic() - started, 1),
            "python_peak_rss_bytes": rss if sys.platform == "darwin" else rss * 1024,
            "cache_bytes": sum(
                p.stat().st_size for p in cache.rglob("*") if p.is_file()
            ),
        }
    )
    write_json(
        work / ("sample-report.json" if sample else "country-report.json"), summary
    )
    print(json.dumps(summary, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("finland_pbf", type=Path)
    parser.add_argument(
        "--work",
        required=True,
        type=Path,
        help="New or existing public work directory outside repository",
    )
    parser.add_argument(
        "--sample",
        action="store_true",
        help="Three public regions before a full run; reuse on full run",
    )
    args = parser.parse_args()
    source = args.finland_pbf.resolve(strict=True)
    work = args.work.resolve()
    if (
        not source.is_file()
        or not source.name.endswith(".osm.pbf")
        or not source.stat().st_size
    ):
        parser.error("Provide a nonempty public Finland .osm.pbf file")
    if work.is_relative_to(HERE.parent.parent):
        parser.error("Public cache must be outside the repository")
    work.mkdir(parents=True, exist_ok=True)
    print(f"Working directory: {work}", flush=True)
    with (work / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run(source, work, args.sample)


if __name__ == "__main__":
    main()
