"""Build an optional public KM10 terrain overlay and start a local preview."""

import argparse
import hashlib
import json
import math
import subprocess
import tempfile
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAX_GEOJSON_BYTES = 64 * 1024 * 1024
MAX_INPUT_BYTES = 512 * 1024 * 1024


def validate_contours(path: Path) -> int:
    """Reject empty, oversized, malformed or clearly misplaced contours."""
    if path.stat().st_size > MAX_GEOJSON_BYTES:
        raise ValueError("Regional contour output exceeds 64 MiB")
    collection = json.loads(path.read_text())
    features = collection["features"]
    if collection["type"] != "FeatureCollection" or not features:
        raise ValueError("No regional contours")
    for feature in features:
        elevation = feature["properties"]["elevation"]
        geometry = feature["geometry"]
        if (
            type(elevation) is not int
            or elevation % 5
            or not -10 <= elevation <= 1500
            or geometry["type"] != "LineString"
            or len(geometry["coordinates"]) < 2
        ):
            raise ValueError("Unexpected contour geometry or elevation")
        for lon, lat in geometry["coordinates"]:
            if not (
                math.isfinite(lon)
                and math.isfinite(lat)
                and 24.3 <= lon <= 25.0
                and 60.6 <= lat <= 60.95
            ):
                raise ValueError("Contour outside the public pilot region")
    return len(features)


def build_terrain(inputs: list[Path], delivered: date, work: Path) -> Path:
    """Build fresh artifacts; do not touch the road or Digiroad checkpoints."""
    if not 1 <= len(inputs) <= 16:
        raise ValueError("Provide 1–16 KM10 GeoTIFF sheets")
    if any(
        not item.is_file() or item.suffix.lower() not in (".tif", ".tiff")
        for item in inputs
    ):
        raise ValueError("Provide extracted public KM10 GeoTIFF files")
    if sum(item.stat().st_size for item in inputs) > MAX_INPUT_BYTES:
        raise ValueError("Regional input exceeds 512 MiB")
    cache = work / "map_cache"
    cache.mkdir()
    mounts = []
    filenames = []
    sources = []
    for index, item in enumerate(inputs):
        filename = f"/input/sheet-{index}.tif"
        mounts.extend(["--volume", f"{item}:{filename}:ro"])
        filenames.append(filename)
        with item.open("rb") as stream:
            sources.append(
                {
                    "filename": item.name,
                    "sha256": hashlib.file_digest(stream, "sha256").hexdigest(),
                }
            )
    subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--memory",
            "2g",
            "--cpus",
            "2",
            "--volume",
            f"{cache}:/data",
            "--volume",
            f"{HERE / 'km10_gdal.py'}:/km10_gdal.py:ro",
            *mounts,
            "debian:bookworm-slim",
            "sh",
            "-ec",
            "apt-get update && "
            "apt-get install -y --no-install-recommends gdal-bin python3-gdal; "
            'exec python3 /km10_gdal.py "$@"',
            "km10",
            *filenames,
        ],
        check=True,
    )
    contours = cache / "contours.geojson"
    count = validate_contours(contours)
    manifest = {
        "dataset": "Maanmittauslaitos – Korkeusmalli 10 m",
        "delivered": delivered.isoformat(),
        "license": "CC BY 4.0",
        "vertical_datum": "N2000",
        "region": "Tervakoski",
        "interval_m": 5,
        "features": count,
        "bytes": contours.stat().st_size,
        "sources": sources,
    }
    (cache / "terrain.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"{count:,} contour lines, {contours.stat().st_size:,} bytes.", flush=True)
    return cache


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "archive", type=Path, help="Existing local public Finland PMTiles"
    )
    parser.add_argument(
        "sheets", type=Path, nargs="+", help="Extracted public KM10 GeoTIFF sheets"
    )
    parser.add_argument(
        "--delivered",
        type=date.fromisoformat,
        required=True,
        help="MML delivery date (YYYY-MM-DD)",
    )
    parser.add_argument(
        "--enrichment-cache", type=Path, help="Existing QA map_cache, optional"
    )
    args = parser.parse_args()
    archive = args.archive.resolve(strict=True)
    work = Path(tempfile.mkdtemp(prefix="trackatlas-rp02-terrain.", dir=Path.home()))
    print(f"KM10 public terrain pilot: {work}", flush=True)
    cache = build_terrain(
        [item.resolve(strict=True) for item in args.sheets], args.delivered, work
    )
    command = ["node", str(HERE / "serve.mjs"), str(archive)]
    if args.enrichment_cache:
        command.extend(
            ["--enrichment", str(args.enrichment_cache.resolve(strict=True))]
        )
    command.extend(["--terrain", str(cache)])
    subprocess.run(command, check=True)


if __name__ == "__main__":
    main()
