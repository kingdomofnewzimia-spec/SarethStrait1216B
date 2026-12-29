"""Check privateer offers, saved battles, single payment and the boundary with piracy."""
import shutil
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright


def check_voyage(page):
    js = page.evaluate
    js("""() => {
      state.cash=1500
      state.vessel={port:state.location,type:2,hull:125,raids:0,escorts:0,runs:0}
      setTab('route')
    }""")
    page.click('#tab-route button[onclick^="Shipyard"]')
    page.click('#shipyard .letterLink')
    page.locator('#shipyard').get_by_role("button", name="Close", exact=True).click()
    js("setTab('contracts')")
    page.click("#jobSources summary")
    page.locator('#jobSources button').filter(has_text='Privateer contracts').click()
    expect(page.locator('.marque select')).to_be_visible()
    page.select_option('#shipyard [aria-label="Destination port"]', 'Urdavel')
    expect(page.locator('.marque header')).to_contain_text('Neshavur → Urdavel')
    assert page.locator('.marque option').count() == 2
    page.select_option('.marque select', '1')
    expect(page.locator('.marque')).to_contain_text('16–20 resolve')
    page.select_option('.marque select', '0')
    name = page.locator('.marque option:checked').inner_text().split(' · ')[0]
    assert js("!outlawRecord().enabled && !outlawRecord().wanted")
    page.click('.marque button')
    assert js("state.travel.opportunity.letter.target") == name
    js("""() => {
      const t=state.travel
      t.start=performance.now()-t.animMs*.52
      currentPlayerPoint()
    }""")
    expect(page.locator('#incidentKind')).to_contain_text('Privateer contract')
    page.locator('#incidentOptions button').filter(has_text='Press').click()
    before = js("state.travel.opportunity")
    page.reload()
    page.click("#continueBtn")
    expect(page.locator('#incidentTitle')).to_contain_text(name)
    assert js('state.travel.opportunity') == before
    assert js("""() => {
      const t=state.travel,e=t.opportunity,cash=state.cash,rep=state.rep
      const win=e.prize+e.letter.bonus
      for(let i=0;i<3&&!e.end;i++){
        const b=[...el('incidentOptions').children].find(n=>n.textContent.startsWith('Press'))
        b.click();b.click()
      }
      return e.paid===win && state.cash===cash+win && state.rep===rep+1
        && state.privateer.won===1 && state.privateer.bonuses===1 && !state.vessel.raids
        && state.privateer.paid===win && !state.vessel.escorts && !outlawRecord().wanted
    }""")
    page.click('#incidentOptions button')
    js("""state.pendingTravelIncident=null;state.travel.start=performance.now()-state.travel.animMs-1;currentPlayerPoint()""")
    page.wait_for_function("!state.travel && state.vessel.port==='Urdavel'")
    assert js("state.strait.trips[0].privateer===state.privateer.paid && !outlawRecord().wanted")


def check_boundaries(page):
    page.evaluate("""() => {
      const check=(ok,msg)=>{if(!ok)throw Error(msg)}
      const from='Ostrasker',to='Merethra',r=outlawRecord()
      const v=state.vessel
      Object.assign(r,{enabled:true,wanted:2,notoriety:3,offenses:2,prizes:1})
      const prior=Morality.score()
      const tr=state.travel={...Offshore.plan(from,to),from,to}
      function move(e,label){
       Shipyard.fight(e)
       const b=[...el('incidentOptions').children].find(n=>n.textContent.startsWith(label))
       b.click();b.click()
      }
      for(const outcome of ['withdraw','timeout','rescue','base','late','quick']){
       const e=tr.opportunity=Shipyard.begin(tr,3,1)
       check(e.hard && e.open && e.resolve>=16 && e.resolve<=20,'armored')
       const cash=state.cash,wins=state.privateer.won
       v.hull=120
       if(outcome==='withdraw')move(e,'Withdraw')
       if(outcome==='timeout'){e.round=6;move(e,'Regroup')}
       if(outcome==='rescue'){v.hull=1;move(e,'Press')}
       if(['base','late','quick'].includes(outcome)){
        e.letter.rush=outcome!=='base'
        e.round=outcome==='late'?5:4
        e.resolve=1;move(e,'Fire')
        check(e.end && state.cash===cash+e.prize+(outcome==='quick'?9:0),'bonus '+outcome)
        check(state.privateer.won===wins+1,'credit')
       }else check(e.end && state.cash===cash && state.privateer.won===wins,'no pay '+outcome)
       check(!tr.outlawOffense && r.wanted===2 && r.offenses===2 && r.prizes===1
        && r.notoriety===3 && prior===Morality.score(),'no crime')
      }
      const coast={...playerPlan('Neshavur','Urdavel','ferry'),from:'Neshavur',to:'Urdavel'}
      const raid=Shipyard.begin(coast,2)
      check(!raid.letter && raid.reported && coast.outlawOffense && r.wanted===4
        && r.offenses===3 && Morality.score()===prior-16,'ordinary piracy')
    }""")


def test_privateers():
    root = Path(__file__).resolve().parents[1]
    handler = partial(SimpleHTTPRequestHandler, directory=str(root))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
            page = browser.new_page(viewport={"width":1160,"height":850})
            page.set_default_timeout(45000)
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            page.click(".seaMenu .gilded")
            page.click("#startNew")
            page.select_option("#appStart", "Neshavur")
            page.click("#appSubmit")
            page.click("[data-first-job]")
            page.wait_for_function("mapLoaded && !document.body.dataset.surface")
            check_voyage(page)
            check_boundaries(page)
            assert not errors, errors
            browser.close()
        finally:
            server.shutdown()


if __name__ == "__main__":
    test_privateers()
