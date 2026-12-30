"""RP02.2: build a Finland public map on the Docker Desktop host."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
IMAGE = (
    "ghcr.io/onthegomap/planetiler@sha256:"
    "299c15ae274958c668d5b8fce4c162582becf7c944e7639865dc44006c996e2c"
)
VERSION = "0.12.0"
HEAP = "4g"
MEMORY_LIMIT = "6g"
THREADS = 4
MIN_FREE_BYTES = 20_000_000_000


def file_sha256(path: Path) -> str:
    """Hash a large public file without loading it into memory."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def docker_output(*args: str) -> str:
    return subprocess.check_output(["docker", *args], text=True).strip()


def extract_finland_boundary(source: Path, cache: Path) -> Path:
    """Assemble Finland's OSM relation, including untagged boundary ways."""
    # The country relation (54224) is present in the existing Finland extract.
    # Osmium resolves its referenced ways/nodes and assembles the polygon.
    # Strip tags from referenced objects so their own areas are not exported.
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
            "osmium getid -r -t /input/finland.osm.pbf r54224 "
            "-o /data/boundary.osm.pbf; "
            "osmium export /data/boundary.osm.pbf --geometry-types=polygon "
            "--attributes=type,id --show-errors --stop-on-error "
            "-o /data/boundary-polygon.geojson",
        ],
        check=True,
    )
    polygon = json.loads((cache / "boundary-polygon.geojson").read_text())
    lines = boundary_lines(polygon)
    output = cache / "boundary.geojson"
    output.write_text(json.dumps(lines, separators=(",", ":")) + "\n")
    return output


def boundary_lines(collection: dict) -> dict:
    """Convert genuine polygon rings into lines before tiling, not tile edges."""
    features = collection["features"]
    matches = [
        feature
        for feature in features
        if feature["properties"].get("@type") == "relation"
        and feature["properties"].get("@id") == 54224
        and feature["properties"].get("ISO3166-1") == "FI"
        and feature["properties"].get("admin_level") == "2"
        and feature["properties"].get("boundary") == "administrative"
    ]
    if len(matches) != 1:
        raise ValueError(
            "Finland administrative boundary relation missing or ambiguous"
        )
    geometry = matches[0]["geometry"]
    if geometry["type"] == "Polygon":
        polygons = [geometry["coordinates"]]
    elif geometry["type"] == "MultiPolygon":
        polygons = geometry["coordinates"]
    else:
        raise ValueError("Expected a complete Finland boundary polygon")
    rings = [ring for polygon in polygons for ring in polygon]
    if not rings or any(len(ring) < 4 or ring[0] != ring[-1] for ring in rings):
        raise ValueError("Finland boundary contains an incomplete ring")
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"boundary": "administrative"},
                "geometry": {"type": "LineString", "coordinates": ring},
            }
            for ring in rings
        ],
    }


def build_map(source: Path, work: Path) -> None:
    """Build and measure one fresh artifact; leave earlier builds untouched."""
    cache = work / "map_cache"
    cache.mkdir()
    schema = cache / "schema.yml"
    shutil.copyfile(HERE / "country_schema.yml", schema)
    source_hash = file_sha256(source)
    source_bytes = source.stat().st_size
    schema_hash = file_sha256(schema)
    # A fresh directory means a failed build cannot overwrite a usable map.
    partial = cache / "building.pmtiles"
    container = work.name
    container_id_file = cache / "container.id"
    resources = {
        "docker_vm": docker_output(
            "info", "--format", "{{.NCPU}} CPUs, {{.MemTotal}} bytes, {{.Architecture}}"
        ),
        "heap": HEAP,
        "container_memory_limit": MEMORY_LIMIT,
        "threads": THREADS,
    }
    print(resources, flush=True)
    print("Extracting the complete Finland boundary relation", flush=True)
    boundary = extract_finland_boundary(source, cache)
    subprocess.run(["docker", "pull", IMAGE], check=True)
    samples = cache / "resources.log"
    started = time.monotonic()
    sampled_disk_kib = []
    try:
        subprocess.run(
            [
                "docker",
                "run",
                "-d",
                "--name",
                container,
                "--cidfile",
                str(container_id_file),
                "--network",
                "none",
                "--memory",
                MEMORY_LIMIT,
                "--cpus",
                str(THREADS),
                "--env",
                f"JAVA_TOOL_OPTIONS=-Xmx{HEAP}",
                "--volume",
                f"{source}:/input/finland.osm.pbf:ro",
                "--volume",
                f"{cache}:/data",
                IMAGE,
                "generate-custom",
                "--schema=/data/schema.yml",
                "--output=/data/building.pmtiles",
                "--tmpdir=/data/tmp",
                f"--threads={THREADS}",
                "--nodemap-type=sparsearray",
                "--nodemap-storage=mmap",
            ],
            check=True,
        )
        with samples.open("w") as log:
            while (
                docker_output("inspect", "--format", "{{.State.Running}}", container)
                == "true"
            ):
                elapsed = round(time.monotonic() - started)
                try:
                    stats = docker_output(
                        "stats",
                        "--no-stream",
                        "--format",
                        "CPU={{.CPUPerc}} RAM={{.MemUsage}}",
                        container,
                    )
                    disk = subprocess.check_output(
                        ["du", "-sk", str(cache)], text=True
                    ).split()[0]
                    sampled_disk_kib.append(int(disk))
                    line = f"{elapsed}s {stats} cache={disk} KiB"
                    print(line, flush=True)
                    print(line, file=log, flush=True)
                except subprocess.CalledProcessError:
                    # Docker stats/du may race a finishing build.
                    print("Resource sample unavailable", flush=True)
                time.sleep(5)
        status = docker_output("wait", container)
        resources["elapsed_seconds"] = round(time.monotonic() - started)
        resources["sample_count"] = len(sampled_disk_kib)
        resources["max_sampled_cache_kib"] = max(sampled_disk_kib, default=None)
        log_path = cache / "planetiler.log"
        with log_path.open("w") as log:
            subprocess.run(
                ["docker", "logs", container],
                stdout=log,
                stderr=subprocess.STDOUT,
                check=True,
            )
        print("\n".join(log_path.read_text().splitlines()[-25:]), flush=True)
        if status != "0":
            raise RuntimeError(f"Planetiler failed ({status}); see {log_path}")
    finally:
        # Only remove the container created by this invocation, not another
        # container that happened to have the same name.
        if container_id_file.is_file():
            subprocess.run(
                ["docker", "rm", "-f", container_id_file.read_text().strip()],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )

    if file_sha256(source) != source_hash:
        raise RuntimeError("The input changed during the build; discard this build.")
    # Decode geographically distributed tiles before making the artifact ready.
    report = json.loads(
        subprocess.check_output(
            [
                "node",
                str(HERE / "inspect_country_map.mjs"),
                str(partial),
                "--expect-v5",
            ],
            text=True,
        )
    )
    resources["final_cache_kib"] = int(
        subprocess.check_output(["du", "-sk", str(cache)], text=True).split()[0]
    )
    metadata = {
        "region": "finland",
        "source": {
            "filename": source.name,
            "bytes": source_bytes,
            "sha256": source_hash,
        },
        "generator": {"version": VERSION, "image": IMAGE},
        "schema": {"version": 5, "sha256": schema_hash},
        "boundary": {"osm_relation": 54224, "sha256": file_sha256(boundary)},
        "archive": {
            "filename": "map_cache/finland.pmtiles",
            "bytes": partial.stat().st_size,
            "sha256": file_sha256(partial),
        },
        "built_at_utc": datetime.now(UTC).isoformat(),
        "resources": resources,
        "inspection": report,
    }
    manifest = work / "map.json.tmp"
    manifest.write_text(json.dumps(metadata, indent=2) + "\n")
    partial.rename(cache / "finland.pmtiles")
    manifest.rename(work / "map.json")
    print(json.dumps(metadata, indent=2), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Existing public Finland OSM PBF")
    parser.add_argument(
        "--preview", action="store_true", help="Open the freshly built archive server"
    )
    args = parser.parse_args()
    source = args.source.resolve()
    if not source.is_file() or source.stat().st_size == 0:
        parser.error("Provide a nonempty public Finland OSM PBF.")
    if not source.name.endswith(".osm.pbf"):
        parser.error("Input must be an .osm.pbf file.")
    if shutil.disk_usage(Path.home()).free < MIN_FREE_BYTES:
        parser.error("Reserve at least 20 GB free host storage for this experiment.")
    if not (HERE / "node_modules" / "pmtiles").is_dir():
        parser.error("Run npm ci in experiments/route_planning first.")
    # Check Docker access before creating any build directory.
    try:
        docker_output("info", "--format", "{{.ServerVersion}}")
    except subprocess.CalledProcessError:
        parser.exit(1, "Docker is unavailable. Start Docker Desktop and retry.\n")
    work = Path(tempfile.mkdtemp(prefix="trackatlas-rp02-", dir=Path.home()))
    print(f"RP02 work directory: {work}", flush=True)
    print(
        "Resource readings are sampled, not exact peaks. Input and VM/image "
        "storage are excluded from cache disk readings.",
        flush=True,
    )
    build_map(source, work)
    print(f"Ready: {work / 'map_cache/finland.pmtiles'}", flush=True)
    print(f"Provenance and inspection: {work / 'map.json'}", flush=True)
    if args.preview:
        os.execvp(
            "node",
            ["node", str(HERE / "serve.mjs"), str(work / "map_cache/finland.pmtiles")],
        )


if __name__ == "__main__":
    main()
