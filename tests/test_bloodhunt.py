"""Exercise the offline game with Playwright and a local Chromium installation."""
import os
import shutil
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright


def test_bloodhunt():
    game = Path(__file__).resolve().parents[1] / 'index.html'
    handler = partial(SimpleHTTPRequestHandler, directory=str(game.parent))
    with ThreadingHTTPServer(('127.0.0.1', 0), handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(viewport={"width": 1366, "height": 950})
        page.set_default_timeout(50000)
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.goto(f'http://127.0.0.1:{server.server_port}/')
        try:
            exercise(page)
        except Exception:
            print(errors, page.evaluate("document.getElementById('campBook')?.innerText"))
            raise
        finally:
            server.shutdown()
        assert not errors, errors
        browser.close()


def exercise(page):
    js = page.evaluate
    def capture(name, selector='#campBook'):
        if os.getenv('CAMP_SHOTS'):
            page.locator(selector).screenshot(path=str(Path(os.environ['CAMP_SHOTS']) / (name+'.png')))

    def act(key):
        page.locator('#campBook [data-wc="'+key+'"]').click(timeout=9000)

    def camp(level, route=('Karzefan', 'Sahraket', 'highway'), caught=True, seen=True):
        js("""([level, [from,to,mode],caught,seen])=>{
          state.location=from
          const plan=playerPlan(from,to,mode)
          const progress=.16,animMs=40000000
          state.travel={...plan,from,to,mode,animMs,hrs:quotePlan(plan).hrs,
            start:performance.now()-progress*animMs,clockProgress:progress,opportunity:null}
          Object.assign(state,{fatigue:10,hunger:20,thirst:30,health:90,hour:12,cash:500})
          Object.assign(Orath.book(),{intro:true,level,flasks:2,auto:true,due:raceTime()+1,last:raceTime()})
          delete state.outlaw
          window.baseRoll ||= randKey
          randKey=key=>String(key).startsWith('bloodhunt|')?(caught?0:.99):
                        String(key).startsWith('witness|')?(seen?0:.99):baseRoll(key)
          Waycamp.enter()
        }""", [level, route, caught, seen])
        page.wait_for_selector('#campBook[open]')

    page.click('.seaMenu .gilded')
    page.click('#startNew')
    page.click('#appSubmit')
    page.click('[data-first-job]')
    page.wait_for_function('mapLoaded && !document.body.dataset.surface')
    js("showPortLedger(false)")
    camp(0)
    assert page.locator('[data-wc=field-blood]').count() == 0
    act('leave')
    camp(3)
    before = js('[raceTime(),state.travel.clockProgress,state.waycamp.stock]')
    assert '30% chance of a report' in page.locator('.wcVigil').text_content()
    capture('camp')
    act('field-blood')
    assert js('[raceTime(),state.travel.clockProgress,state.waycamp.stock]') == [before[0]+2, *before[1:]]
    assert js('state.orath.flasks===2 && state.orath.due-raceTime()===120 && state.thirst===18')
    assert js('state.outlaw.wanted===1 && state.outlaw.patrol && !state.outlaw.enabled && state.travel.reportedOffense')
    assert js('state.waycamp.notes.includes("basin.game") && state.travel.campHours===2')
    assert page.locator('[data-wc=field-blood]').is_disabled()
    capture('witness')
    act('intel')
    assert js('state.cash===492 && state.outlaw.patrol.intelUntil-raceTime()===24')
    assert not js('!!buyHunterIntel()')
    capture('report')
    page.reload()
    page.click('#continueBtn')
    page.wait_for_selector('#campBook[open]')
    assert js('state.cash===492 && hunterOffer().active && state.travel.camped')
    assert page.locator('[data-wc=field-blood]').is_disabled()
    assert '24 h left' in page.locator('#campBook .hunterIntel').text_content()
    act('leave')
    assert js('state.travel && !state.travel.camped && state.travel.to==="Sahraket"')
    camp(4,('Eshevar','Meruvet','ferry'),caught=False)
    js("outlawRecord().bond={amount:25,remaining:2};state.outlaw.wanted=4")
    page.set_viewport_size({'width':375,'height':812})
    act('tab3')
    assert 'Glassfin' in page.locator('.wcVigil').text_content()
    assert 'forfeits' in page.locator('.wcVigil').text_content()
    capture('mobile')
    act('field-blood')
    assert js('state.outlaw.wanted===5 && !state.outlaw.bond && state.orath.flasks===1')
    assert 'No blood taken' in page.locator('#campBook .wcMessage').text_content()
    assert js("el('campBook').querySelector('.wcScroll').scrollWidth<=el('campBook').clientWidth+1")
    act('leave')
    camp(1, seen=False)
    act('field-blood')
    assert js("!state.outlaw?.wanted && state.thirst===18 && Orath.level()===1")
    act('leave')
    camp(4, seen=False)
    js("Object.assign(state.orath,{auto:false,last:raceTime(),due:raceTime()-5})")
    act('tab0')
    assert 'overdue' in page.locator('.wcVigil').text_content()
    act('field-blood')
    assert js("Orath.level()===4 && state.orath.due-raceTime()===72 && state.health===89")
    act('leave')
    camp(3,('Sahraket','Meruvet','railroad'))
    assert page.locator('[data-wc=field-blood]').count() == 0
    act('flask')
    assert js('state.orath.flasks===1 && state.orath.due-raceTime()===120')
    assert page.locator('[data-wc=flask]').is_disabled()
    act('leave')
    page.set_viewport_size({'width':1366,'height':950})
    js("""()=>{
      state.travel=null
      state.outlaw.wanted=2
      reportSighting('Karzefan','A witness')
      setTab('route')
      el('outlawBook').open=true
      refresh()
    }""")
    page.locator('#outlawNoticeIntel button.hiBuy').click(timeout=9000)
    assert js('hunterOffer().active && state.cash===492')
    capture('route','#outlawNoticeIntel')
    js("setTab('services');refresh()")
    assert 'left' in page.locator('#hunterNewsIntel').text_content()
    js("state.outlaw.patrol.intelUntil=raceTime();state.cash=7;refresh()")
    assert page.locator('#hunterNewsIntel button.hiBuy').is_disabled()
    js("state.cash=8;refresh()")
    page.locator('#hunterNewsIntel button.hiBuy').click(timeout=9000)
    assert js("hunterOffer().active && state.cash===0")
    js("state.outlaw.wanted=0;advancePatrol(raceTime());refresh()")
    assert js("!state.outlaw.patrol && !hunterOffer()")
    assert not page.locator('#hunterNewsIntel').is_visible()


if __name__ == '__main__':
    test_bloodhunt()
    print('Bloodhunt and hunter intel checks passed.')
