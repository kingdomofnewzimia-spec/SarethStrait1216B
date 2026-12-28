"""Scene coverage and saved-encounter checks. Run with Playwright and Chromium."""

import shutil
from contextlib import ExitStack
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from pathlib import Path
from playwright.sync_api import sync_playwright


def test_scenes():
    # Serve only the standalone document. Streaming large embedded portraits
    # through Playwright's route.fulfill on each reload can exceed the timeout.
    handler = partial(SimpleHTTPRequestHandler, directory=str(Path(__file__).resolve().parents[1]))
    with ThreadingHTTPServer(('127.0.0.1', 0), handler) as server, ExitStack() as stack, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        stack.callback(server.shutdown)
        url = f'http://127.0.0.1:{server.server_port}/'
        browser = pw.chromium.launch(executable_path=shutil.which('chromium'))
        page = browser.new_page(viewport={'width': 1344, 'height': 875})
        page.set_default_timeout(75000)
        errors = []
        page.on('pageerror', lambda err: errors.append(str(err)))
        page.route('**/*', lambda route: route.continue_() if route.request.url == url else route.abort())
        page.goto(url)
        js = page.evaluate
        page.click('.seaMenu .gilded')
        page.click('#startNew')
        assert js("""async () => {
          const pets = Array.from(document.querySelectorAll('#companionPicker img'))
          await Promise.all(pets.map(async img=>{img.loading='eager';await img.decode()}))
          return pets.length===10 && new Set(pets.map(img=>img.src)).size===10 &&
                 pets.every(img=>img.naturalWidth===img.naturalHeight && img.naturalWidth>300)
        }""")
        page.click('#appSubmit')
        page.wait_for_selector('#studioStoryInner [data-scene-art="windows-2"]')
        page.click('[data-first-job]')
        page.wait_for_function('mapLoaded && !document.body.dataset.surface')
        js("showPortLedger(false)")
        assert js("""() => {
          const visible = selector => document.querySelector(selector + ' [data-scene-art]')?.dataset.sceneArt
          if (visible('#tab-journal') !== 'windows-1' || visible('#tab-lore') !== 'windows-0') return false
          const events = new Set()
          function show(ev) {
            showTravelIncidentModal({chance:.35, mode:'road', body:'', route:'Test passage', ...ev})
            const all = document.querySelectorAll('#incidentBody [data-scene-art]')
            if (all.length !== 1) throw Error('Missing or duplicate illustration for ' + ev.title)
            const id = all[0].dataset.sceneArt
            events.add(id)
            return id
          }
          for (const c of passageCards) {
            const byTitle = show(c)
            const fromSave = show({sceneId:c.id, title:'Earlier title'})
            if (byTitle !== fromSave || !byTitle.startsWith('passage')) throw Error(c.id)
          }
          for (const [title] of Object.values(reliefScenes).flat()) show({title})
          const names = Object.values(WILDLIFE).flat().map(v => v[0])
          for (const mode of ['ferry','skybridge','railroad']) names.push(travelWildlife(city(),mode)[0][0])
          for (const title of new Set(names)) show({title})
          for (const title of ['A pirate’s claim', 'The unclaimed railway payment',
                               'A disputed skybridge consignment', 'The caravan account']) show({title})
          const tr={mode:'road',from:state.location,to:state.location,km:40}
          const info={from:city(),to:city(),cond:{weather:'Red'},region:'plains'}
          for (const make of [makeDiseaseIncident,makeHatchIncident,makeWarLeagueIncident,makeMissionaryIncident])
            show(make(tr,info))
          for (const mode of ['ferry','skybridge','road']) show(makeCrimeIncident({...tr,mode},info))
          const realSky = skyReport
          try {
            for (const [index, mode] of ['road','road','road','railroad','ferry','skybridge'].entries()) {
              skyReport = () => ({snow:index===0?1:0, dust:index===1?1:0})
              const ev = {...makeWeatherIncident({...tr,mode},info),mode}
              const current = show(ev)
              delete ev.weatherScene
              if (current !== 'weather-'+index || show(ev) !== current) throw Error('Weather ' + index)
            }
          } finally {skyReport=realSky}
          showTravelIncidentModal({orathArt:2,body:'',route:'',mode:'road',options:[]})
          if (!document.querySelector('#incidentBody .orScene') || visible('#incidentBody')) return false
          hideTravelIncidentModal()
          return events.size
        }""") == 93
        # Decode every embedded sheet, including the final row of the catalogue.
        assert js("""async () => {
          const keys=['danger','weather','fieldA','fieldB','passageA','passageB','passageC',
                      'register','service','wild1','wild2','windows']
          return await Promise.all(keys.map(async key=>{
            const tmp=document.createElement('div')
            tmp.innerHTML=SarethArt.art(key,0,'Test')
            const img = new Image()
            img.src=tmp.querySelector('span').style.backgroundImage.slice(5,-2)
            await img.decode()
            return img.naturalWidth>1500
          }))
        }""") == [True]*12
        # Every species needs its own frame, including the seal in older encounters.
        assert js("""async () => {
          const positions = new Set(), urls = new Set()
          for (const [group,frames] of Object.entries(animalFrames)) {
            for (const i of Object.keys(frames)) {
              const tmp = document.createElement('div')
              tmp.innerHTML = SarethArt.art(group,Number(i),'Wildlife')
              const span = tmp.querySelector('.ssPicture')
              const url = span.style.backgroundImage.slice(5,-2)
              positions.add(url + '/' + span.style.backgroundPosition)
              urls.add(url)
            }
          }
          await Promise.all(Array.from(urls, async url=>{
            const img = new Image()
            img.src=url
            await img.decode()
            if (img.naturalWidth < 1500 || img.naturalHeight < 1000) throw Error('Wildlife resolution')
          }))
          return [positions.size,urls.size]
        }""") == [39,10]
        page.set_viewport_size({'width': 360,'height': 684})
        js("""() => {
          const card=passageCards[0]
          state.pendingTravelIncident={...card,sceneId:card.id,route:'Test route',aid:true,options:[
            {label:'Continue',effect:{}}]}
          showTravelIncidentModal()
        }""")
        plate = page.locator('#incidentBody .ssPlate')
        plate.click()
        assert js("el('ssViewer').open && !el('orGallery').open")
        page.keyboard.press('Escape')
        assert js("""!el('ssViewer').open && !el('incidentModal').classList.contains('hidden')
                     && document.activeElement.matches('.ssPlate')""")
        assert js("el('incidentBody').scrollWidth <= el('incidentBody').clientWidth")
        js("state.pendingTravelIncident=null;hideTravelIncidentModal()")
        js("showCivicUnitPanel('hm-customs')")
        assert page.locator('#civicModal .ssPlate').get_attribute('data-scene-art') == 'service-9'
        page.click('#civicClose2')
        js("""() => {
          const rec=outlawRecord()
          rec.custody={phase:'challenge',wanted:2,city:state.location,odds:50}
          custodyCheck(); custodyCheck()
        }""")
        for phase, arrests, key in [('challenge',0,'danger-0'),('booked',1,'danger-1'),('booked',3,'windows-5')]:
            js("""([phase,n])=>{state.outlaw.arrests=n;state.outlaw.custody.phase=phase;custodyCheck()}""",
               [phase,arrests])
            assert page.locator('#custodyDesk .ssPlate').get_attribute('data-scene-art') == key
        js("delete state.outlaw.custody;el('custodyDesk').close();state.health=0;checkMerchantCondition()")
        page.click('#conditionModal .ssPlate')
        page.keyboard.press('Escape')
        assert js("!el('conditionModal').hidden && !el('ssViewer').open")
        page.click('#recoverMerchant')
        js("""() => {
          showPortLedger(false)
          Waycamp.enter()
          state.waycamp.notes = ['grass','wood','reed','ridge','frost','basin','strand','delta','bay','sound']
            .flatMap(id=>['game','plant','watch'].map(key=>id+'.'+key))
          document.querySelector('[data-wc=tab3]').click()
        }""")
        assert js("""new Set([...document.querySelectorAll('#campBook .ssEntry button')]
                        .map(b=>b.dataset.sceneArt)).size""") == 30
        page.click('#campBook .ssEntry:last-child button >> nth=-1')
        assert js("el('ssCaption').textContent") == 'Keelback whale'
        page.click('#ssViewer button')
        page.click('[data-wc=leave]')
        js("""() => {
          const from='Eshevar', to='Meruvet', mode='ferry'
          const plan=playerPlan(from,to,mode)
          state.location=from
          state.travel={...plan,from,to,mode,hrs:quotePlan(plan).hrs,animMs:40000000,
                        clockProgress:.5,start:performance.now()-20000000,ship:'Reed steam cutter'}
          state.vessel={type:0,fit:0,hull:60,port:from}
        }""")
        # Resume an actual paused passage. The save must not contain image URLs or data.
        js("""() => {
          const tr=state.travel, c=passageCards[3]
          tr.opportunity={...c,sceneId:c.id,route:tr.from+' → '+tr.to,at:.48,aid:true,
                          options:[{label:'Continue the journey',effect:{}}]}
          tr.clockProgress=.48
          flushLedger()
        }""")
        assert js("""!JSON.stringify(state.travel.opportunity).includes('blob:')""")
        page.reload()
        page.click('#continueBtn')
        page.wait_for_selector('#incidentBody [data-scene-art="passageA-3"]')
        page.click('#incidentOptions [data-incident-choice="0"]')
        assert js("state.travel.opportunity.resolved")

        for kind, image in [('sea',3),('rail',4),('road',5)]:
            js("""kind=>{
              const e={at:.5,round:1,seed:1,resolve:12,scene:0,prize:24,pay:24,guard:12,effort:3,energy:3}
              if(kind==='sea')e.sea=1
              else Object.assign(e,{land:true,rail:kind==='rail',mode:kind==='rail'?'railroad':'road'})
              state.travel.opportunity=e
              showTravelIncidentModal(e)
            }""",kind)
            assert plate.get_attribute('data-scene-art') == 'danger-'+str(image)
            assert page.locator('#incidentOptions button').count() >= 3
        assert not errors, errors
        browser.close()


if __name__ == '__main__':
    test_scenes()
