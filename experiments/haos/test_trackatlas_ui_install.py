"""Opt-in deployment check that installs a wheel into a throwaway Core venv."""

import importlib
import sys
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path
from shutil import copytree, ignore_patterns

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

# The HA client keeps its router open for integrations added after startup.
from pytest_homeassistant_custom_component.plugins import (
    aiohttp_client as aiohttp_client,
)

DOMAIN = "trackatlas"
REPOSITORY = Path(__file__).resolve().parents[2]


@pytest.fixture
def hass_config_dir(tmp_path: Path) -> str:
    """Install the actual TrackAtlas package into an otherwise empty config."""
    copytree(
        REPOSITORY / "custom_components" / DOMAIN,
        tmp_path / "custom_components" / DOMAIN,
        ignore=ignore_patterns("__pycache__"),
    )
    return str(tmp_path)


async def test_ui_config_flow_installs_sqlcipher(
    hass, hass_client, enable_custom_integrations
):
    """Use Core's real installer and the same config-flow endpoints as the UI."""
    assert sys.prefix != sys.base_prefix, "Use a disposable virtual environment"
    with pytest.raises(PackageNotFoundError):
        distribution("sqlcipher3")

    # The HA pytest helper disables installs by default. This opt-in test
    # requires a disposable venv so the real requirements loader can run.
    hass.config.skip_pip = False
    assert await async_setup_component(hass, "frontend", {})
    client = await hass_client()
    flow_url = "/api/config/config_entries/flow"
    response = await client.post(flow_url, json={"handler": DOMAIN})
    assert response.status == 200
    flow = await response.json()
    assert flow["type"] == "form", flow
    response = await client.post(f"{flow_url}/{flow['flow_id']}", json={})
    assert response.status == 200
    result = await response.json()
    assert result["type"] == "create_entry", result

    (entry,) = hass.config_entries.async_entries(DOMAIN)
    assert entry.state is ConfigEntryState.LOADED
    assert not entry.data and not entry.options

    await hass.async_add_executor_job(
        verify_installed_wheel, Path(hass.config.config_dir)
    )


async def test_existing_entry_installs_sqlcipher_after_update(
    hass, enable_custom_integrations
):
    """Core startup must handle already configured TrackAtlas entries."""
    assert sys.prefix != sys.base_prefix, "Use a disposable virtual environment"
    with pytest.raises(PackageNotFoundError):
        distribution("sqlcipher3")
    hass.config.skip_pip = False
    entry = MockConfigEntry(domain=DOMAIN, version=1, data={})
    entry.add_to_hass(hass)

    assert await async_setup_component(hass, DOMAIN, {})
    assert entry.state is ConfigEntryState.LOADED
    assert not entry.data and not entry.options
    await hass.async_add_executor_job(
        verify_installed_wheel, Path(hass.config.config_dir)
    )


def verify_installed_wheel(config_dir: Path) -> None:
    sqlcipher = distribution("sqlcipher3")
    assert sqlcipher.version == "0.6.5"
    wheel_metadata = sqlcipher.read_text("WHEEL")
    assert wheel_metadata and "Tag: " in wheel_metadata
    print(wheel_metadata.strip())
    # Import only after Home Assistant has installed the wheel.
    probe = importlib.import_module("experiments.sqlcipher_probe").probe
    for mode in ("delete", "wal"):
        print(probe(mode, config_dir))
    assert not list(config_dir.glob(".trackatlas-synthetic-*"))
