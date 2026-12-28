"""Exercise moral choices, rates, encounter rewards and independent patrol reports."""

import shutil
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright


def check_choices(page):
    js = page.evaluate
    js("delete state.morality;outlawRecord().wanted=3")
    assert js("Morality.score()===0 && Morality.tier()===0")
    js("outlawRecord().wanted=0;refresh()")
    page.click("#pagesButton")
    page.locator("#pageIndex").get_by_role("button", name="Morality", exact=True).click()
    expect(page.locator("#conductBoard")).to_contain_text("The last dry berth")
    before = js("state.fatigue")
    js("""() => {
        const b=document.querySelector('[data-deed="0"]')
        b.click();b.click()
    }""")
    assert js("[state.fatigue,Morality.score(),outlawRecord().wanted]") == [before+6,8,0]
    page.reload()
    page.click("#continueBtn")
    page.wait_for_function("mapLoaded && !document.body.dataset.surface")
    js("setTab('morality')")
    assert js("Morality.score()===8 && state.morality.history.length===1")
    assert not page.locator("[data-deed]").count()
    cash = js("state.day++;refresh();state.cash")
    page.click('[data-deed="1"]')
    assert js("[state.cash,Morality.score(),outlawRecord().wanted]") == [cash+12,0,0]
    assert js("state.morality.history.length===2")
    js("state.day++;state.fatigue=94;refresh()")
    expect(page.locator('[data-deed="0"]')).to_be_disabled()
    js("state.fatigue=0;recordFactionChoice('temple',2,'aid')")
    assert js("Morality.score()===8 && outlawRecord().wanted===0")


def check_terms(page):
    page.evaluate("""() => {
        const check=(ok,msg)=>{if(!ok)throw Error(msg)}
        const M=Morality, b=state.morality,rec=outlawRecord()
        const path=playerPlan('Urdavel','Serevash','ferry')
        const job=()=>jobList('city',state.location,deliveryDate(),rec)[1]
        b.score=0
        const standard=quotePlan(path).cost,base=job()
        for(const [n,level] of [[0,0],[14,0],[15,1],[39,1],[40,2],[69,2],[70,3],[100,3]]){
            for(const sign of [-1,1]){
                const t=sign*level
                b.score=sign*n
                check(M.tier()===t,'threshold '+b.score)
                check(quotePlan(path,false).cost===standard,'ship stores')
                check(quotePlan(path).cost===standard-sign*Math.round(standard*level*5/100),'fare')
                check(M.award(100)===100+12*t,'escort')
                check(job().cash===Math.round(base.cash*(100-10*t)/100),'criminal pay')
                check(job().odds===base.odds-4*t,'odds')
            }
        }
        M.record(8,'Help')
        check(M.score()===100,'upper limit')
        for(let i=0;i<15;i++)M.record(-16,'Raid')
        check(M.score()===-100&&b.history.length===12&&rec.wanted===0,'lower limit and history')
        b.score=-40
        Object.assign(estateBook(),{wear:'city:Urdavel',art:['city:Urdavel']})
        const q=quotePlan(path)
        check(q.saved>0 && q.favor===-Math.round((standard-q.saved)/10),'combined discounts')
        state.cash=5000;state.tickets.ferry=2;refresh();setTab('route')
    }""")
    page.click('[data-river-ferry="Serevash"]')
    expect(page.locator("#routeInfo .conductFare")).to_contain_text("surcharge")
    price = page.evaluate("quotePlan(playerPlan('Urdavel','Serevash','ferry')).cost")
    page.click("#travelBtn")
    assert page.evaluate("[state.cash,state.tickets.ferry]") == [5000-price,1]
    page.evaluate("setTab('morality')")
    expect(page.locator("#conductBoard")).to_contain_text("free in town")
    assert not page.locator("[data-deed]").count()


def check_encounters(page):
    page.evaluate("""() => {
        const check=(ok,msg)=>{if(!ok)throw Error(msg)}
        const M=Morality,rec=outlawRecord(),tr=state.travel
        state.morality.score=0
        const from='Ostrasker',to='Merethra'
        Object.assign(tr,Offshore.plan(from,to),{from,to})
        state.vessel={type:0,hull:90,runs:0,escorts:0,raids:0,port:from}
        while(randKey('lookout|'+from+'|'+to+'|'+(rec.offenses+1))<Offshore.chance/100)rec.offenses++
        const raid=tr.opportunity=Shipyard.begin(tr,2)
        check(raid.open&&!raid.reported&&rec.wanted===0&&M.score()===-16,'unreported piracy')
        const win=(api,e,amount)=>{
            const cash=state.cash
            tr.opportunity=e;e.resolve=1;api.fight(e)
            const btn=el('incidentOptions').querySelector('button')
            btn.click();btn.click()
            check(e.end&&state.cash===cash+amount,'locked reward')
        }
        win(Shipyard,raid,23+Math.min(31,Math.floor(tr.km/18)))
        check(M.score()===-16 && rec.wanted===0,'no second penalty')
        const sea=Shipyard.begin(tr,1)
        win(Shipyard,sea,M.award(28+Math.min(31,Math.floor(tr.km/18))))
        check(M.score()===-6,'escort')
        Object.assign(tr,playerPlan('Karzefan','Sahraket','highway'),
            {from:'Karzefan',to:'Sahraket',mode:'highway'})
        const land=LandWatch.begin(tr,{n:0,raid:false})
        win(LandWatch,land,land.pay)
        check(M.score()===4,'caravan')
        const road=LandWatch.begin(tr,{n:0,raid:true})
        win(LandWatch,road,road.pay)
        check(M.score()===-12&&rec.wanted===1,'reported road raid')
    }""")


def test_morality():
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
            check_choices(page)
            check_terms(page)
            check_encounters(page)
            assert not errors, errors
            browser.close()
        finally:
            server.shutdown()


if __name__ == "__main__":
    test_morality()
