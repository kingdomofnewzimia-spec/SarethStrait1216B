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
 const stops=['Neshavur',...branch?['Isethmar','Temrakh']:['Temrakh','Isethmar'],'Kesravan','Meruvet','Meruvet','Neshavur','Veyrath','Veyrath','Veyrath'];
 const faces=['Nell Vey',...branch?['Tal Sen','Liora']:['Liora','Tal Sen'],'Daro','Enna','Enna','Ressa','Oren Vek','Nell Vey','Sila Ren'];
 const inspection={1:branch?0:1,2:branch?1:0,4:1,5:1};
 const i=step;
 if(i&&!$('#studioStoryModal').hidden&&$('#studioStoryInner [data-hunt]')){
  click('#studioStoryInner [data-hunt]');
  if(stops[i]!==stops[i-1]){
   ok($('#destSelect').value===stops[i]&&window.storyPin===stops[i],'route '+i+' '+$('#destSelect').value+' pin '+window.storyPin);
   // Simulate docking after route selection, keeping normal arrival and story UI.
   state.location=stops[i];window.presentArrivalChapter();
  }
 }
 if($('#studioStoryModal').hidden){setTab('journal');renderCaseJournal();click('#caseJournal [data-hunt]')}
 ok(!$('#studioStoryModal').hidden&&state.location===stops[i],'arrival '+i);
 const art=['stoneCourt-0',...(branch?['stoneClues-2','stoneClues-1']:['stoneClues-0','stoneClues-3']),
  'stoneTrail-0','stoneTrail-1','stoneTrail-2','stoneTrail-3','stoneCourt-1','stoneCourt-2','stoneCourt-3'];
 const plate=$('#studioStoryInner .stoneScene [data-scene-art]');
 ok(plate?.dataset.sceneArt===art[i]&&plate.ariaLabel.includes(stops[i]),'scene location '+i);
 ok(plate.querySelector('.ssPicture').style.backgroundImage.includes('blob:'),'image source '+i);
 ok($('#studioStoryInner .storyPortrait')?.dataset.identity===faces[i],'witness '+i);
 $('#studioStoryInner [data-witness]').open=true;
 if(i in inspection&&ending!==2){
  if(!f.examined[i]?.solved){
   click('[data-examine="'+(1-inspection[i])+'"]');
   ok($('[data-diamond-choice="0"]').disabled&&$('.stoneTest [role=status]').textContent,'wrong answer');
   click('[data-examine="'+inspection[i]+'"]');
  }
  ok(!$('[data-diamond-choice="0"]').disabled,'unlocked');
 }
 if(i===9)ok($('[data-diamond-choice="0"]').disabled===(ending===2),'evidence threshold');
 const choice=i===0?branch:i===9?ending:ending===2?1:ending===3&&[3,7,8].includes(i)?1:0;
 const b=$('[data-diamond-choice="'+choice+'"]');
 click('[data-diamond-choice="'+choice+'"]');
 const balance=state.cash;
 b.click();
 ok(f.entries.length===i+1&&state.cash===balance,'one settlement');
 ok(f.entries.reduce((v,e)=>v+e.stones,0)===(i<1?0:i<5?4:i<7?8:12),'stone count');
 if(i===9){
  ok(f.ending.title===['The empty chair','Supper for twelve','Paid in full','High sun'][ending],'verdict');
  ok(outlawRecord().wanted===[0,0,1,3][ending],'wanted');
  ok(state.cash===openingCash+f.entries.reduce((v,e)=>v+e.cash,0),'payout');
  click('#studioStoryInner [data-back]');
  setTab('journal');renderCaseJournal();
  ok($('#caseJournal').querySelectorAll('[data-chapter]').length===10,'file');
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
  ok(inkCases().list.length===10&&inkCases().list.every(e=>e[1].includes('storyPortrait')),'evidence');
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
        page.set_default_timeout(75000)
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
            for step in range(10):
                js(PLAY_CHAPTER, dict(step=step, ending=ending, branch=ending % 2,
                                     openingCash=opening_cash))
        js("House.show('Evidence')")
        assert js("document.querySelectorAll('#cards .storyPortrait').length") == 10
        assert js("""async () => {
            const pictures = [...document.querySelectorAll('#cards [data-scene-art] .ssPicture')]
            const urls = new Set(pictures.map(p => p.style.backgroundImage.slice(5, -2)))
            if (pictures.length !== 10 || urls.size !== 3) return false
            for (const url of urls) {
                const img = new Image()
                img.src = url
                await img.decode()
                if (img.naturalWidth !== 1254 || img.naturalHeight !== 1254) return false
            }
            return true
        }""")
        js("flushLedger()")
        page.reload()
        page.click('#continueBtn')
        js("setTab('journal');renderCaseJournal()")
        assert js("""document.querySelector('#caseJournal [data-chapter="1"] [data-scene-art]').dataset.sceneArt""") == 'stoneClues-2'
        assert js('state.studio.diamonds.ending.title') == 'High sun'
        assert js('state.cash') == opening_cash + 144

        # Both files stay intact when moving between stories.
        js("""() => {
            state.leagueTutorialCount=6
            state.studio.settings.prompts=false
            document.querySelector('[data-switch-case]').click()
            el('chronicleGuide').querySelector('button').click()
            el('studioStoryInner').querySelector('[data-chapter-choice]').click()
            el('studioStoryInner').querySelector('[data-map]').click()
            renderCaseJournal()
            document.querySelector('[data-switch-case]').click()
        }""")
        assert js("state.studio.chapters[0].choice") == 0
        assert js("state.studio.diamonds.entries.length") == 10
        assert js("inkCases().end.includes('Vek')")
        assert not errors, errors


if __name__ == '__main__':
    test_diamond_case()
