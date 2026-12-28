"""Follow the existing river both ways, including a connection and the shipyard."""

import shutil
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright


def check_channel(page):
    assert page.evaluate("""() => {
      const full=playerPlan('Urdavel','Serevash','ferry')
      if(!full.path.includes('Neshavur') || quotePlan(full).tickets.ferry!==1 ||
         !cityServices.get('Neshavur').has('ferry') ||
         !playerPlan('Neshavur','Meruvet','railroad') ||
         !playerPlan('Neshavur','Karzefan','highway'))return false
      if(JSON.stringify([...upperUravel.channel,...lowerUravel.channel.slice(1)])!==
         JSON.stringify(uravelFerry.channel))return false
      for(const r of [uravelFerry,upperUravel,lowerUravel]){
        const line='line-'+ROUTES.indexOf(r)
        if(!cityServices.get(r.from).has('ferry') ||
           new Set(ROUTES.map(r=>r.key)).size!==ROUTES.length)return false
        for(let i=1;i<r.channel.length;i++){
          const [a,b]=r.channel[i-1], [u,v]=r.channel[i]
          for(let j=0;j<=100;j++){
            const x=a+(u-a)*j/100,y=b+(v-b)*j/100
            if(bankDistance(Math.floor(x)+MAP_W*Math.floor(y))<=0 ||
               ReliefMap.height(x,y)>=.01)throw Error('Dry river channel near '+i)
          }
        }
        for(const [a,b,dir] of [[r.from,r.to,'Downstream'],[r.to,r.from,'Upstream']]){
          const plan=playerPlan(a,b,'ferry'),direct=playerPlan(a,b,line)
          const expected=a===r.from?r.channel:r.channel.slice().reverse()
          for(const p of [plan,direct]){
            if(!isUravelCrossing(p)||isDeltaCrossing(p)||quotePlan(p).tickets.ferry!==1 ||
               JSON.stringify(p.legs[0].points)!==JSON.stringify(expected))throw Error('Path from '+a)
            if(Math.abs(p.km-shortestPath(a,b,'ferry').km)>.001)throw Error('Distance from '+a)
            for(const t of [0,.25,.5,.75,1]){
              if(uravelPassage(p,t)!==dir||Offshore.exposed(p,t))throw Error('Position from '+a)
            }
          }
        }
      }
      for (const r of [uravelFerry,lowerUravel]){
        const a=playerPlan('Sahraket',r.from,'ferry'), b=playerPlan(r.from,'Sahraket','ferry')
        if(!(a.path[1]===r.to && b.path.at(-2)===r.to &&
          uravelPassage(a,0)===null && uravelPassage(a,1)==='Upstream' &&
          uravelPassage(b,0)==='Downstream' && uravelPassage(b,1)===null))return false
      }
      return true
    }""")


def check_public_counter(page):
    js = page.evaluate
    page.set_viewport_size({"width":375,"height":812})
    js("state.tickets.ferry=0;refresh()")
    cash = js("state.cash")
    page.click("#pagesButton")
    page.locator("#pageIndex").get_by_role("button", name="Public ferries", exact=True).click()
    expect(page.locator("#travelMode")).to_have_value("ferry")
    expect(page.locator(".quayTitle")).to_contain_text("Neshavur")
    for dest in ["Urdavel", "Serevash"]:
        expect(page.locator(f'[data-river-ferry="{dest}"]')).to_be_visible()
    page.click("#pagesButton")
    page.locator("#pageIndex").get_by_text("Visit town", exact=True).click()
    page.locator("#registerBook").get_by_role("button", name="Public ferries", exact=True).click()
    js("setTab('services')")
    page.click("#serviceFerries")
    js("Shipyard.show()")
    page.click("#shipyard .publicCounter")
    assert js("!state.vessel && !state.travel && state.cash") == cash
    page.click('[data-river-ferry="Serevash"]')
    expect(page.locator(".primaryFare")).to_contain_text("ferry ticket")
    page.click(".primaryFare")
    expect(page.locator("#travelBtn")).to_contain_text("Board ferry")
    assert js("state.cash + ticketPrices.ferry") == cash
    assert js("state.tickets.ferry===1 && !state.travel")


def sail(page, dest):
    js = page.evaluate
    js("Object.assign(state,{hunger:0,thirst:0,fatigue:0,health:100});setTab('route')")
    page.click(f'[data-river-ferry="{dest}"]')
    expect(page.locator("#destSelect")).to_have_value(dest)
    expect(page.locator("#routeInfo")).to_contain_text("Uravel River Ferry")
    assert js("""() => {
        const r=ROUTES[Number(el('travelMode').value.slice(5))]
        return uravelLines.includes(r) && [r.from,r.to].includes(el('destSelect').value)
    }""")
    tickets = js("state.tickets.ferry")
    page.click("#travelBtn")
    assert js("isUravelCrossing(state.travel)")
    assert js("state.tickets.ferry") == tickets - 1
    assert js("""() => {
      const tr=state.travel
      if(tr.opportunity)tr.opportunity.resolved=true
      state.pendingTravelIncident=null
      tr.animMs=150000
      tr.start=performance.now()-.45*tr.animMs
      currentPlayerPoint()
      return passageLine(tr,0).includes(tr.from) && passageLine(tr,1).includes(tr.to)
          && Offshore.position(tr,.45)==='Uravel River'
    }""")
    expect(page.locator("#travelStatusAlt")).to_contain_text("Uravel River")
    js("state.travel.start=performance.now()-state.travel.animMs-5;currentPlayerPoint()")
    page.wait_for_function("dest=>state.location===dest && !state.travel", arg=dest)
    for _ in range(4):
        page.wait_for_timeout(300)
        modal = js("document.body.dataset.surface||''")
        if not modal:
            break
        if modal == "civicModal":
            page.click("#civicClose")
        elif modal == "rivalModal":
            js("closeRivalMeeting()")
        else:
            page.keyboard.press("Escape")


def test_uravel():
    root = Path(__file__).resolve().parents[1]
    handler = partial(SimpleHTTPRequestHandler, directory=str(root))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
            page = browser.new_page(viewport={"width":1160,"height":790})
            page.set_default_timeout(60000)
            errors = []
            page.on('pageerror', lambda exc: errors.append(str(exc)))
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            page.click(".seaMenu .gilded")
            page.click("#startNew")
            page.select_option("#appStart", "Urdavel")
            page.click("#appSubmit")
            page.click("[data-first-job]")
            page.wait_for_function("mapLoaded && !document.body.dataset.surface && ReliefMap.active()")
            check_channel(page)
            js = page.evaluate
            js("House.prefs.noArrival=true;state.cash=5000;state.tickets.ferry=8;refresh()")
            sail(page, "Serevash")
            sail(page, "Urdavel")
            sail(page, "Neshavur")
            check_public_counter(page)
            sail(page, "Serevash")
            page.set_viewport_size({"width":1160,"height":790})
            js("state.tickets.ferry=3;refresh()")
            for dest in ["Neshavur", "Urdavel", "Neshavur"]:
                sail(page, dest)
            js("Shipyard.show()")
            expect(page.locator("#shipyard")).to_contain_text("River port")
            page.once("dialog", lambda d: d.accept())
            page.locator("#shipyard button").filter(has_text="Buy ·").first.click()
            page.select_option("#shipyard [aria-label='Destination port']", "Serevash")
            expect(page.locator("#shipyard")).to_contain_text("Uravel River Ferry")
            assert js("state.vessel.port==='Neshavur'")
            page.select_option("#shipyard [aria-label='Destination port']", "Urdavel")
            expect(page.locator("#shipyard")).to_contain_text("Uravel River Ferry")
            assert not errors, errors
            browser.close()
        finally:
            server.shutdown()


if __name__ == "__main__":
    test_uravel()
