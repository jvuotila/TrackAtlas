"""TrackAtlas test fixtures."""

from pathlib import Path
from shutil import copytree, ignore_patterns

import pytest

# The HA client keeps its router open for integrations added after startup.
from pytest_homeassistant_custom_component.plugins import (
    aiohttp_client as aiohttp_client,
)


@pytest.fixture
def hass_config_dir(tmp_path: Path) -> str:
    """Install the packaged integration in an isolated HA config directory."""
    source = Path(__file__).resolve().parents[1] / "custom_components" / "trackatlas"
    copytree(
        source,
        tmp_path / "custom_components" / "trackatlas",
        ignore=ignore_patterns("__pycache__"),
    )
    return str(tmp_path)
