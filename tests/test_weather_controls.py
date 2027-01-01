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


def check_terrain_weather(page):
    # A constant front isolates the terrain response from the moving waves.
    page.wait_for_function("ReliefMap.active()")
    page.evaluate("""() => {
      const A=airLayer,check=(ok,reason)=>{if(!ok)throw Error(reason)}
      const saved={...chartPrefs},band=pressureBand,point=currentPlayerPoint()
      try{
        const forecast=CITIES.map(c=>skyReport(c).severity)
        check(CITIES.every((c,i)=>conditionFor(c).weather===forecast[i]),'regional severity')
        let peak,wind,lee,water,desert
        for(let y=10;y<1100;y+=9)for(let x=15;x<1320;x+=9){
          const f=A.terrain(x,y)
          check(Math.abs(f.rain+f.snow+f.dust-1)<1e-6,'mixed phase')
          if(f.z>20)peak=f
          if(f.water){check(!f.dust,'dust over water');water=f}
          if(f.dust>.97)desert=f
          if(f.lift>.92&&f.lee<.04)wind={x,y}
          if(f.lee>.94&&f.lift<.03&&!f.water)lee={x,y}
        }
        check(peak.snow>.98&&water&&desert&&wind&&lee,'terrain samples')
        pressureBand=()=>.72
        const at=p=>skyReport(city(),0,p)
        const sum=f=>f.snow+f.rain+f.dust
        const a=at(wind),b=at(lee)
        check(sum(a)>sum(b)+.4,'windward lift and lee drying')
        Object.assign(chartPrefs,{terrainAngle:56,lightingStrength:3,weatherOverlays:true,weatherEvents:true})
        check(at(wind).severity===a.severity&&sum(at(wind))===sum(a),'display settings changed weather')
        const v=chartView(point)
        Object.assign(v,{scale:2,left:0,top:0})
        A.prepare(v,0,0,skyFlow())
        const ix=90,iy=102
        const value=()=>['snow','rain','dust'].map(k=>A.at(ix+v.left,iy+v.top,k))
        const before=value()
        v.left-=27;v.top-=11
        A.prepare(v,50,0,skyFlow())
        check(value().every((x,i)=>Math.abs(x-before[i])<1e-5),'front shifted on pan')
        pressureBand=()=>.1
        A.prepare(v,150,0,skyFlow())
        check(['rain','snow','dust'].every(k=>!A.peak(k)),'clear sky precipitation')
      }finally{
        pressureBand=band
        Object.assign(chartPrefs,saved)
        paintMapFrame(point)
      }
    }""")


def check_cloud_light(page):
    # Sample a whole repeat with time and drift held constant. The sun
    # should change the highlights without moving the cloud footprints.
    page.evaluate("cloudDeck.build()")
    page.wait_for_function("cloudDeck.ready")
    page.wait_for_timeout(1750)  # let the initial fade finish
    page.evaluate("""() => {
        const saved={...chartPrefs}, oldLight=frameLight
        const side=Math.min(384,canvas.width,canvas.height)
        const view={left:0,top:0,scale:side/768}
        function sample(azimuth,opacity=100){
            frameLight={...oldLight,azimuth,night:0,twilight:0}
            chartPrefs.cloudOpacity=opacity
            ctx.fillStyle='#000'
            ctx.fillRect(0,0,side,side)
            cloudDeck.render(view,0)
            return ctx.getImageData(0,0,side,side).data
        }
        try{
            Object.assign(chartPrefs,{weatherOverlays:true,realClouds:true,
                detail:1,cirrus:false,lowClouds:false})
            const east=sample(135),west=sample(225),noon=sample(180)
            const dense=sample(180,250),clear=sample(180,0)
            let diff=0,sky=0,bank=0
            for(let i=1;i<east.length;i+=4){
                if(clear[i])throw Error('Cloud opacity zero still draws the deck')
                diff+=Math.abs(east[i]-west[i])
                sky+=noon[i]
                bank+=dense[i]
            }
            if(diff<side*side||!sky||bank<=sky)throw Error('Cloud lighting or density lost')
        } finally {
            Object.assign(chartPrefs,saved)
            frameLight=oldLight
            paintMapFrame(currentPlayerPoint())
        }
    }""")


def check_cloud_order(page):
    # Draw the same passage in both modes. The deck has separate calls for
    # the shadow on the ground and the visible cloud banks above the weather.
    page.evaluate("""() => {
        const w=PassageWorld, deck=cloudDeck
        const original=[deck.render,airLayer.paint,w.sky,w.travel]
        const order=[]
        const wrap=(fn,key)=>(...args)=>{order.push(key);return fn(...args)}
        try {
            const from=state.location,to='Urdavel',plan=playerPlan(from,to,'ferry')
            showPortLedger(false)
            state.travel={...plan,from,to,mode:'ferry',hrs:quotePlan(plan).hrs,
                animMs:4000000,start:performance.now(),clockProgress:0}
            paintMapFrame(city())
            deck.render=(...args)=>{
                order.push(args[2]?'shadow':'clouds')
                return original[0](...args)
            }
            airLayer.paint=wrap(original[1],'mist')
            w.sky=wrap(original[2],'weather')
            w.travel=wrap(original[3],'player')
            for(const cinema of [false,true]){
                if(cinema)el('voyageStart').click()
                order.length=0
                paintMapFrame(city())
                if(w.cinematic()!==cinema||order.join()!=='shadow,mist,weather,clouds,player')
                    throw Error('Unexpected weather order in '+(cinema?'cinema':'chart')+' '+order)
            }
        } finally {
            ;[deck.render,airLayer.paint,w.sky,w.travel]=original
            el('voyageStop').click()
            state.travel=null
        }
    }""")


def check_weather(page):
    js = page.evaluate
    page.click(".seaMenu .gilded")
    page.click("#startNew")
    page.select_option("#appStart", "Neshavur")
    page.click("#appSubmit")
    page.click("[data-first-job]")
    page.wait_for_function("mapLoaded && window.PassageWorld")
    check_terrain_weather(page)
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
    check_cloud_order(page)
    check_cloud_light(page)
    assert js("el('ledger').scrollWidth <= el('ledger').clientWidth + 1")


if __name__ == "__main__":
    test_weather_controls()
