"""Exercise the relief camera, chart interactions and offline graphics fallback."""

import shutil
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright


def new_game(page, url):
    page.set_default_timeout(60000)
    page.goto(url)
    page.click(".seaMenu .gilded")
    page.click("#startNew")
    page.click("#appSubmit")
    page.click("[data-first-job]")
    page.wait_for_function("mapLoaded && !document.body.dataset.surface && ReliefMap.active()")
    page.evaluate("showPortLedger(false); state.hour=12; refresh()")


def exercise_map(page):
    js = page.evaluate
    button = page.locator("#terrainSwitch")
    selector = page.locator("#terrainAngle")
    expect(button).to_have_text("36°")
    expect(selector).to_have_value("36")
    page.wait_for_function("ReliefMap.ready || !ReliefMap.detailed")
    assert js("ReliefMap.ready && ReliefMap.renders>0"), js("ReliefMap.reason")
    assert js("ReliefMap.height(986,644)") < .01
    assert js("""() => {
      let peak=0
      for(let y=60;y<240;y+=3) for(let x=30;x<285;x+=3)
        peak=Math.max(peak,ReliefMap.height(x,y))
      return peak>20
    }""")
    # Click the actual projected pin in all views, verifying the city by name.
    route_length = js("playerPlan('Karzefan','Sahraket','highway').km")
    for angle in [36, 56, 0]:
        expect(button).to_have_text(f"{angle}°" if angle else "2D")
        expect(selector).to_have_value(str(angle))
        pos = js("""() => {
          const c=CITIES.find(c=>c.name==='Selkavun')
          straitView.eye={x:c.x-11,y:c.y+30}
          paintMapFrame(currentPlayerPoint())
          const view=chartView(currentPlayerPoint()),r=canvas.getBoundingClientRect()
          const p=projectPoint(c,{view},globe())
          const y=view.top+view.scale*(view.cos*c.y-view.sin*ReliefMap.height(c.x,c.y))
          return [view.angle,r.left+p.x*r.width/canvas.width,r.top+p.y*r.height/canvas.height,p.y-y]
        }""")
        assert pos[0] == angle and abs(pos[3]) < .001, pos
        page.mouse.click(pos[1], pos[2])
        expect(page.locator(".spotlight h3")).to_have_text("Selkavun")
        page.click(".spotClose")
        assert js("playerPlan('Karzefan','Sahraket','highway').km") == route_length
        button.click()
    expect(button).to_have_text("36°")
    page.click("#mapSetup")
    selector.select_option("56")
    page.locator('input[name="chartSurface"][value="0"]').check()
    expect(selector).to_be_disabled()
    assert js("!ReliefMap.active() && chartView(city()).angle===0")
    page.locator('input[name="chartSurface"][value="1"]').check()
    expect(selector).to_be_enabled()
    page.reload()
    page.click("#continueBtn")
    page.wait_for_function("ReliefMap.active()")
    expect(button).to_have_text("56°")
    assert js("chartPrefs.terrainAngle === 56")
    page.set_viewport_size({"width": 390, "height": 844})
    js("showPortLedger(false);refresh()")
    expect(button).to_be_visible()
    button.click()
    expect(button).to_have_text("2D")


def test_terrain():
    root = Path(__file__).resolve().parents[1]
    handler = partial(SimpleHTTPRequestHandler, directory=str(root))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
            url = f"http://127.0.0.1:{server.server_port}/"
            errors = []
            for fallback in [False, True]:
                page = browser.new_page()
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                if fallback:
                    page.add_init_script("window.OffscreenCanvas=undefined")
                new_game(page, url)
                if fallback:
                    assert page.evaluate("!ReliefMap.detailed && ReliefMap.active()")
                    page.click("#terrainSwitch")
                    assert page.evaluate("chartView(city()).angle===56")
                else:
                    exercise_map(page)
                page.close()
                assert not errors, errors
            browser.close()
        finally:
            server.shutdown()


if __name__ == "__main__":
    test_terrain()
