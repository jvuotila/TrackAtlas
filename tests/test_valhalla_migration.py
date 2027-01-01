"""Offline cross-slug migration: originals remain available for rollback."""

import hashlib
import io
import json
import shutil
import tarfile
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace

import pytest

module = run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/migrate_valhalla_cache.py")
)
migrate = module["migrate"]
inventory = module["inventory"]
markers = module["marker_names"]
MigrationError = module["MigrationError"]
settings = ({"countries": ["finland"]}, {"countries": ["finland"]})


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def put_json(path, value):
    put(path, json.dumps(value).encode())


@pytest.fixture
def appliance(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir()
    new.mkdir()
    for kind, (folder, manifest, archive) in module["PACKAGES"].items():
        payload = b"PMTiles\x03" + kind.encode()
        digest = hashlib.sha256(payload).hexdigest()
        put(old / "map_cache" / folder / archive, payload)
        put_json(
            old / "map_cache" / folder / manifest,
            {"archive": {"bytes": len(payload), "sha256": digest}},
        )
        put_json(
            old / f".trackatlas-managed-{kind}", {"version": 1, "selected": digest}
        )
    graph = old / "map_cache/finland"
    put_json(
        graph / "valhalla.json", {"mjolnir": {"tile_extract": "valhalla_tiles.tar"}}
    )
    with tarfile.open(graph / "valhalla_tiles.tar", "w") as archive:
        content = b"tile"
        member = tarfile.TarInfo("2/000.gph")
        member.size = len(content)
        archive.addfile(member, io.BytesIO(content))
    put(graph / "selected.osm.pbf", b"public extract")
    put_json(
        old / ".trackatlas-graph-finland.json", {"request": None, "selected": "legacy"}
    )
    put(old / "map_cache/.previous-base/finland.pmtiles", b"previous")
    put(old / "map_cache/.graph-previous-sweden/valhalla_tiles.tar", b"previous graph")
    put(old / "map_cache/.partial-digiroad/part", b"partial")
    put_json(old / "options.json", {"map_management_key": "do-not-copy"})
    return old, new


def test_plan_and_copy_preserve_all_public_files(appliance):
    old, new = appliance
    before = inventory(old, markers(old))
    plan = migrate(old, new, settings)
    assert plan["fits"]
    assert len(plan["package_versions"]) == 7
    assert not list(new.iterdir())
    result = migrate(old, new, settings, execute=True)
    assert result["copied"]
    assert inventory(new, markers(new)) == before == inventory(old, markers(old))
    assert not (new / "options.json").exists()
    assert not (new / module["STAGING"]).exists()
    with pytest.raises(MigrationError, match="not unused"):
        migrate(old, new, settings, execute=True)


def test_low_space_never_writes(appliance, monkeypatch):
    old, new = appliance
    monkeypatch.setattr(shutil, "disk_usage", lambda _: SimpleNamespace(free=0))
    assert not migrate(old, new, settings)["fits"]
    with pytest.raises(MigrationError, match="Insufficient"):
        migrate(old, new, settings, execute=True)
    assert not list(new.iterdir())


@pytest.mark.parametrize("kind", ["base", "digiroad", "terrain", "hillshade"])
def test_corrupt_archive_fails_before_copy(appliance, kind):
    old, new = appliance
    folder, _, name = module["PACKAGES"][kind]
    put(old / "map_cache" / folder / name, b"wrong")
    with pytest.raises(MigrationError, match="checksum"):
        migrate(old, new, settings, execute=True)
    assert not list(new.iterdir())


def test_mismatched_selection_fails(appliance):
    old, new = appliance
    put_json(old / ".trackatlas-managed-sea", {"version": 1, "selected": "a" * 64})
    with pytest.raises(MigrationError, match="saved selection"):
        migrate(old, new, settings, execute=True)
    assert not list(new.iterdir())


@pytest.mark.parametrize(
    "change",
    [
        {"countries": ["sweden"]},
        {"map_management_key": "different"},
        {"routing_graph_request": "update:finland"},
    ],
)
def test_settings_mismatch_blocks_copy(appliance, change):
    old, new = appliance
    with pytest.raises(MigrationError):
        migrate(old, new, (settings[0], settings[1] | change), execute=True)
    assert not list(new.iterdir())


def test_symlink_blocks_copy(appliance):
    old, new = appliance
    (old / "map_cache/link").symlink_to(old / "options.json")
    with pytest.raises(MigrationError, match="link"):
        migrate(old, new, settings, execute=True)
    assert not list(new.iterdir())


@pytest.mark.parametrize(
    "name", [".graph-build-finland", ".rollback-base", ".removed-sea"]
)
def test_unresolved_operation_blocks_copy(appliance, name):
    old, new = appliance
    (old / "map_cache" / name).mkdir()
    with pytest.raises(MigrationError, match="Unresolved"):
        migrate(old, new, settings, execute=True)
    assert not list(new.iterdir())


def test_interrupted_copy_leaves_source_available_and_blocks_retry(
    appliance, monkeypatch
):
    old, new = appliance
    before = inventory(old, markers(old))
    original = migrate.__globals__["copy_file"]

    def interrupted(source, dest, expected):
        original(source, dest, expected)
        raise OSError("simulated write interruption")

    monkeypatch.setitem(migrate.__globals__, "copy_file", interrupted)
    with pytest.raises(OSError):
        migrate(old, new, settings, execute=True)
    assert inventory(old, markers(old)) == before
    assert (new / module["STAGING"]).exists()
    assert not (new / "map_cache").exists()
    with pytest.raises(MigrationError, match="not unused"):
        migrate(old, new, settings, execute=True)


def test_supervisor_info_requires_explicit_stopped_identities():
    old, new = "local_valhalla_finland", "1234abcd_valhalla_finland"

    def response(slug, **overrides):
        return json.dumps(
            {
                "result": "ok",
                "data": {
                    "slug": slug,
                    "state": "stopped",
                    "boot": "manual",
                    "watchdog": False,
                    "version": "1.6.1",
                    "options": settings[0],
                }
                | overrides,
            }
        )

    parse = module["supervisor_settings"]
    assert parse(response(old) + response(new), old, new) == settings
    for changes in ({"state": "started"}, {"watchdog": True}, {"boot": "auto"}):
        with pytest.raises(MigrationError, match="stopped"):
            parse(response(old) + response(new, **changes), old, new)
    with pytest.raises(MigrationError):
        parse(response(old) + response(new), old, old)
    with pytest.raises(MigrationError, match="stopped"):
        parse(response(old, state="error") + response(new), old, new)
    assert (
        parse(
            response(old, state="error") + response(new),
            old,
            new,
            old_error_confirmed=True,
        )
        == settings
    )
    for changes in (
        {"state": "started"},
        {"state": "error", "watchdog": True},
        {"state": "error", "boot": "auto"},
    ):
        with pytest.raises(MigrationError, match="stopped"):
            parse(
                response(old, **changes) + response(new),
                old,
                new,
                old_error_confirmed=True,
            )
    with pytest.raises(MigrationError, match="stopped"):
        parse(
            response(old) + response(new, state="error"),
            old,
            new,
            old_error_confirmed=True,
        )


def test_invalid_graph_blocks_copy(appliance):
    old, new = appliance
    put(old / "map_cache/finland/valhalla_tiles.tar", b"")
    with pytest.raises(MigrationError, match="empty"):
        migrate(old, new, settings, execute=True)
    assert not list(new.iterdir())


def test_existing_target_cache_is_never_overwritten(appliance):
    old, new = appliance
    existing = new / "map_cache/important"
    put(existing, b"existing")
    with pytest.raises(MigrationError, match="not unused"):
        migrate(old, new, settings, execute=True)
    assert existing.read_bytes() == b"existing"


def test_interrupted_publication_preserves_original(appliance, monkeypatch):
    old, new = appliance
    before = inventory(old, markers(old))
    real_link = module["os"].link

    def stop_after_link(source, destination):
        real_link(source, destination)
        raise OSError("simulated publication interruption")

    monkeypatch.setattr(module["os"], "link", stop_after_link)
    with pytest.raises(OSError):
        migrate(old, new, settings, execute=True)
    assert inventory(old, markers(old)) == before
    assert (new / module["STAGING"] / "map_cache").is_dir()
    assert not (new / "map_cache").exists()
    with pytest.raises(MigrationError, match="not unused"):
        migrate(old, new, settings, execute=True)
