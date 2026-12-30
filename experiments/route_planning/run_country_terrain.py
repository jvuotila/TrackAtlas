"""Download and package CSC's public 2019 nationwide KM10 snapshot."""

import argparse
import fcntl
import json
import shutil
import subprocess
from datetime import date
from pathlib import Path

from experiments.route_planning.run_country_map import HERE, IMAGE, file_sha256

SOURCE = "rsync://rsync.nic.funet.fi/ftp/index/geodata/mml/dem10m/2019/"
PRE_MODULE_FIX_SOURCE = "rsync://rsync.nic.funet.fi/index/geodata/mml/dem10m/2019/"
MIN_FREE_BYTES = 20_000_000_000


def record(path: Path) -> dict:
    return {"bytes": path.stat().st_size, "sha256": file_sha256(path)}


def write_json(path: Path, data: dict) -> None:
    partial = path.with_suffix(".tmp")
    partial.write_text(json.dumps(data, indent=2) + "\n")
    partial.replace(path)


def require_space(work: Path) -> None:
    free = shutil.disk_usage(work).free
    if free < MIN_FREE_BYTES:
        raise RuntimeError(f"Only {free / 1e9:.1f} GB free; need at least 20 GB")


def source_files(source: Path) -> dict:
    """Hash only the downloaded public rasters and the published index."""
    files = sorted(
        path
        for path in source.rglob("*")
        if path.is_file()
        and ".partial" not in path.relative_to(source).parts
        and (
            path.suffix.lower() in {".tif", ".tiff"}
            or path.name in {"2019.shp", "2019.dbf", "2019.shx", "2019.prj", "2019.cpg"}
        )
    )
    if any(path.is_symlink() for path in files):
        raise ValueError("Unexpected symlink in public source directory")
    for suffix in ("shp", "dbf", "shx", "prj"):
        if not (source / f"2019.{suffix}").is_file():
            raise ValueError("Missing CSC map-sheet index")
    return {str(path.relative_to(source)): record(path) for path in files}


def download(work: Path) -> dict:
    source = work / "source"
    source.mkdir(exist_ok=True)
    manifest_path = work / "source.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
        if manifest["url"] != SOURCE or manifest["files"] != source_files(source):
            raise ValueError("Cached source changed; use a fresh work directory")
        print("Reusing verified public KM10 snapshot", flush=True)
        return manifest
    require_space(work)
    print("Downloading CSC/Paituli KM10, snapshot 2019 (resumable rsync)", flush=True)
    subprocess.run(
        [
            "rsync",
            "-rt",
            "--partial",
            "--partial-dir=.partial",
            "--progress",
            "--contimeout=30",
            "--timeout=120",
            "--include=*/",
            "--include=*.[tT][iI][fF]",
            "--include=*.[tT][iI][fF][fF]",
            "--include=2019.shp",
            "--include=2019.dbf",
            "--include=2019.shx",
            "--include=2019.prj",
            "--include=2019.cpg",
            "--exclude=*",
            SOURCE,
            str(source) + "/",
        ],
        check=True,
    )
    files = source_files(source)
    if sum(name.lower().endswith((".tif", ".tiff")) for name in files) < 1000:
        raise ValueError("Downloaded snapshot is unexpectedly small")
    manifest = {
        "url": SOURCE,
        "snapshot": 2019,
        "retrieved": date.today().isoformat(),
        "files": files,
    }
    write_json(manifest_path, manifest)
    total_gb = sum(f["bytes"] for f in files.values()) / 1e9
    print(
        f"Downloaded {len(files):,} files; {total_gb:.2f} GB",
        flush=True,
    )
    return manifest


def contours(work: Path, source_manifest: dict) -> Path:
    cache = work / "map_cache"
    cache.mkdir(exist_ok=True)
    output = cache / "contours.gpkg"
    checkpoint = work / "contours.json"
    recipe = {
        "source": record(work / "source.json"),
        "script": record(HERE / "km10_country_gdal.py"),
    }
    if checkpoint.exists():
        saved = json.loads(checkpoint.read_text())
        if saved["recipe"] != recipe or saved["artifact"] != record(output):
            raise ValueError("Contour checkpoint does not match the source or recipe")
        print("Reusing verified national contours", flush=True)
        return output
    require_space(work)
    # Only incomplete artifacts from this dedicated build directory are replaced.
    for name in (
        "building.gpkg",
        "building.gpkg-wal",
        "building.gpkg-shm",
        "building.gpkg-journal",
        "contour-report.json",
    ):
        (cache / name).unlink(missing_ok=True)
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
            f"{work / 'source'}:/input:ro",
            "--volume",
            f"{cache}:/data",
            "--volume",
            f"{HERE / 'km10_country_gdal.py'}:/km10.py:ro",
            "debian:bookworm-slim",
            "sh",
            "-ec",
            "apt-get update && "
            "apt-get install -y --no-install-recommends python3-gdal; "
            "exec python3 /km10.py",
        ],
        check=True,
    )
    if source_files(work / "source") != source_manifest["files"]:
        raise ValueError("Source changed during contour generation")
    report = json.loads((cache / "contour-report.json").read_text())
    building = cache / "building.gpkg"
    artifact = record(building)
    if report["features"] <= 0 or not artifact["bytes"]:
        raise ValueError("Invalid generated contours")
    building.replace(output)
    write_json(checkpoint, {"recipe": recipe, "artifact": artifact, "report": report})
    return output


def package(work: Path, source: dict, gpkg: Path) -> Path:
    cache = gpkg.parent
    output = cache / "contours.pmtiles"
    manifest_path = cache / "terrain.json"
    recipe = {
        "contours": record(work / "contours.json"),
        "schema": record(HERE / "terrain_country_schema.yml"),
        "image": IMAGE,
    }
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
        if manifest["recipe"] != recipe or manifest["archive"] != record(output):
            raise ValueError("Terrain archive checkpoint does not match this build")
        print("Reusing verified PMTiles archive", flush=True)
        return cache
    require_space(work)
    gpkg_record = record(gpkg)
    building = cache / "building.pmtiles"
    building.unlink(missing_ok=True)
    shutil.copyfile(HERE / "terrain_country_schema.yml", cache / "terrain-schema.yml")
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
            "--schema=/data/terrain-schema.yml",
            "--output=/data/building.pmtiles",
            "--tmpdir=/data/terrain-tmp",
            "--threads=2",
        ],
        check=True,
    )
    report = json.loads(
        subprocess.check_output(
            ["node", str(HERE / "inspect_country_terrain.mjs"), str(building)],
            text=True,
        )
    )
    if record(gpkg) != gpkg_record:
        raise ValueError("Contour input changed during packaging")
    archive = record(building)
    building.replace(output)
    write_json(
        manifest_path,
        {
            "dataset": "Maanmittauslaitos – Korkeusmalli 10 m",
            "region": "Finland",
            "format": "pmtiles",
            "snapshot": 2019,
            "retrieved": source["retrieved"],
            "license": "CC BY 4.0",
            "vertical_datum": "N2000",
            "interval_m": 5,
            "archive": archive,
            "recipe": recipe,
            "verification": report,
        },
    )
    return cache


def ensure_plan(work: Path) -> None:
    """Migrate only the failed, empty pre-module-fix download directory."""
    plan = work / "terrain-plan.json"
    expected = {"snapshot": 2019, "source": SOURCE, "version": 1}
    if not plan.exists():
        if any(path.name != ".terrain-lock" for path in work.iterdir()):
            raise ValueError("Use a new empty directory for the terrain build")
        write_json(plan, expected)
        return
    previous = json.loads(plan.read_text())
    if previous == expected:
        return
    source = work / "source"
    if (
        previous == {**expected, "source": PRE_MODULE_FIX_SOURCE}
        and all(
            path.name in {".terrain-lock", "terrain-plan.json", "source"}
            for path in work.iterdir()
        )
        and (not source.exists() or (source.is_dir() and not any(source.iterdir())))
    ):
        write_json(plan, expected)
        print(
            "Resuming empty download directory with corrected FUNET module", flush=True
        )
        return
    raise ValueError("Incompatible terrain work directory")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--download-only", action="store_true")
    parser.add_argument("--preview", type=Path, help="Local public Finland PMTiles")
    args = parser.parse_args()
    work = args.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    with (work / ".terrain-lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        ensure_plan(work)
        source = download(work)
        if args.download_only:
            return
        cache = package(work, source, contours(work, source))
    print(f"Ready: {cache / 'contours.pmtiles'}", flush=True)
    if args.preview:
        subprocess.run(
            [
                "node",
                str(HERE / "serve.mjs"),
                str(args.preview.resolve()),
                "--terrain",
                str(cache),
            ],
            check=True,
        )


if __name__ == "__main__":
    main()
