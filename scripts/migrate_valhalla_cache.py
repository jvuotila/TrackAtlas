"""Offline copy of an existing Valhalla app's public cache to a fresh app.

Run only with both apps stopped, with the old data directory mounted read-only.
No Supervisor or network access is needed. Never copy options.json: those
settings belong to Supervisor and must be matched in its UI before copying.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import tarfile
from pathlib import Path

PACKAGES = {
    "base": ("planner-finland", "map.json", "finland.pmtiles"),
    "digiroad": ("planner-digiroad", "digiroad.json", "digiroad.pmtiles"),
    "overview": ("planner-overview", "overview.json", "overview.zip"),
    "sea": ("planner-sea", "sea.json", "sea.pmtiles"),
    "relief": ("planner-relief", "relief.json", "relief.pmtiles"),
    "hillshade": ("planner-hillshade", "hillshade.json", "hillshade.pmtiles"),
    "terrain": ("planner-terrain", "terrain.json", "contours.pmtiles"),
}
COUNTRIES = {"estonia", "finland", "norway", "sweden"}
STAGING = ".trackatlas-migration"
RESERVE = 256 * 1024**2
SHA = re.compile(r"[a-f0-9]{64}")


class MigrationError(ValueError):
    """A bounded diagnostic safe to present to the operator."""


def directory(path: Path) -> None:
    if path.is_symlink() or not path.is_dir():
        raise MigrationError("Expected an ordinary directory")


def regular(path: Path) -> os.stat_result:
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise MigrationError("Cache contains a link or special file")
    return info


def read_json(path: Path) -> dict:
    regular(path)
    if path.stat().st_size > 1024 * 1024:
        raise MigrationError("Metadata exceeds size limit")
    value = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise MigrationError("Invalid metadata")
    return value


def validate_options(old: dict, new: dict) -> str:
    for value in (old, new):
        if value.get("routing_graph_request", ""):
            raise MigrationError(
                "Clear routing_graph_request in both app configurations"
            )
        countries = value.get("countries", ["finland"])
        if (
            not isinstance(countries, list)
            or not countries
            or any(
                not isinstance(country, str) or country not in COUNTRIES
                for country in countries
            )
            or len(countries) != len(set(countries))
        ):
            raise MigrationError("Invalid country configuration")
    if sorted(old.get("countries", ["finland"])) != sorted(
        new.get("countries", ["finland"])
    ):
        raise MigrationError("Match the country selections in Supervisor")
    for key in ("map_management_key", "map_catalog_origin", "map_catalog_sha256"):
        if old.get(key, "") != new.get(key, ""):
            raise MigrationError(
                "Match map management and catalog settings in Supervisor"
            )
    return "-".join(sorted(old.get("countries", ["finland"])))


def marker_names(root: Path) -> list[str]:
    names = []
    for path in root.glob(".trackatlas-*"):
        name = path.name
        if name.startswith(".trackatlas-managed-"):
            if name.removeprefix(".trackatlas-managed-") not in PACKAGES:
                raise MigrationError("Unknown package selection marker")
        elif name.startswith(".trackatlas-graph-") and name.endswith(".json"):
            countries = (
                name.removeprefix(".trackatlas-graph-").removesuffix(".json").split("-")
            )
            if countries != sorted(set(countries)) or not set(countries) <= COUNTRIES:
                raise MigrationError("Unknown graph selection marker")
        else:
            raise MigrationError("Unknown TrackAtlas recovery marker")
        regular(path)
        names.append(name)
    return sorted(names)


def file_digest(path: Path) -> tuple[int, str]:
    before = regular(path)
    digest = hashlib.sha256()
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        actual = os.fstat(stream.fileno())
        if not stat.S_ISREG(actual.st_mode) or (actual.st_dev, actual.st_ino) != (
            before.st_dev,
            before.st_ino,
        ):
            raise MigrationError("File changed before verification")
        size = 0
        while chunk := stream.read(1024 * 1024):
            size += len(chunk)
            if size > before.st_size:
                raise MigrationError("File grew during verification")
            digest.update(chunk)
        after = os.fstat(stream.fileno())
    if (
        size != before.st_size
        or after.st_mtime_ns != before.st_mtime_ns
        or after.st_ctime_ns != before.st_ctime_ns
    ):
        raise MigrationError("File changed during verification")
    return size, digest.hexdigest()


def inventory(root: Path, markers: list[str]) -> dict[str, tuple[int, str]]:
    """Include every regular cache file, even previous versions and partials."""
    cache = root / "map_cache"
    directory(cache)
    files = {}

    def walk_error(error: OSError) -> None:
        raise error

    for folder, dirs, names in os.walk(cache, onerror=walk_error):
        for name in dirs:
            directory(Path(folder) / name)
        for name in names:
            path = Path(folder) / name
            files[str(path.relative_to(root))] = file_digest(path)
    for name in markers:
        files[name] = file_digest(root / name)
    return files


def validate_source(
    source: Path, selection: str, files: dict[str, tuple[int, str]]
) -> dict[str, str]:
    cache = source / "map_cache"
    if any(
        p.name.startswith((".rollback-", ".removed-", ".graph-old-", ".graph-build-"))
        for p in cache.iterdir()
    ):
        raise MigrationError(
            "Unresolved package or graph operation; recover with old app first"
        )
    versions = {}
    for kind, (folder, manifest_name, archive_name) in PACKAGES.items():
        package = cache / folder
        marker = source / f".trackatlas-managed-{kind}"
        selected = None
        if marker.exists() and marker.stat().st_size:
            metadata = read_json(marker)
            if set(metadata) != {"version", "selected"} or metadata["version"] != 1:
                raise MigrationError("Invalid package selection metadata")
            selected = metadata["selected"]
            if selected is not None and (
                not isinstance(selected, str) or not SHA.fullmatch(selected)
            ):
                raise MigrationError("Invalid package selected digest")
        if not package.exists():
            if kind == "base" or selected is not None:
                raise MigrationError(f"Selected package is missing: {kind}")
            continue
        manifest = read_json(package / manifest_name)
        archive = manifest["archive"]
        identity = files[f"map_cache/{folder}/{archive_name}"]
        if identity != (archive["bytes"], archive["sha256"]):
            raise MigrationError(f"Package checksum or size mismatch: {kind}")
        if marker.exists() and marker.stat().st_size and selected != identity[1]:
            raise MigrationError(f"Package differs from saved selection: {kind}")
        versions[kind] = identity[1]
    graph = cache / selection
    directory(graph)
    read_json(graph / "valhalla.json")
    if files[f"map_cache/{selection}/valhalla_tiles.tar"][0] <= 0:
        raise MigrationError("Routing graph archive is empty")
    with tarfile.open(graph / "valhalla_tiles.tar", mode="r:") as archive:
        if not any(member.isfile() for member in archive):
            raise MigrationError("Routing graph archive has no tile files")
    marker = source / f".trackatlas-graph-{selection}.json"
    if marker.exists():
        metadata = read_json(marker)
        version_file = graph / "graph-source.sha256"
        version = (
            version_file.read_text().strip() if version_file.exists() else "legacy"
        )
        if set(metadata) != {"selected", "request"} or metadata["selected"] != version:
            raise MigrationError("Routing graph differs from saved selection")
    return versions


def sync_directory(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def copy_file(source: Path, destination: Path, expected: tuple[int, str]) -> None:
    info = regular(source)
    digest = hashlib.sha256()
    size = 0
    fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as incoming, destination.open("xb") as outgoing:
        actual = os.fstat(incoming.fileno())
        if (actual.st_dev, actual.st_ino) != (info.st_dev, info.st_ino):
            raise MigrationError("Source changed during copy")
        while chunk := incoming.read(1024 * 1024):
            size += len(chunk)
            if size > expected[0]:
                raise MigrationError("Source grew during copy")
            digest.update(chunk)
            outgoing.write(chunk)
        if (size, digest.hexdigest()) != expected:
            raise MigrationError("Source changed during copy")
        os.fchmod(outgoing.fileno(), stat.S_IMODE(info.st_mode))
        if (info.st_uid, info.st_gid) != (os.getuid(), os.getgid()):
            os.fchown(outgoing.fileno(), info.st_uid, info.st_gid)
        outgoing.flush()
        os.fsync(outgoing.fileno())


def fresh_target(target: Path) -> None:
    # Only a genuinely unused destination is accepted; no data is overwritten.
    for path in target.iterdir():
        if path.name == "options.json":
            regular(path)
            continue
        raise MigrationError(
            "Destination is not unused; keep both apps stopped and inspect"
        )


def migrate(
    source: Path, target: Path, settings: tuple[dict, dict], *, execute: bool = False
) -> dict:
    directory(source)
    directory(target)
    if (
        os.path.samestat(source.stat(), target.stat())
        or source.resolve() == target.resolve()
        or source.resolve() in target.resolve().parents
        or target.resolve() in source.resolve().parents
    ):
        raise MigrationError("Source and destination must be separate app directories")
    selection = validate_options(*settings)
    fresh_target(target)
    for entry in source.iterdir():
        if set(entry.name.split("-")) <= COUNTRIES:
            raise MigrationError("Legacy graph outside map_cache; update old app first")
    markers = marker_names(source)
    files = inventory(source, markers)
    versions = validate_source(source, selection, files)
    required = sum(size + 4096 for size, _ in files.values()) + RESERVE
    free = shutil.disk_usage(target).free
    report = {
        "selection": selection,
        "package_versions": versions,
        "graph_sha256": files[f"map_cache/{selection}/valhalla_tiles.tar"][1],
        "files": len(files),
        "required_bytes": required,
        "free_bytes": free,
        "fits": free >= required,
    }
    if not execute:
        return report
    if free < required:
        raise MigrationError("Insufficient free space; no data copied")
    stage = target / STAGING
    stage.mkdir(mode=0o700)
    # Copy only the public cache and the known recovery markers. Empty
    # directories are retained; ownership of directories is inherited from
    # the destination app, which uses the same root user as the old app.
    for folder, dirs, _ in os.walk(source / "map_cache"):
        (stage / Path(folder).relative_to(source)).mkdir(exist_ok=True)
        for name in dirs:
            (stage / (Path(folder) / name).relative_to(source)).mkdir(exist_ok=True)
    for name, identity in files.items():
        if shutil.disk_usage(target).free < identity[0] + RESERVE:
            raise MigrationError("Free space fell below reserve; copy stopped")
        copy_file(source / name, stage / name, identity)
    if (
        marker_names(source) != markers
        or inventory(stage, markers) != files
        or inventory(source, markers) != files
    ):
        raise MigrationError("Migration verification mismatch; retain both copies")
    for folder, _, _ in os.walk(stage, topdown=False):
        sync_directory(Path(folder))
    # Publish selection markers first, never overwrite. The cache's final
    # rename is atomic. If interrupted before it, staging remains visible
    # and a retry is refused rather than silently proceeding.
    for name in markers:
        os.link(stage / name, target / name)
    sync_directory(target)
    (stage / "map_cache").rename(target / "map_cache")
    sync_directory(target)
    sync_directory(stage)
    if inventory(target, markers) != files:
        raise MigrationError("Published cache verification mismatch")
    # Remove only the staging links after all destination files verify.
    # The source tree and its original files have never been modified.
    for name in markers:
        (stage / name).unlink()
    stage.rmdir()
    sync_directory(target)
    report["copied"] = True
    return report


def supervisor_settings(
    raw: str, old_slug: str, new_slug: str, *, old_error_confirmed: bool = False
) -> tuple[dict, dict]:
    """Accept only two explicit, offline Supervisor app identities."""
    if old_slug != "local_valhalla_finland" or not re.fullmatch(
        r"[0-9a-f]{8}_valhalla_finland", new_slug
    ):
        raise MigrationError("Invalid local/store app identity")
    decoder = json.JSONDecoder()
    old, end = decoder.raw_decode(raw.lstrip())
    remaining = raw.lstrip()[end:].lstrip()
    new, end = decoder.raw_decode(remaining)
    if remaining[end:].strip():
        raise MigrationError("Unexpected Supervisor response")
    # The envelope is the documented HA CLI raw JSON response.
    settings = []
    for identity, response in ((old_slug, old), (new_slug, new)):
        if response.get("result") != "ok":
            raise MigrationError("Supervisor app information unavailable")
        info = response["data"]
        offline = info.get("state") == "stopped" or (
            identity == old_slug
            and info.get("state") == "error"
            and old_error_confirmed
        )
        if (
            info.get("slug") != identity
            or not offline
            or info.get("boot") != "manual"
            or info.get("watchdog") is not False
        ):
            raise MigrationError("Both apps must be stopped, manual boot, watchdog off")
        if not isinstance(info.get("options"), dict):
            raise MigrationError("Supervisor settings unavailable")
        settings.append(info["options"])
    if (
        old["data"].get("version") not in {"1.6.0", "1.6.1"}
        or new["data"].get("version") != "1.6.1"
    ):
        raise MigrationError("Unsupported migration app versions")
    return settings[0], settings[1]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--old-slug", required=True)
    parser.add_argument("--new-slug", required=True)
    parser.add_argument(
        "--copy", action="store_true", help="Explicitly approve verified copy"
    )
    parser.add_argument(
        "--old-error-confirmed",
        action="store_true",
        help="Host verified no app containers or live cache mounts; old app only",
    )
    args = parser.parse_args()
    try:
        # Options are supplied through stdin, never printed, persisted by the
        # helper or passed as command arguments. A fresh app may not yet have
        # an options.json on disk because Supervisor creates it on startup.
        raw = sys.stdin.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise MigrationError("Supervisor response exceeds size limit")
        settings = supervisor_settings(
            raw,
            args.old_slug,
            args.new_slug,
            old_error_confirmed=args.old_error_confirmed,
        )
        if not os.statvfs(args.source).f_flag & os.ST_RDONLY:
            raise MigrationError("Old app data must be mounted read-only")
        print(
            json.dumps(
                migrate(args.source, args.target, settings, execute=args.copy), indent=2
            )
        )
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        tarfile.TarError,
    ) as error:
        if isinstance(error, MigrationError):
            raise SystemExit(f"Migration stopped: {error}") from None
        raise SystemExit(
            f"Migration stopped: {type(error).__name__}; inspect offline"
        ) from None
