"""Validate the bounded local raster conversion contract without downloading data."""

import sqlite3
import struct
from pathlib import Path

import pytest

from experiments.route_planning.build_hillshade_pilot import (
    PNG_SIGNATURE,
    append_zoom,
    build,
    inspect_mbtiles,
    source_files,
    source_metadata,
    validate_source_info,
)


def source_info(resolution=8):
    return {
        "driverShortName": "GTiff",
        "geoTransform": [300000, resolution, 0, 6700000, 0, -resolution],
        "bands": [{"type": "Byte", "colorInterpretation": "Gray"}],
        "size": [256, 256],
    }


def test_source_requires_expected_grayscale_resolution_and_crs():
    validate_source_info(source_info(), "EPSG:3067", 8)
    validate_source_info(source_info(32), "EPSG:3067", 32)
    with pytest.raises(ValueError, match="EPSG:3067"):
        validate_source_info(source_info(), "EPSG:3857", 8)
    with pytest.raises(ValueError, match="32 m"):
        validate_source_info(source_info(), "EPSG:3067", 32)
    info = source_info()
    info["bands"][0]["type"] = "Float32"
    with pytest.raises(ValueError, match="grayscale Byte"):
        validate_source_info(info, "EPSG:3067", 8)
    info = source_info()
    info["size"] = [100_001, 100_001]
    with pytest.raises(ValueError, match="pixel budget"):
        validate_source_info(info, "EPSG:3067", 8)


def tile_header(size=256):
    # inspect_mbtiles reads only PNG's first 24 bytes, not its compressed pixels.
    return PNG_SIGNATURE + b"\x00\x00\x00\rIHDR" + struct.pack(">II", size, size)


def make_mbtiles(path: Path, zooms, header):
    with sqlite3.connect(path) as database:
        database.execute("CREATE TABLE tiles (zoom_level INTEGER, tile_data BLOB)")
        database.executemany(
            "INSERT INTO tiles VALUES (?, ?)", [(z, header) for z in zooms]
        )


def test_mbtiles_requires_all_zoom_levels_and_256_pixel_png(tmp_path):
    valid = tmp_path / "valid.mbtiles"
    make_mbtiles(valid, range(8, 12), tile_header())
    assert inspect_mbtiles(valid, 11) == {8: 1, 9: 1, 10: 1, 11: 1}
    gap = tmp_path / "gap.mbtiles"
    make_mbtiles(gap, [8, 10, 11], tile_header())
    with pytest.raises(ValueError, match="incomplete"):
        inspect_mbtiles(gap, 11)
    wrong = tmp_path / "wrong.mbtiles"
    make_mbtiles(wrong, range(8, 12), tile_header(512))
    with pytest.raises(ValueError, match="format or zoom"):
        inspect_mbtiles(wrong, 11)


def test_source_metadata_retains_update_date_and_sheet_separately(tmp_path):
    source = tmp_path / "L4241.tif"
    sidecar = tmp_path / "L4241_metadata.txt"
    assert source_metadata(source) == {}
    sidecar.write_text(
        "Koordinaatisto: etrs-tm35fin \nTiedostomuoto: TIFF \n"
        "Päivitetty: 2025-03-03T04:59:22.382980Z \nKarttalehtitunnus: L4241 \n"
    )
    metadata = source_metadata(source)["metadata"]
    assert metadata["sheet"] == "L4241"
    assert metadata["updated"] == "2025-03-03T04:59:22.382980Z"
    assert metadata["file"] == sidecar.name
    assert len(metadata["sha256"]) == 64
    sidecar.write_text(sidecar.read_text().replace("L4241", "L42"))
    with pytest.raises(ValueError, match="does not match"):
        source_metadata(source)


def make_level(path: Path, zoom: int, tile: bytes):
    # GDAL's ordinary MBTiles schema uses TMS tile coordinates.
    with sqlite3.connect(path) as database:
        database.execute(
            "CREATE TABLE tiles (zoom_level INTEGER, tile_column INTEGER, "
            "tile_row INTEGER, tile_data BLOB, "
            "UNIQUE (zoom_level, tile_column, tile_row))"
        )
        database.execute("CREATE TABLE metadata (name TEXT, value TEXT)")
        database.executemany(
            "INSERT INTO metadata VALUES (?, ?)",
            [("minzoom", str(zoom)), ("maxzoom", str(zoom)), ("format", "png")],
        )
        database.execute("INSERT INTO tiles VALUES (?, 1, 2, ?)", (zoom, tile))


def test_independent_lower_zooms_preserve_tiles_and_update_metadata(tmp_path):
    base = tmp_path / "base.mbtiles"
    make_level(base, 11, tile_header() + b"native")
    for zoom in (10, 9, 8):
        level = tmp_path / f"zoom-{zoom}.mbtiles"
        make_level(level, zoom, tile_header() + bytes([zoom]))
        append_zoom(base, level, zoom)
    assert inspect_mbtiles(base, 11) == {8: 1, 9: 1, 10: 1, 11: 1}
    with sqlite3.connect(base) as database:
        assert dict(database.execute("SELECT name, value FROM metadata")) == {
            "minzoom": "8",
            "maxzoom": "11",
            "format": "png",
        }
        assert database.execute(
            "SELECT tile_column, tile_row, tile_data FROM tiles WHERE zoom_level=8"
        ).fetchone() == (1, 2, tile_header() + bytes([8]))
    with pytest.raises(ValueError, match="Expected GDAL zoom"):
        append_zoom(base, level, 7)
    with pytest.raises(sqlite3.IntegrityError):
        append_zoom(base, level, 8)
    assert inspect_mbtiles(base, 11) == {8: 1, 9: 1, 10: 1, 11: 1}


def test_country_candidate_rejects_high_resolution(tmp_path):
    with pytest.raises(ValueError, match="32 m"):
        build(tmp_path, tmp_path / "output", 8, "2027-01-01", finland=True)


def test_country_source_guard_rejects_regional_and_duplicate_sheets(tmp_path):
    (tmp_path / "L42.tif").touch()
    with pytest.raises(ValueError, match="100–256"):
        source_files(tmp_path, 32, finland=True)
    for index in range(99):
        (tmp_path / f"sheet-{index}.tif").touch()
    nested = tmp_path / "duplicate"
    nested.mkdir()
    (nested / "L42.tif").touch()
    with pytest.raises(ValueError, match="Duplicate"):
        source_files(tmp_path, 32, finland=True)
