"""Run python tests/test_satellite.py with Playwright and Chromium installed."""

import shutil
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright


def test_satellite():
    root = Path(__file__).resolve().parents[1]
    handler = partial(SimpleHTTPRequestHandler, directory=str(root))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
            page = browser.new_page()
            page.set_default_timeout(60000)
            errors = []
            page.on('pageerror', lambda exc: errors.append(str(exc)))
            # Migrate a save from the retired illustrated surface. Its own
            # contour setting should not override the terrain preference.
            page.add_init_script("""if(!localStorage.getItem('moroviaChartPreferences'))
                localStorage.setItem('moroviaChartPreferences',JSON.stringify({
                  satellite:0, watercolor:true, topo:true, satelliteTopo:false,
                  terrainAngle:56, movingSun:false, lighting:225
                }))""")
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            check_chart(page)
            assert not errors, errors
        finally:
            server.shutdown()


def check_chart(page):
    def open_chart():
        if page.locator("#mapSetup").is_visible():
            page.click("#mapSetup")
        else:
            if page.evaluate("el('ledger').classList.contains('open')"):
                page.click("#changeView")
            page.click(".chartTools .smallSettings")
        fold = page.locator("details.fold:has(#cloudAmount)")
        if not fold.evaluate("e => e.open"):
            fold.locator("summary").first.click()

    slider = page.locator("#cloudAmount")
    expect(slider).to_have_value("65")
    page.click(".seaMenu .gilded")
    page.click("#startNew")
    page.click("#appSubmit")
    page.click("[data-first-job]")
    page.wait_for_function("mapLoaded && terrainLight.ready()")
    assert page.evaluate("defaultAtlas===satelliteDisplay && satelliteDisplay!==satelliteAtlas")
    prefs = page.evaluate("JSON.parse(localStorage.getItem('moroviaChartPreferences'))")
    assert not {'satellite', 'watercolor', 'satelliteTopo'}.intersection(prefs)
    assert prefs['terrainAngle'] == 56 and prefs['lighting'] == 225 and not prefs['movingSun']
    # Render the same cloud front over empty pixels to check actual density.
    sums = page.evaluate("""() => {
        const old = chartPrefs.cloudOpacity, view = {left:0,top:0,scale:1}
        const sums = []
        try {
          for(const value of [0,65,100,175,250]){
            chartPrefs.cloudOpacity = value
            ctx.clearRect(0,0,canvas.width,canvas.height)
            cloudDeck.render(view,0)
            const data=ctx.getImageData(0,0,canvas.width,canvas.height).data
            let total=0
            for(let k=3;k<data.length;k+=16)total+=data[k]
            sums.push(total)
          }
        } finally {
          chartPrefs.cloudOpacity=old
          draw(0,true)
        }
        return sums
    }""")
    print('Cloud coverage at 0, 65, 100, 175 and 250 percent', sums)
    assert sums[0] == 0 and all(a < b for a,b in zip(sums, sums[1:])), sums
    assert sums[-1] > 1.25*sums[2], sums
    open_chart()
    expect(slider).to_be_visible()
    slider.press("End")
    expect(slider).to_have_value("250")
    expect(page.locator("#cloudPercent")).to_have_text("250%")
    control = page.locator('[data-chart="realClouds"]')
    control.uncheck()
    expect(slider).to_be_disabled()
    control.check()
    expect(slider).to_be_enabled()
    expect(page.locator('[name="chartSurface"],[data-chart="satellite"],[data-chart="watercolor"]')).to_have_count(0)
    control = page.locator('[data-chart="topo"]')
    expect(control).not_to_be_checked()
    control.check()
    page.wait_for_function("chartPrefs.topo && defaultAtlas===satelliteDisplay && terrainLight.ready()")
    page.reload()
    expect(slider).to_have_value("250")
    expect(control).to_be_checked()
    page.click("#continueBtn")
    page.set_viewport_size({"width":375, "height":790})
    open_chart()
    expect(slider).to_be_visible()
    slider.press("Home")
    expect(slider).to_have_value("0")
    assert page.evaluate("JSON.parse(localStorage.getItem('moroviaChartPreferences')).cloudOpacity") == 0


if __name__ == "__main__":
    test_satellite()
