"""Generate national public KM10 contours using GDAL's lazy raster mosaic."""

import json
import shutil
import time
from pathlib import Path

from osgeo import gdal, ogr, osr

gdal.UseExceptions()
ogr.UseExceptions()
NODATA = -9999
MIN_FREE_BYTES = 10_000_000_000


def build() -> None:
    source = Path("/input")
    index = ogr.Open(str(source / "2019.shp"))
    if index is None:
        raise ValueError("Missing CSC map-sheet index")
    index_layer = index.GetLayer()
    expected = []
    for feature in index_layer:
        location = feature.GetField("location")
        if not isinstance(location, str) or not location:
            raise ValueError("Missing map-sheet filename in CSC index")
        expected.append(Path(location).name)
    sheets = sorted(
        path
        for path in source.rglob("*")
        if path.is_file()
        and ".partial" not in path.relative_to(source).parts
        and path.suffix.lower() in {".tif", ".tiff"}
    )
    # The published spatial index is an independent completeness check.
    if len(expected) < 1000 or sorted(expected) != sorted(p.name for p in sheets):
        raise ValueError(
            f"Incomplete CSC snapshot: {len(expected)} indexed, "
            f"{len(sheets)} downloaded"
        )
    grid = osr.SpatialReference()
    grid.ImportFromEPSG(3067)
    for sheet in sheets:
        raster = gdal.Open(str(sheet))
        transform = raster.GetGeoTransform()
        if (
            raster.GetDriver().ShortName != "GTiff"
            or raster.RasterCount != 1
            or not raster.GetSpatialRef()
            or not raster.GetSpatialRef().IsSame(grid)
            or raster.RasterXSize * raster.RasterYSize > 25_000_000
            or abs(transform[1] - 10) > 0.001
            or abs(transform[5] + 10) > 0.001
            or transform[2] != 0
            or transform[4] != 0
        ):
            raise ValueError(f"Unexpected KM10 sheet: {sheet.name}")
        raster = None
    print(f"Validated {len(sheets):,} indexed KM10 sheets", flush=True)
    # A VRT is a lazy mosaic, not a second country-sized raster. Contouring
    # across sheet borders avoids creating artificial contour endpoints.
    gdal.SetCacheMax(512 * 1024 * 1024)
    mosaic = gdal.BuildVRT(
        "/vsimem/country.vrt",
        [str(sheet) for sheet in sheets],
        resolution="user",
        xRes=10,
        yRes=10,
        VRTNodata=NODATA,
        strict=True,
    )
    if mosaic.RasterXSize > 100_000 or mosaic.RasterYSize > 150_000:
        raise ValueError("Unexpected national raster extent")
    band = mosaic.GetRasterBand(1)
    output = ogr.GetDriverByName("GPKG").CreateDataSource("/data/building.gpkg")
    layer = output.CreateLayer(
        "contours", grid, ogr.wkbLineString, options=["SPATIAL_INDEX=NO"]
    )
    layer.CreateField(ogr.FieldDefn("elevation", ogr.OFTInteger))
    layer.CreateField(ogr.FieldDefn("detail", ogr.OFTString))
    last_progress = -1
    started = time.monotonic()

    def progress(fraction, _message, _data):
        nonlocal last_progress
        percent = int(fraction * 100)
        if percent != last_progress:
            if shutil.disk_usage("/data").free < MIN_FREE_BYTES:
                print("Stopping: less than 10 GB of free disk space", flush=True)
                return 0
            print(
                f"Generating contours: {percent}% ({time.monotonic() - started:.0f}s)",
                flush=True,
            )
            last_progress = percent
        return 1

    # Batch writes into a transaction on a disposable, unpublished file.
    layer.StartTransaction()
    result = gdal.ContourGenerate(
        band, 5, 0, [], 1, NODATA, layer, -1, 0, callback=progress
    )
    if result != 0:
        raise RuntimeError("GDAL contour generation interrupted")
    layer.CommitTransaction()
    count = layer.GetFeatureCount()
    if count <= 0:
        raise ValueError("No national contours generated")
    layer = None
    output.ExecuteSQL(
        "UPDATE contours SET detail = CASE WHEN elevation % 50 = 0 THEN 'major' "
        "WHEN elevation % 10 = 0 THEN 'intermediate' ELSE 'minor' END"
    )
    output = None
    Path("/data/contour-report.json").write_text(
        json.dumps(
            {
                "sheets": len(sheets),
                "features": count,
                "raster_width": mosaic.RasterXSize,
                "raster_height": mosaic.RasterYSize,
                "seconds": round(time.monotonic() - started, 1),
            }
        )
        + "\n"
    )
    print(f"Generated {count:,} contour lines", flush=True)


if __name__ == "__main__":
    build()
