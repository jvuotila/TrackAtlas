"""Check the package contract without a release or network access."""

import json
import re
from pathlib import Path

from packaging.version import Version
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "trackatlas"


def test_frontend_locales_have_matching_keys_and_placeholders():
    locale_dir = COMPONENT / "frontend" / "locales"
    english = json.loads((locale_dir / "en.json").read_text())

    def check_resources(first, second):
        assert first.keys() == second.keys()
        for key, value in first.items():
            other = second[key]
            if isinstance(value, dict):
                assert isinstance(other, dict)
                check_resources(value, other)
            else:
                assert isinstance(value, str) and value
                assert isinstance(other, str) and other
                assert set(re.findall(r"\{[a-zA-Z_]+\}", value)) == set(
                    re.findall(r"\{[a-zA-Z_]+\}", other)
                )

    codes = {"en", "fi", "sv"}
    assert {path.stem for path in locale_dir.glob("*.json")} == codes
    assert {path.stem for path in (COMPONENT / "translations").glob("*.json")} == codes
    for language in codes:
        translated = json.loads((locale_dir / f"{language}.json").read_text())
        check_resources(english, translated)
        color_names = translated["panel"]["routeColorNames"].split(",")
        assert len(color_names) == 12 and all(name.strip() for name in color_names)
        panel = translated["panel"]
        instructions = panel["roadSetupInstall"]
        assert "Valhalla for TrackAtlas" in instructions
        assert "TrackAtlas Apps" in instructions
        assert "Home Assistant" in panel["roadSetupAdd"]
        assert not {"roadSetupCopy", "roadSetupDownload"} & panel.keys()
        assert all(
            outdated not in panel[key]
            for key in ("roadSetupAdd", "roadSetupInstall", "roadSetupMigration")
            for outdated in ("valhalla_finland", "local_apps", "Samba", "ZIP")
        )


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
