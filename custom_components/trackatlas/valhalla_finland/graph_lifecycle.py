"""Offline, separately approved Valhalla graph changes at appliance startup."""

import hashlib
import json
import os
import re
import shutil
import stat
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .map_cache import COUNTRIES
else:
    from map_cache import COUNTRIES

SHA = re.compile(r"[0-9a-f]{64}")
REQUEST = re.compile(r"(update|rollback):([a-z-]+):([0-9a-f]{64}):([0-9a-f]{16})")


def sync_directory(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def valid_graph(path: Path) -> bool:
    return (
        path.is_dir()
        and not path.is_symlink()
        and all(
            file.is_file() and not file.is_symlink() and file.stat().st_size > 0
            for file in (path / "valhalla.json", path / "valhalla_tiles.tar")
        )
    )


class GraphLifecycle:
    def __init__(self, data: Path, selection: str):
        countries = selection.split("-")
        if countries != sorted(set(countries)) or not set(countries) <= set(COUNTRIES):
            raise ValueError("Invalid graph selection")
        self.selection = selection
        self.cache = data / "map_cache"
        self.active = self.cache / selection
        self.candidate = self.cache / f".graph-build-{selection}"
        self.previous = self.cache / f".graph-previous-{selection}"
        self.journal = self.cache / f".graph-old-{selection}"
        self.marker = data / f".trackatlas-graph-{selection}.json"
        for path in (
            self.cache,
            self.active,
            self.candidate,
            self.previous,
            self.journal,
        ):
            if path.is_symlink() or (path.exists() and not path.is_dir()):
                raise ValueError("Unsafe graph directory")
        if self.marker.is_symlink():
            raise ValueError("Unsafe graph marker")

    def metadata(self) -> dict[str, str | None]:
        if not self.marker.exists():
            return {"request": None, "selected": None}
        result = json.loads(self.marker.read_text())
        if not isinstance(result, dict) or set(result) != {"request", "selected"}:
            raise ValueError("Invalid graph recovery metadata")
        request, selected = result["request"], result["selected"]
        if request is not None and (
            not isinstance(request, str) or not REQUEST.fullmatch(request)
        ):
            raise ValueError("Invalid graph request metadata")
        if selected is not None and (
            not isinstance(selected, str)
            or (selected != "legacy" and not SHA.fullmatch(selected))
        ):
            raise ValueError("Invalid graph selection metadata")
        return {"request": request, "selected": selected}

    def save_metadata(self, metadata: dict[str, str | None]) -> None:
        with tempfile.NamedTemporaryFile(
            dir=self.marker.parent, delete=False
        ) as stream:
            temporary = Path(stream.name)
            try:
                stream.write(json.dumps(metadata).encode())
                stream.flush()
                os.fsync(stream.fileno())
                os.replace(temporary, self.marker)
                sync_directory(self.marker.parent)
            finally:
                temporary.unlink(missing_ok=True)

    @staticmethod
    def source_version(graph: Path) -> str:
        version = graph / "graph-source.sha256"
        if not version.exists():
            return "legacy"
        if version.is_symlink():
            raise ValueError("Unsafe graph version")
        digest = version.read_text().strip()
        if not SHA.fullmatch(digest):
            raise ValueError("Invalid graph version")
        return digest

    def record_selection(self, *, approved: bool = False) -> None:
        if valid_graph(self.active):
            metadata = self.metadata()
            selected = self.source_version(self.active)
            if metadata["selected"] is None or approved:
                if metadata["selected"] != selected:
                    metadata["selected"] = selected
                    self.save_metadata(metadata)
            elif metadata["selected"] != selected:
                print(
                    "TrackAtlas routing graph differs from saved selection; "
                    "explicit restore required.",
                    flush=True,
                )

    def record_request(self, request: str) -> bool:
        """Consume once before build; a crash never triggers a repeated build."""
        match = REQUEST.fullmatch(request)
        if not match or match[2] != self.selection:
            raise ValueError("Invalid graph request for selected countries")
        metadata = self.metadata()
        if metadata["request"] == request:
            return False
        metadata["request"] = request
        self.save_metadata(metadata)
        return True

    def recover(self) -> None:
        if self.journal.exists():
            if not self.active.exists():
                self.journal.rename(self.active)
            elif valid_graph(self.active):
                self.record_selection(approved=True)
                self.rotate()
            else:
                raise ValueError(
                    "Graph recovery requires inspection; previous graph retained"
                )
            sync_directory(self.cache)
        if self.candidate.exists():
            shutil.rmtree(self.candidate)
        self.record_selection()

    def rotate(self) -> None:
        if not valid_graph(self.journal):
            # Never replace a usable rollback generation with an incomplete graph.
            quarantine = Path(
                tempfile.mkdtemp(
                    prefix=f".graph-invalid-{self.selection}-", dir=self.cache
                )
            )
            self.journal.rename(quarantine / "graph")
            sync_directory(quarantine)
            sync_directory(self.cache)
            return
        if self.previous.exists():
            shutil.rmtree(self.previous)
        self.journal.rename(self.previous)
        sync_directory(self.cache)

    def prepare(self, source: Path, digest: str) -> None:
        if not SHA.fullmatch(digest) or self.candidate.exists():
            raise ValueError("Invalid staged graph")
        self.candidate.mkdir()
        # Open the fixed operator-provided extract without following symlinks.
        fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as incoming:
            info = os.fstat(incoming.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size <= 0:
                raise ValueError("Invalid extract")
            if shutil.disk_usage(self.cache).free < info.st_size * 2:
                raise ValueError("Insufficient graph staging space")
            checksum = hashlib.sha256()
            with (self.candidate / "selected.osm.pbf").open("xb") as output:
                remaining = info.st_size
                while remaining:
                    chunk = incoming.read(min(1024 * 1024, remaining))
                    if not chunk:
                        raise ValueError("Extract size changed during staging")
                    checksum.update(chunk)
                    output.write(chunk)
                    remaining -= len(chunk)
                if incoming.read(1):
                    raise ValueError("Extract size changed during staging")
                output.flush()
                os.fsync(output.fileno())
            if checksum.hexdigest() != digest:
                raise ValueError("Extract checksum mismatch")
        (self.candidate / "graph-source.sha256").write_text(digest)
        with (self.candidate / "graph-source.sha256").open("rb") as stream:
            os.fsync(stream.fileno())
        sync_directory(self.candidate)

    def publish(self, source: Path) -> None:
        """Publish only a complete graph, without changing map packages."""
        if not valid_graph(source) or self.journal.exists():
            raise ValueError("Invalid graph candidate or pending recovery")
        for name in ("valhalla_tiles.tar", "valhalla.json"):
            with (source / name).open("rb") as stream:
                os.fsync(stream.fileno())
        sync_directory(source)
        if self.active.exists():
            self.active.rename(self.journal)
            sync_directory(self.cache)
        try:
            source.rename(self.active)
        except OSError:
            if self.journal.exists():
                self.journal.rename(self.active)
                sync_directory(self.cache)
            raise
        sync_directory(self.cache)
        self.record_selection(approved=True)
        if self.journal.exists():
            self.rotate()

    def rollback(self, expected: str) -> None:
        version = self.source_version(self.previous)
        approved = "legacy" if expected == "0" * 64 else expected
        if version != approved:
            raise ValueError("Previous graph version changed")
        self.publish(self.previous)


def main() -> None:
    action, selection, *args = sys.argv[1:]
    lifecycle = GraphLifecycle(Path("/data"), selection)
    if action == "recover":
        lifecycle.recover()
    elif action == "claim":
        if not lifecycle.record_request(args[0]):
            raise SystemExit(2)
    elif action == "prepare":
        lifecycle.prepare(
            Path("/share/trackatlas-map-import") / f"graph-{selection}.osm.pbf",
            args[0],
        )
    elif action == "publish":
        lifecycle.publish(lifecycle.candidate)
    elif action == "rollback":
        lifecycle.rollback(args[0])
    elif action == "record":
        lifecycle.record_selection()
    else:
        raise ValueError("Unknown graph operation")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError) as error:
        raise SystemExit(f"TrackAtlas graph change: {error}") from None
