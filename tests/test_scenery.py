"""Run with python tests/test_scenery.py after installing Playwright and Chromium."""

import shutil
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def test_scenery_preferences():
    """Optional scenery starts off, independent of legacy icons and other settings."""
    root = Path(__file__).resolve().parents[1]
    handler = partial(SimpleHTTPRequestHandler, directory=str(root))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as playwright:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            browser = playwright.chromium.launch(executable_path=shutil.which("chromium"))
            page = browser.new_page()
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            check_preferences(page)
        finally:
            server.shutdown()


def check_preferences(page):
    def open_layers():
        page.locator("#mapSetup").click()
        page.locator("details.fold:has(#voyageSettings) > summary").click()
        page.locator("#voyageLayers > summary").click()

    scenery = page.locator("#world-scenery")
    expect(scenery).not_to_be_checked()
    page.locator(".seaMenu .gilded").click()
    page.locator("#startNew").click()
    page.locator("#appSubmit").click()
    page.locator("[data-first-job]").click()
    open_layers()
    expect(scenery).to_be_visible()
    expect(scenery).not_to_be_checked()
    expect(scenery).to_have_attribute("autocomplete", "off")

    page.locator("#world-follow").uncheck()
    saved = "() => JSON.parse(localStorage.getItem('sareth.world.controls'))"
    assert page.evaluate(saved)["scenery"] is False
    scenery.check()
    page.reload()
    expect(scenery).to_be_checked()
    page.locator("#continueBtn").click()
    open_layers()
    scenery.uncheck()
    page.reload()
    expect(scenery).not_to_be_checked()
    assert page.evaluate(saved)["scenery"] is False

    page.evaluate("""localStorage.setItem('sareth.world.controls',
        JSON.stringify({icons: true, wild: true, environment: 31}))""")
    page.reload()
    expect(scenery).not_to_be_checked()
    expect(page.locator("#world-environment")).to_have_value("31")


if __name__ == "__main__":
    test_scenery_preferences()
