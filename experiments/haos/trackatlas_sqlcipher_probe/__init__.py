"""One-shot SQLCipher deployment probe for Home Assistant OS."""

import logging
import platform
from importlib.metadata import distribution
from pathlib import Path

from homeassistant.const import __version__ as core_version
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .sqlcipher_probe import probe

DOMAIN = "trackatlas_sqlcipher_probe"
CONFIG_SCHEMA = cv.empty_config_schema(DOMAIN)
_LOGGER = logging.getLogger(__name__)


def run_probe(config_dir: Path) -> str:
    """Check the installed wheel and exercise temporary synthetic persistence."""
    sqlcipher = distribution("sqlcipher3")
    metadata = sqlcipher.read_text("WHEEL") or ""
    tags = ", ".join(
        line.removeprefix("Tag: ")
        for line in metadata.splitlines()
        if line.startswith("Tag: ")
    )
    if sqlcipher.version != "0.6.5" or not tags:
        raise RuntimeError("Expected a sqlcipher3 0.6.5 wheel with platform tags")

    results = [probe(mode, config_dir) for mode in ("delete", "wal")]
    return (
        f"Core={core_version}; Python={platform.python_version()}; "
        f"arch={platform.machine()}; sqlcipher3={sqlcipher.version}; "
        f"wheel={tags}; {'; '.join(results)}"
    )


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Run once at startup without blocking HA's event loop."""
    try:
        result = await hass.async_add_executor_job(
            run_probe, Path(hass.config.config_dir)
        )
    except Exception:
        _LOGGER.exception("TrackAtlas synthetic SQLCipher probe FAILED")
        return False

    # Warnings are visible with HA's default logging; this is a one-shot test.
    _LOGGER.warning("TrackAtlas synthetic SQLCipher probe PASS: %s", result)
    return True
