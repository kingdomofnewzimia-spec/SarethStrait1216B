"""Exercise existing inventories, live purchases and travel with magical gear."""

import shutil
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright


def check_catalog(page):
    # Populate only the old art/wear keys, with no saved stat modifiers.
    page.evaluate("""() => {
        const b=estateBook()
        const check=(ok,msg)=>{if(!ok)throw Error(msg)}
        const near=(a,b)=>Math.abs(a-b)<1e-7
        const names=new Set(),K=Keepsakes
        check(K.catalog.size===65 && K.sets.size===13,'catalog')
        const old=state.cargo
        const testMode={legs:['ferry','railroad','highway','camel','skybridge'].map(mode=>({mode,km:3600})),km:18000}
        const normal=journeyCosts(120),cost=quotePlan(testMode).cost
        const chance=travelIncidentChance('ferry',{km:1000})
        for(const k of Object.keys(estateArt)){
            b.art=[k];b.wear=k
            const p=K.current()
            check(p?.key===k && p.title===estateArt[k] && !p.complete,k)
            check(!names.has(p.name)&&p.summary&&!p.summary.includes('undefined'),k+' spell')
            names.add(p.name)
            for(const complete of [false,true]){
                if(complete)b.art=p.set.members.slice()
                const active=K.current(),fx=active.fx
                check(!!active.complete===complete,k+' set')
                const costs=journeyCosts(120)
                for(const stat of Object.keys(normal)){
                    check(near(costs[stat],normal[stat]*(1-(fx[stat]||0)/100)),k+' '+stat)
                    check(costs[stat]>=0,k+' negative cost')
                }
                const risk=travelIncidentChance('ferry',{km:1000})
                check(near(risk,chance*(1-(fx.risk||0)/100)),k+' risk')
                const q=quotePlan(testMode)
                const save=Math.round(testMode.legs.reduce((n,l)=>
                    n+routeCostFor(l.mode,l.km)*((fx.fare||0)+(fx[l.mode]||0))/100,0))
                check(q.saved===save && q.cost===cost-save && quotePlan(testMode,false).cost===cost,k+' fare')
                const opt={effect:{health:-12,delay:6,cash:9}}
                for(let i=0;i<2;i++){
                    const {effect}=K.protect({},opt)
                    check(effect.health===-12+(fx.guard||0)&&effect.delay===6-(fx.delay||0),k+' incident')
                }
                check(K.protect({outlaw:true},opt).effect.health===-12,k+' raid')
                check(K.healing(23)===0&&K.healing(240)===5*(fx.regen||0),k+' healing')
            }
            b.art=b.art.filter(n=>n!==k)
            check(K.current()===null && quotePlan(testMode).cost===cost,k+' missing')
        }
        b.wear='nsj';b.art=['nsj'];state.cargo={grain:5}
        handleSpoilage(1000)
        check(!state.cargo.grain,'baseline spoilage')
        b.art=K.sets.get('nsj').members.slice();state.cargo={grain:5}
        handleSpoilage(1000)
        check(state.cargo.grain===5,'frozen hold')
        b.art=['city:Meruvet'];b.wear='city:Meruvet'
        handleSpoilage(1000)
        check(state.cargo.grain===1,'saved unit')
        b.art=[];b.wear='';state.cargo=old
    }""")


def check_camp(page):
    # Use a real camp menu with known supplies, daylight and weather.
    js = page.evaluate
    js("""() => {
        const from='Karzefan',to='Sahraket',mode='highway',animMs=40000000
        const plan=playerPlan(from,to,mode), b=estateBook()
        Object.assign(state,{location:from,health:50,hunger:20,thirst:30,fatigue:10,hour:12})
        state.travel={...plan,from,to,mode,animMs,hrs:quotePlan(plan).hrs,
          start:performance.now()-.16*animMs,clockProgress:.16,opportunity:null}
        state.waycamp={gear:[0,0,0,0],stock:[2,1],halfway:false}
        b.wear='nsj';b.art=['nsj']
        showPortLedger(false)
        Waycamp.enter()
    }""")
    page.click('[data-wc="rest2"]')
    assert js("state.health===58 && state.waycamp.stock[0]===1")
    js("""() => {
        const original=skyReport
        skyReport=(...args)=>({...original(...args),severity:'Green'})
        state.hour=daylightSchedule().rise/60
    }""")
    page.click('[data-wc="tab3"]')
    expect(page.locator("#campBook")).to_contain_text("93% hunting chance")


def check_shop(page):
    js = page.evaluate
    js("state.cash=5000;state.tickets.ferry=2;refresh()")
    page.click("#pagesButton")
    page.locator("#pageIndex").get_by_role("button", name="Keepsakes", exact=True).click()
    page.select_option('[aria-label="Browse keepsakes"]',label="Hunting & fishing")
    expect(page.locator('[data-keepsake="city:Eshkerys"]')).to_contain_text("Beast Whisper")
    assert not page.locator('[data-keepsake="city:Velgard"]').count()
    page.select_option('[aria-label="Browse keepsakes"]', "ouriana")
    first = page.locator('[data-keepsake="city:Urdavel"]')
    expect(first).to_contain_text("−20% ferry fares")
    first.locator("button").first.click()
    first.get_by_text("Cancel", exact=True).click()
    assert js("state.cash===5000 && !Keepsakes.current()")
    first.locator("button").first.click()
    first.get_by_text("Confirm & equip").click()
    assert js("state.cash===4800 && Keepsakes.current().name==='Flood Memory'")
    second = page.locator('[data-keepsake="ouriana"]')
    second.locator("button").first.click()
    second.get_by_text("Buy without equipping").click()
    assert js("state.cash===4400 && estateBook().art.length===2 && estateBook().spent===600")
    expect(page.locator(".charmActive")).to_contain_text("Flood Memory")
    page.set_viewport_size({"width":375,"height":820})
    page.select_option('[aria-label="Browse keepsakes"]','owned')
    second.locator("button").first.click()
    assert js("Keepsakes.current().name==='Everfruit' && journeyCosts(120).hunger===7.4")
    page.locator(".charmActive button").click()
    assert js("!Keepsakes.current() && journeyCosts(120).hunger===10")
    first.locator("button").first.click()
    assert js("el('estateBoard').scrollWidth<=el('estateBoard').clientWidth")
    # Complete the set in its other city, leaving the first piece equipped.
    js("state.location='Tavrash';refresh()")
    last = page.locator('[data-keepsake="city:Tavrash"]')
    expect(last).to_contain_text("Completes The Wellspring")
    last.locator("button").first.click()
    last.get_by_text("Buy without equipping").click()
    expect(page.locator(".charmActive")).to_contain_text("The Wellspring")
    js("state.location='Urdavel';flushLedger()")
    page.reload()
    page.click("#continueBtn")
    page.wait_for_function("mapLoaded && !document.body.dataset.surface")
    assert js("Keepsakes.current().complete && estateBook().wear==='city:Urdavel' && journeyCosts(120).thirst===0")
    page.set_viewport_size({"width":1100,"height":810})


def check_sailing(page):
    js = page.evaluate
    js("setTab('route')")
    page.click('[data-river-ferry="Serevash"]')
    expect(page.locator("#routeInfo .charmLine")).to_contain_text("saved on fares")
    cash, cost, water = js("[state.cash,quotePlan(playerPlan('Urdavel','Serevash','ferry')).cost,state.thirst]")
    page.click("#travelBtn")
    assert js("[state.cash,state.tickets.ferry,state.thirst]") == [cash-cost,1,water]
    js("""() => {
        const tr=state.travel
        if(tr.opportunity)tr.opportunity.resolved=true
        state.pendingTravelIncident=null
        tr.animMs=40000000
        tr.start=performance.now()-.4*tr.animMs
        currentPlayerPoint()
        estateMenu(2)
    }""")
    expect(page.locator(".charmActive button")).to_be_disabled()
    js("""() => {
        showPortLedger(false)
        state.health=50
        state.pendingTravelIncident={title:'Test crossing',mode:'ferry',route:'Urdavel → Serevash',
          chance:.25,body:'Test',options:[{label:'Press on',effect:{health:-8}}]}
        showTravelIncidentModal()
    }""")
    expect(page.locator("#incidentOptions")).to_contain_text("3 damage blocked")
    expect(page.locator("#incidentOptions")).to_contain_text("Health 50 → 45")
    # Isolate the choice from the random arrival encounter.
    js("window.completeArrival=()=>{}")
    page.click("#incidentOptions button")
    assert js("state.health===45")


def test_keepsakes():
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
            page.select_option("#appStart", "Urdavel")
            page.click("#appSubmit")
            page.click("[data-first-job]")
            page.wait_for_function("mapLoaded && !document.body.dataset.surface")
            check_catalog(page)
            check_shop(page)
            check_sailing(page)
            check_camp(page)
            assert not errors, errors
            browser.close()
        finally:
            server.shutdown()


if __name__ == "__main__":
    test_keepsakes()
