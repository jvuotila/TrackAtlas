"""Generate regional contours inside a disposable GDAL container.

Only public KM10 GeoTIFF sheets are mounted. The output has no user data.
"""

import sys
from pathlib import Path

from osgeo import gdal, ogr, osr

gdal.UseExceptions()
ogr.UseExceptions()


def build_contours(inputs: list[str], output: Path) -> None:
    """Mosaic before contouring so arbitrary sheet edges do not break lines."""
    national_grid = osr.SpatialReference()
    national_grid.ImportFromEPSG(3067)
    for filename in inputs:
        raster = gdal.Open(filename)
        transform = raster.GetGeoTransform()
        if (
            raster.GetDriver().ShortName != "GTiff"
            or raster.RasterCount != 1
            or raster.RasterXSize * raster.RasterYSize > 25_000_000
            or not raster.GetSpatialRef()
            or not raster.GetSpatialRef().IsSame(national_grid)
            or abs(transform[1] - 10) > 0.001
            or abs(transform[5] + 10) > 0.001
            or transform[2] != 0
            or transform[4] != 0
        ):
            raise ValueError(
                f"Expected a single-band 10 m EPSG:3067 raster: {filename}"
            )
        raster = None

    mosaic = gdal.BuildVRT(
        "/vsimem/km10.vrt",
        inputs,
        resolution="user",
        xRes=10,
        yRes=10,
        VRTNodata=-9999,
        strict=True,
    )
    # Fixed public Tervakoski pilot bounds, never a private route or viewport.
    regional = gdal.Warp(
        "/vsimem/regional.tif",
        mosaic,
        format="GTiff",
        outputBounds=(24.4, 60.68, 24.91, 60.87),
        outputBoundsSRS="EPSG:4326",
        dstSRS="EPSG:3067",
        xRes=10,
        yRes=10,
        dstNodata=-9999,
        outputType=gdal.GDT_Float32,
        resampleAlg="near",
        warpMemoryLimit=128,
    )
    band = regional.GetRasterBand(1)
    mask = band.GetMaskBand().ReadAsArray()
    coverage = float((mask != 0).mean())
    print(f"Regional raster coverage: {coverage:.1%}", flush=True)
    if coverage < 0.95:
        raise ValueError("Incomplete KM10 coverage; download all overlapping sheets")
    # Generate actual raster contours, not lines around raster cells.
    vector = ogr.GetDriverByName("GPKG").CreateDataSource("/data/contours.gpkg")
    layer = vector.CreateLayer("contours", national_grid, ogr.wkbLineString)
    layer.CreateField(ogr.FieldDefn("elevation", ogr.OFTInteger))
    result = gdal.ContourGenerate(band, 5, 0, [], 1, -9999, layer, -1, 0)
    if result != 0 or layer.GetFeatureCount() == 0:
        raise RuntimeError("No contours generated; check that KM10 covers Tervakoski")
    layer = None
    vector = None
    exported = gdal.VectorTranslate(
        str(output),
        "/data/contours.gpkg",
        format="GeoJSON",
        dstSRS="EPSG:4326",
        layerCreationOptions=["RFC7946=YES", "COORDINATE_PRECISION=6"],
    )
    if exported is None:
        raise RuntimeError("GDAL could not export contours")
    exported = None


if __name__ == "__main__":
    build_contours(sys.argv[1:], Path("/data/contours.geojson"))
