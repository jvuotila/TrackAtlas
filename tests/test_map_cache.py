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
            "valhalla_finland/public_map.py",
        }
        config = yaml.safe_load(archive.read("valhalla_finland/config.yaml"))
        assert config["options"]["countries"] == ["finland", "sweden"]
        assert config["backup_exclude"] == ["map_cache", "map_cache/**"]
        assert (
            archive.read("valhalla_finland/map_cache.py")
            == (APP_DIRECTORY / "map_cache.py").read_bytes()
        )
