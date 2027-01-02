"""Package nationwide RP02.3a candidates as a separate public PMTiles overlay."""

import argparse
import fcntl
import gzip
import json
import math
import shutil
import sqlite3
import subprocess
import tempfile
from collections import Counter
from contextlib import closing
from pathlib import Path

from experiments.route_planning.road_enrichment import (
    ROAD_TYPES,
    digiroad_surface,
    osm_surface,
)
from experiments.route_planning.road_reconciliation import reconcile_way
from experiments.route_planning.run_country_enrichment import (
    BOUNDS,
    SOURCES,
    aggregate,
    children,
    file_record,
    region_id,
    regions,
    verify_file,
    write_json,
)
from experiments.route_planning.run_country_map import HERE, IMAGE

# Only this exact prior recipe can reuse a finished road sequence after
# correcting the GDAL 3.6 CLI incompatibility. No completed archive is migrated.
PRE_GDAL_FIX_SCRIPT = {
    "bytes": 16528,
    "sha256": "9b32334eb4dbd5733f7b9da317aeeae4362f9acb01f328fe351089f6546578ab",
}

MIN_FREE = 10_000_000_000
MAX_SHARD_BYTES = 512 * 1024 * 1024
ATTRIBUTION = (
    "© OpenStreetMap contributors (ODbL); Digiroad/Fintraffic (CC BY 4.0); "
    "Väylävirasto road data (dataset licenses pending review)"
)


def read_json(path):
    return json.loads(path.read_text())


def leaf_reports(cache, bounds):
    root = cache / region_id(bounds)
    report_path = root / "report.json"
    split = root / "split.json"
    if split.exists() and report_path.exists():
        raise ValueError(f"Conflicting region checkpoints: {root}")
    if split.exists():
        if read_json(split)["bbox"] != list(bounds) or bounds[2] - bounds[0] <= 0.0625:
            raise ValueError(f"Invalid region subdivision: {root}")
        for child in children(bounds):
            yield from leaf_reports(cache, child)
        return
    report = read_json(report_path)
    if report["bbox"] != list(bounds) or report["status"] not in {"empty", "candidate"}:
        raise ValueError(f"Invalid region report: {root}")
    if report["status"] == "candidate":
        if set(report["sources"]) != set(SOURCES):
            raise ValueError(f"Incomplete source metadata: {root}")
        verify_file(root / "candidate.geojson.gz", report["candidate"])
        for name, metadata in report["sources"].items():
            if metadata["collection"] != SOURCES[name] or not metadata["retrieved_at"]:
                raise ValueError(f"Unexpected source metadata: {root}/{name}")
    yield root, report


def validate_source(source):
    plan = read_json(source / "plan.json")
    summary = read_json(source / "country-report.json")
    roots = list(regions())
    if (
        plan["status"] != "public-candidate-not-for-production"
        or plan["bounds"] != list(BOUNDS)
        or plan["sources"] != SOURCES
        or summary["status"] != "country-candidate-complete"
        or summary["completed_root_regions"] != len(roots)
        or summary["planned_root_regions"] != len(roots)
    ):
        raise ValueError("A complete, compatible nationwide enrichment run is required")
    if (
        plan["code"]["road_enrichment.py"]
        != file_record(HERE / "road_enrichment.py")["sha256"]
    ):
        raise ValueError("Incompatible reconciliation semantics")
    leaves = []
    dates = {}
    for number, bounds in enumerate(roots, 1):
        for root, report in leaf_reports(source / "map_cache", bounds):
            leaves.append((root, report))
            for name, meta in report.get("sources", {}).items():
                dates.setdefault(name, []).append(meta["retrieved_at"])
        if number % 100 == 0:
            print(f"Verified source regions: {number}/{len(roots)}", flush=True)
    for key, value in aggregate([report for _, report in leaves]).items():
        if summary[key] != value:
            raise ValueError(f"Country report mismatch: {key}")
    provenance = {
        "plan": file_record(source / "plan.json"),
        "country_report": file_record(source / "country-report.json"),
        "osm_source": plan["osm_source"],
        "sources": {
            name: {
                "collection": SOURCES[name],
                "first_retrieved": min(values),
                "last_retrieved": max(values),
            }
            for name, values in dates.items()
        },
        "leaf_reports": {
            root.name: file_record(root / "report.json") for root, _ in leaves
        },
    }
    return leaves, provenance


def integer(value, *, minimum=1, maximum=100000):
    return value if type(value) is int and minimum <= value <= maximum else 0


def string(value):
    return str(value) if type(value) in (str, int) else ""


def flatten(feature, bounds, *, reconciled=False):
    """Keep accepted observations and distinguish raw codes from interpretations."""
    p = feature["properties"]
    observations = p["supplemental"]
    if not observations or set(observations) - set(SOURCES):
        raise ValueError("Unexpected supplemental attributes")
    geometry = feature["geometry"]
    coords = geometry["coordinates"]
    if (
        feature["type"] != "Feature"
        or geometry["type"] != "LineString"
        or len(coords) < 2
        or p["highway"] not in ROAD_TYPES
        or not isinstance(p["osm_id"], str)
        or not p["osm_id"].startswith("w")
    ):
        raise ValueError("Invalid candidate geometry or OSM identifier")
    for point in coords:
        if len(point) != 2 or any(
            type(v) not in (int, float) or not math.isfinite(v) for v in point
        ):
            raise ValueError("Invalid candidate coordinate")
        x, y = point
        if not (
            bounds[0] - 1e-6 <= x <= bounds[2] + 1e-6
            and bounds[1] - 1e-6 <= y <= bounds[3] + 1e-6
        ):
            raise ValueError("Candidate geometry outside region")

    def raw(name, field):
        return observations.get(name, {}).get("properties", {}).get(field)

    original = osm_surface(p["osm_surface"])
    surface = digiroad_surface(raw("surface", "arvo"))
    effective = original
    change = "unchanged"
    if original == "unknown" and surface != "unknown":
        effective, change = surface, "added"
    elif original != "unknown" and surface != "unknown" and original != surface:
        effective, change = "unknown", "conflict"
    if effective != p["candidate_surface"]:
        raise ValueError("Candidate surface disagrees with reconciliation")
    props = {
        "osm_id": p["osm_id"],
        "highway": p["highway"],
        "tracktype": string(p.get("osm_tracktype")),
        "osm_surface": string(p["osm_surface"]),
        "osm_surface_group": original,
        "candidate_surface": effective,
        "surface_change": change,
        "surface_code": integer(raw("surface", "arvo")),
        "width_cm": integer(raw("width", "arvo")),
        "condition": integer(raw("condition", "kunto_lk_nro"), maximum=5),
        "seasonal_code": string(raw("seasonal", "arvo")),
        "seasonal_recurring": string(raw("seasonal", "toistuva")),
        "seasonal_start": string(raw("seasonal", "kestoalku1")),
        "seasonal_end": string(raw("seasonal", "kestolopp1")),
        "gravel_class": string(raw("gravel_class", "soratieluokka")),
        "frost_type": string(raw("frost_inventory", "kelirikkotyyppi")),
        "frost_severity": string(raw("frost_inventory", "kelirikon_vaurioluokitus")),
        "matched_sources": ",".join(sorted(observations)),
    }
    if reconciled:
        # Keep the raw condition address separate from OSM attributes. The
        # current source has no observation date; never use retrieval time.
        props.update(
            {
                "record_kind": "observation",
                "width_class": 0,
                "width_min_cm": 0,
                "width_max_cm": 0,
                "condition_road": integer(raw("condition", "tie")),
                "condition_carriageway": integer(
                    raw("condition", "ajr"), minimum=0, maximum=2
                )
                if type(raw("condition", "ajr")) is int
                and raw("condition", "ajr") in (0, 1, 2)
                else -1,
                "condition_lane": integer(raw("condition", "kaista")),
                "condition_start_section": integer(raw("condition", "aosa")),
                "condition_start_distance": integer(raw("condition", "aet"), minimum=0)
                if type(raw("condition", "aet")) is int
                and 0 <= raw("condition", "aet") <= 100000
                else -1,
                "condition_end_section": integer(raw("condition", "losa")),
                "condition_end_distance": integer(raw("condition", "let"), minimum=0)
                if type(raw("condition", "let")) is int
                and 0 <= raw("condition", "let") <= 100000
                else -1,
            }
        )
    return {"type": "Feature", "geometry": geometry, "properties": props}


def require_space(work):
    if shutil.disk_usage(work).free < MIN_FREE:
        raise RuntimeError("Less than 10 GB free; free disk space before resuming")


def prepare_sequence(leaves, output, *, reconciled=False):
    counts = Counter()
    building = output.with_name("building.geojsonseq.gz")
    with gzip.open(building, "wt", encoding="utf-8", compresslevel=3) as stream:
        for index, (root, report) in enumerate(leaves, 1):
            require_space(output.parent)
            if report["status"] == "empty":
                continue
            with gzip.open(root / "candidate.geojson.gz", "rb") as source:
                data = source.read(MAX_SHARD_BYTES + 1)
            if len(data) > MAX_SHARD_BYTES:
                raise ValueError(f"Oversized candidate shard: {root}")
            collection = json.loads(data)
            features = collection["features"]
            if (
                collection["type"] != "FeatureCollection"
                or len(features) != report["candidate_features"]
            ):
                raise ValueError(f"Candidate feature count mismatch: {root}")
            del data
            previous = None
            for feature in features:
                current = flatten(feature, report["bbox"], reconciled=reconciled)
                p = current["properties"]
                counts["input_features"] += 1
                counts[p["surface_change"]] += 1
                for name in p["matched_sources"].split(","):
                    counts["matched_" + name] += 1
                # Only coalesce exact contiguous fragments with identical attributes.
                if (
                    previous
                    and previous["properties"] == p
                    and previous["geometry"]["coordinates"][-1]
                    == current["geometry"]["coordinates"][0]
                ):
                    previous["geometry"]["coordinates"].extend(
                        current["geometry"]["coordinates"][1:]
                    )
                    continue
                if previous:
                    stream.write(
                        json.dumps(previous, separators=(",", ":"), ensure_ascii=False)
                        + "\n"
                    )
                    counts["output_features"] += 1
                previous = current
            if previous:
                stream.write(
                    json.dumps(previous, separators=(",", ":"), ensure_ascii=False)
                    + "\n"
                )
                counts["output_features"] += 1
            if index % 20 == 0:
                print(
                    f"Prepared {index}/{len(leaves)} regions; "
                    f"{counts['output_features']:,} lines",
                    flush=True,
                )
    if not counts["output_features"]:
        raise ValueError("No supplemental road geometry")
    building.replace(output)
    return dict(counts)


def append_whole_ways(sequence, road_index, counts):
    """Use a disk-backed grouping so national input never resides in RAM."""
    with tempfile.TemporaryDirectory(dir=sequence.parent) as directory:
        database = Path(directory) / "fragments.sqlite"
        with closing(sqlite3.connect(database)) as conn:
            conn.execute("CREATE TABLE fragments (osm_id TEXT, feature TEXT)")
            with gzip.open(sequence, "rt", encoding="utf-8") as stream:
                for index, raw in enumerate(stream, 1):
                    if index % 100_000 == 0:
                        require_space(sequence.parent)
                    feature = json.loads(raw)
                    p = feature["properties"]
                    if p["highway"] != "track" and (p["width_cm"] or p["surface_code"]):
                        compact = {
                            "geometry": feature["geometry"],
                            "properties": {
                                key: p[key]
                                for key in (
                                    "width_cm",
                                    "surface_code",
                                    "surface_change",
                                    "candidate_surface",
                                )
                            },
                        }
                        conn.execute(
                            "INSERT INTO fragments VALUES (?, ?)",
                            (p["osm_id"], json.dumps(compact, separators=(",", ":"))),
                        )
            conn.execute("CREATE INDEX fragment_way ON fragments(osm_id)")
            conn.commit()
            with (
                closing(
                    sqlite3.connect(road_index.as_uri() + "?mode=ro", uri=True)
                ) as roads,
                gzip.open(sequence, "at", encoding="utf-8", compresslevel=3) as output,
            ):
                for index, (osm_id,) in enumerate(
                    conn.execute(
                        "SELECT DISTINCT osm_id FROM fragments ORDER BY osm_id"
                    ),
                    1,
                ):
                    row = roads.execute(
                        "SELECT geojson FROM roads WHERE osm_id=? AND eligible=1",
                        (osm_id,),
                    ).fetchone()
                    if row is None:
                        raise ValueError(
                            f"Candidate road not in verified OSM index: {osm_id}"
                        )
                    # An exceptionally fragmented way is left at its base style.
                    fragments = conn.execute(
                        "SELECT feature FROM fragments WHERE osm_id=? LIMIT 20001",
                        (osm_id,),
                    ).fetchall()
                    if len(fragments) <= 20000:
                        result = reconcile_way(
                            json.loads(row[0]), [json.loads(f[0]) for f in fragments]
                        )
                        if result:
                            output.write(
                                json.dumps(result, separators=(",", ":")) + "\n"
                            )
                            counts["whole_ways"] = counts.get("whole_ways", 0) + 1
                            counts["output_features"] += 1
                    if index % 100000 == 0:
                        print(f"Reconciled {index:,} candidate ways", flush=True)


def verify_gpkg(path, expected_count):
    """Reject silent row loss, broken output or incorrect CRS before tiling."""
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as conn:
        geometry = conn.execute(
            "SELECT geometry_type_name, srs_id FROM gpkg_geometry_columns "
            "WHERE table_name = 'roads'"
        ).fetchone()
        count = conn.execute("SELECT COUNT(*) FROM roads").fetchone()[0]
        if geometry != ("LINESTRING", 4326) or count != expected_count:
            raise ValueError(
                f"Unexpected GeoPackage geometry or row count: {geometry}, {count}"
            )


def ensure_package_plan(work, recipe):
    plan_path = work / "package-plan.json"
    cache = work / "map_cache"
    if plan_path.exists():
        previous = read_json(plan_path)
        if previous == recipe:
            return
        before_fix = {k: v for k, v in recipe.items() if k != "converter"}
        before_fix["script"] = PRE_GDAL_FIX_SCRIPT
        if (
            previous == before_fix
            and (work / "sequence.json").is_file()
            and not (work / "gpkg.json").exists()
            and not any(
                (cache / name).exists()
                for name in ("roads.gpkg", "digiroad.pmtiles", "digiroad.json")
            )
        ):
            verify_file(
                cache / "roads.geojsonseq.gz",
                read_json(work / "sequence.json")["artifact"],
            )
            write_json(plan_path, recipe)
            print(
                "Resuming verified sequence after GDAL 3.6 compatibility fix",
                flush=True,
            )
            return
        raise ValueError(
            "Packaging recipe or input changed; use a new dedicated work directory"
        )
    if any(p.name not in {".lock", "map_cache"} for p in work.iterdir()) or any(
        cache.iterdir()
    ):
        raise ValueError("Use a new empty packaging work directory")
    write_json(plan_path, recipe)


def build(source, work, *, reconciled=False, prepare_only=False):
    leaves, provenance = validate_source(source)
    cache = work / "map_cache"
    cache.mkdir(exist_ok=True)
    schema = HERE / (
        "digiroad_reconciled_schema.yml"
        if reconciled
        else "digiroad_country_schema.yml"
    )
    recipe = {
        "provenance": provenance,
        "script": file_record(Path(__file__)),
        "converter": file_record(HERE / "digiroad_gdal.py"),
        "schema": file_record(schema),
        "image": IMAGE,
        "inspector": file_record(HERE / "inspect_country_digiroad.mjs"),
    }
    if reconciled:
        recipe["reconciliation"] = file_record(HERE / "road_reconciliation.py")
        index = source / "map_cache" / "roads.sqlite"
        index_record = read_json(index.with_name("index.json"))
        verify_file(index, index_record)
        recipe["road_index"] = file_record(index)
    plan_path = work / "package-plan.json"
    ensure_package_plan(work, recipe)
    output = cache / "digiroad.pmtiles"
    manifest = cache / "digiroad.json"
    if manifest.exists():
        saved = read_json(manifest)
        if saved["recipe"] != file_record(plan_path):
            raise ValueError("Archive recipe mismatch")
        verify_file(output, saved["archive"])
        print(f"Reusing verified {output}", flush=True)
        return
    sequence = cache / "roads.geojsonseq.gz"
    checkpoint = work / "sequence.json"
    if checkpoint.exists():
        seq = read_json(checkpoint)
        verify_file(sequence, seq["artifact"])
        print(
            f"Reusing verified sequence: {seq['counts']['output_features']:,} lines",
            flush=True,
        )
    else:
        counts = prepare_sequence(leaves, sequence, reconciled=reconciled)
        if reconciled:
            append_whole_ways(sequence, source / "map_cache" / "roads.sqlite", counts)
            if not counts.get("whole_ways"):
                raise ValueError("No complete-way display reconciliation")
        seq = {"counts": counts, "artifact": file_record(sequence)}
        write_json(checkpoint, seq)
    if prepare_only:
        print(f"Verified sequence: {sequence}", flush=True)
        return
    gpkg = cache / "roads.gpkg"
    gpkg_checkpoint = work / "gpkg.json"
    if gpkg_checkpoint.exists():
        verify_file(gpkg, read_json(gpkg_checkpoint))
    else:
        require_space(work)
        for suffix in ("", "-wal", "-shm", "-journal"):
            (cache / ("building.gpkg" + suffix)).unlink(missing_ok=True)
        print("Converting matched road fragments to GeoPackage (GDAL)", flush=True)
        subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "--memory",
                "4g",
                "--cpus",
                "2",
                "--volume",
                f"{cache}:/data",
                "--volume",
                f"{HERE / 'digiroad_gdal.py'}:/convert.py:ro",
                "debian:bookworm-slim",
                "sh",
                "-ec",
                "apt-get update && "
                "apt-get install -y --no-install-recommends python3-gdal; "
                "exec python3 /convert.py",
            ],
            check=True,
        )
        verify_file(sequence, seq["artifact"])
        verify_gpkg(cache / "building.gpkg", seq["counts"]["output_features"])
        (cache / "building.gpkg").replace(gpkg)
        write_json(gpkg_checkpoint, file_record(gpkg))
    require_space(work)
    building = cache / "building.pmtiles"
    building.unlink(missing_ok=True)
    shutil.copyfile(schema, cache / "digiroad-schema.yml")
    print("Packaging national Digiroad overlay (Planetiler)", flush=True)
    subprocess.run(["docker", "pull", IMAGE], check=True)
    subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--network",
            "none",
            "--memory",
            "6g",
            "--cpus",
            "2",
            "--env",
            "JAVA_TOOL_OPTIONS=-Xmx4g",
            "--volume",
            f"{cache}:/data",
            IMAGE,
            "generate-custom",
            "--schema=/data/digiroad-schema.yml",
            "--output=/data/building.pmtiles",
            "--tmpdir=/data/digiroad-tmp",
            "--threads=2",
        ],
        check=True,
    )
    verification = json.loads(
        subprocess.check_output(
            [
                "node",
                str(HERE / "inspect_country_digiroad.mjs"),
                str(building),
                *(["--reconciled"] if reconciled else []),
            ],
            text=True,
        )
    )
    verify_file(gpkg, read_json(gpkg_checkpoint))
    archive = file_record(building)
    building.replace(output)
    write_json(
        manifest,
        {
            "dataset": "TrackAtlas Finnish road enrichment",
            "schema": 2 if reconciled else 1,
            **({"condition_sequence": seq["artifact"]} if reconciled else {}),
            "format": "pmtiles",
            "region": "Finland",
            "status": "public-candidate-not-for-production",
            "attribution": ATTRIBUTION,
            "osm_source": provenance["osm_source"],
            "sources": provenance["sources"],
            "counts": seq["counts"],
            "archive": archive,
            "recipe": file_record(plan_path),
            "verification": verification,
        },
    )
    print(f"Verified archive: {output} ({archive['bytes'] / 1e9:.3f} GB)", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("enrichment", type=Path)
    parser.add_argument("--work", required=True, type=Path)
    parser.add_argument(
        "--reconciled",
        action="store_true",
        help="Build schema 2 with whole-way display and condition references",
    )
    parser.add_argument(
        "--prepare-only",
        action="store_true",
        help="Create and verify the road sequence without launching Docker",
    )
    args = parser.parse_args()
    source = args.enrichment.resolve(strict=True)
    work = args.work.resolve()
    if (
        work.is_relative_to(HERE.parent.parent)
        or work.is_relative_to(source)
        or source.is_relative_to(work)
    ):
        parser.error(
            "Use a separate work directory outside the repository and enrichment source"
        )
    work.mkdir(parents=True, exist_ok=True)
    with (
        (source / ".lock").open("rb") as source_lock,
        (work / ".lock").open("a") as lock,
    ):
        fcntl.flock(source_lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        build(source, work, reconciled=args.reconciled, prepare_only=args.prepare_only)


if __name__ == "__main__":
    main()
