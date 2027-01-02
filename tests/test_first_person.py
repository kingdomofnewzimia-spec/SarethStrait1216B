"""End-to-end landscape, save/load, and travel checks against the single-file build."""

import shutil
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright


def test_first_person():
    root = Path(__file__).resolve().parents[1]
    handler = partial(SimpleHTTPRequestHandler, directory=str(root))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        try:
            page = browser.new_page(viewport={"width": 870, "height": 635}, has_touch=True)
            page.set_default_timeout(150000)
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            page.click(".seaMenu .gilded")
            page.click("#startNew")
            page.select_option("#appStart", "Neshavur")
            page.evaluate("selectedMountIndex=27;el('appMountName').value='Reed'")
            page.click("#appSubmit")
            page.click("[data-file-letter]")
            page.wait_for_function("mapLoaded && !document.body.dataset.surface && ReliefMap.active()")
            js = page.evaluate
            js("showPortLedger(false);state.hour=10;refresh()")
            view = page.frame_locator("#landscapeView")
            ready = "el('landscapeView')?.contentDocument?.getElementById('loading')?.hidden"
            def expect_mount(key, canopy=False):
                page.wait_for_function(
                    """([key, canopy]) => {
                        const body = document.getElementById('landscapeView')?.contentDocument?.body
                        return body?.dataset.mount === key && body.hasAttribute('data-canopy') === canopy
                    }""", arg=[key, canopy])
                assert view.locator("#mountView").is_visible() == bool(key)

            def expect_cabin(kind):
                page.wait_for_function(
                    """kind => document.getElementById('landscapeView')?.contentDocument
                        ?.body.dataset.cabin === kind""", arg=kind)
                assert view.locator("#cabin").inner_text() == ("Outside" if kind else "Cabin")
                expect_mount("")

            page.click("#firstPerson")
            page.wait_for_function(ready)
            assert view.locator("#place").inner_text() == "Neshavur"
            expect_mount("")
            view.locator("#play").click()
            view.locator("#choices button").nth(1).click()
            assert view.locator("#place").inner_text() == "Orsavel Highlands"
            expect_mount("starter-27")
            assert view.locator("#mode").inner_text() == "REED"
            assert view.locator("#cabin").is_hidden()
            page.keyboard.press("c")
            assert view.locator("#mountView").get_attribute("aria-pressed") == "true"
            view.locator("#next").click()
            expect_cabin("ferry")
            page.keyboard.press("c")
            expect_cabin("")
            view.locator("#next").click()
            expect_cabin("train")
            view.locator("#next").click()
            expect_cabin("air")
            view.locator("#switch").click()
            view.locator("#choices button").nth(1).click()
            assert view.locator("#cabin").is_hidden()
            view.locator("#play").click()
            page.wait_for_function("""+el('landscapeView').contentDocument.getElementById('progress').value>.13""")
            page.keyboard.press("Escape")
            page.wait_for_function("!FirstPerson.active() && mapIsVisible()")
            assert js("state.location==='Neshavur' && !state.travel")
            print("Town view, scenic tour and return passed", flush=True)

            # Load the actual ferry geometry partway through a slow passage.
            js("""() => {
                equipStableMount(27)
                const from=state.location,to='Urdavel',plan=playerPlan(from,to,'ferry')
                state.travel={...plan,from,to,mode:'ferry',hrs:quotePlan(plan).hrs,
                    animMs:4000000,start:performance.now()-1820000,clockProgress:.455}
                flushLedger()
            }""")
            page.reload()
            page.click("#continueBtn")
            page.wait_for_function("mapLoaded && !document.body.dataset.surface && ReliefMap.active()")
            page.set_viewport_size({"width": 390, "height": 844})
            js("showPortLedger(false)")
            def interrupt():
                js("""() => {
                    const tr=state.travel
                    tr.opportunity={at:travelProgress(),outlaw:true,title:'Passing cargo',
                        mode:'ferry',near:tr.from,route:tr.from+' to '+tr.to,body:'A trader passes.',
                        options:[{label:'Continue',desc:'Pass by.',effect:{}}]}
                    showTravelIncidentModal(tr.opportunity)
                }""")
                page.wait_for_selector('#incidentModal:not(.hidden)')
                assert not js("PassageWorld.cinematic()")
                assert not page.locator('#landscapeView').is_visible()
                page.tap('[data-incident-choice="0"]')
                page.wait_for_selector('#incidentModal.hidden', state="attached")
                assert js("state.travel.opportunity.resolved")

            page.keyboard.press("j")
            page.wait_for_function("PassageWorld.cinematic()")
            interrupt()
            page.wait_for_function("PassageWorld.cinematic() && !el('voyageHud').hidden")
            page.keyboard.press("Escape")
            interrupt()
            assert not js("PassageWorld.cinematic()")
            print("Cinematic event recovery and manual exit passed", flush=True)
            page.tap("#firstPerson")
            page.wait_for_function(ready)
            assert view.locator("#place").inner_text() == "Ferry"
            expect_cabin("ferry")
            view.locator("#cabin").tap()
            expect_cabin("")
            view.locator("#cabin").tap()
            expect_cabin("ferry")
            js("window.originalView=el('landscapeView')")
            interrupt()
            page.wait_for_function("el('landscapeView')===originalView && !originalView.hidden")
            expect_cabin("ferry")
            print("First-person camera retained across an encounter", flush=True)
            assert view.locator("#progress").is_disabled()
            assert view.locator("#switch").is_disabled()
            assert abs(float(view.locator("#progress").input_value()) - js("travelProgress()")) < .01
            assert js("state.travel.clockProgress>=.455")
            assert view.locator("#map").evaluate("b=>b.getBoundingClientRect().right<=innerWidth")
            view.locator("#play").tap()
            page.wait_for_function("Waycamp.isOpen() && state.travel.camped && !FirstPerson.active()")
            page.click('#campBook [data-wc="leave"]')
            assert js("!state.travel.camped")
            print("Save recovery, touch controls and camping passed", flush=True)

            # Verify the camera follows transfers without having to exit the viewer.
            js("""() => {
                const tr=state.travel, a=ROUTES.find(l=>l.key==='R24')
                const legs=[{mode:'railroad',points:a.alignment,km:55},
                            {mode:'highway',points:[[276,197],[270,195],[265,196]],km:2},
                            {mode:'skybridge',points:[[263,243],[95,593]],km:120}]
                Object.assign(tr,{legs,km:177,hrs:3,clockProgress:.23,start:performance.now()-tr.animMs*.23})
            }""")
            page.keyboard.press("v")
            page.wait_for_function(ready)
            assert view.locator("#place").inner_text() == "Railway"
            expect_cabin("train")
            js("state.travel.start=performance.now()-state.travel.animMs*.5")
            expect_mount("stable-27", canopy=True)
            assert view.locator("#mode").text_content() == "Teal Dwarf Woolly Mammoth"
            assert view.locator("#cabin").is_hidden()
            view.locator("#mountView").tap()
            expect_mount("stable-27", canopy=False)
            assert view.locator("#mountView").inner_text() == "Saddle"
            view.locator("#mountView").tap()
            expect_mount("stable-27", canopy=True)
            js("state.travel.start=performance.now()-state.travel.animMs*.72")
            page.wait_for_function("el('landscapeView')?.contentDocument?.getElementById('place').textContent==='Zeppelin'")
            expect_cabin("air")
            js("state.travel.start=performance.now()-state.travel.animMs")
            page.wait_for_function("!FirstPerson.active() && !state.travel && state.location==='Urdavel'")
            print("Transfers and arrival passed", flush=True)
            assert not errors, errors
        finally:
            browser.close()
            server.shutdown()


if __name__ == "__main__":
    test_first_person()
