"""Package explicitly downloaded public MML grayscale GeoTIFFs for a local preview."""

import argparse
import hashlib
import json
import math
import os
import shutil
import sqlite3
import struct
import subprocess
import tempfile
import time
from contextlib import closing
from datetime import date, datetime
from pathlib import Path

from experiments.route_planning.road_enrichment import BOUNDS

ZOOM_BY_RESOLUTION = {8: 13, 32: 11}
MIN_ZOOM = 8
# Fixed national preview extent, including the Finland administrative boundary.
FINLAND_BOUNDS = (19.0, 59.4, 31.7, 70.2)
FINLAND_ARCHIVE_BYTES = 2 * 1024**3
TILE_SIZE = 256
MAX_INPUT_BYTES = 1024**3
MAX_ARCHIVE_BYTES = 256 * 1024**2
WEB_MERCATOR_WIDTH = 2 * math.pi * 6_378_137
LICENSE = "https://creativecommons.org/licenses/by/4.0/"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def run(*command: str, capture: bool = False) -> str:
    """Use existing geospatial tools, never a remote URL or a shell command."""
    result = subprocess.run(
        command,
        check=True,
        text=True,
        stdout=subprocess.PIPE if capture else None,
        env={**os.environ, "GDAL_CACHEMAX": "128", "GDAL_NUM_THREADS": "2"},
    )
    return result.stdout.strip() if capture else ""


def record(path: Path) -> dict:
    with path.open("rb") as stream:
        return {
            "bytes": path.stat().st_size,
            "sha256": hashlib.file_digest(stream, "sha256").hexdigest(),
        }


def validate_source_info(info: dict, epsg: str, resolution: int) -> None:
    """Reject incompatible inputs rather than guessing their meaning."""
    bands = info.get("bands", [])
    transform = info.get("geoTransform", [])
    if (
        info.get("driverShortName") != "GTiff"
        or "EPSG:3067" not in epsg.splitlines()
        or len(bands) != 1
        or bands[0].get("type") != "Byte"
        or bands[0].get("colorInterpretation") not in {"Gray", "Undefined"}
        or len(transform) != 6
        or not math.isclose(transform[1], resolution, abs_tol=0.001)
        or not math.isclose(transform[5], -resolution, abs_tol=0.001)
        or transform[2] != 0
        or transform[4] != 0
    ):
        raise ValueError(
            f"Expected a {resolution} m grayscale Byte GeoTIFF in EPSG:3067"
        )
    width, height = info["size"]
    if not (0 < width * height <= 100_000_000):
        raise ValueError("Hillshade source pixel budget exceeded")


def source_metadata(path: Path) -> dict:
    """Retain the optional MML delivery sidecar without inventing a survey date."""
    metadata = path.with_name(path.stem + "_metadata.txt")
    if not metadata.exists():
        return {}
    if (
        not metadata.is_file()
        or metadata.is_symlink()
        or metadata.stat().st_size > 16_384
    ):
        raise ValueError("Invalid MML source metadata file")
    fields = {}
    for line in metadata.read_text(encoding="utf-8-sig").splitlines():
        key, separator, value = line.partition(":")
        if separator:
            fields[key.strip()] = value.strip()
    if (
        fields.get("Koordinaatisto", "").lower() != "etrs-tm35fin"
        or fields.get("Tiedostomuoto", "").upper() != "TIFF"
        or fields.get("Karttalehtitunnus") != path.stem
    ):
        raise ValueError("MML metadata does not match the GeoTIFF")
    updated = fields.get("Päivitetty", "")
    if not datetime.fromisoformat(updated.replace("Z", "+00:00")).tzinfo:
        raise ValueError("MML metadata update date must include a timezone")
    return {
        "metadata": {
            "file": metadata.name,
            "sheet": path.stem,
            "updated": updated,
            **record(metadata),
        }
    }


def source_files(
    directory: Path, resolution: int, finland: bool = False
) -> dict[Path, dict]:
    files = sorted(
        path
        for path in directory.rglob("*")
        if path.suffix.lower() in {".tif", ".tiff"}
    )
    # The historic sheet index has 122 parent sheets; this broad guard
    # catches accidental regional inputs, not missing sheets in a delivery.
    minimum_files = 100 if finland else 1
    maximum_files = 256 if finland else 128
    if not minimum_files <= len(files) <= maximum_files or any(
        not path.is_file() or path.is_symlink() for path in files
    ):
        raise ValueError(
            f"Supply {minimum_files}–{maximum_files} extracted public GeoTIFF "
            "files, without symlinks"
        )
    if finland and len({path.stem.upper() for path in files}) != len(files):
        raise ValueError("Duplicate Finland source sheet names")
    if sum(path.stat().st_size for path in files) > (
        2 * MAX_INPUT_BYTES if finland else MAX_INPUT_BYTES
    ):
        raise ValueError("Hillshade source byte budget exceeded")
    sources = {}
    for path in files:
        info = json.loads(run("gdalinfo", "-json", str(path), capture=True))
        epsg = run("gdalsrsinfo", "-o", "epsg", str(path), capture=True).strip()
        validate_source_info(info, epsg, resolution)
        west, pixel_width, _, north, _, pixel_height = info["geoTransform"]
        width, height = info["size"]
        sources[path] = {
            **record(path),
            "bounds_epsg3067": [
                west,
                north + height * pixel_height,
                west + width * pixel_width,
                north,
            ],
            **source_metadata(path),
        }
    return sources


def inspect_mbtiles(
    path: Path, max_zoom: int, max_tiles: int = 20_000
) -> dict[int, int]:
    """Verify every generated tile has the expected PNG dimensions and zooms."""
    counts: dict[int, int] = {}
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as connection:
        for zoom, header in connection.execute(
            "SELECT zoom_level, substr(tile_data, 1, 24) FROM tiles"
        ):
            if (
                len(header) != 24
                or header[:8] != PNG_SIGNATURE
                or header[12:16] != b"IHDR"
                or struct.unpack(">II", header[16:24]) != (TILE_SIZE, TILE_SIZE)
                or not MIN_ZOOM <= zoom <= max_zoom
            ):
                raise ValueError("Unexpected hillshade raster tile format or zoom")
            counts[zoom] = counts.get(zoom, 0) + 1
        if set(counts) != set(range(MIN_ZOOM, max_zoom + 1)):
            raise ValueError(
                f"Hillshade overview pyramid is incomplete: found {sorted(counts)}, "
                f"expected {list(range(MIN_ZOOM, max_zoom + 1))}"
            )
        if sum(counts.values()) > max_tiles:
            raise ValueError("Hillshade tile budget exceeded")
    return counts


def build_zoom(
    vrt: Path,
    warped: Path,
    mbtiles: Path,
    zoom: int,
    resampling: str,
    bounds: tuple[float, float, float, float] = BOUNDS,
) -> None:
    """Let GDAL encode one zoom at its exact Web Mercator pixel resolution."""
    pixel_size = WEB_MERCATOR_WIDTH / (TILE_SIZE * 2**zoom)
    run(
        "gdalwarp",
        "-of",
        "GTiff",
        "-t_srs",
        "EPSG:3857",
        "-te_srs",
        "EPSG:4326",
        "-te",
        *(str(value) for value in bounds),
        "-tr",
        str(pixel_size),
        str(pixel_size),
        "-tap",
        "-r",
        resampling,
        "-dstalpha",
        "-wm",
        "128",
        "-co",
        "TILED=YES",
        "-co",
        "COMPRESS=DEFLATE",
        str(vrt),
        str(warped),
    )
    run(
        "gdal_translate",
        "-of",
        "MBTILES",
        "-co",
        "TILE_FORMAT=PNG",
        "-co",
        f"BLOCKSIZE={TILE_SIZE}",
        "-co",
        "ZOOM_LEVEL_STRATEGY=AUTO",
        "-co",
        "RESAMPLING=BILINEAR",
        "-co",
        "TYPE=overlay",
        str(warped),
        str(mbtiles),
    )


def append_zoom(database: Path, level: Path, zoom: int) -> None:
    """Copy GDAL-generated tiles unchanged; reject unexpected levels or duplicates."""
    with closing(sqlite3.connect(database, uri=True)) as connection, connection:
        connection.execute("ATTACH DATABASE ? AS level", (level.as_uri() + "?mode=ro",))
        levels = connection.execute(
            "SELECT DISTINCT zoom_level FROM level.tiles"
        ).fetchall()
        if levels != [(zoom,)]:
            raise ValueError(f"Expected GDAL zoom {zoom}, found {levels}")
        connection.execute(
            "INSERT INTO tiles (zoom_level, tile_column, tile_row, tile_data) "
            "SELECT zoom_level, tile_column, tile_row, tile_data FROM level.tiles"
        )
        connection.execute("DELETE FROM metadata WHERE name IN ('minzoom', 'maxzoom')")
        connection.execute(
            "INSERT INTO metadata (name, value) "
            "SELECT 'minzoom', MIN(zoom_level) FROM tiles "
            "UNION ALL SELECT 'maxzoom', MAX(zoom_level) FROM tiles"
        )


def build(
    source: Path, output: Path, resolution: int, delivered: str, finland: bool = False
) -> dict:
    if finland and resolution != 32:
        raise ValueError("The Finland candidate requires 32 m source sheets")
    bounds = FINLAND_BOUNDS if finland else BOUNDS
    archive_limit = FINLAND_ARCHIVE_BYTES if finland else MAX_ARCHIVE_BYTES
    # National processing is still a development candidate, not an installer.
    minimum_free = 12 if finland else 2
    if date.fromisoformat(delivered).isoformat() != delivered:
        raise ValueError("Use the MML delivery date in YYYY-MM-DD format")
    if not source.is_dir() or output.exists() or output.is_relative_to(source):
        raise ValueError("Supply an existing input directory and a new separate output")
    for tool in (
        "gdalinfo",
        "gdalsrsinfo",
        "gdalbuildvrt",
        "gdalwarp",
        "gdal_translate",
        "pmtiles",
    ):
        if not shutil.which(tool):
            raise RuntimeError(f"Required development tool not installed: {tool}")
    files = source_files(source, resolution, finland)
    sources = {
        str(path.relative_to(source)): details for path, details in files.items()
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(output.parent).free < minimum_free * 1024**3:
        raise RuntimeError(f"At least {minimum_free} GiB free disk space is required")
    max_zoom = ZOOM_BY_RESOLUTION[resolution]
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="hillshade-", dir=output.parent) as temp:
        work = Path(temp)
        vrt = work / "source.vrt"
        warped = work / "warped.tif"
        mbtiles = work / "hillshade.mbtiles"
        archive = work / "hillshade.pmtiles"
        # Alpha preserves uncovered pixels and source nodata. A blank region
        # must not render as a black rectangle on the normal basemap.
        run(
            "gdalbuildvrt",
            "-strict",
            "-addalpha",
            str(vrt),
            *(str(path) for path in files),
        )
        # gdaladdo stops building overviews when the region is smaller than
        # a tile. Generate each bounded zoom independently instead, preserving
        # the requested low zooms even for a partial sheet.
        build_zoom(vrt, warped, mbtiles, max_zoom, "bilinear", bounds)
        warped.unlink()
        for zoom in range(max_zoom - 1, MIN_ZOOM - 1, -1):
            level = work / f"zoom-{zoom}.mbtiles"
            level_raster = work / f"zoom-{zoom}.tif"
            build_zoom(vrt, level_raster, level, zoom, "average", bounds)
            append_zoom(mbtiles, level, zoom)
            level_raster.unlink()
            level.unlink()
        counts = inspect_mbtiles(mbtiles, max_zoom, 50_000 if finland else 20_000)
        run("pmtiles", "convert", str(mbtiles), str(archive))
        run("pmtiles", "verify", str(archive))
        if not 127 < archive.stat().st_size <= archive_limit:
            raise ValueError("Hillshade archive exceeds size budget or is empty")
        manifest = {
            "schema": 1,
            "status": "finland-preview" if finland else "regional-preview",
            "source": "Maanmittauslaitos Rinnevarjoste",
            "license": LICENSE,
            "changes": "mosaicked, cropped, reprojected and resampled",
            "format": "pmtiles",
            "resolution_m": resolution,
            "delivered": delivered,
            "bounds": list(bounds),
            "tile_size": TILE_SIZE,
            "min_zoom": MIN_ZOOM,
            "max_zoom": max_zoom,
            "source_files": sources,
            "tiles_by_zoom": counts,
            "elapsed_seconds": round(time.monotonic() - start, 2),
            "tools": {
                "gdal": run("gdalinfo", "--version", capture=True),
                "pmtiles": run("pmtiles", "version", capture=True),
            },
            "archive": record(archive),
        }
        manifest_text = json.dumps(manifest, indent=2) + "\n"
        if len(manifest_text.encode("utf-8")) > (256 if finland else 64) * 1024:
            raise ValueError("Hillshade manifest exceeds size budget")
        output.mkdir()
        archive.rename(output / "hillshade.pmtiles")
        (output / "hillshade.json").write_text(manifest_text)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument(
        "--resolution", required=True, type=int, choices=ZOOM_BY_RESOLUTION
    )
    parser.add_argument(
        "--delivered", required=True, help="MML delivery date YYYY-MM-DD"
    )
    parser.add_argument(
        "--finland",
        action="store_true",
        help="Build a national 32 m development candidate",
    )
    args = parser.parse_args()
    manifest = build(
        args.source.resolve(),
        args.output.resolve(),
        args.resolution,
        args.delivered,
        args.finland,
    )
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
