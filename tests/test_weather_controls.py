"""Run python tests/test_weather_controls.py with Playwright and Chromium installed."""

import shutil
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright


def test_weather_controls():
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
            page.add_init_script("""if(!localStorage.getItem('moroviaChartPreferences'))
                localStorage.setItem('moroviaChartPreferences',JSON.stringify({
                  weather:false, realClouds:true, cloudOpacity:140
                }))""")
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            check_weather(page)
            assert not errors, errors
        finally:
            server.shutdown()


def check_weather(page):
    js = page.evaluate
    page.click(".seaMenu .gilded")
    page.click("#startNew")
    page.select_option("#appStart", "Neshavur")
    page.click("#appSubmit")
    page.click("[data-first-job]")
    page.wait_for_function("mapLoaded && window.PassageWorld")
    page.click("#mapSetup")
    overlays = page.locator('[data-chart="weatherOverlays"]')
    events = page.locator('[data-chart="weatherEvents"]')
    expect(overlays).not_to_be_checked()
    expect(events).not_to_be_checked()
    expect(page.locator("#skyReading b")).to_have_count(3)
    assert js("chartPrefs.cloudOpacity===140 && chartPrefs.terrainAngle===36")
    for show, animate in [(False, False), (True, False), (True, True), (False, True)]:
        overlays.set_checked(show)
        events.set_checked(animate)
        assert page.locator("#cloudAmount").is_enabled() == show
        # Watch the drawing calls in both the chart and the foreground effects.
        result = js("""() => {
            const p=city(), w=PassageWorld, savedHour=state.hour
            const view=chartView(p)
            const originalSky=skyReport, oldBand=pressureBand
            const backup=[ctx.stroke,ctx.arc,ctx.drawImage,ctx.fillRect]
            const counts={rain:0,snow:0,shade:0,front:0,nearRain:0}
            try{
                state.hour=12
                pressureBand=()=>1
                skyReport=(...args)=>({...originalSky(...args),fog:.8,rain:1,snow:1,dust:1})
                paintMapFrame(p)
                Object.assign(w.currentWeather(),{rain:1,dust:1,snow:1,fog:.8})
                ctx.stroke=()=>counts.rain++
                ctx.arc=()=>counts.snow++
                ctx.drawImage=ctx.fillRect=()=>counts.shade++
                paintChartWeather({view},p,performance.now())
                ctx.fillRect=()=>counts.front++
                ctx.stroke=()=>counts.nearRain++
                w.sky()
            }finally{
                ;[ctx.stroke,ctx.arc,ctx.drawImage,ctx.fillRect]=backup
                state.hour=savedHour
                skyReport=originalSky
                pressureBand=oldBand
            }
            return counts
        }""")
        for key in ("shade", "front"):
            assert (result[key]>0) == show, (key, show, animate, result)
        for key in ("rain", "snow", "nearRain"):
            assert (result[key]>0) == animate, (key, show, animate, result)
        assert js("chartPrefs.cloudOpacity===140 && chartPrefs.realClouds")
    page.reload()
    page.click("#continueBtn")
    page.wait_for_function("mapLoaded && !document.body.dataset.surface")
    page.set_viewport_size({"width":375,"height":812})
    page.click("#pagesButton")
    page.fill("#pageIndex input", "weather map")
    page.locator('#pageIndex [data-key="chart"]').click()
    expect(overlays).not_to_be_checked()
    expect(events).to_be_checked()
    expect(page.locator("#skyReading")).to_contain_text("Neshavur")
    assert js("el('ledger').scrollWidth <= el('ledger').clientWidth + 1")
    expect(events).to_be_in_viewport()
    page.click("#returnChart")
    assert js("mapIsVisible() && !el('ledger').classList.contains('open')")
    page.click(".chartTools .smallSettings")
    overlays.check()
    expect(page.locator("#cloudAmount")).to_have_value("140")
    js("setTab('route');state.tickets.ferry=0;refresh()")
    page.click('[data-river-ferry="Serevash"]')
    expect(page.locator(".primaryFare")).to_contain_text("ferry ticket")
    assert js("el('ledger').scrollWidth <= el('ledger').clientWidth + 1")


if __name__ == "__main__":
    test_weather_controls()
