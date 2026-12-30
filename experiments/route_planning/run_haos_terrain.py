"""Build independent HAOS relief and sea archives without touching existing maps."""

import argparse
import json
import shutil
import subprocess
from pathlib import Path

from experiments.route_planning.run_country_map import HERE, IMAGE
from experiments.route_planning.run_country_terrain import (
    record,
    source_files,
    write_json,
)


def package(work: Path, kind: str, manifest: dict) -> None:
    output = work / f"{kind}.pmtiles"
    manifest_path = work / f"{kind}.json"
    if manifest_path.exists() or output.exists():
        raise ValueError("Package already exists; use a new work directory")
    shutil.copyfile(HERE / f"{kind}_schema.yml", work / "schema.yml")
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
            f"{work}:/data",
            IMAGE,
            "generate-custom",
            "--schema=/data/schema.yml",
            "--output=/data/building.pmtiles",
            "--tmpdir=/data/tile-tmp",
            "--threads=2",
        ],
        check=True,
    )
    building = work / "building.pmtiles"
    subprocess.run(
        ["node", str(HERE / "inspect_terrain_overlay.mjs"), str(building), kind],
        check=True,
    )
    archive = record(building)
    building.replace(output)
    write_json(
        manifest_path,
        {
            "region": "Finland",
            "format": "pmtiles",
            "schema": 1,
            **manifest,
            "archive": archive,
        },
    )
    print(f"{kind}: {archive['bytes']:,} bytes at {work}", flush=True)


def relief(work: Path, km10: Path) -> None:
    source = km10 / "source"
    manifest = json.loads((km10 / "source.json").read_text())
    if manifest["snapshot"] != 2019 or manifest["files"] != source_files(source):
        raise ValueError("KM10 source does not match verified snapshot")
    subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--memory",
            "4g",
            "--volume",
            f"{source}:/input:ro",
            "--volume",
            f"{work}:/data",
            "--volume",
            f"{HERE / 'km10_relief_gdal.py'}:/relief.py:ro",
            "debian:bookworm-slim",
            "sh",
            "-ec",
            "apt-get update && apt-get install -y --no-install-recommends "
            "python3-gdal; /usr/bin/python3 /relief.py",
        ],
        check=True,
    )
    package(
        work,
        "relief",
        {
            "dataset": "Maanmittauslaitos – Korkeusmalli 10 m",
            "snapshot": 2019,
            "retrieved": manifest["retrieved"],
            "vertical_datum": "N2000",
            "license": "CC BY 4.0",
            "grid_m": 250,
        },
    )


def sea(work: Path, water: Path) -> None:
    # Input must be the OSM coastline-derived water polygons, not inland
    # waters or a country boundary. Use real geometry even outside Finland.
    if water.suffix.lower() != ".shp" or not water.is_file():
        raise ValueError("Provide the extracted OSM coastline water shapefile")
    subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--memory",
            "4g",
            "--volume",
            f"{water.parent}:/input:ro",
            "--volume",
            f"{work}:/data",
            "debian:bookworm-slim",
            "sh",
            "-ec",
            "apt-get update && apt-get install -y --no-install-recommends gdal-bin; "
            "ogr2ogr -f GPKG -t_srs EPSG:4326 -spat_srs EPSG:4326 "
            "-spat 15 54 35 72 -clipdst 15 54 35 72 -nln sea "
            '-nlt MULTIPOLYGON /data/sea.gpkg "/input/$1"',
            "sh",
            water.name,
        ],
        check=True,
    )
    package(
        work,
        "sea",
        {
            "dataset": "OpenStreetMap coastline-derived water polygons",
            "license": "ODbL",
            "source": record(water),
        },
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--km10", type=Path)
    group.add_argument("--sea-shapefile", type=Path)
    args = parser.parse_args()
    work = args.work.expanduser().resolve()
    work.mkdir(parents=True, exist_ok=False)
    if args.km10:
        relief(work, args.km10.expanduser().resolve())
    else:
        sea(work, args.sea_shapefile.expanduser().resolve())


if __name__ == "__main__":
    main()
