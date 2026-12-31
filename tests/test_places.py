"""Exercise travel discoveries, changing local conditions, trading and saved discoveries."""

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
        assert not page.locator('#placesKey,.localVisit,.placeDispatch,.sailUI [data-site]').count()
        js("setTab('journal')")
        assert not page.locator('#placeNotes [data-return]').count()
        assert js("el('servicePlaces').hidden")
        # Old saves include both finished visits and sales without a story choice.
        js("""()=>{
          state.placeBook={Sarnvik:{choice:1,reward:'Fee',sight:'Old field note'}}
          state.placeSales={Eshevar:deliveryDate()}
          StraitPlaces.update()
        }""")
        assert page.locator('#placeNotes [data-return]').count() == 2
        js("""()=>{
          delete state.placeBook
          delete state.placeSales
          StraitPlaces.update()
          state.studio.settings.prompts=false
          state.cash=5000
          Object.assign(state.tickets,{railroad:40,ferry:40,skybridge:40})
          const dest='Merethra'
          planOrder({dest},bestRouteTo(dest).mode)
        }""")
        assert js("!Object.keys(state.placeFinds||{}).length")
        # Speed up a real journey, including a pause and an accelerated arrival.
        js("""()=>{
          travel()
          const tr=state.travel
          tr.opportunity=state.pendingTravelIncident=null
          tr.animMs=90000
          tr.hrs=2 // isolate travel from fatigue and supply exhaustion
          advancePassageClock(.1)
          if(!state.placeFinds.Veyrath||state.placeFinds.Merethra)throw Error('early sighting')
          if(!StraitPlaces.message(tr).includes('Quay of the Three Seals'))throw Error('notice')
          tr.camped=true
          advancePassageClock(1)
          if(state.placeFinds.Merethra)throw Error('discovered while camped')
          tr.camped=false
          tr.start-=91000
          window.showCivicUnitPanel=()=>{} // keep random civic meetings off the arrival card
          completeArrival()
        }""")
        page.click('#exchangeArrival .exVisit', timeout=20000)
        assert js("activeTab==='services'&&el('servicePlaces').open")
        box = page.locator('#straitPlaces')
        assert box.locator('h3').inner_text() == 'Shrine of the First Oar'
        assert box.locator('[data-visit]').count() == 2
        page.set_viewport_size({'width':390,'height':852})
        assert box.evaluate("b=>b.scrollWidth===b.clientWidth")
        box.locator('.ssPlate').click()
        page.wait_for_selector('#ssViewer[open]')
        page.keyboard.press('Escape')
        page.set_viewport_size({'width':1280,'height':820})
        js("setTab('journal');el('placeNotes').open=true")
        assert page.locator('#placeNotes [data-return]').count() == 2
        page.click('#placeNotes [data-return=Veyrath]')
        assert js("activeTab==='route'&&el('destSelect').value==='Veyrath'")
        js("setTab('services')")
        # Use the same town routes as the chart. Skip elapsed time between stops.
        js("""async ()=>{
          const view=el('straitPlaces'),pick=s=>view.querySelector(s)
          const ok=(v,t)=>{if(!v)throw Error(t)}
          const sites=CITIES.map(c=>StraitPlaces.at(c.name)).filter(Boolean)
          const count=key=>state.tickets[key]||0
          const ferry=count('ferry'),rail=count('railroad')
          const names=new Set(), images=new Set()
          const original=state.location
          // A trip can pass through a town without stopping there.
          const cross={from:'Velistra',to:'Merethra',
            legs:[{km:100,mode:'highway',points:[[370,93],[420,93]]}]}
          StraitPlaces.pass(cross,.15)
          ok(!state.placeFinds.Sarnvik,'too distant')
          StraitPlaces.pass(cross,.9)
          ok(state.placeFinds.Sarnvik,'missed intermediate town')
          for(const p of sites){
            if(p.town===original)continue
            const plan=bestRouteTo(p.town)
            ok(plan,'unreachable '+p.town)
            StraitPlaces.pass({...plan.route,from:original,to:p.town},1)
          }
          ok(Object.keys(state.placeFinds).length===24,'all sites discoverable')
          const old=state.studio.books
          state.location='Mirket'
          state.studio.books={...old,tide:{ending:'test',entries:[{choice:2}]}}
          StraitPlaces.update()
          ok(view.textContent.includes('One key hangs'),'ending remembered')
          state.studio.books=old
          StraitPlaces.update()
          ok(!view.textContent.includes('One key hangs'),'no spoilers')
          const realSky=skyReport,originalHour=state.hour
          const ordinary=sites.find(p=>p.i%6!==deliveryDate()%6)
          try{
            skyReport=()=>({name:'Fair',severity:'Green'})
            state.location=ordinary.town
            const report=()=>{StraitPlaces.update();return pick('.placeLife').textContent}
            state.hour=12
            const noon=report()
            state.hour=23
            const night=report()
            skyReport=()=>({name:'Heavy rain',severity:'Red'})
            state.hour=22
            const storm=report()
            ok(new Set([noon,night,storm]).size===3,'weather and watch')
          }finally{skyReport=realSky;state.hour=originalHour}
          for(const p of sites){
            ok(good(p.good),'unknown good')
            state.location=p.town
            StraitPlaces.update()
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
          StraitPlaces.update()
          const id=first.good,oldCash=state.cash
          const bid=sellPriceFor(city(),good(id))
          state.cargo[id]=2
          StraitPlaces.update()
          const sale=pick('[data-sell]')
          ok(sale,'fair today')
          sale.click()
          ok(state.cargo[id]===1&&state.cash===oldCash+bid+12,'wrong price')
          StraitPlaces.update()
          ok(!pick('[data-sell]'),'duplicate fair bonus')
          state.day+=6
          StraitPlaces.update()
          ok(pick('[data-sell]'),'next rotation')
          const args=[]
          StraitPlaces.atlas((...a)=>args.push(a))
          ok(args.length===25&&args.slice(1).every(row=>row.at(-1)().includes('ssPlate')),'atlas')
          state.location=original
          StraitPlaces.update()
          save();flushLedger()
        }""")
        page.reload()
        page.click('#continueBtn')
        assert js("Object.keys(state.placeBook).length===24&&Object.keys(state.placeSales).length===1")
        js("showPortLedger(false);draw(0,true)")
        js("setTab('journal');el('placeNotes').open=true")
        assert page.locator('#placeNotes [data-return]').count() == 24
        assert '24 found · 24 visited' in page.locator('#placeNotes summary').inner_text()
        assert not errors, errors


if __name__ == '__main__':
    test_places()
