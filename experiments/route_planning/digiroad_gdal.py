"""GDAL 3.6-compatible conversion, executed inside the disposable container."""

import gzip
import json
import tempfile
from pathlib import Path

from osgeo import gdal

gdal.UseExceptions()


def convert(source: Path, destination: Path) -> None:
    # Explicit driver selection through OpenEx works with GDAL 3.6, whose
    # ogr2ogr CLI does not have the newer -if option.
    dataset = gdal.OpenEx(
        "/vsigzip/" + str(source), gdal.OF_VECTOR, allowed_drivers=["GeoJSONSeq"]
    )
    if dataset is None:
        raise RuntimeError("Cannot open compressed road sequence")
    last_percent = -5

    def progress(complete, _message, _data):
        nonlocal last_percent
        percent = int(complete * 100)
        if percent >= last_percent + 5:
            print(f"GDAL conversion: {percent}%", flush=True)
            last_percent = percent
        return 1

    output = gdal.VectorTranslate(
        str(destination),
        dataset,
        options=gdal.VectorTranslateOptions(
            options=[
                "-f",
                "GPKG",
                "-nln",
                "roads",
                "-a_srs",
                "EPSG:4326",
                "-nlt",
                "LINESTRING",
                "-lco",
                "SPATIAL_INDEX=NO",
                "-gt",
                "65536",
            ],
            callback=progress,
        ),
    )
    if output is None:
        raise RuntimeError("Road conversion failed")
    output = None
    dataset = None


def smoke_test() -> None:
    """Fail quickly on incompatible drivers before decoding the national input."""
    with tempfile.TemporaryDirectory() as directory:
        source = Path(directory) / "roads.geojsonseq.gz"
        destination = Path(directory) / "roads.gpkg"
        feature = {
            "type": "Feature",
            "geometry": {
                "type": "LineString",
                "coordinates": [[25.0, 60.0], [25.001, 60.001]],
            },
            "properties": {"osm_id": "w1", "condition": 3, "seasonal_code": ""},
        }
        with gzip.open(source, "wt", encoding="utf-8") as stream:
            stream.write(json.dumps(feature) + "\n")
            feature["properties"]["osm_id"] = "w2"
            stream.write(json.dumps(feature) + "\n")
        convert(source, destination)
        result = gdal.OpenEx(str(destination), gdal.OF_VECTOR)
        layer = result.GetLayerByName("roads")
        row = layer.GetNextFeature()
        if (
            row.GetField("osm_id") != "w1"
            or row.GetField("condition") != 3
            or layer.GetFeatureCount() != 2
        ):
            raise RuntimeError("GDAL conversion smoke test failed")
        row = None
        layer = None
        result = None


if __name__ == "__main__":
    smoke_test()
    print("GDAL compressed sequence smoke test passed", flush=True)
    convert(Path("/data/roads.geojsonseq.gz"), Path("/data/building.gpkg"))
