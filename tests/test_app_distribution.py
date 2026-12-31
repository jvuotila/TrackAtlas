"""Validate the independently published HAOS app configuration and sources."""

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
    assert config["backup_exclude"] == ["map_cache", "map_cache/**"]
    assert config["map"] == ["share:ro"]
    for name in ("run.sh", "map_cache.py", "graph_lifecycle.py", "public_map.py"):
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
