"""Build generalized elevation-band polygons from the existing KM10 snapshot."""

from pathlib import Path

import numpy as np
from osgeo import gdal, ogr, osr

gdal.UseExceptions()
ogr.UseExceptions()


def build() -> None:
    sheets = sorted(
        str(path)
        for path in Path("/input").rglob("*")
        if path.suffix.lower() in {".tif", ".tiff"} and ".partial" not in path.parts
    )
    if len(sheets) < 1000:
        raise ValueError("Incomplete KM10 snapshot")
    gdal.SetCacheMax(256 * 1024 * 1024)
    mosaic = gdal.BuildVRT("/vsimem/km10.vrt", sheets, strict=True, VRTNodata=-9999)
    # A 250 m grid is for overview colors, not elevation analysis or navigation.
    coarse = gdal.Warp(
        "",
        mosaic,
        format="MEM",
        dstSRS="EPSG:3067",
        xRes=250,
        yRes=250,
        resampleAlg="average",
        dstNodata=-9999,
        warpMemoryLimit=256,
    )
    if coarse.RasterXSize * coarse.RasterYSize > 30_000_000:
        raise ValueError("Unexpected KM10 extent")
    values = coarse.ReadAsArray()
    valid = np.isfinite(values) & (values != -9999)
    bands = np.digitize(values, [100, 200, 400, 600, 800, 1000]).astype(np.uint8)
    bands[~valid] = 255
    mask = gdal.GetDriverByName("MEM").Create(
        "", coarse.RasterXSize, coarse.RasterYSize, 1, gdal.GDT_Byte
    )
    mask.GetRasterBand(1).WriteArray(valid.astype(np.uint8))
    raster = gdal.GetDriverByName("MEM").Create(
        "", coarse.RasterXSize, coarse.RasterYSize, 1, gdal.GDT_Byte
    )
    raster.SetGeoTransform(coarse.GetGeoTransform())
    raster.SetProjection(coarse.GetProjection())
    raster.GetRasterBand(1).WriteArray(bands)
    grid = osr.SpatialReference()
    grid.ImportFromEPSG(3067)
    output = ogr.GetDriverByName("GPKG").CreateDataSource("/data/relief.gpkg")
    layer = output.CreateLayer("relief", grid, ogr.wkbPolygon)
    layer.CreateField(ogr.FieldDefn("band", ogr.OFTInteger))
    gdal.Polygonize(raster.GetRasterBand(1), mask.GetRasterBand(1), layer, 0)
    print(f"Generated {layer.GetFeatureCount():,} elevation-band polygons", flush=True)
    output = None


if __name__ == "__main__":
    build()
