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


def exercise_shores(page):
    # The camera and the GPU use the same surface. Sample the sailing line
    # between waypoints too, so a short spit across the route can't slip in.
    assert page.evaluate("""() => {
      const wet = (x,y) => bankDistance(Math.floor(x)+MAP_W*Math.floor(y))>0 &&
                         ReliefMap.height(x,y)<.01
      const route=meruvetFerry.channel
      for(let i=1;i<route.length;i++) {
        const [a,b]=route[i-1], [x,y]=route[i]
        for(let step=0;step<=10;step++)
          if(!wet(a+(x-a)*step/10,b+(y-b)*step/10))throw Error('Dry ferry channel near '+i)
      }
      const open=[[1013,654],[970,155],[990,1080],[347,103],[473,228],[189,297],
                  [237,185],[315,231],[470,161],[217,347],[413,958],[817,957]]
      if(!open.every(([x,y])=>wet(x,y)))throw Error('Lake or sea raised above water level')
      if(bankDistance(733*MAP_W+947)>=0)throw Error('Mirket lost its island')
      return true
    }""")
    # Every named region gets a placement and respects the place name switch.
    assert page.evaluate("""() => {
      const names = new Set(landformNames.map(item=>item[0]))
      if(!Object.keys(REGION_NAMES).every(k=>names.has(k)))return false
      const center={view:chartView(city())}
      const pref=chartPrefs.regionLabels, boxes=[]
      try {
        chartPrefs.regionLabels=false
        nameLandscapes(center,globe(),boxes)
        return !boxes.length
      } finally { chartPrefs.regionLabels=pref }
    }""")


def exercise_shading(page):
    js = page.evaluate
    page.click("#mapSetup")
    page.get_by_text('Terrain relief & shadows', exact=True).click()
    strength = page.locator('[data-chart="lightingStrength"]')
    shadow = page.locator('#shadowStrength')
    expect(strength).to_have_value("2")
    expect(shadow).to_have_value("100")
    strength.select_option("3")
    assert js("ReliefMap.config().gain>1.4")
    assert js("""() => {
      const v=chartView(city())
      for(let y=60;y<240;y+=3) for(let x=30;x<285;x+=3){
        const h=ReliefMap.height(x,y)
        if(h>20) return Math.abs(ReliefMap.project(x,y,v)-(y*v.cos-h*v.sin*v.gain))<.001
      }
      return false
    }""")
    page.click("#lightStudy summary")
    page.wait_for_function("terrainLight.ready() && document.querySelector('#lightStudy output').value")
    def brightness():
        page.wait_for_function("new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(true))))")
        return js("""() => {
          const c=document.querySelector('#lightStudy canvas')
          const px=c.getContext('2d').getImageData(0,0,c.width,c.height).data
          let total=0
          for(let i=1;i<px.length;i+=12)total+=px[i]
          return total
        }""")
    base = brightness()
    shadow.press("Home")
    expect(page.locator("#shadowPercent")).to_have_text("0%")
    bright = brightness()
    shadow.press("End")
    expect(shadow).to_have_value("200")
    assert bright > base > brightness()
    shade = page.locator('[data-chart="relief"]')
    shade.uncheck()
    expect(shadow).to_be_disabled()
    assert js("ReliefMap.config().gain===1")
    shade.check()
    expect(shadow).to_have_value("200")
    assert js("JSON.parse(localStorage.moroviaChartPreferences).shadowStrength===200")
    page.click('#returnChart')
    page.wait_for_function('ReliefMap.ready || !ReliefMap.detailed')
    assert js("ReliefMap.config().gain>1.4 && chartPrefs.shadowStrength===200")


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
          const y=view.top+view.scale*(view.cos*c.y-view.sin*ReliefMap.height(c.x,c.y)*view.gain)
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
    expect(page.locator('[name="chartSurface"],[data-chart="satellite"],[data-chart="watercolor"]')).to_have_count(0)
    expect(selector).to_be_enabled()
    assert js("ReliefMap.active() && chartView(city()).angle===56")
    page.reload()
    page.click("#continueBtn")
    page.wait_for_function("ReliefMap.active()")
    expect(button).to_have_text("56°")
    assert js("chartPrefs.terrainAngle === 56 && chartPrefs.lightingStrength===3 && chartPrefs.shadowStrength===200")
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
                exercise_shores(page)
                exercise_shading(page)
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
