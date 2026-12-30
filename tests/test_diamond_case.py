"""Robbery routes, deductions, consequences and save compatibility. Run with Playwright and Chromium."""

import shutil
from contextlib import ExitStack
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from pathlib import Path
from playwright.sync_api import sync_playwright


PLAY_CHAPTER = r"""
({branch,ending,step,openingCash})=>{
 const $=s=>document.querySelector(s),ok=(x,label)=>{if(!x)throw Error(label+' '+$('#studioStoryInner')?.innerText.slice(0,280))};
 const click=s=>{const b=$(s);ok(b&&!b.disabled,'missing or disabled '+s);b.click()};
 const st=state.studio,f=st.diamonds;
 const order=[0,10,1,2,11,3,12,13,4,5,14,6,15,16,17,18,7,8,19,9];
 const stops=['Neshavur','Neshavur',...branch?['Isethmar','Temrakh']:['Temrakh','Isethmar'],
  'Kesravan','Kesravan','Theskarra',...Array(4).fill('Meruvet'),'Neshavur','Neshavur','Urdavel','Aulvess',...Array(5).fill('Veyrath')];
 const faces=['Nell Vey','Nell Vey',...branch?['Tal Sen','Liora']:['Liora','Tal Sen'],'Ilen','Daro','Tavi','Enna',
  'Enna','Enna','Renn','Ressa','Ressa','Ossan','Mera','Senn','Oren Vek','Nell Vey','Sila Ren','Sila Ren'];
 const inspection={1:branch?0:1,2:branch?1:0,4:1,5:1,10:0,11:1,12:1,13:0,14:1,15:0,16:1,17:0,18:1,19:0};
 const i=step,id=order[i];
 if(i===15&&ending===3)outlawRecord().wanted=1;
 if(i&&!$('#studioStoryModal').hidden&&$('#studioStoryInner [data-hunt]')){
  click('#studioStoryInner [data-hunt]');
  if(stops[i]!==stops[i-1]){
   ok($('#destSelect').value===stops[i]&&window.storyPin===stops[i],'route '+i+' '+$('#destSelect').value+' pin '+window.storyPin);
   if(id===16)ok($('#travelMode').value==='line-'+ROUTES.indexOf(upperUravel),'river ferry');
   // Simulate docking after route selection, keeping normal arrival and story UI.
   state.location=stops[i];window.presentArrivalChapter();
  }
 }
 if($('#studioStoryModal').hidden){setTab('journal');renderCaseJournal();click('#caseJournal [data-hunt]')}
 ok(!$('#studioStoryModal').hidden&&state.location===stops[i],'arrival '+i);
 const art=['stoneCourt-0','stoneRoad-0',...(branch?['stoneClues-2','stoneClues-1']:['stoneClues-0','stoneClues-3']),
  'stoneRoad-1','stoneTrail-0','stoneRoad-2','stoneRoad-3','stoneTrail-1','stoneTrail-2',
  'stoneRiver-0','stoneTrail-3','stoneRiver-1','stoneRiver-2','stoneRiver-3','stoneQuay-'+(ending===3?1:0),
  'stoneCourt-1','stoneCourt-2','stoneQuay-'+(ending>=2?3:2),'stoneCourt-3'];
 ok($('#studioStoryInner .studio-kicker').textContent.includes((i+1)+' / 20'),'chapter numbering');
 ok($('#studioStoryInner .stoneTip [data-study]'),'field notes');
 const sceneText=$('#studioStoryInner .stoneScene').textContent;
 const decisionText=$('#studioStoryInner [data-decisions]').textContent;
 ok(!/undefined|\bnull\b|NaN/.test(sceneText+decisionText),'incomplete chapter '+i);
 if(id===0)ok(sceneText.includes('twelve')&&sceneText.includes('bank'),'opening stakes');
 if(id===7)ok(decisionText.includes(ending===2?'Kick the shutters':'Shoot the latch'),'shutter choice');
 if(id===9)ok(decisionText.includes('bribe')&&decisionText.includes('gunfight'),'clear endings');
 const plate=$('#studioStoryInner .stoneScene [data-scene-art]');
 ok(plate?.dataset.sceneArt===art[i]&&plate.ariaLabel.includes(stops[i]),'scene location '+i);
 ok(plate.querySelector('.ssPicture').style.backgroundImage.includes('blob:'),'image source '+i);
 ok($('#studioStoryInner .storyPortrait')?.dataset.identity===faces[i],'witness '+i);
 if(ending===1&&[12,15,17,18].includes(id)){
  $('#studioStoryInner .stoneTip').open=true;
  click('#studioStoryInner [data-study]');
  if(id===12){
   ok(activeTab==='market'&&marketSearch===good('wool').name,'wool market');
   state.cargo.wool=1;
  }
  if(id===15)ok(activeTab==='cup'&&$('#tab-cup .cupHead').innerText.includes('Transport'),'transport voucher');
  if(id===17)ok(activeTab==='orath','moving court');
  if(id===18){ok(Shipyard.open(),'shipyard');$('#shipyard').close()}
  setTab('journal');renderCaseJournal();click('#caseJournal [data-hunt]');
 }
 $('#studioStoryInner [data-witness]').open=true;
 if(id in inspection&&ending!==2){
  if(!f.examined[id]?.solved){
   click('[data-examine="'+(1-inspection[id])+'"]');
   ok($('[data-diamond-choice="0"]').disabled&&$('.stoneTest [role=status]').textContent,'wrong answer');
   click('[data-examine="'+inspection[id]+'"]');
  }
  ok(!$('[data-diamond-choice="0"]').disabled,'unlocked');
 }
 if(id===9)ok($('[data-diamond-choice="0"]').disabled===(ending===2),'evidence threshold');
 if(id===13&&ending===0){
  ok($('[data-diamond-choice="2"]').disabled,'no wool');
 }
 const choice=id===13&&ending===1?2:i===0?branch:id===9?ending:ending===2?1:ending===3&&[3,7,8].includes(id)?1:0;
 const tickets={...state.tickets};
 const b=$('[data-diamond-choice="'+choice+'"]');
 click('[data-diamond-choice="'+choice+'"]');
 if(id===10&&choice===1)ok(state.tickets.railroad===tickets.railroad+1,'ticket');
 if(id===14&&!choice)ok(state.tickets.ferry===tickets.ferry+1,'ferry ticket');
 if(id===13&&ending===1)ok(!state.cargo.wool,'donated wool');
 if(i===2||i===5||i===11||i===17){
  renderCaseJournal();
  const recap=$('#caseJournal .stoneTip').textContent;
  if(i===2)ok(recap.includes(stops[2])&&!recap.includes('Ressa'),'first lead recap');
  if(i===5)ok(recap.includes(choice===0?'let Daro go':'turned Daro in'),'confession recap');
  if(i===11)ok(recap.includes('Ressa')&&!recap.includes('thirteenth stone'),'family recap');
  if(i===17)ok(recap.includes(choice===0?'send the extra guest back':'under glass'),'stone recap');
 }
 const balance=state.cash;
 b.click();
 ok(f.entries.length===i+1&&state.cash===balance,'one settlement');
 ok(f.entries.reduce((v,e)=>v+e.stones,0)===(i<2?0:i<9?4:i<16?8:12),'stone count');
 if(id===9){
  ok(f.ending.title===['The empty chair','Supper for twelve','Paid in full','High sun'][ending],'verdict');
  ok(outlawRecord().wanted===[0,0,1,4][ending],'wanted');
  ok(state.cash===openingCash+f.entries.reduce((v,e)=>v+e.cash,0),'payout');
  click('#studioStoryInner [data-back]');
  setTab('journal');renderCaseJournal();
  ok($('#caseJournal').querySelectorAll('[data-chapter]').length===20,'file');
  const files=inkCases();
  const scratch=document.createElement('div');
  for(const [j,key] of art.entries()){
   const saved=$('#caseJournal [data-chapter="'+j+'"] [data-scene-art]');
   ok(saved?.dataset.sceneArt===key&&saved.ariaLabel.includes(stops[j]),'journal art '+j);
   scratch.innerHTML=files.art(j);
   ok(scratch.firstElementChild.outerHTML===saved.outerHTML,'evidence art '+j);
  }
  click('#caseJournal [data-hunt]');click('#studioStoryInner [data-back]');
  ok(state.cash===balance,'replay payout');
  ok(inkCases().list.length===20&&inkCases().list.every(e=>e[1].includes('storyPortrait')),'evidence');
 }
 return [i,window.storyPin,state.cash,st.diamonds.ending?.title];
}
"""


def test_diamond_case():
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
        page.select_option('#appStart', 'Neshavur')
        page.click('#appSubmit')
        page.click('[data-robbery]')
        opening_cash = js("state.cash")
        js("window.initialLedger=JSON.stringify(state)")
        js("window.playChapter="+PLAY_CHAPTER+";void 0")
        for ending in range(4):
            if ending:
                js("""() => {
                    Object.assign(state,JSON.parse(initialLedger))
                    state.morality={score:0}
                    state.outlaw={enabled:false,wanted:0,offenses:0}
                    setTab('journal')
                    renderCaseJournal()
                    document.querySelector('#caseJournal [data-hunt]').click()
                }""")
            js("args=>{for(let step=0;step<20;step++)playChapter({...args,step})}",
               dict(ending=ending, branch=ending % 2, openingCash=opening_cash))
        js("House.show('Evidence')")
        assert js("document.querySelectorAll('#cards .storyPortrait').length") == 20
        assert js("""async () => {
            const pictures = [...document.querySelectorAll('#cards [data-scene-art] .ssPicture')]
            const urls = new Set(pictures.map(p => p.style.backgroundImage.slice(5, -2)))
            if (pictures.length !== 20 || urls.size !== 6) return false
            for (const url of urls) {
                const img = new Image()
                img.src = url
                await img.decode()
                if (img.naturalWidth < 1200 || img.naturalHeight < 1200) return false
            }
            return true
        }""")
        js("flushLedger()")
        page.reload()
        page.click('#continueBtn')
        js("setTab('journal');renderCaseJournal()")
        assert js("""document.querySelector('#caseJournal [data-chapter="2"] [data-scene-art]').dataset.sceneArt""") == 'stoneClues-2'
        assert js('state.studio.diamonds.ending.title') == 'High sun'
        assert js('state.cash') == opening_cash + 144

        # Both files stay intact when moving between stories.
        js("""() => {
            state.leagueTutorialCount=6
            state.studio.settings.prompts=false
            state.location='Sarnvik'
            renderCaseJournal()
            document.querySelector('#caseJournal [data-volume="snowline"]').click()
            document.querySelector('[data-book-choice]').click()
            document.querySelector('#studioStoryInner [data-back]').click()
            renderCaseJournal()
            document.querySelector('#caseJournal [data-volume="diamonds"]').click()
            document.querySelector('#studioStoryInner [data-back]').click()
        }""")
        assert js("state.studio.books.snowline.entries[0].choice") == 0
        assert js("state.studio.diamonds.entries.length") == 20
        assert js("inkCases().end.includes('Vek')")
        # A closed ten-chapter case has a playable gap before each old milestone.
        js('''() => {
            const f=state.studio.diamonds
            f.entries=f.entries.filter(e=>e.id<10)
            f.entries.forEach(e=>delete e.id)
            delete f.order
            f.examined={}
            renderCaseJournal()
        }''')
        assert js('inkCases().list.length') == 10
        assert js('state.studio.diamonds.ending.title') == 'High sun'
        js('''() => {
            const f=state.studio.diamonds
            const $=s=>document.querySelector(s)
            const balances=()=>JSON.stringify([state.location,state.cash,state.rep,state.tickets,state.cargo,
                state.morality,state.outlaw,f.ending,f.entries.filter(e=>e.id<10)])
            const before=balances()
            const chapters=[2,5,7,8,11,13,14,15,16,19]
            const keys=[0,1,1,0,1,0,1,0,1,0]
            const click=s=>{
                const b=$(s)
                if(!b||b.disabled)throw Error('Missing action '+s)
                b.click()
            }
            for(const [j,n] of chapters.entries()){
                click((j?'#studioStoryInner':'#caseJournal')+' [data-recover]')
                if(!$('#studioStoryInner .studio-kicker').textContent.includes(n+' / 20'))throw Error('Chapter '+n)
                click('[data-examine="'+keys[j]+'"]')
                click('[data-diamond-choice="'+(j===0?1:j===3?2:0)+'"]')
                if(f.entries.length!==11+j||balances()!==before)throw Error('Settlement changed at '+n)
            }
            if($('#studioStoryInner [data-recover]')||$('#caseJournal [data-recover]'))throw Error('Repeating chapters')
            click('#studioStoryInner [data-hunt]')
            click('#studioStoryInner [data-back]')
            if(balances()!==before)throw Error('Incorrect payout')
        }''')
        assert js('state.studio.diamonds.entries.map(e=>e.id)') == js('state.studio.diamonds.order')
        assert js('inkCases().list.length') == 20

        # The first expansion already assigned IDs and skipped two chapters
        # on this route. Fill them without losing the next live lead.
        js('''() => {
            const f=state.studio.diamonds
            delete f.ending
            f.entries=f.entries.filter(e=>e.id<4)
            f.order=[0,1,2,3,12,13,4,5,14,6,15,16,17,18,7,8,19,9]
            f.examined={}
            state.location='Theskarra'
            setTab('journal')
            renderCaseJournal()
            document.querySelector('#caseJournal [data-recover]').click()
            document.querySelector('[data-diamond-choice="1"]').click()
            document.querySelector('#studioStoryInner [data-back]').click()
            renderCaseJournal()
            document.querySelector('#caseJournal [data-recover]').click()
            document.querySelector('[data-diamond-choice="1"]').click()
            document.querySelector('#studioStoryInner [data-hunt]').click()
        }''')
        assert js('state.studio.diamonds.order.slice(0,6)') == [0,10,1,2,11,3]
        assert js('document.querySelector("#studioStoryInner h2").innerText') == 'A cup in the ditch'
        assert js('state.cash') == opening_cash + 144
        assert not errors, errors


if __name__ == '__main__':
    test_diamond_case()
