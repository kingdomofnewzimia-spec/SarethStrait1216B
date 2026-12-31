"""Exercise map visits, changing local conditions, trading and saved discoveries."""

import shutil
from contextlib import ExitStack
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from pathlib import Path
from playwright.sync_api import sync_playwright


def test_places():
    # Serve only the standalone document. Streaming large embedded portraits
    # through Playwright's route.fulfill on each reload can exceed the timeout.
    handler = partial(SimpleHTTPRequestHandler, directory=str(Path(__file__).resolve().parents[1]))
    with ThreadingHTTPServer(('127.0.0.1', 0), handler) as server, ExitStack() as stack, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        stack.callback(server.shutdown)
        url = f'http://127.0.0.1:{server.server_port}/'
        browser = pw.chromium.launch(executable_path=shutil.which('chromium'))
        page = browser.new_page(viewport={'width': 1344, 'height': 875})
        page.set_default_timeout(150000)
        errors = []
        page.on('pageerror', lambda err: errors.append(str(err)))
        page.route('**/*', lambda route: route.continue_() if route.request.url == url else route.abort())
        page.goto(url)
        js = page.evaluate
        page.click('.seaMenu .gilded')
        page.click('#startNew')
        page.select_option('#appStart', 'Veyrath')
        page.click('#appSubmit')
        page.click('[data-file-letter]')
        js("showPortLedger(false);draw(0,true)")
        page.click('.chartTools [aria-label="Find a city"]')
        page.locator('.cityFinder input').fill('Veyrath')
        page.click('.cityFinder section button')
        assert page.locator('.placeDispatch').inner_text()
        page.click('.localVisit')
        assert page.locator('#straitPlaces [data-visit]').count() == 2
        page.click('#straitPlaces [data-dismiss]')
        page.click('#placesKey')
        box = page.locator('#straitPlaces')
        assert box.locator('[data-site]').count() == 24
        box.locator('[data-filter=fair]').click()
        assert box.locator('[data-site]').count() == 4
        box.locator('[data-filter=all]').click()
        box.locator('input').fill('Moth Lock')
        assert box.locator('[data-site]').count() == 1
        box.locator('[data-site=Selkavun]').click()
        assert box.locator('[data-visit]').count() == 0
        box.locator('[data-plan]').click()
        assert js("activeTab==='route'&&el('destSelect').value==='Selkavun'")
        js("setTab('services')")
        page.click('#servicePlaces')
        assert box.locator('h3').inner_text() == 'Quay of the Three Seals'
        page.set_viewport_size({'width':390,'height':852})
        assert box.evaluate("b=>b.scrollWidth===b.clientWidth")
        box.locator('.ssPlate').click()
        page.wait_for_selector('#ssViewer[open]')
        page.keyboard.press('Escape')
        page.set_viewport_size({'width':1280,'height':820})
        # Use the same town routes as the chart. Skip elapsed time between stops.
        js("""async ()=>{
          const view=el('straitPlaces'),pick=s=>view.querySelector(s)
          const ok=(v,t)=>{if(!v)throw Error(t)}
          const sites=CITIES.map(c=>StraitPlaces.at(c.name)).filter(Boolean)
          const count=key=>state.tickets[key]||0
          const ferry=count('ferry'),rail=count('railroad')
          const names=new Set(), images=new Set()
          const original=state.location
          const old=state.studio.books
          state.studio.books={...old,tide:{ending:'test',entries:[{choice:2}]}}
          StraitPlaces.open('Mirket')
          ok(view.textContent.includes('One key hangs'),'ending remembered')
          state.studio.books=old
          StraitPlaces.open('Mirket')
          ok(!view.textContent.includes('One key hangs'),'no spoilers')
          const realSky=skyReport,originalHour=state.hour
          const ordinary=sites.find(p=>p.i%6!==deliveryDate()%6)
          try{
            skyReport=()=>({name:'Fair',severity:'Green'})
            state.hour=12
            const noon=StraitPlaces.report(ordinary)
            state.hour=23
            const night=StraitPlaces.report(ordinary)
            skyReport=()=>({name:'Heavy rain',severity:'Red'})
            const storm=StraitPlaces.report(ordinary)
            ok(new Set([noon,night,storm]).size===3,'weather and watch')
          }finally{skyReport=realSky;state.hour=originalHour}
          for(const p of sites){
            ok(p.town===original||bestRouteTo(p.town),'unreachable '+p.town)
            ok(good(p.good),'unknown good')
            state.location=p.town
            StraitPlaces.open(p.town)
            const b=pick('[data-visit="'+(names.size%2)+'"]')
            ok(b,'missing encounter '+p.town)
            names.add(pick('h3').textContent)
            const plate=pick('.ssPlate')
            images.add(plate.dataset.sceneArt)
            const img=new Image()
            img.src=plate.firstElementChild.style.backgroundImage.slice(5,-2)
            b.click()
            ok(pick('.placeResult')&&!pick('[data-visit]'),'recording '+p.town)
            ok(!view.textContent.includes('undefined'),'outcome '+p.town)
            const cash=state.cash
            b.click()
            ok(state.cash===cash,'duplicate reward')
            await img.decode()
          }
          ok(names.size===24&&images.size===24,'unique scenes')
          ok(count('ferry')===ferry+2&&count('railroad')===rail+2,'tickets')
          const first=sites.find(p=>p.i%6===deliveryDate()%6)
          state.location=first.town
          StraitPlaces.open(first.town)
          const id=first.good,oldCash=state.cash
          const bid=sellPriceFor(city(),good(id))
          state.cargo[id]=2
          StraitPlaces.open(first.town)
          const sale=pick('[data-sell]')
          ok(sale,'fair today')
          sale.click()
          ok(state.cargo[id]===1&&state.cash===oldCash+bid+12,'wrong price')
          StraitPlaces.open(first.town)
          ok(!pick('[data-sell]'),'duplicate fair bonus')
          state.day+=6
          StraitPlaces.open(first.town)
          ok(pick('[data-sell]'),'next rotation')
          const args=[]
          StraitPlaces.atlas((...a)=>args.push(a))
          ok(args.length===25&&args.slice(1).every(row=>row.at(-1)().includes('ssPlate')),'atlas')
          state.location=original
          StraitPlaces.close()
          save();flushLedger()
        }""")
        page.reload()
        page.click('#continueBtn')
        assert js("Object.keys(state.placeBook).length===24&&Object.keys(state.placeSales).length===1")
        js("showPortLedger(false);draw(0,true)")
        page.click('#placesKey')
        box.locator('[data-filter=new]').click()
        assert box.locator('[data-site]').count() == 0
        assert not errors, errors


if __name__ == '__main__':
    test_places()
