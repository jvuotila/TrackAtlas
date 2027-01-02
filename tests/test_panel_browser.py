"""Browser checks for the packaged panel in a controlled HA host."""

import json
import re
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PANEL = ROOT / "custom_components" / "trackatlas" / "frontend" / "panel.js"
SPEED_GRADIENT = PANEL.with_name("speed-gradient.js")
HARNESS = Path(__file__).with_name("panel_harness.html")
ORIGIN = "https://trackatlas.test"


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
    expect(status).to_have_text("Luo salattu holvi synteettistä testausta varten.")
    expect(status).to_have_css("color", "rgb(238, 238, 238)")
    page.add_style_tag(content="html { font-size: 200%; }")
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    assert not unexpected


def test_speed_gradient_colors_cover_ratio_stops_and_interpolation(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(ORIGIN)
    colors = page.evaluate(
        """async () => {
          const {speedGradientColor, speedRatioAtPosition} =
            await import("/trackatlas-assets/test-version/speed-gradient.js");
          return {
            stops: [0.4, 0.5, 0.75, 1, 1.25, 1.5, 1.75, 2, 2.2]
              .map(speedGradientColor),
            interpolated: [0.625, 1.375, 1.625, 1.875]
              .map(speedGradientColor),
            fallback: [null, NaN].map(speedGradientColor),
            ratios: [0.124, 0.125, 0.875, 0.876]
              .map(speedRatioAtPosition),
          };
        }"""
    )
    assert colors["stops"] == [
        "#0000FF",
        "#0000FF",
        "#1B8A2A",
        "#1B8A2A",
        "#1B8A2A",
        "#E6D625",
        "#F59E0B",
        "#8B0000",
        "#8B0000",
    ]
    assert colors["interpolated"] == ["#0E4595", "#81B028", "#EEBA18", "#C04F06"]
    assert colors["fallback"] == ["#1B8A2A"] * 2
    assert colors["ratios"] == [None, 0.5, 2, float("inf")]
    assert not unexpected


@pytest.mark.parametrize(
    ("query", "message"),
    [
        ("", "Create an encrypted vault for synthetic testing."),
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


@pytest.mark.parametrize("width", [320, 390, 1440])
def test_route_planner_replaces_history_controls_and_preserves_filters(chromium, width):
    page = chromium.new_page(viewport={"width": width, "height": 844})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&restoreMap&packages&packageUpdates&plannerBase")
    page.get_by_label("Vault passphrase").fill("synthetic current")
    page.get_by_role("button", name="Unlock vault").click()
    heatmap = page.get_by_role("button", name="Heatmap", exact=True)
    expect(heatmap).to_have_attribute("aria-pressed", "true")
    planner = page.get_by_role("button", name="Route planner", exact=True)
    expect(planner.locator("span")).to_be_visible()
    expect(page.locator('[data-map="rating"]')).to_have_attribute("data-active", "")
    planner.click()
    workspace = page.get_by_role("region", name="Route planner")
    expect(workspace.get_by_role("status")).to_contain_text("Map ready")
    expect(planner).to_have_attribute("aria-pressed", "true")
    expect(planner.locator("span")).to_be_visible()
    expect(heatmap).to_have_attribute("aria-pressed", "false")
    expect(page.locator("dialog.local-map-dialog")).to_have_count(0)
    assert workspace.bounding_box() == page.locator(".map-surface").bounding_box()
    for selector in (
        ".map-shortcuts > button",
        ".map-filters",
        ".activity-launcher",
        ".map-information",
        ".map-zoom",
        ".map-surface > canvas",
    ):
        for control in page.locator(selector).all():
            expect(control).not_to_be_visible()
    # Hidden history actions must not change mode or invoke history requests.
    history_requests = page.evaluate("window.mapRequests")
    page.locator('[data-map="reports"]').evaluate("button => button.click()")
    expect(page.locator(".workspace")).not_to_be_visible()
    assert page.evaluate("window.mapRequests") == history_requests
    expect(page.locator(".map-brand")).to_be_visible()
    wrench = page.locator('[data-map="settings"]')
    expect(wrench).to_have_attribute(
        "aria-description", "1 map package updates available"
    )
    wrench.click()
    expect(page.get_by_text("Map settings", exact=True)).to_be_visible()
    page.keyboard.press("Escape")
    expect(workspace).to_be_visible()
    expect(page.locator(".map-about")).to_be_visible()
    expect(page.locator(".map-lock")).to_be_visible()
    workspace.get_by_text("Map layers", exact=True).click()
    expect(workspace.get_by_label("Gates and barriers")).not_to_be_checked()
    workspace.get_by_label("Gates and barriers").check()
    workspace.get_by_label("Dark map").check()
    page.wait_for_function(
        """window.vaultRequests.some(request =>
            request.action === "set_planner_layers" &&
            request.layers.gates && request.layers.dark &&
            request.layers.hillshade && !request.layers.condition &&
            !request.layers.terrain)"""
    )
    expect(workspace.locator(".local-map-diagnostics")).not_to_be_visible()
    expect(workspace.locator(".local-map-hillshade")).not_to_be_visible()
    heatmap.click()
    expect(workspace).not_to_be_visible()
    expect(heatmap).to_have_attribute("aria-pressed", "true")
    expect(page.locator(".map-filters")).to_be_visible()
    expect(planner.locator("span")).to_be_visible()
    expect(page.locator(".map-summary")).to_be_visible()
    expect(page.locator('[data-map="rating"]')).to_have_attribute("data-active", "")
    page.wait_for_function("window.lastMapFilters.rating_range?.[0] === 5")
    planner.click()
    expect(workspace.get_by_role("status")).to_contain_text("Map ready")
    expect(workspace.get_by_label("Dark map")).to_be_checked()
    expect(workspace.get_by_label("Gates and barriers")).to_be_checked()
    assert page.evaluate("window.plannerStatusRequests") == 2
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    assert not unexpected


@pytest.mark.parametrize("width,height", [(320, 568), (390, 844), (1440, 900)])
def test_route_planner_layer_toolbar_respects_installed_packages(
    chromium, width, height
):
    page = chromium.new_page(
        viewport={"width": width, "height": height}, has_touch=width < 768
    )
    unexpected = serve_panel(page)
    packages = "&plannerDigiroad&plannerHillshade" if width >= 768 else ""
    page.goto(f"{ORIGIN}/?locked&plannerActive&plannerBase{packages}")
    page.get_by_label("Vault passphrase").fill("synthetic current")
    page.get_by_role("button", name="Unlock vault").click()
    workspace = page.get_by_role("region", name="Route planner")
    expect(workspace.get_by_role("status")).to_contain_text("Map ready")
    toolbar = workspace.locator(".local-map-layer-controls")
    bounds = toolbar.bounding_box()
    surface = workspace.bounding_box()
    assert bounds and surface
    assert bounds["x"] >= surface["x"]
    assert bounds["x"] + bounds["width"] <= surface["x"] + surface["width"]
    assert bounds["x"] + bounds["width"] / 2 == pytest.approx(
        surface["x"] + surface["width"] / 2, abs=1
    )
    assert bounds["y"] + bounds["height"] == pytest.approx(
        surface["y"] + surface["height"] - 44, abs=1
    )
    expect(workspace.get_by_text("Development details", exact=True)).to_be_visible()
    gates = toolbar.get_by_role("switch", name="Gates and barriers")
    condition = toolbar.get_by_role("switch", name="Road condition")
    speed = toolbar.get_by_role("switch", name="Speed limits")
    expect(gates).to_be_enabled()
    if width >= 768:
        expect(condition).to_be_visible()
        expect(condition).to_be_enabled()
    else:
        expect(condition).not_to_be_visible()
    expect(speed).not_to_be_visible()
    trigger = toolbar.get_by_text("Map layers", exact=True)
    popup = toolbar.locator(".local-map-layer-popup")
    expect(popup).not_to_be_visible()
    trigger.click()
    expect(popup).to_be_visible()
    popup_bounds = popup.bounding_box()
    assert popup_bounds
    assert popup_bounds["x"] >= surface["x"]
    assert popup_bounds["x"] + popup_bounds["width"] <= surface["x"] + surface["width"]
    assert popup_bounds["y"] + popup_bounds["height"] < bounds["y"]
    expect(popup.locator(".local-map-fuel-group")).not_to_be_visible()
    expect(popup.locator(".local-map-outdoor-group")).not_to_be_visible()
    expect(popup.locator("section:visible")).to_have_count(2 if width >= 768 else 1)
    if width >= 768:
        expect(popup.get_by_text("Terrain layers", exact=True)).to_be_visible()
        expect(popup.get_by_role("switch", name="Hillshade")).to_be_enabled()
        expect(popup.get_by_role("switch", name="Contours")).not_to_be_visible()
    else:
        expect(popup.locator(".local-map-terrain-group")).not_to_be_visible()
    dark = popup.get_by_role("switch", name="Dark map")
    if width >= 768:
        row = dark.locator("..")
        before = row.evaluate("node => getComputedStyle(node).backgroundColor")
        row.hover()
        after = row.evaluate("node => getComputedStyle(node).backgroundColor")
        assert after != before
    dark.check()
    gates.check()
    expect(popup).to_be_visible()
    page.wait_for_function(
        """window.vaultRequests.some(request =>
            request.action === 'set_planner_layers' && request.layers.dark &&
            request.layers.gates)"""
    )
    page.keyboard.press("Escape")
    expect(popup).not_to_be_visible()
    expect(gates).to_be_checked()
    trigger.click()
    page.locator(".local-map-canvas").click(position={"x": 4, "y": 2})
    expect(popup).not_to_be_visible()
    trigger.click()
    page.get_by_role("button", name="Routes", exact=True).click()
    expect(toolbar).not_to_be_visible()
    page.evaluate("window.plannerInstalledPackages.clear()")
    page.get_by_role("button", name="Route planner", exact=True).click()
    expect(toolbar).to_be_visible()
    expect(popup).not_to_be_visible()
    expect(gates).to_be_checked()
    trigger.click()
    expect(condition).not_to_be_visible()
    expect(popup.locator(".local-map-terrain-group")).not_to_be_visible()
    expect(popup.locator("section:visible")).to_have_count(1)
    assert not unexpected


@pytest.mark.parametrize("width", [320, 390, 1440])
def test_route_planner_toolbar_stays_above_expanded_attribution(chromium, width):
    page = chromium.new_page(viewport={"width": width, "height": 844})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&plannerActive&plannerBase&plannerAttribution")
    page.get_by_label("Vault passphrase").fill("synthetic current")
    page.get_by_role("button", name="Unlock vault").click()
    workspace = page.get_by_role("region", name="Route planner")
    expect(workspace.get_by_role("status")).to_contain_text("Map ready")
    toolbar = workspace.locator(".local-map-layer-controls")
    attribution = workspace.locator(".maplibregl-ctrl-attrib")
    expect(
        attribution.get_by_text("© OpenStreetMap contributors", exact=False)
    ).to_be_visible()

    def assert_gap():
        workspace.evaluate(
            """async root => {
                await new Promise(resolve => requestAnimationFrame(() =>
                    requestAnimationFrame(resolve)));
            }"""
        )
        bar = toolbar.bounding_box()
        credit = attribution.bounding_box()
        assert bar and credit
        assert credit["y"] - bar["y"] - bar["height"] >= 11

    assert_gap()
    button = attribution.get_by_label("Toggle attribution")
    button.click()
    expect(attribution).not_to_have_attribute("open", "")
    assert_gap()
    button.click()
    expect(attribution).to_have_attribute("open", "")
    assert_gap()
    assert not unexpected


@pytest.mark.parametrize("language", ["fi", "sv", "en"])
def test_route_planner_mobile_labels_fit_in_every_mode(chromium, language):
    page = chromium.new_page(viewport={"width": 320, "height": 568}, has_touch=True)
    unexpected = serve_panel(page)
    page.goto(
        f"{ORIGIN}/?locked&panelLanguage={language}"
        "&plannerBase&plannerDigiroad&plannerTerrain&plannerHillshade"
    )
    # Target the vault entry form rather than hidden backup/recovery dialogs.
    page.locator('#vault-entry input[type="password"]').fill("synthetic current")
    page.get_by_role(
        "button",
        name={
            "fi": "Avaa holvin lukitus",
            "sv": "Lås upp kassan",
            "en": "Unlock vault",
        }[language],
        exact=True,
    ).click()
    buttons = page.locator(".map-layers button")
    for mode in ("planner", "heatmap", "routes"):
        control = page.locator(f'.map-layers button[data-map="{mode}"]')
        control.click()
        expect(control).to_have_attribute("aria-pressed", "true")
        for button in buttons.all():
            expect(button.locator("span")).to_be_visible()
            bounds = button.bounding_box()
            assert bounds is not None
            assert bounds["height"] >= 44
            assert bounds["x"] >= 0
            assert bounds["x"] + bounds["width"] <= 320
        if mode == "planner":
            toolbar = page.locator(".local-map-layer-controls")
            expect(toolbar).to_be_visible()
            toolbar.locator("summary").click()
            for item in toolbar.locator("label:visible").all():
                bounds = item.bounding_box()
                assert bounds and bounds["x"] >= 0
                assert bounds["x"] + bounds["width"] <= 320
                assert bounds["height"] >= 44
                assert item.evaluate("node => node.scrollWidth <= node.clientWidth")
    assert not unexpected


@pytest.mark.parametrize("width", [320, 390, 1920])
def test_route_planner_legend_is_accessible_and_matches_map_theme(chromium, width):
    page = chromium.new_page(viewport={"width": width, "height": 844})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&plannerBase")
    page.get_by_label("Vault passphrase").fill("synthetic current")
    page.get_by_role("button", name="Unlock vault").click()
    trigger = page.get_by_role("button", name="Map legend", exact=True)
    expect(trigger).not_to_be_visible()
    planner = page.get_by_role("button", name="Route planner", exact=True)
    planner.click()
    expect(trigger).to_be_visible()
    button_box = trigger.bounding_box()
    assert button_box and button_box["width"] >= 44 and button_box["height"] >= 44
    assert 0 <= button_box["x"] <= width - button_box["width"]
    if width == 1920:
        ribbon_box = page.locator(".map-layers").bounding_box()
        assert ribbon_box
        gap = button_box["x"] - (ribbon_box["x"] + ribbon_box["width"])
        assert gap == pytest.approx(8, abs=1)
    trigger.click()
    dialog = page.get_by_role("dialog", name="Map legend")
    expect(dialog).to_be_visible()
    expect(dialog.locator(".map-legend-list li")).to_have_count(16)
    expect(dialog.get_by_text("Motorway", exact=True)).to_be_visible()
    expect(dialog.locator("svg line[stroke='#FE7F01']")).to_have_count(1)
    light_track = dialog.locator("svg line[stroke='#14849a']")
    expect(light_track).to_have_count(1)
    bounds = dialog.bounding_box()
    assert bounds and bounds["x"] >= 0 and bounds["x"] + bounds["width"] <= width
    page.keyboard.press("Escape")
    expect(dialog).not_to_be_visible()
    expect(planner).to_have_attribute("aria-pressed", "true")
    page.get_by_text("Map layers", exact=True).click()
    page.get_by_label("Dark map").check()
    trigger.click()
    expect(dialog.locator("svg line[stroke='#67d2e0']")).to_have_count(1)
    dialog.get_by_role("button", name="Close", exact=True).click()
    expect(dialog).not_to_be_visible()
    page.get_by_role("button", name="Routes", exact=True).click()
    expect(trigger).not_to_be_visible()
    assert not unexpected


@pytest.mark.parametrize("history_mode", ["Routes", "Heatmap"])
def test_route_planner_restores_active_mode_without_history_geometry(
    chromium, history_mode
):
    page = chromium.new_page(viewport={"width": 390, "height": 844})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&plannerActive&restoreMap")
    page.get_by_label("Vault passphrase").fill("synthetic current")
    page.get_by_role("button", name="Unlock vault").click()
    planner = page.get_by_role("button", name="Route planner", exact=True)
    expect(planner).to_have_attribute("aria-pressed", "true")
    expect(page.locator(".local-map-status")).to_have_text(
        "Finland map package is not installed."
    )
    assert page.evaluate("window.mapRequests") == 0
    expect(page.locator(".local-map-layer-controls")).not_to_be_visible()
    history = page.get_by_role("button", name=history_mode, exact=True)
    history.click()
    expect(history).to_have_attribute("aria-pressed", "true")
    expect(page.locator('[data-map="rating"]')).to_have_attribute("data-active", "")
    page.wait_for_function(
        """window.vaultRequests.some(request =>
            request.action === 'set_planner_active' && request.active === false)"""
    )
    page.wait_for_function("window.lastMapFilters.rating_range?.[0] === 5")
    planner.click()
    page.wait_for_function(
        """window.vaultRequests.some(request =>
            request.action === 'set_planner_active' && request.active === true)"""
    )
    page.get_by_role("button", name="Lock vault").click()
    expect(page.get_by_role("button", name="Unlock vault")).to_be_visible()
    page.get_by_label("Vault passphrase").fill("synthetic current")
    page.get_by_role("button", name="Unlock vault").click()
    expect(planner).to_have_attribute("aria-pressed", "true")
    expect(page.locator(".local-map-status")).to_have_text(
        "Finland map package is not installed."
    )
    assert not unexpected


@pytest.mark.parametrize("history_mode", ["Routes", "Heatmap"])
def test_route_planner_resumes_after_background_status_failure(chromium, history_mode):
    page = chromium.new_page()
    page.clock.install()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&plannerLayers")
    page.get_by_label("Vault passphrase").fill("synthetic current")
    page.get_by_role("button", name="Unlock vault").click()
    history = page.get_by_role("button", name=history_mode, exact=True)
    history.click()
    expect(history).to_have_attribute("aria-pressed", "true")
    planner = page.get_by_role("button", name="Route planner", exact=True)
    planner.click()
    workspace = page.get_by_role("region", name="Route planner")
    expect(workspace.get_by_role("status")).to_have_text(
        "Finland map package is not installed."
    )
    page.wait_for_function(
        """window.vaultRequests.some(request =>
            request.action === 'set_planner_active' && request.active === true)"""
    )
    map_requests = page.evaluate("window.mapRequests")
    page.evaluate(
        """() => {
            Object.defineProperty(document, 'visibilityState', {
                configurable: true, value: 'hidden'
            });
            document.dispatchEvent(new Event('visibilitychange'));
            window.failNextVaultStatus = true;
        }"""
    )
    page.clock.fast_forward(31_000)
    expect(workspace).not_to_be_visible()
    if history_mode == "Heatmap":
        # The read-only status polling must also recover without a browser event.
        page.clock.fast_forward(31_000)
        expect(planner).to_have_attribute("aria-pressed", "true")
    page.evaluate(
        """() => {
            Object.defineProperty(document, 'visibilityState', {
                configurable: true, value: 'visible'
            });
            document.dispatchEvent(new Event('visibilitychange'));
        }"""
    )
    expect(planner).to_have_attribute("aria-pressed", "true")
    expect(workspace.get_by_role("status")).to_have_text(
        "Finland map package is not installed."
    )
    for layer in ("gates", "dark", "condition", "terrain"):
        expect(workspace.locator(f'[data-planner-layer="{layer}"]')).to_be_checked()
    assert page.evaluate("window.mapRequests") == map_requests
    assert not page.evaluate(
        """window.vaultRequests.some(request =>
            request.action === 'set_planner_active' && !request.active)"""
    )
    assert not unexpected


def test_route_planner_restores_when_transport_recovers_without_unlock(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&plannerActive&plannerLayers")
    page.get_by_label("Vault passphrase").fill("synthetic current")
    page.get_by_role("button", name="Unlock vault").click()
    workspace = page.get_by_role("region", name="Route planner")
    expect(workspace.get_by_role("status")).to_have_text(
        "Finland map package is not installed."
    )
    page.evaluate(
        """() => {
            window.setVaultTransport('local_http');
            window.dispatchEvent(new Event('online'));
        }"""
    )
    expect(workspace).not_to_be_visible()
    page.evaluate(
        """() => {
            window.setVaultTransport('secure');
            window.dispatchEvent(new Event('online'));
        }"""
    )
    expect(page.get_by_role("button", name="Route planner")).to_have_attribute(
        "aria-pressed", "true"
    )
    expect(workspace.get_by_role("status")).to_have_text(
        "Finland map package is not installed."
    )
    assert page.evaluate("window.mapRequests") == 0
    assert not unexpected


def test_route_planner_preserves_selection_queued_during_failed_status(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked")
    page.get_by_label("Vault passphrase").fill("synthetic current")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Route planner").wait_for()
    page.evaluate(
        """() => {
            window.pauseNextVaultStatus = true;
            window.dispatchEvent(new Event('online'));
        }"""
    )
    planner = page.get_by_role("button", name="Route planner")
    planner.click()
    workspace = page.get_by_role("region", name="Route planner")
    expect(workspace.get_by_role("status")).to_have_text(
        "Finland map package is not installed."
    )
    assert not page.evaluate(
        "window.vaultRequests.some(request => request.action === 'set_planner_active')"
    )
    page.evaluate("window.failNextVaultStatus = true; window.finishStatus()")
    expect(workspace).not_to_be_visible()
    page.evaluate("window.dispatchEvent(new Event('online'))")
    expect(planner).to_have_attribute("aria-pressed", "true")
    page.wait_for_function(
        """window.vaultRequests.some(request =>
            request.action === 'set_planner_active' && request.active === true)"""
    )
    # Simulate HA removing and reconnecting the custom panel element.
    page.evaluate(
        """() => {
            const panel = document.querySelector('trackatlas-panel');
            const parent = panel.parentElement;
            panel.remove();
            parent.append(panel);
        }"""
    )
    expect(planner).to_have_attribute("aria-pressed", "true")
    expect(workspace.get_by_role("status")).to_have_text(
        "Finland map package is not installed."
    )
    assert not unexpected


def test_route_planner_resume_requires_manual_unlock_if_vault_locked(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&plannerActive")
    page.get_by_label("Vault passphrase").fill("synthetic current")
    page.get_by_role("button", name="Unlock vault").click()
    workspace = page.get_by_role("region", name="Route planner")
    expect(workspace.get_by_role("status")).to_have_text(
        "Finland map package is not installed."
    )
    page.evaluate(
        """() => {
            window.setVaultState('locked');
            window.dispatchEvent(new Event('online'));
        }"""
    )
    expect(workspace).not_to_be_visible()
    unlock = page.get_by_role("button", name="Unlock vault")
    expect(unlock).to_be_visible()
    page.evaluate("window.dispatchEvent(new Event('online'))")
    expect(unlock).to_be_visible()
    assert (
        page.evaluate(
            "window.vaultRequests.filter(request => request.action === 'unlock').length"
        )
        == 1
    )
    page.get_by_label("Vault passphrase").fill("synthetic current")
    unlock.click()
    expect(workspace.get_by_role("status")).to_have_text(
        "Finland map package is not installed."
    )
    assert page.evaluate("window.mapRequests") == 0
    assert not unexpected


def test_route_planner_restores_owner_layer_preferences(chromium):
    page = chromium.new_page(viewport={"width": 390, "height": 844})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&plannerLayers")
    page.get_by_label("Vault passphrase").fill("synthetic current")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Route planner", exact=True).click()
    workspace = page.get_by_role("region", name="Route planner")
    expect(workspace.get_by_role("status")).to_have_text(
        "Finland map package is not installed."
    )
    for layer in ("gates", "dark", "condition", "terrain"):
        expect(workspace.locator(f'[data-planner-layer="{layer}"]')).to_be_checked()
    expect(workspace.locator('[data-planner-layer="hillshade"]')).not_to_be_checked()
    assert not page.evaluate(
        "window.vaultRequests.some(request => request.action === 'set_planner_layers')"
    )
    assert not unexpected


def test_route_planner_enables_native_touch_zoom_and_pan(chromium):
    page = chromium.new_page(
        viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True
    )
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&plannerBase")
    page.get_by_label("Vault passphrase").fill("synthetic pinch test")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Route planner", exact=True).click()
    page.wait_for_function("window.plannerGestureOptions !== undefined")
    assert page.evaluate("window.plannerGestureOptions") == {
        "touchZoomRotate": True,
        "dragPan": True,
        "cooperativeGestures": False,
    }
    assert not unexpected


@pytest.mark.parametrize("width", [390, 1440])
def test_route_planner_canvas_fills_workspace_after_vendor_styles_load(chromium, width):
    page = chromium.new_page(viewport={"width": width, "height": 844})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked")
    page.get_by_label("Vault passphrase").fill("synthetic current")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Route planner", exact=True).click()
    workspace = page.get_by_role("region", name="Route planner")
    expect(workspace.get_by_role("status")).to_have_text(
        "Finland map package is not installed."
    )
    container = workspace.locator(".local-map-canvas")
    assert container.bounding_box() == workspace.bounding_box()
    # MapLibre applies this class and loads the bundled stylesheet after the
    # panel CSS. Test the actual cascade without requiring a GPU or map data.
    workspace.evaluate(
        """async element => {
          const container = element.querySelector(".local-map-canvas");
          container.classList.add("maplibregl-map");
          const canvas = document.createElement("canvas");
          canvas.className = "maplibregl-canvas";
          const canvasContainer = document.createElement("div");
          canvasContainer.classList.add("maplibregl-canvas-container",
            "maplibregl-interactive", "maplibregl-touch-zoom-rotate",
            "maplibregl-touch-drag-pan");
          canvasContainer.append(canvas);
          container.append(canvasContainer);
          const link = document.createElement("link");
          link.rel = "stylesheet";
          link.href = "/trackatlas-assets/test-version/local-map/maplibre-gl.css";
          await new Promise((resolve, reject) => {
            link.onload = resolve;
            link.onerror = reject;
            element.prepend(link);
          });
        }"""
    )
    expect(container).to_have_css("position", "absolute")
    expect(container.locator("canvas")).to_have_css("position", "absolute")
    expect(container.locator("canvas")).to_have_css("touch-action", "none")
    expect(container.locator(".maplibregl-canvas-container")).to_have_css(
        "touch-action", "none"
    )
    assert container.bounding_box() == workspace.bounding_box()
    assert container.bounding_box()["height"] > 0
    assert not unexpected


def test_route_planner_aborts_pending_status_when_switching_or_locking(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&waitPlanner")
    page.get_by_label("Vault passphrase").fill("synthetic current")
    page.get_by_role("button", name="Unlock vault").click()
    planner = page.get_by_role("button", name="Route planner", exact=True)
    planner.click()
    page.wait_for_function("window.plannerStatusRequests === 1")
    page.get_by_role("button", name="Routes", exact=True).click()
    assert page.evaluate("window.plannerStatusSignal.aborted")
    page.evaluate("window.finishPlannerStatus()")
    expect(page.locator(".route-planner")).not_to_be_visible()
    planner.click()
    page.wait_for_function("window.plannerStatusRequests === 2")
    expect(page.locator(".local-map-status")).to_have_text(
        "Checking local map package…"
    )
    page.get_by_role("button", name="Lock vault").click()
    expect(page.get_by_role("button", name="Unlock vault")).to_be_visible()
    assert page.evaluate("window.plannerStatusSignal.aborted")
    page.evaluate("window.finishPlannerStatus()")
    expect(page.locator(".route-planner")).not_to_be_visible()
    page.get_by_label("Vault passphrase").fill("synthetic current")
    page.get_by_role("button", name="Unlock vault").click()
    expect(planner).to_have_attribute("aria-pressed", "true")
    page.wait_for_function("window.plannerStatusRequests === 3")
    page.evaluate("window.finishPlannerStatus()")
    expect(page.locator(".local-map-status")).to_have_text(
        "Finland map package is not installed."
    )
    assert not unexpected


@pytest.mark.parametrize("width", [320, 390, 768, 1440])
def test_package_inventory_is_explicit_and_handles_staged_candidates(chromium, width):
    page = chromium.new_page(viewport={"width": width, "height": 844})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&packages")
    page.get_by_label("Vault passphrase").fill("synthetic current")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Integration settings", exact=True).click()
    page.get_by_text("Map settings", exact=True).click()
    assert page.evaluate("window.packageInventoryRequests ?? 0") == 0
    launcher = page.get_by_role("button", name="Map packages", exact=True)
    expect(launcher).to_have_attribute("aria-haspopup", "dialog")
    expect(launcher).to_have_attribute("aria-controls", "map-packages-dialog")
    launcher_box = launcher.bounding_box()
    framing_box = page.locator(".framing-settings").bounding_box()
    assert launcher_box is not None and framing_box is not None
    assert abs(launcher_box["width"] - framing_box["width"]) <= 1
    assert abs(launcher_box["x"] - framing_box["x"]) <= 1
    assert launcher_box["height"] >= 44
    launcher.focus()
    page.keyboard.press("Enter")
    dialog = page.get_by_role("dialog", name="Map packages")
    expect(dialog.get_by_text("Free space: 4.2 GB")).to_be_visible()
    expect(dialog.get_by_text("Installed map packages: 1 · 2.1 GB")).to_be_visible()
    expect(dialog.get_by_role("heading", name="Finland")).to_be_visible()
    expect(dialog.get_by_role("listitem")).to_have_count(6)
    assert dialog.evaluate("node => node.scrollWidth <= node.clientWidth + 1")
    rows = dialog.locator(".map-package-row")
    first = rows.nth(0).bounding_box()
    second = rows.nth(1).bounding_box()
    assert first is not None and second is not None
    if width == 1440:
        assert abs(first["y"] - second["y"]) <= 1
        assert second["x"] > first["x"]
    else:
        assert abs(first["x"] - second["x"]) <= 1
        assert second["y"] > first["y"]
    close = dialog.get_by_role("button", name="Close", exact=True)
    close_box = close.bounding_box()
    assert close_box is not None and close_box["height"] >= 44
    expect(dialog.get_by_text("OSM basemap", exact=True)).to_be_visible()
    expect(
        dialog.get_by_text("Local candidate: Ready for verification")
    ).to_be_visible()
    expect(dialog.get_by_text("Required free space: 1.97 GB")).to_be_visible()
    expect(
        dialog.get_by_text("Public distribution of prepared map packages", exact=False)
    ).to_be_visible()
    expect(
        dialog.get_by_text("overview.json + overview.zip", exact=False)
    ).to_be_visible()
    setup = dialog.locator(".map-management-setup")
    expect(setup).to_be_visible()
    setup.locator("summary").click()
    expect(setup.get_by_text("openssl rand -hex 32", exact=True)).to_be_visible()
    expect(
        setup.get_by_text("map_management_key: !secret", exact=False)
    ).to_be_visible()
    expect(setup.get_by_text("Keep the key private.", exact=False)).to_be_visible()
    dialog.get_by_role("button", name="Refresh").click()
    expect(dialog.get_by_text("Free space: 4.3 GB")).to_be_visible()
    assert page.evaluate("window.packageInventoryRequests") == 2
    assert setup.locator("summary").evaluate("node => node.parentElement.open")
    dialog.evaluate("node => node.scrollTop = node.scrollHeight")
    assert close.evaluate(
        "node => { const r = node.getBoundingClientRect(); "
        "return node.getRootNode().elementFromPoint("
        "r.x + r.width / 2, r.y + r.height / 2) === node; }"
    )
    page.keyboard.press("Escape")
    expect(dialog).not_to_be_visible()
    assert not unexpected


def test_package_inventory_finnish_dark_theme_and_text_enlargement(chromium):
    page = chromium.new_page(viewport={"width": 390, "height": 844}, has_touch=True)
    unexpected = serve_panel(page)
    # Some clients fall back to English despite a Finnish UI preference.
    page.add_init_script("Intl.DisplayNames = class { of() { return 'Finland'; } }")
    page.goto(f"{ORIGIN}/?locked&packages&language=fi-FI&dark")
    page.get_by_label("Holvin tunnuslause").fill("synthetic current")
    page.get_by_role("button", name="Avaa holvin lukitus").click()
    page.get_by_role("button", name="Integraation asetukset", exact=True).click()
    page.get_by_text("Kartan asetukset", exact=True).click()
    page.get_by_role("button", name="Kartta-aineistot", exact=True).click()
    dialog = page.get_by_role("dialog", name="Kartta-aineistot")
    expect(dialog.get_by_role("heading", name="Suomi", exact=True)).to_be_visible()
    expect(
        dialog.get_by_text("Asennettuja karttapaketteja: 1 · 2,1 GB")
    ).to_be_visible()
    expect(dialog.locator('.map-package-state[data-state="installed"]')).to_have_text(
        "Asennettu"
    )
    page.add_style_tag(content="html { font-size: 200%; }")
    assert dialog.evaluate("node => node.scrollWidth <= node.clientWidth + 1")
    dialog.get_by_role("button", name="Sulje", exact=True).click()
    expect(dialog).not_to_be_visible()
    assert not unexpected


def test_package_progress_preserves_pause_focus_and_dialog_scroll(chromium):
    page = chromium.new_page(viewport={"width": 390, "height": 600})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&packages&packageDownload")
    page.get_by_label("Vault passphrase").fill("synthetic current")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Integration settings", exact=True).click()
    page.get_by_text("Map settings", exact=True).click()
    page.get_by_role("button", name="Map packages", exact=True).click()
    dialog = page.get_by_role("dialog", name="Map packages")
    pause = dialog.locator('[data-package-focus^="pause:"]')
    expect(pause).to_be_visible()
    expect(dialog.get_by_role("progressbar")).to_have_attribute("max", "10000")
    expect(dialog.get_by_role("progressbar")).to_have_attribute("value", "1000")
    pause.focus()
    scroll = dialog.evaluate(
        "node => { node.scrollTop = node.scrollHeight; return node.scrollTop; }"
    )
    assert scroll > 0
    page.wait_for_function("window.packageInventoryRequests >= 2")
    expect(dialog.get_by_text("Free space: 4.3 GB")).to_be_visible()
    expect(pause).to_be_focused()
    assert abs(dialog.evaluate("node => node.scrollTop") - scroll) <= 2
    page.keyboard.press("Escape")
    expect(dialog).not_to_be_visible()
    expect(page.get_by_role("button", name="Map packages", exact=True)).to_be_visible()
    assert not unexpected


def test_package_inventory_old_app_and_non_admin(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    for query in ("missingPackageApi", "nonAdmin"):
        page.goto(f"{ORIGIN}/?locked&packages&{query}")
        page.get_by_label("Vault passphrase").fill("synthetic current")
        page.get_by_role("button", name="Unlock vault").click()
        page.get_by_role("button", name="Integration settings", exact=True).click()
        page.get_by_text("Map settings", exact=True).click()
        button = page.get_by_role("button", name="Map packages", exact=True)
        if query == "nonAdmin":
            expect(button).not_to_be_visible()
        else:
            button.click()
            dialog = page.get_by_role("dialog", name="Map packages")
            expect(
                dialog.get_by_text("Package inventory unavailable.", exact=False)
            ).to_be_visible()
            expect(dialog.get_by_role("listitem")).to_have_count(0)
    assert not unexpected


@pytest.mark.parametrize("admin", [True, False])
def test_software_versions_status_and_admin_only(chromium, admin):
    page = chromium.new_page(viewport={"width": 390, "height": 844})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&packages" + ("" if admin else "&nonAdmin"))
    page.get_by_label("Vault passphrase").fill("synthetic passphrase")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Integration settings", exact=True).click()
    section = page.locator(".software-versions")
    if admin:
        section.locator("summary").click()
        expect(section.get_by_text("Installed: cf968de")).to_be_visible()
        expect(section.get_by_text("Up to date")).to_be_visible()
        expect(section.get_by_text("Installed: 1.6.1")).to_be_visible()
        expect(section.get_by_text("Available: 1.6.2")).to_be_visible()
        expect(section.get_by_text("Update available")).to_be_visible()
        expect(section.get_by_role("button", name="Refresh")).to_be_enabled()
        section.get_by_role("button", name="Refresh").click()
        expect(section.get_by_text("Available: 1.6.2")).to_be_visible()
        assert page.evaluate("window.softwareVersionRequests") == 2
    else:
        expect(section).not_to_be_visible()
        assert page.evaluate("window.softwareVersionRequests ?? 0") == 0
    assert not unexpected


@pytest.mark.parametrize("width", [390, 1440])
@pytest.mark.parametrize("hillshade_installed", [False, True])
def test_software_update_requires_confirmation_and_exact_versions(
    chromium, width, hillshade_installed
):
    page = chromium.new_page(viewport={"width": width, "height": 844})
    unexpected = serve_panel(page)
    page.goto(
        f"{ORIGIN}/?locked&packages&softwareUpdate"
        + ("&hillshadeInstalled" if hillshade_installed else "")
    )
    page.get_by_label("Vault passphrase").fill("synthetic passphrase")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Integration settings", exact=True).click()
    section = page.locator(".software-versions")
    section.locator("summary").click()
    summary = (
        "Installed map packages: 2 · 2.34 GB"
        if hillshade_installed
        else "Installed map packages: 1 · 2.1 GB"
    )
    expect(section.get_by_text(summary)).to_be_visible()
    button = section.get_by_role("button", name="Update Valhalla for TrackAtlas")
    expect(button).to_be_enabled()
    page.once("dialog", lambda dialog: dialog.dismiss())
    button.click()
    assert page.evaluate("window.softwareUpdateRequests ?? []") == []
    page.once("dialog", lambda dialog: dialog.accept())
    button.click()
    expect(section.get_by_text("Installed: 1.6.2")).to_be_visible()
    assert page.evaluate("window.softwareUpdateRequests") == [
        {"target": "valhalla", "expected_current": "1.6.1", "expected_latest": "1.6.2"}
    ]
    assert not unexpected


def test_panel_updates_when_home_assistant_language_changes(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked")
    expect(page.get_by_label("Vault passphrase")).to_be_visible()
    page.evaluate("window.setPanelLanguage('fi-FI')")
    expect(page.get_by_label("Holvin tunnuslause")).to_be_visible()
    page.evaluate("window.setPanelLanguage('nl')")
    expect(page.get_by_label("Vault passphrase")).to_be_visible()
    assert not unexpected


@pytest.mark.parametrize("width", [320, 1440])
def test_recovery_key_setup_and_reset_are_explicit_and_clear_secrets(chromium, width):
    page = chromium.new_page(viewport={"width": width, "height": 844})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked")
    page.get_by_label("Vault passphrase").fill("synthetic current")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Integration settings", exact=True).click()
    setup = page.locator(".recovery-setup")
    setup.click()
    dialog = page.locator(".recovery-dialog")
    key = dialog.locator(".recovery-key-value")
    expect(key).to_have_text("a" * 64)
    assert dialog.evaluate("element => element.scrollWidth <= element.clientWidth")
    assert page.evaluate(
        """() => !JSON.stringify(localStorage).includes("a".repeat(64)) &&
          !JSON.stringify(sessionStorage).includes("a".repeat(64))"""
    )
    dialog.get_by_label("Current passphrase").fill("incorrect")
    dialog.get_by_role("button", name="Enable recovery key").click()
    assert not page.evaluate(
        "window.vaultRequests.some(item => item.action === 'finish_recovery_setup')"
    )
    dialog.get_by_label("I have saved the recovery key securely.").check()
    dialog.get_by_role("button", name="Enable recovery key").click()
    expect(dialog.locator('[role="alert"]')).to_contain_text("Check the passphrase")
    expect(key).to_have_text("a" * 64)
    dialog.get_by_label("Current passphrase").fill("synthetic current")
    dialog.get_by_role("button", name="Enable recovery key").click()
    expect(page.get_by_role("heading", name="Your vault is locked")).to_be_visible()
    expect(page.get_by_role("status")).to_have_text(
        "Recovery key enabled. Unlock the vault with your passphrase."
    )
    expect(key).to_be_empty()
    page.get_by_text("Recovery and other options", exact=True).click()
    page.locator(".vault-recovery-reset").click()
    reset = page.locator(".recovery-reset-dialog")
    reset.get_by_label("Recovery key").fill("a" * 64)
    reset.get_by_label("New passphrase", exact=True).fill("synthetic new passphrase")
    reset.get_by_label("Confirm new passphrase").fill("synthetic new passphrase")
    reset.get_by_role("button", name="Reset passphrase with recovery key").click()
    expect(reset).not_to_be_visible()
    expect(reset.get_by_label("Recovery key")).to_have_value("")
    assert page.evaluate(
        "window.vaultRequests.some(item => item.action === 'reset_passphrase')"
    )
    page.get_by_label("Vault passphrase").fill("synthetic new passphrase")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Integration settings", exact=True).click()
    expect(setup).to_be_hidden()
    assert not unexpected


@pytest.mark.parametrize("width", [320, 1024])
@pytest.mark.parametrize("outcome", ["copied", "denied", "legacy", "legacy_failed"])
def test_recovery_key_copy_and_confirmation_layout(chromium, width, outcome):
    page = chromium.new_page(viewport={"width": width, "height": 844})
    unexpected = serve_panel(page)
    if outcome in ("legacy", "legacy_failed"):
        result = "true" if outcome == "legacy" else "false"
        page.add_init_script(
            """Object.defineProperty(navigator, "clipboard", {value: undefined});
            document.execCommand = command => {
              const dialog = document.querySelector("trackatlas-panel")
                .shadowRoot.querySelector(".recovery-dialog");
              window.copiedRecoveryKey = dialog.querySelector("textarea").value;
              return command === "copy" && RESULT;
            };""".replace("RESULT", result)
        )
        origin = "http://trackatlas.test"
    else:
        page.add_init_script(
            """Object.defineProperty(navigator, "clipboard", {value: {
              writeText: async value => {
                if (DENIED) throw new DOMException("Denied", "NotAllowedError");
                window.copiedRecoveryKey = value;
              }
            }});""".replace("DENIED", "true" if outcome == "denied" else "false")
        )
        origin = ORIGIN
    transport = (
        "&transport=local_http&localHttpEnabled" if outcome.startswith("legacy") else ""
    )
    page.goto(f"{origin}/?locked{transport}")
    page.get_by_label("Vault passphrase").fill("synthetic current")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Integration settings", exact=True).click()
    page.locator(".recovery-setup").click()
    dialog = page.locator(".recovery-dialog")
    checkbox = dialog.get_by_label("I have saved the recovery key securely.")
    text = dialog.locator(".recovery-confirmation span")
    assert checkbox.bounding_box()["x"] < text.bounding_box()["x"]
    assert abs(checkbox.bounding_box()["y"] - text.bounding_box()["y"]) <= 6
    assert dialog.evaluate("element => element.scrollWidth <= element.clientWidth")
    copy = dialog.get_by_role("button", name="Copy recovery key")
    assert not copy.inner_text().strip()
    assert copy.bounding_box()["width"] >= 44
    copy.focus()
    copy.press("Enter")
    status = dialog.locator(".recovery-copy-status")
    if outcome in ("denied", "legacy_failed"):
        expect(status).to_have_text("Could not copy. Select and copy the key manually.")
    else:
        expect(status).to_have_text("Key copied. Clear the clipboard after saving it.")
        assert page.evaluate("window.copiedRecoveryKey") == "a" * 64
    assert dialog.locator("textarea").count() == 0
    dialog.get_by_role("button", name="Cancel").click()
    expect(dialog.locator(".recovery-copy")).to_be_disabled()
    expect(status).to_be_hidden()
    assert not unexpected


def test_recovery_key_copy_works_on_local_http(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto("http://trackatlas.test/?locked&transport=local_http&localHttpEnabled")
    assert page.evaluate("!window.isSecureContext && !navigator.clipboard")
    page.get_by_label("Vault passphrase").fill("synthetic current")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Integration settings", exact=True).click()
    page.locator(".recovery-setup").click()
    dialog = page.locator(".recovery-dialog")
    dialog.get_by_role("button", name="Copy recovery key").click()
    expect(dialog.locator(".recovery-copy-status")).to_have_text(
        "Key copied. Clear the clipboard after saving it."
    )
    expect(dialog.locator("textarea")).to_have_count(0)
    assert not unexpected


def test_recovery_setup_cancellation_and_account_switch_clear_key(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked")
    page.get_by_label("Vault passphrase").fill("synthetic current")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Integration settings", exact=True).click()
    setup = page.locator(".recovery-setup")
    setup.click()
    dialog = page.locator(".recovery-dialog")
    key = dialog.locator(".recovery-key-value")
    expect(key).to_have_text("a" * 64)
    dialog.get_by_role("button", name="Cancel").click()
    expect(key).to_be_empty()
    assert page.evaluate(
        "window.vaultRequests.some(item => item.action === 'cancel_recovery_setup')"
    )
    setup.click()
    expect(key).to_have_text("a" * 64)
    page.evaluate("window.setPanelUser('another-synthetic-user')")
    expect(key).to_be_empty()
    expect(dialog).not_to_be_visible()
    assert not unexpected


def test_recovery_setup_shows_indeterminate_progress_until_finished(chromium):
    page = chromium.new_page()
    page.clock.install()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&delayRecoveryFinish")
    page.get_by_label("Vault passphrase").fill("synthetic current")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Integration settings", exact=True).click()
    page.locator(".recovery-setup").click()
    dialog = page.locator(".recovery-dialog")
    dialog.get_by_label("I have saved the recovery key securely.").check()
    dialog.get_by_label("Current passphrase").fill("synthetic current")
    dialog.get_by_role("button", name="Enable recovery key").click()
    progress = dialog.locator(".recovery-progress")
    expect(progress).to_be_visible()
    assert progress.get_attribute("value") is None
    expect(dialog.locator(".recovery-progress-status")).to_contain_text(
        "preparing the encrypted vault"
    )
    expect(dialog.get_by_role("button", name="Cancel")).to_be_disabled()
    expect(dialog.get_by_role("button", name="Enable recovery key")).to_be_disabled()
    page.keyboard.press("Escape")
    expect(dialog).to_be_visible()
    page.clock.fast_forward(300_001)
    expect(progress).to_be_visible()
    expect(dialog.locator(".recovery-status")).to_be_hidden()
    page.evaluate("window.finishRecoverySetup()")
    expect(dialog).to_be_hidden()
    expect(page.get_by_role("heading", name="Your vault is locked")).to_be_visible()
    assert not unexpected


def test_recovery_setup_expiry_removes_key_and_requires_restart(chromium):
    page = chromium.new_page()
    page.clock.install()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked")
    page.get_by_label("Vault passphrase").fill("synthetic current")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Integration settings", exact=True).click()
    page.locator(".recovery-setup").click()
    dialog = page.locator(".recovery-dialog")
    expect(dialog.locator(".recovery-key-value")).to_have_text("a" * 64)
    page.clock.fast_forward(300_001)
    expect(dialog.locator(".recovery-key-value")).to_be_empty()
    expect(dialog.locator('[role="alert"]')).to_contain_text("Setup expired")
    expect(dialog.get_by_role("button", name="Enable recovery key")).to_be_disabled()
    expect(dialog.get_by_role("button", name="Copy recovery key")).to_be_disabled()
    dialog.get_by_role("button", name="Cancel").click()
    page.locator(".recovery-setup").click()
    expect(dialog.get_by_role("button", name="Enable recovery key")).to_be_enabled()
    assert not unexpected


def test_server_rejected_expired_recovery_key_is_removed(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&expireRecoveryFinish")
    page.get_by_label("Vault passphrase").fill("synthetic current")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Integration settings", exact=True).click()
    page.locator(".recovery-setup").click()
    dialog = page.locator(".recovery-dialog")
    dialog.get_by_label("I have saved the recovery key securely.").check()
    dialog.get_by_label("Current passphrase").fill("synthetic current")
    dialog.get_by_role("button", name="Enable recovery key").click()
    expect(dialog.locator(".recovery-key-value")).to_be_empty()
    expect(dialog.locator('[role="alert"]')).to_contain_text("Setup expired")
    expect(dialog.get_by_role("button", name="Enable recovery key")).to_be_disabled()
    expect(dialog.get_by_role("button", name="Copy recovery key")).to_be_disabled()
    assert not unexpected


@pytest.mark.parametrize("leave_settings", ["account", "close"])
def test_late_recovery_key_does_not_appear_after_leaving_settings(
    chromium, leave_settings
):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&delayRecoveryStart")
    page.get_by_label("Vault passphrase").fill("synthetic current")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Integration settings", exact=True).click()
    page.locator(".recovery-setup").click()
    page.wait_for_function("typeof window.finishRecoveryStart === 'function'")
    if leave_settings == "account":
        page.evaluate("window.setPanelUser('another-synthetic-user')")
    else:
        page.locator(".drawer-close").click()
    page.evaluate("window.finishRecoveryStart()")
    expect(page.locator(".recovery-key-value")).to_be_empty()
    expect(page.locator(".recovery-dialog")).not_to_be_visible()
    page.wait_for_function(
        "window.vaultRequests.some(item => item.action === 'cancel_recovery_setup')"
    )
    assert not unexpected


@pytest.mark.parametrize("width", [320, 1024])
def test_backup_can_be_restored_with_recovery_key(chromium, width):
    page = chromium.new_page(viewport={"width": width, "height": 800})
    unexpected = serve_panel(page)
    page.goto(ORIGIN)
    page.locator(".vault-restore").click()
    dialog = page.locator(".backup-dialog")
    dialog.get_by_label("Encrypted backup file").set_input_files(
        {
            "name": "synthetic.db",
            "mimeType": "application/octet-stream",
            "buffer": b"synthetic backup",
        }
    )
    checkbox = dialog.get_by_label("Restore with a recovery key")
    checkbox_box = checkbox.bounding_box()
    text_box = dialog.locator(".backup-use-recovery span").bounding_box()
    assert text_box["x"] - (checkbox_box["x"] + checkbox_box["width"]) >= 10
    assert abs(checkbox_box["y"] - text_box["y"]) <= 6
    assert dialog.evaluate("element => element.scrollWidth <= element.clientWidth")
    dialog.get_by_label("Restore with a recovery key").check()
    dialog.get_by_label("Recovery key", exact=True).fill("a" * 64)
    dialog.get_by_label("New passphrase", exact=True).fill("synthetic new passphrase")
    dialog.get_by_label("Confirm new passphrase").fill("different passphrase")
    dialog.get_by_role("button", name="Restore backup").click()
    expect(dialog.get_by_role("status")).to_have_text(
        "The new passphrases do not match."
    )
    assert not page.evaluate("window.backupRequests")
    dialog.get_by_label("Confirm new passphrase").fill("synthetic new passphrase")
    dialog.get_by_role("button", name="Restore backup").click()
    expect(page.get_by_role("heading", name="Your vault is locked")).to_be_visible()
    assert page.evaluate("window.backupRequests") == [
        {
            "action": "restore",
            "replace": False,
            "localHttp": False,
            "hasPassphrase": True,
            "fileName": "synthetic.db",
            "recovery": True,
            "hasNewPassphrase": True,
            "confirmationMatches": True,
        }
    ]
    expect(dialog.locator('input[name="passphrase"]')).to_have_value("")
    assert not unexpected


@pytest.mark.parametrize("width", [320, 1024])
def test_new_vault_can_restore_backup_from_gate(chromium, width):
    page = chromium.new_page(viewport={"width": width, "height": 800})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?language=fi-FI")
    page.get_by_role("button", name="Palauta varmuuskopio").click()
    dialog = page.locator(".backup-dialog")
    file_input = dialog.get_by_label("Salattu varmuuskopiotiedosto")
    passphrase = dialog.get_by_label("Holvin tunnuslause")
    assert file_input.bounding_box()["y"] < passphrase.bounding_box()["y"]
    expect(file_input).to_be_focused()
    page.keyboard.press("Tab")
    expect(passphrase).to_be_focused()
    dialog.get_by_label("Holvin tunnuslause").fill("synthetic passphrase")
    dialog.get_by_label("Salattu varmuuskopiotiedosto").set_input_files(
        {
            "name": "synthetic.db",
            "mimeType": "application/octet-stream",
            "buffer": b"synthetic backup",
        }
    )
    assert dialog.evaluate("element => element.scrollWidth <= element.clientWidth")
    dialog.get_by_role("button", name="Palauta varmuuskopio").click()
    expect(page.get_by_role("heading", name="Holvisi on lukittu")).to_be_visible()
    assert page.evaluate("window.backupRequests") == [
        {
            "action": "restore",
            "replace": False,
            "localHttp": False,
            "hasPassphrase": True,
            "fileName": "synthetic.db",
        }
    ]
    assert not unexpected


@pytest.mark.parametrize(
    ("width", "language", "label"),
    [
        (320, "fi-FI", "Palautus ja muut vaihtoehdot"),
        (1440, "en", "Recovery and other options"),
    ],
)
def test_locked_vault_recovery_options_are_collapsed_and_keyboard_accessible(
    chromium, width, language, label
):
    page = chromium.new_page(viewport={"width": width, "height": 800})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&archives&recoveryConfigured&language={language}")
    options = page.locator(".vault-recovery-options")
    summary = options.locator("summary")
    expect(summary).to_have_text(label)
    expect(page.locator(".vault-restore")).to_be_hidden()
    expect(page.locator(".vault-abandon")).to_be_hidden()
    expect(page.locator(".vault-recovery-reset")).to_be_hidden()
    expect(page.locator(".vault-archives")).to_be_hidden()
    summary.focus()
    summary.press("Enter")
    expect(page.locator(".vault-restore")).to_be_visible()
    expect(page.locator(".vault-abandon")).to_be_visible()
    expect(page.locator(".vault-recovery-reset")).to_be_visible()
    expect(page.locator(".vault-archives")).to_be_visible()
    assert page.locator(".vault-card").evaluate(
        "element => element.scrollWidth <= element.clientWidth"
    )
    page.locator(".vault-restore").click()
    dialog = page.locator(".backup-dialog")
    expect(dialog).to_be_visible()
    dialog.locator(".backup-cancel").click()
    expect(page.locator(".vault-restore")).to_be_visible()
    summary.focus()
    summary.press("Space")
    expect(page.locator(".vault-restore")).to_be_hidden()
    assert not unexpected


@pytest.mark.parametrize("width", [320, 1024])
def test_locked_vault_abandon_requires_confirmation(chromium, width):
    page = chromium.new_page(viewport={"width": width, "height": 800})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&language=fi-FI")
    page.get_by_text("Palautus ja muut vaihtoehdot", exact=True).click()
    page.get_by_role("button", name="Aloita alusta uudella holvilla").click()
    dialog = page.locator(".abandon-dialog")
    expect(dialog).to_be_visible()
    expect(dialog).to_contain_text("Vanha holvi vaatii edelleen alkuperäisen")
    assert dialog.evaluate("element => element.scrollWidth <= element.clientWidth")
    dialog.get_by_role("button", name="Peruuta").click()
    assert not page.evaluate(
        "window.vaultRequests.some(item => item.action === 'abandon')"
    )
    page.get_by_role("button", name="Aloita alusta uudella holvilla").click()
    dialog.get_by_role("button", name="Aloita alusta uudella holvilla").click()
    expect(dialog).to_be_visible()
    assert not page.evaluate(
        "window.vaultRequests.some(item => item.action === 'abandon')"
    )
    dialog.get_by_role("checkbox").check()
    dialog.get_by_role("button", name="Aloita alusta uudella holvilla").click()
    expect(page.get_by_role("heading", name="Luo salattu holvi")).to_be_visible()
    expect(page.get_by_role("button", name="Palauta varmuuskopio")).to_be_visible()
    expect(page.locator(".vault-recovery-options")).to_be_hidden()
    assert (
        page.evaluate(
            "window.vaultRequests.filter(item => item.action === 'abandon').length"
        )
        == 1
    )
    assert not unexpected


def test_abandon_uncertain_result_does_not_offer_immediate_retry(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&uncertainAbandon")
    page.get_by_text("Recovery and other options", exact=True).click()
    page.get_by_role("button", name="Start over with a new vault").click()
    dialog = page.locator(".abandon-dialog")
    dialog.get_by_role("checkbox").check()
    dialog.get_by_role("button", name="Start over with a new vault").click()
    expect(page.get_by_role("alert")).to_contain_text(
        "The result could not be confirmed"
    )
    expect(page.locator(".vault-abandon")).to_be_hidden()
    assert not unexpected


def test_abandon_confirmation_closes_when_account_changes(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked")
    page.get_by_text("Recovery and other options", exact=True).click()
    page.get_by_role("button", name="Start over with a new vault").click()
    dialog = page.locator(".abandon-dialog")
    dialog.get_by_role("checkbox").check()
    page.evaluate("window.setPanelUser('another-user')")
    expect(dialog).to_be_hidden()
    assert not page.evaluate(
        "window.vaultRequests.some(item => item.action === 'abandon')"
    )
    assert not unexpected


def test_abandon_reports_vault_open_in_another_session(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&abandonOpen")
    page.get_by_text("Recovery and other options", exact=True).click()
    page.get_by_role("button", name="Start over with a new vault").click()
    dialog = page.locator(".abandon-dialog")
    dialog.get_by_role("checkbox").check()
    dialog.get_by_role("button", name="Start over with a new vault").click()
    expect(page.get_by_role("alert")).to_have_text(
        "The vault is open in another session. Lock it before starting over."
    )
    assert not unexpected


@pytest.mark.parametrize("width", [320, 1024])
@pytest.mark.parametrize("state", ["locked", "uninitialized"])
def test_archived_vault_can_be_restored_from_gate(chromium, width, state):
    page = chromium.new_page(viewport={"width": width, "height": 800})
    unexpected = serve_panel(page)
    locked = "&locked" if state == "locked" else ""
    page.goto(f"{ORIGIN}/?archives{locked}")
    if state == "locked":
        page.get_by_text("Recovery and other options", exact=True).click()
    page.locator(".vault-archives").click()
    dialog = page.locator(".archives-dialog")
    expect(dialog).to_be_visible()
    expect(dialog.locator(".archive-delete-form")).to_be_hidden()
    assert dialog.evaluate("element => element.scrollWidth <= element.clientWidth")
    checkbox = dialog.locator(".archive-restore-form .archive-confirm input")
    confirmation = dialog.locator(".archive-restore-form .archive-confirm span")
    assert checkbox.bounding_box()["x"] < confirmation.bounding_box()["x"]
    assert abs(checkbox.bounding_box()["y"] - confirmation.bounding_box()["y"]) <= 6
    restore = dialog.locator(".archive-restore")
    assert dialog.locator(".archives-close").count() == 0
    actions = dialog.locator(".archive-restore-form .archives-actions").bounding_box()
    button = restore.bounding_box()
    assert abs((button["x"] + button["width"]) - (actions["x"] + actions["width"])) <= 1
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    page.locator(".vault-archives").click()
    dialog.get_by_label("Vault passphrase").fill("synthetic passphrase")
    expect(dialog.locator(".archive-restore")).to_be_disabled()
    assert not page.evaluate("window.archiveRequests")
    dialog.get_by_role("checkbox").check()
    dialog.locator(".archive-restore").click()
    expect(page.get_by_role("heading", name="Your vault is locked")).to_be_visible()
    assert page.evaluate("window.archiveRequests") == [
        {
            "action": "restore_archive",
            "id": "u-" + "a" * 32,
            "replace": state == "locked",
            "hasPassphrase": True,
        }
    ]
    assert not unexpected


@pytest.mark.parametrize("width", [320, 1024])
def test_archive_deletion_is_available_only_when_archives_exist(chromium, width):
    page = chromium.new_page(viewport={"width": width, "height": 800})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&archives")
    page.get_by_label("Vault passphrase").fill("synthetic passphrase")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Integration settings", exact=True).click()
    page.get_by_text("Backup and restore", exact=True).click()
    manage = page.locator(".settings-archives")
    expect(manage).to_be_visible()
    manage.click()
    dialog = page.locator(".archives-dialog")
    remove = dialog.locator(".archive-delete-form")
    expect(remove).to_be_visible()
    dismiss = dialog.get_by_role("button", name="Close", exact=True)
    title = dialog.locator("#archives-title").bounding_box()
    close_box = dismiss.bounding_box()
    assert close_box["x"] > title["x"] + title["width"]
    assert close_box["width"] >= 44 and close_box["height"] >= 44
    remove.get_by_role("checkbox").check()
    dismiss.click()
    expect(dialog).to_be_hidden()
    manage.click()
    expect(remove.get_by_role("checkbox")).not_to_be_checked()
    dialog.get_by_label("Vault passphrase").fill("synthetic passphrase")
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    expect(page.locator(".settings-panel")).to_be_visible()
    manage.click()
    expect(dialog.get_by_label("Vault passphrase")).to_be_empty()
    for form in (dialog.locator(".archive-restore-form"), remove):
        checkbox = form.locator(".archive-confirm input").bounding_box()
        text = form.locator(".archive-confirm span").bounding_box()
        assert checkbox["x"] < text["x"]
        assert abs(checkbox["y"] - text["y"]) <= 6
    actions = dialog.locator(".archive-restore-form .archives-actions").bounding_box()
    restore = dialog.locator(".archive-restore").bounding_box()
    delete = remove.bounding_box()
    assert dialog.locator(".archives-close").count() == 0
    assert (
        abs((restore["x"] + restore["width"]) - (actions["x"] + actions["width"])) <= 1
    )
    assert restore["y"] + restore["height"] < delete["y"]
    assert dialog.evaluate("element => element.scrollWidth <= element.clientWidth")
    expect(remove.get_by_role("button", name="Delete archive")).to_be_disabled()
    assert not page.evaluate("window.archiveRequests")
    remove.get_by_role("checkbox").check()
    remove.get_by_role("button", name="Delete archive").click()
    expect(dialog).to_be_hidden()
    expect(manage).to_be_hidden()
    assert page.evaluate("window.archiveRequests") == [
        {"action": "delete_archive", "id": "u-" + "a" * 32, "confirm": True}
    ]
    assert not unexpected


@pytest.mark.parametrize(("width", "dark"), [(320, False), (1440, True)])
def test_archive_cards_follow_selection_and_reset_confirmations(chromium, width, dark):
    page = chromium.new_page(viewport={"width": width, "height": 850})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&archiveLayout" + ("&dark" if dark else ""))
    page.get_by_label("Vault passphrase").fill("synthetic vault passphrase")
    page.get_by_role("button", name="Unlock vault", exact=True).click()
    page.get_by_role("button", name="Integration settings", exact=True).click()
    page.get_by_text("Backup and restore", exact=True).click()
    page.locator(".settings-archives").click()
    dialog = page.locator(".archives-dialog")
    options = dialog.get_by_role("radio")
    expect(options).to_have_count(3)
    expect(options.first).to_be_focused()
    expect(options.first).to_be_checked()
    expect(dialog.locator(".archive-latest")).to_have_text("Latest")
    expect(dialog.locator(".archive-selection code")).to_have_text("u-" + "a" * 32)
    assert dialog.evaluate("element => element.scrollWidth <= element.clientWidth")
    listing = dialog.locator(".archives-layout > section").bounding_box()
    cards = dialog.locator(".archives-detail").bounding_box()
    if width == 320:
        assert cards["y"] >= listing["y"] + listing["height"]
    else:
        assert cards["x"] >= listing["x"] + listing["width"]
        assert cards["y"] == listing["y"]

    restore = dialog.locator(".archive-restore-form")
    remove = dialog.locator(".archive-delete-form")
    restore.get_by_role("checkbox").check()
    expect(restore.get_by_role("button", name="Restore backup")).to_be_disabled()
    restore.get_by_label("Vault passphrase").fill("synthetic archive passphrase")
    expect(restore.get_by_role("button", name="Restore backup")).to_be_enabled()
    remove.get_by_role("checkbox").check()

    options.first.focus()
    page.keyboard.press("ArrowDown")
    expect(options.nth(1)).to_be_checked()
    expect(dialog.locator(".archive-selection code")).to_have_text("u-" + "b" * 32)
    expect(restore.get_by_label("Vault passphrase")).to_be_empty()
    expect(restore.get_by_role("checkbox")).not_to_be_checked()
    expect(remove.get_by_role("checkbox")).not_to_be_checked()
    expect(remove.get_by_role("button", name="Delete archive")).to_be_disabled()
    remove.get_by_role("checkbox").check()
    remove.get_by_role("button", name="Delete archive").click()
    expect(dialog).to_be_hidden()
    assert page.evaluate("window.archiveRequests") == [
        {"action": "delete_archive", "id": "u-" + "b" * 32, "confirm": True}
    ]
    assert not unexpected


def test_archive_restore_from_settings_uses_restore_confirmation(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&archives")
    page.get_by_label("Vault passphrase").fill("synthetic passphrase")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Integration settings", exact=True).click()
    page.get_by_text("Backup and restore", exact=True).click()
    page.locator(".settings-archives").click()
    dialog = page.locator(".archives-dialog")
    dialog.get_by_label("Vault passphrase").fill("synthetic passphrase")
    expect(dialog.locator(".archive-restore")).to_be_disabled()
    assert not page.evaluate("window.archiveRequests")
    dialog.locator(".archive-restore-form").get_by_role("checkbox").check()
    dialog.locator(".archive-restore").click()
    expect(page.get_by_role("heading", name="Your vault is locked")).to_be_visible()
    assert page.evaluate("window.archiveRequests") == [
        {
            "action": "restore_archive",
            "id": "u-" + "a" * 32,
            "replace": True,
            "hasPassphrase": True,
        }
    ]
    assert not unexpected


def test_archive_dialog_stays_open_while_deletion_is_pending(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&archives&delayArchiveDelete")
    page.get_by_label("Vault passphrase").fill("synthetic passphrase")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Integration settings", exact=True).click()
    page.get_by_text("Backup and restore", exact=True).click()
    page.locator(".settings-archives").click()
    dialog = page.locator(".archives-dialog")
    remove = dialog.locator(".archive-delete-form")
    remove.get_by_role("checkbox").check()
    remove.get_by_role("button", name="Delete archive").click()
    expect(remove.get_by_role("button", name="Delete archive")).to_be_disabled()
    page.keyboard.press("Escape")
    expect(dialog).to_be_visible()
    expect(dialog.get_by_role("button", name="Close", exact=True)).to_be_disabled()
    expect(dialog.locator(".archive-restore")).to_be_disabled()
    page.evaluate("window.finishArchiveDelete()")
    expect(dialog).to_be_hidden()
    assert not unexpected


def test_archive_delete_stays_disabled_after_uncertain_result(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&archiveLayout&uncertainArchiveDelete")
    page.get_by_label("Vault passphrase").fill("synthetic passphrase")
    page.get_by_role("button", name="Unlock vault", exact=True).click()
    page.get_by_role("button", name="Integration settings", exact=True).click()
    page.get_by_text("Backup and restore", exact=True).click()
    page.locator(".settings-archives").click()
    dialog = page.locator(".archives-dialog")
    remove = dialog.locator(".archive-delete-form")
    confirm = remove.get_by_role("checkbox")
    delete = remove.get_by_role("button", name="Delete archive")
    confirm.check()
    delete.click()
    status = dialog.get_by_role("alert")
    expect(status).to_contain_text("Deletion could not be confirmed")
    dialog.get_by_role("radio").nth(1).check()
    confirm.check()
    expect(delete).to_be_disabled()
    expect(status).to_be_visible()
    assert len(page.evaluate("window.archiveRequests")) == 1
    assert not unexpected


def test_locked_vault_clears_archive_dialog_after_delete_rejection(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&archives&lockDuringArchiveDelete")
    page.get_by_label("Vault passphrase").fill("synthetic passphrase")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Integration settings", exact=True).click()
    page.get_by_text("Backup and restore", exact=True).click()
    page.locator(".settings-archives").click()
    dialog = page.locator(".archives-dialog")
    remove = dialog.locator(".archive-delete-form")
    remove.get_by_role("checkbox").check()
    remove.get_by_role("button", name="Delete archive").click()
    expect(dialog).to_be_hidden()
    expect(page.get_by_role("heading", name="Your vault is locked")).to_be_visible()
    assert not unexpected


def test_restore_accepts_file_reported_larger_than_previous_limit(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?language=fi-FI")
    page.get_by_role("button", name="Palauta varmuuskopio").click()
    dialog = page.locator(".backup-dialog")
    dialog.get_by_label("Holvin tunnuslause").fill("synthetic passphrase")
    dialog.get_by_label("Salattu varmuuskopiotiedosto").set_input_files(
        {
            "name": "synthetic.db",
            "mimeType": "application/octet-stream",
            "buffer": b"synthetic backup",
        }
    )
    page.evaluate(
        """Object.defineProperty(File.prototype, 'size', {
            get() { return 320 * 1024 * 1024; }
        })"""
    )
    dialog.get_by_role("button", name="Palauta varmuuskopio").click()
    expect(page.get_by_role("heading", name="Holvisi on lukittu")).to_be_visible()
    assert len(page.evaluate("window.backupRequests")) == 1
    assert not unexpected


@pytest.mark.parametrize("width", [320, 1024])
@pytest.mark.parametrize("state", ["locked", "new"])
def test_vault_restore_button_has_space_after_entry_form(chromium, width, state):
    page = chromium.new_page(viewport={"width": width, "height": 800})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked" if state == "locked" else ORIGIN)
    entry = page.locator("#vault-entry")
    restore = page.locator(".vault-restore")
    expect(entry).to_be_visible()
    if state == "locked":
        page.get_by_text("Recovery and other options", exact=True).click()
    expect(restore).to_be_visible()
    assert (
        restore.bounding_box()["y"]
        - (entry.bounding_box()["y"] + entry.bounding_box()["height"])
        >= 12
    )
    assert page.locator(".vault-card").evaluate(
        "element => element.scrollWidth <= element.clientWidth"
    )
    assert not unexpected


def test_new_vault_restore_requires_local_http_consent(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto("http://trackatlas.test/?transport=local_http")
    restore = page.locator(".vault-restore")
    expect(restore).to_be_hidden()
    page.get_by_role(
        "checkbox", name="I understand the risk. Allow vault access over local HTTP"
    ).check()
    restore.click()
    dialog = page.locator(".backup-dialog")
    dialog.get_by_label("Vault passphrase").fill("synthetic passphrase")
    dialog.get_by_label("Encrypted backup file").set_input_files(
        {
            "name": "synthetic.db",
            "mimeType": "application/octet-stream",
            "buffer": b"synthetic backup",
        }
    )
    dialog.get_by_role("button", name="Restore backup").click()
    expect(
        page.locator("#vault-entry").get_by_label("Vault passphrase")
    ).to_be_visible()
    assert page.evaluate("window.backupRequests[0].localHttp") is True
    assert not unexpected


@pytest.mark.parametrize("failure", ["uncertainBackup", "lostBackupResponse"])
def test_restore_uncertain_result_prevents_immediate_retry(chromium, failure):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?{failure}")
    page.locator(".vault-restore").click()
    dialog = page.locator(".backup-dialog")
    dialog.get_by_label("Vault passphrase").fill("synthetic passphrase")
    dialog.get_by_label("Encrypted backup file").set_input_files(
        {
            "name": "synthetic.db",
            "mimeType": "application/octet-stream",
            "buffer": b"synthetic backup",
        }
    )
    submit = dialog.get_by_role("button", name="Restore backup")
    submit.click()
    expect(
        dialog.get_by_text("Restore could not be confirmed", exact=False)
    ).to_be_visible()
    expect(submit).to_be_disabled()
    assert len(page.evaluate("window.backupRequests")) == 1
    assert not unexpected


@pytest.mark.parametrize("width", [320, 1024])
def test_backup_settings_export_and_confirm_replacement(chromium, width):
    page = chromium.new_page(
        viewport={"width": width, "height": 800}, timezone_id="Europe/Helsinki"
    )
    page.clock.set_fixed_time("2026-12-25T22:30:00Z")
    unexpected = serve_panel(page)
    page.add_init_script("window.showSaveFilePicker = undefined;")
    page.goto(f"{ORIGIN}/?locked")
    page.get_by_label("Vault passphrase").fill("synthetic passphrase")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Integration settings", exact=True).click()
    assert page.locator(".settings-panel > details > summary").all_text_contents()[
        -1
    ].strip() == ("Backup and restore")
    page.get_by_text("Backup and restore", exact=True).click()
    if width == 320:
        page.add_style_tag(content="html { font-size: 125%; }")
    page.get_by_role("button", name="Download backup").click()
    dialog = page.locator(".backup-dialog")
    expect(dialog.locator(".backup-file-label")).to_be_hidden()
    expect(dialog.get_by_label("Vault passphrase")).to_be_focused()
    cancel = dialog.get_by_role("button", name="Cancel").bounding_box()
    primary = dialog.get_by_role("button", name="Download backup").bounding_box()
    assert primary["x"] > cancel["x"]
    assert cancel["height"] >= 44 and primary["height"] >= 44
    assert dialog.evaluate("element => element.scrollWidth <= element.clientWidth")
    dialog.get_by_label("Vault passphrase").fill("synthetic passphrase")
    with page.expect_download() as downloading:
        dialog.get_by_role("button", name="Download backup").click()
    assert downloading.value.suggested_filename == "2026-12-26_trackatlas_backup.db"
    expect(dialog.get_by_role("status")).to_have_text(
        "Backup download started. Check the browser to confirm it was saved."
    )
    expect(dialog.locator(".backup-cancel")).to_have_text("Close")
    dismiss = dialog.locator(".backup-dismiss")
    expect(dismiss).to_have_accessible_name("Close")
    dismiss.click()
    expect(dialog).to_be_hidden()
    page.get_by_role("button", name="Restore backup").click()
    expect(dialog.locator(".backup-cancel")).to_have_text("Cancel")
    expect(dialog.get_by_label("Encrypted backup file")).to_be_focused()
    assert dialog.evaluate("element => element.scrollWidth <= element.clientWidth")
    dialog.get_by_label("Vault passphrase").fill("synthetic passphrase")
    dialog.get_by_label("Encrypted backup file").set_input_files(
        {
            "name": "synthetic.db",
            "mimeType": "application/octet-stream",
            "buffer": b"synthetic backup",
        }
    )
    confirmations = []
    page.on(
        "dialog", lambda prompt: (confirmations.append(prompt.message), prompt.accept())
    )
    dialog.get_by_role("button", name="Restore backup").click()
    gate = page.locator("#vault-entry")
    expect(gate.get_by_label("Vault passphrase")).to_be_visible()
    assert "Back it up separately first" in confirmations[0]
    assert page.evaluate("window.backupRequests") == [
        {"action": "export", "hasPassphrase": True},
        {
            "action": "restore",
            "replace": True,
            "localHttp": False,
            "hasPassphrase": True,
            "fileName": "synthetic.db",
        },
    ]
    assert not unexpected


@pytest.mark.parametrize("width", [320, 1024])
def test_backup_export_shows_progress_until_download_is_ready(chromium, width):
    page = chromium.new_page(
        viewport={"width": width, "height": 800}, timezone_id="Europe/Helsinki"
    )
    page.clock.set_fixed_time("2026-12-25T22:30:00Z")
    unexpected = serve_panel(page)
    page.add_init_script("window.showSaveFilePicker = undefined;")
    page.goto(f"{ORIGIN}/?locked&delayBackup")
    page.evaluate("window.backupProgress = {phase: 'creating', completed: 1, total: 4}")
    page.get_by_label("Vault passphrase").fill("synthetic passphrase")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Integration settings", exact=True).click()
    page.get_by_text("Backup and restore", exact=True).click()
    page.get_by_role("button", name="Download backup").click()
    dialog = page.locator(".backup-dialog")
    progress = dialog.locator(".backup-progress")
    expect(progress).to_be_hidden()
    dialog.get_by_label("Vault passphrase").fill("synthetic passphrase")
    submit = dialog.get_by_role("button", name="Download backup")
    submit.click()
    expect(progress).to_be_visible()
    expect(submit).to_be_disabled()
    expect(dialog.locator(".backup-dismiss")).to_be_disabled()
    expect(dialog.get_by_role("status")).to_have_text("Creating backup")
    expect(progress).to_have_attribute("value", "25")
    expect(dialog.locator(".backup-percent")).to_have_text("25%")
    expect(dialog.locator(".backup-progress-wrap")).to_have_css("margin-bottom", "16px")
    actions = dialog.locator(".detail-actions").bounding_box()
    submit_box = submit.bounding_box()
    cancel_box = dialog.locator(".backup-cancel").bounding_box()
    assert (
        abs(submit_box["x"] + submit_box["width"] - actions["x"] - actions["width"])
        <= 1
    )
    assert abs(submit_box["y"] - cancel_box["y"]) <= 2
    page.evaluate("window.backupProgress = {phase: 'checking', completed: 1, total: 3}")
    expect(dialog.get_by_role("status")).to_have_text(
        "Checking backup (checks completed)"
    )
    expect(progress).to_have_attribute("value", "33")
    assert dialog.evaluate("element => element.scrollWidth <= element.clientWidth")
    page.evaluate("window.finishBackupExport()")
    expect(progress).to_be_visible()
    expect(dialog.get_by_role("status")).to_have_text("Downloading backup")
    page.evaluate("window.sendBackupChunk()")
    expect(progress).to_have_attribute("value", "38")
    with page.expect_download() as downloading:
        page.evaluate("window.finishBackupBody()")
    assert downloading.value.suggested_filename == "2026-12-26_trackatlas_backup.db"
    expect(progress).to_be_hidden()
    expect(submit).to_be_enabled()
    expect(dialog.get_by_role("status")).to_have_text(
        "Backup download started. Check the browser to confirm it was saved."
    )
    assert not unexpected


def test_backup_export_failure_hides_progress_and_reports_backup_error(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.add_init_script("window.showSaveFilePicker = undefined;")
    page.goto(f"{ORIGIN}/?locked&failBackup")
    page.get_by_label("Vault passphrase").fill("synthetic passphrase")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Integration settings", exact=True).click()
    page.get_by_text("Backup and restore", exact=True).click()
    page.get_by_role("button", name="Download backup").click()
    dialog = page.locator(".backup-dialog")
    dialog.get_by_label("Vault passphrase").fill("synthetic passphrase")
    submit = dialog.get_by_role("button", name="Download backup")
    submit.click()
    expect(dialog.get_by_role("status")).to_have_text("The backup operation failed.")
    expect(dialog.locator(".backup-progress")).to_be_hidden()
    expect(submit).to_be_enabled()
    assert not unexpected


@pytest.mark.parametrize(
    "outcome", ["saved", "cancelled", "write_failure", "close_failure"]
)
def test_backup_export_closes_only_after_confirmed_save(chromium, outcome):
    page = chromium.new_page(timezone_id="Europe/Helsinki")
    page.clock.set_fixed_time("2026-12-25T22:30:00Z")
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked")
    page.evaluate(
        """outcome => {
          window.savedBytes = [];
          window.showSaveFilePicker = async options => {
            window.backupPickerName = options.suggestedName;
            if (outcome === "cancelled") {
              throw new DOMException("cancelled", "AbortError");
            }
            return {createWritable: async () => new WritableStream({
              write(chunk) {
                if (outcome === "write_failure") {
                  throw new Error("synthetic disk failure");
                }
                window.savedBytes.push(...chunk);
              },
              close() {
                if (outcome === "close_failure") {
                  throw new Error("synthetic close failure");
                }
                return new Promise(resolve => { window.finishSaving = resolve; });
              },
            })};
          };
        }""",
        outcome,
    )
    page.get_by_label("Vault passphrase").fill("synthetic passphrase")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Integration settings", exact=True).click()
    page.get_by_text("Backup and restore", exact=True).click()
    page.get_by_role("button", name="Download backup").click()
    dialog = page.locator(".backup-dialog")
    dialog.get_by_label("Vault passphrase").fill("synthetic passphrase")
    submit = dialog.get_by_role("button", name="Download backup")
    submit.click()
    if outcome == "cancelled":
        expect(submit).to_be_enabled()
        expect(dialog).to_be_visible()
        assert page.evaluate("window.backupRequests") == []
    elif outcome in ("write_failure", "close_failure"):
        expect(dialog.get_by_role("status")).to_have_text(
            "The backup operation failed."
        )
        expect(submit).to_be_enabled()
        expect(dialog).to_be_visible()
    else:
        page.wait_for_function("typeof window.finishSaving === 'function'")
        expect(dialog).to_be_visible()
        expect(submit).to_be_disabled()
        assert page.evaluate(
            "new TextDecoder().decode(new Uint8Array(window.savedBytes))"
        ) == ("synthetic encrypted backup")
        page.evaluate("window.finishSaving()")
        expect(dialog).to_be_hidden()
    assert page.evaluate("window.backupPickerName") == "2026-12-26_trackatlas_backup.db"
    assert not unexpected


@pytest.mark.parametrize("unknown_length", [True, False])
def test_backup_export_handles_unknown_or_incorrect_length(chromium, unknown_length):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.add_init_script("window.showSaveFilePicker = undefined;")
    length = "unknownBackupLength" if unknown_length else "badBackupLength"
    page.goto(f"{ORIGIN}/?locked&delayBackup&{length}")
    page.get_by_label("Vault passphrase").fill("synthetic passphrase")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Integration settings", exact=True).click()
    page.get_by_text("Backup and restore", exact=True).click()
    page.get_by_role("button", name="Download backup").click()
    dialog = page.locator(".backup-dialog")
    dialog.get_by_label("Vault passphrase").fill("synthetic passphrase")
    dialog.get_by_role("button", name="Download backup").click()
    page.wait_for_function("typeof window.finishBackupExport === 'function'")
    page.evaluate("window.finishBackupExport()")
    expect(dialog.get_by_role("status")).to_have_text("Downloading backup")
    if unknown_length:
        assert dialog.locator(".backup-progress").get_attribute("value") is None
        with page.expect_download():
            page.evaluate("window.finishBackupBody()")
        expect(dialog.get_by_role("status")).to_have_text(
            "Backup download started. Check the browser to confirm it was saved."
        )
    else:
        page.evaluate("window.finishBackupBody()")
        expect(dialog.get_by_role("status")).to_have_text(
            "The backup operation failed."
        )
    expect(dialog).to_be_visible()
    assert not unexpected


@pytest.mark.parametrize("width", [320, 1024])
@pytest.mark.parametrize("invalid", [False, True])
def test_backup_restore_shows_progress_until_response(chromium, width, invalid):
    page = chromium.new_page(viewport={"width": width, "height": 800})
    unexpected = serve_panel(page)
    suffix = "&invalidBackupRestore" if invalid else ""
    page.goto(f"{ORIGIN}/?delayBackupRestore{suffix}")
    page.evaluate(
        "window.backupProgress = {phase: 'restore_uploading', completed: 8, total: 16}"
    )
    page.get_by_role("button", name="Restore backup").click()
    dialog = page.locator(".backup-dialog")
    progress = dialog.locator(".backup-progress")
    expect(progress).to_be_hidden()
    dialog.get_by_label("Vault passphrase").fill("synthetic passphrase")
    dialog.get_by_label("Encrypted backup file").set_input_files(
        {
            "name": "synthetic.db",
            "mimeType": "application/octet-stream",
            "buffer": b"synthetic backup",
        }
    )
    submit = dialog.get_by_role("button", name="Restore backup")
    submit.click()
    expect(progress).to_be_visible()
    expect(submit).to_be_disabled()
    expect(dialog.get_by_role("status")).to_have_text("Receiving backup")
    expect(progress).to_have_attribute("value", "50")
    page.evaluate(
        "window.backupProgress = {phase: 'restore_checking', completed: 1, total: 2}"
    )
    expect(dialog.get_by_role("status")).to_have_text(
        "Checking backup (checks completed)"
    )
    expect(progress).to_have_attribute("value", "50")
    page.evaluate(
        "window.backupProgress = {phase: 'restore_copying', completed: 3, total: 4}"
    )
    expect(dialog.get_by_role("status")).to_have_text("Copying backup")
    expect(progress).to_have_attribute("value", "75")
    page.evaluate(
        "window.backupProgress = {phase: 'restore_preparing', completed: 2, total: 7}"
    )
    expect(dialog.get_by_role("status")).to_have_text(
        "Preparing vault (steps completed)"
    )
    expect(progress).to_have_attribute("value", "28")
    page.evaluate(
        "window.backupProgress = {phase: 'restore_publishing', completed: 0, total: 0}"
    )
    expect(dialog.get_by_role("status")).to_have_text("Finalizing restore")
    assert progress.get_attribute("value") is None
    assert dialog.evaluate("element => element.scrollWidth <= element.clientWidth")
    page.wait_for_function("typeof window.finishBackupRestore === 'function'")
    page.evaluate("window.finishBackupRestore()")
    if invalid:
        expect(dialog.get_by_role("status")).to_have_text(
            "The backup is invalid, unsupported, or the passphrase is incorrect."
        )
        expect(progress).to_be_hidden()
        expect(submit).to_be_enabled()
    else:
        expect(dialog).to_be_hidden()
        expect(
            page.locator("#vault-entry").get_by_label("Vault passphrase")
        ).to_be_visible()
        page.get_by_text("Recovery and other options", exact=True).click()
        page.get_by_role("button", name="Restore backup").click()
        expect(dialog.locator(".backup-progress")).to_be_hidden()
    assert not unexpected


def test_restore_confirmation_cancelled_does_not_send_backup(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked")
    page.get_by_text("Recovery and other options", exact=True).click()
    page.get_by_role("button", name="Restore backup").click()
    dialog = page.locator(".backup-dialog")
    dialog.get_by_label("Vault passphrase").fill("synthetic passphrase")
    dialog.get_by_label("Encrypted backup file").set_input_files(
        {
            "name": "synthetic.db",
            "mimeType": "application/octet-stream",
            "buffer": b"synthetic backup",
        }
    )
    page.on("dialog", lambda prompt: prompt.dismiss())
    dialog.get_by_role("button", name="Restore backup").click()
    expect(dialog).to_be_visible()
    assert page.evaluate("window.backupRequests") == []
    assert not unexpected


@pytest.mark.parametrize("width", [320, 1024])
def test_language_setting_uses_system_default_and_persists(chromium, width):
    page = chromium.new_page(viewport={"width": width, "height": 800})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&language=en&systemLanguage=fi-FI")
    page.get_by_label("Holvin tunnuslause").fill("synthetic language test")
    page.get_by_role("button", name="Avaa holvin lukitus").click()
    page.get_by_role("button", name="Integraation asetukset", exact=True).click()
    language = page.get_by_role("combobox", name="Kieli", exact=True)
    expect(language).to_contain_text("Home Assistantin oletuskieli")
    assert page.locator("#settings-form").evaluate("""form => {
      const idle = form.querySelector('select[name="idle"]');
      const language = form.querySelector('.language-trigger');
      const afterIdle = idle.compareDocumentPosition(language)
        & Node.DOCUMENT_POSITION_FOLLOWING;
      return Boolean(afterIdle)
        && form.nextElementSibling.id === "change-passphrase-form";
    }""")
    language.focus()
    language.click()
    page.get_by_role("option", name="English", exact=True).click()
    language = page.get_by_role("combobox", name="Language", exact=True)
    expect(language).to_contain_text("English")
    expect(language).to_be_focused()
    expect(page.get_by_text("General settings", exact=True)).to_be_visible()
    page.evaluate("window.setPanelLanguage('nl')")
    expect(language).to_contain_text("English")
    language.click()
    page.get_by_role("option", name="Suomi", exact=True).click()
    expect(page.get_by_role("combobox", name="Kieli", exact=True)).to_contain_text(
        "Suomi"
    )
    page.get_by_role("button", name="Lukitse holvi").click()
    expect(page.get_by_label("Holvin tunnuslause")).to_be_visible()
    page.get_by_label("Holvin tunnuslause").fill("synthetic language test")
    page.get_by_role("button", name="Avaa holvin lukitus").click()
    page.get_by_role("button", name="Integraation asetukset", exact=True).click()
    page.get_by_role("combobox", name="Kieli", exact=True).click()
    page.get_by_role("option", name="Home Assistantin oletuskieli").click()
    expect(page.get_by_role("combobox", name="Language", exact=True)).to_contain_text(
        "Home Assistant default"
    )
    page.evaluate("window.setPanelLanguage('fi-FI')")
    expect(page.get_by_role("combobox", name="Kieli", exact=True)).to_contain_text(
        "Home Assistantin oletuskieli"
    )
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    assert not unexpected


def test_language_setting_failure_restores_preference_and_reports_error(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&failLanguage")
    page.get_by_label("Vault passphrase").fill("synthetic language test")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Integration settings", exact=True).click()
    page.get_by_role("combobox", name="Language", exact=True).click()
    page.get_by_role("option", name="Suomi", exact=True).click()
    expect(page.get_by_role("combobox", name="Language", exact=True)).to_contain_text(
        "Home Assistant default"
    )
    expect(page.locator("[data-language-error]")).to_have_text(
        "Language could not be saved."
    )
    expect(page.locator("[data-language-error]")).to_be_visible()
    assert not unexpected


def test_language_setting_updates_cached_settings_sections(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked")
    page.get_by_label("Vault passphrase").fill("synthetic language test")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Integration settings", exact=True).click()
    open_settings_section(page, "Map settings")
    expect(page.get_by_text("Heatmap colors", exact=True)).to_be_visible()
    open_settings_section(page, "Activity details")
    expect(page.get_by_label("Top speed display limit (km/h)")).to_be_visible()
    open_settings_section(page, "General settings")
    page.get_by_role("combobox", name="Language", exact=True).click()
    page.get_by_role("option", name="Suomi", exact=True).click()
    open_settings_section(page, "Kartan asetukset")
    expect(page.get_by_text("Lämpökartan värit", exact=True)).to_be_visible()
    open_settings_section(page, "Aktiviteetin tiedot")
    expect(page.get_by_label("Huippunopeuden näyttöraja (km/h)")).to_be_visible()
    assert not unexpected


@pytest.mark.parametrize(
    ("system_language", "expected"),
    [
        ("fi-FI", "fi"),
        ("sv-SE", "sv"),
        ("en-GB", "en"),
        ("et-EE", "en"),
        ("no", "en"),
        ("nb-NO", "en"),
        ("da-DK", "en"),
        ("de-DE", "en"),
        ("fr-FR", "en"),
        ("es-ES", "en"),
        ("pl-PL", "en"),
        ("el-GR", "en"),
        ("it-IT", "en"),
        ("nl", "en"),
    ],
)
def test_system_language_selects_supported_catalog(chromium, system_language, expected):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&systemLanguage={system_language}")
    resource = json.loads((PANEL.parent / "locales" / f"{expected}.json").read_text())
    expect(
        page.get_by_label(resource["panel"]["passphrase"], exact=True)
    ).to_be_visible()
    assert not unexpected


def test_removed_saved_language_falls_back_to_explicit_english(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&panelLanguage=de&systemLanguage=fi-FI")
    page.get_by_label("Vault passphrase").fill("synthetic language test")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Integration settings", exact=True).click()
    picker = page.get_by_role("combobox", name="Language", exact=True)
    expect(picker).to_contain_text("English")
    page.evaluate("window.setPanelLanguage('sv-SE')")
    expect(picker).to_contain_text("English")
    assert not unexpected


def test_language_picker_supports_keyboard_and_displays_flags(chromium):
    page = chromium.new_page(viewport={"width": 320, "height": 800})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked")
    page.get_by_label("Vault passphrase").fill("synthetic language test")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Integration settings", exact=True).click()
    picker = page.get_by_role("combobox", name="Language", exact=True)
    picker.focus()
    picker.press("ArrowDown")
    expect(picker).to_have_attribute("aria-expanded", "true")
    options = page.get_by_role("listbox").get_by_role("option")
    expect(options).to_have_count(4)
    assert page.locator(".language-options svg.language-flag").count() == 3
    page.keyboard.press("End")
    expect(options.last).to_be_focused()
    page.keyboard.press("Escape")
    expect(picker).to_be_focused()
    expect(picker).to_have_attribute("aria-expanded", "false")
    picker.click()
    page.locator(".drawer-header").click(position={"x": 5, "y": 5})
    expect(picker).to_have_attribute("aria-expanded", "false")
    picker.press("ArrowDown")
    page.get_by_role("option", name="Suomi", exact=True).focus()
    page.keyboard.press("Enter")
    expect(page.get_by_role("combobox", name="Kieli", exact=True)).to_be_focused()
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    assert not unexpected


@pytest.mark.parametrize(
    ("code", "label"),
    [
        ("en", "English"),
        ("fi", "Suomi"),
        ("sv", "Svenska"),
    ],
)
def test_language_picker_saves_requested_language(chromium, code, label):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked")
    page.get_by_label("Vault passphrase").fill("synthetic language test")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Integration settings", exact=True).click()
    page.get_by_role("combobox", name="Language", exact=True).click()
    page.get_by_role("option", name=label, exact=True).click()
    resource = json.loads((PANEL.parent / "locales" / f"{code}.json").read_text())
    picker = page.get_by_role(
        "combobox", name=resource["panel"]["language"], exact=True
    )
    expect(picker).to_contain_text(label)
    expect(picker.locator("svg.language-flag")).to_have_count(1)
    page.evaluate("window.setPanelLanguage('fi')")
    expect(picker).to_contain_text(label)
    assert not unexpected


def test_panel_upgrades_properties_set_before_language_resources_load(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    html = HARNESS.read_text().replace(
        '<script type="module">',
        """<script>
          const panel = document.querySelector("trackatlas-panel");
          panel.hass = {language: "en", fetchWithAuth: () =>
            Promise.resolve(Response.json({state: "locked", transport: "secure"}))};
          panel.narrow = true;
        </script>
        <script type="module">""",
        1,
    )
    served = []

    def serve_early_properties(route):
        served.append(True)
        route.fulfill(body=html, content_type="text/html")

    page.route(
        re.compile(r"^https://trackatlas\.test/\?locked$"), serve_early_properties
    )
    page.goto(f"{ORIGIN}/?locked")
    expect(page.get_by_label("Vault passphrase")).to_be_visible()
    assert page.evaluate(
        """() => {
          const panel = document.querySelector("trackatlas-panel");
          return !Object.hasOwn(panel, "hass") && !Object.hasOwn(panel, "narrow");
        }"""
    )
    assert served and not unexpected


@pytest.mark.parametrize("body,status", [("unavailable", 503), ("not JSON", 200)])
def test_panel_reports_failure_to_load_language_resources(chromium, body, status):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.route(
        "**/locales/fi.json",
        lambda route: route.fulfill(status=status, body=body),
    )
    page.goto(ORIGIN)
    expect(page.get_by_role("alert")).to_contain_text(
        "Could not load TrackAtlas language resources."
    )
    assert any(
        "Could not load TrackAtlas language resources" in error for error in errors
    )
    assert not unexpected


def serve_panel(page, tile_requests=None):
    """Serve packaged assets and optionally intercept tiles with a local image."""
    unexpected = []

    def handle(route):
        url = urlsplit(route.request.url)
        files = {
            "/": HARNESS,
            "/panel.js": PANEL,
            "/poster.js": PANEL.with_name("poster.js"),
            "/speed-gradient.js": SPEED_GRADIENT,
            "/activity-map.js": PANEL.with_name("activity-map.js"),
            "/route-colors.js": PANEL.with_name("route-colors.js"),
            "/panel-layout.js": PANEL.with_name("panel-layout.js"),
            **{
                f"/local-map/{name}": PANEL.parent / "local-map" / name
                for name in (
                    "preview.mjs",
                    "maplibre-gl.css",
                    "style.mjs",
                    "barriers.mjs",
                    "digiroad-style.mjs",
                    "terrain-style.mjs",
                    "package-inventory.mjs",
                )
            },
            **{
                f"/locales/{code}.json": PANEL.parent / "locales" / f"{code}.json"
                for code in ("en", "fi", "sv")
            },
            "/ajolasipossu.svg": PANEL.with_name("ajolasipossu.svg"),
            "/trackatlas-icon.png": PANEL.parents[1] / "brand" / "icon.png",
        }
        asset_prefix = "/trackatlas-assets/test-version"
        if url.netloc == "trackatlas.test" and url.path == "/":
            route.fulfill(path=HARNESS)
        elif (
            url.netloc == "trackatlas.test"
            and url.path.startswith(asset_prefix + "/")
            and url.path.removeprefix(asset_prefix) in files
        ):
            route.fulfill(path=files[url.path.removeprefix(asset_prefix)])
        elif (
            url.netloc == "trackatlas.test"
            and url.path
            in (
                asset_prefix + "/local-map/maplibre-gl.js",
                asset_prefix + "/local-map/pmtiles.js",
            )
            and "plannerBase" in urlsplit(page.url).query
        ):
            route.fulfill(
                body="/* Renderer test double is supplied by the harness. */",
                content_type="application/javascript",
            )
        elif tile_requests is not None and url.netloc == "tile.openstreetmap.org":
            tile_requests.append(route.request)
            route.fulfill(
                path=files["/trackatlas-icon.png"],
                headers={"Access-Control-Allow-Origin": "*"},
            )
        else:
            unexpected.append(route.request.url)
            route.abort()

    page.route("**/*", handle)
    return unexpected


def open_activity(page, filename):
    row = page.locator(f'button[aria-label="View activity {filename}"]')
    row.wait_for(state="attached")
    for disclosure in row.locator("xpath=ancestor::details").all():
        if disclosure.get_attribute("open") is None:
            disclosure.locator(":scope > summary").click()
    row.click()


def open_import(page):
    page.get_by_role("button", name="Import GPX/TCX/FIT/ZIP", exact=True).click()


def open_classifications(page):
    page.get_by_role("button", name="Manage categories, equipment, and tags").click()


def open_settings_section(page, title):
    heading = page.locator(".settings-section > summary").get_by_text(title, exact=True)
    heading.wait_for(state="visible")
    if not heading.evaluate("title => title.closest('details').open"):
        heading.click()


def unlock_and_open_activities(page):
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Activity list", exact=True).click()


@pytest.mark.parametrize("width", [320, 1440])
def test_season_highlights_controls_and_sorting(chromium, width):
    page = chromium.new_page(viewport={"width": width, "height": 900})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked")
    page.get_by_label("Vault passphrase").fill("synthetic report test")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Reports", exact=True).click()
    drawer = page.locator(".workspace")
    drawer.get_by_role("button", name="Season highlights").click()
    expect(drawer.get_by_role("heading", name="Season highlights")).to_be_visible()
    assert drawer.locator(".report-controls select:visible").evaluate_all(
        "selects => selects.map(select => select.name)"
    ) == ["report-year", "report-metric"]
    year = drawer.get_by_role("combobox", name="Year")
    assert year.locator("option").all_text_contents() == ["2025", "2023"]
    rows = drawer.locator(".report-table-scroll tbody tr")
    expect(rows).to_have_count(2)
    expect(rows.first).to_contain_text("Synthetic bike")
    expect(rows.last).to_contain_text("0.5 km")
    metric = drawer.get_by_role("combobox", name="Type")
    metric.select_option("speed")
    expect(rows.first).to_contain_text("Synthetic boots")
    expect(rows.first).to_contain_text("30")
    assert page.evaluate("window.reportRequests.at(-1).metric") == "speed"
    metric.select_option("duration")
    expect(rows.first).to_contain_text("Synthetic boots")
    expect(rows.first).to_contain_text("00:00:45")
    metric.select_option("elevation")
    expect(rows.first).to_contain_text("Synthetic boots")
    expect(rows.last).to_contain_text("Unknown")
    year.select_option("2023")
    assert page.evaluate("window.reportRequests.at(-1).period") == "2023"
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    assert not unexpected


@pytest.mark.parametrize("width", [320, 1440])
def test_highlight_opens_map_detail_above_report(chromium, width):
    page = chromium.new_page(viewport={"width": width, "height": 900})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&farTrack&elevation&speedProfile")
    page.get_by_label("Vault passphrase").fill("synthetic report test")
    page.get_by_role("button", name="Unlock vault").click()
    expect(page.locator(".map-summary dd").first).to_have_text("2")
    page.get_by_role("button", name="Reports", exact=True).click()
    report = page.locator(".workspace")
    report.get_by_role("button", name="Season highlights").click()
    link = report.get_by_role("button", name="previously-imported.gpx")
    expect(link).to_be_visible()
    link.click()
    detail = page.locator(".map-track-detail")
    expect(detail).to_be_visible()
    heading = detail.get_by_role("heading", name="previously-imported.gpx")
    expect(heading).to_be_visible()
    expect(detail.locator("[data-speed=average]")).to_have_text("57.2 km/h")
    speed_chart = detail.get_by_role("slider", name="Speed", exact=True)
    expect(speed_chart).to_have_attribute("viewBox", "0 0 640 220")
    expect(speed_chart.locator(".profile-average")).to_have_count(1)
    expect(report).to_be_visible()
    report_box, detail_box = report.bounding_box(), detail.bounding_box()
    assert report_box and detail_box
    if width == 320:
        assert report_box["x"] < detail_box["x"] + detail_box["width"]
        assert page.evaluate("""() => {
          const root = document.querySelector("trackatlas-panel").shadowRoot;
          const detail = root.querySelector(".map-track-detail");
          const box = detail.getBoundingClientRect();
          return detail.contains(root.elementFromPoint(box.left + 20, box.top + 20));
        }""")
    else:
        assert report_box["x"] + report_box["width"] <= detail_box["x"]
    detail.get_by_role("button", name="Close activity details").click()
    expect(detail).to_be_hidden()
    expect(link).to_be_focused()
    expect(report).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    assert not unexpected


def test_highlight_respects_filters_without_reloading_map(chromium):
    page = chromium.new_page(viewport={"width": 800, "height": 800})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&farTrack")
    page.get_by_label("Vault passphrase").fill("synthetic report test")
    page.get_by_role("button", name="Unlock vault").click()
    expect(page.locator(".map-summary dd").first).to_have_text("2")
    page.get_by_role("button", name="Filter by rating").click()
    page.get_by_role("slider", name="Lowest rating").press("End")
    expect(page.locator(".map-summary dd").first).to_have_text("1")
    page.get_by_role("button", name="Filter by rating").click()
    assert page.evaluate("window.lastMapActivityIds") == ["other"]
    page.get_by_role("button", name="Reports", exact=True).click()
    report = page.locator(".workspace")
    report.get_by_role("button", name="Season highlights").click()
    map_requests = page.evaluate("window.mapRequests")
    canvas_before = page.locator("canvas").evaluate("canvas => canvas.toDataURL()")
    report.get_by_role("button", name="previously-imported.gpx").click()
    detail = page.locator(".map-track-detail")
    heading = detail.get_by_role("heading", name="previously-imported.gpx")
    expect(heading).to_be_visible()
    expect(detail.locator("[data-speed=average]")).to_have_text("57.2 km/h")
    assert page.evaluate("window.lastMapActivityIds") == ["other"]
    assert page.evaluate("window.mapRequests") == map_requests
    canvas_after = page.locator("canvas").evaluate("canvas => canvas.toDataURL()")
    assert canvas_after == canvas_before
    assert not unexpected


def test_highlight_selects_visible_route_without_reloading_map(chromium):
    page = chromium.new_page(viewport={"width": 1200, "height": 800})
    unexpected = serve_panel(page)
    page.add_init_script("""
      window.mapStrokes = [];
      const context = CanvasRenderingContext2D.prototype;
      const {clearRect, stroke} = context;
      const mapCanvas = () => document.querySelector("trackatlas-panel")
        ?.shadowRoot?.querySelector("canvas");
      context.clearRect = function (...args) {
        if (this.canvas === mapCanvas()) window.mapStrokes = [];
        return clearRect.apply(this, args);
      };
      context.stroke = function (...args) {
        if (this.canvas === mapCanvas()) window.mapStrokes.push(this.strokeStyle);
        return stroke.apply(this, args);
      };
    """)
    page.goto(f"{ORIGIN}/?locked&bulk&farTrack")
    page.get_by_label("Vault passphrase").fill("synthetic report test")
    page.get_by_role("button", name="Unlock vault").click()
    expect(page.locator(".map-summary dd").first).to_have_text("2")
    page.wait_for_function("window.mapStrokes.includes('#2563eb')")
    page.get_by_role("button", name="Reports", exact=True).click()
    page.get_by_role("button", name="Season highlights").click()
    requests = page.evaluate("window.mapRequests")
    page.get_by_role("button", name="previously-imported.gpx").click()
    expect(page.locator(".map-track-detail")).to_be_visible()
    page.wait_for_function("window.mapStrokes.includes('#1b8a2a')")
    assert page.evaluate("window.mapRequests") == requests
    assert not unexpected


def test_edit_report_activity_outside_map_filter_refreshes_both_views(chromium):
    page = chromium.new_page(viewport={"width": 1440, "height": 800})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&farTrack")
    page.get_by_label("Vault passphrase").fill("synthetic report test")
    page.get_by_role("button", name="Unlock vault").click()
    expect(page.locator(".map-summary dd").first).to_have_text("2")
    page.get_by_role("button", name="Filter by rating").click()
    page.get_by_role("slider", name="Lowest rating").press("End")
    expect(page.locator(".map-summary dd").first).to_have_text("1")
    page.get_by_role("button", name="Filter by rating").click()
    page.get_by_role("button", name="Reports", exact=True).click()
    report = page.locator(".workspace")
    report.get_by_role("button", name="Season highlights").click()
    report.get_by_role("button", name="previously-imported.gpx").click()
    detail = page.locator(".map-track-detail")
    expect(detail).to_be_visible()
    detail.get_by_role("button", name="Edit activity").click()
    editor = detail.get_by_role("group", name="Edit activity")
    editor.get_by_label("Activity name").fill("Updated synthetic activity")
    requests = page.evaluate("window.mapRequests")
    editor.get_by_role("button", name="Save activity").click()
    heading = detail.get_by_role("heading", name="Updated synthetic activity")
    link = report.get_by_role("button", name="Updated synthetic activity")
    expect(heading).to_be_visible()
    expect(link).to_be_visible()
    assert page.evaluate("window.lastMapActivityIds") == ["other"]
    assert page.evaluate("window.mapRequests") == requests
    assert not unexpected


def test_report_track_response_is_discarded_after_lock(chromium):
    page = chromium.new_page(viewport={"width": 1200, "height": 800})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&delayReportTrack")
    page.get_by_label("Vault passphrase").fill("synthetic report test")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Reports", exact=True).click()
    page.get_by_role("button", name="Season highlights").click()
    page.get_by_role("button", name="previously-imported.gpx").click()
    page.wait_for_function("typeof window.finishReportTrack === 'function'")
    page.get_by_role("button", name="Lock vault").evaluate("button => button.click()")
    page.evaluate("window.finishReportTrack()")
    expect(page.locator(".map-track-detail")).to_be_hidden()
    expect(page.locator(".report-content")).to_be_empty()
    assert not unexpected


def test_report_track_response_is_discarded_after_switching_report(chromium):
    page = chromium.new_page(viewport={"width": 1200, "height": 800})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&delayReportTrack")
    page.get_by_label("Vault passphrase").fill("synthetic report test")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Reports", exact=True).click()
    page.get_by_role("button", name="Season highlights").click()
    page.get_by_role("button", name="previously-imported.gpx").click()
    page.wait_for_function("typeof window.finishReportTrack === 'function'")
    page.get_by_role("button", name="Equipment usage").click()
    page.evaluate("window.finishReportTrack()")
    expect(page.locator(".map-track-detail")).to_be_hidden()
    assert not unexpected


@pytest.mark.parametrize("width", [320, 1440])
def test_map_activity_opens_single_activity_poster(chromium, width):
    page = chromium.new_page(viewport={"width": 800, "height": 800})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&farTrack")
    page.get_by_label("Vault passphrase").fill("synthetic poster test")
    page.get_by_role("button", name="Unlock vault").click()
    expect(page.locator(".map-summary dd").first).to_have_text("2")
    page.mouse.move(400, 400)
    page.mouse.wheel(0, 300)
    page.mouse.wheel(0, 300)
    page.wait_for_function("""() => {
      const root = document.querySelector("trackatlas-panel").shadowRoot;
      const canvas = root.querySelector("canvas");
      const scale = canvas.width / canvas.clientWidth;
      return canvas.getContext("2d")
        .getImageData(603 * scale, 400 * scale, 1, 1).data[3] > 0;
    }""")
    page.mouse.click(603, 400)
    detail = page.locator(".map-track-detail")
    expect(detail).to_be_visible()
    page.set_viewport_size({"width": width, "height": 800})
    button = detail.get_by_role("button", name="Create poster")
    button.click()
    dialog = page.locator("dialog.poster-dialog")
    expect(dialog).to_be_visible()
    expect(dialog.get_by_label("Title")).to_have_value("previously-imported.gpx")
    expect(dialog.get_by_role("button", name="Create poster")).to_be_enabled()
    assert page.evaluate("window.posterRequests") == ["seeded"]
    dialog.get_by_label("Title").fill("Synthetic poster")
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    expect(detail).to_be_visible()
    expect(button).to_be_focused()
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    assert not unexpected


def assert_activity_subheading_styles(detail):
    expect(detail.get_by_role("heading", name="Recorded measurements")).to_have_count(0)
    captions = detail.locator(
        "figure figcaption, .speed-gradient-title, .detail-data dt"
    )
    assert captions.count() >= 5
    properties = ("fontFamily", "fontSize", "fontWeight", "color")
    read_styles = (
        "(element, properties) => properties.map(key => getComputedStyle(element)[key])"
    )
    laps_styles = detail.locator(".tcx-laps caption").evaluate(read_styles, properties)
    assert laps_styles[2] == "600"
    assert all(
        caption.evaluate(read_styles, properties) == laps_styles
        for caption in captions.all()
    )


@pytest.mark.parametrize(
    ("width", "file_format"), [(320, "GPX"), (700, "GPX"), (1440, "TCX")]
)
def test_map_activity_downloads_original_after_plaintext_confirmation(
    chromium, width, file_format
):
    page = chromium.new_page(viewport={"width": 800, "height": 800})
    unexpected = serve_panel(page)
    chart_fixture = "&tcxDownload" if file_format == "TCX" else "&speedProfile"
    page.goto(
        f"{ORIGIN}/?locked&bulk&farTrack&elevation&detailMovingTime{chart_fixture}"
    )
    page.get_by_label("Vault passphrase").fill("synthetic original download")
    page.get_by_role("button", name="Unlock vault").click()
    expect(page.locator(".map-summary dd").first).to_have_text("2")
    page.mouse.move(400, 400)
    page.mouse.wheel(0, 300)
    page.mouse.wheel(0, 300)
    page.wait_for_function("""() => {
      const canvas = document.querySelector("trackatlas-panel").shadowRoot
        .querySelector("canvas");
      const scale = canvas.width / canvas.clientWidth;
      return canvas.getContext("2d")
        .getImageData(603 * scale, 400 * scale, 1, 1).data[3] > 0;
    }""")
    page.mouse.click(603, 400)
    detail = page.locator(".map-track-detail")
    expect(detail).to_be_visible()
    page.set_viewport_size({"width": width, "height": 800})
    expect(detail.locator(".elevation-profile .elevation-line").first).to_have_css(
        "stroke", "rgb(109, 76, 65)"
    )
    expect(detail.locator(".elevation-profile .elevation-area").first).to_have_css(
        "fill", "rgb(194, 163, 153)"
    )
    elevation_tiles = detail.locator('[data-metric-series="elevation"]')
    expect(elevation_tiles).to_have_count(2)
    for tile in elevation_tiles.all():
        expect(tile).to_have_css(
            "background-image", re.compile(r"rgb\(194, 163, 153\)")
        )
    if file_format == "TCX":
        assert detail.bounding_box()["width"] == pytest.approx(840, abs=1)
        expect(detail.locator("[data-speed=top]")).to_have_text("72 km/h")
        expect(detail.get_by_text("Top speed", exact=True)).to_have_count(1)
        columns = detail.locator('[data-metric-row="overview"]').evaluate(
            "grid => getComputedStyle(grid).gridTemplateColumns.split(' ').length"
        )
        assert columns == 6
        expect(detail.locator('[data-metric-row="overview"] dt')).to_have_text(
            [
                "Distance",
                "Elapsed duration",
                "Moving time",
                "Active calories",
                "Total calories",
                "Average temperature",
            ]
        )
        expect(detail.locator('[data-metric-row="performance"] dt')).to_have_text(
            [
                "Elevation gain",
                "Elevation loss",
                "Moving average speed",
                "Top speed",
                "Average heart rate",
                "Max heart rate",
            ]
        )
        expect(detail.locator('[data-metric-row="effort"] dt')).to_have_text(
            ["Average cadence", "Max cadence", "Average power", "Max power"]
        )
        expect(detail.locator("svg[data-compact-profile]")).to_have_count(5)
        expect(detail.locator("svg[data-compact-profile] text")).to_have_count(0)
        expect(detail.locator(".compact-profile-label").first).to_have_css(
            "font-size", "11px"
        )
        assert detail.locator(".elevation-profile svg").bounding_box()["height"] <= 92
        assert_activity_subheading_styles(detail)
        expect(detail.get_by_role("slider", name="Heart rate")).to_be_visible()
        expect(detail.get_by_role("slider", name="Cadence")).to_be_visible()
        cadence = detail.locator('[data-sensor="cadence"]')
        expect(cadence.locator(".elevation-line").first).to_have_css(
            "stroke", "rgb(243, 156, 18)"
        )
        expect(cadence.locator(".elevation-area").first).to_have_css(
            "fill", "rgb(250, 215, 160)"
        )
        expect(detail.get_by_role("slider", name="Power")).to_be_visible()
        power = detail.locator('[data-sensor="power"]')
        expect(power.locator(".elevation-line").first).to_have_css(
            "stroke", "rgb(17, 96, 69)"
        )
        expect(power.locator(".elevation-area").first).to_have_css(
            "fill", "rgb(49, 212, 146)"
        )
        expect(detail.get_by_role("slider", name="Temperature")).to_be_visible()
        for series in ("heartRate", "cadence", "power", "temperature"):
            chart = detail.locator(f'[data-sensor="{series}"]')
            tile = detail.locator(f'[data-metric-series="{series}"]').first
            read_style = "(el, key) => getComputedStyle(el).getPropertyValue(key)"
            assert chart.evaluate(read_style, "--profile-fill") == tile.evaluate(
                read_style, "--profile-fill"
            )
            expect(tile).to_have_css("background-image", re.compile("linear-gradient"))
        strokes = detail.locator(".tcx-sensor .elevation-line").evaluate_all(
            "lines => [...new Set(lines.map(line => getComputedStyle(line).stroke))]"
        )
        assert len(strokes) == 4
        expect(detail.locator("[data-tcx-metric] dd")).to_have_text(
            [
                "238 kcal",
                "275 kcal",
                "14.5°C",
                "139 /min",
                "158 /min",
                "82 /min",
                "96 /min",
                "181 W",
                "285 W",
            ]
        )
        marker = page.locator(".map-profile-marker")

        # Read geometry and dispatch the pointer event on the same live SVG.
        # Responsive chart rendering can replace the element between calls.
        def move_sensor_pointer(profile, fraction):
            expect(profile).to_be_visible()
            profile.evaluate(
                """(node, fraction) => {
                    const bounds = node.getBoundingClientRect();
                    if (!node.isConnected || bounds.width <= 0 || bounds.height <= 0) {
                        throw new Error("Sensor profile is not rendered");
                    }
                    const x = bounds.x + bounds.width * (54 + 574 * fraction) / 640;
                    node.dispatchEvent(new PointerEvent("pointermove", {
                        bubbles: true, clientX: x, pointerType: "mouse"
                    }));
                }""",
                fraction,
            )

        for label in ("Heart rate", "Cadence", "Power", "Temperature"):
            profile = detail.get_by_role("slider", name=label)
            expect(profile.locator(".elevation-area").first).to_be_visible()
            expect(profile.locator(".elevation-grid")).to_have_count(5)
            for fraction in (0.25, 0.75):
                move_sensor_pointer(profile, fraction)
                expect(marker).to_be_visible()
                expect(detail.locator(".profile-cursor:not([hidden])")).to_have_count(5)
                position = marker.evaluate("marker => marker.offsetLeft")
                if fraction == 0.25:
                    first = position
                else:
                    assert first != position
            if label == "Heart rate":
                move_sensor_pointer(profile, 0.375)
                expect(marker).to_be_hidden()
                expect(detail.locator(".profile-cursor:not([hidden])")).to_have_count(0)
            if label == "Cadence":
                move_sensor_pointer(profile, 0.375)
                expect(detail.locator(".profile-cursor:not([hidden])")).to_have_count(4)
                expect(
                    detail.locator('[data-sensor="heartRate"] .profile-cursor')
                ).to_be_hidden()
            profile.dispatch_event("pointerleave", {"pointerType": "mouse"})
            expect(marker).to_be_hidden()
            expect(detail.locator(".profile-cursor:not([hidden])")).to_have_count(0)

        expect(
            detail.get_by_role("table", name="Laps").get_by_role("row")
        ).to_have_count(3)
    else:
        overview = detail.locator('[data-metric-row="overview"]')
        performance = detail.locator('[data-metric-row="performance"]')
        expect(overview.locator("dt")).to_have_text(
            ["Distance", "Elapsed duration", "Moving time"]
        )
        expect(performance.locator("dt")).to_have_text(
            ["Elevation gain", "Elevation loss", "Moving average speed", "Top speed"]
        )
        columns = overview.evaluate(
            "grid => getComputedStyle(grid).gridTemplateColumns.split(' ').length"
        )
        assert columns == (2 if width == 320 else 4)
        speed_tiles = performance.locator('[data-metric-series="speed"]')
        expect(speed_tiles).to_have_count(2)
        expect(speed_tiles.first).to_have_css(
            "background-image", re.compile(r"rgb\(121, 184, 226\)")
        )
        expect(speed_tiles.last).to_have_css(
            "background-image", re.compile(r"rgb\(121, 184, 226\)")
        )
        expect(detail.locator(".speed-profile .elevation-area").first).to_have_css(
            "fill", "rgb(121, 184, 226)"
        )
        expect(detail.locator('[data-metric-row="effort"]')).to_be_hidden()
        expect(detail.locator(".elevation-profile svg")).to_have_attribute(
            "viewBox", "0 0 640 220"
        )
        expect(
            detail.get_by_role("heading", name="Recorded measurements")
        ).to_have_count(0)
    metadata = detail.locator(".speed-gradient-legend + .detail-data")
    left_column = metadata.locator("dl").first
    expected_left_fields = ["Equipment", "Tags"]
    if file_format == "TCX":
        expected_left_fields.insert(0, "Recording device")
    expect(left_column.locator("dt")).to_have_text(expected_left_fields)
    if file_format == "TCX":
        expect(
            detail.locator("[data-tcx-details]:not([hidden]) + .speed-gradient-legend")
        ).to_be_visible()
    download_button = detail.get_by_role("button", name=f"Download {file_format}")
    prompts = []

    def dismiss(dialog):
        prompts.append(dialog.message)
        dialog.dismiss()

    page.once("dialog", dismiss)
    download_button.click()
    assert prompts == [
        "Download the original GPX/TCX/FIT as a plaintext file "
        "outside your encrypted vault?"
    ]
    assert page.evaluate("window.exportRequests") == []
    page.once("dialog", lambda dialog: dialog.accept())
    with page.expect_download() as downloading:
        download_button.click()
    extension = "TCX" if file_format == "TCX" else "gpx"
    assert downloading.value.suggested_filename == f"previously-imported.{extension}"
    assert downloading.value.path().read_bytes() == b"seeded"
    assert page.evaluate("window.exportRequests") == ["seeded"]
    detail.get_by_role("button", name="Edit activity").click()
    expect(detail.get_by_role("group", name="Edit activity")).to_be_visible()
    expect(download_button).to_be_hidden()
    page.get_by_role("button", name="Lock vault").evaluate("button => button.click()")
    expect(detail).to_be_hidden()
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    assert not unexpected


def test_report_activity_downloads_selected_original_outside_map_filter(chromium):
    page = chromium.new_page(viewport={"width": 1440, "height": 800})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&farTrack")
    page.get_by_label("Vault passphrase").fill("synthetic report download")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Filter by rating").click()
    page.get_by_role("slider", name="Lowest rating").press("End")
    expect(page.locator(".map-summary dd").first).to_have_text("1")
    page.get_by_role("button", name="Filter by rating").click()
    page.get_by_role("button", name="Reports", exact=True).click()
    page.get_by_role("button", name="Season highlights").click()
    page.get_by_role("button", name="previously-imported.gpx").click()
    detail = page.locator(".map-track-detail")
    expect(detail).to_be_visible()
    page.once("dialog", lambda dialog: dialog.accept())
    with page.expect_download() as downloading:
        detail.get_by_role("button", name="Download GPX").click()
    assert downloading.value.suggested_filename == "previously-imported.gpx"
    assert downloading.value.path().read_bytes() == b"seeded"
    assert page.evaluate("window.exportRequests") == ["seeded"]
    assert page.evaluate("window.lastMapActivityIds") == ["other"]
    assert not unexpected


def test_map_activity_download_failure_is_visible(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&failExport")
    page.get_by_label("Vault passphrase").fill("synthetic report download failure")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Reports", exact=True).click()
    page.get_by_role("button", name="Season highlights").click()
    page.get_by_role("button", name="previously-imported.gpx").click()
    detail = page.locator(".map-track-detail")
    page.once("dialog", lambda dialog: dialog.accept())
    detail.get_by_role("button", name="Download GPX").click()
    expect(
        detail.get_by_text("Could not download the original GPX/TCX/FIT.")
    ).to_be_visible()
    assert not unexpected


@pytest.mark.parametrize("width", [320, 1440])
@pytest.mark.parametrize("view", ["list", "map"])
@pytest.mark.parametrize("field", ["Activity name", "Notes"])
def test_activity_editor_focus_outline_is_not_clipped(chromium, width, view, field):
    page = chromium.new_page(viewport={"width": width, "height": 800})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk")
    page.get_by_label("Vault passphrase").fill("synthetic editor focus")
    page.get_by_role("button", name="Unlock vault").click()
    if view == "list":
        page.get_by_role("button", name="Activity list", exact=True).click()
        open_activity(page, "previously-imported.gpx")
        detail = page.locator(".activity-detail")
    else:
        page.get_by_role("button", name="Reports", exact=True).click()
        page.get_by_role("button", name="Season highlights").click()
        page.get_by_role("button", name="previously-imported.gpx").click()
        detail = page.locator(".map-track-detail")
    detail.get_by_role("button", name="Edit activity").click()
    control = detail.get_by_role("group", name="Edit activity").get_by_label(field)
    control.focus()
    page.keyboard.press("Tab")
    page.keyboard.press("Shift+Tab")
    expect(control).to_be_focused()
    bounds = control.evaluate("""input => {
      const box = input.getBoundingClientRect();
      const style = getComputedStyle(input);
      const extension = parseFloat(style.outlineWidth) +
        parseFloat(style.outlineOffset);
      const clipping = [];
      for (let ancestor = input.parentElement; ancestor;
           ancestor = ancestor.parentElement) {
        if (getComputedStyle(ancestor).overflowX !== "visible") {
          const rect = ancestor.getBoundingClientRect();
          const left = rect.left + ancestor.clientLeft;
          clipping.push([left, left + ancestor.clientWidth]);
        }
      }
      return {left: box.left - extension, right: box.right + extension, clipping,
        outline: style.outlineStyle, width: style.outlineWidth};
    }""")
    assert bounds["outline"] != "none"
    assert bounds["width"] == "2px"
    for left, right in bounds["clipping"]:
        assert bounds["left"] >= left - 0.1
        assert bounds["right"] <= right + 0.1
    assert not unexpected


def test_filtered_report_activity_opens_poster_and_locks_safely(chromium):
    page = chromium.new_page(viewport={"width": 1440, "height": 800})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&farTrack")
    page.get_by_label("Vault passphrase").fill("synthetic poster test")
    page.get_by_role("button", name="Unlock vault").click()
    expect(page.locator(".map-summary dd").first).to_have_text("2")
    page.get_by_role("button", name="Filter by rating").click()
    page.get_by_role("slider", name="Lowest rating").press("End")
    expect(page.locator(".map-summary dd").first).to_have_text("1")
    page.get_by_role("button", name="Filter by rating").click()
    page.get_by_role("button", name="Reports", exact=True).click()
    report = page.locator(".workspace")
    report.get_by_role("button", name="Season highlights").click()
    report.get_by_role("button", name="previously-imported.gpx").click()
    detail = page.locator(".map-track-detail")
    detail.get_by_role("button", name="Create poster").click()
    dialog = page.locator("dialog.poster-dialog")
    expect(dialog.get_by_label("Title")).to_have_value("previously-imported.gpx")
    expect(dialog.get_by_role("button", name="Create poster")).to_be_enabled()
    assert page.evaluate("window.posterRequests") == ["seeded"]
    assert page.evaluate("window.lastMapActivityIds") == ["other"]
    dialog.get_by_role("button", name="Close", exact=True).click()
    expect(report).to_be_visible()
    expect(detail).to_be_visible()
    detail.get_by_role("button", name="Create poster").click()
    expect(dialog).to_be_visible()
    page.get_by_role("button", name="Lock vault").evaluate("button => button.click()")
    expect(dialog).to_have_count(0)
    expect(detail).to_be_hidden()
    assert not unexpected


@pytest.mark.parametrize("width", [320, 768, 1440])
def test_reports_load_on_open_filter_period_and_sort(chromium, width):
    page = chromium.new_page(viewport={"width": width, "height": 900})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked")
    page.get_by_label("Vault passphrase").fill("synthetic report test")
    page.get_by_role("button", name="Unlock vault").click()
    launcher = page.get_by_role("button", name="Reports", exact=True)
    expect(launcher).to_be_visible()
    assert page.evaluate("window.reportRequests.length") == 0
    launcher.click()
    drawer = page.locator(".workspace")
    expect(drawer.get_by_role("heading", name="Equipment usage")).to_be_visible()
    category = drawer.get_by_role("combobox", name="Category", exact=True)
    tag = drawer.get_by_role("combobox", name="Tag", exact=True)
    year = drawer.get_by_role("combobox", name="Year", exact=True)
    month = drawer.get_by_role("combobox", name="Month", exact=True)
    expect(year).to_have_value("2025")
    assert drawer.locator(".report-controls select:visible").evaluate_all(
        "selects => selects.map(select => select.name)"
    ) == ["report-year", "report-month", "report-category", "report-tag"]
    expect(drawer.locator(".report-controls-divider")).to_be_visible()
    for select in (category, tag, year, month):
        expect(select).to_have_css(
            "background-position-x", "calc(100% - 16px), calc(100% - 12px)"
        )
    page.emulate_media(forced_colors="active")
    expect(category).to_have_css("appearance", "auto")
    page.emulate_media(forced_colors="none")
    expect(category).to_have_value("")
    expect(month).to_have_value("")
    assert year.locator("option").all_text_contents() == ["All", "2025", "2023"]
    assert month.locator("option").all_text_contents() == [
        "All",
        "November",
        "February",
    ]
    assert page.evaluate("window.reportRequests[0]") == {
        "mode": "year",
        "kind": "equipment",
        "category": None,
        "tag": None,
        "equipment": None,
        "period": None,
    }

    year.select_option("all")
    expect(month).to_have_value("")
    expect(month).to_be_disabled()
    assert month.locator("option").all_text_contents() == ["All"]
    assert page.evaluate("window.reportRequests.at(-1).period") == "all"
    year.select_option("2023")
    expect(month).to_be_enabled()
    expect(month).to_have_value("")
    assert month.locator("option").all_text_contents() == ["All", "February"]
    year.select_option("2025")
    expect(month.locator("option")).to_have_count(3)
    month.select_option("02")
    expect(month).to_have_value("02")
    assert page.evaluate("window.reportRequests.at(-1).period") == "2025-02"
    month.select_option("")
    expect(month).to_have_value("")
    assert page.evaluate("window.reportRequests.at(-1).period") == "2025"
    assert page.evaluate("window.reportRequests.at(-1).mode") == "year"
    expect(page.locator(".report-table-scroll tbody tr")).to_have_count(2)
    drawer.get_by_role("button", name="Equipment", exact=True).click()
    expect(page.locator(".report-table-scroll tbody tr").first).to_contain_text(
        "Synthetic bike"
    )
    drawer.get_by_role("button", name="Equipment ↑").click()
    expect(page.locator(".report-table-scroll tbody tr").first).to_contain_text(
        "Synthetic boots"
    )
    category.select_option("cycling")
    expect(year).to_have_value("2023")
    expect(month).to_have_value("")
    assert year.locator("option").all_text_contents() == ["All", "2023"]
    tag.select_option("gravel")
    expect(year).to_have_value("2023")
    drawer.get_by_role("button", name="Tag usage", exact=True).click()
    expect(drawer.get_by_role("heading", name="Tag usage")).to_be_visible()
    equipment_filter = drawer.get_by_role("combobox", name="Equipment", exact=True)
    expect(equipment_filter).to_have_value("")
    expect(tag).to_be_hidden()
    expect(page.locator(".report-table-scroll tbody")).to_contain_text(
        "Synthetic gravel"
    )
    assert page.evaluate("window.reportRequests.at(-1).tag") is None
    assert page.evaluate("window.reportRequests.at(-1).kind") == "tag"
    equipment_filter.select_option("bike")
    expect(year).to_have_value("2023")
    assert page.evaluate("window.reportRequests.at(-1).equipment") == "bike"
    assert page.evaluate("window.reportRequests.at(-1).category") == "cycling"
    drawer.get_by_role("button", name="Equipment usage", exact=True).click()
    expect(tag).to_have_value("gravel")
    expect(equipment_filter).to_be_hidden()
    expect(page.locator(".report-table-scroll tbody tr")).to_have_count(2)
    assert page.evaluate("window.reportRequests.at(-1).equipment") is None
    assert page.evaluate("window.reportRequests.at(-1).tag") == "gravel"
    drawer.get_by_role("button", name="Tag usage", exact=True).click()
    expect(equipment_filter).to_have_value("bike")
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    drawer.get_by_role("button", name="Close panel", exact=True).click()
    assert page.locator(".report-content").inner_text() == ""
    assert not unexpected


@pytest.mark.parametrize("width", [320, 390, 1920, 2560])
def test_report_launcher_spacing_matches_toolbar_gap(chromium, width):
    page = chromium.new_page(viewport={"width": width, "height": 900})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked")
    page.get_by_label("Vault passphrase").fill("synthetic report test")
    page.get_by_role("button", name="Unlock vault").click()
    launcher = page.get_by_role("button", name="Reports", exact=True)
    expect(launcher).to_be_visible()
    spacing = page.evaluate(
        """() => {
          const root = document.querySelector("trackatlas-panel").shadowRoot;
          const shortcuts = root.querySelector(".map-shortcuts");
          const brand = shortcuts.querySelector(".brand-card").getBoundingClientRect();
          const button = shortcuts.querySelector('[data-map="reports"]');
          const report = button.getBoundingClientRect();
          return {
            actual: report.top - brand.bottom,
            expected: parseFloat(getComputedStyle(shortcuts).columnGap),
          };
        }"""
    )
    assert spacing["actual"] == pytest.approx(spacing["expected"], abs=0.5)
    launcher.click()
    expect(page.get_by_role("heading", name="Reports")).to_be_visible()
    assert not unexpected


@pytest.mark.parametrize("width", [320, 1440])
def test_reports_default_to_distance_sort_when_opened(chromium, width):
    page = chromium.new_page(viewport={"width": width, "height": 900})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked")
    page.get_by_label("Vault passphrase").fill("synthetic report test")
    page.get_by_role("button", name="Unlock vault").click()
    launcher = page.get_by_role("button", name="Reports", exact=True)
    launcher.click()
    drawer = page.locator(".workspace")
    rows = drawer.locator(".report-table-scroll tbody tr")
    distance_header = drawer.locator('th:has(button[data-report-sort="distance_m"])')
    expect(distance_header).to_have_attribute("aria-sort", "descending")
    expect(rows.first).to_contain_text("Synthetic bike")
    expect(drawer.locator(".report-content")).not_to_contain_text(
        "Each equipment item receives"
    )

    drawer.get_by_role("button", name="Moving time", exact=True).click()
    expect(rows.first).to_contain_text("Synthetic boots")
    drawer.get_by_role("button", name="Close panel", exact=True).click()
    launcher.click()
    expect(distance_header).to_have_attribute("aria-sort", "descending")
    expect(rows.first).to_contain_text("Synthetic bike")
    drawer.get_by_role("button", name="Tag usage", exact=True).click()
    expect(distance_header).to_have_attribute("aria-sort", "descending")
    expect(rows.first).to_contain_text("Synthetic gravel")
    expect(drawer.locator(".report-content")).not_to_contain_text("Each tag receives")
    assert not unexpected


def test_reports_discard_late_results_after_lock(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&delayReport")
    page.get_by_label("Vault passphrase").fill("synthetic report test")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Reports", exact=True).click()
    expect(page.locator(".report-status")).to_have_text("Loading report…")
    page.locator(".map-lock").click()
    expect(page.locator(".vault-card")).to_have_attribute("data-locked", "")
    page.wait_for_timeout(1100)
    assert page.locator(".report-content").inner_text() == ""
    assert not unexpected


def test_report_error_can_be_retried(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&failReportOnce")
    page.get_by_label("Vault passphrase").fill("synthetic report test")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Reports", exact=True).click()
    expect(page.locator(".report-status")).to_have_text("Could not load the report.")
    page.get_by_role("button", name="Retry", exact=True).click()
    expect(page.locator(".report-table-scroll tbody tr")).to_have_count(2)
    assert page.evaluate("window.reportRequests.length") == 2
    assert not unexpected


def test_report_controls_are_localized_in_finnish(chromium):
    page = chromium.new_page(viewport={"width": 320, "height": 900}, has_touch=True)
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&language=fi-FI")
    page.get_by_label("Holvin tunnuslause").fill("synthetic report test")
    page.get_by_role("button", name="Avaa holvin lukitus").click()
    page.get_by_role("button", name="Raportit", exact=True).click()
    expect(page.get_by_role("heading", name="Varusteiden käyttö")).to_be_visible()
    expect(page.get_by_role("combobox", name="Kategoria")).to_have_value("")
    expect(page.get_by_role("combobox", name="Tunniste")).to_have_value("")
    expect(page.get_by_role("combobox", name="Vuosi")).to_have_value("2025")
    expect(page.get_by_role("combobox", name="Kuukausi")).to_have_value("")
    page.get_by_role("button", name="Tunnisteiden käyttö", exact=True).click()
    expect(page.get_by_role("heading", name="Tunnisteiden käyttö")).to_be_visible()
    expect(page.get_by_role("combobox", name="Varusteet")).to_have_value("")
    expect(page.locator('select[name="report-tag"]')).to_be_hidden()
    assert not unexpected


@pytest.mark.parametrize(
    "categories,tags,equipment", [(0, 0, 0), (1, 1, 1), (1, 2, 2), (2, 1, 0)]
)
def test_report_hides_only_empty_classification_filters(
    chromium, categories, tags, equipment
):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(
        f"{ORIGIN}/?locked&reportCategories={categories}"
        f"&reportTags={tags}&reportEquipment={equipment}"
    )
    page.get_by_label("Vault passphrase").fill("synthetic report test")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Reports", exact=True).click()
    expect(page.locator(".report-table-scroll tbody tr")).to_have_count(2)
    category = page.locator('select[name="report-category"]')
    tag = page.locator('select[name="report-tag"]')
    if categories == 0:
        expect(category).to_be_hidden()
    else:
        expect(category).to_be_visible()
    if tags == 0:
        expect(tag).to_be_hidden()
    else:
        expect(tag).to_be_visible()
    assert page.evaluate("window.reportRequests[0].category") is None
    assert page.evaluate("window.reportRequests[0].tag") is None
    if categories == 1:
        category.select_option("cycling")
        expect(page.locator('select[name="report-year"]')).to_have_value("2023")
        assert page.evaluate("window.reportRequests.at(-1).category") == "cycling"
    if tags == 1:
        tag.select_option("gravel")
        expect(page.locator('select[name="report-year"]')).to_have_value("2023")
        assert page.evaluate("window.reportRequests.at(-1).tag") == "gravel"
    page.get_by_role("button", name="Tag usage", exact=True).click()
    expect(page.get_by_role("heading", name="Tag usage")).to_be_visible()
    expect(tag).to_be_hidden()
    equipment_filter = page.locator('select[name="report-equipment"]')
    if equipment == 0:
        expect(equipment_filter).to_be_hidden()
    else:
        expect(equipment_filter).to_be_visible()
        expect(equipment_filter).to_have_value("")
    if categories == 0 and equipment == 0:
        expect(page.locator(".report-controls-divider")).to_be_hidden()
    if equipment == 1:
        equipment_filter.select_option("bike")
        expect(page.locator('select[name="report-year"]')).to_have_value("2023")
        assert page.evaluate("window.reportRequests.at(-1).equipment") == "bike"
        assert page.evaluate("window.reportRequests.at(-1).tag") is None
    assert not unexpected


@pytest.mark.parametrize(
    ("width", "size"), [(320, 1000), (390, 1000), (1024, 1000), (1440, 4000)]
)
def test_poster_preview_download_and_cleanup(chromium, width, size):
    from PIL import Image

    page = chromium.new_page(viewport={"width": width, "height": 844})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk")
    page.get_by_label("Vault passphrase").fill("synthetic poster test")
    unlock_and_open_activities(page)
    page.get_by_role("checkbox", name="Select activity previously-imported.gpx").check()
    list_icon = (
        page.get_by_role("button", name="Create poster")
        .locator("svg")
        .evaluate("icon => icon.outerHTML")
    )
    page.get_by_role("button", name="Create poster").click()
    dialog = page.locator("dialog.poster-dialog")
    expect(dialog).to_be_visible()
    expect(dialog).to_have_css("background-color", "rgb(255, 255, 255)")
    expect(dialog.locator(".poster-inclusions h3")).to_have_text("Include on poster")
    assert dialog.locator(".poster-fields").evaluate(
        "element => getComputedStyle(element).gridTemplateColumns.split(' ').length"
    ) == (2 if width > 600 else 1)
    settings_box = dialog.locator(".poster-settings").bounding_box()
    inclusions_box = dialog.locator(".poster-inclusions").bounding_box()
    if width > 600:
        assert inclusions_box["x"] > settings_box["x"]
    else:
        assert inclusions_box["y"] > settings_box["y"]
    if width == 1440:
        fields_width = dialog.locator(".poster-fields").bounding_box()["width"]
        assert fields_width == pytest.approx(620, abs=1)
    fields_box = dialog.locator(".poster-fields").bounding_box()
    preview_box = dialog.locator(".poster-preview").bounding_box()
    if width > 1100:
        assert preview_box["x"] >= fields_box["x"] + fields_box["width"]
    else:
        assert preview_box["y"] >= fields_box["y"] + fields_box["height"]
    poster_button = dialog.get_by_role("button", name="Create poster")
    expect(poster_button).to_be_enabled()
    assert poster_button.locator("svg[aria-hidden='true']").count() == 1
    assert poster_button.locator("svg").evaluate("icon => icon.outerHTML") == list_icon
    assert dialog.locator(".poster-footer-close").count() == 0
    assert (
        dialog.locator(".poster-settings > h3").evaluate(
            "heading => getComputedStyle(heading).marginBottom"
        )
        == "8px"
    )
    header_close = dialog.locator(".poster-header-close")
    expect(header_close).to_have_attribute("aria-label", "Close")
    assert header_close.bounding_box()["x"] > dialog.locator("h2").bounding_box()["x"]
    assert dialog.locator(".poster-preview h3").count() == 0
    assert dialog.evaluate(
        """element => ({
          scrollTop: element.scrollTop,
          focusedId: element.getRootNode().activeElement?.id,
        })"""
    ) == {"scrollTop": 0, "focusedId": "poster-heading"}
    normal_button_color = poster_button.evaluate(
        """button => getComputedStyle(button).backgroundColor.match(/[\\d.]+/g)
          .slice(0, 3).map(Number).reduce((sum, channel) => sum + channel, 0)"""
    )
    poster_button.hover()
    hover_button_color = poster_button.evaluate(
        """button => getComputedStyle(button).backgroundColor.match(/[\\d.]+/g)
          .slice(0, 3).map(Number).reduce((sum, channel) => sum + channel, 0)"""
    )
    assert hover_button_color < normal_button_color
    dialog.evaluate("element => { element.scrollTop = 0; }")
    preview = dialog.get_by_label("Poster preview")
    if width >= 1440:
        dialog.get_by_label("Landscape").check()
        assert preview.bounding_box()["width"] > 480
    assert dialog.evaluate("element => element.scrollWidth <= element.clientWidth")
    assert dialog.get_by_role("switch").count() == 10
    expect(dialog.get_by_role("switch", name="Add pauses")).to_have_count(0)
    assert dialog.get_by_role("checkbox").count() == 0
    orientation_shapes = dialog.locator(".poster-orientation label").evaluate_all(
        """labels => labels.map(label => {
          const box = label.getBoundingClientRect();
          const shape = getComputedStyle(label.querySelector("span"), "::before");
          const select = label.closest(".poster-dialog").querySelector("select");
          return {
            compact: Math.abs(box.height - 48) < 1 && box.width > box.height,
            ratio: shape.aspectRatio,
            arrow: getComputedStyle(select),
          };
        })"""
    )
    assert all(item["compact"] for item in orientation_shapes)
    assert [item["ratio"] for item in orientation_shapes] == ["3 / 4", "4 / 3"]
    select_style = orientation_shapes[0]["arrow"]
    assert select_style["appearance"] == "none"
    assert float(select_style["paddingRight"].removesuffix("px")) >= 32
    assert "13px" in select_style["backgroundPosition"]
    assert dialog.get_by_label("Resolution").locator("option").evaluate_all(
        "options => options.map(option => option.value)"
    ) == ["1000", "2000", "4000", "8000"]
    positions = dialog.locator("label.check").evaluate_all(
        """labels => {
          const visible = labels.filter(label => label.getClientRects().length);
          return visible.map(label => {
            const input = label.querySelector("input").getBoundingClientRect();
            const text = label.querySelector("span").getBoundingClientRect();
            return {
              input: input.left, text: text.left, height: label.offsetHeight,
              inclusion: Boolean(label.closest(".poster-inclusions")),
            };
          });
        }"""
    )
    assert all(
        item["input"] < item["text"]
        and item["height"] >= (36 if item["inclusion"] else 44)
        for item in positions
    )
    statistics = [
        dialog.get_by_role("switch", name=name, exact=True).locator("..").bounding_box()
        for name in (
            "Distance",
            "Total duration",
            "Elevation gain",
            "Average speed",
            "Top speed",
        )
    ]
    assert all(box["height"] == 36 for box in statistics)
    assert all(
        second["y"] == pytest.approx(first["y"] + first["height"])
        for first, second in zip(statistics, statistics[1:], strict=False)
    )
    icons_box = (
        dialog.get_by_role("switch", name="Add icons").locator("..").bounding_box()
    )
    assert icons_box["y"] - (statistics[-1]["y"] + statistics[-1]["height"]) >= 12
    inclusion_order = dialog.locator(".poster-inclusions").evaluate(
        """container => Array.from(container.children)
          .filter(element => element.matches('label.check, hr'))
          .map(element => element.tagName === 'HR' ? 'separator'
            : element.querySelector('span').textContent)"""
    )
    assert inclusion_order == [
        "Dates",
        "Equipment",
        "separator",
        "Distance",
        "Total duration",
        "Elevation gain",
        "Average speed",
        "Top speed",
        "Add icons",
        "Driving direction",
    ]
    expect(dialog.locator(".poster-inclusions hr")).to_have_count(1)
    date_range = dialog.get_by_role("switch", name="Dates")
    expect(date_range).to_be_checked()
    for name in (
        "Equipment",
        "Distance",
        "Total duration",
        "Elevation gain",
        "Average speed",
        "Top speed",
        "Driving direction",
        "Add icons",
    ):
        expect(dialog.get_by_role("switch", name=name, exact=True)).not_to_be_checked()
    expect(dialog.get_by_role("switch", name="Add icons")).to_be_disabled()
    date_range.focus()
    page.keyboard.press("Space")
    expect(date_range).not_to_be_checked()
    route_width = dialog.get_by_label("Route line width")
    expect(route_width).to_have_attribute("type", "range")
    expect(route_width).to_have_attribute("min", "1")
    expect(route_width).to_have_attribute("max", "10")
    expect(route_width).to_have_attribute("step", "1")
    expect(route_width).to_have_value("3")
    dialog.get_by_label("Landscape").check()
    dialog.get_by_label("Aspect ratio").select_option("2")
    dialog.get_by_label("Resolution").select_option(str(size))
    expect(dialog.get_by_role("button", name="Create poster")).to_be_enabled()
    with page.expect_download() as downloaded:
        dialog.get_by_role("button", name="Create poster").click()
    with Image.open(downloaded.value.path()) as image:
        assert image.size == (size, size // 2)
    header_close.click()
    expect(dialog).to_have_count(0)
    assert not unexpected


@pytest.mark.parametrize(
    ("no_speed", "route_color"), [(False, (0, 0, 255)), (True, (27, 138, 42))]
)
def test_poster_customization_and_speed_gradient_export(
    chromium, no_speed, route_color
):
    from PIL import Image

    page = chromium.new_page(viewport={"width": 1200, "height": 800})
    unexpected = serve_panel(page)
    page.goto(
        f"{ORIGIN}/?locked&bulk&posterRounding" + ("&posterNoSpeed" if no_speed else "")
    )
    page.get_by_label("Vault passphrase").fill("synthetic poster test")
    unlock_and_open_activities(page)
    page.get_by_role("checkbox", name="Select activity previously-imported.gpx").check()
    page.get_by_role("button", name="Create poster").click()
    dialog = page.locator("dialog.poster-dialog")
    expect(dialog.get_by_label("Title")).to_have_value("previously-imported.gpx")
    direction = dialog.get_by_role("switch", name="Driving direction")
    expect(direction).to_be_visible()
    assert not direction.evaluate(
        "input => input.parentElement.classList.contains('poster-indented')"
    )
    arrow_position = dialog.get_by_label("Arrow 1 position (%)")
    expect(arrow_position).to_be_hidden()
    assert arrow_position.evaluate(
        "input => input.closest('.poster-position-fields')"
        ".classList.contains('poster-indented')"
    )
    download = dialog.get_by_role("button", name="Create poster")
    expect(download).to_be_enabled()
    font_color = dialog.get_by_label("Font color")
    route_color_input = dialog.get_by_label("Route color")
    color_lock = dialog.locator(".poster-color-lock").first
    expect(color_lock).to_have_attribute("aria-label", "Unlock colors")
    expect(font_color).to_have_attribute("type", "color")
    expect(route_color_input).to_have_attribute("type", "color")
    expect(color_lock).to_have_attribute("aria-pressed", "true")
    expect(route_color_input).to_be_disabled()
    expect(route_color_input).to_have_css("cursor", "not-allowed")
    assert (
        route_color_input.evaluate(
            "input => getComputedStyle(input.parentElement).opacity"
        )
        == "1"
    )
    assert dialog.locator(".poster-color-control").count() == 3
    font_color.evaluate(
        """input => {
          input.value = "#123456";
          input.dispatchEvent(new Event("input", {bubbles: true}));
        }"""
    )
    expect(route_color_input).to_have_value("#123456")
    color_lock.click()
    expect(color_lock).to_have_attribute("aria-label", "Lock colors")
    expect(color_lock).to_have_attribute("aria-pressed", "false")
    expect(route_color_input).to_be_enabled()
    route_color_input.evaluate(
        """input => {
          input.value = "#aa00aa";
          input.dispatchEvent(new Event("input", {bubbles: true}));
        }"""
    )
    assert (
        font_color.evaluate(
            "input => getComputedStyle(input.parentElement).backgroundColor"
        )
        == "rgb(18, 52, 86)"
    )
    assert (
        route_color_input.evaluate(
            "input => getComputedStyle(input.parentElement).backgroundColor"
        )
        == "rgb(170, 0, 170)"
    )
    frame_toggle = dialog.get_by_role("switch", name="Add frame")
    frame_shadow_label = dialog.locator("label.check").filter(has_text="Shadow")
    frame_shadow = frame_shadow_label.locator("input")
    frame_color = dialog.get_by_label("Frame color", exact=True)
    frame_lock = dialog.get_by_role("button", name="Unlock frame color")
    frame_width = dialog.get_by_label("Frame width")
    frame_lighten = dialog.get_by_label("Frame lightening")
    expect(frame_toggle).not_to_be_checked()
    expect(frame_shadow_label).to_be_hidden()
    expect(frame_color).to_be_hidden()
    expect(frame_width).to_be_hidden()
    expect(frame_lighten).to_be_hidden()
    expect(frame_shadow).to_be_disabled()
    expect(frame_color).to_be_disabled()
    expect(frame_width).to_be_disabled()
    expect(frame_lighten).to_be_disabled()
    frame_toggle.check()
    expect(frame_shadow_label).to_be_visible()
    expect(frame_shadow).to_be_enabled()
    expect(frame_color).to_be_visible()
    expect(frame_width).to_be_visible()
    expect(frame_lighten).to_be_visible()
    expect(frame_lighten).to_have_attribute("min", "10")
    expect(frame_lighten).to_have_attribute("max", "50")
    expect(frame_lighten).to_have_attribute("step", "5")
    expect(frame_lighten).to_have_value("10")
    expect(frame_lighten).to_be_disabled()
    assert frame_lighten.bounding_box()["y"] > frame_color.bounding_box()["y"]
    expect(frame_color).to_be_disabled()
    expect(frame_color).to_have_value("#123456")
    expect(frame_color).to_have_css("cursor", "not-allowed")
    expect(frame_lock).to_have_attribute("aria-pressed", "true")
    assert (
        frame_color.evaluate("input => getComputedStyle(input.parentElement).opacity")
        == "1"
    )
    frame_lock.click()
    frame_lock = dialog.get_by_role("button", name="Lock frame color")
    expect(frame_color).to_be_enabled()
    frame_color.fill("#aa6633")
    font_color.fill("#345678")
    expect(frame_color).to_have_value("#aa6633")
    frame_lock.click()
    frame_lock = dialog.get_by_role("button", name="Unlock frame color")
    expect(frame_color).to_have_value("#345678")
    expect(frame_color).to_be_disabled()
    expect(route_color_input).to_have_value("#aa00aa")
    expect(frame_width).to_be_enabled()
    dialog.get_by_label("Resolution").select_option("1000")
    expect(download).to_be_enabled()
    assert dialog.locator(".poster-map-overlay").evaluate(
        """canvas => {
          const pixels = canvas.getContext("2d").getImageData(
            0, 0, canvas.width, canvas.height
          ).data;
          return pixels.some((value, index) => index % 4 === 0 &&
            value === 52 && pixels[index + 1] === 86 &&
            pixels[index + 2] === 120 && pixels[index + 3] > 0);
        }"""
    )
    with page.expect_download() as downloaded:
        download.click()
    with Image.open(downloaded.value.path()) as image:
        colors = image.convert("RGB").getcolors(image.width * image.height)
        assert (52, 86, 120) in dict((color, count) for count, color in colors)
    frame_toggle.uncheck()
    expect(frame_shadow_label).to_be_hidden()
    expect(frame_shadow).to_be_disabled()
    expect(frame_color).to_be_hidden()
    expect(frame_width).to_be_hidden()
    expect(frame_color).to_be_disabled()
    expect(frame_width).to_be_disabled()
    frame_toggle.check()
    expect(frame_color).to_be_disabled()
    frame_lock.click()
    expect(frame_color).to_be_enabled()
    expect(frame_width).to_have_attribute("type", "range")
    expect(frame_width).to_have_attribute("min", "10")
    expect(frame_width).to_have_attribute("max", "80")
    expect(frame_width).to_have_attribute("step", "10")
    expect(frame_width).to_have_value("30")
    margin = dialog.get_by_label("Poster margin")
    expect(margin).to_have_attribute("min", "10")
    expect(margin).to_have_attribute("max", "200")
    expect(margin).to_have_attribute("step", "10")
    expect(margin).to_have_value("50")
    frame_color.evaluate(
        """input => {
          input.value = "#12ab34";
          input.dispatchEvent(new Event("input", {bubbles: true}));
        }"""
    )
    frame_shadow.check()
    expect(frame_lighten).to_be_enabled()
    frame_width.evaluate(
        """input => {
          input.value = "50";
          input.dispatchEvent(new Event("input", {bubbles: true}));
        }"""
    )
    route_width = dialog.get_by_label("Route line width")
    expect(route_width).to_have_attribute("type", "range")
    expect(route_width).to_have_attribute("min", "1")
    expect(route_width).to_have_attribute("max", "10")
    expect(route_width).to_have_attribute("step", "1")
    route_width.evaluate(
        """input => {
          input.value = "1";
          input.dispatchEvent(new Event("input", {bubbles: true}));
        }"""
    )
    expect(download).to_be_enabled()
    route_width.evaluate(
        """input => {
          input.value = "8";
          input.dispatchEvent(new Event("input", {bubbles: true}));
        }"""
    )
    expect(download).to_be_enabled()
    frame_overlay = dialog.locator(".poster-map-overlay")
    expect(frame_overlay).to_have_css("z-index", "1000")
    assert frame_overlay.evaluate(
        """canvas => {
          const pixels = canvas.getContext("2d").getImageData(
            0, 0, canvas.width, canvas.height
          ).data;
          let base = false;
          let lit = false;
          for (let index = 0; index < pixels.length; index += 4) {
            base ||= pixels[index] === 18 && pixels[index + 1] === 171
              && pixels[index + 2] === 52 && pixels[index + 3] > 0;
            lit ||= pixels[index] === 42 && pixels[index + 1] === 179
              && pixels[index + 2] === 72 && pixels[index + 3] > 0;
          }
          return base && lit;
        }"""
    )
    frame_lighten.fill("50")
    expect(download).to_be_enabled()
    assert frame_overlay.evaluate(
        """canvas => {
          const pixels = canvas.getContext("2d").getImageData(
            0, 0, canvas.width, canvas.height
          ).data;
          return pixels.some((value, index) => index % 4 === 0 &&
            value === 137 && pixels[index + 1] === 213 &&
            pixels[index + 2] === 154 && pixels[index + 3] > 0);
        }"""
    )
    preview = dialog.get_by_label("Poster preview")
    before_top_speed = preview.evaluate("canvas => canvas.toDataURL()")
    dialog.get_by_label("Top speed", exact=True).check()
    dialog.get_by_label("Resolution").select_option("1000")
    expect(download).to_be_enabled()
    assert preview.evaluate("canvas => canvas.toDataURL()") != before_top_speed
    with page.expect_download() as downloaded:
        download.click()
    with Image.open(downloaded.value.path()) as image:
        colors = image.convert("RGB").getcolors(image.width * image.height)
    color_counts = {color: count for count, color in colors}
    assert color_counts[(170, 0, 170)] > 100
    assert color_counts[(52, 86, 120)] > 100
    assert color_counts[(18, 171, 52)] > 100
    assert color_counts[(137, 213, 154)] > 100
    frame_shadow.uncheck()
    expect(frame_lighten).to_be_disabled()
    expect(frame_lighten).to_have_value("50")

    color_lock.click()
    expect(color_lock).to_have_attribute("aria-pressed", "true")
    expect(route_color_input).to_be_disabled()
    expect(route_color_input).to_have_value("#345678")
    dialog.get_by_label("Route style").select_option("speed")
    expect(dialog.get_by_label("Route color")).to_be_disabled()
    expect(download).to_be_enabled()
    with page.expect_download() as downloaded:
        download.click()
    with Image.open(downloaded.value.path()) as image:
        colors = image.convert("RGB").getcolors(image.width * image.height)
    assert dict((color, count) for count, color in colors)[route_color] > 100
    assert not unexpected


def test_poster_numeric_icons_share_one_switch(chromium):
    from PIL import Image, ImageChops

    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&posterRounding")
    page.get_by_label("Vault passphrase").fill("synthetic poster icon test")
    unlock_and_open_activities(page)
    page.get_by_role("checkbox", name="Select activity previously-imported.gpx").check()
    page.get_by_role("button", name="Create poster").click()
    dialog = page.locator("dialog.poster-dialog")
    expect(dialog.get_by_label("Title")).to_have_value("previously-imported.gpx")
    download = dialog.get_by_role("button", name="Create poster")
    expect(download).to_be_enabled()
    icon_switch = dialog.get_by_role("switch", name="Add icons", exact=True)
    expect(icon_switch).to_have_count(1)
    expect(icon_switch).not_to_be_checked()
    for name in (
        "Distance",
        "Total duration",
        "Elevation gain",
        "Average speed",
        "Top speed",
    ):
        dialog.get_by_label(name, exact=True).check()
    icon_switch.check()
    expect(icon_switch).to_have_css("background-color", "rgb(27, 138, 42)")
    assert (
        icon_switch.evaluate(
            """input => input.parentElement.previousElementSibling
          .querySelector('span').textContent"""
        )
        == "Top speed"
    )
    assert (
        icon_switch.evaluate(
            "input => getComputedStyle(input.parentElement).paddingLeft"
        )
        == "0px"
    )
    dialog.get_by_label("Resolution").select_option("1000")
    expect(download).to_be_enabled()
    page.evaluate(
        """() => {
          window.posterSpeedText = [];
          const original = CanvasRenderingContext2D.prototype.fillText;
          CanvasRenderingContext2D.prototype.fillText = function(text, ...args) {
            if (text.endsWith("km/h")) window.posterSpeedText.push(text);
            return original.call(this, text, ...args);
          };
        }"""
    )
    images = []
    for checked in (True, False):
        icon_switch.set_checked(checked)
        expect(download).to_be_enabled()
        with page.expect_download() as downloaded:
            download.click()
        with Image.open(downloaded.value.path()) as image:
            images.append(image.convert("RGB").copy())
    assert ImageChops.difference(*images).getbbox()
    assert {"57.2 km/h", "100.1 km/h"} <= set(page.evaluate("window.posterSpeedText"))
    for name in (
        "Distance",
        "Total duration",
        "Elevation gain",
        "Average speed",
        "Top speed",
    ):
        dialog.get_by_label(name, exact=True).uncheck()
    expect(icon_switch).to_be_disabled()
    dialog.get_by_label("Total duration", exact=True).check()
    expect(icon_switch).to_be_enabled()
    dialog.get_by_label("Total duration", exact=True).uncheck()
    dialog.get_by_label("Average speed", exact=True).check()
    expect(icon_switch).to_be_enabled()
    expect(icon_switch).not_to_be_checked()
    assert not unexpected


@pytest.mark.parametrize(
    ("width", "height"), [(320, 568), (768, 1024), (844, 390), (1440, 900)]
)
def test_saved_poster_styles_can_be_reused_overwritten_and_deleted(
    chromium, width, height
):
    page = chromium.new_page(viewport={"width": width, "height": height})
    unexpected = serve_panel(page, tile_requests=[])
    page.goto(f"{ORIGIN}/?locked&bulk")
    page.get_by_label("Vault passphrase").fill("synthetic poster style test")
    unlock_and_open_activities(page)
    if width == 320:
        controls = page.locator(".map-library-controls")
        assert controls.evaluate(
            """element => {
                const buttons = [...element.querySelectorAll("button")];
                const tops = buttons.map(button => button.getBoundingClientRect().top);
                return Math.max(...tops) - Math.min(...tops) < 2 &&
                    element.scrollWidth <= element.clientWidth;
            }"""
        )
    selection = page.get_by_role(
        "checkbox", name="Select activity previously-imported.gpx"
    )
    selection.scroll_into_view_if_needed()
    selection.check()
    page.get_by_role("button", name="Create poster").click()
    dialog = page.locator("dialog.poster-dialog")
    save = dialog.get_by_role("button", name="Save style", exact=True).first
    selector = dialog.get_by_label("Saved styles")
    expect(save).to_be_enabled()
    assert dialog.locator(".poster-actions").evaluate(
        "element => element.scrollWidth <= element.clientWidth"
    )
    assert selector.input_value() == ""
    dialog.get_by_label("Title").fill("Private title")
    dialog.get_by_label("Poster margin").fill("80")
    dialog.get_by_role("switch", name="Total duration").check()
    dialog.get_by_role("switch", name="Add frame").check()
    dialog.get_by_role("switch", name="Shadow").check()
    dialog.get_by_label("Frame lightening").fill("35")
    save.click()
    modal = dialog.locator(".poster-style-modal")
    modal.get_by_label("Style name").fill("Synthetic style")
    modal.get_by_role("button", name="Save style").click()
    expect(modal).not_to_be_visible()
    assert selector.input_value() == "Synthetic style"
    dialog.get_by_label("Poster margin").fill("120")
    save.click()
    modal.get_by_role("button", name="Save style").click()
    expect(modal.get_by_role("status")).to_contain_text("already exists")
    modal.get_by_role("button", name="Confirm").click()
    expect(modal).not_to_be_visible()
    selector.select_option("")
    assert dialog.get_by_label("Poster margin").input_value() == "50"
    expect(dialog.get_by_role("switch", name="Total duration")).not_to_be_checked()
    selector.select_option("Synthetic style")
    assert dialog.get_by_label("Poster margin").input_value() == "120"
    expect(dialog.get_by_label("Frame lightening")).to_have_value("35")
    expect(dialog.get_by_role("switch", name="Total duration")).to_be_checked()
    assert dialog.get_by_label("Title").input_value() == "Private title"
    save.click()
    modal.get_by_label("Style name").fill("Another style")
    modal.get_by_role("button", name="Save style").click()
    expect(modal).not_to_be_visible()
    dialog.get_by_role("button", name="Delete style").click()
    modal.get_by_role("button", name="Cancel").click()
    assert selector.input_value() == "Another style"
    dialog.get_by_role("button", name="Delete style").click()
    modal.get_by_role("button", name="Confirm").click()
    expect(modal).not_to_be_visible()
    assert selector.input_value() == ""
    assert selector.locator("option").all_text_contents() == [
        "Default settings",
        "Synthetic style",
    ]
    dialog.get_by_role("button", name="Close", exact=True).click()
    page.get_by_role("button", name="Create poster").click()
    dialog = page.locator("dialog.poster-dialog")
    selector = dialog.get_by_label("Saved styles")
    expect(selector).to_be_enabled()
    assert selector.input_value() == ""
    selector.select_option("Synthetic style")
    assert dialog.get_by_label("Poster margin").input_value() == "120"
    expect(dialog.get_by_label("Frame lightening")).to_have_value("35")
    assert not unexpected


def test_poster_remains_usable_if_saved_styles_fail_to_load(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&styleFailed")
    page.get_by_label("Vault passphrase").fill("synthetic poster style test")
    unlock_and_open_activities(page)
    page.get_by_role("checkbox", name="Select activity previously-imported.gpx").check()
    page.get_by_role("button", name="Create poster").click()
    dialog = page.locator("dialog.poster-dialog")
    expect(dialog.locator(".poster-style-status")).to_have_text(
        "Could not manage styles."
    )
    expect(dialog.get_by_role("button", name="Save style")).to_be_disabled()
    expect(dialog.get_by_role("button", name="Create poster")).to_be_enabled()
    assert not unexpected


@pytest.mark.parametrize("width", [320, 390, 1440])
def test_poster_styles_round_trip_without_activity_specific_state(chromium, width):
    page = chromium.new_page(viewport={"width": width, "height": 844})
    unexpected = serve_panel(page, tile_requests=[])
    page.goto(f"{ORIGIN}/?locked&bulk&posterMultiDay&osmAllowed")
    page.get_by_label("Vault passphrase").fill("synthetic poster style test")
    unlock_and_open_activities(page)
    page.get_by_role("checkbox", name="Select activity previously-imported.gpx").check()
    page.get_by_role("button", name="Create poster").click()
    dialog = page.locator("dialog.poster-dialog")
    create = dialog.get_by_role("button", name="Create poster")
    style_import = dialog.get_by_role("button", name="Import styles")
    style_export = dialog.get_by_role("button", name="Export styles")
    expect(create).to_be_enabled()
    expect(style_import).to_be_enabled()
    expect(style_export).to_be_enabled()
    assert style_import.locator("svg[aria-hidden='true']").count() == 1
    assert style_export.locator("svg[aria-hidden='true']").count() == 1
    assert dialog.locator(".poster-actions").evaluate(
        "element => element.scrollWidth <= element.clientWidth"
    )
    if width == 1440:
        assert style_import.bounding_box()["x"] < style_export.bounding_box()["x"]
        assert style_export.bounding_box()["y"] == create.bounding_box()["y"]

    dialog.get_by_label("Title").fill("Private synthetic title")
    dialog.get_by_label("Midnight", exact=True).check()
    dialog.get_by_label("OSM attribution orientation").select_option("horizontal")
    dialog.get_by_label("Landscape").check()
    dialog.get_by_label("Aspect ratio").select_option("2")
    dialog.get_by_label("Resolution").select_option("1000")
    dialog.get_by_label("Poster margin").fill("80")
    dialog.get_by_role("button", name="Unlock colors").click()
    dialog.get_by_role("switch", name="Add frame").check()
    dialog.get_by_role("button", name="Unlock frame color").click()
    for label, color in (
        ("Font color", "#123456"),
        ("Route color", "#abcdef"),
        ("Frame color", "#654321"),
    ):
        dialog.get_by_label(label, exact=True).evaluate(
            """(input, value) => {
              input.value = value;
              input.dispatchEvent(new Event('input', {bubbles: true}));
            }""",
            color,
        )
    dialog.get_by_label("Route line width").fill("7")
    dialog.get_by_label("Frame width").fill("50")
    dialog.get_by_role("switch", name="Shadow").check()
    dialog.get_by_label("Frame lightening").fill("40")
    for label in (
        "Equipment",
        "Distance",
        "Total duration",
        "Elevation gain",
        "Average speed",
        "Top speed",
        "Add icons",
        "Driving direction",
        "Add pauses",
    ):
        dialog.get_by_role("switch", name=label, exact=True).check()
    dialog.get_by_label("Pause duration (hours)").fill("0.25")
    dialog.get_by_label("Arrow 1 position (%)").fill("61")
    dialog.get_by_label("Arrow distance from route").fill("30")
    dialog.get_by_label("Arrow side").select_option("left")
    expect(create).to_be_enabled()
    pan = dialog.get_by_role("group", name="Move map")
    pan.focus()
    page.keyboard.press("ArrowRight")
    expect(create).to_be_enabled()
    preview = dialog.get_by_label("Poster preview")
    before = preview.evaluate("canvas => canvas.toDataURL()")

    with page.expect_download() as downloaded:
        style_export.click()
    assert downloaded.value.suggested_filename == "trackatlas-poster-style.json"
    style = json.loads(downloaded.value.path().read_text())
    assert style["format"] == "trackatlas-poster-style"
    assert style["version"] == 1
    assert style["settings"] == {
        "mapStyle": "midnight",
        "orientation": "landscape",
        "colorsLocked": False,
        "frameColorLocked": False,
        "attributionOrientation": "horizontal",
        "aspectRatio": "2",
        "resolution": "1000",
        "margin": 80,
        "fontColor": "#123456",
        "routeColor": "#abcdef",
        "routeStyle": "solid",
        "routeWidth": 7,
        "showFrame": True,
        "frameColor": "#654321",
        "frameWidth": 50,
        "frameShadow": True,
        "frameLighten": 40,
        "dates": True,
        "equipment": True,
        "distance": True,
        "duration": True,
        "elevationGain": True,
        "averageSpeed": True,
        "topSpeed": True,
        "showIcons": True,
        "direction": True,
        "directionOffset": 30,
        "directionSide": "left",
        "showPauses": True,
        "pauseDuration": 0.25,
    }
    assert "Private synthetic title" not in json.dumps(style)
    assert "position" not in json.dumps(style).lower()
    assert "pan" not in json.dumps(style).lower()

    dialog.get_by_label("Normal", exact=True).check()
    dialog.get_by_label("Portrait").check()
    dialog.get_by_role("switch", name="Distance", exact=True).uncheck()
    dialog.get_by_role("switch", name="Total duration", exact=True).uncheck()
    dialog.get_by_role("switch", name="Add pauses").uncheck()
    imported = {
        **style,
        "settings": {
            **style["settings"],
            "title": "Ignored title",
            "mapPan": {"x": 0, "y": 0},
            "routeDirectionPositions": [0.1],
        },
    }
    with page.expect_file_chooser() as chooser:
        style_import.click()
    chooser.value.set_files(
        {
            "name": "style.json",
            "mimeType": "application/json",
            "buffer": json.dumps(imported).encode(),
        }
    )
    expect(dialog.locator(".poster-style-status")).to_contain_text("Styles imported")
    expect(create).to_be_enabled()
    expect(dialog.get_by_label("Title")).to_have_value("Private synthetic title")
    expect(dialog.get_by_label("Arrow 1 position (%)")).to_have_value("61")
    expect(dialog.get_by_role("switch", name="Total duration")).to_be_checked()
    assert preview.evaluate("canvas => canvas.toDataURL()") == before
    with page.expect_download() as downloaded:
        style_export.click()
    assert json.loads(downloaded.value.path().read_text()) == style
    assert not unexpected


def test_poster_style_import_defaults_and_rejects_invalid_files(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&posterRounding")
    page.get_by_label("Vault passphrase").fill("synthetic style import test")
    unlock_and_open_activities(page)
    page.get_by_role("checkbox", name="Select activity previously-imported.gpx").check()
    page.get_by_role("button", name="Create poster").click()
    dialog = page.locator("dialog.poster-dialog")
    expect(dialog.get_by_role("button", name="Import styles")).to_be_enabled()
    dialog.get_by_label("Midnight", exact=True).check()
    dialog.get_by_role("switch", name="Total duration").check()
    dialog.get_by_role("switch", name="Dates").uncheck()
    dialog.get_by_label("Route line width").fill("9")
    picker = dialog.locator("input[type=file]")
    style = {
        "format": "trackatlas-poster-style",
        "version": 1,
        "settings": {
            "mapStyle": "removed-style",
            "routeWidth": 99,
            "frameLighten": 55,
            "distance": True,
            "showPauses": True,
            "pauseDuration": 2.5,
            "attributionOrientation": "horizontal",
        },
    }
    picker.set_input_files(
        {
            "name": "style.json",
            "mimeType": "application/json",
            "buffer": json.dumps(style).encode(),
        }
    )
    expect(dialog.locator(".poster-style-status")).to_contain_text("Styles imported")
    expect(dialog.get_by_label("Normal", exact=True)).to_be_checked()
    expect(dialog.get_by_role("switch", name="Dates")).to_be_checked()
    expect(dialog.get_by_role("switch", name="Distance")).to_be_checked()
    expect(dialog.get_by_role("switch", name="Total duration")).not_to_be_checked()
    expect(dialog.get_by_label("Route line width")).to_have_value("3")
    expect(dialog.get_by_label("Frame lightening")).to_have_value("10")
    with page.expect_download() as downloaded:
        dialog.get_by_role("button", name="Export styles").click()
    exported_style = downloaded.value.path().read_bytes()
    settings = json.loads(exported_style)["settings"]
    assert settings["showPauses"] is True
    assert settings["pauseDuration"] == 2.5
    assert settings["attributionOrientation"] == "horizontal"

    dialog.get_by_role("switch", name="Add frame").check()
    dialog.get_by_role("switch", name="Shadow").check()
    dialog.get_by_label("Frame lightening").fill("45")
    del style["settings"]["frameLighten"]
    picker.set_input_files(
        {
            "name": "old-style.json",
            "mimeType": "application/json",
            "buffer": json.dumps(style).encode(),
        }
    )
    expect(dialog.get_by_label("Frame lightening")).to_have_value("10")

    other_page = chromium.new_page()
    other_unexpected = serve_panel(other_page, tile_requests=[])
    other_page.goto(f"{ORIGIN}/?locked&bulk&posterMultiDay&osmAllowed")
    other_page.get_by_label("Vault passphrase").fill("synthetic style import test")
    unlock_and_open_activities(other_page)
    other_page.get_by_role(
        "checkbox", name="Select activity previously-imported.gpx"
    ).check()
    other_page.get_by_role("button", name="Create poster").click()
    other_dialog = other_page.locator("dialog.poster-dialog")
    expect(other_dialog.get_by_role("button", name="Import styles")).to_be_enabled()
    other_dialog.locator("input[type=file]").set_input_files(
        {
            "name": "style.json",
            "mimeType": "application/json",
            "buffer": exported_style,
        }
    )
    expect(other_dialog.get_by_role("switch", name="Add pauses")).to_be_checked()
    expect(other_dialog.get_by_label("Pause duration (hours)")).to_have_value("2.5")
    expect(other_dialog.get_by_label("OSM attribution orientation")).to_have_value(
        "horizontal"
    )
    assert not other_unexpected

    invalid_files = (
        b"{",
        b'{"format":"trackatlas-poster-style","version":2}',
        b"x" * 65537,
    )
    for content in invalid_files:
        picker.set_input_files(
            {"name": "bad.json", "mimeType": "application/json", "buffer": content}
        )
        expect(dialog.locator(".poster-style-status")).to_contain_text(
            "Could not read the style file"
        )
        expect(dialog.get_by_role("switch", name="Distance")).to_be_checked()
    assert not unexpected


@pytest.mark.parametrize("missing", [False, True])
def test_poster_total_duration_sums_selected_activities_and_handles_missing_time(
    chromium, missing
):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    suffix = "&posterNoDuration" if missing else ""
    page.goto(f"{ORIGIN}/?locked&bulk&posterGear&posterDuration&language=fi-FI{suffix}")
    page.get_by_label("Holvin tunnuslause").fill("synthetic duration test")
    page.get_by_role("button", name="Avaa holvin lukitus").click()
    page.get_by_role("button", name="Aktiviteettiluettelo", exact=True).click()
    search = page.get_by_role("searchbox", name="Hae aktiviteetin nimellä")
    for filename in ("previously-imported.gpx", "another-synthetic.gpx"):
        search.fill(filename)
        page.get_by_role("checkbox", name=f"Valitse aktiviteetti {filename}").check()
    page.get_by_role("button", name="Luo juliste").click()
    dialog = page.locator("dialog.poster-dialog")
    download = dialog.get_by_role("button", name="Luo juliste")
    expect(download).to_be_enabled()
    page.evaluate(
        """() => {
          window.posterDurationValues = [];
          const fill = CanvasRenderingContext2D.prototype.fillText;
          CanvasRenderingContext2D.prototype.fillText = function(text, ...args) {
            if (text === "1 pv 10 t 25 min" || text === "–") {
              window.posterDurationValues.push({text, width: this.canvas.width});
            }
            return fill.call(this, text, ...args);
          };
        }"""
    )
    dialog.get_by_role("switch", name="Päivämäärät").uncheck()
    dialog.get_by_role("switch", name="Kokonaiskesto").check()
    dialog.get_by_label("Resoluutio").select_option("1000")
    expect(download).to_be_enabled()
    preview_width = dialog.get_by_label("Julisteen esikatselu").evaluate(
        "canvas => canvas.width"
    )
    with page.expect_download():
        download.click()
    expected = "–" if missing else "1 pv 10 t 25 min"
    values = page.evaluate("window.posterDurationValues")
    assert {item["width"] for item in values if item["text"] == expected} >= {
        preview_width,
        667,
    }
    assert not unexpected


def test_poster_stat_icons_align_with_text_in_preview_and_export(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&posterRounding")
    page.get_by_label("Vault passphrase").fill("synthetic poster alignment test")
    unlock_and_open_activities(page)
    page.get_by_role("checkbox", name="Select activity previously-imported.gpx").check()
    page.get_by_role("button", name="Create poster").click()
    dialog = page.locator("dialog.poster-dialog")
    download = dialog.get_by_role("button", name="Create poster")
    expect(download).to_be_enabled()
    page.evaluate(
        """() => {
          window.posterAlignment = {icons: [], text: [], otherIcons: [], otherText: []};
          const arc = CanvasRenderingContext2D.prototype.arc;
          CanvasRenderingContext2D.prototype.arc = function(
            x, y, radius, start, end, ccw
          ) {
            if (Math.abs(start - Math.PI * 0.15) < 0.0001 && ccw) {
              window.posterAlignment.icons.push({
                width: this.canvas.width, y: y + this.getTransform().f, radius
              });
            }
            if ((x === 6 && y === 6 && radius === 2) ||
                (x === 12 && y === 12 && radius === 9)) {
              const transform = this.getTransform();
              window.posterAlignment.otherIcons.push({
                width: this.canvas.width, center: transform.f + 12 * transform.d,
                size: 24 * transform.d,
              });
            }
            return arc.call(this, x, y, radius, start, end, ccw);
          };
          const moveTo = CanvasRenderingContext2D.prototype.moveTo;
          CanvasRenderingContext2D.prototype.moveTo = function(x, y) {
            if (x === 12 && y === 19) {
              const transform = this.getTransform();
              window.posterAlignment.otherIcons.push({
                width: this.canvas.width, center: transform.f + 12 * transform.d,
                size: 24 * transform.d,
              });
            }
            return moveTo.call(this, x, y);
          };
          const fillText = CanvasRenderingContext2D.prototype.fillText;
          CanvasRenderingContext2D.prototype.fillText = function(
            text, x, y, ...args
          ) {
            if (text.endsWith("km/h") || text.endsWith(" km") ||
                text.endsWith(" m") || text.endsWith(" min")) {
              const metrics = this.measureText(text);
              const target = text.endsWith("km/h") ? "text" : "otherText";
              window.posterAlignment[target].push({
                width: this.canvas.width,
                center: y + this.getTransform().f + (
                  metrics.actualBoundingBoxDescent - metrics.actualBoundingBoxAscent
                ) / 2
              });
            }
            return fillText.call(this, text, x, y, ...args);
          };
        }"""
    )
    for name in (
        "Distance",
        "Total duration",
        "Elevation gain",
        "Average speed",
        "Top speed",
    ):
        dialog.get_by_label(name, exact=True).check()
    dialog.get_by_role("switch", name="Add icons").check()
    dialog.get_by_label("Resolution").select_option("1000")
    expect(download).to_be_enabled()
    preview_width = dialog.get_by_label("Poster preview").evaluate(
        "canvas => canvas.width"
    )
    with page.expect_download():
        download.click()
    alignment = page.evaluate("window.posterAlignment")
    for canvas_width in [preview_width, 667]:
        icons = [item for item in alignment["icons"] if item["width"] == canvas_width]
        text = [item for item in alignment["text"] if item["width"] == canvas_width]
        assert len(icons) == len(text) == 2
        for index, (icon, value) in enumerate(zip(icons, text, strict=True)):
            radius = icon["radius"]
            bottom = radius * (0.32 / 0.42 if index else 0.454)
            center = icon["y"] + (bottom - radius) / 2
            assert abs(center - value["center"]) < radius * 0.45
        other_icons = [
            item for item in alignment["otherIcons"] if item["width"] == canvas_width
        ]
        other_text = [
            item for item in alignment["otherText"] if item["width"] == canvas_width
        ]
        assert len(other_icons) == len(other_text) == 3
        for icon, value in zip(other_icons, other_text, strict=True):
            assert abs(icon["center"] - value["center"]) < icon["size"] * 0.02
    assert not unexpected


@pytest.mark.parametrize(
    ("orientation", "ratio", "margin"),
    [("Portrait", "1.5", "50"), ("Landscape", "2", "200")],
)
def test_poster_layout_is_consistent_across_tracks_and_resolutions(
    chromium, orientation, ratio, margin
):
    results = []
    for without_elevation in (False, True):
        page = chromium.new_page()
        unexpected = serve_panel(page)
        page.add_init_script(
            """(() => {
              window.posterLayout = [];
              const rect = CanvasRenderingContext2D.prototype.rect;
              CanvasRenderingContext2D.prototype.rect = function(x, y, width, height) {
                window.posterLayout.push({
                  kind: "map", canvasWidth: this.canvas.width,
                  canvasHeight: this.canvas.height, x, y, width, height,
                });
                return rect.call(this, x, y, width, height);
              };
              const fillText = CanvasRenderingContext2D.prototype.fillText;
              CanvasRenderingContext2D.prototype.fillText = function(
                text, x, y, ...args
              ) {
                const transform = this.getTransform();
                const kind = text === "SYNTHETIC POSTER" ? "title"
                  : text.endsWith("km/h") ? "speed"
                  : text.startsWith("Synthetic ") ? "equipment"
                  : transform.e === 0 && this.textAlign === "left" ? "date" : null;
                if (kind) {
                  const metrics = this.measureText(text);
                  window.posterLayout.push({
                    kind, canvasWidth: this.canvas.width,
                    canvasHeight: this.canvas.height,
                    font: this.font,
                    scaleX: transform.a,
                    y: transform.f + transform.d * y,
                    top: transform.f + transform.d *
                      (y - metrics.actualBoundingBoxAscent),
                    bottom: transform.f + transform.d *
                      (y + metrics.actualBoundingBoxDescent),
                  });
                }
                return fillText.call(this, text, x, y, ...args);
              };
            })()"""
        )
        suffix = "&posterNoElevation" if without_elevation else ""
        page.goto(f"{ORIGIN}/?locked&bulk&posterGear{suffix}")
        page.get_by_label("Vault passphrase").fill("synthetic poster layout test")
        unlock_and_open_activities(page)
        filename = (
            "another-synthetic.gpx" if without_elevation else "previously-imported.gpx"
        )
        if without_elevation:
            page.get_by_role("searchbox", name="Search activity names").fill("another")
        page.get_by_role("checkbox", name=f"Select activity {filename}").check()
        page.get_by_role("button", name="Create poster").click()
        dialog = page.locator("dialog.poster-dialog")
        download = dialog.get_by_role("button", name="Create poster")
        expect(download).to_be_enabled()
        dialog.get_by_label(orientation).check()
        dialog.get_by_label("Aspect ratio").select_option(ratio)
        dialog.get_by_label("Poster margin").fill(margin)
        dialog.get_by_role("switch", name="Equipment", exact=True).check()
        dialog.get_by_role("switch", name="Average speed", exact=True).check()
        expect(download).to_be_enabled()
        page.evaluate("window.posterLayout = []")
        dialog.get_by_label("Title").fill("Synthetic poster")
        expect(download).to_be_enabled()
        preview = dialog.get_by_label("Poster preview")
        preview_size = preview.evaluate("canvas => [canvas.width, canvas.height]")
        pan = dialog.get_by_role("group", name="Move map")
        pan_bounds = pan.evaluate(
            """element => ({
              left: parseFloat(element.style.left), top: parseFloat(element.style.top),
              width: parseFloat(element.style.width),
              height: parseFloat(element.style.height),
            })"""
        )
        for resolution in ("1000", "4000"):
            dialog.get_by_label("Resolution").select_option(resolution)
            expect(download).to_be_enabled()
            with page.expect_download():
                download.click()
        events = page.evaluate("window.posterLayout")
        sizes = [
            preview_size,
            [667, 1000] if orientation == "Portrait" else [1000, 500],
            [2667, 4000] if orientation == "Portrait" else [4000, 2000],
        ]
        for width, height in sizes:
            kinds = {
                event["kind"]
                for event in events
                if event["canvasWidth"] == width and event["canvasHeight"] == height
            }
            assert {"map", "title", "speed", "date", "equipment"} <= kinds
            selected = {
                kind: next(
                    event
                    for event in reversed(events)
                    if event["canvasWidth"] == width
                    and event["canvasHeight"] == height
                    and event["kind"] == kind
                )
                for kind in ("map", "title", "speed", "date", "equipment")
            }
            map_area = selected["map"]
            layout = {
                "left": map_area["x"] / width,
                "top": map_area["y"] / height,
                "width": map_area["width"] / width,
                "height": map_area["height"] / height,
                "title": selected["title"]["y"] / height,
                "speed": selected["speed"]["y"] / height,
                "date": selected["date"]["y"] / height,
                "equipment": selected["equipment"]["y"] / height,
            }
            results.append(layout)
            assert selected["title"]["y"] == pytest.approx(selected["equipment"]["y"])
            assert selected["title"]["font"] == selected["equipment"]["font"]
            assert selected["date"]["font"] == selected["speed"]["font"]
            assert selected["date"]["scaleX"] == 1
            assert selected["speed"]["y"] > selected["equipment"]["y"]
            content_height = height - 2 * map_area["y"]
            profile_bottom = (
                map_area["y"] + map_area["height"] + content_height * (0.025 + 0.065)
            )
            assert selected["title"]["top"] > profile_bottom
            assert height - selected["title"]["bottom"] <= (
                width * int(margin) / 1000 + height * 0.04
            )
            assert selected["equipment"]["bottom"] <= height - map_area["y"]
            if [width, height] == preview_size:
                for name in ("left", "top", "width", "height"):
                    assert pan_bounds[name] / 100 == pytest.approx(
                        layout[name], abs=1e-6
                    )
            if orientation == "Portrait":
                assert map_area["height"] > content_height * 0.76
        assert not unexpected
        page.close()
    for layout in results[1:]:
        for name, value in results[0].items():
            assert layout[name] == pytest.approx(value, abs=0.001)


def test_poster_date_is_not_scaled_with_long_numeric_statistics(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(ORIGIN)
    result = page.evaluate("""async () => {
      const {drawPoster} = await import(
        '/trackatlas-assets/test-version/poster.js');
      const originalFillText = CanvasRenderingContext2D.prototype.fillText;
      const text = {};
      CanvasRenderingContext2D.prototype.fillText = function(value, ...args) {
        const key = value.includes('2026') ? 'date'
          : value.endsWith('km/h') ? 'speed'
          : value.endsWith(' km') ? 'distance' : null;
        if (key) text[key] = {
          font: this.font, scaleX: this.getTransform().a, scaleY: this.getTransform().d,
          left: this.getTransform().e + this.getTransform().a * args[0],
          right: this.getTransform().e + this.getTransform().a *
            (args[0] + this.measureText(value).width),
        };
        return originalFillText.call(this, value, ...args);
      };
      try {
        const data = {
          paths: [[[0, 0], [0, 0.1]]],
          distance_m: 1e50, moving_average_kmh: 1e30, moving_time_s: 60,
          top_speed_kmh: 1e30, elevation: null, speed_legs: [],
          start_date: '2026-01-02', end_date: '2026-01-02',
        };
        const options = {
          title: 'Poster', period: true, distance: true, gain: true,
          speed: true, topSpeed: true, showIcons: false, equipment: ['Bike'],
          mapStyle: {filter: 'none', dark: false}, osm: false,
          posterMargin: 50, mapPan: {x: 0, y: 0}, showPauses: false,
          fontColor: '#000000', routeColor: '#000000', routeWidth: 3,
          routeStyle: 'plain', showFrame: false, routeDirection: false,
          width: 1000, height: 1000, language: 'en',
        };
        await drawPoster(
          [{id: 'synthetic', name: 'Poster', date: '2026-01-02', equipment: [], data}],
          options, new AbortController().signal,
        );
        return text;
      } finally {
        CanvasRenderingContext2D.prototype.fillText = originalFillText;
      }
    }""")
    assert result["date"]["font"] == result["speed"]["font"]
    assert result["date"]["scaleX"] == 1
    assert result["speed"]["scaleX"] < 1
    assert result["speed"]["scaleX"] == result["speed"]["scaleY"]
    assert result["date"]["right"] < result["distance"]["left"]
    assert not unexpected


@pytest.mark.parametrize("with_equipment", [False, True])
@pytest.mark.parametrize("with_date", [False, True])
def test_poster_statistics_use_available_space_without_distortion(
    chromium, with_equipment, with_date
):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(ORIGIN)
    result = page.evaluate(
        """async ({withEquipment, withDate}) => {
          const {drawPoster} = await import(
            '/trackatlas-assets/test-version/poster.js');
          const originalFillText = CanvasRenderingContext2D.prototype.fillText;
          const drawn = [];
          CanvasRenderingContext2D.prototype.fillText = function(
            value, x, y, maxWidth
          ) {
            const transform = this.getTransform();
            const width = Math.min(this.measureText(value).width, maxWidth ?? Infinity);
            drawn.push({
              value, left: transform.e + transform.a * x,
              right: transform.e + transform.a * (x + width),
              scaleX: transform.a, scaleY: transform.d,
            });
            return originalFillText.call(this, value, x, y, maxWidth);
          };
          try {
            const data = {
              paths: [[[0, 0], [0, 0.1]]],
              distance_m: 1234567890, elapsed_us: 123000000000,
              moving_average_kmh: 1234.5, moving_time_s: 60,
              top_speed_kmh: 2345.6, elevation: {gain_m: 123456, profile: []},
              speed_legs: [], start_date: '2026-01-02', end_date: '2026-02-25',
            };
            const options = {
              title: 'Poster', period: withDate, distance: true, duration: true,
              gain: true, speed: true, topSpeed: true, showIcons: true,
              equipment: withEquipment ? ['Bike'] : [],
              mapStyle: {filter: 'none', dark: false}, osm: false,
              posterMargin: 50, mapPan: {x: 0, y: 0}, showPauses: false,
              fontColor: '#000000', routeColor: '#000000', routeWidth: 3,
              routeStyle: 'plain', showFrame: false, routeDirection: false,
              width: 1000, height: 1000, language: 'en',
            };
            await drawPoster(
              [{
                id: 'synthetic', name: 'Poster', date: '2026-01-02',
                equipment: [], data,
              }],
              options, new AbortController().signal,
            );
            return drawn;
          } finally {
            CanvasRenderingContext2D.prototype.fillText = originalFillText;
          }
        }""",
        {"withEquipment": with_equipment, "withDate": with_date},
    )
    statistics = [item for item in result if item["value"].endswith("km/h")]
    assert len(statistics) == 2
    assert statistics[0]["scaleX"] == pytest.approx(1)
    assert statistics[0]["scaleY"] == pytest.approx(1)
    distance = next(item for item in result if item["value"].endswith(" km"))
    assert statistics[-1]["right"] - distance["left"] > 0.48 * 900
    if with_equipment and with_date:
        date = next(item for item in result if "2026" in item["value"])
        assert date["right"] < distance["left"] - 28 * 0.6 * 1.3
    elif not with_equipment:
        title = next(item for item in result if item["value"] == "POSTER")
        assert title["right"] < distance["left"] - 28 * 0.6 * 1.3
    assert not unexpected


def test_poster_equipment_option_uses_only_selected_activity_equipment(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&posterGear")
    page.get_by_label("Vault passphrase").fill("synthetic poster equipment test")
    unlock_and_open_activities(page)
    search = page.get_by_role("searchbox", name="Search activity names")
    search.fill("previously")
    page.get_by_role("checkbox", name="Select activity previously-imported.gpx").check()
    search.fill("another")
    page.get_by_role("checkbox", name="Select activity another-synthetic.gpx").check()
    page.get_by_role("button", name="Create poster").click()
    dialog = page.locator("dialog.poster-dialog")
    expect(dialog.get_by_label("Title")).to_have_value("previously-imported.gpx")
    direction = dialog.get_by_role("switch", name="Driving direction")
    expect(direction).to_be_visible()
    assert direction.evaluate(
        "input => input.parentElement.classList.contains('poster-indented')"
    )
    arrow_position = dialog.get_by_label("Arrow 1 position (%)")
    expect(arrow_position).to_be_hidden()
    assert arrow_position.evaluate(
        "input => input.closest('.poster-position-fields')"
        ".classList.contains('poster-indented')"
    )
    download = dialog.get_by_role("button", name="Create poster")
    expect(download).to_be_enabled()
    gear = dialog.get_by_role("switch", name="Equipment", exact=True)
    expect(gear).not_to_be_checked()
    assert dialog.get_by_role("switch", name="Synthetic bicycle").count() == 0
    page.evaluate(
        """() => {
          window.posterGear = [];
          window.posterTitleFont = null;
          window.posterTitleY = null;
          window.posterStatY = null;
          const fillText = CanvasRenderingContext2D.prototype.fillText;
          CanvasRenderingContext2D.prototype.fillText = function(text, x, y, ...args) {
            const transform = this.getTransform();
            const positionY = transform.f + transform.d * y;
            if (text === "PREVIOUSLY-IMPORTED.GPX") {
              window.posterTitleFont = this.font;
              window.posterTitleY = positionY;
            }
            if (text.endsWith("km/h")) window.posterStatY = positionY;
            if (text.includes("Synthetic")) {
              window.posterGear.push({text, font: this.font});
            }
            return fillText.call(this, text, x, y, ...args);
          };
        }"""
    )
    dialog.get_by_role("switch", name="Average speed", exact=True).check()
    dialog.get_by_label("Resolution").select_option("1000")
    expect(download).to_be_enabled()
    page.wait_for_function(
        "window.posterTitleY !== null && window.posterStatY !== null"
    )
    assert page.evaluate("window.posterGear") == []
    title_y, stat_y = page.evaluate("[window.posterTitleY, window.posterStatY]")
    assert stat_y == pytest.approx(title_y, abs=0.01)
    gear.check()
    expect(download).to_be_enabled()
    assert page.evaluate("window.posterStatY > window.posterTitleY")
    expected_text = "Synthetic bag  |  Synthetic bicycle"
    captured = page.evaluate("window.posterGear")
    assert [item["text"] for item in captured].count(expected_text) >= 1
    assert next(
        item["font"] for item in captured if item["text"] == expected_text
    ) == page.evaluate("window.posterTitleFont")
    page.evaluate("window.posterGear = []")
    with page.expect_download():
        download.click()
    captured = page.evaluate("window.posterGear")
    assert [item["text"] for item in captured].count(expected_text) >= 1
    assert next(
        item["font"] for item in captured if item["text"] == expected_text
    ) == page.evaluate("window.posterTitleFont")
    page.evaluate("window.posterGear = []")
    gear.uncheck()
    expect(download).to_be_enabled()
    assert page.evaluate("window.posterGear") == []
    title_y, stat_y = page.evaluate("[window.posterTitleY, window.posterStatY]")
    assert stat_y == pytest.approx(title_y, abs=0.01)
    assert not unexpected


def test_poster_equipment_option_handles_activities_without_equipment(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk")
    page.get_by_label("Vault passphrase").fill("synthetic poster equipment test")
    unlock_and_open_activities(page)
    page.get_by_role("checkbox", name="Select activity previously-imported.gpx").check()
    page.get_by_role("button", name="Create poster").click()
    dialog = page.locator("dialog.poster-dialog")
    download = dialog.get_by_role("button", name="Create poster")
    expect(download).to_be_enabled()
    preview = dialog.get_by_label("Poster preview")
    before = preview.evaluate("canvas => canvas.toDataURL()")
    dialog.get_by_role("switch", name="Equipment", exact=True).check()
    expect(download).to_be_enabled()
    assert preview.evaluate("canvas => canvas.toDataURL()") == before
    assert not unexpected


def test_poster_rejects_disconnected_routes_even_after_settings_change(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&posterBroken")
    page.get_by_label("Vault passphrase").fill("synthetic poster test")
    unlock_and_open_activities(page)
    search = page.get_by_role("searchbox", name="Search activity names")
    search.fill("previously")
    page.get_by_role("checkbox", name="Select activity previously-imported.gpx").check()
    search.fill("another")
    page.get_by_role("checkbox", name="Select activity another-synthetic.gpx").check()
    page.get_by_role("button", name="Create poster").click()
    dialog = page.locator("dialog.poster-dialog")
    expect(dialog.get_by_role("status")).to_contain_text("Activities do not connect")
    expect(dialog.get_by_role("button", name="Create poster")).to_be_disabled()
    dialog.get_by_label("Title").fill("Changed")
    page.wait_for_timeout(250)
    expect(dialog.get_by_role("button", name="Create poster")).to_be_disabled()
    assert not unexpected


def test_poster_does_not_export_partial_selection_while_loading(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&posterBroken&posterSlow")
    page.get_by_label("Vault passphrase").fill("synthetic poster test")
    unlock_and_open_activities(page)
    search = page.get_by_role("searchbox", name="Search activity names")
    search.fill("previously")
    page.get_by_role("checkbox", name="Select activity previously-imported.gpx").check()
    search.fill("another")
    page.get_by_role("checkbox", name="Select activity another-synthetic.gpx").check()
    page.get_by_role("button", name="Create poster").click()
    dialog = page.locator("dialog.poster-dialog")
    page.wait_for_function("typeof window.releasePoster === 'function'")
    dialog.get_by_label("Title").fill("Changed while loading")
    page.wait_for_timeout(300)
    expect(dialog.get_by_role("button", name="Create poster")).to_be_disabled()
    page.evaluate("window.releasePoster()")
    expect(dialog.get_by_role("status")).to_contain_text("Activities do not connect")
    expect(dialog.get_by_role("button", name="Create poster")).to_be_disabled()
    assert not unexpected


def test_poster_export_frames_nearby_route_without_wrapping_the_world(chromium):
    from PIL import Image

    page = chromium.new_page(viewport={"width": 1200, "height": 800})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&posterRounding")
    page.get_by_label("Vault passphrase").fill("synthetic poster test")
    unlock_and_open_activities(page)
    page.get_by_role("checkbox", name="Select activity previously-imported.gpx").check()
    page.get_by_role("button", name="Create poster").click()
    dialog = page.locator("dialog.poster-dialog")
    dialog.get_by_label("Landscape").check()
    dialog.get_by_label("Aspect ratio").select_option("2")
    dialog.get_by_label("Resolution").select_option("1000")
    expect(dialog.get_by_role("button", name="Create poster")).to_be_enabled()
    with page.expect_download() as downloaded:
        dialog.get_by_role("button", name="Create poster").click()
    with Image.open(downloaded.value.path()) as image:
        map_area = image.convert("RGB").crop((45, 45, 955, 425))
        # The locally rendered route has this exact color, unlike the map background.
        pixels = map_area.load()
        positions = [
            (x, y)
            for y in range(map_area.height)
            for x in range(map_area.width)
            if pixels[x, y] == (49, 76, 86)
        ]
    assert positions
    xs, ys = zip(*positions, strict=True)
    assert max(xs) - min(xs) > 200
    assert max(ys) - min(ys) > 100
    assert not unexpected


def test_poster_uses_consented_tiles_and_clears_on_lock(chromium):
    page = chromium.new_page()
    tile_requests = []
    unexpected = serve_panel(page, tile_requests)
    page.goto(f"{ORIGIN}/?locked&bulk&osmAllowed&posterRounding")
    page.get_by_label("Vault passphrase").fill("synthetic poster test")
    unlock_and_open_activities(page)
    page.get_by_role("checkbox", name="Select activity previously-imported.gpx").check()
    existing_tile_requests = len(tile_requests)
    page.get_by_role("button", name="Create poster").click()
    dialog = page.locator("dialog.poster-dialog")
    expect(dialog.get_by_role("button", name="Create poster")).to_be_enabled()
    preview = dialog.get_by_label("Poster preview")
    attribution_orientation = dialog.get_by_label("OSM attribution orientation")
    expect(attribution_orientation).to_have_value("vertical")
    pan_target = dialog.get_by_role("group", name="Move map")
    before_pan = preview.evaluate("canvas => canvas.toDataURL()")
    pan_bounds = pan_target.bounding_box()
    assert pan_bounds
    page.mouse.move(
        pan_bounds["x"] + pan_bounds["width"] / 2,
        pan_bounds["y"] + pan_bounds["height"] / 2,
    )
    page.mouse.down()
    page.mouse.move(
        pan_bounds["x"] + pan_bounds["width"] / 2 + 40,
        pan_bounds["y"] + pan_bounds["height"] / 2 + 20,
        steps=4,
    )
    page.mouse.up()
    expect(dialog.get_by_role("button", name="Create poster")).to_be_enabled()
    assert preview.evaluate("canvas => canvas.toDataURL()") != before_pan
    pan_target.focus()
    page.keyboard.press("Escape")
    expect(dialog.get_by_role("button", name="Create poster")).to_be_enabled()
    assert preview.evaluate("canvas => canvas.toDataURL()") == before_pan
    preview.evaluate(
        """canvas => {
          window.normalPoster = canvas.getContext("2d")
            .getImageData(0, 0, canvas.width, canvas.height).data;
        }"""
    )
    dialog.get_by_role("radio", name="Graphite").check()
    expect(dialog.get_by_role("button", name="Create poster")).to_be_enabled()
    assert preview.evaluate(
        """canvas => {
          const gray = canvas.getContext("2d")
            .getImageData(0, 0, canvas.width, canvas.height).data;
          let recolored = 0;
          for (let i = 0; i < gray.length; i += 4) {
            const original = window.normalPoster;
            if (original[i] > original[i + 1] + 50 &&
                original[i] > original[i + 2] + 50 &&
                Math.abs(gray[i] - gray[i + 1]) <= 1 &&
                Math.abs(gray[i] - gray[i + 2]) <= 1) {
              recolored++;
            }
          }
          return recolored > 100;
        }"""
    )
    dialog.get_by_role("radio", name="Grayscale", exact=True).check()
    expect(dialog.get_by_role("button", name="Create poster")).to_be_enabled()
    preview.evaluate(
        """canvas => {
          window.grayscalePoster = canvas.getContext("2d")
            .getImageData(0, 0, canvas.width, canvas.height).data;
          window.posterTileFilters = [];
          const drawImage = CanvasRenderingContext2D.prototype.drawImage;
          CanvasRenderingContext2D.prototype.drawImage = function(...args) {
            if (this.filter !== "none") {
              window.posterTileFilters.push({
                filter: this.filter, width: this.canvas.width,
                height: this.canvas.height
              });
            }
            return drawImage.apply(this, args);
          };
        }"""
    )
    dialog.get_by_role("radio", name="Light monochrome", exact=True).check()
    expect(dialog.get_by_role("button", name="Create poster")).to_be_enabled()
    assert preview.evaluate(
        """canvas => {
          const light = canvas.getContext("2d")
            .getImageData(0, 0, canvas.width, canvas.height).data;
          let lighter = 0;
          for (let i = 0; i < light.length; i += 4) {
            const gray = window.grayscalePoster;
            if (light[i] > gray[i] + 10 &&
                Math.abs(light[i] - light[i + 1]) <= 1 &&
                Math.abs(light[i] - light[i + 2]) <= 1) lighter++;
          }
          return lighter > 100;
        }"""
    )
    dialog.get_by_label("Resolution").select_option("1000")
    expect(dialog.get_by_role("button", name="Create poster")).to_be_enabled()
    with page.expect_download():
        dialog.get_by_role("button", name="Create poster").click()
    filters = page.evaluate("window.posterTileFilters")
    assert any(item["height"] == 1000 for item in filters)
    assert all(
        item["filter"] == "grayscale(1) contrast(0.7) brightness(1.18)"
        for item in filters
    )
    styled_previews = set()
    for name in ("Propia", "Camilo", "Fantic"):
        page.evaluate("window.posterTileFilters = []")
        style = dialog.get_by_role("radio", name=name, exact=True)
        style.check()
        expect(dialog.get_by_role("button", name="Create poster")).to_be_enabled()
        styled_previews.add(preview.evaluate("canvas => canvas.toDataURL()"))
        with page.expect_download():
            dialog.get_by_role("button", name="Create poster").click()
        filters = page.evaluate("window.posterTileFilters")
        thumbnail_filter = (
            style.locator("..")
            .locator("svg")
            .evaluate("element => element.style.filter")
        )
        assert any(item["height"] == 1000 for item in filters)
        assert all(item["filter"] == thumbnail_filter for item in filters)
    assert len(styled_previews) == 3
    assert tile_requests
    assert any(
        int(urlsplit(request.url).path.split("/")[1]) >= 8
        for request in tile_requests[existing_tile_requests:]
    )
    dialog.get_by_role("switch", name="Add frame").check()
    dialog.get_by_role("button", name="Unlock frame color").click()
    frame_color = dialog.get_by_label("Frame color", exact=True)
    frame_color.evaluate(
        """input => {
          input.value = "#123456";
          input.dispatchEvent(new Event("input", {bubbles: true}));
        }"""
    )
    dialog.get_by_label("Frame width").evaluate(
        """input => {
          input.value = "50";
          input.dispatchEvent(new Event("input", {bubbles: true}));
        }"""
    )
    page.evaluate(
        """() => {
          const overlay = document.querySelector("trackatlas-panel").shadowRoot
            .querySelector(".poster-map-overlay");
          const prototype = CanvasRenderingContext2D.prototype;
          const paths = new WeakMap();
          const originalBeginPath = prototype.beginPath;
          const originalMoveTo = prototype.moveTo;
          const originalLineTo = prototype.lineTo;
          const originalFill = prototype.fill;
          const originalFillText = prototype.fillText;
          window.posterFrameEvents = [];
          prototype.beginPath = function(...args) {
            if (this.canvas === overlay) paths.set(this, []);
            return originalBeginPath.apply(this, args);
          };
          prototype.moveTo = function(x, y, ...args) {
            if (this.canvas === overlay) paths.get(this)?.push([x, y]);
            return originalMoveTo.call(this, x, y, ...args);
          };
          prototype.lineTo = function(x, y, ...args) {
            if (this.canvas === overlay) paths.get(this)?.push([x, y]);
            return originalLineTo.call(this, x, y, ...args);
          };
          prototype.fill = function(...args) {
            if (this.canvas === overlay) {
              const transform = this.getTransform();
              const transformedPoints = (paths.get(this) ?? []).map(([x, y]) => [
                transform.a * x + transform.c * y + transform.e,
                transform.b * x + transform.d * y + transform.f,
              ]);
              window.posterFrameEvents.push({
                type: "fill", points: transformedPoints, color: this.fillStyle,
              });
            }
            return originalFill.apply(this, args);
          };
          prototype.fillText = function(text, x, y, ...args) {
            if (String(text).includes("OpenStreetMap")) {
              const transform = this.getTransform();
              const metrics = this.measureText(text);
              const stroke = this.lineWidth / 2;
              const left = x - metrics.actualBoundingBoxLeft - stroke;
              const right = x + metrics.actualBoundingBoxRight + stroke;
              const top = y - metrics.actualBoundingBoxAscent - stroke;
              const bottom = y + metrics.actualBoundingBoxDescent + stroke;
              const corners = [
                [left, top], [right, top], [left, bottom], [right, bottom],
              ].map(([px, py]) => [
                transform.a * px + transform.c * py + transform.e,
                transform.b * px + transform.d * py + transform.f,
              ]);
              window.posterFrameEvents.push({
                type: "attribution",
                x: transform.a * x + transform.c * y + transform.e,
                y: transform.b * x + transform.d * y + transform.f,
                rotation: Math.atan2(transform.b, transform.a),
                canvasWidth: this.canvas.width,
                corners,
              });
            }
            return originalFillText.call(this, text, x, y, ...args);
          };
        }"""
    )
    attribution_orientation.select_option("horizontal")
    expect(dialog.get_by_role("button", name="Create poster")).to_be_enabled()
    horizontal_attribution = page.evaluate(
        """() => window.posterFrameEvents
          .filter(event => event.type === "attribution").at(-1)"""
    )
    assert abs(horizontal_attribution["rotation"]) < 0.01
    attribution_orientation.select_option("vertical")
    expect(dialog.get_by_role("button", name="Create poster")).to_be_enabled()
    dialog.get_by_role("switch", name="Add frame").check()
    dialog.locator("label.check").filter(has_text="Shadow").locator("input").check()
    expect(dialog.get_by_role("button", name="Create poster")).to_be_enabled()
    frame_events = page.evaluate("window.posterFrameEvents")
    attribution = next(
        event for event in reversed(frame_events) if event["type"] == "attribution"
    )
    assert abs(attribution["rotation"] - 1.5708) < 0.01
    highlights = [event for event in frame_events if event["type"] == "fill"]
    assert len(highlights) == 2
    for highlight in highlights:
        points = highlight["points"]
        assert len(points) == 4
        edges = list(zip(points, points[1:] + points[:1], strict=True))
        assert any(
            abs(abs(second[0] - first[0]) - abs(second[1] - first[1])) < 0.5
            and abs(second[0] - first[0]) > 0
            for first, second in edges
        )
    assert frame_events.index(attribution) < min(
        index for index, event in enumerate(frame_events) if event["type"] == "fill"
    )
    right_face = highlights[0]["points"]
    assert attribution["x"] < right_face[2][0]
    assert attribution["y"] < right_face[2][1]
    bottom_face = highlights[1]["points"]
    inner_left, inner_top = bottom_face[3][0], right_face[3][1]
    inner_right, inner_bottom = right_face[2]
    # Canvas transforms can round fractional positions differently across platforms.
    padding = 4 - 0.01
    for label in (horizontal_attribution, attribution):
        xs, ys = zip(*label["corners"], strict=True)
        assert min(xs) >= inner_left + padding
        assert max(xs) <= inner_right - padding
        assert min(ys) >= inner_top + padding
        assert max(ys) <= inner_bottom - padding

    frame_switch = dialog.get_by_role("switch", name="Add frame")
    frame_switch.uncheck()
    expect(dialog.get_by_role("button", name="Create poster")).to_be_enabled()
    unframed = page.evaluate(
        """() => window.posterFrameEvents
          .filter(event => event.type === "attribution").at(-1)"""
    )
    frame_inset = unframed["canvasWidth"] * 0.05
    xs, ys = zip(*unframed["corners"], strict=True)
    assert min(xs) >= inner_left - frame_inset + padding
    assert max(xs) <= inner_right + frame_inset - padding
    assert min(ys) >= inner_top - frame_inset + padding
    assert max(ys) <= inner_bottom + frame_inset - padding
    frame_switch.check()
    expect(dialog.get_by_role("button", name="Create poster")).to_be_enabled()
    with page.expect_download() as downloaded:
        dialog.get_by_role("button", name="Create poster").click()
    assert downloaded.value.suggested_filename == "trackatlas-poster.png"
    exported = page.evaluate(
        """() => window.posterFrameEvents
          .filter(event => event.type === "attribution").at(-1)"""
    )
    scale = exported["canvasWidth"] / attribution["canvasWidth"]
    xs, ys = zip(*exported["corners"], strict=True)
    assert min(xs) >= inner_left * scale + 4
    assert max(xs) <= inner_right * scale - 4
    assert min(ys) >= inner_top * scale + 4
    assert max(ys) <= inner_bottom * scale - 4
    page.evaluate(
        """() => document.querySelector("trackatlas-panel").shadowRoot
          .querySelector('button[aria-label="Lock vault"]').click()"""
    )
    expect(dialog).to_have_count(0)
    assert not unexpected


def test_poster_pause_switch_filters_stops_by_configured_duration(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&posterMultiDay")
    page.get_by_label("Vault passphrase").fill("synthetic pause markers test")
    unlock_and_open_activities(page)
    page.get_by_role("checkbox", name="Select activity previously-imported.gpx").check()
    page.get_by_role("button", name="Create poster").click()
    dialog = page.locator("dialog.poster-dialog")
    pauses = dialog.get_by_role("switch", name="Add pauses")
    direction = dialog.get_by_role("switch", name="Driving direction")
    arrow_position = dialog.get_by_label("Arrow 1 position (%)")
    arrow_offset = dialog.get_by_label("Arrow distance from route")
    arrow_side = dialog.get_by_label("Arrow side")
    duration = dialog.get_by_label("Pause duration (hours)")
    expect(pauses).to_be_visible()
    assert (
        pauses.evaluate("input => input.parentElement.previousElementSibling.tagName")
        == "HR"
    )
    expect(pauses).not_to_be_checked()
    expect(direction).not_to_be_checked()
    expect(duration).to_be_hidden()
    expect(arrow_position).to_be_hidden()
    expect(arrow_offset).to_be_hidden()
    expect(arrow_side).to_be_hidden()
    assert not direction.evaluate(
        "input => input.parentElement.classList.contains('poster-indented')"
    )
    expect(dialog.locator(".poster-inclusions hr")).to_have_count(2)
    page.evaluate(
        """() => {
          const dialog = document.querySelector("trackatlas-panel").shadowRoot
            .querySelector("dialog.poster-dialog");
          const fontColor = dialog.querySelector('[aria-label="Font color"]');
          fontColor.value = "#123456";
          fontColor.dispatchEvent(new Event("input", {bubbles: true}));
          window.posterMarkerCurves = 0;
          window.posterMarkerSizes = [];
          const curve = CanvasRenderingContext2D.prototype.bezierCurveTo;
          CanvasRenderingContext2D.prototype.bezierCurveTo = function(...args) {
            if (this.fillStyle === "#123456") {
              window.posterMarkerCurves++;
              if (window.posterMarkerCurves % 3 === 2) {
                window.posterMarkerSizes.push({
                  width: this.canvas.width, size: Math.abs(args[0] - args[2]) / 0.96,
                });
              }
            }
            return curve.apply(this, args);
          };
          window.posterArrows = [];
          const moveTo = CanvasRenderingContext2D.prototype.moveTo;
          CanvasRenderingContext2D.prototype.moveTo = function(x, y) {
            const arrowSize = Math.max(12, this.canvas.width * 0.015);
            if (Math.abs(x - arrowSize * 0.65) < 0.001 && y === 0) {
              const {a, b, e, f} = this.getTransform();
              window.posterArrows.push({a, b, x: e, y: f, width: this.canvas.width});
            }
            return moveTo.call(this, x, y);
          };
        }"""
    )
    pauses.check()
    expect(duration).to_be_visible()
    expect(duration).to_have_attribute("min", "0.25")
    expect(duration).to_have_attribute("step", "0.25")
    expect(duration).to_have_value("6.0")
    page.wait_for_function("window.posterMarkerCurves >= 6")
    assert page.evaluate("window.posterMarkerCurves") == 6
    preview_markers = page.evaluate("window.posterMarkerSizes")
    assert len(preview_markers) == 2
    for marker in preview_markers:
        old_size = max(12, marker["width"] * 0.012)
        assert marker["size"] == pytest.approx(old_size * 1.5)
    duration.fill("8.0")
    page.wait_for_function("window.posterMarkerCurves >= 9")
    assert page.evaluate("window.posterMarkerCurves") == 9
    preview = dialog.get_by_label("Poster preview")
    without_arrows = preview.evaluate("canvas => canvas.toDataURL()")
    direction.check()
    expect(arrow_position).to_be_visible()
    expect(arrow_offset).to_be_visible()
    expect(arrow_side).to_be_visible()
    expect(arrow_side).to_have_value("right")
    expect(arrow_offset).to_have_attribute("type", "range")
    expect(arrow_offset).to_have_attribute("min", "0")
    expect(arrow_offset).to_have_attribute("max", "50")
    expect(arrow_offset).to_have_attribute("step", "5")
    expect(arrow_offset).to_have_value("15")
    at_default_position = preview.evaluate("canvas => canvas.toDataURL()")
    arrow_position.evaluate(
        """input => {
          input.value = "50";
          input.dispatchEvent(new Event("input", {bubbles: true}));
        }"""
    )
    expect(arrow_position.locator("xpath=..").locator("output")).to_have_text("50 %")
    expect(dialog.get_by_role("button", name="Create poster")).to_be_enabled()
    assert preview.evaluate("canvas => canvas.toDataURL()") != without_arrows
    assert preview.evaluate("canvas => canvas.toDataURL()") != at_default_position
    with_position = preview.evaluate("canvas => canvas.toDataURL()")
    page.evaluate("window.posterArrows = []")
    arrow_offset.evaluate(
        """input => {
          input.value = "30";
          input.dispatchEvent(new Event("input", {bubbles: true}));
        }"""
    )
    expect(arrow_offset.locator("xpath=..").locator("output")).to_have_text(
        "30 px / 1000 px"
    )
    expect(dialog.get_by_role("button", name="Create poster")).to_be_enabled()
    assert preview.evaluate("canvas => canvas.toDataURL()") != with_position
    right_arrows = page.evaluate("window.posterArrows")
    assert right_arrows
    page.evaluate("window.posterArrows = []")
    arrow_side.select_option("left")
    expect(dialog.get_by_role("button", name="Create poster")).to_be_enabled()
    left_arrows = page.evaluate("window.posterArrows")
    assert len(left_arrows) == len(right_arrows)
    for right, left in zip(right_arrows, left_arrows, strict=True):
        assert right["a"] == pytest.approx(left["a"])
        assert right["b"] == pytest.approx(left["b"])
        displacement = (
            -(right["x"] - left["x"]) * right["b"]
            + (right["y"] - left["y"]) * right["a"]
        )
        assert displacement > 0
    page.evaluate("window.posterArrows = []; window.posterMarkerSizes = []")
    with page.expect_download():
        dialog.get_by_role("button", name="Create poster").click()
    exported_arrows = page.evaluate("window.posterArrows")
    exported_markers = page.evaluate("window.posterMarkerSizes")
    assert exported_markers
    for marker in exported_markers:
        old_size = max(12, marker["width"] * 0.012)
        assert marker["size"] == pytest.approx(old_size * 1.5)
    assert len(exported_arrows) == len(left_arrows)
    for preview_arrow, exported_arrow in zip(left_arrows, exported_arrows, strict=True):
        scale = exported_arrow["width"] / preview_arrow["width"]
        assert exported_arrow["x"] == pytest.approx(preview_arrow["x"] * scale, abs=2)
        assert exported_arrow["y"] == pytest.approx(preview_arrow["y"] * scale, abs=2)

    arrow_offset.fill("0")
    expect(dialog.get_by_role("button", name="Create poster")).to_be_enabled()
    centered = preview.evaluate("canvas => canvas.toDataURL()")
    arrow_side.select_option("right")
    expect(dialog.get_by_role("button", name="Create poster")).to_be_enabled()
    assert preview.evaluate("canvas => canvas.toDataURL()") == centered
    direction.uncheck()
    expect(arrow_side).to_be_hidden()
    assert not unexpected


@pytest.mark.parametrize("width", [390, 1440])
def test_poster_arrow_positions_are_independent_across_pause_changes_and_export(
    chromium, width
):
    page = chromium.new_page(viewport={"width": width, "height": 844})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&posterMultiDay")
    page.get_by_label("Vault passphrase").fill("synthetic poster arrows test")
    unlock_and_open_activities(page)
    page.get_by_role("checkbox", name="Select activity previously-imported.gpx").check()
    page.get_by_role("button", name="Create poster").click()
    dialog = page.locator("dialog.poster-dialog")
    download = dialog.get_by_role("button", name="Create poster")
    expect(download).to_be_enabled()
    page.evaluate(
        """() => {
          window.posterArrowPositions = [];
          const moveTo = CanvasRenderingContext2D.prototype.moveTo;
          CanvasRenderingContext2D.prototype.moveTo = function(x, y) {
            const size = Math.max(12, this.canvas.width * 0.015);
            if (Math.abs(x - size * 0.65) < 0.001 && y === 0) {
              const {e, f} = this.getTransform();
              window.posterArrowPositions.push({
                x: e, y: f, width: this.canvas.width
              });
            }
            return moveTo.call(this, x, y);
          };
        }"""
    )
    pauses = dialog.get_by_role("switch", name="Add pauses")
    direction = dialog.get_by_role("switch", name="Driving direction")
    duration = dialog.get_by_label("Pause duration (hours)")
    pauses.check()
    expect(download).to_be_enabled()
    page.evaluate("window.posterArrowPositions = []")
    direction.check()
    expect(download).to_be_enabled()
    sliders = [
        dialog.get_by_label(f"Arrow {index} position (%)") for index in range(1, 4)
    ]
    for slider in sliders:
        expect(slider).to_be_visible()
        expect(slider).to_have_value("33")
    initial = page.evaluate("window.posterArrowPositions")
    assert len(initial) == 3

    page.evaluate("window.posterArrowPositions = []")
    sliders[1].fill("60")
    expect(download).to_be_enabled()
    adjusted = page.evaluate("window.posterArrowPositions")
    assert len(adjusted) == 3
    assert adjusted[0]["x"] == pytest.approx(initial[0]["x"], abs=0.01)
    assert adjusted[1]["x"] != pytest.approx(initial[1]["x"], abs=0.1)
    assert adjusted[2]["x"] == pytest.approx(initial[2]["x"], abs=0.01)
    sliders[1].focus()
    page.keyboard.press("ArrowRight")
    expect(sliders[1]).to_have_value("61")
    sliders[2].fill("75")
    expect(download).to_be_enabled()
    page.evaluate("window.posterArrowPositions = []")
    dialog.get_by_label("Resolution").select_option("1000")
    expect(download).to_be_enabled()
    preview_arrows = page.evaluate("window.posterArrowPositions")
    page.evaluate("window.posterArrowPositions = []")
    with page.expect_download():
        download.click()
    exported_arrows = page.evaluate("window.posterArrowPositions")
    assert len(preview_arrows) == len(exported_arrows) == 3
    for preview, exported in zip(preview_arrows, exported_arrows, strict=True):
        scale = exported["width"] / preview["width"]
        assert exported["x"] == pytest.approx(preview["x"] * scale, abs=2)
        assert exported["y"] == pytest.approx(preview["y"] * scale, abs=2)

    duration.fill("8")
    expect(download).to_be_enabled()
    expect(sliders[0]).to_have_value("33")
    expect(sliders[1]).to_have_value("75")
    expect(sliders[2]).to_have_count(0)
    duration.fill("")
    expect(download).to_be_disabled()
    expect(sliders[1]).to_have_value("75")
    duration.fill("6")
    expect(download).to_be_enabled()
    for slider, value in zip(sliders, ("33", "61", "75"), strict=True):
        expect(slider).to_have_value(value)
    pauses.uncheck()
    expect(download).to_be_enabled()
    expect(sliders[0]).to_have_value("33")
    expect(sliders[1]).to_have_count(0)
    pauses.check()
    expect(download).to_be_enabled()
    for slider, value in zip(sliders, ("33", "61", "75"), strict=True):
        expect(slider).to_have_value(value)
    direction.uncheck()
    expect(sliders[0]).to_be_hidden()
    direction.check()
    expect(sliders[1]).to_have_value("61")
    assert not unexpected


def test_poster_arrow_and_frame_lock_labels_in_finnish(chromium):
    page = chromium.new_page(viewport={"width": 390, "height": 844}, has_touch=True)
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&posterMultiDay&language=fi-FI")
    page.get_by_label("Holvin tunnuslause").fill("synthetic poster controls")
    page.get_by_role("button", name="Avaa holvin lukitus").click()
    page.get_by_role("button", name="Aktiviteettiluettelo", exact=True).click()
    page.get_by_role(
        "checkbox", name="Valitse aktiviteetti previously-imported.gpx"
    ).check()
    page.get_by_role("button", name="Luo juliste").click()
    dialog = page.locator("dialog.poster-dialog")
    expect(dialog.get_by_role("button", name="Luo juliste")).to_be_enabled()
    expect(dialog.get_by_role("button", name="Tuo tyylit")).to_be_enabled()
    expect(dialog.get_by_role("button", name="Vie tyylit")).to_be_enabled()
    dialog.get_by_role("button", name="Tallenna tyyli", exact=True).click()
    modal = dialog.get_by_role("dialog", name="Tallenna tyyli")
    modal.get_by_role("button", name="Tallenna tyyli").click()
    expect(modal.get_by_role("status")).to_have_text("Anna tyylille nimi.")
    modal.get_by_role("button", name="Peruuta").click()
    assert dialog.locator(".poster-inclusions").evaluate(
        """container => Array.from(container.children)
          .filter(element => element.matches('label.check, hr'))
          .map(element => element.tagName === 'HR' ? 'erotin'
            : element.querySelector('span').textContent)"""
    ) == [
        "Päivämäärät",
        "Varusteet",
        "erotin",
        "Matka",
        "Kokonaiskesto",
        "Nousumetrit",
        "Keskituntinopeus",
        "Huippunopeus",
        "Lisää ikonit",
        "Ajosuunta",
        "erotin",
        "Lisää tauot",
    ]
    expect(dialog.get_by_role("switch", name="Päivämäärät")).to_be_checked()
    expect(dialog.get_by_role("switch", name="Lisää ikonit")).to_be_disabled()
    top_speed = dialog.get_by_role("switch", name="Huippunopeus")
    assert top_speed.locator("..").bounding_box()["height"] >= 44
    top_speed.locator("..").tap()
    expect(top_speed).to_be_checked()
    icons = dialog.get_by_role("switch", name="Lisää ikonit")
    icons.locator("..").tap()
    expect(icons).to_be_checked()
    dialog.get_by_role("switch", name="Lisää tauot").check()
    dialog.get_by_role("switch", name="Ajosuunta").check()
    for index in range(1, 4):
        expect(dialog.get_by_label(f"{index}. nuolen sijainti (%)")).to_be_visible()
    dialog.get_by_role("switch", name="Lisää kehys").check()
    frame_color = dialog.get_by_label("Kehyksen väri", exact=True)
    expect(frame_color).to_be_disabled()
    dialog.get_by_role("button", name="Avaa kehyksen värin lukitus").click()
    expect(frame_color).to_be_enabled()
    expect(dialog.get_by_role("button", name="Lukitse kehyksen väri")).to_be_visible()
    assert not unexpected


@pytest.mark.parametrize("width", [320, 1440])
def test_poster_map_style_thumbnails_update_preview_and_export(chromium, width):
    from PIL import Image

    page = chromium.new_page(viewport={"width": width, "height": 844})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&posterRounding")
    page.get_by_label("Vault passphrase").fill("synthetic poster style test")
    unlock_and_open_activities(page)
    page.get_by_role("checkbox", name="Select activity previously-imported.gpx").check()
    page.get_by_role("button", name="Create poster").click()
    dialog = page.locator("dialog.poster-dialog")
    download = dialog.get_by_role("button", name="Create poster")
    expect(download).to_be_enabled()
    group = dialog.get_by_role("group", name="Map style")
    assert group.get_by_role("radio").count() == 10
    assert group.locator("svg").count() == 10
    style_names = group.get_by_role("radio").evaluate_all(
        """inputs => inputs.map(input =>
          input.parentElement.lastElementChild.textContent.trim())"""
    )
    assert style_names == [
        "Normal",
        "Parchment",
        "Ocean",
        "Graphite",
        "Grayscale",
        "Light monochrome",
        "Midnight",
        "Propia",
        "Camilo",
        "Fantic",
    ]
    assert (
        group.locator(".poster-map-styles").evaluate(
            "element => getComputedStyle(element).gridTemplateColumns.split(' ').length"
        )
        == 3
    )
    expect(group.locator(".poster-map-swatch").first).to_have_css("width", "72px")
    dialog.get_by_role("switch", name="Add frame").check()
    assert dialog.get_by_label("Frame color", exact=True).evaluate(
        """input => {
          const control = input.parentElement.getBoundingClientRect();
          const value = input.parentElement.querySelector("span")
            .getBoundingClientRect();
          return value.left >= control.left && value.right <= control.right;
        }"""
    )
    assert group.get_by_role("radio", name="Sand", exact=True).count() == 0
    assert group.get_by_role("radio", name="Forest", exact=True).count() == 0
    assert dialog.evaluate("element => element.scrollWidth <= element.clientWidth")
    expect(
        dialog.get_by_text(re.compile("Style thumbnails and colors"))
    ).to_be_visible()
    expect(dialog.get_by_text(re.compile("basemap is disabled"))).to_be_visible()
    expect(group.get_by_role("radio", name="Normal", exact=True)).to_be_checked()
    group.get_by_role("radio", name="Normal", exact=True).focus()
    page.keyboard.press("ArrowRight")
    expect(group.get_by_role("radio", name="Parchment", exact=True)).to_be_checked()
    dialog.get_by_label("Resolution").select_option("1000")
    preview = dialog.get_by_label("Poster preview")
    colors = {}
    for name in [
        "Normal",
        "Parchment",
        "Ocean",
        "Graphite",
        "Grayscale",
        "Light monochrome",
        "Midnight",
        "Propia",
        "Camilo",
        "Fantic",
    ]:
        group.get_by_role("radio", name=name, exact=True).check()
        expect(download).to_be_enabled()
        colors[name] = preview.evaluate(
            """canvas => Array.from(canvas.getContext("2d").getImageData(
                Math.round(canvas.width * 0.1), Math.round(canvas.height * 0.1), 1, 1
            ).data).slice(0, 3)"""
        )
    assert len({tuple(color) for color in colors.values()}) == 10
    assert min(colors["Light monochrome"]) > max(colors["Grayscale"])
    assert sum(colors["Midnight"]) < sum(colors["Normal"]) / 2
    for name in ("Midnight", "Propia", "Camilo", "Fantic"):
        group.get_by_role("radio", name=name, exact=True).check()
        expect(download).to_be_enabled()
        with page.expect_download() as downloaded:
            download.click()
        with Image.open(downloaded.value.path()) as image:
            pixel = image.convert("RGB").getpixel(
                (round(image.width * 0.1), round(image.height * 0.1))
            )
        assert all(abs(a - b) <= 2 for a, b in zip(pixel, colors[name], strict=True))
    if width == 1440:
        group.get_by_role("radio", name="Midnight", exact=True).check()
        expect(download).to_be_enabled()
        dialog.locator(".poster-color-lock").first.click()
        dialog.get_by_label("Route color").fill("#000000")
        dialog.get_by_label("Route line width").evaluate(
            """input => {
              input.value = "8";
              input.dispatchEvent(new Event("input", {bubbles: true}));
            }"""
        )
        expect(download).to_be_enabled()
        with page.expect_download() as downloaded:
            download.click()
        with Image.open(downloaded.value.path()) as image:
            margin = round(image.width * 0.045)
            map_area = image.convert("RGB").crop(
                (
                    margin,
                    margin,
                    image.width - margin,
                    margin + round(image.height * 0.76),
                )
            )
            counts = {
                color: count
                for count, color in map_area.getcolors(map_area.width * map_area.height)
            }
        assert counts[(0, 0, 0)] > 100
        assert sum(count for color, count in counts.items() if min(color) > 170) > 20
    assert not unexpected


@pytest.mark.parametrize("width", [390, 1440])
@pytest.mark.parametrize("dark", [False, True])
def test_window_close_controls_have_visible_feedback(chromium, width, dark):
    page = chromium.new_page(viewport={"width": width, "height": 900})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk{'&dark' if dark else ''}")
    page.get_by_label("Vault passphrase").fill("synthetic close control test")
    page.get_by_role("button", name="Unlock vault").click()
    drawer = page.locator("#activity-drawer")
    close = drawer.get_by_role("button", name="Close panel", exact=True)

    for action in ("import", "activities", "manage", "settings"):
        opener = page.locator(f'button[data-map="{action}"]')
        opener.click()
        expect(drawer).to_have_css("border-radius", "16px")
        expect(drawer.locator(".drawer-header")).to_have_css(
            "border-bottom-width", "1px"
        )
        expect(close).to_have_css("font-size", "28px")
        box = close.bounding_box()
        assert box and box["width"] >= 44 and box["height"] >= 44
        assert box["x"] >= 0 and box["x"] + box["width"] <= width
        expect(close).to_have_css("background-color", "rgba(0, 0, 0, 0)")
        close.hover()
        expect(close).not_to_have_css("background-color", "rgba(0, 0, 0, 0)")
        page.keyboard.press("Tab")
        close.focus()
        expect(close).to_be_focused()
        expect(close).to_have_css("outline-style", "solid")
        expect(close).to_have_css("outline-width", "2px")
        page.keyboard.press("Enter")
        expect(drawer).to_be_hidden()
        expect(opener).to_be_focused()

    page.locator('button[data-map="activities"]').click()
    open_activity(page, "another-synthetic.gpx")
    detail_close = page.locator(".activity-detail .detail-close")
    expect(detail_close).to_have_css("font-size", "28px")
    detail_close.hover()
    expect(detail_close).not_to_have_css("background-color", "rgba(0, 0, 0, 0)")
    detail_close.click()
    expect(page.locator(".activity-detail")).to_be_hidden()
    assert not unexpected


def test_owner_can_create_unlock_and_lock_in_ui(chromium):
    page = chromium.new_page(viewport={"width": 390, "height": 844}, has_touch=True)
    unexpected = serve_panel(page)
    page.goto(ORIGIN)
    setup = page.get_by_role("region", name="Create encrypted vault")
    expect(setup).to_be_visible()
    card = setup.bounding_box()
    assert card is not None
    assert abs(card["x"] + card["width"] / 2 - 195) < 1

    passphrase = "test8!ab"
    expect(page.get_by_label("Vault passphrase")).to_have_attribute("minlength", "8")
    page.get_by_label("Vault passphrase").fill(passphrase)
    page.get_by_label("Confirm passphrase").fill(passphrase)
    page.get_by_role("checkbox").check()
    page.get_by_role("button", name="Create encrypted vault").click()
    expect(page.get_by_role("status")).to_have_text("The TrackAtlas vault is locked.")
    locked = page.get_by_role("heading", name="Your vault is locked")
    expect(locked).to_be_focused()
    expect(page.get_by_label("Vault passphrase")).to_have_value("")

    page.get_by_label("Vault passphrase").fill(passphrase)
    unlock_and_open_activities(page)
    expect(page.get_by_role("status")).to_contain_text(
        "The TrackAtlas vault is unlocked."
    )
    expect(locked).to_have_count(0)
    expect(page.get_by_label("Vault passphrase")).to_have_count(0)
    drawer = page.locator("#activity-drawer")
    expect(
        drawer.get_by_role("button", name="Classifications", exact=True)
    ).to_have_count(0)
    expect(
        drawer.get_by_role("button", name="Integration settings", exact=True)
    ).to_have_count(0)
    settings = page.get_by_role("button", name="Integration settings", exact=True)
    info = settings.locator("xpath=following-sibling::button[1]")
    expect(info).to_have_attribute("aria-label", "Data and licenses")
    expect(info.locator("xpath=following-sibling::button[1]")).to_have_attribute(
        "aria-label", "Lock vault"
    )
    settings.click()
    expect(drawer.get_by_role("heading", name="Integration settings")).to_be_focused()
    expect(drawer.get_by_role("list", name="Imported GPX/TCX/FIT files")).to_have_count(
        0
    )
    expect(
        drawer.get_by_role("switch", name="Allow local HTTP access")
    ).to_have_attribute("aria-checked", "false")
    idle_choice = page.get_by_label("Lock after inactivity")
    expect(idle_choice.locator("option")).to_have_text(
        [
            "5 minutes",
            "15 minutes",
            "30 minutes",
            "1 day",
            "1 week",
            "1 month (30 days)",
            "Never lock on inactivity",
        ]
    )
    expect(page.get_by_role("button", name="Save idle policy")).to_have_count(0)
    idle_choice.select_option("43200")
    expect(idle_choice).to_be_enabled()
    expect(idle_choice).to_have_value("43200")
    assert page.evaluate("window.vaultRequests.at(-1).action") == "set_idle"
    idle_choice.select_option("0")
    expect(idle_choice).to_be_enabled()
    expect(idle_choice).to_have_value("0")
    assert page.evaluate("window.vaultRequests.at(-1).action") == "set_idle"
    toggle = drawer.get_by_role("switch", name="Allow local HTTP access")
    expect(toggle).to_be_disabled()
    drawer.get_by_role(
        "checkbox", name="I understand the risk. Allow vault access over local HTTP"
    ).check()
    toggle.click()
    expect(page.get_by_role("status")).to_have_text("The TrackAtlas vault is locked.")
    assert page.evaluate("window.vaultRequests.at(-1)") == {
        "action": "set_local_http",
        "localHttp": True,
    }
    assert not unexpected


@pytest.mark.parametrize(
    ("width", "language", "dark"),
    [(390, "fi", False), (1440, "en", False), (390, "fi", True)],
)
def test_change_passphrase_settings_clear_secrets_and_show_result(
    chromium, width, language, dark
):
    page = chromium.new_page(viewport={"width": width, "height": 844})
    unexpected = serve_panel(page)
    page.goto(
        f"{ORIGIN}/?locked&waitPassphraseChange&language={language}"
        + ("&dark" if dark else "")
    )
    finnish = language == "fi"
    page.get_by_label("Holvin tunnuslause" if finnish else "Vault passphrase").fill(
        "synthetic current"
    )
    page.get_by_role(
        "button", name="Avaa holvin lukitus" if finnish else "Unlock vault"
    ).click()
    page.get_by_role(
        "button",
        name="Integraation asetukset" if finnish else "Integration settings",
        exact=True,
    ).click()
    expect(page.locator(".settings-section[open] > summary")).to_have_text(
        "Yleisasetukset" if finnish else "General settings"
    )
    form = page.locator("#change-passphrase-form")
    policy = page.locator(".settings-policy")
    expect(policy).to_have_css("border-bottom-style", "solid")
    expect(form).to_have_css("border-top-style", "solid")
    http_control = page.get_by_role(
        "switch",
        name="Salli paikallinen HTTP-yhteys" if finnish else "Allow local HTTP access",
    )
    idle_control = page.get_by_label(
        "Lukitse käyttämättömänä" if finnish else "Lock after inactivity"
    )
    assert http_control.bounding_box()["y"] < idle_control.bounding_box()["y"]
    current = form.get_by_label(
        "Nykyinen tunnuslause" if finnish else "Current passphrase"
    )
    new = form.get_by_label(
        "Uusi tunnuslause" if finnish else "New passphrase", exact=True
    )
    confirm = form.get_by_label(
        "Vahvista uusi tunnuslause" if finnish else "Confirm new passphrase"
    )
    submit = form.get_by_role(
        "button",
        name="Vaihda holvin tunnuslause" if finnish else "Change vault passphrase",
    )
    status = form.locator('[role="status"]')
    current.fill("synthetic current")
    new.fill("synthetic new passphrase")
    confirm.fill("synthetic mismatch")
    submit.click()
    expect(status).to_be_visible()
    expect(status).to_be_in_viewport()
    expect(status).to_have_attribute("data-result", "pending")
    expect(status).to_have_text(
        "Tunnuslausetta vaihdetaan. Odota hetki."
        if finnish
        else "Changing the passphrase. Please wait."
    )
    expect(submit).to_be_disabled()
    page.evaluate("window.finishStatus()")
    expect(status).to_have_text(
        "Uudet tunnuslauseet eivät täsmää."
        if finnish
        else "The new passphrases do not match."
    )
    expect(status).to_be_visible()
    expect(status).to_have_attribute("data-result", "error")
    assert status.evaluate("element => getComputedStyle(element).color") == (
        "rgb(139, 23, 17)"
    )
    for field in (current, new, confirm):
        expect(field).to_have_value("")
    current.fill("synthetic wrong")
    expect(status).to_be_hidden()
    new.fill("synthetic new passphrase")
    confirm.fill("synthetic new passphrase")
    submit.click()
    page.evaluate("window.finishStatus()")
    expect(status).to_contain_text(
        "Tarkista tunnuslause" if finnish else "Check the passphrase"
    )
    expect(status).to_be_visible()
    expect(status).to_have_attribute("data-result", "error")
    for field in (current, new, confirm):
        expect(field).to_have_value("")
    current.fill("synthetic current")
    new.fill("synthetic new passphrase")
    confirm.fill("synthetic new passphrase")
    submit.click()
    page.evaluate("window.finishStatus()")
    expect(status).to_have_text(
        "Tunnuslause vaihdettu." if finnish else "Passphrase changed."
    )
    expect(status).to_be_visible()
    expect(status).to_be_in_viewport()
    expect(status).to_have_attribute("data-result", "success")
    assert status.evaluate("element => getComputedStyle(element).color") == (
        "rgb(20, 92, 41)"
    )
    for field in (current, new, confirm):
        expect(field).to_have_value("")
    assert page.evaluate("window.vaultRequests.at(-1).action") == "change_passphrase"
    current.fill("synthetic current")
    page.get_by_role(
        "button", name="Sulje paneeli" if finnish else "Close panel"
    ).click()
    page.get_by_role(
        "button",
        name="Integraation asetukset" if finnish else "Integration settings",
        exact=True,
    ).click()
    expect(current).to_have_value("")
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    assert not unexpected


@pytest.mark.parametrize("failure", ["uncertainPassphrase", "lostPassphraseResponse"])
def test_uncertain_passphrase_change_warns_on_locked_screen(chromium, failure):
    page = chromium.new_page(viewport={"width": 390, "height": 844})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&{failure}&language=fi")
    page.get_by_label("Holvin tunnuslause").fill("synthetic current")
    page.get_by_role("button", name="Avaa holvin lukitus").click()
    page.get_by_role("button", name="Integraation asetukset", exact=True).click()
    form = page.locator("#change-passphrase-form")
    form.get_by_label("Nykyinen tunnuslause").fill("synthetic current")
    form.get_by_label("Uusi tunnuslause", exact=True).fill("synthetic new passphrase")
    form.get_by_label("Vahvista uusi tunnuslause").fill("synthetic new passphrase")
    form.get_by_role("button", name="Vaihda holvin tunnuslause").click()
    warning = page.get_by_role("alert")
    expect(warning).to_be_visible()
    expect(warning).to_contain_text("Tunnuslauseen vaihtoa ei voitu varmistaa.")
    expect(warning).to_contain_text("äläkä yritä vaihtoa uudelleen")
    assert warning.evaluate("element => getComputedStyle(element).color") == (
        "rgb(139, 23, 17)"
    )
    if failure == "uncertainPassphrase":
        expect(page.get_by_label("Holvin tunnuslause")).to_be_visible()
    else:
        expect(page.get_by_label("Holvin tunnuslause")).to_have_count(0)
    assert not unexpected


@pytest.mark.parametrize("width,dark", [(320, False), (1440, False), (390, True)])
def test_locked_screen_uses_centered_themed_card(chromium, width, dark):
    page = chromium.new_page(viewport={"width": width, "height": 700})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked" + ("&dark" if dark else ""))
    card = page.get_by_role("region", name="Your vault is locked")
    expect(card).to_be_visible()
    expect(
        card.get_by_text("Enter your passphrase to open your track vault.")
    ).to_be_visible()
    field = card.get_by_label("Vault passphrase")
    expect(field).to_have_attribute("placeholder", "Enter your passphrase")
    submit = card.get_by_role("button", name="Unlock vault")
    expect(submit.locator("svg")).to_be_visible()
    expect(page.locator(".map-surface")).to_be_hidden()
    box = card.bounding_box()
    assert box and abs(box["x"] + box["width"] / 2 - width / 2) < 1
    colors = card.evaluate("""card => {
      const context = document.createElement('canvas').getContext('2d');
      context.fillStyle = getComputedStyle(card.parentElement).backgroundColor;
      context.fillRect(0, 0, 1, 1);
      return [...context.getImageData(0, 0, 1, 1).data];
    }""")
    if dark:
        assert max(colors[:3]) < 90
    else:
        assert colors[1] > colors[0] > colors[2] > 220
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    assert not unexpected


@pytest.mark.parametrize("width", [320, 1024])
def test_local_http_setup_needs_explicit_warning_acknowledgment(chromium, width):
    page = chromium.new_page(viewport={"width": width, "height": 800})
    unexpected = serve_panel(page)
    page.goto("http://trackatlas.test/?transport=local_http")
    expect(page.get_by_text("On local HTTP,", exact=False)).to_be_visible()
    expect(page.get_by_label("Vault passphrase")).to_have_count(0)
    consent = page.get_by_role(
        "checkbox", name="I understand the risk. Allow vault access over local HTTP"
    )
    spacing = consent.evaluate("""input => {
      const text = document.createRange();
      text.selectNodeContents(input.parentElement.lastChild);
      return text.getBoundingClientRect().left - input.getBoundingClientRect().right;
    }""")
    assert spacing >= 10
    consent.check()
    expect(page.get_by_label("Vault passphrase")).to_be_visible()
    consent.uncheck()
    expect(page.get_by_label("Vault passphrase")).to_have_count(0)
    consent.check()
    passphrase = "synthetic-only local HTTP test"
    page.get_by_label("Vault passphrase").fill(passphrase)
    page.get_by_label("Confirm passphrase").fill(passphrase)
    page.get_by_role(
        "checkbox", name="Make my Home Assistant account the vault owner"
    ).check()
    page.get_by_role("button", name="Create encrypted vault").click()
    expect(page.get_by_role("status")).to_have_text("The TrackAtlas vault is locked.")
    assert page.evaluate("window.vaultRequests.at(-1)") == {
        "action": "initialize",
        "localHttp": True,
    }

    toggle = page.get_by_role("switch", name="Allow local HTTP access")
    expect(toggle).to_have_attribute("aria-checked", "true")
    expect(page.get_by_text("Local HTTP enabled", exact=True)).not_to_be_visible()
    expect(page.locator("#transport")).to_have_css("border-top-width", "0px")
    expect(consent).to_have_count(0)
    toggle.press("Space")
    expect(toggle).to_have_attribute("aria-checked", "false")
    expect(page.get_by_label("Vault passphrase")).to_have_count(0)
    expect(toggle).to_be_disabled()
    expect(consent).to_be_focused()
    assert page.evaluate("window.vaultRequests.at(-1)") == {
        "action": "set_local_http",
        "localHttp": False,
    }
    consent.check()
    expect(page.get_by_label("Vault passphrase")).to_have_count(0)
    toggle.click()
    expect(toggle).to_have_attribute("aria-checked", "true")
    expect(toggle).to_be_focused()
    expect(page.get_by_label("Vault passphrase")).to_be_visible()
    assert page.evaluate("window.vaultRequests.at(-1)") == {
        "action": "set_local_http",
        "localHttp": True,
    }
    assert not unexpected


def test_nonlocal_http_offers_no_override(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto("http://trackatlas.test/?transport=other_http")
    expect(page.get_by_role("alert")).to_have_text(
        "Open Home Assistant over HTTPS to enter a vault passphrase."
    )
    expect(page.get_by_role("checkbox")).to_have_count(0)
    expect(page.get_by_label("Vault passphrase")).to_have_count(0)
    assert not unexpected


def test_batch_reports_each_result_and_clears_on_lock(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked")
    page.get_by_label("Vault passphrase").fill("synthetic GPX test passphrase")
    unlock_and_open_activities(page)

    open_import(page)
    picker = page.get_by_label("GPX/TCX/FIT/ZIP files", exact=True)
    preview_button = page.get_by_role("button", name="Preview GPX files")
    import_button = page.get_by_role("button", name="Import files")
    expect(preview_button).to_have_count(0)
    expect(import_button).to_have_count(0)
    fixture = (HARNESS.parent / "fixtures" / "synthetic.gpx").read_bytes()
    picker.set_input_files(
        [
            {"name": "first.gpx", "mimeType": "application/gpx+xml", "buffer": fixture},
            {
                "name": "invalid.gpx",
                "mimeType": "application/gpx+xml",
                "buffer": b"invalid",
            },
            {
                "name": "duplicate.gpx",
                "mimeType": "application/gpx+xml",
                "buffer": fixture,
            },
            {
                "name": "normalized.gpx",
                "mimeType": "application/gpx+xml",
                "buffer": fixture + b"<!-- synthetic normalized match -->",
            },
            {
                "name": "last.gpx",
                "mimeType": "application/gpx+xml",
                "buffer": fixture + b"\n",
            },
        ]
    )
    previews = page.get_by_role("list", name="GPX/TCX/FIT preview results")
    page.get_by_role("button", name="Show 2 more files").click()
    expect(previews.get_by_text("Tracks: 2", exact=False)).to_have_count(4)
    invalid = previews.get_by_role("listitem").filter(has_text="invalid.gpx")
    expect(
        invalid.get_by_text("Choose a supported GPX/TCX/FIT file", exact=False)
    ).to_be_visible()
    expect(page.get_by_role("list", name="Imported GPX/TCX/FIT files")).to_have_count(0)
    tag_by_year = page.get_by_role("checkbox", name="Tag tracks by GPX/TCX/FIT year")
    expect(previews.get_by_text("2020", exact=True)).to_have_count(0)
    tag_by_year.check()
    expect(previews.get_by_text("2020", exact=True)).to_have_count(4)
    expect(invalid.get_by_text("2020", exact=True)).to_have_count(0)
    tag_by_year.uncheck()
    expect(previews.get_by_text("2020", exact=True)).to_have_count(0)
    tag_by_year.check()
    import_button.click()
    status = page.get_by_role("status")
    expect(status).to_have_text(
        "GPX/TCX/FIT import finished. Review the result for each file."
    )
    results = page.get_by_role("list", name="GPX/TCX/FIT import results")
    page.get_by_role("button", name="Show 1 more file", exact=True).click()
    expect(results.locator("strong")).to_have_text(
        ["first.gpx", "duplicate.gpx", "normalized.gpx", "last.gpx"]
    )
    expect(results.locator(".import-file-status")).to_have_text(
        [
            "File saved to the encrypted vault.",
            "This GPX/TCX/FIT is already in your vault.",
            "The same recorded track is already in your vault. "
            "The original import was kept.",
            "File saved to the encrypted vault.",
        ]
    )
    expect(preview_button).to_have_count(0)
    expect(import_button).to_have_count(0)
    page.get_by_role("button", name="Activity list", exact=True).click()
    expect(picker).not_to_be_visible()
    saved = page.get_by_role("list", name="Imported GPX/TCX/FIT files")
    expect(saved.locator(".row-name")).to_have_text(["last.gpx", "first.gpx"])
    expect(saved.locator(".row-meta")).to_have_text(
        ["Undated · Distance: 110.57 m · Elapsed duration: Unknown"] * 2
    )
    open_activity(page, "first.gpx")
    expect(page.get_by_text("GPX downloads are plaintext.", exact=False)).to_have_count(
        0
    )
    export = page.get_by_role("button", name="Download GPX", exact=True)
    prompts = []

    def dismiss_export(dialog):
        prompts.append(dialog.message)
        dialog.dismiss()

    page.once("dialog", dismiss_export)
    export.click()
    assert prompts == [
        "Download the original GPX/TCX/FIT as a plaintext file "
        "outside your encrypted vault?"
    ]
    page.once("dialog", lambda dialog: dialog.accept())
    with page.expect_download() as downloading:
        export.click()
    download = downloading.value
    assert download.suggested_filename == "first.gpx"
    assert download.path().read_bytes() == fixture
    assert page.evaluate("window.importYearOptions") == [True] * 4

    page.get_by_role("button", name="Lock vault").click()
    expect(status).to_have_text("The TrackAtlas vault is locked.")
    expect(saved).to_have_count(0)
    expect(results).to_have_count(0)
    expect(picker).to_have_count(0)
    assert not unexpected


@pytest.mark.parametrize("height", [720, 1800])
def test_import_picker_automatically_previews_valid_selection_after_oversized_batch(
    chromium,
    height,
):
    page = chromium.new_page(viewport={"width": 1280, "height": height})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked")
    page.get_by_label("Vault passphrase").fill("synthetic GPX batch limit test")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Import GPX/TCX/FIT/ZIP").click()
    picker = page.get_by_label("GPX/TCX/FIT/ZIP files", exact=True)
    preview = page.get_by_role("button", name="Preview GPX files")
    clear = page.get_by_role("button", name="Clear selection")
    error = page.get_by_text("Select no more than 500 GPX/TCX/FIT files at a time.")
    fixture = (HARNESS.parent / "fixtures" / "synthetic.gpx").read_bytes()
    files = [
        {
            "name": f"synthetic-{index}.gpx",
            "mimeType": "application/gpx+xml",
            "buffer": fixture,
        }
        for index in range(501)
    ]

    picker.set_input_files(files)
    expect(error).to_be_visible()
    expect(picker).to_have_attribute("aria-invalid", "true")
    expect(preview).to_have_count(0)
    expect(clear).to_have_count(0)
    expect(page.get_by_role("button", name="Import files")).to_have_count(0)
    expect(page.get_by_role("list", name="GPX/TCX/FIT preview results")).to_have_count(
        0
    )

    picker.set_input_files(files[:100])
    expect(error).not_to_be_visible()
    results = page.get_by_role("list", name="GPX/TCX/FIT preview results")
    expect(results.get_by_role("listitem")).to_have_count(3)
    expect(results.get_by_text("synthetic-99.gpx", exact=True)).to_have_count(0)
    import_button = page.get_by_role("button", name="Import files")
    expect(import_button).to_be_visible()
    scroll = page.locator(".import-scroll")
    footer = page.locator(".import-footer")
    drawer = page.locator("#activity-drawer")
    expect(page.locator(".import-ready-count")).to_have_text(
        "100 files ready to import"
    )
    scroll_box = scroll.bounding_box()
    footer_box = footer.bounding_box()
    drawer_box = drawer.bounding_box()
    assert scroll_box and footer_box and drawer_box
    # Content may extend below the visible scroller; the action must not.
    assert footer_box["y"] >= scroll_box["y"] + scroll_box["height"]
    assert (
        footer_box["y"] + footer_box["height"] <= drawer_box["y"] + drawer_box["height"]
    )
    assert footer.locator("#confirm-import").count() == 1

    page.get_by_role("button", name="Show 97 more files").click()
    expect(results.get_by_role("listitem")).to_have_count(100)
    expanded_footer_y = footer.bounding_box()["y"]
    last = results.get_by_role("listitem").filter(has_text="synthetic-99.gpx")
    last.scroll_into_view_if_needed()
    expect(last.get_by_text("Ready to import")).to_be_visible()
    assert scroll.evaluate("element => element.scrollTop") > 0
    assert drawer.evaluate("element => element.scrollTop") == 0
    assert footer.bounding_box()["y"] == pytest.approx(expanded_footer_y, abs=1)
    expect(import_button).to_be_visible()
    page.get_by_role("button", name="Show first 3 files").click()
    expect(results.get_by_role("listitem")).to_have_count(3)
    assert not unexpected


def test_saved_filenames_return_on_unlock_and_ignore_late_response(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&delayFiles")
    passphrase = "synthetic list test passphrase"
    saved = page.get_by_role("list", name="Imported GPX/TCX/FIT files")
    page.get_by_label("Vault passphrase").fill(passphrase)
    unlock_and_open_activities(page)
    heading = page.get_by_role("heading", name="Imported GPX/TCX/FIT files")
    expect(heading).to_be_focused()
    expect(heading).to_have_css("outline-style", "none")
    page.wait_for_function("() => typeof window.finishFiles === 'function'")
    page.get_by_role("button", name="Lock vault").click()
    expect(page.get_by_role("status")).to_have_text("The TrackAtlas vault is locked.")
    page.evaluate("window.finishFiles()")
    expect(saved).to_have_count(0)
    expect(page.get_by_text("previously-imported.gpx")).to_have_count(0)

    page.evaluate("window.finishFiles = undefined")
    page.get_by_label("Vault passphrase").fill(passphrase)
    unlock_and_open_activities(page)
    page.wait_for_function("() => typeof window.finishFiles === 'function'")
    page.evaluate("window.finishFiles()")
    expect(saved.locator(".row-name")).to_have_text(["previously-imported.gpx"])
    assert not unexpected


def test_calculate_metrics_for_a_previously_imported_file(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&legacyMetrics")
    page.get_by_label("Vault passphrase").fill("synthetic GPX metrics test")
    unlock_and_open_activities(page)
    open_activity(page, "previously-imported.gpx")
    calculate = page.get_by_role("button", name="Calculate metrics", exact=True)
    expect(calculate).to_be_visible()
    calculate.click()

    metrics = page.locator(".activity-detail .detail-metrics")
    visible_tiles = metrics.locator(".detail-metric-row > div:visible")
    expect(visible_tiles.locator("dt")).to_have_text(
        ["Distance", "Elapsed duration", "Moving average speed", "Top speed"]
    )
    expect(visible_tiles.locator("dd")).to_have_text(
        ["1.2 km", "00:01:05", "57.2 km/h", "100.1 km/h"]
    )
    expect(calculate).to_have_count(0)
    assert not unexpected


def test_changing_file_selection_invalidates_preview(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked")
    page.get_by_label("Vault passphrase").fill("synthetic GPX preview test")
    unlock_and_open_activities(page)
    fixture = HARNESS.parent / "fixtures" / "synthetic.gpx"
    open_import(page)
    picker = page.get_by_label("GPX/TCX/FIT/ZIP files", exact=True)
    picker.set_input_files(fixture)
    confirm = page.get_by_role("button", name="Import files")
    expect(confirm).to_be_visible()
    transfer = page.evaluate_handle(
        """() => {
            const transfer = new DataTransfer();
            transfer.items.add(new File(["invalid"], "replacement.gpx"));
            return transfer;
        }"""
    )
    page.locator(".gpx-drop").dispatch_event("drop", {"dataTransfer": transfer})
    expect(confirm).to_have_count(0)
    results = page.get_by_role("list", name="GPX/TCX/FIT preview results")
    expect(results.get_by_text("replacement.gpx", exact=True)).to_be_visible()
    expect(
        results.get_by_text(
            "Choose a supported GPX/TCX/FIT file with valid track points."
        )
    ).to_be_visible()
    page.get_by_role("button", name="Activity list", exact=True).click()
    expect(page.get_by_text("No GPX/TCX/FIT files imported yet.")).to_be_visible()
    expect(picker).not_to_be_visible()
    assert not unexpected


@pytest.mark.parametrize("width", [320, 1440])
def test_edit_activity_metadata_save_cancel_and_lock(chromium, width):
    page = chromium.new_page(viewport={"width": width, "height": 800})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&metadata")
    page.get_by_label("Vault passphrase").fill("synthetic GPX metadata test")
    unlock_and_open_activities(page)
    open_activity(page, "previously-imported.gpx")
    expect(page.locator(".activity-detail .detail-notes")).to_have_count(0)
    edit = page.get_by_role("button", name="Edit activity", exact=True)
    editor = page.get_by_role("group", name="Edit activity", exact=True)
    name = editor.get_by_label("Activity name")
    edit.click()
    expect(name).to_be_focused()
    expect(name).to_have_value("Synthetic original name")
    name.fill("Discard this synthetic edit")
    page.get_by_role("button", name="Cancel", exact=True).click()
    expect(name).to_have_count(0)
    expect(edit).to_be_focused()
    edit.click()
    expect(name).to_have_value("Synthetic original name")
    expect(editor.get_by_text("Date from GPX/TCX/FIT", exact=True)).to_be_visible()
    expect(editor.get_by_text("2024-01-02", exact=True)).to_be_visible()
    expect(page.get_by_label("Activity date override")).to_have_value("")

    name.fill("<b>Synthetic display name</b>")
    page.get_by_label("Notes").fill("Synthetic notes\n<b>Not markup</b>")
    ratings = editor.get_by_role("group", name="Rating", exact=True)
    five_stars = ratings.get_by_role("button", name="5 out of 5 stars", exact=True)
    five_stars.click()
    five_stars.click()
    expect(ratings.get_by_role("button", pressed=True)).to_have_count(0)
    five_stars.click()
    page.get_by_label("Favorite").check()
    page.get_by_label("Activity date override").fill("2024-02-29")
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    page.get_by_role("button", name="Save activity").click()
    expect(page.get_by_text("Activity saved.")).to_be_visible()
    expect(
        page.get_by_role("heading", name="<b>Synthetic display name</b>", exact=True)
    ).to_be_visible()
    renamed_row = page.locator(".activity-row").filter(
        has_text="<b>Synthetic display name</b>"
    )
    expect(renamed_row).to_have_count(1)
    expect(
        renamed_row.get_by_text("previously-imported.gpx", exact=True)
    ).to_have_count(0)
    expect(name).to_have_count(0)
    notes = page.locator(".activity-detail .detail-notes")
    expect(notes.locator("dd")).to_have_text("Synthetic notes\n<b>Not markup</b>")
    expect(notes.locator("b")).to_have_count(0)
    expect(notes.locator("dd")).to_have_css("white-space", "pre-wrap")
    expect(notes).to_have_css("grid-column", "1 / -1")
    expect(notes.locator("..").locator("dt").last).to_have_text("Notes")
    edit.click()
    expect(page.get_by_label("Notes")).to_have_value(
        "Synthetic notes\n<b>Not markup</b>"
    )
    expect(five_stars).to_have_attribute("aria-pressed", "true")
    expect(page.get_by_label("Favorite")).to_be_checked()
    expect(page.get_by_label("Activity date override")).to_have_value("2024-02-29")
    expect(editor.get_by_text("2024-01-02", exact=True)).to_be_visible()
    page.get_by_label("Activity date override").fill("")
    page.get_by_role("button", name="Save activity").click()
    expect(page.get_by_text("Activity saved.")).to_be_visible()
    edit.click()
    expect(page.get_by_label("Activity date override")).to_have_value("")
    expect(editor.get_by_text("2024-01-02", exact=True)).to_be_visible()
    page.get_by_label("Notes").fill("")
    page.get_by_role("button", name="Save activity").click()
    expect(page.get_by_text("Activity saved.")).to_be_visible()
    expect(notes).to_have_count(0)

    page.get_by_role("button", name="Lock vault").click()
    expect(page.get_by_role("status")).to_have_text("The TrackAtlas vault is locked.")
    expect(name).to_have_count(0)
    expect(page.get_by_text("<b>Synthetic display name</b>", exact=True)).to_have_count(
        0
    )
    assert not unexpected


def test_late_activity_notes_are_discarded_after_lock(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&metadata&notesFixture&delayNotes")
    page.get_by_label("Vault passphrase").fill("synthetic GPX metadata test")
    unlock_and_open_activities(page)
    open_activity(page, "previously-imported.gpx")
    page.wait_for_function("() => typeof window.finishNotes === 'function'")
    page.get_by_role("button", name="Lock vault").click()
    page.evaluate("window.finishNotes()")
    expect(page.get_by_text("Synthetic note", exact=False)).to_have_count(0)
    expect(page.locator(".detail-notes")).to_have_count(0)
    assert not unexpected


def test_activity_notes_load_failure_is_visible(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&metadata&failNotes")
    page.get_by_label("Vault passphrase").fill("synthetic GPX metadata test")
    unlock_and_open_activities(page)
    open_activity(page, "previously-imported.gpx")
    expect(page.get_by_text("Could not read or save this activity.")).to_be_visible()
    expect(page.locator(".activity-detail .detail-notes")).to_have_count(0)
    assert not unexpected


def test_activity_notes_follow_the_selected_activity(chromium):
    page = chromium.new_page(viewport={"width": 1440, "height": 800})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&liveFilters")
    page.get_by_label("Vault passphrase").fill("synthetic GPX metadata test")
    unlock_and_open_activities(page)
    open_activity(page, "another-synthetic.gpx")
    notes = page.locator(".activity-detail .detail-notes")
    expect(notes.locator("dd")).to_have_text("Unique note content")
    open_activity(page, "previously-imported.gpx")
    expect(notes).to_have_count(0)
    assert not unexpected


@pytest.mark.parametrize("width", [320, 1440])
def test_equipment_last_used_appears_only_while_editing(chromium, width):
    page = chromium.new_page(viewport={"width": width, "height": 900})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&lastUsed")
    page.get_by_label("Vault passphrase").fill("synthetic equipment date test")
    unlock_and_open_activities(page)
    open_classifications(page)
    page.get_by_role("button", name="Equipment", exact=True).click()
    last_used = page.locator(".classification-last-used")
    expect(last_used).to_have_count(0)
    for equipment, expected in (
        ("Used gear", "Last used: Mar 4, 2025"),
        ("Undated gear", "Last used: Unknown"),
        ("Unused gear", "Last used: Not used yet"),
    ):
        page.get_by_role("button", name=f"Edit classification {equipment}").click()
        expect(last_used).to_have_text(expected)
        assert last_used.evaluate(
            "element => element.previousElementSibling.querySelector('input') !== null"
        )
    page.get_by_role("button", name="Add equipment", exact=True).click()
    expect(last_used).to_have_count(0)
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    assert not unexpected


def test_manage_classifications_and_assign_multiple_labels(chromium):
    page = chromium.new_page(viewport={"width": 390, "height": 844}, has_touch=True)
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&metadata")
    page.get_by_label("Vault passphrase").fill("synthetic GPX classification test")
    unlock_and_open_activities(page)
    open_classifications(page)
    name = page.get_by_role("textbox", name="Name", exact=True)
    save = page.get_by_role("button", name="Save classification")
    for collection, add, label in (
        ("Categories", "Add category", "Synthetic outings"),
        ("Categories", "Add category", "Synthetic hills"),
        ("Equipment", "Add equipment", "Synthetic bicycle"),
        ("Tags", "Add tag", "<b>Synthetic label</b>"),
    ):
        page.get_by_role("button", name=collection, exact=True).click()
        page.get_by_role("button", name=add, exact=True).click()
        expect(name).to_have_value("")
        name.fill(label)
        save.click()
        expect(page.get_by_text("Classification saved.", exact=True)).to_be_visible()
    page.get_by_role("button", name="Categories", exact=True).click()
    categories = page.get_by_role("list", name="Categories", exact=True)
    expect(categories.locator("strong")).to_have_text(
        ["Synthetic hills", "Synthetic outings"]
    )
    page.get_by_role("button", name="Add category", exact=True).click()
    name.fill("synthetic outings")
    save.click()
    expect(categories.locator("strong")).to_have_count(2)
    expect(page.locator(".file-action-message")).to_contain_text("already")
    page.get_by_role("button", name="Activity list", exact=True).click()
    open_activity(page, "previously-imported.gpx")
    edit = page.get_by_role("button", name="Edit activity", exact=True)
    edit.click()
    for label in (
        "Synthetic outings",
        "Synthetic hills",
        "Synthetic bicycle",
        "<b>Synthetic label</b>",
    ):
        page.get_by_role("button", name=label, exact=True).click()
    page.get_by_role("button", name="Save activity").click()
    expect(page.get_by_text("Activity saved.", exact=True)).to_be_visible()
    open_classifications(page)
    page.get_by_role("button", name="Categories", exact=True).click()
    page.get_by_role("button", name="Edit classification Synthetic outings").click()
    name.fill("Synthetic renamed outing")
    color_field = page.locator(".category-color-picker summary")
    color_field.click()
    page.get_by_role("button", name="Pink", exact=True).click()
    expect(color_field).to_have_attribute("aria-label", "Track color · #EC4899")
    save.click()
    expect(page.get_by_text("Classification saved.", exact=True)).to_be_visible()
    page.get_by_role(
        "button", name="Edit classification Synthetic renamed outing"
    ).click()
    expect(color_field).to_have_attribute("aria-label", "Track color · #EC4899")
    color_field.click()
    page.get_by_role("button", name="Use default color", exact=True).click()
    expect(color_field).to_have_attribute("aria-label", "Track color · #2563EB")
    save.click()
    expect(page.get_by_text("Classification saved.", exact=True)).to_be_visible()
    remove = page.get_by_role(
        "button", name="Delete classification Synthetic renamed outing"
    )
    prompts = []

    def dismiss_delete(dialog):
        prompts.append(dialog.message)
        dialog.dismiss()

    page.once("dialog", dismiss_delete)
    remove.click()
    assert "tracks using it (1)" in prompts[0]
    expect(remove).to_be_visible()
    page.once("dialog", lambda dialog: dialog.accept())
    remove.click()
    expect(page.get_by_text("Classification deleted.", exact=True)).to_be_visible()
    page.get_by_role("button", name="Activity list", exact=True).click()
    open_activity(page, "previously-imported.gpx")
    edit.click()
    expect(page.get_by_role("button", name="Synthetic renamed outing")).to_have_count(0)
    expect(page.get_by_role("button", name="Synthetic hills")).to_have_attribute(
        "aria-pressed", "true"
    )
    expect(page.get_by_role("button", name="Synthetic bicycle")).to_have_attribute(
        "aria-pressed", "true"
    )
    expect(page.get_by_role("button", name="<b>Synthetic label</b>")).to_have_attribute(
        "aria-pressed", "true"
    )
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")

    page.get_by_role("button", name="Lock vault").click()
    expect(page.get_by_role("status")).to_have_text("The TrackAtlas vault is locked.")
    expect(page.get_by_text("Synthetic renamed outing", exact=True)).to_have_count(0)
    assert not unexpected


def test_classification_edits_update_colors_without_reloading_map(chromium):
    page = chromium.new_page(viewport={"width": 1000, "height": 800})
    page.add_init_script("""
      window.mapStrokes = [];
      const context = CanvasRenderingContext2D.prototype;
      const {clearRect, stroke} = context;
      const mapCanvas = () => document.querySelector("trackatlas-panel")
        ?.shadowRoot?.querySelector("canvas");
      context.clearRect = function (...args) {
        if (this.canvas === mapCanvas()) window.mapStrokes = [];
        return clearRect.apply(this, args);
      };
      context.stroke = function (...args) {
        if (this.canvas === mapCanvas()) window.mapStrokes.push(this.strokeStyle);
        return stroke.apply(this, args);
      };
    """)
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&metadata")
    page.get_by_label("Vault passphrase").fill("synthetic classification test")
    unlock_and_open_activities(page)
    expect(page.locator(".map-summary dd").first).to_have_text("1")
    open_classifications(page)
    page.get_by_role("button", name="Add category", exact=True).wait_for()
    page.wait_for_timeout(400)
    requests = page.evaluate("window.mapRequests")
    for collection, add, label in (
        ("Categories", "Add category", "Synthetic color"),
        ("Equipment", "Add equipment", "Synthetic gear"),
        ("Tags", "Add tag", "Synthetic tag"),
    ):
        page.get_by_role("button", name=collection, exact=True).click()
        page.get_by_role("button", name=add, exact=True).click()
        page.get_by_role("textbox", name="Name", exact=True).fill(label)
        if collection == "Categories":
            page.locator(".category-color-picker summary").click()
            page.get_by_role("button", name="Pink", exact=True).click()
        page.get_by_role("button", name="Save classification").click()
        expect(page.get_by_text("Classification saved.", exact=True)).to_be_visible()
    assert page.evaluate("window.mapRequests") == requests

    page.get_by_role("button", name="Activity list", exact=True).click()
    open_activity(page, "previously-imported.gpx")
    page.get_by_role("button", name="Edit activity", exact=True).click()
    for label in ("Synthetic color", "Synthetic gear", "Synthetic tag"):
        page.get_by_role("button", name=label, exact=True).click()
    page.wait_for_timeout(400)
    requests = page.evaluate("window.mapRequests")
    page.get_by_role("button", name="Save activity").click()
    expect(page.get_by_text("Activity saved.", exact=True)).to_be_visible()
    assert page.evaluate("window.mapRequests") == requests
    page.get_by_role("button", name="Close activity details").click()
    page.wait_for_function("() => window.mapStrokes.includes('#ec4899')")

    open_classifications(page)
    page.get_by_role("button", name="Categories", exact=True).click()
    page.get_by_role("button", name="Edit classification Synthetic color").click()
    page.locator(".category-color-picker summary").click()
    page.get_by_role("button", name="Green", exact=True).click()
    page.wait_for_timeout(400)
    requests = page.evaluate("window.mapRequests")
    page.get_by_role("button", name="Save classification").click()
    expect(page.get_by_text("Classification saved.", exact=True)).to_be_visible()
    page.wait_for_function("() => window.mapStrokes.includes('#16a34a')")
    assert page.evaluate("window.mapRequests") == requests
    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="Delete classification Synthetic color").click()
    expect(page.get_by_text("Classification deleted.", exact=True)).to_be_visible()
    page.wait_for_function("() => window.mapStrokes.includes('#2563eb')")
    assert page.evaluate("window.mapRequests") == requests
    assert not unexpected


def test_filtered_classification_change_refreshes_map(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk")
    page.get_by_label("Vault passphrase").fill("synthetic filter test")
    unlock_and_open_activities(page)
    open_activity(page, "previously-imported.gpx")
    page.get_by_role("button", name="Edit activity", exact=True).click()
    page.get_by_role("button", name="Synthetic hills", exact=True).click()
    requests = page.evaluate("window.mapRequests")
    page.get_by_role("button", name="Save activity").click()
    expect(page.get_by_text("Activity saved.", exact=True)).to_be_visible()
    assert page.evaluate("window.mapRequests") == requests
    page.get_by_role("button", name="Close activity details").click()
    page.get_by_role("button", name="Filter by category").click()
    page.locator(".map-filter-popover").get_by_role(
        "button", name="Synthetic hills", exact=True
    ).click()
    expect(page.locator(".map-summary dd").first).to_have_text("1")
    page.get_by_role("button", name="Filter by category").click()
    page.get_by_role("button", name="Activity list", exact=True).click()
    open_activity(page, "previously-imported.gpx")
    page.get_by_role("button", name="Edit activity", exact=True).click()
    page.get_by_role("button", name="Synthetic bicycle", exact=True).click()
    requests = page.evaluate("window.mapRequests")
    page.get_by_role("button", name="Save activity").click()
    expect(page.get_by_text("Activity saved.", exact=True)).to_be_visible()
    assert page.evaluate("window.mapRequests") == requests
    page.get_by_role("button", name="Edit activity", exact=True).click()
    page.get_by_role("button", name="Synthetic hills", exact=True).click()
    requests = page.evaluate("window.mapRequests")
    page.get_by_role("button", name="Save activity").click()
    page.wait_for_function("count => window.mapRequests > count", arg=requests)
    expect(page.locator(".map-summary dd").first).to_have_text("0")
    assert page.evaluate("window.lastMapActivityIds") == []
    assert not unexpected


def test_bulk_classifications_reload_only_when_filter_can_change(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk")
    page.get_by_label("Vault passphrase").fill("synthetic bulk filter test")
    unlock_and_open_activities(page)
    expect(page.locator(".map-summary dd").first).to_have_text("2")
    select = page.get_by_role(
        "checkbox", name="Select activity previously-imported.gpx"
    )
    select.check()
    page.get_by_role("button", name="Bulk edit classifications").click()
    page.get_by_role("button", name="Synthetic weekend", exact=True).click()
    page.wait_for_timeout(400)
    requests = page.evaluate("window.mapRequests")
    page.get_by_role("button", name="Apply to selected activities").click()
    expect(page.get_by_text("Classification changes saved.")).to_be_visible()
    assert page.evaluate("window.mapRequests") == requests
    page.get_by_role("button", name="Filter by tag").click()
    page.locator(".map-filter-popover").get_by_role(
        "button", name="Synthetic weekend", exact=True
    ).click()
    expect(page.locator(".map-summary dd").first).to_have_text("1")
    page.get_by_role("button", name="Filter by tag").click()
    page.get_by_role("button", name="Activity list", exact=True).click()
    select.check()
    page.get_by_role("button", name="Bulk edit classifications").click()
    page.get_by_role("radio", name="Remove", exact=True).check()
    page.get_by_role("button", name="Synthetic weekend", exact=True).click()
    page.get_by_role(
        "checkbox",
        name="Confirm removing or replacing links on the selected activities",
    ).check()
    page.wait_for_timeout(400)
    requests = page.evaluate("window.mapRequests")
    page.get_by_role("button", name="Apply to selected activities").click()
    page.wait_for_function("count => window.mapRequests > count", arg=requests)
    expect(page.locator(".map-summary dd").first).to_have_text("0")
    assert page.evaluate("window.lastMapActivityIds") == []
    assert not unexpected


def test_bulk_edit_confirmation_and_reopened_associations(chromium):
    page = chromium.new_page(viewport={"width": 390, "height": 844}, has_touch=True)
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk")
    page.get_by_label("Vault passphrase").fill("synthetic GPX bulk edit test")
    unlock_and_open_activities(page)
    start_bulk = page.get_by_role("button", name="Bulk edit classifications")
    apply = page.get_by_role("button", name="Apply to selected activities")
    first = page.get_by_role("checkbox", name="Select activity previously-imported.gpx")
    second = page.get_by_role("checkbox", name="Select activity another-synthetic.gpx")
    search = page.get_by_role("searchbox", name="Search activity names")
    close = page.get_by_role("button", name="Close panel", exact=True)
    activities = page.get_by_role("button", name="Activity list", exact=True)
    hills = page.get_by_role("button", name="Synthetic hills", exact=True)

    expect(start_bulk).to_have_count(0)
    search.fill("previously")
    first.check()
    start_bulk.click()
    hills.click()
    close.click()
    expect(activities).to_be_focused()
    expect(apply).to_have_count(0)
    activities.click()
    expect(start_bulk).to_have_count(0)
    search.fill("previously")
    first.check()
    search.fill("another")
    second.check()
    start_bulk.click()
    expect(hills).to_have_attribute("aria-pressed", "false")
    mark = hills.locator(".map-filter-choice-mark")
    mark.scroll_into_view_if_needed()
    for pressed in ("true", "false", "true"):
        box = mark.bounding_box()
        assert box
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        expect(hills).to_have_attribute("aria-pressed", pressed)
    page.get_by_role("button", name="Synthetic bicycle", exact=True).click()
    page.get_by_role("button", name="Synthetic weekend", exact=True).click()
    apply.click()
    expect(page.get_by_text("Classification changes saved.")).to_be_visible()

    search.fill("previously")
    first.check()
    start_bulk.click()
    operations = page.get_by_role("group", name="Change", exact=True)
    radios = operations.get_by_role("radio")
    expect(radios).to_have_count(3)
    assert radios.evaluate_all("items => items.map(item => item.value)") == [
        "add",
        "replace",
        "remove",
    ]
    add = operations.get_by_role("radio", name="Add", exact=True)
    replace = operations.get_by_role("radio", name="Replace", exact=True)
    expect(add).to_be_checked()
    add.press("ArrowRight")
    expect(replace).to_be_checked()
    confirmation = page.get_by_role(
        "checkbox",
        name="Confirm removing or replacing links on the selected activities",
    )
    expect(apply).to_be_disabled()
    categories = page.locator("#bulk-editor").get_by_role(
        "group", name="Categories", exact=True
    )
    categories.get_by_role("button", name="Clear collection").click()
    expect(apply).to_be_disabled()
    confirmation.check()
    apply.click()
    expect(page.get_by_text("Classification changes saved.")).to_be_visible()
    search.clear()

    edit = page.get_by_role("button", name="Edit activity", exact=True)
    back = page.get_by_role("button", name="Close activity details", exact=True)
    open_activity(page, "previously-imported.gpx")
    edit.click()
    expect(page.get_by_role("button", name="Synthetic hills")).to_have_attribute(
        "aria-pressed", "false"
    )
    page.get_by_role("button", name="Cancel", exact=True).click()
    back.click()
    open_activity(page, "another-synthetic.gpx")
    edit.click()
    expect(page.get_by_role("button", name="Synthetic hills")).to_have_attribute(
        "aria-pressed", "true"
    )
    page.get_by_role("button", name="Cancel", exact=True).click()
    back.click()

    search.fill("previously")
    first.check()
    start_bulk.click()
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    page.get_by_role("button", name="Lock vault").click()
    expect(page.get_by_role("status")).to_have_text("The TrackAtlas vault is locked.")
    expect(apply).to_have_count(0)
    expect(first).to_have_count(0)
    assert not unexpected


def test_confirmed_activity_delete_refreshes_scrollable_list(chromium):
    page = chromium.new_page(viewport={"width": 390, "height": 844}, has_touch=True)
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&deletePaging")
    page.get_by_label("Vault passphrase").fill("synthetic GPX deletion test")
    unlock_and_open_activities(page)
    open_activity(page, "another-synthetic.gpx")
    delete = page.get_by_role("button", name="Delete activity", exact=True)
    delete.click()
    dialog = page.get_by_role("group", name="Delete activity", exact=True)
    expect(dialog.get_by_text("another-synthetic.gpx", exact=True)).to_be_visible()
    expect(dialog.get_by_text("Existing backups", exact=False)).to_be_visible()
    permanent = dialog.get_by_role("button", name="Delete permanently")
    expect(permanent).to_be_disabled()
    dialog.get_by_role("button", name="Cancel", exact=True).click()
    expect(delete).to_be_focused()

    delete.click()
    dialog.get_by_role(
        "checkbox", name="I confirm that I want to delete this activity"
    ).check()
    permanent.click()
    expect(page.get_by_text("Activity deleted.", exact=True)).to_be_visible()
    expect(delete).to_have_count(0)
    expect(
        page.get_by_role(
            "button", name="View activity previously-imported.gpx", exact=True
        )
    ).to_be_visible()
    expect(page.get_by_role("button", name="Previous page")).to_have_count(0)
    assert not unexpected


@pytest.mark.parametrize("width", [320, 1440])
def test_live_activity_filter_badges_apply_clear_and_lock(chromium, width):
    page = chromium.new_page(
        viewport={"width": width, "height": 750}, has_touch=width == 320
    )
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&liveFilters")
    page.get_by_label("Vault passphrase").fill("synthetic GPX filtering test")
    unlock_and_open_activities(page)
    assert page.evaluate("window.lastListRecordedCalendar") is True
    assert page.locator(".map-filters button[data-map]").evaluate_all(
        "items => items.map(button => button.dataset.map)"
    ) == ["category", "equipment", "tag", "rating", "date", "speed"]
    accordion = page.locator("#activity-filters")
    summary = accordion.locator("summary")
    filter_controls = page.locator(".activity-filter-controls")
    clear = page.get_by_role("button", name="Clear filters", exact=True)
    activity_launcher = page.locator(".activity-launcher")
    expect(accordion).not_to_have_attribute("open", "")
    expect(clear).to_have_count(0)
    summary_box = summary.bounding_box()
    controls_box = filter_controls.bounding_box()
    assert summary_box and controls_box
    assert summary_box["x"] == pytest.approx(controls_box["x"] + 5, abs=1)
    assert summary_box["width"] == pytest.approx(controls_box["width"] - 10, abs=1)
    expect(activity_launcher.locator("strong")).to_have_text("2 activities")
    expect(filter_controls).to_have_css("border-radius", "16px")
    expect(summary).to_have_css("cursor", "pointer")
    arrow = """element => {
      const {transform} = getComputedStyle(element, '::after');
      const {a, b} = new DOMMatrixReadOnly(transform);
      return Math.atan2(b, a) * 180 / Math.PI;
    }"""
    assert summary.evaluate(arrow) == pytest.approx(45)
    summary.click()
    assert summary.evaluate(arrow) == pytest.approx(-135)
    panel = page.get_by_role("region", name="Filter activities", exact=True)
    expect(panel.get_by_role("searchbox")).to_have_count(0)
    expect(panel.get_by_role("combobox")).to_have_count(0)
    expect(panel.get_by_role("button", name="Apply filters")).to_have_count(0)
    ratings = panel.get_by_role("group", name="Minimum rating")
    expect(panel.locator("legend")).to_have_text(
        ["Categories", "Equipment", "Tags", "Minimum rating", "Favorite"]
    )
    expect(ratings.get_by_role("button", name="Any rating")).to_have_count(0)
    rating = ratings.get_by_role("button", name="At least 4 stars")
    rating.click()
    page.wait_for_function(
        "JSON.stringify(window.lastMapFilters) === "
        "JSON.stringify(window.lastListFilters) && "
        "JSON.stringify(window.lastMapActivityIds) === "
        "JSON.stringify(window.lastListActivityIds)"
    )
    assert page.evaluate("window.lastListRecordedCalendar") is False
    expect(rating).to_have_attribute("aria-pressed", "true")
    expect(activity_launcher.locator("strong")).to_have_text("1 activity")
    expect(clear.locator(".activity-filter-count")).to_have_text("1")
    expect(clear).to_have_accessible_description("1 selected")
    expect(clear.locator("svg")).to_be_visible()
    expect(clear.locator(".activity-clear-label")).to_have_count(0)
    listing = page.get_by_role("list", name="Imported GPX/TCX/FIT files")
    expect(listing.locator(".row-name")).to_have_text(["another-synthetic.gpx"])
    expect(listing.locator("summary")).to_have_count(0)
    select_results = page.get_by_role("checkbox", name="Select all search results (1)")
    select_results.check()
    expect(listing.get_by_role("checkbox", checked=True)).to_have_count(1)
    select_results.uncheck()
    summary.press("Enter")
    expect(panel).not_to_be_visible()
    expect(listing.locator(".row-name")).to_have_text(["another-synthetic.gpx"])
    summary.press("Enter")
    expect(rating).to_have_attribute("aria-pressed", "true")
    rating.click()
    expect(ratings.get_by_role("button", pressed=True)).to_have_count(0)
    expect(listing.locator(".row-name")).to_have_count(2)
    expect(listing.locator("summary").first).to_be_visible()
    assert page.evaluate("window.lastListRecordedCalendar") is True
    rating.click()
    expect(panel).to_be_visible()
    for group, name in (
        ("Categories", "Synthetic hills"),
        ("Equipment", "Synthetic bicycle"),
        ("Tags", "Synthetic weekend"),
    ):
        badge = panel.get_by_role("group", name=group, exact=True).get_by_role(
            "button", name=name
        )
        badge.click()
        expect(badge).to_have_attribute("aria-pressed", "true")
        expect(listing.locator(".row-name")).to_have_text(["another-synthetic.gpx"])
    missing = panel.get_by_role("group", name="Categories", exact=True).get_by_role(
        "button", name="Uncategorized"
    )
    missing.click()
    expect(listing.locator(".row-name")).to_have_text(["another-synthetic.gpx"])
    panel.get_by_role("button", name="Synthetic hills").click()
    expect(page.get_by_text("No activities match your filters.")).to_be_visible()
    expect(panel.get_by_role("button", name="Clear filters")).to_have_count(0)
    expect(clear.locator(".activity-filter-count")).to_have_text("4")
    summary_box = summary.bounding_box()
    clear_box = clear.bounding_box()
    controls_box = filter_controls.bounding_box()
    assert summary_box and clear_box and controls_box
    assert summary_box["x"] + summary_box["width"] < clear_box["x"]
    assert clear_box["x"] - (summary_box["x"] + summary_box["width"]) == pytest.approx(
        4, abs=1
    )
    assert clear_box["height"] == pytest.approx(summary_box["height"], abs=1)
    assert clear_box["x"] >= controls_box["x"]
    assert (
        clear_box["x"] + clear_box["width"] <= controls_box["x"] + controls_box["width"]
    )
    assert (
        controls_box["x"] + controls_box["width"] - clear_box["x"] - clear_box["width"]
    ) == pytest.approx(5, abs=1)
    clear_center_y = clear_box["y"] + clear_box["height"] / 2
    summary_center_y = summary_box["y"] + summary_box["height"] / 2
    assert abs(clear_center_y - summary_center_y) <= 1
    panel_box = panel.bounding_box()
    assert panel_box
    assert panel_box["x"] >= controls_box["x"]
    assert (
        panel_box["x"] + panel_box["width"] <= controls_box["x"] + controls_box["width"]
    )
    clear.click()
    expect(clear).to_have_count(0)
    expect(activity_launcher.locator("strong")).to_have_text("2 activities")
    expect(accordion).to_have_attribute("open", "")
    expect(summary).to_be_focused()
    expect(ratings.get_by_role("button", pressed=True)).to_have_count(0)
    expect(missing).to_have_attribute("aria-pressed", "false")
    search = page.get_by_role("searchbox", name="Search activity names")
    search.fill("another")
    expect(listing.locator(".row-name")).to_have_text(["another-synthetic.gpx"])
    assert page.evaluate("window.lastMapFilters.search") == ""
    assert page.evaluate("window.lastListFilters.search") == ""
    rating.click()
    expect(listing.locator("summary")).to_have_count(0)
    expect(listing.locator(".row-name")).to_have_text(["another-synthetic.gpx"])
    summary.press("Enter")
    expect(panel).not_to_be_visible()
    clear.press("Enter")
    expect(clear).to_have_count(0)
    expect(accordion).not_to_have_attribute("open", "")
    expect(search).to_have_value("another")
    expect(listing.locator(".row-name")).to_have_text(["another-synthetic.gpx"])
    summary.press("Enter")
    rating.click()
    search.clear()
    expect(listing.locator("summary")).to_have_count(0)
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    page.get_by_role("button", name="Lock vault").click()
    expect(page.get_by_role("status")).to_have_text("The TrackAtlas vault is locked.")
    expect(panel).to_have_count(0)
    page.get_by_label("Vault passphrase").fill("synthetic GPX filtering test")
    unlock_and_open_activities(page)
    expect(search).to_have_value("")
    expect(listing.locator(".row-name")).to_have_count(2)
    assert not unexpected


@pytest.mark.parametrize("width", [390, 1024])
def test_map_speed_slider_steps_and_normal_route_colors(chromium, width):
    page = chromium.new_page(viewport={"width": width, "height": 844}, has_touch=True)
    unexpected = serve_panel(page)
    page.add_init_script("""
        window.mapStrokes = [];
        const context = CanvasRenderingContext2D.prototype;
        const {clearRect, stroke} = context;
        const mapCanvas = () => document.querySelector("trackatlas-panel")
            ?.shadowRoot?.querySelector("canvas");
        context.clearRect = function (...args) {
            if (this.canvas === mapCanvas()) window.mapStrokes = [];
            return clearRect.apply(this, args);
        };
        context.stroke = function (...args) {
            if (this.canvas === mapCanvas()) window.mapStrokes.push(this.strokeStyle);
            return stroke.apply(this, args);
        };
    """)
    page.goto(f"{ORIGIN}/?locked&bulk")
    page.get_by_label("Vault passphrase").fill("synthetic map speed test")
    page.get_by_role("button", name="Unlock vault").click()
    expect(page.locator(".map-summary dd").first).to_have_text("2")
    track_color_visible = "(color) => window.mapStrokes.includes(color)"
    default_blue = "#2563eb"
    page.wait_for_function(track_color_visible, arg=default_blue)
    assert page.evaluate("window.speedBoundsRequests") == 0
    requests = page.evaluate("window.mapRequests")
    speed = page.get_by_role("button", name="Filter by speed")
    speed.click()
    popover = page.get_by_role("region", name="Speed", exact=True)
    minimum = popover.get_by_role("slider", name="Minimum speed")
    maximum = popover.get_by_role("slider", name="Maximum speed")
    # The fixture's fastest interval is 108 km/h.
    expect(maximum).to_have_value("110")
    assert page.evaluate("window.mapRequests") == requests
    assert page.evaluate("window.speedBoundsRequests") == 1
    minimum.press("End")
    minimum.press("ArrowLeft")
    expect(minimum).to_have_value("105")
    expect(speed.locator(".map-filter-count")).to_have_text("1")
    page.wait_for_function("JSON.stringify(window.lastMapSpeedRange) === '[105,110]'")
    page.wait_for_function(track_color_visible, arg=default_blue)
    assert page.evaluate("Object.keys(window.activityRoutes).length") == 2
    expect(page.locator(".map-summary dd").first).to_have_text("2")
    maximum.press("ArrowLeft")
    expect(maximum).to_have_value("105")
    page.wait_for_function("JSON.stringify(window.lastMapSpeedRange) === '[105,105]'")
    expect(page.get_by_text("No tracks match this speed range.")).to_be_visible()
    page.get_by_role("button", name="Clear all map filters").click()
    page.wait_for_function("window.lastMapSpeedRange == null")
    page.wait_for_function(track_color_visible, arg=default_blue)
    expect(speed.locator(".map-filter-count")).to_be_hidden()
    assert not unexpected


def test_opening_activity_outside_speed_filter_does_not_report_map_failure(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&mixedSpeeds")
    page.get_by_label("Vault passphrase").fill("synthetic speed filter test")
    page.get_by_role("button", name="Unlock vault").click()
    expect(page.locator(".map-summary dd").first).to_have_text("2")
    page.get_by_role("button", name="Filter by speed").click()
    minimum = page.get_by_role("slider", name="Minimum speed")
    minimum.press("End")
    minimum.press("ArrowLeft")
    expect(page.locator(".map-summary dd").first).to_have_text("1")
    page.get_by_role("button", name="Filter by speed").click()
    page.get_by_role("button", name="Activity list", exact=True).click()
    open_activity(page, "previously-imported.gpx")
    page.wait_for_function("() => window.mapFocusRequests.includes('seeded')")
    expect(page.get_by_text("Could not load the activity map.")).to_be_hidden()
    assert not unexpected


def test_add_category_repeats_creation_and_search_keeps_assignments(chromium):
    page = chromium.new_page(viewport={"width": 320, "height": 750}, has_touch=True)
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&metadata&assignmentSearch&equipmentLabels")
    page.get_by_label("Vault passphrase").fill("synthetic GPX category test")
    unlock_and_open_activities(page)
    open_classifications(page)
    start = page.get_by_role("button", name="Add category", exact=True)
    name = page.get_by_role("textbox", name="Name", exact=True)
    save = page.get_by_role("button", name="Save classification")
    for value in ("Synthetic orchard", "Synthetic river"):
        start.click()
        expect(name).to_have_value("")
        name.fill(value)
        save.click()
        expect(page.get_by_text("Classification saved.", exact=True)).to_be_visible()
    expect(name).to_have_count(0)

    page.get_by_role("button", name="Activity list", exact=True).click()
    open_activity(page, "previously-imported.gpx")
    edit = page.get_by_role("button", name="Edit activity", exact=True)
    edit.click()
    categories = page.get_by_role("group", name="Categories", exact=True)
    search = categories.get_by_role("searchbox", name="Find in this group")
    orchard = categories.get_by_role("button", name="Synthetic orchard")
    river = categories.get_by_role("button", name="Synthetic river")
    orchard.click()
    search.fill("river")
    expect(orchard).to_have_count(0)
    river.click()
    expect(categories.get_by_text("2 selected", exact=True)).to_have_count(0)
    equipment = page.get_by_role("group", name="Equipment", exact=True)
    expect(equipment.get_by_role("searchbox")).to_have_count(0)
    expect(equipment.get_by_role("button")).to_have_count(9)
    equipment.get_by_role("button", name="Synthetic gear 9", exact=True).click()
    expect(page.locator("#activity-editor .assignment-group > legend")).to_have_text(
        ["Categories", "Equipment", "Rating"]
    )
    page.get_by_role("button", name="Save activity").click()
    expect(page.get_by_text("Activity saved.", exact=True)).to_be_visible()
    expect(page.locator(".activity-detail-category > span")).to_have_text(
        ["Synthetic orchard", "Synthetic river"]
    )
    expect(page.locator(".activity-detail .detail-badges > span")).to_have_text(
        ["Synthetic gear 9"]
    )
    edit.click()
    expect(orchard).to_have_attribute("aria-pressed", "true")
    expect(river).to_have_attribute("aria-pressed", "true")
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    assert not unexpected


@pytest.mark.parametrize(
    ("width", "split", "reduced_motion"),
    [
        (320, False, "no-preference"),
        (1440, True, "no-preference"),
        (2160, True, "reduce"),
    ],
)
def test_activity_workspace_navigation_and_detail_layout(
    chromium, width, split, reduced_motion
):
    page = chromium.new_page(
        viewport={"width": width, "height": 800},
        has_touch=not split,
        reduced_motion=reduced_motion,
    )
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk")
    page.get_by_label("Vault passphrase").fill("synthetic GPX layout test")
    unlock_and_open_activities(page)
    activity_list = page.get_by_role("list", name="Imported GPX/TCX/FIT files")
    activities = page.get_by_role("button", name="Activity list", exact=True)
    drawer = page.locator("#activity-drawer")
    list_drawer_width = min(470, width - 24)
    detail_drawer_width = min(1040, width - (24 if width <= 600 else 40))
    expect(drawer).to_have_css("width", f"{list_drawer_width}px")
    expect(drawer).to_have_css("transition-duration", "0s")
    expect(activities).to_have_attribute("aria-expanded", "true")
    expect(activity_list).to_be_visible()
    detail_card = page.locator(".activity-detail")
    expect(detail_card).to_be_hidden()
    full_list = activity_list.bounding_box()
    full_index = page.locator(".activity-index").bounding_box()
    grid_box = page.locator(".activity-grid").bounding_box()
    assert full_list and grid_box and full_list["width"] > grid_box["width"] * 0.8
    expect(page.get_by_label("GPX/TCX/FIT/ZIP files", exact=True)).not_to_be_visible()
    expect(page.get_by_role("button", name="Edit activity", exact=True)).to_have_count(
        0
    )

    row = page.get_by_role(
        "button", name="View activity another-synthetic.gpx", exact=True
    )
    open_activity(page, "another-synthetic.gpx")
    expect(drawer).to_have_css("width", f"{detail_drawer_width}px")
    heading = page.get_by_role("heading", name="another-synthetic.gpx", exact=True)
    expect(heading).to_be_focused()
    detail = page.get_by_role("region", name="another-synthetic.gpx")
    expect(detail.locator("header")).to_have_css("padding-top", "12px")
    expect(detail.locator(".activity-detail-category")).to_be_visible()
    expect(detail.locator(".activity-detail-date")).to_be_visible()
    expect(detail.get_by_role("img", name="5 out of 5 stars")).to_have_text("★★★★★")
    expect(detail.locator(".detail-data dt")).to_have_text(
        ["Equipment", "Tags", "Rating", "Original file"]
    )
    expect(
        detail.get_by_role("button", name="Download GPX", exact=True)
    ).to_be_visible()
    if split:
        expect(activity_list).to_be_visible()
        assert activity_list.bounding_box()["x"] < detail.bounding_box()["x"]
        index_box = page.locator(".activity-index").bounding_box()
        assert index_box["width"] == pytest.approx(full_index["width"], abs=1)
        row.click()
        expect(detail_card).to_be_hidden()
        expect(row).to_be_focused()
        expect(row).to_have_attribute("aria-expanded", "false")
        expect(drawer).to_have_css("width", f"{list_drawer_width}px")
        row.click()
        expect(detail).to_be_visible()
    else:
        expect(activity_list).to_have_count(0)
    page.get_by_role("button", name="Edit activity", exact=True).click()
    editor_name = page.get_by_label("Activity name", exact=True)
    editor_name.fill("Unsaved synthetic edit")
    close_details = detail.get_by_role("button", name="Close activity details")
    expect(close_details).to_have_text("×")
    close_details.click()
    expect(editor_name).to_have_count(0)
    expect(row).to_be_focused()
    expect(detail_card).to_be_hidden()
    expect(drawer).to_have_css("width", f"{list_drawer_width}px")
    restored_list = activity_list.bounding_box()
    assert restored_list and restored_list["width"] == full_list["width"]

    open_classifications(page)
    expect(activity_list).to_have_count(0)
    classifications = page.get_by_role("region", name="Classifications")
    expect(
        page.locator("#activity-drawer").get_by_role(
            "button", name="Activities", exact=True
        )
    ).to_have_count(0)
    expect(
        page.locator("#activity-drawer").get_by_role(
            "button", name="Integration settings", exact=True
        )
    ).to_have_count(0)
    expect(classifications.get_by_role("button", name="Add category")).to_be_visible()
    expect(classifications.get_by_role("button", name="Equipment")).to_be_visible()
    expect(classifications.get_by_role("button", name="Tags")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    activities.click()
    expect(activity_list).to_be_visible()
    open_activity(page, "another-synthetic.gpx")
    page.get_by_role("button", name="Lock vault").click()
    expect(page.get_by_role("status")).to_have_text("The TrackAtlas vault is locked.")
    expect(heading).to_have_count(0)
    assert not unexpected


@pytest.mark.parametrize(
    ("width", "tcx"),
    [
        (940, False),
        (1034, False),
        (1280, False),
        (1440, False),
        (1920, False),
        (2560, False),
        (940, True),
        (1440, True),
    ],
)
def test_activity_list_and_toolbar_keep_width_with_details_open(chromium, width, tcx):
    page = chromium.new_page(
        viewport={"width": width, "height": 900}, reduced_motion="reduce"
    )
    unexpected = serve_panel(page)
    tcx_fixture = "&tcxDownload&elevation" if tcx else ""
    filename = "previously-imported.TCX" if tcx else "previously-imported.gpx"
    page.goto(f"{ORIGIN}/?locked&bulk&language=fi{tcx_fixture}")
    page.get_by_label("Holvin tunnuslause").fill("synthetic activity layout test")
    page.get_by_role("button", name="Avaa holvin lukitus").click()
    page.get_by_role("button", name="Aktiviteettiluettelo", exact=True).click()
    page.get_by_role("checkbox", name=f"Valitse aktiviteetti {filename}").check()
    index = page.locator(".activity-index")
    before_width = index.bounding_box()["width"]
    toolbar = page.locator(".list-toolbar")
    buttons = toolbar.locator("button")
    before = buttons.evaluate_all(
        "buttons => buttons.map(button => button.getBoundingClientRect().width)"
    )
    assert toolbar.evaluate("element => element.scrollWidth <= element.clientWidth")

    page.get_by_role(
        "button", name=f"Näytä aktiviteetti {filename}", exact=True
    ).click()
    expect(page.locator(".activity-detail")).to_be_visible()
    expect(index).to_be_visible()
    assert index.bounding_box()["width"] == pytest.approx(before_width, abs=1)
    after = buttons.evaluate_all(
        "buttons => buttons.map(button => button.getBoundingClientRect().width)"
    )
    assert after == pytest.approx(before, abs=1)
    assert toolbar.evaluate("element => element.scrollWidth <= element.clientWidth")
    assert index.evaluate("element => element.scrollWidth <= element.clientWidth")
    assert page.locator(".activity-detail").evaluate(
        "element => element.scrollWidth <= element.clientWidth"
    )
    if tcx and width >= 1440:
        details = page.locator(".activity-detail")
        assert details.bounding_box()["width"] == pytest.approx(840, abs=1)
        columns = details.locator('[data-metric-row="overview"]').evaluate(
            "grid => getComputedStyle(grid).gridTemplateColumns.split(' ').length"
        )
        assert columns == 6
        expect(details.locator("svg[data-compact-profile]")).to_have_count(5)
    elif width >= 1034:
        assert page.locator(".activity-detail").bounding_box()["width"] >= 500
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    assert not unexpected


@pytest.mark.parametrize("width", [1280, 1440, 1920, 2560])
def test_activity_drawer_expands_for_details_within_viewport(chromium, width):
    page = chromium.new_page(
        viewport={"width": width, "height": 844}, reduced_motion="reduce"
    )
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk")
    page.get_by_label("Vault passphrase").fill("synthetic desktop drawer sizing test")
    unlock_and_open_activities(page)
    drawer = page.locator("#activity-drawer")
    width_limit = min(1000, width / 2)

    drawer_box = drawer.bounding_box()
    assert drawer_box and drawer_box["width"] <= width_limit
    open_activity(page, "another-synthetic.gpx")
    detail_box = drawer.bounding_box()
    assert detail_box and detail_box["width"] > drawer_box["width"]
    assert detail_box["width"] <= width - 24
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    assert not unexpected


def test_activity_drawer_keeps_header_padding_when_opened_from_scrolled_results(
    chromium,
):
    page = chromium.new_page(viewport={"width": 1440, "height": 600})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&mapLibrary")
    page.get_by_label("Vault passphrase").fill("synthetic activity header test")
    unlock_and_open_activities(page)
    drawer = page.locator("#activity-drawer")
    header = drawer.locator(".drawer-header")
    title = header.get_by_role("heading", name="Imported GPX/TCX/FIT files")
    initial_top = title.bounding_box()["y"] - drawer.bounding_box()["y"]
    drawer.get_by_role("searchbox", name="Search activity names").fill("synthetic-map-")
    index = drawer.locator(".activity-index")
    row = drawer.locator(".activity-row").nth(20)
    row.scroll_into_view_if_needed()
    assert index.evaluate("index => index.scrollTop") > 0
    assert drawer.evaluate("drawer => drawer.scrollTop") == 0
    assert title.bounding_box()["y"] - drawer.bounding_box()["y"] == pytest.approx(
        initial_top, abs=1
    )
    row.click()
    expect(drawer).to_have_css("width", "1040px")
    expect(header).to_have_css("padding-top", "16px")
    assert title.bounding_box()["y"] - drawer.bounding_box()["y"] == pytest.approx(
        initial_top, abs=1
    )
    assert not unexpected


@pytest.mark.parametrize(("width", "height"), [(390, 844), (844, 390), (1440, 900)])
def test_activity_controls_remain_available_when_list_is_scrolled(
    chromium, width, height
):
    page = chromium.new_page(viewport={"width": width, "height": height})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&mapLibrary=66")
    page.get_by_label("Vault passphrase").fill("synthetic sticky controls test")
    unlock_and_open_activities(page)
    drawer = page.locator("#activity-drawer")
    controls = drawer.locator(".activity-list-controls")
    expect(page.locator(".map-summary dl dd").first).to_have_text("68")
    selection = page.get_by_role(
        "checkbox", name="Select activity previously-imported.gpx"
    )
    selection.scroll_into_view_if_needed()
    selection.check()
    expect(controls.get_by_role("button", name="Create poster")).to_be_visible()
    page.wait_for_function(
        """() => {
          const index = document.querySelector("trackatlas-panel").shadowRoot
            .querySelector(".activity-index");
          return index.scrollHeight > index.clientHeight;
        }"""
    )
    index = drawer.locator(".activity-index")
    index.evaluate("element => { element.scrollTop = 800; }")
    geometry = page.wait_for_function(
        """() => {
          const drawer = document.querySelector("trackatlas-panel").shadowRoot
            .querySelector("#activity-drawer");
          const index = drawer.querySelector(".activity-index");
          const indexBox = index.getBoundingClientRect();
          const controls = drawer.querySelector(".activity-list-controls")
            .getBoundingClientRect();
          if (index.scrollTop <= 0 || Math.abs(controls.top - indexBox.top) > 2) {
            return false;
          }
          return {
            scrollTop: index.scrollTop, indexTop: indexBox.top,
            controlsTop: controls.top, controlsBottom: controls.bottom,
            drawerBottom: drawer.getBoundingClientRect().bottom
          };
        }"""
    ).json_value()
    assert geometry["scrollTop"] > 0
    assert geometry["controlsTop"] == pytest.approx(geometry["indexTop"], abs=2)
    assert geometry["controlsBottom"] < geometry["drawerBottom"]
    search = controls.get_by_role("searchbox", name="Search activity names")
    search.fill("synthetic-map-")
    expect(search).to_have_value("synthetic-map-")
    drawer.locator("#activity-filter-heading").click()
    if height <= 844:
        assert controls.evaluate(
            "element => element.scrollHeight > element.clientHeight"
        )
    drawer.locator("#activity-filter-heading").click()
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    assert not unexpected


@pytest.mark.parametrize("width", [390, 1440])
def test_map_summary_reports_missing_measurement_coverage(chromium, width):
    page = chromium.new_page(viewport={"width": width, "height": 900})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk")
    page.get_by_label("Vault passphrase").fill("synthetic summary coverage")
    page.get_by_role("button", name="Unlock vault", exact=True).click()
    summary = page.locator(".map-summary")
    expect(summary.locator("dd")).to_have_text(["2", "1 km (1/2)", "1 min (1/2)"])

    page.get_by_role("button", name="Filter by rating").click()
    page.get_by_role("slider", name="Lowest rating").press("End")
    expect(summary.locator("dd")).to_have_text(["1", "1 km", "1 min"])
    assert not unexpected


@pytest.mark.parametrize("language", ["en", "fi-FI"])
def test_map_summary_reports_when_all_measurements_are_missing(chromium, language):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&delayFiles&language={language}")
    page.locator('#vault-entry input[type="password"]').fill(
        "synthetic missing summary"
    )
    page.get_by_role(
        "button",
        name="Avaa holvin lukitus" if language == "fi-FI" else "Unlock vault",
        exact=True,
    ).click()
    unknown = "Tuntematon" if language == "fi-FI" else "Unknown"
    expect(page.locator(".map-summary dd")).to_have_text(
        ["1", f"{unknown} (0/1)", f"{unknown} (0/1)"]
    )
    assert not unexpected


def test_map_opens_after_unlock_and_reuses_activity_filters(chromium):
    page = chromium.new_page(viewport={"width": 1440, "height": 900})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&mapLibrary")
    page.get_by_label("Vault passphrase").fill("synthetic map workspace test")
    page.get_by_role("button", name="Unlock vault").click()
    track_map = page.get_by_role("region", name="Activity map")
    launcher = page.get_by_role("button", name="Activity list", exact=True)
    activities = page.get_by_role("list", name="Imported GPX/TCX/FIT files")
    summary = track_map.locator(".map-summary")
    expect(summary.get_by_text("Location", exact=True)).to_be_visible()
    expect(summary.get_by_text("0 · 0", exact=True)).to_be_visible()
    expect(summary.locator("dt")).to_have_text(["Activities", "Distance", "Elapsed"])
    expect(summary.locator("dd")).to_have_text(["51", "16 km (50/51)", "1 min (1/51)"])
    brand_card = track_map.locator(".brand-card")
    expect(brand_card.get_by_role("heading", name="TrackAtlas")).to_be_visible()
    expect(brand_card).to_have_text("TrackAtlas")
    heading_box = brand_card.get_by_role("heading", name="TrackAtlas").bounding_box()
    logo_box = brand_card.bounding_box()
    import_box = track_map.get_by_role(
        "button", name="Import GPX/TCX/FIT/ZIP"
    ).bounding_box()
    map_box = track_map.bounding_box()
    icon_box = brand_card.locator(".brand-icon").bounding_box()
    assert logo_box and import_box and map_box and heading_box and icon_box
    assert logo_box["height"] > 54
    assert logo_box["height"] - icon_box["height"] <= 2
    assert icon_box["x"] - logo_box["x"] <= 1
    assert (
        abs(
            logo_box["y"]
            + logo_box["height"] / 2
            - heading_box["y"]
            - heading_box["height"] / 2
        )
        < 2
    )
    assert map_box["y"] == 0
    assert logo_box["x"] < import_box["x"]
    assert (
        abs(
            logo_box["y"]
            + logo_box["height"] / 2
            - import_box["y"]
            - import_box["height"] / 2
        )
        < 2
    )
    expect(launcher).to_be_focused()
    lock = track_map.get_by_role("button", name="Lock vault", exact=True)
    expect(lock.locator("svg")).to_be_visible()
    lock_box = lock.bounding_box()
    launcher_box = launcher.bounding_box()
    assert lock_box and launcher_box
    assert lock_box["x"] > launcher_box["x"]
    assert abs(lock_box["y"] - launcher_box["y"]) < 2
    expect(activities).to_have_count(0)
    expect(summary.locator("dd")).to_have_text(["51", "16 km (50/51)", "1 min (1/51)"])
    launcher.click()
    expect(activities.locator(".activity-row")).to_have_count(51)
    expect(page.get_by_role("button", name="Next page")).to_have_count(0)
    activities.locator('details[data-period=""] > summary').click()
    expect(
        activities.get_by_role("button", name="View activity another-synthetic.gpx")
    ).to_be_visible()
    expect(summary.locator("dd")).to_have_text(["51", "16 km (50/51)", "1 min (1/51)"])
    page.wait_for_function("window.mapDetails.at(-1)?.length === 4")
    map_requests = page.evaluate("window.mapRequests")
    page.get_by_role("button", name="Close panel").click()
    open_import(page)
    page.get_by_role("button", name="Close panel").click()
    launcher.click()
    expect(activities).to_be_visible()
    page.get_by_role("button", name="Close panel").click()
    assert page.evaluate("window.mapRequests") == map_requests

    rating_button = page.get_by_role("button", name="Filter by rating")
    rating_button.click()
    expect(rating_button).to_have_attribute("aria-expanded", "true")
    expect(
        page.locator(".map-filter-popover").get_by_role("heading", name="Rating")
    ).to_be_visible()
    expect(activities).to_have_count(0)
    minimum = page.get_by_role("slider", name="Lowest rating")
    expect(minimum).to_have_value("0")
    expect(page.locator(".map-filter-range output .rating-stars")).to_have_text(
        ["☆☆☆☆☆", "★★★★★"]
    )
    expect(page.locator(".map-range-track input")).to_have_count(2)
    expect(page.locator(".map-filter-popover").get_by_role("button")).to_have_count(1)
    broom = page.get_by_role("button", name="Clear all map filters", exact=True)
    expect(broom).to_have_count(0)
    minimum.press("End")
    expect(summary.locator("dd")).to_have_text(["1", "1 km", "1 min"])
    expect(rating_button.locator(".map-filter-count")).to_have_text("1")
    expect(broom).to_be_visible()
    minimum.press("Escape")
    expect(minimum).to_have_count(0)
    expect(activities).to_have_count(0)

    heatmap = page.get_by_role("button", name="Heatmap", exact=True)
    heatmap.click()
    expect(heatmap).to_have_attribute("aria-pressed", "true")
    expect(track_map.get_by_text("Overlapping tracks", exact=False)).to_be_visible()
    expect(summary.locator("dd")).to_have_text(["1", "1 km", "1 min"])
    routes = page.get_by_role("button", name="Routes", exact=True)
    routes.click()
    expect(routes).to_have_attribute("aria-pressed", "true")
    expect(track_map.get_by_text("Overlapping tracks", exact=False)).not_to_be_visible()
    broom.click()
    expect(summary.locator("dd")).to_have_text(["51", "16 km (50/51)", "1 min (1/51)"])
    expect(broom).to_have_count(0)

    page.set_viewport_size({"width": 320, "height": 568})
    card_box = summary.bounding_box()
    zoom_box = track_map.get_by_role("button", name="Zoom in").bounding_box()
    assert card_box and zoom_box
    assert card_box["x"] + card_box["width"] < zoom_box["x"]

    page.get_by_role("button", name="Import GPX/TCX/FIT/ZIP").click()
    expect(page.get_by_role("button", name="Browse files")).to_be_visible()
    page.get_by_role("button", name="Lock vault").click()
    expect(track_map).to_have_count(0)
    assert page.locator("canvas").evaluate("(canvas) => canvas.width") == 0
    assert not unexpected


def test_reopening_activity_list_refreshes_shared_map_filters(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&liveFilters")
    page.get_by_label("Vault passphrase").fill("synthetic reopened filter test")
    unlock_and_open_activities(page)
    listing = page.get_by_role("list", name="Imported GPX/TCX/FIT files")
    expect(listing.locator(".row-name")).to_have_count(2)

    page.get_by_role("button", name="Close panel", exact=True).click()
    page.get_by_role("button", name="Filter by category", exact=True).click()
    page.locator(".map-filter-popover").get_by_role(
        "button", name="Synthetic hills", exact=True
    ).click()
    page.wait_for_function(
        "JSON.stringify(window.lastMapActivityIds) === '[\"other\"]'"
    )
    expect(listing).not_to_be_visible()

    page.get_by_role("button", name="Activity list", exact=True).click()
    expect(listing.locator(".row-name")).to_have_text(["another-synthetic.gpx"])
    page.wait_for_function(
        "JSON.stringify(window.lastMapFilters) === "
        "JSON.stringify(window.lastListFilters) && "
        "JSON.stringify(window.lastMapActivityIds) === "
        "JSON.stringify(window.lastListActivityIds)"
    )
    assert not unexpected


@pytest.mark.parametrize("width", [320, 390, 1024])
@pytest.mark.parametrize("dark", [False, True])
def test_basemap_consent_stays_above_resizing_summary(chromium, width, dark):
    page = chromium.new_page(viewport={"width": width, "height": 800})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&longSummary")
    if dark:
        page.locator("trackatlas-panel").evaluate(
            """panel => {
              panel.style.setProperty("--card-background-color", "#202020");
              panel.style.setProperty("--primary-text-color", "#ffffff");
            }"""
        )
    page.get_by_label("Vault passphrase").fill("synthetic passphrase")
    page.get_by_role("button", name="Unlock vault").click()
    consent = page.locator(".basemap-consent")
    summary = page.locator(".map-summary")
    expect(consent).to_be_visible()
    expect(summary.locator("dd")).to_have_text(
        ["2", "16,809 km (1/2)", "12 days 16 hr 16 min (1/2)"]
    )

    def assert_spacing():
        consent_box = consent.bounding_box()
        summary_box = summary.bounding_box()
        assert summary_box["y"] - (consent_box["y"] + consent_box["height"]) >= 12
        assert consent_box["x"] >= 0
        assert consent_box["x"] + consent_box["width"] <= width
        assert consent_box["width"] >= min(300, width - 24)

    assert_spacing()
    page.get_by_role("button", name="Zoom in").click()
    summary.locator(".map-status").evaluate(
        "(element) => { element.textContent = 'Synthetic status '.repeat(30); }"
    )
    assert_spacing()
    colors = consent.evaluate(
        """element => {
          const color = getComputedStyle(element).backgroundColor;
          const canvas = document.createElement("canvas");
          canvas.width = canvas.height = 1;
          const context = canvas.getContext("2d");
          context.fillStyle = color;
          context.fillRect(0, 0, 1, 1);
          return [...context.getImageData(0, 0, 1, 1).data];
        }"""
    )
    assert colors[0] > colors[1] and colors[0] > colors[2]
    if not dark:
        assert colors[1] >= 220 and colors[2] >= 220
    assert not unexpected


def test_basemap_requests_tiles_only_after_explicit_consent(chromium):
    page = chromium.new_page(viewport={"width": 390, "height": 844})
    tile_requests = []
    unexpected = serve_panel(page, tile_requests)
    page.goto(f"{ORIGIN}/?locked&bulk&longSummary")
    assert not tile_requests
    page.get_by_label("Vault passphrase").fill("synthetic basemap workspace test")
    page.get_by_role("button", name="Unlock vault").click()
    track_map = page.get_by_role("region", name="Activity map")
    summary = track_map.locator(".map-summary")
    expect(summary.locator("dd")).to_have_text(
        ["2", "16,809 km (1/2)", "12 days 16 hr 16 min (1/2)"]
    )
    assert summary.locator("dd").evaluate_all(
        "values => values.every(value => value.scrollWidth <= value.clientWidth)"
    )

    center_pixel = """() => {
        const panel = document.querySelector("trackatlas-panel");
        const canvas = panel.shadowRoot.querySelector("canvas");
        if (!canvas.width) return 0;
        const center = canvas.getContext("2d").getImageData(
            canvas.width / 2, canvas.height / 2, 1, 1
        );
        return center.data[3];
    }"""
    assert page.evaluate(center_pixel) > 0
    page.mouse.move(190, 350)
    page.mouse.down()
    page.mouse.move(290, 350, steps=4)
    page.mouse.up()
    page.wait_for_function(f"() => ({center_pixel})() === 0")
    summary.get_by_role("button", name="Center map on home").click()
    assert page.evaluate(center_pixel) > 0

    consent = page.locator(".basemap-consent")
    enable = consent.get_by_role("button", name="Enable OpenStreetMap")
    zoom_controls = page.locator(".map-zoom")
    reset = zoom_controls.get_by_role("button", name="Reset map view")
    expect(reset).to_be_visible()
    expect(
        consent.get_by_text("OpenStreetMap receives your IP address", exact=False)
    ).to_be_visible()
    assert not tile_requests

    with page.expect_request(
        lambda request: urlsplit(request.url).netloc == "tile.openstreetmap.org"
    ):
        enable.click()
    expect(consent).not_to_be_visible()
    attribution = page.get_by_role("link", name="© OpenStreetMap contributors")
    expect(attribution).to_be_visible()
    expect(reset).to_have_count(0)
    expect(zoom_controls.get_by_role("button", name="Zoom in")).to_be_visible()
    expect(zoom_controls.get_by_role("button", name="Zoom out")).to_be_visible()
    expect(attribution).to_have_attribute(
        "href", "https://www.openstreetmap.org/copyright"
    )
    for request in tile_requests:
        assert re.fullmatch(
            r"https://tile\.openstreetmap\.org/\d+/\d+/\d+\.png", request.url
        )
        assert request.method == "GET"
        assert request.post_data is None
        assert request.header_value("referer") == f"{ORIGIN}/"

    page.get_by_role("button", name="Heatmap", exact=True).click()
    expect(page.get_by_text("Overlapping tracks", exact=False)).to_be_visible()
    expect(attribution).to_be_visible()

    page.get_by_role("button", name="Activity list").click()
    page.get_by_role("button", name="Lock vault").click()
    expect(attribution).not_to_be_visible()
    expect(page.locator(".map-tiles img")).to_have_count(0)
    expect(page.get_by_role("status")).to_have_text("The TrackAtlas vault is locked.")
    assert page.locator("canvas").evaluate("(canvas) => canvas.width") == 0
    page.get_by_label("Vault passphrase").fill("synthetic basemap workspace test")
    page.get_by_role("button", name="Unlock vault").click()
    expect(attribution).to_be_visible()
    expect(consent).not_to_be_visible()

    page.get_by_role("button", name="Activity list").click()
    page.get_by_role("button", name="Integration settings").click()
    page.get_by_role("button", name="Revoke OpenStreetMap consent").click()
    expect(attribution).not_to_be_visible()
    page.get_by_role("button", name="Close panel").click()
    expect(enable).to_be_visible()
    expect(reset).to_be_visible()
    expect(page.locator(".map-tiles img")).to_have_count(0)
    count = len(tile_requests)
    page.get_by_role("button", name="Zoom in").click()
    assert len(tile_requests) == count
    page.goto(f"{ORIGIN}/?locked&bulk&osmAllowed")
    count = len(tile_requests)
    expect(attribution).not_to_be_visible()
    assert len(tile_requests) == count
    page.get_by_label("Vault passphrase").fill("synthetic basemap workspace test")
    page.get_by_role("button", name="Unlock vault").click()
    expect(attribution).to_be_visible()
    expect(consent).not_to_be_visible()
    assert not unexpected


def test_map_filter_fits_matching_routes_and_keeps_empty_view(chromium):
    page = chromium.new_page(viewport={"width": 1000, "height": 800})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&farTrack")
    page.get_by_label("Vault passphrase").fill("synthetic map filter test")
    page.get_by_role("button", name="Unlock vault").click()
    count = page.locator(".map-summary dd").first
    expect(count).to_have_text("2")
    page.wait_for_function("() => window.mapDetails.some(Boolean)")
    initial = page.evaluate("window.mapDetails.filter(Boolean).at(-1)")
    page.get_by_role("button", name="Filter by rating").click()
    page.get_by_role("slider", name="Lowest rating").press("End")
    expect(count).to_have_text("1")
    page.wait_for_function(
        """initial => window.mapDetails.at(-1)?.[2] < initial[2] / 5
            && window.mapDetails.at(-2) === null""",
        arg=initial,
    )

    center = page.locator(".map-summary-home strong").inner_text()
    page.get_by_role("button", name="Filter by category").click()
    popover = page.locator(".map-filter-popover")
    # The five-star synthetic activity has no category.
    popover.get_by_role("button", name="Synthetic hills").click()
    expect(count).to_have_text("0")
    expect(page.locator(".map-summary-home strong")).to_have_text(center)
    assert not unexpected


@pytest.mark.parametrize("mode", ["Routes", "Heatmap"])
def test_touch_pinch_zooms_history_map_without_opening_activity(chromium, mode):
    page = chromium.new_page(
        viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True
    )
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&farTrack")
    page.get_by_label("Vault passphrase").fill("synthetic pinch test")
    page.get_by_role("button", name="Unlock vault").click()
    # Wait for the initial routes result before switching modes. A pending
    # restore can otherwise replace the canvas during the touch gesture.
    expect(page.locator(".map-summary dd").first).to_have_text("2")
    page.wait_for_function("window.mapDetails.at(-1)?.length === 4")
    if mode == "Heatmap":
        requests = page.evaluate("window.mapRequests")
        page.get_by_role("button", name=mode, exact=True).click()
        expect(page.locator(".map-heat-legend")).to_be_visible()
        page.wait_for_function(
            "count => window.mapRequests > count "
            "&& window.mapDetails.at(-1)?.length === 4",
            arg=requests,
        )
    expect(page.get_by_role("button", name=mode, exact=True)).to_have_attribute(
        "aria-pressed", "true"
    )
    expect(page.locator(".map-status")).to_have_text("")
    initial = page.evaluate("window.mapDetails.at(-1)[2]")
    # The heatmap's taller summary and basemap consent controls may cover
    # fixed screen coordinates. Find an actual unobstructed canvas row for
    # all four touch positions, without dismissing or hiding controls.
    canvas = page.locator(".map-surface > canvas")
    y = canvas.evaluate(
        """canvas => {
            const rect = canvas.getBoundingClientRect();
            const root = canvas.getRootNode();
            for (const fraction of [.45, .40, .35, .30, .25, .50, .55]) {
                const y = Math.round(rect.top + rect.height * fraction);
                if ([75, 155, 235, 315].every(x =>
                    root.elementFromPoint(x, y) === canvas)) return y;
            }
            return null;
        }"""
    )
    assert y is not None, "No unobstructed map surface for the two-finger gesture"
    client = page.context.new_cdp_session(page)
    client.send(
        "Input.dispatchTouchEvent",
        {
            "type": "touchStart",
            "touchPoints": [
                {"x": 155, "y": y, "id": 1},
                {"x": 235, "y": y, "id": 2},
            ],
        },
    )
    client.send(
        "Input.dispatchTouchEvent",
        {
            "type": "touchMove",
            "touchPoints": [
                {"x": 75, "y": y, "id": 1},
                {"x": 315, "y": y, "id": 2},
            ],
        },
    )
    client.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    page.wait_for_function(
        "initial => window.mapDetails.filter(Boolean).at(-1)[2] < initial * 0.75",
        arg=initial,
    )
    detail = page.get_by_role("dialog", name="previously-imported.gpx")
    expect(detail).not_to_be_visible()
    assert not unexpected


def test_wheel_zoom_reveals_tracks_and_heat_beyond_the_starting_radius(chromium):
    page = chromium.new_page(viewport={"width": 800, "height": 800})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&farTrack&notesFixture")
    page.get_by_label("Vault passphrase").fill("synthetic distant track test")
    page.get_by_role("button", name="Unlock vault").click()
    expect(page.locator(".map-summary dd").first).to_have_text("2")
    far_overlay = """() => {
        const panel = document.querySelector("trackatlas-panel");
        const canvas = panel.shadowRoot.querySelector("canvas");
        const scale = canvas.width / canvas.clientWidth;
        const data = canvas.getContext("2d").getImageData(
            500 * scale, 370 * scale, 250 * scale, 60 * scale
        ).data;
        return data.some((value, index) => index % 4 === 3 && value > 0);
    }"""
    assert not page.evaluate(far_overlay)
    page.mouse.move(400, 400)
    page.mouse.wheel(0, 300)
    page.mouse.wheel(0, 300)
    page.wait_for_function(far_overlay)

    detail = page.get_by_role("dialog", name="previously-imported.gpx")
    page.mouse.click(603, 405)
    expect(detail).not_to_be_visible()
    pixel = """([x, y]) => {
        const panel = document.querySelector("trackatlas-panel");
        const canvas = panel.shadowRoot.querySelector("canvas");
        const scale = canvas.width / canvas.clientWidth;
        const context = canvas.getContext("2d");
        const pixel = context.getImageData(x * scale, y * scale, 1, 1);
        return Array.from(pixel.data);
    }"""
    route_color = page.evaluate(pixel, [603, 400])
    canvas = page.locator(".map-surface canvas")
    page.mouse.move(603, 400)
    expect(canvas).to_have_css("cursor", "pointer")
    page.mouse.move(100, 400)
    expect(canvas).to_have_css("cursor", "grab")
    page.mouse.click(603, 400)
    expect(detail).to_be_visible()
    page.wait_for_function(
        """() => {
            const location = document.querySelector("trackatlas-panel").shadowRoot
                .querySelector(".map-summary-home strong").textContent;
            return Number(location.split("·")[1]) > 6;
        }"""
    )
    assert page.evaluate("window.mapFocusRequests") == ["seeded"]
    popup = detail.bounding_box()
    assert popup
    fitted_x = popup["x"] / 2
    expect(detail.locator(".detail-notes dd")).to_have_text(
        "Synthetic note\n<b>Not markup</b>"
    )
    expect(detail.locator(".detail-notes b")).to_have_count(0)
    expect(detail.locator("[data-speed=average]")).to_have_text("57.2 km/h")
    expect(detail.locator("[data-speed=top]")).to_have_text("100.1 km/h")
    page.wait_for_function(
        "document.querySelector('trackatlas-panel').shadowRoot.querySelector('.speed-gradient-legend')"
    )
    gradient = detail.locator(".speed-gradient-bar")
    gradient.focus()
    expect(gradient).to_have_attribute(
        "aria-valuetext", "Track speed is 1x times the moving average"
    )
    bounds = gradient.bounding_box()
    assert bounds
    page.mouse.move(
        bounds["x"] + bounds["width"] * 0.625,
        bounds["y"] + bounds["height"] / 2,
    )
    expect(gradient).to_have_attribute(
        "aria-valuetext", "Track speed is 1.5x times the moving average"
    )
    assert page.evaluate(pixel, [fitted_x, 400]) == [27, 138, 42, 255]
    expect(detail.locator(".activity-detail-category")).to_have_text("Uncategorized")
    expect(detail.locator(".activity-detail-date")).to_have_text("2.1.2024")
    expect(detail.locator(".activity-detail-date")).to_have_attribute(
        "datetime", "2024-01-02"
    )
    expect(detail.locator(".detail-data dt").first).to_have_text("Equipment")
    expect(detail.locator(".detail-data > dl:nth-child(2) dt")).to_have_text(
        ["Rating", "Original file"]
    )
    expect(detail.get_by_text("Date from GPX/TCX/FIT", exact=True)).to_have_count(0)
    expect(detail.get_by_role("button", name="Edit activity")).to_be_visible()
    expect(
        page.get_by_role("list", name="Imported GPX/TCX/FIT files")
    ).not_to_be_visible()
    expect(page.get_by_role("navigation", name="TrackAtlas views")).not_to_be_visible()
    expect(page.get_by_role("button", name="View selected activity")).to_have_count(0)
    page.mouse.click(100, 500)
    expect(detail).not_to_be_visible()
    assert page.evaluate(pixel, [fitted_x, 400]) == route_color
    page.mouse.click(fitted_x, 400)
    expect(detail).to_be_visible()
    detail.get_by_role("button", name="Close activity details").click()
    expect(detail).not_to_be_visible()
    page.get_by_role("button", name="Integration settings").click()
    open_settings_section(page, "Map settings")
    expect(page.get_by_role("form", name="Selected track")).to_have_count(0)
    page.get_by_role("button", name="Close panel").click()
    page.mouse.click(fitted_x, 400)
    expect(detail).to_be_visible()
    assert page.evaluate(pixel, [fitted_x, 400]) == [27, 138, 42, 255]
    detail.get_by_role("button", name="Close activity details").click()

    page.get_by_role("button", name="Reset map view").click()
    page.mouse.move(400, 400)
    page.mouse.wheel(0, 300)
    page.mouse.wheel(0, 300)
    page.get_by_role("button", name="Heatmap", exact=True).click()
    expect(page.get_by_text("Overlapping tracks", exact=False)).to_be_visible()
    assert page.evaluate(far_overlay)
    page.get_by_role("button", name="Reset map view").click()
    assert not page.evaluate(far_overlay)
    assert not unexpected


def test_selected_speed_colors_follow_the_rendered_road_geometry(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(ORIGIN)
    colors = page.evaluate(
        """async () => {
          const {ActivityMap} = await import(
            "/trackatlas-assets/test-version/activity-map.js");
          const canvas = document.createElement("canvas");
          canvas.style.cssText = "width:320px;height:240px;display:block";
          const tiles = document.createElement("div");
          const attribution = document.createElement("small");
          document.body.append(canvas, tiles, attribution);
          const map = new ActivityMap(canvas, tiles, attribution, () => {}, () => {});
          map.setFraming(0.2, false);
          map.setRoutes({ride: [[[0, -0.002], [0, 0.002]]]}, [0, 0]);
          map.resetView();
          map.selectRoute("ride");
          map.setSpeedGradient("ride", [[-0.0004, -0.002, -0.0004, 0.002, 2, 70]]);
          const pixel = (x, y) => Array.from(canvas.getContext("2d").getImageData(
            Math.round(x * devicePixelRatio), Math.round(y * devicePixelRatio), 1, 1
          ).data);
          const first = [pixel(200, 120), pixel(200, 147)];
          // Viewport geometry can arrive after the activity's speed analysis.
          map.setRoutes({ride: [[[0.0001, -0.002], [0.0001, 0.002]]]}, [0, 0]);
          const refreshed = [pixel(200, 113), pixel(200, 147)];
          map.disconnect();
          return {first, refreshed};
        }"""
    )
    for sample in colors.values():
        assert sample == [[139, 0, 0, 255], [0, 0, 0, 0]]
    assert not unexpected


def test_speed_coloring_follows_bends_and_does_not_span_disconnected_paths(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(ORIGIN)
    result = page.evaluate(
        """async () => {
          const {alignSpeedLegs} = await import(
            "/trackatlas-assets/test-version/speed-gradient.js");
          const leg = [0, -0.02, 0.2, -0.02, 2, 70];
          return {
            bend: alignSpeedLegs([[[0, 0], [0.1, 0.02], [0.2, 0]]], [leg]),
            gap: alignSpeedLegs([[[0, 0], [0.05, 0]], [[0.15, 0], [0.2, 0]]], [leg]),
            distant: alignSpeedLegs([[[0, 0.2], [0.2, 0.2]]], [leg]),
          };
        }"""
    )
    assert result["bend"] == [[0, 0, 0.1, 0.02, 2, 70], [0.1, 0.02, 0.2, 0, 2, 70]]
    assert result["gap"] == []
    assert result["distant"] == []
    assert not unexpected


@pytest.mark.parametrize(
    ("osm", "no_speed"), [(False, False), (True, False), (False, True)]
)
def test_selected_map_track_shows_local_speed_on_hover(chromium, osm, no_speed):
    page = chromium.new_page(viewport={"width": 1200, "height": 800})
    tile_requests = []
    unexpected = serve_panel(page, tile_requests)
    page.goto(
        f"{ORIGIN}/?locked&bulk&farTrack"
        + ("&osmAllowed" if osm else "")
        + ("&noSpeedLegs" if no_speed else "")
    )
    page.get_by_label("Vault passphrase").fill("synthetic hover test")
    page.get_by_role("button", name="Unlock vault").click()
    expect(page.locator(".map-summary dd").first).to_have_text("2")
    page.mouse.move(600, 400)
    page.mouse.wheel(0, 300)
    page.mouse.wheel(0, 300)
    canvas = page.locator(".map-surface canvas")
    page.mouse.move(803, 400)
    expect(canvas).to_have_css("cursor", "pointer")
    tooltip = page.locator(".map-speed-tooltip")
    expect(tooltip).to_be_hidden()
    page.mouse.click(803, 400)
    detail = page.locator(".map-track-detail")
    expect(detail).to_be_visible()
    expect(detail.locator("[data-speed=average]")).to_have_text("57.2 km/h")
    page.wait_for_function(
        """() => {
            const location = document.querySelector("trackatlas-panel").shadowRoot
                .querySelector(".map-summary-home strong").textContent;
            return Number(location.split("·")[1]) > 6;
        }"""
    )
    popup = detail.bounding_box()
    assert popup
    fitted_x = popup["x"] / 2
    page.mouse.move(fitted_x, 500)
    page.mouse.down()
    page.mouse.move(fitted_x - 70, 500, steps=5)
    page.mouse.up()
    page.mouse.move(fitted_x - 70, 400)
    if no_speed:
        expect(tooltip).to_be_hidden()
    else:
        expect(tooltip).to_have_text("57.2 km/h")
        expect(tooltip).to_be_visible()
    page.mouse.move(100, 500)
    expect(tooltip).to_be_hidden()
    page.get_by_role("button", name="Lock vault").evaluate("button => button.click()")
    expect(tooltip).to_be_hidden()
    assert not unexpected


@pytest.mark.parametrize("width", [320, 800, 1440])
def test_map_activity_editor_saves_cancels_and_clears_on_lock(chromium, width):
    page = chromium.new_page(viewport={"width": 800, "height": 800})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&farTrack")
    page.get_by_label("Vault passphrase").fill("synthetic map editor test")
    page.get_by_role("button", name="Unlock vault").click()
    expect(page.locator(".map-summary dd").first).to_have_text("2")
    page.mouse.move(400, 400)
    page.mouse.wheel(0, 300)
    page.mouse.wheel(0, 300)
    page.wait_for_function("""() => {
      const root = document.querySelector("trackatlas-panel").shadowRoot;
      const canvas = root.querySelector("canvas");
      const scale = canvas.width / canvas.clientWidth;
      return canvas.getContext("2d")
        .getImageData(603 * scale, 400 * scale, 1, 1).data[3] > 0;
    }""")
    page.mouse.click(603, 400)
    popup = page.locator(".map-track-detail")
    expect(popup).to_be_visible()
    page.set_viewport_size({"width": width, "height": 800})
    edit = popup.get_by_role("button", name="Edit activity")
    edit.click()
    editor = popup.get_by_role("group", name="Edit activity")
    expect(popup.get_by_role("button", name="Create poster")).to_have_count(0)
    name = editor.get_by_label("Activity name")
    expect(name).to_be_focused()
    name.fill("Synthetic map edit")
    editor.get_by_role("button", name="Synthetic weekend", exact=True).click()
    box = popup.bounding_box()
    assert box and box["width"] == pytest.approx(min(560, width - 24), abs=1)
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    assert popup.evaluate("popup => popup.scrollWidth <= popup.clientWidth")
    page.wait_for_timeout(400)
    requests = page.evaluate("window.mapRequests")
    editor.get_by_role("button", name="Save activity").click()
    expect(popup.get_by_text("Activity saved.")).to_be_visible()
    expect(popup.get_by_role("heading", name="Synthetic map edit")).to_be_visible()
    expect(popup.get_by_text("Synthetic weekend", exact=True)).to_be_visible()
    assert page.evaluate("window.mapRequests") == requests
    edit.click()
    expect(name).to_have_value("Synthetic map edit")
    expect(editor.get_by_role("button", name="Synthetic weekend")).to_have_attribute(
        "aria-pressed", "true"
    )
    name.fill("Discarded synthetic name")
    editor.get_by_role("button", name="Cancel", exact=True).click()
    expect(popup.get_by_role("heading", name="Synthetic map edit")).to_be_visible()
    expect(edit).to_be_focused()
    edit.click()
    expect(name).to_have_value("Synthetic map edit")
    page.get_by_role("button", name="Lock vault").evaluate("button => button.click()")
    expect(page.get_by_role("status")).to_have_text("The TrackAtlas vault is locked.")
    expect(editor).to_have_count(0)
    assert not unexpected


@pytest.mark.parametrize("with_keyboard", [False, True])
def test_closing_activity_list_does_not_open_map_details(chromium, with_keyboard):
    page = chromium.new_page(viewport={"width": 1200, "height": 800})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk")
    page.get_by_label("Vault passphrase").fill("synthetic details test")
    unlock_and_open_activities(page)
    open_activity(page, "previously-imported.gpx")
    expect(page.locator(".activity-detail")).to_be_visible()

    close = page.get_by_role("button", name="Close panel", exact=True)
    if with_keyboard:
        close.press("Escape")
    else:
        close.click()
    expect(page.locator(".workspace")).to_be_hidden()
    expect(page.locator(".map-track-detail")).to_be_hidden()
    expect(page.get_by_role("button", name="Activity list", exact=True)).to_be_focused()
    assert not unexpected


@pytest.mark.parametrize("from_map", [False, True])
def test_activity_details_keep_close_visible_while_scrolling(chromium, from_map):
    page = chromium.new_page(viewport={"width": 1000, "height": 520})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&farTrack&elevation&speedProfile")
    page.get_by_label("Vault passphrase").fill("synthetic details test")
    page.get_by_role("button", name="Unlock vault").click()
    if from_map:
        page.get_by_role("button", name="Reports", exact=True).click()
        report = page.locator(".workspace")
        report.get_by_role("button", name="Season highlights").click()
        report.get_by_role("button", name="previously-imported.gpx").click()
        detail = page.locator(".map-track-detail")
    else:
        page.get_by_role("button", name="Activity list", exact=True).click()
        open_activity(page, "previously-imported.gpx")
        detail = page.locator(".activity-detail")
    expect(detail.get_by_role("slider", name="Speed", exact=True)).to_be_visible()
    close = detail.get_by_role("button", name="Close activity details", exact=True)
    before = close.bounding_box()
    assert before
    assert (
        detail.evaluate(
            "element => (element.scrollTop = element.scrollHeight, element.scrollTop)"
        )
        > 100
    )
    after = close.bounding_box()
    assert after and after["y"] == pytest.approx(before["y"], abs=1)
    close.click()
    expect(detail).to_be_hidden()
    assert not unexpected


@pytest.mark.parametrize("from_map", [False, True])
def test_activity_details_show_moving_time_and_separate_calorie_tiles(
    chromium, from_map
):
    page = chromium.new_page(viewport={"width": 1440, "height": 800})
    unexpected = serve_panel(page)
    page.goto(
        f"{ORIGIN}/?locked&bulk&farTrack&tcxDownload&detailMovingTime&elevation&noTemperatureChart"
    )
    page.get_by_label("Vault passphrase").fill("synthetic details test")
    page.get_by_role("button", name="Unlock vault", exact=True).click()
    if from_map:
        page.get_by_role("button", name="Reports", exact=True).click()
        report = page.locator(".workspace")
        report.get_by_role("button", name="Season highlights").click()
        report.get_by_role("button", name="previously-imported.gpx").click()
        detail = page.locator(".map-track-detail")
    else:
        page.get_by_role("button", name="Activity list", exact=True).click()
        open_activity(page, "previously-imported.TCX")
        detail = page.locator(".activity-detail")
    metrics = detail.locator(".detail-metrics")
    expect(metrics.get_by_text("Elapsed duration", exact=True)).to_be_visible()
    expect(metrics.get_by_text("00:12:00", exact=True)).to_be_visible()
    expect(metrics.get_by_text("Moving time", exact=True)).to_be_visible()
    expect(metrics.get_by_text("00:10:12", exact=True)).to_be_visible()
    expect(metrics.get_by_text("Active calories", exact=True)).to_be_visible()
    expect(metrics.get_by_text("238 kcal", exact=True)).to_be_visible()
    expect(metrics.get_by_text("Total calories", exact=True)).to_be_visible()
    expect(metrics.get_by_text("275 kcal", exact=True)).to_be_visible()
    overview = metrics.locator('[data-metric-row="overview"]')
    expect(overview.locator("dt")).to_have_text(
        [
            "Distance",
            "Elapsed duration",
            "Moving time",
            "Active calories",
            "Total calories",
        ]
    )
    assert (
        overview.evaluate(
            "grid => getComputedStyle(grid).gridTemplateColumns.split(' ').length"
        )
        == 6
    )
    expect(metrics.locator('[data-metric-row="performance"] dt')).to_have_text(
        [
            "Elevation gain",
            "Elevation loss",
            "Moving average speed",
            "Top speed",
            "Average heart rate",
            "Max heart rate",
        ]
    )
    expect(metrics.locator('[data-metric-row="effort"] dt')).to_have_text(
        ["Average cadence", "Max cadence", "Average power", "Max power"]
    )
    assert not unexpected


@pytest.mark.parametrize(
    "filename", ["previously-imported.gpx", "previously-imported.TCX"]
)
def test_activity_charts_share_a_pause_free_axis(chromium, filename):
    page = chromium.new_page(viewport={"width": 1200, "height": 800})
    unexpected = serve_panel(page)
    tcx = filename.endswith(".TCX")
    flag = "&tcxDownload&temperatureGap" if tcx else ""
    page.goto(f"{ORIGIN}/?locked&bulk&elevation&speedProfile&pauseFreeCharts{flag}")
    page.get_by_label("Vault passphrase").fill("synthetic profile test")
    unlock_and_open_activities(page)
    open_activity(page, filename)

    detail = page.locator(".activity-detail")
    for label in ["Elevation profile", "Speed"] + (
        ["Heart rate", "Cadence", "Temperature"] if tcx else []
    ):
        chart = detail.get_by_role("slider", name=label, exact=True)
        expect(chart.locator("..")).to_contain_text("00:11:00 · Timer time")
        expect(chart).to_have_attribute("aria-valuemax", "660")
        if label in {"Elevation profile", "Temperature"}:
            expect(chart.locator(".elevation-line")).to_have_count(1)
            expect(chart.locator(".elevation-area")).to_have_count(1)
        elif label == "Heart rate":
            expect(chart.locator(".elevation-line")).to_have_count(3)
    if tcx:
        temperature = detail.get_by_role("slider", name="Temperature", exact=True)
        bounds = temperature.bounding_box()
        assert bounds is not None
        marker = page.locator(".map-profile-marker")
        cursor = detail.locator('[data-sensor="temperature"] .profile-cursor')
        for seconds, has_sample in ((300, True), (420, False), (540, True)):
            x = bounds["x"] + bounds["width"] * (54 + 574 * seconds / 660) / 640
            temperature.dispatch_event(
                "pointermove", {"clientX": x, "pointerType": "mouse"}
            )
            if has_sample:
                expect(marker).to_be_visible()
                expect(cursor).to_be_visible()
            else:
                expect(marker).to_be_hidden()
                expect(cursor).to_be_hidden()
    assert not unexpected


def test_speed_and_elevation_stay_tall_without_sensor_charts(chromium):
    page = chromium.new_page(viewport={"width": 1200, "height": 800})
    unexpected = serve_panel(page, [])
    page.goto(f"{ORIGIN}/?locked&bulk&elevation&speedProfile")
    page.get_by_label("Vault passphrase").fill("synthetic profile test")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Activity list", exact=True).click()
    open_activity(page, "previously-imported.gpx")

    detail = page.locator(".activity-detail")
    expect(detail.get_by_text("Moving time", exact=True)).to_be_hidden()
    expect(detail.get_by_text("Active calories", exact=True)).to_be_hidden()
    elevation = detail.get_by_role("slider", name="Elevation profile", exact=True)
    speed = detail.get_by_role("slider", name="Speed", exact=True)
    expect(elevation).to_have_attribute("viewBox", "0 0 640 220")
    expect(speed).to_have_attribute("viewBox", "0 0 640 220")
    expect(speed.locator(".profile-average").locator("title")).to_have_text(
        "Moving average speed: 57.2 km/h"
    )
    speed.focus()
    speed.press("ArrowRight")
    expect(detail.locator("[data-elevation-profile] .profile-cursor")).to_be_visible()
    assert not unexpected


@pytest.mark.parametrize("osm", [False, True])
def test_elevation_profile_fills_gaps_without_inventing_samples(chromium, osm):
    page = chromium.new_page(viewport={"width": 1200, "height": 800})
    tile_requests = []
    unexpected = serve_panel(page, tile_requests)
    page.goto(
        f"{ORIGIN}/?locked&bulk&elevation&elevationGap" + ("&osmAllowed" if osm else "")
    )
    page.get_by_label("Vault passphrase").fill("synthetic profile test")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Activity list", exact=True).click()
    open_activity(page, "previously-imported.gpx")
    detail = page.locator(".activity-detail")
    profile = detail.locator(".elevation-profile svg")
    expect(profile).to_be_visible()
    page.locator(".workspace").evaluate(
        "workspace => Promise.all(workspace.getAnimations({subtree: true})"
        ".map(animation => animation.finished))"
    )
    expect(profile.locator("circle")).to_have_count(0)
    areas = profile.locator(".elevation-area")
    expect(areas).to_have_count(1)
    expect(profile.locator(".elevation-line")).to_have_count(1)
    commands = areas.get_attribute("d")
    assert re.match(r"^M[\d.]+ 178 L[\d.]+ [\d.]+ L", commands)
    assert commands.count("L") == 5
    assert re.search(r"L[\d.]+ 178 Z$", commands)

    marker = page.locator(".map-profile-marker")
    tooltip = detail.locator(".elevation-tooltip")
    profile.dispatch_event("pointermove", {"clientX": 200, "pointerType": "touch"})
    expect(marker).to_be_hidden()

    def move_to_fraction(fraction):
        bounds = profile.bounding_box()
        assert bounds is not None
        x = bounds["x"] + bounds["width"] * (54 + 574 * fraction) / 640
        profile.dispatch_event("pointermove", {"clientX": x, "pointerType": "mouse"})

    move_to_fraction(0.2)
    expect(marker).to_be_visible()
    expect(detail.locator(".profile-cursor")).to_be_visible()
    expect(tooltip).to_contain_text("Distance:")
    first = marker.evaluate("marker => [marker.offsetLeft, marker.offsetTop]")
    move_to_fraction(0.5)
    expect(marker).to_be_hidden()
    expect(tooltip).to_be_hidden()
    expect(detail.locator(".profile-cursor")).to_be_hidden()
    move_to_fraction(0.8)
    expect(marker).to_be_visible()
    second = marker.evaluate("marker => [marker.offsetLeft, marker.offsetTop]")
    assert first != second
    profile.dispatch_event("pointerleave", {"pointerType": "mouse"})
    expect(marker).to_be_hidden()

    profile.focus()
    expect(marker).to_be_visible()
    profile.press("End")
    expect(profile).to_have_attribute("aria-valuenow", "3000")
    expect(tooltip).to_contain_text("3 km")
    page.get_by_role("button", name="Lock vault").evaluate("button => button.click()")
    expect(marker).to_be_hidden()
    assert bool(tile_requests) == osm
    assert not unexpected


def test_high_top_speed_is_revealed_only_for_the_open_activity(chromium):
    page = chromium.new_page(viewport={"width": 800, "height": 800})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&farTrack&highSpeed&elevation")
    page.get_by_label("Vault passphrase").fill("synthetic speed display test")
    page.get_by_role("button", name="Unlock vault").click()
    expect(page.locator(".map-summary dd").first).to_have_text("2")
    page.get_by_role("button", name="Integration settings").click()
    open_settings_section(page, "Activity details")
    limit = page.get_by_role("spinbutton", name="Top speed display limit (km/h)")
    expect(limit).to_have_value("120")
    toggle = page.get_by_role("switch", name="Do not show higher speeds")
    expect(toggle).to_have_attribute("aria-checked", "true")
    page.get_by_role("button", name="Close panel").click()

    page.mouse.move(400, 400)
    page.mouse.wheel(0, 300)
    page.mouse.wheel(0, 300)
    page.wait_for_function("""() => {
      const root = document.querySelector("trackatlas-panel").shadowRoot;
      const canvas = root.querySelector("canvas");
      const scale = canvas.width / canvas.clientWidth;
      const ctx = canvas.getContext("2d");
      const pixel = ctx.getImageData(603 * scale, 400 * scale, 1, 1);
      return pixel.data[3] > 0;
    }""")
    page.mouse.click(603, 400)
    popup = page.get_by_role("dialog", name="previously-imported.gpx")
    reveal = popup.get_by_role("button", name="Show actual top speed")
    expect(popup.locator("[data-speed=average]")).to_have_text("135.4 km/h")
    expect(popup.locator('[data-elevation-metric="up"] dd')).to_have_text("1,121 m")
    expect(popup.locator('[data-elevation-metric="down"] dd')).to_have_text("1,124 m")
    expect(popup.locator(".elevation-profile svg")).to_be_visible()
    popup.locator(".elevation-profile svg").focus()
    expect(page.locator(".map-profile-marker")).to_be_visible()
    expect(popup.get_by_text("168 km/h")).to_have_count(0)
    top_speed = popup.locator("[data-speed=top]")
    tile = top_speed.locator("..")
    expect(top_speed).to_have_text("120 km/h")
    expect(tile.locator("dt")).to_be_visible()
    expect(reveal).to_have_attribute("aria-description", "120 km/h")
    assert tile.evaluate("tile => getComputedStyle(tile).backgroundColor") == (
        popup.locator("[data-speed=average]")
        .locator("..")
        .evaluate("tile => getComputedStyle(tile).backgroundColor")
    )
    before = tile.bounding_box()
    assert reveal.bounding_box() == before
    reveal.press("Enter")
    expect(top_speed).to_have_text("168 km/h")
    conceal = popup.get_by_role("button", name="Show display limit")
    expect(conceal).to_be_focused()
    expect(reveal).to_have_count(0)
    tile.evaluate(
        "tile => Promise.all(tile.getAnimations().map(anim => anim.finished))"
    )
    assert tile.bounding_box() == before
    conceal.press("Enter")
    expect(reveal).to_be_focused()
    expect(popup.get_by_text("168 km/h", exact=True)).to_have_count(0)
    expect(top_speed).to_have_text("120 km/h")
    expect(tile.locator("dt")).to_be_visible()
    popup.get_by_role("button", name="Close activity details").click()
    expect(page.locator(".map-profile-marker")).to_be_hidden()

    page.get_by_role("button", name="Activity list", exact=True).click()
    map_requests = page.evaluate("window.mapRequests")
    open_activity(page, "previously-imported.gpx")
    assert page.evaluate("window.mapRequests") == map_requests
    detail = page.locator(".activity-detail")
    expect(detail.get_by_role("button", name="Show actual top speed")).to_be_visible()
    expect(detail.locator("[data-speed=top]")).to_have_text("120 km/h")
    expect(detail.locator("[data-speed=average]")).to_have_text("135.4 km/h")
    expect(detail.locator('[data-elevation-metric="up"] dd')).to_have_text("1,121 m")
    expect(detail.locator(".elevation-profile svg")).to_be_visible()
    gradient = detail.locator(".speed-gradient-bar")
    expect(gradient).to_be_visible()
    expect(detail.locator(".speed-gradient-labels span")).to_have_text(
        ["<0.5x", "1.0x", ">2.0x"]
    )
    gradient.focus()
    expect(gradient).to_have_attribute(
        "aria-valuetext", "Track speed is 1x times the moving average"
    )
    assert detail.locator("[data-speed=average] button").count() == 0
    page.emulate_media(reduced_motion="reduce")
    detail.get_by_role("button", name="Show actual top speed").click()
    expect(detail.locator("[data-speed=top]")).to_have_text("168 km/h")
    detail.get_by_role("button", name="Show display limit").click()
    expect(detail.locator("[data-speed=top]")).to_have_text("120 km/h")
    expect(detail.get_by_role("button", name="Show actual top speed")).to_be_visible()
    page.get_by_role("button", name="Integration settings").click()
    open_settings_section(page, "Activity details")
    limit.fill("150")
    limit.press("Tab")
    settings = page.get_by_role("form", name="Activity details")
    expect(settings.get_by_role("status")).to_have_text("Display limit saved.")
    page.get_by_role("button", name="Activity list", exact=True).click()
    open_activity(page, "previously-imported.gpx")
    expect(detail.locator("[data-speed=top]")).to_have_text("150 km/h")
    page.get_by_role("button", name="Integration settings").click()
    open_settings_section(page, "Activity details")
    limit.fill("168")
    limit.press("Tab")
    expect(settings.get_by_role("button", name=re.compile(r"^Save"))).to_have_count(0)
    expect(settings.get_by_role("status")).to_have_text("Display limit saved.")
    page.get_by_role("button", name="Activity list", exact=True).click()
    open_activity(page, "previously-imported.gpx")
    expect(detail.locator("[data-speed=top]")).to_have_text("168 km/h")
    expect(detail.get_by_role("button", name="Show actual top speed")).to_have_count(0)
    page.get_by_role("button", name="Integration settings").click()
    open_settings_section(page, "Activity details")
    limit.fill("120")
    toggle.click()
    expect(limit).to_be_disabled()
    expect(settings.get_by_role("status")).to_have_text("Display limit saved.")
    expect(toggle).to_have_attribute("aria-checked", "false")
    expect(limit).to_have_value("120")
    page.get_by_role("button", name="Activity list", exact=True).click()
    open_activity(page, "previously-imported.gpx")
    expect(detail.locator("[data-speed=top]")).to_have_text("168 km/h")
    expect(detail.get_by_role("button", name="Show actual top speed")).to_have_count(0)
    assert not unexpected


@pytest.mark.parametrize("width", [320, 1024])
def test_limited_top_speed_card_fits_and_flips_on_mobile_and_desktop(chromium, width):
    page = chromium.new_page(viewport={"width": width, "height": 800})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&highSpeed")
    page.get_by_label("Vault passphrase").fill("synthetic passphrase")
    unlock_and_open_activities(page)
    open_activity(page, "previously-imported.gpx")
    detail = page.locator(".activity-detail")
    speed = detail.locator("[data-speed=top]")
    expect(speed).to_have_text("120 km/h")
    assert detail.evaluate("element => element.scrollWidth <= element.clientWidth")
    detail.get_by_role("button", name="Show actual top speed").click()
    expect(speed).to_have_text("168 km/h")
    detail.get_by_role("button", name="Show display limit").click()
    expect(speed).to_have_text("120 km/h")
    assert not unexpected


def test_home_summary_localizes_coordinates_and_clears_them_on_lock(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&coordinates&language=fi")
    coordinates = page.locator(".map-summary-home strong")
    expect(coordinates).to_have_text("")
    page.get_by_label("Holvin tunnuslause").fill("synthetic coordinate test")
    page.get_by_role("button", name="Avaa holvin lukitus").click()
    expect(page.get_by_text("Sijainti", exact=True)).to_be_visible()
    home = "12,34568 · −45,67891"
    expect(coordinates).to_have_text(home)
    canvas = page.locator("canvas").bounding_box()
    assert canvas
    center_x = canvas["x"] + canvas["width"] / 2
    center_y = canvas["y"] + canvas["height"] / 2
    page.mouse.move(center_x, center_y)
    page.mouse.down()
    page.mouse.move(center_x + 60, center_y + 20, steps=4)
    page.mouse.up()
    expect(coordinates).not_to_have_text(home)
    page.get_by_role("button", name="Keskitä kartta kotiin").click()
    expect(coordinates).to_have_text(home)
    page.get_by_role("button", name="Aktiviteettiluettelo").click()
    page.get_by_role("button", name="Lukitse holvi").click()
    expect(coordinates).to_have_text("")
    assert not unexpected


def test_gpx_calendar_accordions_and_year_tags_on_import(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&gpxCalendar")
    page.get_by_label("Vault passphrase").fill("synthetic GPX calendar test")
    unlock_and_open_activities(page)

    listing = page.get_by_role("list", name="Imported GPX/TCX/FIT files")
    expect(listing.locator("summary")).to_have_text(
        [
            "2026",
            "February (2) · Unknown · Unknown",
            "January (1) · Unknown · Unknown",
            "2025",
            "March (1) · Unknown · Unknown",
            "Undated (1) · Unknown · Unknown",
        ]
    )
    expect(listing.locator("details[open] > summary")).to_have_text(
        ["2026", "February (2) · Unknown · Unknown"]
    )
    february = listing.locator('details[data-period="2026-02"]')
    month_heading = february.locator("summary")
    arrow = "summary => getComputedStyle(summary, '::after').transform"
    open_arrow = month_heading.evaluate(arrow)
    expect(february.locator(".row-name")).to_have_text(
        ["synthetic-early-feb.gpx", "synthetic-late-feb.gpx"]
    )
    february.locator("summary").click()
    assert month_heading.evaluate(arrow) != open_arrow
    expect(
        february.get_by_role("button", name="View activity synthetic-early-feb.gpx")
    ).to_have_count(0)
    february.locator("summary").click()
    expect(
        february.get_by_role("button", name="View activity synthetic-early-feb.gpx")
    ).to_be_visible()

    page.get_by_role("button", name="Manage categories, equipment, and tags").click()
    page.get_by_role("button", name="Tags", exact=True).click()
    expect(page.get_by_role("button", name="Add tag", exact=True)).to_be_visible()
    expect(page.get_by_role("heading", name="Auto tagging")).to_have_count(0)
    expect(page.get_by_role("button", name="Add missing year tags")).to_have_count(0)
    open_import(page)
    page.get_by_label("GPX/TCX/FIT/ZIP files", exact=True).set_input_files(
        str(HARNESS.parent / "fixtures" / "synthetic.gpx")
    )
    expect(
        page.get_by_role("checkbox", name="Tag tracks by GPX/TCX/FIT year")
    ).to_be_visible()
    assert not unexpected


def test_import_prefix_live_preview_supports_both_date_formats(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked")
    page.get_by_label("Vault passphrase").fill("synthetic GPX prefix test")
    unlock_and_open_activities(page)
    open_import(page)
    fixture = (HARNESS.parent / "fixtures" / "synthetic.gpx").read_bytes()
    page.get_by_label("GPX/TCX/FIT/ZIP files", exact=True).set_input_files(
        [
            {
                "name": name,
                "mimeType": "application/gpx+xml",
                "buffer": fixture + b"\n" * index,
            }
            for index, name in enumerate(
                (
                    "2025-02-14 Beeline Synthetic loop.gpx",
                    "01.12.2026 Beeline Synthetic ride.gpx",
                    "Unmatched synthetic track.gpx",
                )
            )
        ]
    )
    prefix = page.get_by_label("Remove filename prefix")
    prefix.fill("YYYY-MM-DD Beeline")
    results = page.get_by_role("list", name="GPX/TCX/FIT preview results")
    expect(results.get_by_text("Synthetic loop", exact=True)).to_be_visible()
    expect(results.get_by_text("Synthetic ride", exact=True)).to_have_count(0)
    prefix.fill("DD.MM.YYYY Beeline")
    expect(results.get_by_text("Synthetic ride", exact=True)).to_be_visible()
    expect(results.get_by_text("Synthetic loop", exact=True)).to_have_count(0)
    expect(results.get_by_text("Synthetic preview", exact=True)).to_have_count(2)
    help_button = page.get_by_role("button", name="How filename prefixes work")
    tooltip = page.get_by_role("tooltip")
    help_button.hover()
    expect(tooltip).to_contain_text("Enter the text to remove")
    prefix.hover()
    expect(tooltip).not_to_be_visible()
    prefix.press("Shift+Tab")
    expect(help_button).to_be_focused()
    expect(tooltip).to_be_visible()
    help_button.press("Escape")
    expect(tooltip).not_to_be_visible()
    expect(prefix).to_be_visible()
    page.get_by_role("button", name="Import files").click()
    expect(page.get_by_role("list", name="GPX/TCX/FIT import results")).to_be_visible()
    page.get_by_role("button", name="Activity list", exact=True).click()
    activity = page.get_by_role(
        "button", name="View activity 01.12.2026 Beeline Synthetic ride.gpx"
    )
    expect(activity.locator(".row-name")).to_have_text("Synthetic ride")
    assert not unexpected


def test_trash_count_tracks_search_selections_and_confirms_deletion(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&gpxCalendar")
    page.get_by_label("Vault passphrase").fill("synthetic GPX bulk delete test")
    unlock_and_open_activities(page)
    search = page.get_by_role("searchbox", name="Search activity names")
    trash = page.get_by_role("button", name=re.compile(r"Delete selected tracks"))
    bulk_edit = page.get_by_role("button", name="Bulk edit classifications")
    expect(trash).to_have_count(0)
    expect(bulk_edit).to_have_count(0)
    search.fill("previously-imported")
    first = page.get_by_role("checkbox", name="Select activity previously-imported.gpx")
    first.check()
    expect(trash).to_have_accessible_name("Delete selected tracks (1)")
    expect(bulk_edit).to_have_accessible_name("Bulk edit classifications (1)")
    first.uncheck()
    expect(trash).to_have_count(0)
    expect(bulk_edit).to_have_count(0)
    first.check()
    search.fill("-feb")
    page.get_by_role("checkbox", name="Select all search results (2)").check()
    expect(trash).to_have_accessible_name("Delete selected tracks (3)")
    expect(trash.locator(".bulk-delete-count")).to_have_text("3")

    def dismiss(dialog):
        assert "3 selected activities" in dialog.message
        dialog.dismiss()

    page.once("dialog", dismiss)
    trash.click()
    expect(trash).to_have_accessible_name("Delete selected tracks (3)")
    page.once("dialog", lambda dialog: dialog.accept())
    trash.click()
    expect(page.get_by_text("Selected tracks deleted.")).to_be_visible()
    expect(page.get_by_text("No activities match your search.")).to_be_visible()
    search.fill("previously-imported")
    expect(page.get_by_text("No activities match your search.")).to_be_visible()
    search.fill("another")
    expect(
        page.get_by_role("button", name="View activity another-synthetic.gpx")
    ).to_be_visible()
    expect(trash).to_have_count(0)
    expect(bulk_edit).to_have_count(0)
    assert not unexpected


@pytest.mark.parametrize("width", [320, 1440])
def test_map_layer_ribbon_matches_filters_and_fits_the_panel(chromium, width):
    height = 568 if width == 320 else 900
    page = chromium.new_page(viewport={"width": width, "height": height})
    unexpected = serve_panel(page)
    page.goto(
        f"{ORIGIN}/?locked&bulk&assignmentSearch&equipmentLabels&gpxCalendar&language=fi-FI"
    )
    page.get_by_label("Holvin tunnuslause").fill("synthetic GPX ribbon test")
    page.get_by_role("button", name="Avaa holvin lukitus").click()
    filters = page.locator(".map-filters")
    layers = page.locator(".map-layers")
    activities = page.get_by_role("button", name="Aktiviteettiluettelo", exact=True)
    settings = page.locator('button[data-map="settings"]')
    expect(activities.locator("small")).to_have_text("Koko historia")
    expect(activities.locator("strong")).to_have_text(
        re.compile(r"^\d+ aktiviteettia$")
    )
    assert activities.bounding_box()["height"] == settings.bounding_box()["height"]
    expect(layers.get_by_role("button", name="Reitit")).to_have_attribute(
        "aria-pressed", "true"
    )
    heatmap = layers.get_by_role("button", name="Lämpökartta")
    heatmap.click()
    expect(heatmap).to_have_attribute("aria-pressed", "true")
    filter_box, layer_box = filters.bounding_box(), layers.bounding_box()
    assert filter_box and layer_box
    assert 0 <= layer_box["x"] <= width - layer_box["width"]
    if width == 1440:
        assert abs(filter_box["y"] - layer_box["y"]) <= 1
        assert layer_box["x"] > filter_box["x"] + filter_box["width"]
    else:
        assert layer_box["y"] >= filter_box["y"] + filter_box["height"]
    category = filters.get_by_role("button", name="Suodata luokan mukaan")
    counter = category.locator(".map-filter-count")
    broom = filters.get_by_role(
        "button", name="Tyhjennä kaikki karttasuodattimet", exact=True
    )
    expect(broom).to_have_count(0)
    expect(counter).to_be_hidden()
    category.click()
    popover = page.locator(".map-filter-popover")
    expect(popover.get_by_role("heading", name="Kategoriat")).to_be_visible()
    first = popover.get_by_role("button", name="Synthetic category 1", exact=True)
    second = popover.get_by_role("button", name="Synthetic category 2", exact=True)
    expect(first).to_be_visible()
    expect(first).to_have_attribute("aria-pressed", "false")
    popup_box = popover.bounding_box()
    first_box, second_box = first.bounding_box(), second.bounding_box()
    assert popup_box and first_box and second_box
    assert 0 <= popup_box["x"] <= width - popup_box["width"]
    toolbar_box = page.locator(".map-toolbar").bounding_box()
    assert popup_box["y"] == pytest.approx(
        toolbar_box["y"] + toolbar_box["height"] + 12, abs=1
    )
    assert popup_box["y"] + popup_box["height"] <= height - 11
    anchor_box = category.bounding_box()
    centered_x = anchor_box["x"] + (anchor_box["width"] - popup_box["width"]) / 2
    assert popup_box["x"] == pytest.approx(
        max(
            toolbar_box["x"],
            min(
                centered_x, toolbar_box["x"] + toolbar_box["width"] - popup_box["width"]
            ),
        ),
        abs=1,
    )
    expect(popover.get_by_role("checkbox")).to_have_count(0)
    if width == 1440:
        assert 420 <= popup_box["width"] <= 520
        assert first_box["y"] == pytest.approx(second_box["y"], abs=1)
        assert first_box["x"] + first_box["width"] <= second_box["x"]
    else:
        assert first_box["y"] + first_box["height"] <= second_box["y"]
        assert abs(first_box["x"] - second_box["x"]) <= 1
    assert abs(first_box["width"] - second_box["width"]) <= 1

    first.click()
    expect(first).to_have_attribute("aria-pressed", "true")
    expect(counter).to_have_text("1")
    second.click()
    expect(counter).to_have_text("2")
    expect(category).to_have_accessible_description("2 valittu")
    expect(broom).to_be_visible()
    total = broom.locator(".map-filter-count")
    expect(total).to_have_text("2")
    bubble = counter.bounding_box()
    for neighbor in filters.get_by_role("button").all()[1:]:
        box = neighbor.bounding_box()
        assert not (
            bubble["x"] < box["x"] + box["width"]
            and bubble["x"] + bubble["width"] > box["x"]
            and bubble["y"] < box["y"] + box["height"]
            and bubble["y"] + bubble["height"] > box["y"]
        )
    popover.get_by_role("button", name="Sulje suodatin").click()
    expect(popover).to_be_hidden()
    expect(counter).to_have_text("2")
    expect(category).to_be_focused()
    category.click()
    expect(first).to_have_attribute("aria-pressed", "true")
    expect(popover.get_by_role("button", name="Tyhjennä")).to_have_count(0)

    gear_filter = filters.get_by_role("button", name="Suodata varusteen mukaan")
    gear_filter.click()
    for number in (1, 2):
        gear = popover.get_by_role(
            "button", name=f"Synthetic gear {number}", exact=True
        )
        gear.click()
    expect(total).to_have_text("4")
    expect(total).to_have_css("background-color", "rgb(248, 197, 189)")
    expect(broom).to_have_accessible_description("4 valittu")
    total_box = total.bounding_box()
    assert total_box and total_box["x"] + total_box["width"] <= width

    date_filter = filters.get_by_role("button", name="Suodata päivämäärän mukaan")
    date_filter.click()
    expect(popover.get_by_text("Ei päivättyjä reittejä.")).to_be_visible()
    broom.click()
    expect(counter).to_be_hidden()
    date_filter.click()
    expect(popover.get_by_role("textbox", name="Muokkaa alkukuukautta")).to_have_value(
        "01"
    )
    expect(popover.get_by_role("textbox", name="Muokkaa alkuvuotta")).to_have_value(
        "2024"
    )
    expect(popover.get_by_role("textbox", name="Muokkaa loppukuukautta")).to_have_value(
        "02"
    )
    expect(popover.get_by_role("textbox", name="Muokkaa loppuvuotta")).to_have_value(
        "2026"
    )
    date_fields = popover.locator(".map-date-fields").evaluate("""fields => {
      const context = document.createElement('canvas').getContext('2d');
      const bounds = fields.getBoundingClientRect();
      return [...fields.querySelectorAll('input')].map(input => {
        const style = getComputedStyle(input);
        const rect = input.getBoundingClientRect();
        context.font = style.fontSize + ' ' + style.fontFamily;
        const available = rect.width - parseFloat(style.paddingLeft)
          - parseFloat(style.paddingRight) - parseFloat(style.borderLeftWidth)
          - parseFloat(style.borderRightWidth);
        return {available, text: context.measureText(input.value).width,
          left: rect.left - bounds.left, right: bounds.right - rect.right};
      });
    }""")
    for field in date_fields:
        assert field["available"] >= field["text"] + 2, field
        assert field["left"] >= -1 and field["right"] >= -1, field
    expect(popover.get_by_role("slider", name="Alkukuukausi")).to_have_attribute(
        "aria-valuetext", "01/2024"
    )
    expect(popover.get_by_role("slider", name="Loppukuukausi")).to_have_attribute(
        "aria-valuetext", "02/2026"
    )
    popover.get_by_role("slider", name="Alkukuukausi").press("End")
    date_counter = date_filter.locator(".map-filter-count")
    expect(date_counter).to_have_text("1")
    expect(total).to_have_text("1")
    broom.click()
    expect(popover).to_be_hidden()
    expect(date_filter).to_be_focused()
    expect(counter).to_be_hidden()
    expect(date_counter).to_be_hidden()
    expect(broom).to_have_count(0)
    assert not unexpected


@pytest.mark.parametrize(
    ("width", "language", "settings", "setup"),
    [
        (
            390,
            "fi-FI",
            "Integraation asetukset",
            "Ota teille kohdistus käyttöön",
        ),
        (
            1440,
            "en",
            "Integration settings",
            "Set up road matching",
        ),
    ],
)
def test_road_matching_setup_guides_unconfigured_vault(
    chromium, width, language, settings, setup
):
    page = chromium.new_page(viewport={"width": width, "height": 844})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&language={language}")
    page.locator('#vault-entry input[type="password"]').fill("synthetic setup test")
    page.locator('#vault-entry button[type="submit"]').click()
    page.get_by_role("button", name=settings, exact=True).click()
    open_settings_section(
        page,
        "Paikallinen teille kohdistus"
        if language == "fi-FI"
        else "Local road matching",
    )

    repository = page.get_by_role(
        "link", name="https://github.com/jvuotila/TrackAtlas-Apps"
    )
    expect(repository).not_to_be_visible()
    guide = page.locator(".road-setup summary").get_by_text(setup, exact=True)
    guide.focus()
    page.keyboard.press("Enter")
    expect(repository).to_be_visible()
    expect(repository).to_have_attribute(
        "href", "https://github.com/jvuotila/TrackAtlas-Apps"
    )
    expect(page.locator(".road-setup a[download]")).to_have_count(0)
    expect(page.locator(".road-setup .road-countries")).to_have_count(0)
    expect(page.locator('[data-road-setup="roadSetupMigration"]')).to_be_visible()
    expect(page.locator(".road-setup pre")).to_contain_text("road_match_port: 8002")
    expect(page.locator(".road-settings-controls")).not_to_be_visible()
    expect(page.locator('[data-map="road-matching"]')).to_be_hidden()
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    assert not unexpected


def test_road_matching_moves_run_controls_and_retries_selected_route(chromium):
    page = chromium.new_page(viewport={"width": 390, "height": 844})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&roadHistory&roadRejectOnce")
    launcher = page.get_by_role("button", name="Road matching", exact=True)
    expect(launcher).to_be_hidden()
    page.get_by_label("Vault passphrase").fill("synthetic road history test")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Integration settings", exact=True).click()
    open_settings_section(page, "Local road matching")
    settings = page.locator(".road-settings")
    expect(settings.locator(".road-use")).to_be_checked()
    expect(settings.get_by_text("Set up road matching", exact=True)).to_be_visible()
    expect(settings.get_by_role("combobox")).to_have_count(0)
    expect(settings.get_by_role("button", name="Start matching")).to_have_count(0)
    page.get_by_role("button", name="Close panel", exact=True).click()

    expect(launcher).to_be_visible()
    expect(
        page.locator('.map-shortcuts [data-map="manage"] + button')
    ).to_have_attribute("data-map", "road-matching")
    launcher.click()
    status = page.locator(".road-message")
    expect(page.locator(".road-queue-list li")).to_have_count(1)
    expect(page.locator(".road-totals")).to_have_text(
        "Saved matches: 1. No reliable match: 1. Not checked: 0."
    )
    expect(page.get_by_role("button", name="Retry unmatched")).to_have_count(0)
    selected = page.locator('.road-queue-list input[type="checkbox"]')
    selected.check()
    start = page.get_by_role("button", name="Start matching")
    start.click()
    expect(status).to_have_text(
        "Saved matches: 0. No reliable match: 1. Not checked: 0."
    )
    expect(selected).to_be_checked()
    start.click()
    expect(status).to_have_text(
        "Saved matches: 1. No reliable match: 0. Not checked: 0."
    )
    expect(page.locator(".road-queue-list li")).to_have_count(0)
    assert page.evaluate("window.roadRequests") == ["other", "other"]
    assert not unexpected


def test_road_matching_runs_mixed_profiles_in_order_and_saves_exclusions(chromium):
    page = chromium.new_page(viewport={"width": 1440, "height": 900})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&roadMatching")
    page.get_by_label("Vault passphrase").fill("synthetic matching test")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Road matching", exact=True).click()
    profiles = page.locator(".road-queue-list select")
    expect(profiles).to_have_count(2)
    select_all = page.get_by_role("checkbox", name="Select all activities (2)")
    expect(select_all).to_be_visible()
    expect(page.locator(".road-selection-controls + .road-queue-list")).to_have_count(1)
    for dropdown in (
        page.locator(".road-categories"),
        page.locator(".road-bulk"),
        profiles.first,
    ):
        expect(dropdown).to_have_css("padding-inline-end", "32px")
        expect(dropdown).to_have_css(
            "background-position", "calc(100% - 16px) 50%, calc(100% - 12px) 50%"
        )
    profiles.nth(1).select_option("never")
    expect(profiles).to_have_count(1)
    expect(page.get_by_role("button", name="Refresh list", exact=True)).to_have_count(0)
    page.get_by_role("button", name="Close panel", exact=True).click()
    page.get_by_role("button", name="Road matching", exact=True).click()
    expect(profiles).to_have_count(1)
    page.get_by_role("checkbox", name="Select all activities (1)").check()
    page.locator(".road-bulk").select_option("bicycle")
    expect(page.get_by_role("button", name="Apply profile", exact=True)).to_have_count(
        0
    )
    expect(profiles.first).to_have_value("bicycle")
    expect(page.locator(".road-bulk")).to_have_value("")
    assert page.evaluate("window.roadProfiles") == []
    page.get_by_role("button", name="Close panel", exact=True).click()
    page.get_by_role("button", name="Activity list", exact=True).click()
    page.get_by_role("searchbox", name="Search activity names").fill(
        "previously-imported"
    )
    page.locator(".activity-row").filter(has_text="previously-imported").click()
    page.get_by_role("button", name="Travel profile", exact=True).click()
    field = page.locator(".detail-actions select")
    expect(field).to_have_value("never")
    field.select_option("motorcycle")
    expect(field).to_be_enabled()
    page.get_by_role("button", name="Road matching", exact=True).click()
    expect(profiles).to_have_count(2)
    page.get_by_role("button", name="Start matching").click()
    expect(profiles).to_have_count(0)
    expect(page.locator(".road-select-all")).to_be_hidden()
    assert page.evaluate("window.roadProfiles") == ["motorcycle", "bicycle"]
    assert not unexpected


def test_map_framing_settings_and_zoom_request_details(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&farTrack&roadMatching")
    page.get_by_label("Vault passphrase").fill("synthetic GPX framing test")
    page.get_by_role("button", name="Unlock vault").click()
    settings = page.get_by_role("button", name="Integration settings", exact=True)
    settings.click()
    drawer_header = page.locator(".drawer-header")
    expect(
        drawer_header.get_by_role("heading", name="Integration settings")
    ).to_be_visible()
    expect(page.locator(".settings-panel")).to_have_css("border-top-width", "0px")
    expect(drawer_header.get_by_role("button", name="Close panel")).to_be_visible()
    expect(page.locator(".settings-section[open] > summary")).to_have_text(
        "General settings"
    )
    expect(page.locator(".software-versions")).to_be_hidden()
    expect(
        page.locator(".settings-section:not([open]):visible > summary")
    ).to_have_text(
        [
            "Map settings",
            "Activity details",
            "Local road matching",
            "Backup and restore",
        ]
    )
    map_settings = page.locator(".settings-section").filter(has_text="Map settings")
    expect(map_settings.locator("summary svg")).to_be_visible()
    expect(map_settings.get_by_role("heading", name="Heatmap colors")).to_be_hidden()
    open_settings_section(page, "Map settings")
    expect(page.locator(".settings-section[open] > summary")).to_have_text(
        "Map settings"
    )
    expect(map_settings.get_by_role("heading")).to_have_text(
        ["Starting map view", "Heatmap colors"]
    )

    radius = page.get_by_role("slider", name=re.compile("Starting radius"))
    expect(radius).to_have_value("300")
    radius.press("ArrowRight")
    expect(radius).to_have_value("301")
    expect(radius).to_be_enabled()
    fit = page.get_by_role("checkbox", name="Fit to screen")
    fit.check()
    expect(radius).to_be_disabled()
    fit.uncheck()
    expect(radius).to_be_enabled()
    expect(radius).to_have_value("301")
    open_settings_section(page, "Activity details")
    expect(page.locator(".settings-section[open] > summary")).to_have_text(
        "Activity details"
    )
    expect(radius).to_be_hidden()
    drawer_header.get_by_role("button", name="Close panel").click()

    page.wait_for_function("window.mapDetails.at(-1)?.length === 4")
    overview_tolerance = page.evaluate("window.mapDetails.at(-1)[3]")
    zoom = page.get_by_role("button", name="Zoom in")
    for _ in range(7):
        zoom.click()
    page.wait_for_function(
        "overview => window.mapDetails.at(-1)?.[3] < overview",
        arg=overview_tolerance,
    )
    zoomed_detail = page.evaluate("window.mapDetails.at(-1)")
    settings.click()
    open_settings_section(page, "Map settings")
    quality = page.get_by_role("combobox", name="Map detail", exact=True)
    expect(quality).to_have_value("balanced")
    requests = page.evaluate("window.mapRequests")
    quality.select_option("fast")
    page.wait_for_function("count => window.mapRequests > count", arg=requests)
    expect(quality).to_have_value("fast")
    assert page.evaluate("window.mapDetails.at(-1)") == zoomed_detail
    drawer_header.get_by_role("button", name="Close panel").click()

    requests = page.evaluate("window.mapRequests")
    page.get_by_role("button", name="Heatmap", exact=True).click()
    page.wait_for_function(
        "count => window.mapRequests > count && window.mapDetails.at(-1) !== null",
        arg=requests,
    )
    page.get_by_role("button", name="Reset map view").click()
    page.wait_for_function(
        "overview => window.mapDetails.at(-1)?.[3] === overview",
        arg=overview_tolerance,
    )
    assert not unexpected


def test_map_reuses_buffered_geometry_for_a_short_pan(chromium):
    page = chromium.new_page(viewport={"width": 1000, "height": 800})
    unexpected = serve_panel(page)
    page.clock.install()
    page.goto(f"{ORIGIN}/?locked&bulk&farTrack")
    page.get_by_label("Vault passphrase").fill("synthetic map buffer test")
    page.get_by_role("button", name="Unlock vault").click()
    expect(page.locator(".map-summary dd").first).to_have_text("2")
    zoom = page.get_by_role("button", name="Zoom in")
    for _ in range(7):
        zoom.click()
    page.clock.run_for(300)
    page.wait_for_function("window.mapDetails.at(-1)?.[2] <= 64")

    center = page.locator(".map-summary-home strong")
    original_center = center.inner_text()
    window_count = page.evaluate("window.mapRequests")
    page.mouse.move(500, 400)
    page.mouse.down()
    page.mouse.move(540, 430)
    page.mouse.up()
    page.clock.run_for(300)
    expect(center).not_to_have_text(original_center)
    assert page.evaluate("window.mapRequests") == window_count

    page.mouse.move(500, 400)
    page.mouse.down()
    page.mouse.move(950, 710)
    page.mouse.move(985, 780)
    page.mouse.up()
    page.clock.run_for(300)
    page.wait_for_function("count => window.mapRequests > count", arg=window_count)
    assert not unexpected


@pytest.mark.parametrize("width", [390, 2560])
def test_opening_activity_centers_and_fits_its_route(chromium, width):
    page = chromium.new_page(viewport={"width": width, "height": 844})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk")
    page.get_by_label("Vault passphrase").fill("synthetic GPX route framing test")
    unlock_and_open_activities(page)
    page.wait_for_function("window.mapDetails.some(detail => detail !== null)")
    initial_detail = page.evaluate("window.mapDetails.filter(Boolean).at(-1)")
    initial_request_count = page.evaluate("window.mapRequests")

    open_activity(page, "another-synthetic.gpx")
    page.wait_for_function("window.mapFocusRequests.length === 1")
    page.wait_for_function(
        "initial => window.mapDetails.filter(Boolean).at(-1)?.[2] < initial",
        arg=initial_detail[2],
    )
    if width >= 1280:
        page.wait_for_function(
            "width => Math.abs(document.querySelector('trackatlas-panel').shadowRoot"
            ".querySelector('#activity-drawer').getBoundingClientRect().width"
            " - Math.min(1040, width - 40)) < 1",
            arg=width,
        )
        page.wait_for_function(
            """() => {
              const label = document.querySelector('trackatlas-panel').shadowRoot
                .querySelector('.map-summary-home strong').textContent;
              return Number(label.split('·')[1]) > 0.045;
            }"""
        )
    fitted_detail = page.evaluate("window.mapDetails.filter(Boolean).at(-1)")

    assert fitted_detail[2] < initial_detail[2]
    assert fitted_detail[:2] != initial_detail[:2]
    if width >= 1280:
        assert fitted_detail[1] > 0.035
    assert page.evaluate("window.mapFocusRequests") == ["other"]
    assert page.evaluate("window.mapRequests") > initial_request_count
    expect(page.get_by_role("heading", name="another-synthetic.gpx")).to_be_focused()
    assert not unexpected


@pytest.mark.parametrize("width", [390, 1440])
@pytest.mark.parametrize("fit_tracks", [False, True])
def test_map_mode_switch_preserves_pan_and_zoom(chromium, width, fit_tracks):
    page = chromium.new_page(viewport={"width": width, "height": 844})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&farTrack")
    page.get_by_label("Vault passphrase").fill("synthetic map camera test")
    page.get_by_role("button", name="Unlock vault").click()
    summary = page.locator(".map-summary dd").first
    expect(summary).to_have_text("2")
    if fit_tracks:
        page.get_by_role("button", name="Integration settings", exact=True).click()
        open_settings_section(page, "Map settings")
        page.get_by_role("checkbox", name="Fit to screen").check()
        page.locator(".drawer-header").get_by_role("button", name="Close panel").click()
        expect(summary).to_have_text("2")

    canvas = page.locator("canvas").first
    initial_image = canvas.evaluate("canvas => canvas.toDataURL()")
    for _ in range(7):
        page.get_by_role("button", name="Zoom in").click()
    bounds = canvas.bounding_box()
    x = bounds["x"] + bounds["width"] / 2
    y = bounds["y"] + bounds["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 45, y + 35, steps=5)
    page.mouse.up()
    page.wait_for_function("window.mapDetails.at(-1) !== null")
    center = page.locator(".map-summary-home strong").inner_text()
    detail = page.evaluate("window.mapDetails.at(-1)")
    panned_image = canvas.evaluate("canvas => canvas.toDataURL()")
    assert panned_image != initial_image

    for mode in ["Heatmap", "Routes", "Heatmap", "Routes"]:
        requests = page.evaluate("window.mapRequests")
        page.get_by_role("button", name=mode, exact=True).click()
        page.wait_for_function("count => window.mapRequests > count", arg=requests)
        expect(summary).to_have_text("2")
        expect(page.locator(".map-summary-home strong")).to_have_text(center)
        assert page.evaluate("window.mapDetails.at(-1)") == detail
    assert canvas.evaluate("canvas => canvas.toDataURL()") == panned_image

    page.get_by_role("button", name="Reset map view").click()
    expect(summary).to_have_text("2")
    assert canvas.evaluate("canvas => canvas.toDataURL()") == initial_image
    assert not unexpected


def test_map_restores_the_unlocked_vault_view_on_page_load(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&restoreMap")
    page.get_by_label("Vault passphrase").fill("synthetic GPX map view test")
    page.get_by_role("button", name="Unlock vault").click()
    heatmap = page.get_by_role("button", name="Heatmap", exact=True)
    expect(heatmap).to_have_attribute("aria-pressed", "true")
    expect(page.locator(".map-summary dd").first).to_have_text("1")
    activities = page.get_by_role("button", name="Activity list", exact=True)
    expect(activities.locator("strong")).to_have_text("1 activity")
    expect(activities).to_have_attribute(
        "aria-description", "1 activity · Full history"
    )
    page.get_by_role("button", name="Filter by rating").click()
    expect(page.get_by_role("slider", name="Lowest rating")).to_have_value("5")
    expect(page.get_by_role("slider", name="Highest rating")).to_have_value("5")
    assert not unexpected


def test_map_date_slider_and_text_fields_use_only_months_with_activities(chromium):
    page = chromium.new_page(viewport={"width": 390, "height": 844})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&gpxCalendar")
    page.get_by_label("Vault passphrase").fill("synthetic map date test")
    page.get_by_role("button", name="Unlock vault").click()
    dates = page.get_by_role("button", name="Filter by date")
    dates.click()
    start = page.get_by_role("textbox", name="Edit start month")
    start_year = page.get_by_role("textbox", name="Edit start year")
    end = page.get_by_role("textbox", name="Edit end month")
    end_year = page.get_by_role("textbox", name="Edit end year")
    expect(start).to_have_value("03")
    expect(start_year).to_have_value("2025")
    expect(end).to_have_value("02")
    expect(end_year).to_have_value("2026")
    start.select_text()
    start.press_sequentially("sdf/-")
    expect(start).to_have_value("03")
    assert start_year.evaluate("""field => {
      const clipboardData = new DataTransfer();
      clipboardData.setData('text/plain', '20x5');
      return !field.dispatchEvent(new ClipboardEvent('paste', {
        clipboardData, bubbles: true, cancelable: true,
      }));
    }""")
    expect(start_year).to_have_value("2025")
    handle = page.get_by_role("slider", name="End month", exact=True)
    expect(handle).to_have_attribute("max", "2")
    handle.press("ArrowLeft")
    expect(end).to_have_value("01")
    expect(end_year).to_have_value("2026")
    expect(page.locator(".map-summary dd").first).to_have_text("2")
    start.fill("1")
    start.press("Tab")
    expect(start_year).to_be_focused()
    start_year.fill("2026")
    start_year.press("Enter")
    expect(start).to_have_value("01")
    expect(start_year).to_have_value("2026")
    expect(page.locator(".map-summary dd").first).to_have_text("1")
    start.fill("04")
    start_year.fill("2025")
    start_year.press("Enter")
    expect(start_year).to_have_js_property(
        "validationMessage", "Enter a month and year with matching activities."
    )
    expect(page.locator(".map-summary dd").first).to_have_text("1")
    dates.click()
    dates.click()
    expect(start).to_have_value("01")
    expect(start_year).to_have_value("2026")
    expect(handle).to_have_attribute("max", "2")
    dates.click()
    page.get_by_role("button", name="Activity list", exact=True).click()
    expect(page.locator(".activity-list .row-name")).to_have_count(1)
    expect(page.locator(".activity-list summary")).to_have_count(0)
    assert page.evaluate("window.lastListRecordedCalendar") is False
    assert not unexpected


def test_heatmap_colors_count_distinct_activities_and_cap_at_five(chromium):
    page = chromium.new_page(viewport={"width": 800, "height": 800})
    tile_requests = []
    unexpected = serve_panel(page, tile_requests)
    page.goto(f"{ORIGIN}/?locked&bulk&heatContrast&osmAllowed")
    page.get_by_label("Vault passphrase").fill("synthetic GPX heatmap test")
    page.get_by_role("button", name="Unlock vault").click()
    tiles = page.locator(".map-tiles")
    expect(tiles).to_have_css("filter", "none")
    page.get_by_role("button", name="Heatmap", exact=True).click()
    expect(page.get_by_text("Overlapping tracks", exact=False)).to_be_visible()
    expect(page.get_by_text("5+ tracks", exact=True)).to_be_visible()
    expect(tiles).to_have_css("filter", re.compile(r"invert"))
    sample_heatmap = """
        () => {
          const panel = document.querySelector("trackatlas-panel");
          const canvas = panel.shadowRoot.querySelector("canvas");
          const ratio = canvas.width / canvas.clientWidth;
          const context = canvas.getContext("2d");
          const sample = (x, y) => Array.from(
            context.getImageData(x * ratio, y * ratio, 1, 1).data
          );
          // OSM Mercator has a slightly different scale than the local projection.
          const north = 300 / 6371;
          const adjustment = Math.asinh(Math.tan(north)) / north;
          const scale = 800 / (2 * 300 * adjustment);
          const levels = [-1.4, .51, .63, .75, .87, 1.88]
            .map(lon => sample(400 + lon * scale * 111.195, 400));
          return [levels, sample(340, 400), sample(200, 412)];
        }
    """
    levels, gap, beside = page.evaluate(sample_heatmap)
    assert levels == [
        [204, 209, 209, 255],
        [217, 157, 157, 255],
        [230, 105, 105, 255],
        [242, 52, 52, 255],
        [255, 0, 0, 255],
        [255, 0, 0, 255],
    ]
    assert gap[3] == beside[3] == 0
    page.get_by_role("button", name="Integration settings").click()
    open_settings_section(page, "Map settings")
    settings = page.get_by_role("form", name="Heatmap colors")
    preview = settings.locator("canvas")
    default_preview = preview.evaluate("canvas => canvas.toDataURL()")
    start = settings.get_by_label("Start color · #CCD1D1")
    end = settings.get_by_label("End color · #FF0000")
    assert start.bounding_box()["y"] == end.bounding_box()["y"]
    assert start.bounding_box()["x"] < end.bounding_box()["x"]
    settings.get_by_label("Start color · #CCD1D1").click()
    settings.get_by_role("button", name="Blue", exact=True).click()
    settings.get_by_label("End color · #FF0000").click()
    settings.get_by_role("button", name="Green", exact=True).click()
    settings.get_by_label("Color steps").select_option("10")
    expect(page.locator(".map-heat-legend")).to_contain_text("10+ tracks")
    expect(page.locator(".map-heat-legend small")).to_have_text(
        "Overlapping tracks · 10 color steps"
    )
    settings.get_by_label("Color steps").select_option("4")
    assert preview.evaluate("canvas => canvas.toDataURL()") != default_preview
    expect(settings.get_by_role("button", name=re.compile(r"^Save"))).to_have_count(0)
    expect(settings.get_by_role("status")).to_have_text("Heatmap colors saved.")
    page.get_by_role("button", name="Close panel").click()
    expect(page.get_by_text("4+ tracks", exact=True)).to_be_visible()
    custom_levels, _, _ = page.evaluate(sample_heatmap)
    assert custom_levels == [
        [37, 99, 235, 255],
        [32, 120, 181, 255],
        [27, 142, 128, 255],
        [22, 163, 74, 255],
        [22, 163, 74, 255],
        [22, 163, 74, 255],
    ]
    page.get_by_role("button", name="Routes", exact=True).click()
    expect(tiles).to_have_css("filter", "none")
    assert tile_requests and not unexpected


@pytest.mark.parametrize(("stored", "total"), [(0, 2), (10, 12)])
def test_heatmap_total_steps_preserve_saved_settings(chromium, stored, total):
    page = chromium.new_page(viewport={"width": 390, "height": 844})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&heatSteps={stored}")
    page.get_by_label("Vault passphrase").fill("synthetic heatmap settings")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Heatmap", exact=True).click()
    legend = page.locator(".map-heat-legend")
    expect(legend).to_contain_text(f"{total}+ tracks")
    expect(legend.locator("small")).to_contain_text(f"{total} color steps")
    page.get_by_role("button", name="Integration settings").click()
    open_settings_section(page, "Map settings")
    settings = page.get_by_role("form", name="Heatmap colors")
    steps = settings.get_by_label("Color steps")
    expect(steps).to_have_value(str(total))
    assert steps.locator("option").all_text_contents() == [
        str(number) for number in range(2, 13)
    ]
    steps.select_option("6")
    expect(settings.get_by_role("status")).to_have_text("Heatmap colors saved.")
    assert (
        page.evaluate(
            """() => window.vaultRequests
          .filter(request => request.action === "set_heatmap_style").at(-1).steps"""
        )
        == 4
    )
    expect(legend).to_contain_text("6+ tracks")
    expect(legend.locator("small")).to_contain_text("6 color steps")
    assert not unexpected


@pytest.mark.parametrize("width", [320, 768, 1440])
def test_settings_select_arrows_are_inset_and_support_forced_colors(chromium, width):
    page = chromium.new_page(viewport={"width": width, "height": 900})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked")
    page.get_by_label("Vault passphrase").fill("synthetic settings")
    page.get_by_role("button", name="Unlock vault").click()
    page.get_by_role("button", name="Integration settings").click()
    selects = page.locator(".settings-content select")
    assert selects.count() >= 3
    for select in selects.all():
        expect(select).to_have_css("appearance", "none")
        expect(select).to_have_css("padding-right", "32px")
        expect(select).to_have_css(
            "background-position", "calc(100% - 16px) 50%, calc(100% - 12px) 50%"
        )
    page.emulate_media(forced_colors="active")
    for select in selects.all():
        expect(select).to_have_css("appearance", "auto")
        expect(select).to_have_css("background-image", "none")
    assert not unexpected


@pytest.mark.parametrize("width,dark", [(320, False), (768, True), (1440, True)])
def test_route_picker_palette_keyboard_and_legacy_color(chromium, width, dark):
    page = chromium.new_page(viewport={"width": width, "height": 900})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&metadata" + ("&dark" if dark else ""))
    page.get_by_label("Vault passphrase").fill("synthetic palette test")
    unlock_and_open_activities(page)
    open_classifications(page)
    page.get_by_role("button", name="Add category", exact=True).click()
    trigger = page.locator("#classification-editor .category-color-picker summary")
    trigger.click()
    swatches = page.locator("#classification-editor .category-swatches button")
    assert swatches.evaluate_all("items => items.map(item => item.value)") == [
        "#2563EB",
        "#E53935",
        "#F57C00",
        "#9333EA",
        "#16A34A",
        "#EC4899",
        "#06B6D4",
        "#EAB308",
        "#4338CA",
        "#00897B",
        "#84CC16",
        "#B45329",
    ]
    expect(swatches.nth(0)).to_have_attribute("aria-pressed", "true")
    assert swatches.evaluate_all("items => items.every(item => !item.textContent)")
    boxes = [swatch.bounding_box() for swatch in swatches.all()]
    assert len({round(box["y"]) for box in boxes}) == 2
    assert all(abs(box["width"] - box["height"]) < 1 for box in boxes)
    swatches.nth(0).focus()
    page.keyboard.press("ArrowDown")
    expect(swatches.nth(6)).to_be_focused()
    page.keyboard.press("ArrowRight")
    expect(swatches.nth(7)).to_be_focused()
    page.keyboard.press("End")
    expect(swatches.nth(11)).to_be_focused()
    page.keyboard.press("Home")
    page.keyboard.press("ArrowLeft")
    expect(swatches.nth(11)).to_be_focused()
    page.keyboard.press("Enter")
    expect(trigger).to_be_focused()
    expect(trigger).to_have_attribute("aria-label", "Track color · #B45329")
    page.get_by_role("textbox", name="Name", exact=True).fill("Synthetic copper")
    page.get_by_role("button", name="Save classification").click()
    expect(page.get_by_text("Classification saved.", exact=True)).to_be_visible()
    page.get_by_role("button", name="Edit classification Synthetic copper").click()
    expect(trigger).to_have_attribute("aria-label", "Track color · #B45329")
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    # Old colors remain valid and are never coerced into the replacement palette.
    assert page.evaluate("""async () => {
      const {routeColor} = await import(
        '/trackatlas-assets/test-version/route-colors.js');
      return [routeColor('#FF1493'), routeColor('#abcdef'), routeColor(null),
              routeColor('red'), routeColor('#123')];
    }""") == ["#FF1493", "#abcdef", "#2563EB", "#2563EB", "#2563EB"]
    assert not unexpected


def test_route_strokes_keep_colors_and_follow_actual_map_background(chromium):
    page = chromium.new_page(viewport={"width": 800, "height": 800})
    unexpected = serve_panel(page, [])
    page.goto(f"{ORIGIN}/?locked&dark")
    result = page.evaluate("""async () => {
      const {ActivityMap} = await import(
        '/trackatlas-assets/test-version/activity-map.js');
      const surface = document.createElement('div');
      surface.style.backgroundColor = '#161B22';
      const canvas = document.createElement('canvas');
      canvas.style.width = '400px'; canvas.style.height = '400px';
      const tiles = document.createElement('div');
      const attribution = document.createElement('div');
      surface.append(canvas, tiles, attribution); document.body.append(surface);
      const ctx = canvas.getContext('2d');
      const strokes = [];
      const stroke = ctx.stroke.bind(ctx);
      ctx.stroke = (...args) => {
        strokes.push([ctx.strokeStyle, ctx.lineWidth, ctx.globalAlpha,
                      ctx.lineCap, ctx.lineJoin, ctx.shadowColor, ctx.shadowBlur]);
        stroke(...args);
      };
      const map = new ActivityMap(canvas, tiles, attribution, () => {}, () => {});
      map.setRoutes({route: [[[0, 0], [1, 1]]]}, [0, 0]);
      const dark = strokes.slice(-2);
      surface.style.backgroundColor = '#eeeeee'; map.draw();
      const light = strokes.slice(-2);
      map.setRoutes({route: [[[0, 0], [1, 1]]]}, [0, 0], {route: '#FF1493'});
      const legacy = strokes.slice(-2);
      map.selectRoute('route');
      map.setSpeedGradient('route', [[0, 0, 1, 1, 1, 1]]);
      const selected = strokes.slice(-3);
      map.selectRoute(undefined);
      map.setSpeedGradient(undefined, []);
      map.setRoutes({route: [[[0, 0], [1, 1]]]}, [0, 0]);
      surface.style.backgroundColor = '#161B22'; map.setBasemap(true);
      const osm = strokes.slice(-2);
      map.disconnect(); surface.remove();
      return {dark, light, legacy, selected, osm};
    }""")
    for mode in ("dark", "light", "osm"):
        assert result[mode][1] == [
            "#2563eb",
            4,
            1,
            "round",
            "round",
            "rgba(0, 0, 0, 0)",
            0,
        ]
        expected_outline = "#161b22" if mode == "dark" else "#ffffff"
        assert result[mode][0][:2] == [expected_outline, 6]
        assert result[mode][0][2] == pytest.approx(0.9)
    assert result["legacy"][1][0] == "#ff1493"
    assert result["selected"][0][0:2] == ["#000000", 10]
    assert result["selected"][0][5:] == ["rgba(0, 0, 0, 0.65)", 3]
    assert [stroke[1] for stroke in result["selected"][1:]] == [6, 6]
    assert not unexpected


@pytest.mark.parametrize("width", [320, 768, 1440])
@pytest.mark.parametrize("language", ["en", "fi-FI"])
def test_month_totals_include_all_api_pages_without_paging(chromium, width, language):
    page = chromium.new_page(viewport={"width": width, "height": 900})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&monthTotals&deletePaging&language={language}")
    page.locator('#vault-entry input[type="password"]').fill("synthetic monthly totals")
    page.get_by_role(
        "button",
        name="Avaa holvin lukitus" if language == "fi-FI" else "Unlock vault",
        exact=True,
    ).click()
    page.get_by_role(
        "button",
        name="Aktiviteettiluettelo" if language == "fi-FI" else "Activity list",
        exact=True,
    ).click()
    listing = page.locator(".activity-list")
    expect(listing.locator(".activity-row")).to_have_count(3)
    heading = listing.locator(".activity-month > summary")
    year = listing.locator('details[data-period="2026"] > summary')
    expect(heading).to_have_css("font-weight", "600")
    expect(heading.locator(".activity-group-totals")).to_have_css("font-weight", "400")
    expect(year.locator(".activity-group-totals")).to_have_css("font-weight", "400")
    if language == "fi-FI":
        expect(heading).to_have_text("marraskuu (3) · 2 307 km · 1 pv 10 t 19 min")
        expect(year).to_have_text("2026 · 2 307 km")
    else:
        expect(heading).to_have_text("November (3) · 2,307 km · 1 day 10 hr 19 min")
        expect(year).to_have_text("2026 · 2,307 km")
    expect(page.locator(".previous, .next")).to_have_count(0)
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    assert not unexpected


def test_year_distance_includes_closed_months_and_marks_missing_data(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&monthTotals&yearTotals&deletePaging")
    page.get_by_label("Vault passphrase").fill("synthetic yearly totals")
    unlock_and_open_activities(page)
    listing = page.locator(".activity-list")
    expect(listing.locator('details[data-period="2026"] > summary')).to_have_text(
        "2026 · 3,410 km (4/5)"
    )
    expect(listing.locator('details[data-period="2025"] > summary')).to_have_text(
        "2025 · 720 km"
    )
    expect(listing.locator('details[data-period="2026-03"]')).not_to_have_attribute(
        "open", ""
    )
    assert not unexpected


def test_heatmap_reuses_paths_and_culls_only_offscreen_activities(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(ORIGIN)
    result = page.evaluate("""async () => {
      const {ActivityMap} = await import(
        '/trackatlas-assets/test-version/activity-map.js');
      const surface = document.createElement('div');
      const canvas = document.createElement('canvas');
      canvas.style.width = '500px'; canvas.style.height = '400px';
      const tiles = document.createElement('div');
      const attribution = document.createElement('div');
      surface.append(canvas, tiles, attribution); document.body.append(surface);
      const OriginalPath = window.Path2D;
      const originalStroke = CanvasRenderingContext2D.prototype.stroke;
      let paths = 0, strokes = 0;
      window.Path2D = class extends OriginalPath {
        constructor() { super(); paths++; }
      };
      CanvasRenderingContext2D.prototype.stroke = function(...args) {
        if (this.canvas !== canvas && this.canvas.width === 500) strokes++;
        return originalStroke.apply(this, args);
      };
      const map = new ActivityMap(canvas, tiles, attribution, () => {}, () => {});
      try {
        const crossing = [[[0, -10], [0, 10]]];
        const visible = [[[0, -0.3], [0, 0.3]]];
        const offscreen = [[[5, 0], [5, 0.1]]];
        map.setHeat([crossing, visible, offscreen], [0, 0]);
        const image = canvas.toDataURL();
        const first = {paths, strokes, color: [...canvas.getContext('2d')
          .getImageData(240, 200, 1, 1).data]};
        paths = strokes = 0;
        map.draw();
        const repeated = {paths, strokes, identical: image === canvas.toDataURL()};
        paths = strokes = 0;
        map.zoom(2);
        const zoomed = {paths, strokes};
        paths = strokes = 0;
        map.setHeat([visible], [0, 0]);
        const replaced = {paths, strokes};
        map.clear(true);
        const cleared = [canvas.width, canvas.height];
        paths = strokes = 0;
        map.setHeat([offscreen], [0, 0]);
        const afterClear = {paths, strokes};
        return {first, repeated, zoomed, replaced, cleared, afterClear};
      } finally {
        map.disconnect(); surface.remove();
        window.Path2D = OriginalPath;
        CanvasRenderingContext2D.prototype.stroke = originalStroke;
      }
    }""")
    assert result["first"] == {
        "paths": 3,
        "strokes": 2,
        "color": [217, 157, 157, 255],
    }
    assert result["repeated"] == {"paths": 0, "strokes": 2, "identical": True}
    assert result["zoomed"] == {"paths": 3, "strokes": 3}
    assert result["replaced"] == {"paths": 1, "strokes": 1}
    assert result["cleared"] == [0, 0]
    assert result["afterClear"] == {"paths": 1, "strokes": 0}
    assert not unexpected


def test_route_culling_preserves_crossing_and_selected_tracks(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(ORIGIN)
    result = page.evaluate("""async () => {
      const {ActivityMap} = await import(
        '/trackatlas-assets/test-version/activity-map.js');
      const surface = document.createElement('div');
      const canvas = document.createElement('canvas');
      canvas.style.width = '500px'; canvas.style.height = '400px';
      const tiles = document.createElement('div');
      const attribution = document.createElement('div');
      surface.append(canvas, tiles, attribution); document.body.append(surface);
      const ctx = canvas.getContext('2d');
      const stroke = ctx.stroke.bind(ctx);
      let strokes = 0;
      ctx.stroke = (...args) => { strokes++; stroke(...args); };
      const map = new ActivityMap(canvas, tiles, attribution, () => {}, () => {});
      map.setRoutes({
        crossing: [[[0, -10], [0, 10]]],
        visible: [[[0, -0.3], [0, 0.3]]],
        offscreen: [[[5, 0], [5, 0.1]]],
      }, [0, 0]);
      const initial = strokes;
      strokes = 0;
      map.selectRoute('offscreen');
      const selected = {strokes, id: map.selection};
      strokes = 0;
      map.selectRoute(undefined);
      strokes = 0;
      map.zoom(2);
      const zoomed = strokes;
      map.disconnect(); surface.remove();
      return {initial, selected, zoomed};
    }""")
    assert result == {
        "initial": 4,
        "selected": {"strokes": 6, "id": "offscreen"},
        "zoomed": 6,
    }
    assert not unexpected


def test_heatmap_pan_reuses_paths_and_reveals_offscreen_track(chromium):
    page = chromium.new_page(viewport={"width": 900, "height": 700})
    unexpected = serve_panel(page)
    page.goto(ORIGIN)
    page.evaluate("""async () => {
      const {ActivityMap} = await import(
        '/trackatlas-assets/test-version/activity-map.js');
      const surface = document.createElement('div');
      const canvas = document.createElement('canvas');
      canvas.style.cssText =
        'position:fixed;left:0;top:0;width:500px;height:400px;z-index:9999';
      const tiles = document.createElement('div');
      const attribution = document.createElement('div');
      surface.append(canvas, tiles, attribution); document.body.append(surface);
      const OriginalPath = window.Path2D;
      const originalStroke = CanvasRenderingContext2D.prototype.stroke;
      window.mapPanStats = {paths: 0, strokes: 0};
      window.Path2D = class extends OriginalPath {
        constructor() { super(); window.mapPanStats.paths++; }
      };
      CanvasRenderingContext2D.prototype.stroke = function(...args) {
        if (this.canvas !== canvas && this.canvas.width === 500) {
          window.mapPanStats.strokes++;
        }
        return originalStroke.apply(this, args);
      };
      const map = new ActivityMap(canvas, tiles, attribution, () => {}, () => {});
      map.setHeat([
        [[[0, -0.3], [0, 0.3]]],
        [[[5, -0.3], [5, 0.3]]],
      ], [0, 0]);
      window.mapPanStats.paths = window.mapPanStats.strokes = 0;
      window.testPanMap = map;
      window.cleanPanMap = () => {
        map.disconnect(); surface.remove();
        window.Path2D = OriginalPath;
        CanvasRenderingContext2D.prototype.stroke = originalStroke;
      };
    }""")
    page.mouse.move(250, 200)
    page.mouse.down()
    page.mouse.move(250, 550)
    page.mouse.up()
    page.wait_for_function("window.mapPanStats.strokes > 0")
    stats = page.evaluate("""() => ({
      ...window.mapPanStats, latitude: window.testPanMap.center[0],
    })""")
    assert stats["paths"] == 0
    assert stats["strokes"] == 1
    assert stats["latitude"] > 4
    page.evaluate("window.cleanPanMap()")
    assert not unexpected


def test_month_duration_marks_missing_measurements(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&monthTotals&partialTotals&deletePaging")
    page.get_by_label("Vault passphrase").fill("synthetic partial totals")
    unlock_and_open_activities(page)
    expect(page.locator(".activity-month > summary")).to_have_text(
        "November (3) · 2,307 km · 1 day 10 hr 19 min (2/3)"
    )
    assert not unexpected


@pytest.mark.parametrize("mode", ["routes", "heatmap"])
def test_name_search_is_local_and_keeps_map_and_filters(chromium, mode):
    page = chromium.new_page(viewport={"width": 1440, "height": 900})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&mapLibrary=66&liveFilters")
    page.get_by_label("Vault passphrase").fill("synthetic local search")
    page.get_by_role("button", name="Unlock vault").click()
    if mode == "heatmap":
        page.get_by_role("button", name="Heatmap", exact=True).click()
    page.get_by_role("button", name="Activity list", exact=True).click()
    listing = page.locator(".activity-list")
    expect(listing.locator(".activity-row")).to_have_count(68)
    page.wait_for_function("window.mapDetails.at(-1)?.length === 4")
    page.wait_for_timeout(300)
    before = page.evaluate("""() => ({
      maps: window.mapRequests,
      lists: window.listRequests,
      ids: window.lastMapActivityIds,
      image: document.querySelector("trackatlas-panel").shadowRoot
        .querySelector("canvas").toDataURL(),
    })""")
    search = page.get_by_role("searchbox", name="Search activity names")
    search.fill("synthetic-map-6")
    expect(listing.locator(".activity-row")).to_have_count(7)
    search.fill("unique note content")
    expect(listing.locator(".activity-row")).to_have_count(0)
    search.fill("another")
    expect(listing.locator(".row-name")).to_have_text(["another-synthetic.gpx"])
    search.clear()
    expect(listing.locator(".activity-row")).to_have_count(68)
    page.wait_for_timeout(300)
    after = page.evaluate("""() => ({
      maps: window.mapRequests,
      lists: window.listRequests,
      ids: window.lastMapActivityIds,
      image: document.querySelector("trackatlas-panel").shadowRoot
        .querySelector("canvas").toDataURL(),
    })""")
    assert after == before

    page.locator("#activity-filter-heading").click()
    page.get_by_role("button", name="At least 4 stars").click()
    expect(listing.locator(".row-name")).to_have_text(["another-synthetic.gpx"])
    expect(page.locator(".map-summary dd").first).to_have_text("1")
    assert page.evaluate("window.lastMapActivityIds") == ["other"]
    search.fill("previously")
    expect(listing.locator(".activity-row")).to_have_count(0)
    expect(page.locator(".map-summary dd").first).to_have_text("1")
    search.clear()
    expect(listing.locator(".row-name")).to_have_text(["another-synthetic.gpx"])
    assert not unexpected


def test_name_search_handles_canonical_scandinavian_characters(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&unicodeNames")
    page.get_by_label("Vault passphrase").fill("synthetic unicode search")
    unlock_and_open_activities(page)
    search = page.get_by_role("searchbox", name="Search activity names")
    names = page.locator(".activity-list .row-name")
    requests = page.evaluate("() => [window.mapRequests, window.listRequests]")
    for query in ("itä", "ITÄ", "ita\u0308", "åNGSTRÖM", "a\u030angstro\u0308m"):
        search.fill(query)
        expect(names).to_have_text(["Ita\u0308 A\u030angstro\u0308m"])
    search.fill("ita")
    expect(names).to_have_count(0)
    assert page.evaluate("() => [window.mapRequests, window.listRequests]") == requests
    assert not unexpected


@pytest.mark.parametrize("width", [320, 1440])
def test_activity_search_focus_outline_is_not_clipped(chromium, width):
    page = chromium.new_page(viewport={"width": width, "height": 844})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk")
    page.get_by_label("Vault passphrase").fill("synthetic focus test")
    unlock_and_open_activities(page)
    search = page.get_by_role("searchbox", name="Search activity names")
    search.focus()
    page.keyboard.press("Tab")
    page.keyboard.press("Shift+Tab")
    expect(search).to_be_focused()
    bounds = search.evaluate("""input => {
      const box = input.getBoundingClientRect();
      const style = getComputedStyle(input);
      const extension = parseFloat(style.outlineWidth) +
        parseFloat(style.outlineOffset);
      const clipping = [];
      for (let ancestor = input.parentElement; ancestor;
           ancestor = ancestor.parentElement) {
        const overflow = getComputedStyle(ancestor).overflowX;
        if (overflow !== "visible") {
          const rect = ancestor.getBoundingClientRect();
          clipping.push([rect.left, rect.right]);
        }
      }
      return {left: box.left - extension, right: box.right + extension, clipping,
        outline: style.outlineStyle, width: style.outlineWidth};
    }""")
    assert bounds["outline"] != "none"
    assert bounds["width"] == "2px"
    for left, right in bounds["clipping"]:
        assert bounds["left"] >= left - 0.1
        assert bounds["right"] <= right + 0.1
    assert not unexpected


@pytest.mark.parametrize("width", [390, 1440])
def test_editing_a_searched_activity_does_not_reload_or_filter_the_map(chromium, width):
    page = chromium.new_page(viewport={"width": width, "height": 844})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&mapLibrary=12")
    page.get_by_label("Vault passphrase").fill("synthetic editor test")
    unlock_and_open_activities(page)
    page.wait_for_function("window.mapDetails.at(-1)?.length === 4")
    page.get_by_role("searchbox", name="Search activity names").fill("another")
    open_activity(page, "another-synthetic.gpx")
    page.wait_for_function("window.mapFocusRequests.length === 1")
    page.wait_for_timeout(600)
    before = page.evaluate("""() => ({
      maps: window.mapRequests, lists: window.listRequests,
      ids: window.lastMapActivityIds,
      image: document.querySelector("trackatlas-panel").shadowRoot
        .querySelector("canvas").toDataURL()
    })""")
    page.get_by_role("button", name="Edit activity").click()
    expect(page.get_by_role("group", name="Edit activity")).to_be_visible()
    page.wait_for_timeout(500)
    after = page.evaluate("""() => ({
      maps: window.mapRequests, lists: window.listRequests,
      ids: window.lastMapActivityIds,
      image: document.querySelector("trackatlas-panel").shadowRoot
        .querySelector("canvas").toDataURL()
    })""")
    assert after == before
    assert not unexpected


def test_delayed_route_viewport_update_does_not_apply_list_search_to_map(chromium):
    page = chromium.new_page(viewport={"width": 1440, "height": 844})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&mapLibrary=12&delayFocusedViewport")
    page.get_by_label("Vault passphrase").fill("synthetic delayed map")
    unlock_and_open_activities(page)
    page.wait_for_function("window.mapDetails.at(-1)?.length === 4")
    page.get_by_role("searchbox", name="Search activity names").fill("another")
    open_activity(page, "another-synthetic.gpx")
    page.wait_for_function("typeof window.releaseFocusedViewport === 'function'")
    requests = page.evaluate("window.mapRequests")
    page.get_by_role("button", name="Edit activity").click()
    expect(page.get_by_role("group", name="Edit activity")).to_be_visible()
    assert page.evaluate("window.mapRequests") == requests
    page.evaluate("window.releaseFocusedViewport()")
    page.wait_for_timeout(500)
    assert page.evaluate("window.mapRequests") == requests
    assert len(page.evaluate("window.lastMapActivityIds")) == 14
    expect(page.locator(".map-summary dd").first).to_have_text("14")
    assert not unexpected


@pytest.mark.parametrize("width", [390, 1440])
def test_name_search_and_calendar_share_bulk_selection(chromium, width):
    page = chromium.new_page(
        viewport={"width": width, "height": 844}, has_touch=width == 390
    )
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&gpxCalendar")
    page.get_by_label("Vault passphrase").fill("synthetic activity selection")
    unlock_and_open_activities(page)
    search = page.get_by_role("searchbox", name="Search activity names")
    listing = page.locator(".activity-list")
    expect(listing.locator("summary").first).to_be_visible()
    listing.locator('details[data-period="2024"] > summary').click()
    listing.locator('details[data-period="2024-01"] > summary').click()
    listing.get_by_role(
        "checkbox", name="Select activity previously-imported.gpx"
    ).check()

    search.fill("  THER-SYN  ")
    expect(listing.locator("summary")).to_have_count(0)
    expect(listing.locator(".row-name")).to_have_text(["another-synthetic.gpx"])
    listing.get_by_role(
        "checkbox", name="Select activity another-synthetic.gpx"
    ).check()
    search.fill("%")
    expect(page.get_by_text("No activities match your search.")).to_be_visible()
    expect(listing.locator(".activity-row")).to_have_count(0)
    search.clear()
    expect(listing.locator("summary").first).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")

    page.get_by_role("button", name="Bulk edit classifications (2)").click()
    expect(
        page.locator("#bulk-editor").get_by_role("group", name="Selected activities")
    ).to_have_count(0)
    page.get_by_role("button", name="Synthetic bicycle", exact=True).click()
    page.get_by_role("button", name="Apply to selected activities").click()
    expect(page.get_by_text("Classification changes saved.")).to_be_visible()
    expect(listing.get_by_role("checkbox", checked=True)).to_have_count(0)
    for filename in ("previously-imported.gpx", "another-synthetic.gpx"):
        open_activity(page, filename)
        page.get_by_role("button", name="Edit activity", exact=True).click()
        expect(page.get_by_role("button", name="Synthetic bicycle")).to_have_attribute(
            "aria-pressed", "true"
        )
        page.get_by_role("button", name="Cancel", exact=True).click()
        page.locator(".activity-detail .detail-close").click()
    assert not unexpected


@pytest.mark.parametrize(
    ("width", "language", "label"),
    [
        (320, "en", "Clear selections"),
        (1440, "fi", "Tyhjennä valinnat"),
    ],
)
def test_clear_selections_also_clears_hidden_search_results(
    chromium, width, language, label
):
    page = chromium.new_page(viewport={"width": width, "height": 844})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&liveFilters&language={language}")
    passphrase = "Holvin tunnuslause" if language == "fi" else "Vault passphrase"
    page.get_by_label(passphrase).fill("synthetic clear selections")
    if language == "fi":
        page.get_by_role("button", name="Avaa holvin lukitus").click()
        page.get_by_role("button", name="Aktiviteettiluettelo", exact=True).click()
        search = page.get_by_role("searchbox", name="Hae aktiviteetin nimellä")
    else:
        unlock_and_open_activities(page)
        search = page.get_by_role("searchbox", name="Search activity names")
    clear = page.get_by_role("button", name=label)
    expect(clear).to_be_disabled()
    search.fill("previously")
    page.locator('.activity-list input[type="checkbox"]').check()
    search.fill("another")
    page.locator('.activity-list input[type="checkbox"]').check()
    if language == "en":
        page.locator("#activity-filter-heading").click()
        page.get_by_role("button", name="At least 4 stars").click()
        expect(page.locator(".map-summary dd").first).to_have_text("1")
    search.fill("no match")
    expect(clear).to_be_enabled()
    clear.focus()
    clear.press("Enter")
    expect(clear).to_be_disabled()
    expect(search).to_have_value("no match")
    search.clear()
    expect(page.locator('.activity-list input[type="checkbox"]:checked')).to_have_count(
        0
    )
    assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
    assert not unexpected


def test_select_all_search_results_preserves_other_selections(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&gpxCalendar")
    page.get_by_label("Vault passphrase").fill("synthetic select all search test")
    unlock_and_open_activities(page)
    search = page.get_by_role("searchbox", name="Search activity names")
    listing = page.locator(".activity-list")
    search.fill("previously-imported")
    listing.get_by_role("checkbox").check()
    search.fill("-feb")
    select_all = page.get_by_role("checkbox", name="Select all search results (2)")
    listing.get_by_role("checkbox").first.check()
    expect(select_all).to_be_checked(indeterminate=True)
    select_all.check()
    expect(listing.get_by_role("checkbox", checked=True)).to_have_count(2)
    select_all.uncheck()
    expect(listing.get_by_role("checkbox", checked=True)).to_have_count(0)
    expect(
        page.get_by_role("button", name="Bulk edit classifications (1)")
    ).to_be_visible()
    select_all.check()
    page.get_by_role("button", name="Bulk edit classifications (3)").click()
    expect(
        page.locator("#bulk-editor").get_by_role("group", name="Selected activities")
    ).to_have_count(0)
    page.get_by_role("button", name="Synthetic bicycle", exact=True).click()
    page.get_by_role("button", name="Apply to selected activities").click()
    expect(page.get_by_text("Classification changes saved.")).to_be_visible()
    expect(select_all).not_to_be_checked()
    assert not unexpected


def test_select_all_edits_the_calendar_and_deletes_search_results(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&mapLibrary=66")
    page.get_by_label("Vault passphrase").fill("synthetic bulk selection test")
    unlock_and_open_activities(page)
    search = page.get_by_role("searchbox", name="Search activity names")
    select_all = page.get_by_role("checkbox", name="Select all activities (68)")
    expect(page.locator(".activity-list summary").first).to_be_visible()
    select_all.check()
    select_all.uncheck()
    expect(page.get_by_role("button", name="Bulk edit classifications")).to_have_count(
        0
    )
    select_all.check()
    page.get_by_role("button", name="Bulk edit classifications (68)").click()
    page.get_by_role("button", name="Synthetic hills", exact=True).click()
    page.get_by_role("button", name="Apply to selected activities").click()
    expect(page.get_by_text("Classification changes saved.")).to_be_visible()
    expect(select_all).not_to_be_checked()

    search.fill("synthetic-map-")
    page.get_by_role("checkbox", name="Select all search results (66)").check()

    def confirm(dialog):
        assert "66 selected activities" in dialog.message
        dialog.accept()

    page.once("dialog", confirm)
    page.get_by_role("button", name="Delete selected tracks (66)").click()
    expect(page.get_by_text("Selected tracks deleted.")).to_be_visible()
    expect(page.get_by_text("No activities match your search.")).to_be_visible()
    search.fill("another")
    expect(
        page.get_by_role("button", name="View activity another-synthetic.gpx")
    ).to_be_visible()
    assert not unexpected


def test_category_icon_picker_updates_activity_and_filter(chromium):
    page = chromium.new_page(viewport={"width": 390, "height": 844}, has_touch=True)
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&assignmentSearch")
    page.get_by_label("Vault passphrase").fill("synthetic category icon test")
    unlock_and_open_activities(page)
    open_classifications(page)
    page.get_by_role("button", name="Edit classification Synthetic hills").click()
    picker = page.get_by_role("group", name="Category icon", exact=True)
    expect(picker.get_by_role("button")).to_have_count(14)
    expect(picker.get_by_role("button", name="Default route")).to_have_attribute(
        "aria-pressed", "true"
    )
    motorcycle = picker.get_by_role("button", name="Motorcycle")
    motorcycle.click()
    expect(motorcycle).to_have_attribute("aria-pressed", "true")
    page.get_by_role("button", name="Save classification").click()
    expect(page.get_by_text("Classification saved.", exact=True)).to_be_visible()
    page.get_by_role("button", name="Close panel", exact=True).click()
    page.get_by_role("button", name="Filter by category", exact=True).click()
    badge = page.get_by_role("button", name="Synthetic hills", exact=True)
    expect(badge.locator('svg[data-category-icon="motorcycle"]')).to_be_visible()

    page.get_by_role("button", name="Activity list", exact=True).click()
    page.get_by_role("searchbox", name="Search activity names").fill("previously")
    page.get_by_role("checkbox", name="Select activity previously-imported.gpx").check()
    page.get_by_role("button", name="Bulk edit classifications (1)").click()
    page.locator("#bulk-editor").get_by_role(
        "button", name="Synthetic hills", exact=True
    ).click()
    page.locator("#bulk-editor").get_by_role(
        "button", name="Synthetic category 1", exact=True
    ).click()
    page.get_by_role("button", name="Apply to selected activities").click()
    expect(page.get_by_text("Classification changes saved.")).to_be_visible()
    row = page.get_by_role("button", name="View activity previously-imported.gpx")
    expect(row.locator('svg[data-category-icon="motorcycle"]')).to_be_visible()
    row.click()
    detail_badges = page.locator(".activity-detail-category > span")
    expect(
        detail_badges.filter(has_text="Synthetic hills").locator(
            'svg[data-category-icon="motorcycle"]'
        )
    ).to_be_visible()
    fallback = detail_badges.filter(has_text="Synthetic category 1").locator("svg")
    expect(fallback).to_be_visible()
    expect(fallback).not_to_have_attribute("data-category-icon", re.compile(".+"))
    assert not unexpected


@pytest.mark.parametrize("width", [390, 1440])
def test_mixed_import_preview_has_tcx_members_and_confirms_matching_choices(
    chromium, width
):
    page = chromium.new_page(
        viewport={"width": width, "height": 900}, has_touch=width < 768
    )
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&roadMatching")
    page.get_by_label("Vault passphrase").fill("synthetic mixed import")
    page.get_by_role("button", name="Unlock vault", exact=True).click()
    open_import(page)
    source = (HARNESS.parent / "fixtures" / "synthetic.gpx").read_bytes()
    picker = page.locator('#import-controls input[type="file"]')
    expect(picker).to_have_attribute("accept", ".gpx,.tcx,.fit,.zip")
    picker.set_input_files(
        [
            {"name": "route.gpx", "mimeType": "application/xml", "buffer": source},
            {
                "name": "workout.tcx",
                "mimeType": "application/xml",
                "buffer": b"<TrainingCenterDatabase/>",
            },
        ]
    )
    options = page.locator(".import-options")
    rows = page.locator(".import-file")
    expect(rows).to_have_count(3)
    match_checkbox = options.get_by_label("Match routes after import")
    year_checkbox = options.get_by_label("Tag tracks by GPX/TCX/FIT year")
    expect(match_checkbox).to_be_visible()
    expect(year_checkbox).to_be_visible()
    match_box = match_checkbox.bounding_box()
    year_box = year_checkbox.bounding_box()
    assert match_box and year_box
    assert match_box["x"] == pytest.approx(year_box["x"], abs=1)
    assert year_box["y"] - match_box["y"] == pytest.approx(
        44 if width < 768 else 28, abs=1
    )
    for dropdown in (
        options.get_by_role("combobox").all()
        + rows.nth(1).get_by_role("combobox").all()
    ):
        expect(dropdown).to_have_css(
            "background-position", "calc(100% - 16px) 50%, calc(100% - 12px) 50%"
        )
    expect(rows.nth(1)).to_contain_text("Cadence")
    expect(rows.nth(2)).to_contain_text("No GPS route")
    expect(rows.nth(2).get_by_label("Travel profile")).to_have_count(0)
    options.locator(".import-category").select_option("new")
    options.locator(".import-new-category input").fill("Synthetic category")
    rows.nth(1).get_by_label("Travel profile").select_option("bicycle")
    options.get_by_label("Match routes after import").check()
    expect(options.locator(".import-matching-summary")).to_contain_text("(1)")
    page.get_by_role("button", name="Import files", exact=True).click()
    page.wait_for_function("window.roadProfiles?.length === 1")
    assert page.evaluate("window.roadProfiles") == ["bicycle"]
    assert page.evaluate("window.importChoices.at(-1)") == {
        "category": None,
        "new_category": "Synthetic category",
        "overrides": {"0": {"profile": "bicycle"}, "1": {"profile": "never"}},
    }
    page.get_by_role("button", name="Activity list", exact=True).click()
    page.locator(".activity-search").fill("workout (1)")
    page.get_by_role("button", name="View activity workout.tcx", exact=True).click()
    expect(page.get_by_role("button", name="Download TCX", exact=True)).to_be_visible()
    assert not unexpected


def test_tcx_import_without_valhalla_configuration(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked")
    page.get_by_label("Vault passphrase").fill("synthetic TCX import")
    page.get_by_role("button", name="Unlock vault", exact=True).click()
    open_import(page)
    expect(page.get_by_text("Drop your GPX/TCX/FIT/ZIP files here")).to_be_visible()
    picker = page.locator('#import-controls input[type="file"]')
    expect(picker).to_have_attribute("accept", ".gpx,.tcx,.fit,.zip")
    picker.set_input_files(HARNESS.parent / "fixtures" / "synthetic.tcx")
    expect(page.locator(".import-file")).to_have_count(2)
    expect(page.get_by_label("Match routes after import")).to_be_hidden()
    expect(page.get_by_role("combobox", name="Travel profile")).to_have_count(0)
    expect(
        page.locator(".import-file").first.get_by_label("Categories")
    ).to_be_visible()
    page.get_by_role("button", name="Import files", exact=True).click()
    expect(page.get_by_text("File saved to the encrypted vault.")).to_be_visible()
    page.get_by_role("button", name="Activity list", exact=True).click()
    page.locator(".activity-search").fill("synthetic (1)")
    page.get_by_role("button", name="View activity synthetic.tcx", exact=True).click()
    activity = page.get_by_role("region", name="synthetic (1)")
    expect(activity.get_by_role("slider", name="Cadence")).to_be_visible()
    equipment = activity.locator("[data-activity-equipment]")
    expect(equipment).to_contain_text("No equipment")
    device = activity.locator(
        "[data-recording-device]:has(+ [data-activity-equipment])"
    )
    expect(device.locator("dt")).to_have_text("Recording device")
    expect(device.locator("dd > span")).to_have_text("Edge 1030")
    expect(activity.get_by_text("Average 181 W · Maximum 285 W")).to_be_visible()
    expect(
        activity.locator('[data-sensor="power"] .profile-average title')
    ).to_have_text("Average: 181 W")
    expect(activity.get_by_role("table", name="Laps").get_by_role("row")).to_have_count(
        3
    )
    assert_activity_subheading_styles(activity)
    expect(
        activity.locator(
            "[data-tcx-details] + .speed-gradient-legend + .detail-data dt"
        ).first
    ).to_have_text("Recording device")

    columns = activity.locator(".detail-data > dl")
    expect(columns.nth(0).locator("dt")).to_have_text(
        ["Recording device", "Equipment", "Tags"]
    )
    expect(columns.nth(1).locator("dt")).to_have_text(["Rating", "Original file"])
    left_box, right_box = columns.nth(0).bounding_box(), columns.nth(1).bounding_box()
    assert left_box and right_box
    assert left_box["y"] == pytest.approx(right_box["y"], abs=1)
    assert left_box["x"] + left_box["width"] < right_box["x"]

    page.locator(".activity-search").fill("synthetic (2)")
    page.get_by_role("button", name="View activity synthetic.tcx", exact=True).click()
    indoor = page.get_by_role("region", name="synthetic (2)")
    expect(indoor.get_by_role("slider", name="Heart rate")).to_be_visible()
    expect(indoor.locator("[data-recording-device]")).to_have_count(0)
    expect(indoor.get_by_role("slider", name="Cadence")).to_have_count(0)
    expect(indoor.get_by_role("slider", name="Power")).to_have_count(0)
    expect(indoor.locator('[data-metric-row="effort"]')).to_be_hidden()
    expect(indoor.get_by_role("columnheader", name="Distance")).to_have_count(0)
    expect(indoor.locator("[data-tcx-metric] dt")).to_have_text(
        ["Average heart rate", "Max heart rate"]
    )
    indoor.get_by_role("slider", name="Heart rate").focus()
    expect(indoor.locator(".elevation-tooltip")).to_be_visible()
    expect(page.locator(".map-profile-marker")).to_be_hidden()
    assert page.evaluate("window.roadProfiles") == []
    assert page.evaluate("window.importChoices.at(-1).overrides") == {
        "0": {"profile": "pending", "category": None},
        "1": {"profile": "never", "category": None},
    }
    assert not unexpected


@pytest.mark.parametrize("width", [390, 1440])
def test_import_attaches_fit_to_existing_activity_and_downloads_source(chromium, width):
    page = chromium.new_page(viewport={"width": width, "height": 900})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&bulk&attachImport&speedProfile")
    page.get_by_label("Vault passphrase").fill("synthetic attachment")
    page.get_by_role("button", name="Unlock vault", exact=True).click()
    open_import(page)
    page.locator('#import-controls input[type="file"]').set_input_files(
        {
            "name": "supplement.fit",
            "mimeType": "application/octet-stream",
            "buffer": b"00000000.FIT",
        }
    )
    action = page.get_by_role("combobox", name="Action", exact=True)
    expect(action).to_have_value("skip")
    confirm = page.get_by_role("button", name="Import files", exact=True)
    expect(confirm).to_be_disabled()
    action.select_option("attach")
    expect(
        page.get_by_role("combobox", name="Choose an existing activity")
    ).to_have_value("seeded")
    expect(confirm).to_be_enabled()
    confirm.click()
    expect(
        page.get_by_text("File attached to the existing activity.", exact=True)
    ).to_be_visible()
    assert page.evaluate("window.importChoices") == [{"attach_to": ["seeded"]}]
    page.get_by_role("button", name="Activity list", exact=True).click()
    open_activity(page, "previously-imported.gpx")
    detail = page.locator(".activity-detail")
    expect(detail.locator("[data-elapsed-duration]")).to_have_text("00:12:01")
    expect(detail.locator("[data-moving-time] dd")).to_have_text("00:10:42")
    expect(
        detail.get_by_role("button", name="Download GPX", exact=True)
    ).to_be_visible()
    expect(detail.get_by_role("slider", name="Temperature", exact=True)).to_be_visible()
    expect(detail.locator(".speed-profile figcaption")).to_be_visible()
    assert_activity_subheading_styles(detail)
    expect(detail.locator('[data-sensor="temperature"]')).not_to_contain_text(
        "supplement.fit"
    )
    original = detail.locator("span.activity-source-filename")
    attached = detail.get_by_role(
        "button", name="Download FIT · supplement.fit", exact=True
    )
    expect(original).to_have_text("previously-imported.gpx")
    expect(original).to_have_css("border-top-width", "1px")
    for property_name in (
        "border-top-color",
        "border-top-left-radius",
        "padding-inline",
    ):
        style = attached.evaluate(
            "(element, key) => getComputedStyle(element).getPropertyValue(key)",
            property_name,
        )
        expect(original).to_have_css(property_name, style)
    page.once("dialog", lambda dialog: dialog.accept())
    with page.expect_download() as downloaded:
        attached.click()
    assert downloaded.value.suggested_filename == "supplement.fit"
    assert downloaded.value.path().read_bytes() == b"00000000.FIT"
    assert not unexpected


def test_import_suggests_skipping_existing_cross_format_activity(chromium):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&importMatches")
    page.get_by_label("Vault passphrase").fill("synthetic import review")
    page.get_by_role("button", name="Unlock vault", exact=True).click()
    open_import(page)
    picker = page.locator('#import-controls input[type="file"]')
    matched = {
        "name": "existing-ride.fit",
        "mimeType": "application/octet-stream",
        "buffer": b"00000000.FIT",
    }
    picker.set_input_files(matched)
    skip = page.get_by_role("checkbox", name="Skip this file", exact=True)
    confirm = page.get_by_role("button", name="Import files", exact=True)
    expect(skip).to_be_checked()
    expect(confirm).to_be_disabled()
    expect(
        page.get_by_text("Previously imported ride (GPX)", exact=True)
    ).to_be_visible()
    skip.uncheck()
    expect(confirm).to_be_enabled()
    skip.check()
    expect(confirm).to_be_disabled()

    picker.set_input_files(
        [
            matched,
            {
                "name": "new-ride.fit",
                "mimeType": "application/octet-stream",
                "buffer": b"11111111.FIT",
            },
        ]
    )
    expect(skip).to_be_checked()
    expect(confirm).to_be_enabled()
    confirm.click()
    expect(page.get_by_text("File saved to the encrypted vault.")).to_have_count(1)
    expect(page.get_by_text("Not attempted", exact=True)).to_be_visible()
    assert page.evaluate("window.importYearOptions.length") == 1
    assert not unexpected


@pytest.mark.parametrize("overflow", [False, True])
def test_zip_import_counts_expanded_files_and_reviews_supported_entries(
    chromium, overflow
):
    page = chromium.new_page()
    unexpected = serve_panel(page)
    flag = "&oversizedZip" if overflow else ""
    page.goto(f"{ORIGIN}/?locked&zipImport&speedProfile&estimatedFitCalories{flag}")
    page.get_by_label("Vault passphrase").fill("synthetic archive")
    page.get_by_role("button", name="Unlock vault", exact=True).click()
    open_import(page)
    page.locator('#import-controls input[type="file"]').set_input_files(
        {"name": "mixed.zip", "mimeType": "application/zip", "buffer": b"PK"}
    )
    count = 501 if overflow else 5
    expect(
        page.get_by_text(f"Files in ZIP archives: {count}.", exact=False)
    ).to_be_visible()
    confirm = page.get_by_role("button", name="Import files", exact=True)
    if overflow:
        expect(
            page.locator("#import-results").get_by_text(
                "Select no more than 500", exact=False
            )
        ).to_be_visible()
        expect(confirm).to_be_hidden()
    else:
        page.get_by_role("button", name="Show 2 more files", exact=True).click()
        expect(page.get_by_text("Files rejected: 2.", exact=False)).to_be_visible()
        expect(page.locator('.import-file[data-import-state="ready"]')).to_have_count(4)
        expect(page.locator('.import-file[data-import-state="error"]')).to_have_count(2)
        confirm.click()
        expect(page.get_by_text("File saved to the encrypted vault.")).to_have_count(3)
        page.get_by_role("button", name="Activity list", exact=True).click()
        page.locator(".activity-search").fill("ride")
        page.get_by_role("button", name="View activity ride.fit", exact=True).click()
        chart = page.get_by_role("slider", name="Temperature", exact=True)
        expect(chart).to_be_visible()
        expect(chart.locator("..")).to_contain_text("00:11:00 · Timer time")
        speed_chart = page.get_by_role("slider", name="Speed", exact=True)
        expect(speed_chart).to_have_attribute("viewBox", "0 0 640 110")
        expect(speed_chart.locator("..")).to_contain_text("00:11:00 · Timer time")
        expect(
            page.get_by_text("Active calories (estimate)", exact=True)
        ).to_be_visible()
        expect(page.get_by_text("238 kcal", exact=True)).to_be_visible()
        detail = page.get_by_role("region", name="ride", exact=True)
        expect(detail.get_by_text("Top speed", exact=True)).to_have_count(1)
        expect(
            detail.get_by_text("Reported top speed (FIT)", exact=True)
        ).to_have_count(0)
        top_speed = detail.locator("[data-speed=top]")
        expect(top_speed).to_have_text("120 km/h")
        detail.get_by_role("button", name="Show actual top speed").click()
        expect(top_speed).to_have_text("180 km/h")
        detail.get_by_role("button", name="Show display limit").click()
        expect(top_speed).to_have_text("120 km/h")
        for sensor in ("heartRate", "cadence", "power"):
            expect(
                page.locator(f'[data-sensor="{sensor}"] .profile-average')
            ).to_have_count(1)
        expect(
            page.get_by_role("button", name="Download FIT", exact=True)
        ).to_be_visible()
    assert not unexpected


@pytest.mark.parametrize("width", [390, 1440])
def test_map_about_has_offline_credits_and_no_external_requests(chromium, width):
    page = chromium.new_page(viewport={"width": width, "height": 844})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked")
    page.get_by_label("Vault passphrase").fill("synthetic current")
    page.get_by_role("button", name="Unlock vault").click()
    button = page.get_by_role("button", name="Data and licenses")
    expect(button).to_be_visible()
    button.click()
    dialog = page.get_by_role("dialog", name="Data and licenses")
    expect(dialog.get_by_text("© OpenStreetMap contributors")).to_be_visible()
    expect(dialog.get_by_text("MapLibre GL JS", exact=False)).to_be_visible()
    expect(dialog.get_by_text("Digiroad / Fintraffic", exact=False)).to_be_visible()
    expect(dialog.locator("[data-local-license]")).to_have_count(3)
    page.keyboard.press("Escape")
    expect(dialog).not_to_be_visible()
    assert not unexpected


@pytest.mark.parametrize("width", [390, 1440])
def test_map_package_update_badges_share_count_and_clear_after_refresh_and_lock(
    chromium, width
):
    page = chromium.new_page(viewport={"width": width, "height": 844})
    unexpected = serve_panel(page)
    page.goto(f"{ORIGIN}/?locked&packages&packageUpdates")
    badges = page.locator(".map-update-count")
    expect(badges).to_have_count(3)
    expect(page.locator(".map-update-count:not([hidden])")).to_have_count(0)
    page.get_by_label("Vault passphrase").fill("synthetic current")
    page.get_by_role("button", name="Unlock vault").click()
    expect(page.locator(".map-update-count:not([hidden])")).to_have_count(3)
    expect(badges).to_have_text(["1", "1", "1"])
    wrench = page.locator('[data-map="settings"]')
    expect(wrench).to_have_attribute(
        "aria-description", "1 map package updates available"
    )
    wrench.click()
    page.get_by_text("Map settings", exact=True).click()
    launcher = page.get_by_role("button", name="Map packages", exact=True)
    expect(launcher).to_have_attribute(
        "aria-description", "1 map package updates available"
    )
    launcher.click()
    dialog = page.get_by_role("dialog", name="Map packages")
    expect(dialog.locator(".map-package-description")).to_have_count(6)
    page.evaluate("window.packageUpdateCount = 0")
    dialog.get_by_role("button", name="Refresh").click()
    expect(page.locator(".map-update-count:not([hidden])")).to_have_count(0)
    page.evaluate("window.packageUpdateCount = 1")
    dialog.get_by_role("button", name="Refresh").click()
    expect(page.locator(".map-update-count:not([hidden])")).to_have_count(3)
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Lock vault").evaluate("button => button.click()")
    expect(page.locator(".map-update-count:not([hidden])")).to_have_count(0)
    assert not unexpected
