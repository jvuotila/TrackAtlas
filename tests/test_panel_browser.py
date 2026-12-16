"""Browser checks for the packaged panel in a controlled HA host."""

from pathlib import Path
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PANEL = ROOT / "custom_components" / "trackatlas" / "frontend" / "panel.js"
HARNESS = Path(__file__).with_name("panel_harness.html")
ORIGIN = "http://trackatlas.test"


@pytest.fixture
def chromium():
    """Close Playwright before Home Assistant pytest checks event-loop cleanup."""
    with sync_playwright() as playwright, playwright.chromium.launch() as browser:
        yield browser


@pytest.mark.parametrize(
    ("width", "height"),
    [
        (320, 568),
        (390, 844),
        (844, 390),
        (768, 1024),
        (1024, 768),
        (1440, 900),
        (1920, 1080),
        (2560, 1440),
    ],
)
def test_panel_fits_viewport_without_external_requests(chromium, width, height):
    page = chromium.new_page(
        viewport={"width": width, "height": height}, has_touch=width <= 844
    )
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?language=fi-FI&dark")
    status = page.get_by_role("status")
    expect(status).to_have_text(
        "TrackAtlasin esikatselu on valmis. Aktiviteettien tuonti ja tallennus "
        "eivät ole käytettävissä."
    )
    expect(status).to_have_css("color", "rgb(238, 238, 238)")
    page.add_style_tag(content="html { font-size: 200%; }")
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    assert not unexpected


@pytest.mark.parametrize(
    ("query", "message"),
    [
        ("", "The TrackAtlas preview is ready."),
        ("&deny", "TrackAtlas is unavailable."),
    ],
)
def test_panel_waits_for_status_and_handles_denial(chromium, query, message):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?wait{query}")
    status = page.get_by_role("status")
    expect(status).to_have_text("Connecting to TrackAtlas…")
    page.evaluate("window.finishStatus()")
    expect(status).to_contain_text(message)
    assert not unexpected


def serve_panel(page):
    """Serve only the two expected local files and fail on other requests."""
    unexpected = []

    def handle(route):
        url = urlsplit(route.request.url)
        files = {"/": HARNESS, "/panel.js": PANEL}
        if url.netloc == "trackatlas.test" and url.path in files:
            route.fulfill(path=files[url.path])
        else:
            unexpected.append(route.request.url)
            route.abort()

    page.route("**/*", handle)
    return unexpected
