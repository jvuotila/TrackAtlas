"""Check the package contract without a release or network access."""

import json
from pathlib import Path

from packaging.version import Version
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "trackatlas"


def test_custom_repository_packages_the_required_files():
    manifest = json.loads((COMPONENT / "manifest.json").read_text())
    hacs = json.loads((ROOT / "hacs.json").read_text())
    assert manifest["domain"] == COMPONENT.name
    assert manifest["name"] == hacs["name"]
    assert manifest["config_flow"] and manifest["single_config_entry"]
    assert Version(manifest["version"]) == Version("0.1.0a1")
    assert Version(hacs["homeassistant"]) == Version("2026.4.0")
    assert (COMPONENT / "frontend" / "panel.js").is_file()
    assert "Required Notice:" in (COMPONENT / "LICENSE").read_text()
    for name, size in (("icon.png", 256), ("icon@2x.png", 512)):
        with Image.open(COMPONENT / "brand" / name) as icon:
            icon.verify()
        with Image.open(COMPONENT / "brand" / name) as icon:
            assert icon.size == (size, size)
