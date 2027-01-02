"""Validate the independently published HAOS app configuration and sources."""

import csv
import json
from pathlib import Path
from runpy import run_path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "custom_components/trackatlas/valhalla_finland"
package = run_path(str(ROOT / "scripts/package_valhalla_app.py"))["package"]


def test_store_bundle_keeps_runtime_and_data_contract(tmp_path):
    destination = tmp_path / "store"
    package(destination)
    store = destination / "valhalla_finland"
    config = yaml.safe_load((store / "config.yaml").read_text())
    original = yaml.safe_load((APP / "config.yaml").read_text())
    assert config.pop("image") == "ghcr.io/jvuotila/trackatlas-valhalla"
    assert config == original
    assert (store / "CHANGELOG.md").read_bytes() == (APP / "CHANGELOG.md").read_bytes()
    assert f"## {config['version']}" in (store / "CHANGELOG.md").read_text()
    assert config["backup_exclude"] == ["map_cache", "map_cache/**"]
    assert config["map"] == ["share:ro"]
    for name in (
        "run.sh",
        "map_cache.py",
        "graph_lifecycle.py",
        "public_map.py",
        "pavement_source.py",
        "condition_estimate.py",
    ):
        assert (store / name).read_bytes() == (APP / name).read_bytes()
    assert (
        (store / "Dockerfile")
        .read_bytes()
        .startswith((APP / "Dockerfile").read_bytes())
    )
    assert (store / "LICENSE").read_bytes() == (ROOT / "LICENSE").read_bytes()
    assert not list(destination.rglob("*.pmtiles"))
    assert not list(destination.rglob("*.pbf"))
    assert yaml.safe_load((destination / "repository.yaml").read_text())["name"] == (
        "TrackAtlas Apps"
    )


def test_store_bundle_never_overwrites_existing_directory(tmp_path):
    destination = tmp_path / "store"
    destination.mkdir()
    existing = destination / "keep.txt"
    existing.write_text("existing")
    with pytest.raises(FileExistsError):
        package(destination)
    assert existing.read_text() == "existing"


def test_reviewed_source_versions_and_notices_are_packaged(tmp_path):
    destination = tmp_path / "store"
    package(destination)
    docs = ROOT / "docs/valhalla-distribution"
    base_image = (APP / "Dockerfile").read_text().splitlines()[0].removeprefix("FROM ")
    assert f"`{base_image}`" in (docs / "README.md").read_text()
    app_docs = destination / "valhalla_finland/docs/valhalla-distribution"
    for source in docs.rglob("*"):
        if source.is_file():
            relative = source.relative_to(docs)
            assert (app_docs / relative).read_bytes() == source.read_bytes()
    with (docs / "ubuntu-binary-source.tsv").open() as mapping_file:
        rows = list(csv.DictReader(mapping_file, delimiter="\t"))
    source_records = json.loads((docs / "ubuntu-sources.json").read_text())
    assert {(row["Source"], row["Source version"]) for row in rows} == {
        (record["source"], record["version"]) for record in source_records
    }
    assert all(record["verified"] and record["files"] for record in source_records)
    availability = json.loads((docs / "ubuntu-source-availability.json").read_text())
    assert {url for record in source_records for url in record["files"]} == set(
        availability["files"]
    )
    assert set(availability["files"].values()) == {200}
    expected = "".join(
        f"{row['Package']}\t{row['Version']}\n"
        for row in sorted(rows, key=lambda row: (row["Package"], row["Version"]))
    )
    assert (docs / "ubuntu-packages.tsv").read_text() == expected
    assert (app_docs / "upstream-notices/valhalla/COPYING").is_file()
    assert (app_docs / "upstream-notices/prime_server/COPYING").is_file()
