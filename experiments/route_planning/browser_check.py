"""Live Chromium smoke test for the public RP01 preview (requires the server)."""

import argparse
import re

from playwright.sync_api import expect, sync_playwright

ORIGIN = "http://127.0.0.1:8765"


def is_local_request(url: str, origin: str = ORIGIN) -> bool:
    """Accept only the preview origin and its local browser-generated blobs."""
    # MapLibre uses a same-origin blob URL for its in-memory worker.
    return url.startswith((f"{origin}/", f"blob:{origin}/"))


def check_enrichment(browser, terrain: bool = False) -> None:
    """Verify live QA overlays on the desktop and two touch viewports."""
    origin = "http://127.0.0.1:8766"
    for width, height, touch in [
        (390, 844, True),
        (820, 1180, True),
        (1440, 900, False),
    ]:
        page = browser.new_page(
            viewport={"width": width, "height": height},
            is_mobile=touch,
            has_touch=touch,
        )
        requests, errors = [], []
        page.on("request", lambda request: requests.append(request.url))
        page.on("pageerror", lambda error: errors.append(str(error)))
        try:
            page.goto(origin)
            status = page.locator("#status")
            expect(status).to_have_attribute(
                "data-qa-features", re.compile(r"^[1-9]\d*$"), timeout=60_000
            )
            expect(status).to_have_attribute("data-mode", "osm")
            expect(status).to_have_attribute("data-condition", "false")
            expect(status).to_have_attribute("data-condition-features", "0")
            if terrain:
                # The QA fit starts at different zoom levels on different devices.
                while float(status.get_attribute("data-zoom")) < 12:
                    before = status.get_attribute("data-zoom")
                    page.get_by_role("button", name="Zoom in").click()
                    expect(status).not_to_have_attribute("data-zoom", before)
                contours = page.get_by_label("Contour lines", exact=True)
                expect(contours).to_be_checked()
                expect(status).to_have_attribute(
                    "data-contour-features", re.compile(r"^[1-9]\d*$")
                )
                contours.uncheck()
                expect(status).to_have_attribute("data-contour-features", "0")
                contours.check()
                expect(status).to_have_attribute(
                    "data-contour-features", re.compile(r"^[1-9]\d*$")
                )
            original_zoom = status.get_attribute("data-zoom")
            original_center = status.get_attribute("data-center")
            assert original_zoom is not None and original_center is not None
            page.get_by_label("Surface view").select_option("enriched")
            expect(status).to_have_attribute("data-mode", "enriched")
            page.get_by_label("Road condition", exact=True).check()
            expect(status).to_have_attribute(
                "data-condition-features", re.compile(r"^[1-9]\d*$")
            )
            page.get_by_label("Raw Digiroad geometry").check()
            expect(status).to_have_attribute("data-raw", "true")
            page.get_by_label("Gates and barriers").uncheck()
            page.get_by_label("Dark map").check()
            expect(status).to_have_attribute("data-dark", "true")
            if terrain:
                expect(status).to_have_attribute(
                    "data-contour-features", re.compile(r"^[1-9]\d*$")
                )
            expect(status).to_have_attribute("data-gates", "false")
            expect(status).to_have_attribute("data-condition", "true")
            page.get_by_label("Surface view").select_option("matching")
            expect(status).to_have_attribute("data-mode", "matching")
            page.get_by_label("Road condition", exact=True).uncheck()
            expect(status).to_have_attribute("data-condition-features", "0")
            expect(status).to_have_attribute("data-zoom", original_zoom)
            expect(status).to_have_attribute("data-center", original_center)
            assert status.get_attribute("data-error") is None
            session = page.context.new_cdp_session(page)
            layout = session.send("Page.getLayoutMetrics")
            session.detach()
            assert layout["cssContentSize"]["width"] <= width
            assert not [url for url in requests if not is_local_request(url, origin)]
            assert not errors, errors
            print(
                f"{width}×{height}: PASS QA modes, condition, source, dark, gates; "
                f"{status.inner_text()}"
            )
        finally:
            page.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--country", action="store_true", help="Test Finland coverage")
    parser.add_argument(
        "--enrichment", action="store_true", help="Test RP02.3a QA map on port 8766"
    )
    parser.add_argument(
        "--terrain",
        action="store_true",
        help="Check KM10 contours in QA or Finland map",
    )
    parser.add_argument(
        "--digiroad", action="store_true", help="Test national Digiroad overlay"
    )
    args = parser.parse_args()
    if args.digiroad and (not args.country or args.enrichment):
        parser.error("--digiroad requires --country without --enrichment")
    if args.terrain and not (args.country or args.enrichment):
        parser.error("--terrain requires --country or --enrichment")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            if args.enrichment:
                check_enrichment(browser, args.terrain)
                return
            viewports = [(390, 844, True), (820, 1180, True), (1440, 900, False)]
            locations = (
                ("#helsinki", "#nuuksio", "#inari") if args.country else ("",) * 3
            )
            if args.digiroad:
                locations = ("#helsinki", "#tervakoski", "#inari")
            for (width, height, touch), location in zip(
                viewports, locations, strict=True
            ):
                page = browser.new_page(
                    viewport={"width": width, "height": height},
                    is_mobile=touch,
                    has_touch=touch,
                )
                requests = []
                archive_responses = []
                digiroad_responses = []
                errors = []
                page.on("request", lambda request: requests.append(request.url))
                page.on(
                    "response",
                    lambda response: (
                        archive_responses.append(response.status)
                        if response.url == ORIGIN + "/sample.pmtiles"
                        else None
                    ),
                )
                page.on(
                    "response",
                    lambda response: (
                        digiroad_responses.append(response.status)
                        if response.url == ORIGIN + "/digiroad.pmtiles"
                        else None
                    ),
                )
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(ORIGIN + location)
                status = page.locator("#status")
                # Poll DOM attributes without compiling page JavaScript from strings.
                # The preview intentionally disallows unsafe-eval in its CSP.
                try:
                    expect(status).to_have_attribute(
                        "data-road-features", re.compile(r"^[1-9]\d*$"), timeout=30_000
                    )
                except AssertionError as error:
                    raise AssertionError(
                        f"Map startup: {status.inner_text()}"
                    ) from error
                if args.country:
                    expect(status).to_have_attribute(
                        "data-schema-version", re.compile(r"^[345]$")
                    )
                    expect(status).to_have_attribute(
                        "data-place-features", re.compile(r"^[1-9]\d*$")
                    )
                # Chromium's layout metrics report overflow without page evaluation.
                session = page.context.new_cdp_session(page)
                layout = session.send("Page.getLayoutMetrics")
                session.detach()
                content_width = layout["cssContentSize"]["width"]
                assert content_width <= width, f"Horizontal overflow: {content_width}px"
                if width >= 851:
                    map_box = page.locator("#map").bounding_box()
                    status_box = status.bounding_box()
                    assert map_box and status_box
                    assert status_box["y"] + status_box["height"] <= height
                    assert map_box["height"] >= height * 0.8
                    page.set_viewport_size({"width": width, "height": height + 200})
                    resized = page.locator("#map").bounding_box()
                    assert resized and resized["height"] >= map_box["height"] + 190
                    page.set_viewport_size({"width": width, "height": height})
                print(f"{width}×{height} {location or ''}: {status.inner_text()}")
                if args.terrain:
                    contour_control = page.get_by_label("Contour lines", exact=True)
                    expect(contour_control).to_be_checked()
                    expect(status).to_have_attribute(
                        "data-contour-features", re.compile(r"^[1-9]\d*$")
                    )
                    contour_control.uncheck()
                    expect(status).to_have_attribute("data-contour-features", "0")
                    contour_control.check()
                    expect(status).to_have_attribute(
                        "data-contour-features", re.compile(r"^[1-9]\d*$")
                    )
                if args.digiroad:
                    surface = page.get_by_label("Digiroad surfaces", exact=True)
                    condition = page.get_by_label("Road condition", exact=True)
                    coverage = page.get_by_label("Digiroad coverage", exact=True)
                    expect(coverage).not_to_be_checked()
                    expect(status).to_have_attribute("data-coverage-features", "0")
                    expect(surface).to_be_checked()
                    expect(condition).not_to_be_checked()
                    expect(status).to_have_attribute(
                        "data-digiroad-features", re.compile(r"^[1-9]\d*$")
                    )
                    condition.check()
                    expect(status).to_have_attribute(
                        "data-condition-features", re.compile(r"^[1-9]\d*$")
                    )
                    surface.uncheck()
                    expect(status).to_have_attribute("data-added-features", "0")
                    expect(status).to_have_attribute("data-conflict-features", "0")
                    expect(status).to_have_attribute(
                        "data-condition-features", re.compile(r"^[1-9]\d*$")
                    )
                    condition.uncheck()
                    expect(status).to_have_attribute("data-digiroad-features", "0")
                    expect(status).to_have_attribute("data-condition-features", "0")
                    coverage.check()
                    expect(status).to_have_attribute(
                        "data-coverage-features", re.compile(r"^[1-9]\d*$")
                    )
                    expect(status).to_have_attribute("data-digiroad", "false")
                    expect(status).to_have_attribute("data-condition", "false")
                    coverage.uncheck()
                    expect(status).to_have_attribute("data-coverage-features", "0")
                    expect(status).to_have_attribute("data-digiroad-features", "0")
                    coverage.check()
                    surface.check()
                    condition.check()
                    expect(status).to_have_attribute(
                        "data-condition-features", re.compile(r"^[1-9]\d*$")
                    )
                gates = page.get_by_label("Gates and barriers")
                dark = page.get_by_label("Dark map")
                if touch:
                    gates.tap()
                else:
                    gates.uncheck()
                expect(status).to_have_attribute("data-gates", "false")
                expect(status).to_have_attribute("data-barrier-features", "0")
                expect(status).to_have_attribute("data-barrier-clusters", "0")
                if touch:
                    dark.tap()
                else:
                    dark.check()
                expect(status).to_have_attribute("data-dark", "true")
                if args.digiroad:
                    expect(status).to_have_attribute("data-digiroad", "true")
                    expect(status).to_have_attribute("data-coverage", "true")
                    expect(status).to_have_attribute(
                        "data-coverage-features", re.compile(r"^[1-9]\d*$")
                    )
                    expect(status).to_have_attribute(
                        "data-condition-features", re.compile(r"^[1-9]\d*$")
                    )
                if args.terrain:
                    expect(status).to_have_attribute(
                        "data-contour-features", re.compile(r"^[1-9]\d*$")
                    )
                expect(status).to_have_attribute("data-gates", "false")
                if touch:
                    gates.tap()
                else:
                    gates.check()
                expect(status).to_have_attribute("data-gates", "true")
                zoom_before = status.get_attribute("data-zoom")
                assert zoom_before is not None
                zoom_button = page.get_by_role("button", name="Zoom in")
                if touch:
                    zoom_button.tap()
                else:
                    zoom_button.click()
                expect(status).not_to_have_attribute("data-zoom", zoom_before)
                zoom_after = status.get_attribute("data-zoom")
                assert zoom_after is not None and float(zoom_after) > float(zoom_before)
                if args.country and not touch:
                    # Regress the blank map reported when zooming below the
                    # archive range, and check every intermediate zoom at idle.
                    expect(status).to_have_attribute("data-min-zoom", "4")
                    zoom_out = page.get_by_role("button", name="Zoom out")
                    for _ in range(10):
                        before = status.get_attribute("data-zoom")
                        assert before is not None
                        if float(before) <= 4:
                            break
                        zoom_out.click()
                        expect(status).not_to_have_attribute("data-zoom", before)
                        expect(status).to_have_attribute(
                            "data-road-features", re.compile(r"^[1-9]\d*$")
                        )
                        current = float(status.get_attribute("data-zoom"))
                        if 8 <= current < 10:
                            expect(status).to_have_attribute(
                                "data-barrier-clusters", re.compile(r"^[1-9]\d*$")
                            )
                            if args.digiroad:
                                expect(status).to_have_attribute(
                                    "data-condition-features", re.compile(r"^[1-9]\d*$")
                                )
                    expect(status).to_have_attribute("data-zoom", "4")
                    expect(zoom_out).to_be_disabled()
                    for layer in ("water", "land", "place"):
                        expect(status).to_have_attribute(
                            f"data-{layer}-features", re.compile(r"^[1-9]\d*$")
                        )
                    if status.get_attribute("data-schema-version") in ("4", "5"):
                        expect(status).to_have_attribute(
                            "data-boundary-features", re.compile(r"^[1-9]\d*$")
                        )
                    print(
                        f"  PASS: zoom out to country overview; {status.inner_text()}"
                    )
                    zoom_button.click()
                    expect(status).not_to_have_attribute("data-zoom", "4")
                    expect(status).to_have_attribute(
                        "data-road-features", re.compile(r"^[1-9]\d*$")
                    )
                external_requests = [
                    url for url in requests if not is_local_request(url)
                ]
                local_blob_count = sum(
                    url.startswith(f"blob:{ORIGIN}/") for url in requests
                )
                assert not external_requests, external_requests
                assert not errors, errors
                assert 206 in archive_responses, archive_responses
                if args.digiroad:
                    assert 206 in digiroad_responses, digiroad_responses
                    print("  PASS: Digiroad surfaces, coverage and condition")
                print(
                    f"  PASS: {'touch' if touch else 'mouse'}, gates, dark map, zoom; "
                    f"{archive_responses.count(206)} HTTP 206 responses, "
                    f"{local_blob_count} local blob requests, "
                    f"{len(external_requests)} external requests, "
                    f"{len(errors)} page errors."
                )
                page.close()
        finally:
            browser.close()


if __name__ == "__main__":
    main()
