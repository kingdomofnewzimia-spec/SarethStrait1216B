"""Check live chart/landscape agreement and WebGL draws through changing fronts."""

import shutil
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright


def test_first_person_weather():
    root = Path(__file__).resolve().parents[1]
    handler = partial(SimpleHTTPRequestHandler, directory=str(root))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        try:
            page = browser.new_page(viewport={"width": 720, "height": 540})
            page.set_default_timeout(120000)
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            page.click(".seaMenu .gilded")
            page.click("#startNew")
            page.select_option("#appStart", "Neshavur")
            page.click("#appSubmit")
            page.click("[data-first-job]")
            page.wait_for_function("mapLoaded && ReliefMap.active() && !document.body.dataset.surface")
            page.evaluate("""() => {
                showPortLedger(false)
                const original=skyReport
                window.front={rain:1,snow:0,dust:0,fog:.4}
                skyReport=(...args)=>({...original(...args),...front})
                Object.assign(chartPrefs,{storm:80,weatherOverlays:true,weatherEvents:true,life:true})
                const sample=PassageWorld.landscapeWeather
                window.mismatches=0
                PassageWorld.landscapeWeather=(...args)=>{
                    const wx=sample(...args),w=PassageWorld.currentWeather()
                    if(!args[1]&&miniature.moving()&&chartPrefs.weatherEvents&&
                       ['rain','snow','dust'].some((k,i)=>Math.abs(wx.events[i]-w[k]*.8)>1e-5))mismatches++
                    window.wx=wx
                    return wx
                }
            }""")
            page.wait_for_function("PassageWorld.currentWeather()?.rain>.65")
            page.click("#firstPerson")
            page.wait_for_function("el('landscapeView')?.contentDocument?.getElementById('loading')?.hidden && window.wx")
            page.evaluate("""() => {
                const gl=el('landscapeView').contentDocument.getElementById('world').getContext('webgl2')
                const draw=gl.drawArraysInstanced.bind(gl)
                window.seen=[]
                gl.drawArraysInstanced=(...a)=>{
                    const prog=gl.getParameter(gl.CURRENT_PROGRAM)
                    const phase=gl.getUniformLocation(prog,'phase')
                    if(phase && a[3]>0)seen.push(gl.getUniform(prog,phase))
                    draw(...a)
                }
                window.glError=()=>gl.getError()
            }""")
            page.wait_for_function("seen.includes(0) && wx.ground[0]>.2")
            page.evaluate("front={rain:.45,snow:.55,dust:0,fog:.3};seen=[]")
            page.wait_for_function("wx.events[1]>.16 && seen.includes(0) && seen.includes(1)")
            print("Chart rain and mixed precipitation passed", flush=True)
            page.evaluate("front={rain:0,snow:0,dust:1,haze:.9,fog:0};seen=[]")
            page.wait_for_function("wx.events[2]>.46 && wx.ground[3]>.28 && seen.includes(2)")
            page.evaluate("chartPrefs.weatherEvents=false")
            page.wait_for_function("wx.events.slice(0,3).every(v=>v===0) && wx.ground[3]>.25")
            page.evaluate("Object.assign(chartPrefs,{weatherEvents:true,weatherOverlays:false});seen=[]")
            page.wait_for_function("seen.includes(2) && wx.sky[0]===0 && wx.sky[1]===0 && wx.ground.every(v=>v===0)")
            page.emulate_media(reduced_motion="reduce")
            page.wait_for_function("wx.events.every(v=>v===0) && wx.flash[1]===0")
            assert page.evaluate("mismatches===0 && glError()===0")
            page.keyboard.press("Escape")
            page.wait_for_function("!FirstPerson.active() && mapIsVisible()")
            assert not errors, errors
            print("Dust, independent settings, reduced motion, and return to map passed", flush=True)
        finally:
            browser.close()
            server.shutdown()


if __name__ == "__main__":
    test_first_person_weather()
