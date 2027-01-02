"""Offer the bundled Home Assistant OS app as a download."""

from io import BytesIO
from json import dumps
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from aiohttp import web
from homeassistant.helpers.http import KEY_HASS, HomeAssistantView

_APP_FOLDER = Path(__file__).with_name("valhalla_finland")
_COUNTRIES = frozenset({"finland", "sweden", "norway", "estonia"})


def _app_archive(countries: tuple[str, ...]) -> bytes:
    """Archive the fixed public setup files without writing to disk."""
    output = BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        config = (_APP_FOLDER / "config.yaml").read_text(encoding="utf-8")
        config = config.replace(
            'countries: ["finland"]', f"countries: {dumps(countries)}"
        )
        archive.writestr("valhalla_finland/config.yaml", config)
        for name in (
            "Dockerfile",
            "run.sh",
            "map_cache.py",
            "graph_lifecycle.py",
            "public_map.py",
            "pavement_source.py",
            "condition_estimate.py",
        ):
            archive.write(_APP_FOLDER / name, f"valhalla_finland/{name}")
    return output.getvalue()


class RoadSetupDownloadView(HomeAssistantView):
    """Serve the bundled setup package without accessing any vault state."""

    url = "/trackatlas-assets/valhalla-finland.zip"
    name = "api:trackatlas:road-setup"
    # This fixed asset contains only public install files, like the panel JS.
    requires_auth = False

    async def get(self, request: web.Request) -> web.Response:
        """Return the Finland app package."""
        raw = request.query.get("countries", "finland")
        countries = tuple(sorted(set(raw.split(","))))
        if len(raw) > 40 or any(country not in _COUNTRIES for country in countries):
            return web.Response(status=400)
        archive = await request.app[KEY_HASS].async_add_executor_job(
            _app_archive, countries
        )
        return web.Response(
            body=archive,
            content_type="application/zip",
            headers={
                "Content-Disposition": 'attachment; filename="valhalla-finland.zip"',
                "Cache-Control": "no-store",
            },
        )
