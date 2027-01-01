"""Main campaign, travel, save continuity, clues and all three freight outcomes. Run with Playwright and Chromium."""

import shutil
from contextlib import ExitStack
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from pathlib import Path
from playwright.sync_api import sync_playwright


def test_main_story():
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
        assert page.locator('#studioStoryInner [data-volume="snowline"]').count() == 1
        page.click('#studioStoryInner [data-volume="tide"]')
        assert '1 / 40 · Sarnvik' in page.locator('#studioStoryInner .studio-kicker').text_content()
        assert page.locator('#studioStoryInner h2').inner_text() == 'Her Good Boots'
        assert 'At nine that morning' in page.locator('#studioStoryInner .stoneScene').inner_text()
        assert 'I’m a pilot' in page.locator('#studioStoryInner .stoneScene').inner_text()
        assert page.locator('#studioStoryInner [data-book-choice]').count() == 4
        assert page.locator('#studioStoryInner .stoneScene [data-scene-art]').get_attribute('data-scene-art') == 'tide-0'
        page.click('#studioStoryInner [data-answer="0"]')
        js("""() => {
            const box=document.querySelector('#studioStoryInner [data-clue]')
            if(!box.querySelector('button').disabled)box.querySelector('[data-answer="1"]').click()
        }""")
        page.click('#studioStoryInner [data-book-choice="1"]')
        next_scene = page.locator('#studioStoryInner [data-brief]').text_content()
        page.click('#studioStoryInner [data-back]')
        js("""() => {
            setTab('journal');renderCaseJournal()
        }""")
        assert 'Isethmar' in page.locator('#caseJournal [data-story-destination]').inner_text()
        assert next_scene in page.locator('#caseJournal [data-brief]').text_content()
        js("""() => {
            document.querySelector('#caseJournal [data-volume="snowline"]').click()
            document.querySelector('#studioStoryInner [data-back]').click()
            save();flushLedger()
        }""")
        page.reload()
        page.click('#continueBtn')
        js("setTab('journal');renderCaseJournal()")
        assert js("state.studio.pursuit==='snowline'&&state.studio.books.tide.entries[0].where==='Sarnvik'")
        assert js("state.studio.books.tide.examined[0]&&state.studio.books.tide.solved.length===0")
        assert js("state.studio.books.tide.entries[0].door==='neighbors'")
        play = r"""
        ({id,start,ending,nextScene})=>{
          const $=s=>document.querySelector(s)
          const ok=(x,l)=>{if(!x)throw Error(id+' '+l+' '+$('#studioStoryInner').innerText.slice(0,140))}
          const click=s=>{const b=$(s);ok(b&&!b.disabled,s);b.click();return b}
          const st=state.studio
          setTab('journal');renderCaseJournal()
          click('#caseJournal [data-main-story]')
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
          const pictures=['tide-0']
          const checkEnding=choice=>{
            const art=$('#studioStoryInner .stoneScene [data-scene-art]')
            ok(art?.dataset.sceneArt==='crossings-'+choice,'ending image '+choice)
            ok(art.getAttribute('aria-label').endsWith(state.studio.books[id].ending),'ending caption '+choice)
          }
          let finalState, locked=0, investigations=beginning
          for(let i=beginning;i<40;i++){
            if(i>beginning){
              const dest=storyPin
              click('#studioStoryInner [data-read-volume]')
              if(dest!==state.location)arrive(dest)
            }
            ok(!$('#studioStoryModal').hidden,'arrival '+i)
            ok($('#studioStoryInner .studio-kicker')?.textContent.includes((i+1)+' / 40 · '+state.location),'number '+i)
            ok($('#studioStoryInner .stoneScene button'),'illustration '+i)
            ok($('#studioStoryInner .storyPortrait')?.dataset.identity,'speaker '+i)
            ok(!/undefined|NaN|\[\d+\?/.test($('#studioStoryInner').innerText),'unresolved '+i)
            ok($('#studioStoryInner .studio-kicker').textContent.includes('Act '+(1+Math.floor(i/8))+' ·'),'act '+i)
            const plate=$('#studioStoryInner .stoneScene [data-scene-art]')
            ok(plate && !pictures.includes(plate.dataset.sceneArt),'unique chapter image '+i)
            pictures.push(plate.dataset.sceneArt)
            plate.click()
            const zoom=$('#ssViewer')
            ok(zoom.open&&$('#ssCaption').textContent.includes($('#studioStoryInner h2').textContent),'zoom title '+i)
            ok(zoom.querySelector('.ssPicture').style.cssText===plate.firstElementChild.style.cssText,'zoom crop '+i)
            zoom.close()
            if(i===1)ok($('#studioStoryInner .stoneScene').textContent.includes('shouting match'),'saved reply')
            if(i===39)ok($('#studioStoryInner .stoneScene').textContent.includes('neighbors have come'),'testimony')
            const brief=$('#studioStoryInner [data-brief]')
            ok(brief?.querySelector('strong')?.textContent.length>15,'visible objective '+i)
            ok(brief.textContent===nextScene,'same objective after travel or reload '+i)
            ok(!brief.querySelector('[data-story-destination]'),'already at destination '+i)
            ok(!briefs.has(brief.textContent),'stale recap '+i)
            briefs.add(brief.textContent)
            if(i===39)ok(document.querySelectorAll('#studioStoryInner [data-stakes]').length===3,'ending stakes')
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
            if(i<39&&check){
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
            if(i===39&&ending===2){
              finalState=JSON.stringify(state)
              ok($('[data-book-choice="2"]').disabled,'missing lock')
              for(const box of document.querySelectorAll('#studioStoryInner [data-clue]')){
                const [a,b]=box.querySelectorAll('button')
                a.click()
                if(!b.disabled)b.click()
                ok($('[data-book-choice="2"]').disabled===(f.solved.length<4),'four keys')
                ok(a.disabled&&box.querySelector('[role=status]').textContent,'deduction')
              }
              ok(f.solved.length===5,'all clues')
            }
            const btn=click('[data-book-choice="'+(i===39?ending:(i+ending)%2)+'"]')
            const cash=state.cash
            btn.click()
            ok(f.entries.length===i+1&&cash===state.cash,'settlement '+i)
            if(i<39)nextScene=$('#studioStoryInner [data-brief]').textContent
          }
          ok(investigations===27&&locked>=6,'scene investigations')
          ok(Object.keys(f.examined).length===22,'discoveries')
          ok(document.querySelectorAll('#studioStoryInner .stoneScene p').length>=4,'epilogue')
          checkEnding(ending)
          ok(interviews.size===40-beginning,'unique interviews')
          ok(titles.size===40-beginning&&f.ending&&f.entries.length===40,'completion')
          click('#studioStoryInner [data-back]')
          setTab('journal');renderCaseJournal()
          ok(document.querySelectorAll('#caseJournal [data-chapter]').length===40,'file')
          ok(document.querySelectorAll('#caseJournal [data-context]').length===39,'archived chapter introductions')
          ok(document.querySelectorAll('#caseJournal [data-interview]').length===40,'archive interviews')
          ok(document.querySelectorAll('#caseJournal [data-finding]').length===27,'archive findings')
          ok(inkCases().list.every(([,text])=>text.includes('data-interview')&&!/undefined|NaN|\[\d+\?/.test(text)),'archived testimony')
          ok(inkCases().list.length===40&&!storyPin,'evidence')
          const archive=inkCases()
          pictures.forEach((key,i)=>{
            const picture=$('#caseJournal [data-chapter="'+i+'"] [data-scene-art]')
            ok(picture?.dataset.sceneArt===key,'journal image '+i)
            ok(archive.art(i).includes('data-scene-art="'+key+'"'),'case image '+i)
          })
          ok(pictures[17]==='saltRoad-2'&&pictures[18]==='seaRoad-2','Sella and Neri')
          ok(pictures[37]==='lastTow-7'&&pictures[39]==='lastTow-8','shoe and inquiry')
          // Earlier saves have an opening choice but no encounter with Corin.
          const originalDoor=f.entries[0].door
          for(const [door,beach,hearing] of [
            ['sugar','smell the sugar','grains of sugar'],
            ['neighbors','shouting match','neighbors have come'],
            ['courtyard','drawers caught','laundry yard'],
            ['receipt','memorized the number','clerk fetch the file'],
            [null,'spot where he found Boots','letter you brought out']
          ]){
            if(door)f.entries[0].door=door
            else delete f.entries[0].door
            const records=inkCases().list
            ok(records[1][1].includes(beach)&&records[39][1].includes(hearing),'archived reply '+door)
          }
          f.entries[0].door=originalDoor
          const cash=state.cash
          click('#caseJournal [data-read-volume]')
          checkEnding(ending)
          click('#studioStoryInner [data-back]')
          ok(cash===state.cash,'duplicate payout')
          const checkLoad=()=>{
            const job=regionalLoad('Veyrath')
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
            checkEnding(choice)
            cargo.add(checkLoad())
            click('#studioStoryInner [data-back]')
          }
          ok(cargo.size===3,'distinct endings')
          Object.assign(state,JSON.parse(done))
          offers=state.tenderBoard.posted
          return f.ending
        }
        """
        print(js(play, dict(id='tide', start='Isethmar', ending=2, nextScene=next_scene)), flush=True)
        js('save();flushLedger()')
        page.reload()
        page.click('#continueBtn')
        assert js("state.studio.books.tide.entries.length===40&&state.studio.books.tide.solved.length===5")
        assert js("state.studio.books.tide.ending&&state.studio.books.snowline.entries.length===0")
        js("setTab('journal');renderCaseJournal()")
        assert js("""async () => {
          const photos=[...document.querySelectorAll('#caseJournal [data-chapter] .ssPicture')]
          const sources=new Set(photos.map(p=>p.style.backgroundImage.slice(5,-2)))
          const loaded=await Promise.all([...sources].map(async src=>{
            const image=new Image()
            image.src=src
            await image.decode()
            return image.naturalWidth>=300 && image.naturalHeight>=300
          }))
          return photos.length===40 && loaded.every(Boolean)
        }""")
        page.click('#caseJournal [data-read-volume]')
        assert page.locator('#studioStoryInner [data-scene-art="crossings-2"]').count() == 1
        assert not errors, errors


if __name__ == '__main__':
    test_main_story()
