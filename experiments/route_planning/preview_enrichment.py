"""Build and serve a local QA map from a completed public RP02.3a pilot."""

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from experiments.route_planning.road_enrichment import BOUNDS, reconcile
from experiments.route_planning.run_enrichment_pilot import (
    MAX_COLLECTION_BYTES,
    SOURCES,
    file_sha256,
)

HERE = Path(__file__).resolve().parent


def verify_map_archive(pilot: Path, archive: Path) -> None:
    """Prevent comparison against a different OSM snapshot or map archive."""
    pilot_manifest = json.loads((pilot / "sources.json").read_text())
    country_root = archive.parent.parent
    map_manifest = json.loads((country_root / "map.json").read_text())
    if map_manifest["source"]["sha256"] != pilot_manifest["osm_source_sha256"]:
        raise ValueError("PMTiles and pilot used different OSM snapshots")
    record = map_manifest["archive"]
    if (
        archive.relative_to(country_root).as_posix() != record["filename"]
        or archive.stat().st_size != record["bytes"]
        or file_sha256(archive) != record["sha256"]
    ):
        raise ValueError("PMTiles archive does not match map.json")


def build_preview(pilot: Path, output: Path) -> dict:
    """Recompute diagnostics from original observations, not the stale candidate."""
    manifest = json.loads((pilot / "sources.json").read_text())
    if manifest["bbox"] != list(BOUNDS):
        raise ValueError("Expected the Tervakoski pilot bounds")
    cache = pilot / "map_cache"
    layers = {}
    for name, metadata in manifest["sources"].items():
        if name not in SOURCES or metadata["collection"] != SOURCES[name]:
            raise ValueError("Unexpected pilot source collection")
        path = cache / f"{name}.geojson"
        if (
            path.stat().st_size != metadata["bytes"]
            or path.stat().st_size > MAX_COLLECTION_BYTES
            or file_sha256(path) != metadata["sha256"]
        ):
            raise ValueError(f"Source checksum changed: {name}")
        layers[name] = json.loads(path.read_text())["features"]
    if "surface" not in layers:
        raise ValueError("The QA preview requires a downloaded surface layer")
    road_path = cache / "roads.geojson"
    if road_path.stat().st_size > MAX_COLLECTION_BYTES:
        raise ValueError("Public road export exceeds pilot size limit")
    roads = json.loads(road_path.read_text())["features"]
    report, features = reconcile(roads, layers, qa=True)
    for name, items in (("qa", features), ("digiroad-surface", layers["surface"])):
        (output / f"{name}.geojson").write_text(
            json.dumps(
                {"type": "FeatureCollection", "features": items},
                ensure_ascii=False,
                separators=(",", ":"),
            )
        )
    return {
        **report,
        "status": "unvalidated-pilot",
        "osm_source_sha256": manifest["osm_source_sha256"],
        "roads_geojson_sha256": file_sha256(road_path),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pilot", type=Path, help="Completed public pilot directory")
    parser.add_argument("archive", type=Path, help="Local Finland PMTiles archive")
    args = parser.parse_args()
    pilot = args.pilot.resolve(strict=True)
    archive = args.archive.resolve(strict=True)
    if not archive.is_file():
        parser.error("Expected the public PMTiles archive")
    print("Verifying the public map archive and OSM snapshot…", flush=True)
    verify_map_archive(pilot, archive)
    work = Path(tempfile.mkdtemp(prefix="trackatlas-rp02-qa.", dir=Path.home()))
    cache = work / "map_cache"
    cache.mkdir()
    print(f"Building local Tervakoski QA map: {work}", flush=True)
    report = build_preview(pilot, cache)
    (work / "report.json").write_text(json.dumps(report, indent=2))
    print(
        f"{report['qa_features']} diagnostic lines; original pilot unchanged.",
        flush=True,
    )
    subprocess.run(
        ["node", str(HERE / "serve.mjs"), str(archive), "--enrichment", str(cache)],
        check=True,
    )


if __name__ == "__main__":
    main()
