"""Regional stories, routes, clues and save compatibility. Run with Playwright and Chromium."""

import shutil
from contextlib import ExitStack
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from pathlib import Path
from playwright.sync_api import sync_playwright


def test_regional_stories():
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
        page.select_option('#appStart', 'Sarnvik')
        page.click('#appSubmit')
        page.click('#studioStoryInner [data-volume="snowline"]')
        # A hint and a discovery survive leaving the scene without counting as verdict evidence.
        page.click('#studioStoryInner [data-answer="1"]')
        assert js("document.querySelector('[data-clue] [role=status]').textContent.length>0")
        page.click('#studioStoryInner [data-answer="0"]')
        page.click('#studioStoryInner [data-witness] summary')
        page.wait_for_function("state.studio.books.snowline.heard?.[0]")
        page.click('#studioStoryInner .stoneTip summary')
        page.click('#studioStoryInner [data-study]')
        assert js("activeTab==='journal'&&state.studio.books.snowline.entries.length===0")
        js("document.querySelector('#caseJournal [data-read-volume]').click()")
        assert js("document.querySelector('#studioStoryInner [data-witness]').open")
        js("document.querySelector('[data-book-choice]').click()")
        js("document.querySelector('#studioStoryInner [data-back]').click()")
        js("setTab('journal');renderCaseJournal();save();flushLedger()")
        page.reload()
        page.click('#continueBtn')
        js("setTab('journal');renderCaseJournal()")
        assert js('state.studio.books.snowline.entries.length') == 1
        assert js('state.studio.books.snowline.examined[0]&&state.studio.books.snowline.solved.length===0')
        assert js("document.querySelectorAll('#caseJournal [data-volume]').length") == 7
        play = r"""
        ({id,start,ending})=>{
          const $=s=>document.querySelector(s)
          const ok=(x,l)=>{if(!x)throw Error(id+' '+l+' '+$('#studioStoryInner').innerText.slice(0,140))}
          const click=s=>{const b=$(s);ok(b&&!b.disabled,s);b.click();return b}
          const st=state.studio
          setTab('journal');renderCaseJournal()
          click('#caseJournal [data-volume="'+id+'"]')
          const f=st.books[id], beginning=f.entries.length
          const arrive=dest=>{
            ok($('#destSelect').value===dest&&storyPin===dest,'route '+state.location+' to '+dest+' '+$('#destSelect').value)
            ok(playerPlan(state.location,dest,$('#travelMode').value),'no route')
            // Skip the travel clock and use the regular arrival handler.
            state.location=dest
            window.presentArrivalChapter()
          }
          if(state.location!==start)arrive(start)
          const briefs=new Set()
          const titles=new Set(), interviews=new Set()
          let finalState, locked=0, investigations=beginning
          for(let i=beginning;i<20;i++){
            if(i>beginning){
              const dest=storyPin
              click('#studioStoryInner [data-read-volume]')
              if(dest!==state.location)arrive(dest)
            }
            ok(!$('#studioStoryModal').hidden,'arrival '+i)
            ok($('#studioStoryInner .studio-kicker')?.textContent.includes((i+1)+' / 20 · '+state.location),'number '+i)
            ok($('#studioStoryInner .stoneScene button'),'illustration '+i)
            ok($('#studioStoryInner .storyPortrait')?.dataset.identity,'speaker '+i)
            ok(!/undefined|NaN|\[\d+\?/.test($('#studioStoryInner').innerText),'unresolved '+i)
            if([0,6,12,19].includes(i)){
              ok($('#studioStoryInner [data-scene-art]').dataset.sceneArt===id+'-'+[0,6,12,19].indexOf(i),'sheet')
            }
            const brief=$('#studioStoryInner [data-brief]')
            ok(brief?.querySelector('strong')?.textContent.length>15,'visible objective '+i)
            ok(!briefs.has(brief.textContent),'stale recap '+i)
            briefs.add(brief.textContent)
            if(i===19)ok(document.querySelectorAll('#studioStoryInner [data-stakes]').length===3,'ending stakes')
            const witness=$('#studioStoryInner [data-witness]')
            ok(witness&&witness.querySelector('summary').innerText.includes('?'),'question '+i)
            witness.open=true
            interviews.add(witness.querySelector('p').textContent)
            ok(witness.querySelector('p').innerText.length>50,'testimony '+i)
            ok($('#studioStoryInner .stoneScene').querySelectorAll('p').length>=4,'scene '+i)
            const field=$('#studioStoryInner .stoneTip:not([data-recap])')
            ok(field?.querySelector('p')?.textContent.length>60,'field notes '+i)
            if(i){
              const recap=$('#studioStoryInner [data-recap]')
              ok(recap?.textContent.includes(f.entries.at(-1).label),'recap '+i)
            }
            ok(!/undefined|NaN|\[\d+\?/.test($('#studioStoryInner').textContent),'branch '+i)
            titles.add($('#studioStoryInner h2').textContent)
            const check=$('#studioStoryInner [data-clue]')
            if(i<19&&check){
              investigations++
              if(check.hasAttribute('data-inspect')){
                const lock=$('[data-book-choice]:disabled')
                if(lock){
                  locked++
                  lock.click()
                  ok(f.entries.length===i,'locked action')
                }
                ok($('[data-book-choice]:enabled'),'alternative '+i)
                const [a,b]=check.querySelectorAll('button')
                a.click()
                if(!b.disabled)b.click()
                ok(a.disabled&&b.disabled&&f.examined[i]&&f.solved.length===0,'local evidence '+i)
                ok(!$('[data-book-choice]:disabled'),'discovery opens choice '+i)
                ok(check.querySelector('[role=status]').textContent.length>30,'finding '+i)
              }
            }
            if(i===19&&ending===2){
              finalState=JSON.stringify(state)
              ok($('[data-book-choice="2"]').disabled,'missing lock')
              for(const box of document.querySelectorAll('#studioStoryInner [data-clue]')){
                const [a,b]=box.querySelectorAll('button')
                a.click()
                if(!b.disabled)b.click()
                ok(a.disabled&&box.querySelector('[role=status]').textContent,'deduction')
              }
              ok(f.solved.length===3,'all clues')
            }
            const btn=click('[data-book-choice="'+(i===19?ending:(i+ending)%2)+'"]')
            const cash=state.cash
            btn.click()
            ok(f.entries.length===i+1&&cash===state.cash,'settlement '+i)
          }
          ok(investigations===14&&locked>=6,'scene investigations')
          ok(Object.keys(f.examined).length===11,'discoveries')
          ok(document.querySelectorAll('#studioStoryInner .stoneScene p').length>=4,'epilogue')
          ok(interviews.size===20-beginning,'unique interviews')
          ok(titles.size===20-beginning&&f.ending&&f.entries.length===20,'completion')
          click('#studioStoryInner [data-back]')
          setTab('journal');renderCaseJournal()
          ok(document.querySelectorAll('#caseJournal [data-chapter]').length===20,'file')
          ok(document.querySelectorAll('#caseJournal [data-interview]').length===20,'archive interviews')
          ok(document.querySelectorAll('#caseJournal [data-finding]').length===14,'archive findings')
          ok(inkCases().list.every(([,text])=>text.includes('data-interview')&&!/undefined|NaN|\[\d+\?/.test(text)),'archived testimony')
          ok(inkCases().list.length===20&&!storyPin,'evidence')
          const cash=state.cash
          click('#caseJournal [data-read-volume]')
          click('#studioStoryInner [data-back]')
          ok(cash===state.cash,'duplicate payout')
          const checkLoad=()=>{
            const job=regionalLoad(start)
            ok(job&&offers.filter(c=>c.specialRun===job.key).length===1,'follow-up')
            ok(good(job.goods)&&cityCommission(job.dest),'freight route')
            return job.cargo
          }
          const cargo=new Set([checkLoad()]),done=JSON.stringify(state)
          for(const choice of [0,1]){
            Object.assign(state,JSON.parse(finalState))
            offers=state.tenderBoard.posted
            setTab('journal');renderCaseJournal()
            click('#caseJournal [data-read-volume]')
            ok($('[data-book-choice="2"]').disabled,'final clue gate')
            click('[data-book-choice="'+choice+'"]')
            ok(state.studio.books[id].ending,'alternate conclusion')
            cargo.add(checkLoad())
            click('#studioStoryInner [data-back]')
          }
          ok(cargo.size===3,'distinct endings')
          Object.assign(state,JSON.parse(done))
          offers=state.tenderBoard.posted
          return f.ending
        }
        """
        stories = dict(snowline='Sarnvik', beacons='Ostrasker', oakyears='Lethavara',
                       wellrights='Tavrash', reedcall='Selkavun')
        for key, town in stories.items():
            print(key, js(play, dict(id=key, start=town, ending=2)), flush=True)
        js('save();flushLedger()')
        page.reload()
        page.click('#continueBtn')
        assert js("Object.values(state.studio.books).every(b=>b.entries.length===20&&b.ending)")
        assert js("Object.keys(state.studio.books).length") == 5
        # A merchant following the retired story keeps progress and cargo.
        js('''() => {
            const st=state.studio
            st.campaign='cities-that-never-were'
            st.chapters={0:{choice:1}}
            st.pursuit='ferry'
            const load=cityCommission('Veyrath')
            state.contracts.push({...load,good:'paper',cityOrder:false,caseLeg:1,accepted:true,done:false,id:'old-load'})
            renderCaseJournal()
            renderChronicleGuide()
        }''')
        assert js("state.studio.pursuit") == 'diamonds'
        assert js("state.contracts.at(-1).id==='old-load'&&state.contracts.at(-1).caseLeg==null")
        assert js("state.contracts.at(-1).dest==='Veyrath'&&state.contracts.at(-1).good==='paper'")
        assert js("state.studio.books.reedcall.entries.length") == 20
        assert not errors, errors


if __name__ == '__main__':
    test_regional_stories()
