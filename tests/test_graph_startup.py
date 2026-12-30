"""Execute the appliance entrypoint with isolated paths and a synthetic builder.

No Docker, actual Valhalla build, network or real HAOS installation is used.
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

APP_DIRECTORY = (
    Path(__file__).parents[1] / "custom_components/trackatlas/valhalla_finland"
)


class StartupHarness:
    def __init__(self, root):
        self.root = root
        self.data = root / "data"
        self.cache = self.data / "map_cache"
        self.graph = self.cache / "finland"
        self.previous = self.cache / ".graph-previous-finland"
        self.share = root / "share" / "trackatlas-map-import"
        self.bin = root / "bin"
        self.events = root / "events"
        for path in (self.graph, self.share, self.bin, root / "custom_files"):
            path.mkdir(parents=True)
        self.environment = {
            **os.environ,
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "EVENTS": str(self.events),
        }
        paths = {
            "/data": str(self.data),
            "/share": str(root / "share"),
            "/custom_files": str(root / "custom_files"),
            "/valhalla/scripts/docker-entrypoint.sh": str(self.bin / "fake-builder"),
            "/map_cache.py": str(root / "map_cache.py"),
            "/graph_lifecycle.py": str(root / "graph_lifecycle.py"),
            "/public_map.py": str(root / "public_map.py"),
        }
        self.script = root / "run.sh"
        for name in ("run.sh", "map_cache.py", "graph_lifecycle.py"):
            code = (APP_DIRECTORY / name).read_text()
            for original, isolated in paths.items():
                code = code.replace(original, isolated)
            if name == "run.sh":
                code = code.replace("python3 ", f'"{sys.executable}" ')
            (root / name).write_text(code)
        (root / "public_map.py").write_text(
            'import os\nwith open(os.environ["EVENTS"], "a") as out:\n'
            '    out.write("map-service\\n")\n'
        )
        for name in ("curl", "osmium"):
            self.command(name, f'echo {name} >> "$EVENTS"\nexit 99\n')
        self.command("valhalla_service", 'echo routing-service >> "$EVENTS"\n')
        # The builder mock uses the same mounted logical graph location.
        self.command(
            "fake-builder",
            'echo build >> "$EVENTS"\n'
            'if [ "${FAIL_BUILD:-}" = 1 ]; then exit 1; fi\n'
            f'cd "{root / "custom_files"}"/"$path_extension"\n'
            "test -s selected.osm.pbf\n"
            "tar -cf valhalla_tiles.tar selected.osm.pbf\n"
            'printf \'{"httpd":{"service":{"listen":"tcp://127.0.0.1:8002"}}}\' '
            "> valhalla.json\n",
        )
        (self.graph / "selected.osm.pbf").write_bytes(b"old synthetic extract")
        with tarfile.open(self.graph / "valhalla_tiles.tar", "w") as archive:
            archive.add(self.graph / "selected.osm.pbf", arcname="selected.osm.pbf")
        (self.graph / "valhalla.json").write_text(
            '{"httpd":{"service":{"listen":"tcp://127.0.0.1:8002"}}}'
        )
        self.options("")

    def command(self, name, body):
        path = self.bin / name
        path.write_text("#!/bin/bash\nset -eu\n" + body)
        path.chmod(0o755)

    def options(self, request):
        (self.data / "options.json").write_text(
            json.dumps({"countries": ["finland"], "routing_graph_request": request})
        )

    def run(self, **environment):
        self.events.write_text("")
        result = subprocess.run(
            ["bash", str(self.script)],
            capture_output=True,
            text=True,
            timeout=30,
            env={**self.environment, **environment},
            check=False,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        return sorted(self.events.read_text().splitlines())

    def identity(self):
        return {
            path.name: (
                hashlib.sha256(path.read_bytes()).hexdigest(),
                path.stat().st_ino,
                path.stat().st_mtime_ns,
            )
            for path in self.graph.iterdir()
            if path.is_file()
        }


@pytest.fixture
def startup(tmp_path):
    if not shutil.which("jq") or not shutil.which("bash"):
        pytest.fail("The appliance entrypoint regression requires jq and bash")
    return StartupHarness(tmp_path)


def test_normal_restart_and_failed_graph_build_preserve_artifacts(startup):
    expected_services = ["map-service", "routing-service"]
    baseline = startup.identity()
    assert startup.run() == expected_services
    assert startup.run() == expected_services
    assert startup.identity() == baseline
    # Stage a changed extract, then simulate a builder failure during update.
    extract = startup.share / "graph-finland.osm.pbf"
    extract.write_bytes(b"new synthetic extract")
    digest = hashlib.sha256(extract.read_bytes()).hexdigest()
    startup.options(f"update:finland:{digest}:0000000000000001")
    assert startup.run(FAIL_BUILD="1") == ["build", *expected_services]
    assert startup.identity() == baseline
    assert not startup.previous.exists()
    assert startup.run() == expected_services  # consumed request; no retry
    startup.options(f"update:finland:{digest}:0000000000000002")
    assert startup.run() == ["build", *expected_services]
    assert (startup.graph / "selected.osm.pbf").read_bytes() == extract.read_bytes()
    assert (startup.previous / "selected.osm.pbf").read_bytes() == (
        b"old synthetic extract"
    )
    newer = startup.identity()
    assert startup.run() == expected_services
    assert startup.identity() == newer
    startup.options(f"rollback:finland:{'0' * 64}:0000000000000003")
    assert startup.run() == expected_services
    assert startup.identity() == baseline


def test_restored_graph_selection_does_not_download_or_build(startup):
    assert startup.run() == ["map-service", "routing-service"]
    shutil.rmtree(startup.cache)
    # Backed-up graph selection remains. Even a staged local PBF cannot
    # trigger acquisition implicitly after restore.
    (startup.share / "graph-finland.osm.pbf").write_bytes(b"new")
    assert startup.run() == ["map-service"]
    assert not startup.graph.exists()
