"""Verify migration and the public-only backup exclusion declaration."""

import ast
from io import BytesIO
from pathlib import Path
from runpy import run_path
from zipfile import ZipFile

import pytest
import yaml

APP_DIRECTORY = (
    Path(__file__).parents[1] / "custom_components/trackatlas/valhalla_finland"
)
# The app runs independently of Core and must not require vault dependencies.
migrate_map_cache = run_path(str(APP_DIRECTORY / "map_cache.py"))["migrate_map_cache"]


def test_app_scripts_support_python_310():
    for script in APP_DIRECTORY.glob("*.py"):
        ast.parse(script.read_text(encoding="utf-8"), feature_version=(3, 10))


COUNTRY_SELECTIONS = (
    "estonia",
    "finland",
    "norway",
    "sweden",
    "estonia-finland",
    "estonia-norway",
    "estonia-sweden",
    "finland-norway",
    "finland-sweden",
    "norway-sweden",
    "estonia-finland-norway",
    "estonia-finland-sweden",
    "estonia-norway-sweden",
    "finland-norway-sweden",
    "estonia-finland-norway-sweden",
)


def test_all_country_graphs_move_without_copying_settings(tmp_path):
    options = tmp_path / "options.json"
    options.write_text('{"countries":["finland"]}')
    unrelated = tmp_path / "unrelated"
    unrelated.mkdir()
    original_inodes = {}
    for country in COUNTRY_SELECTIONS:
        graph = tmp_path / country
        graph.mkdir()
        archive = graph / "valhalla_tiles.tar"
        archive.write_text(country)
        original_inodes[country] = archive.stat().st_ino

    migrate_map_cache(tmp_path)
    migrate_map_cache(tmp_path)

    for country in COUNTRY_SELECTIONS:
        assert not (tmp_path / country).exists()
        archive = tmp_path / "map_cache" / country / "valhalla_tiles.tar"
        assert archive.read_text() == country
        assert archive.stat().st_ino == original_inodes[country]
    assert options.read_text() == '{"countries":["finland"]}'
    assert unrelated.is_dir()


def test_migration_resumes_after_partial_move(tmp_path):
    cache = tmp_path / "map_cache"
    cache.mkdir()
    (cache / "finland").mkdir()
    (tmp_path / "norway").mkdir()

    migrate_map_cache(tmp_path)

    assert (cache / "finland").is_dir()
    assert (cache / "norway").is_dir()
    assert not (tmp_path / "norway").exists()


def test_conflict_fails_before_moving_any_graph(tmp_path):
    (tmp_path / "estonia").mkdir()
    (tmp_path / "finland").mkdir()
    cache = tmp_path / "map_cache"
    cache.mkdir()
    (cache / "finland").mkdir()

    with pytest.raises(ValueError, match="Both .* exist"):
        migrate_map_cache(tmp_path)

    assert (tmp_path / "estonia").is_dir()
    assert (tmp_path / "finland").is_dir()
    assert (cache / "finland").is_dir()
    assert not (cache / "estonia").exists()


@pytest.mark.parametrize("invalid_path", ["map_cache", "finland", "map_cache/finland"])
@pytest.mark.parametrize("kind", ["file", "symlink"])
def test_migration_rejects_non_directory_paths(tmp_path, invalid_path, kind):
    path = tmp_path / invalid_path
    path.parent.mkdir(exist_ok=True)
    if kind == "file":
        path.touch()
    else:
        path.symlink_to(tmp_path / "absent")
    (tmp_path / "estonia").mkdir()

    with pytest.raises(ValueError, match="Expected a directory"):
        migrate_map_cache(tmp_path)

    assert (tmp_path / "estonia").is_dir()


def test_fresh_install_creates_empty_cache(tmp_path):
    migrate_map_cache(tmp_path)

    assert list((tmp_path / "map_cache").iterdir()) == []


def test_backup_exclusion_only_names_reproducible_public_cache():
    config = yaml.safe_load((APP_DIRECTORY / "config.yaml").read_text())
    # This verifies the manifest, not Supervisor's real backup behavior.
    assert config["backup_exclude"] == ["map_cache", "map_cache/**"]


def test_downloaded_app_includes_migration_and_backup_configuration():
    app_archive = run_path(str(APP_DIRECTORY.parent / "road_setup.py"))["_app_archive"]
    with ZipFile(BytesIO(app_archive(("finland", "sweden")))) as archive:
        assert set(archive.namelist()) == {
            "valhalla_finland/config.yaml",
            "valhalla_finland/Dockerfile",
            "valhalla_finland/run.sh",
            "valhalla_finland/map_cache.py",
            "valhalla_finland/graph_lifecycle.py",
            "valhalla_finland/public_map.py",
            "valhalla_finland/pavement_source.py",
            "valhalla_finland/condition_estimate.py",
        }
        dockerfile = archive.read("valhalla_finland/Dockerfile").decode()
        for line in dockerfile.splitlines():
            if line.startswith("COPY "):
                source = line.split()[1]
                # The archive manifest intentionally selects requested countries.
                if source != "config.yaml":
                    assert (
                        archive.read(f"valhalla_finland/{source}")
                        == (APP_DIRECTORY / source).read_bytes()
                    )
        config = yaml.safe_load(archive.read("valhalla_finland/config.yaml"))
        expected_config = yaml.safe_load((APP_DIRECTORY / "config.yaml").read_text())
        expected_config["options"]["countries"] = ["finland", "sweden"]
        assert config == expected_config
        assert config["backup_exclude"] == ["map_cache", "map_cache/**"]
        assert (
            archive.read("valhalla_finland/map_cache.py")
            == (APP_DIRECTORY / "map_cache.py").read_bytes()
        )


def test_graph_lifecycle_retains_old_graph_and_is_independent(tmp_path, monkeypatch):
    import hashlib
    import sys

    monkeypatch.syspath_prepend(str(APP_DIRECTORY))
    lifecycle_class = run_path(str(APP_DIRECTORY / "graph_lifecycle.py"))[
        "GraphLifecycle"
    ]
    cache = tmp_path / "map_cache"
    cache.mkdir()
    lifecycle = lifecycle_class(tmp_path, "finland")

    def graph(path, label):
        path.mkdir(exist_ok=True)
        (path / "valhalla.json").write_text("{}")
        (path / "valhalla_tiles.tar").write_text(label)

    graph(lifecycle.active, "old")
    unrelated = cache / "planner-finland"
    unrelated.mkdir()
    source = tmp_path / "graph-finland.osm.pbf"
    source.write_bytes(b"test extract")
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    request = f"update:finland:{digest}:0000000000000001"
    assert lifecycle.record_request(request)
    assert not lifecycle.record_request(request)
    with pytest.raises(ValueError, match="selected countries"):
        lifecycle_class(tmp_path, "sweden").record_request(request)
    lifecycle.prepare(source, digest)
    graph(lifecycle.candidate, "new")
    lifecycle.publish(lifecycle.candidate)
    assert (lifecycle.active / "valhalla_tiles.tar").read_text() == "new"
    assert (lifecycle.previous / "valhalla_tiles.tar").read_text() == "old"
    with pytest.raises(ValueError, match="version changed"):
        lifecycle.rollback(digest)
    lifecycle.rollback("0" * 64)
    assert (lifecycle.active / "valhalla_tiles.tar").read_text() == "old"
    lifecycle.active.rename(lifecycle.journal)
    lifecycle.recover()
    assert (lifecycle.active / "valhalla_tiles.tar").read_text() == "old"
    assert unrelated.exists()
    assert lifecycle.marker.exists()
    sys.modules.pop("map_cache", None)


@pytest.mark.parametrize("replacement", [b"longer extract", b"x"])
def test_graph_stage_rejects_source_size_changes(tmp_path, monkeypatch, replacement):
    import hashlib
    import shutil

    monkeypatch.syspath_prepend(str(APP_DIRECTORY))
    lifecycle_class = run_path(str(APP_DIRECTORY / "graph_lifecycle.py"))[
        "GraphLifecycle"
    ]
    (tmp_path / "map_cache").mkdir()
    lifecycle = lifecycle_class(tmp_path, "finland")
    source = tmp_path / "source.pbf"
    original = b"extract"
    source.write_bytes(original)
    disk_usage = shutil.disk_usage

    def mutate(path):
        source.write_bytes(replacement)
        return disk_usage(path)

    monkeypatch.setattr(shutil, "disk_usage", mutate)
    with pytest.raises(ValueError, match="size changed"):
        lifecycle.prepare(source, hashlib.sha256(original).hexdigest())
    assert (lifecycle.candidate / "selected.osm.pbf").stat().st_size <= len(original)


def test_approved_graph_rebuild_quarantines_incomplete_active(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.syspath_prepend(str(APP_DIRECTORY))
    lifecycle_class = run_path(str(APP_DIRECTORY / "graph_lifecycle.py"))[
        "GraphLifecycle"
    ]
    (tmp_path / "map_cache").mkdir()
    lifecycle = lifecycle_class(tmp_path, "finland")
    lifecycle.active.mkdir()
    (lifecycle.active / "incomplete").write_text("preserve")
    for path in (lifecycle.previous, lifecycle.candidate):
        path.mkdir()
        (path / "valhalla.json").write_text("{}")
        (path / "valhalla_tiles.tar").write_text("graph")
    (lifecycle.candidate / "graph-source.sha256").write_text("a" * 64)
    lifecycle.publish(lifecycle.candidate)
    assert lifecycle.metadata()["selected"] == "a" * 64
    assert lifecycle.previous.is_dir()
    assert list(lifecycle.cache.glob(".graph-invalid-finland-*/graph/incomplete"))
    (lifecycle.active / "graph-source.sha256").write_text("b" * 64)
    lifecycle.recover()
    assert lifecycle.metadata()["selected"] == "a" * 64
    assert "differs from saved selection" in capsys.readouterr().out
