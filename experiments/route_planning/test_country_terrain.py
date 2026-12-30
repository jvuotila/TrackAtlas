"""Public terrain checkpoint and publication validation tests."""

import json
import subprocess

import pytest
import yaml

from experiments.route_planning import run_country_terrain as builder


def test_download_reuses_verified_snapshot_and_rejects_changed_files(
    tmp_path, monkeypatch
):
    calls = []
    files = {
        f"K2/K23/sheet{i}.tif": {"bytes": 12, "sha256": "fixture"} for i in range(1000)
    }
    monkeypatch.setattr(builder, "source_files", lambda _: files.copy())
    monkeypatch.setattr(builder, "require_space", lambda _: None)
    monkeypatch.setattr(
        builder.subprocess, "run", lambda command, **_: calls.append(command)
    )
    manifest = builder.download(tmp_path)
    assert manifest["snapshot"] == 2019
    assert "--partial" in calls[0]
    assert builder.SOURCE in calls[0]
    assert builder.download(tmp_path) == manifest
    assert len(calls) == 1
    files["K2/K23/sheet1.tif"] = {"bytes": 13, "sha256": "changed"}
    with pytest.raises(ValueError, match="Cached source changed"):
        builder.download(tmp_path)


@pytest.mark.parametrize("fail", [False, True])
def test_archive_published_only_after_tile_decoder_succeeds(
    tmp_path, monkeypatch, fail
):
    cache = tmp_path / "map_cache"
    cache.mkdir()
    gpkg = cache / "contours.gpkg"
    gpkg.write_bytes(b"synthetic vector source")
    (tmp_path / "contours.json").write_text("{}")
    monkeypatch.setattr(builder, "require_space", lambda _: None)

    def run(command, **_):
        if command[:2] == ["docker", "run"]:
            assert command[command.index("--network") + 1] == "none"
            (cache / "building.pmtiles").write_bytes(b"synthetic archive")
        return subprocess.CompletedProcess(command, 0)

    def inspect(command, **_):
        if fail:
            raise subprocess.CalledProcessError(1, command)
        return json.dumps({"samples": ["synthetic"]})

    monkeypatch.setattr(builder.subprocess, "run", run)
    monkeypatch.setattr(builder.subprocess, "check_output", inspect)
    source = {"retrieved": "2026-12-29"}
    if fail:
        with pytest.raises(subprocess.CalledProcessError):
            builder.package(tmp_path, source, gpkg)
        assert not (cache / "terrain.json").exists()
        assert not (cache / "contours.pmtiles").exists()
    else:
        builder.package(tmp_path, source, gpkg)
        manifest = json.loads((cache / "terrain.json").read_text())
        assert manifest["format"] == "pmtiles"
        assert manifest["archive"] == builder.record(cache / "contours.pmtiles")
        assert builder.package(tmp_path, source, gpkg) == cache
        (cache / "contours.pmtiles").write_bytes(b"corrupted")
        with pytest.raises(ValueError, match="checkpoint"):
            builder.package(tmp_path, source, gpkg)


def test_national_schema_limits_contour_density_by_zoom():
    schema = yaml.safe_load((builder.HERE / "terrain_country_schema.yml").read_text())
    assert schema["args"] == {"minzoom": 9, "maxzoom": 14}
    assert schema["is_overlay"] is True
    assert schema["sources"]["terrain"]["projection"] == "EPSG:3067"
    layer = schema["layers"][0]["features"][0]
    assert layer["min_zoom"]["default_value"] == 13
    assert layer["min_zoom"]["overrides"] == {
        9: {"detail": "major"},
        11: {"detail": "intermediate"},
    }
    assert layer["attributes"] == [
        {"key": "elevation", "tag_value": "elevation", "type": "integer"}
    ]


@pytest.mark.parametrize("has_download", [False, True])
def test_corrected_funet_module_migrates_only_empty_failed_download(
    tmp_path, has_download
):
    old = {"snapshot": 2019, "source": builder.PRE_MODULE_FIX_SOURCE, "version": 1}
    plan = tmp_path / "terrain-plan.json"
    plan.write_text(json.dumps(old))
    source = tmp_path / "source"
    source.mkdir()
    if has_download:
        (source / "sheet.tif").write_bytes(b"existing data")
        with pytest.raises(ValueError, match="Incompatible"):
            builder.ensure_plan(tmp_path)
        assert json.loads(plan.read_text()) == old
    else:
        builder.ensure_plan(tmp_path)
        assert json.loads(plan.read_text()) == {**old, "source": builder.SOURCE}
        builder.ensure_plan(tmp_path)
    assert builder.SOURCE == (
        "rsync://rsync.nic.funet.fi/ftp/index/geodata/mml/dem10m/2019/"
    )
