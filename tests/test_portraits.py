"""Check the portrait register, chapter casting and stable purchases in Chromium."""
import shutil
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright


def test_portraits():
    handler = partial(SimpleHTTPRequestHandler, directory=str(Path(__file__).resolve().parents[1]))
    with ThreadingHTTPServer(('127.0.0.1', 0), handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(executable_path=shutil.which('chromium'))
        page = browser.new_page(viewport={'width': 1300, 'height': 920})
        page.set_default_timeout(60000)
        errors = []
        page.on('pageerror', lambda err: errors.append(str(err)))
        try:
            page.goto(f'http://127.0.0.1:{server.server_port}/')
            exercise(page)
            assert not errors, errors
        finally:
            browser.close()
            server.shutdown()


def exercise(page):
    js = page.evaluate

    def inspect(selector, source):
        page.locator(selector).first.click()
        page.wait_for_selector('#ssViewer[open] img')
        assert js("""async () => {
            const img = document.querySelector('#ssViewer img')
            await img.decode()
            return img.src === """ + source + """ && !!img.alt &&
                   img.clientWidth <= innerWidth && img.clientHeight <= innerHeight
        }""")
        page.keyboard.press('Escape')
        page.wait_for_selector('#ssViewer[open]', state='hidden')

    page.click('.seaMenu .gilded')
    page.click('#startNew')
    assert js("""async () => {
        const faces = [...AVATAR_IMAGES], rides = [...MOUNT_IMAGES, ...STARTER_MOUNT_IMAGES_GLOBAL]
        if (faces.length!==50 || MOUNT_IMAGES.length!==30 || rides.length!==60) return false
        const speakers = new Map()
        const box = document.createElement('div')
        for (let i=0; i<30; i++) {
            box.innerHTML = House.witness(i)
            const el = box.querySelector('.storyPortrait')
            const name = el.dataset.identity
            const url = el.style.backgroundImage.match(/blob:[^")]+/)[0]
            if (speakers.has(name) && speakers.get(name)!==url) throw Error(name)
            speakers.set(name,url)
        }
        if (speakers.get('Apprentice')!==faces[27]) return false
        speakers.delete('Apprentice')
        if (speakers.size!==25 || new Set([...faces,...rides,...speakers.values()]).size!==135)
            return false
        for (const [list, width, ratio] of [[faces,380,1],[rides,280,3/5],[speakers.values(),230,1]]) {
            for (const src of list) {
                const img = new Image()
                img.src = src
                await img.decode()
                if (img.naturalWidth < width || img.naturalWidth / img.naturalHeight !== ratio)
                    throw Error('Incorrectly framed portrait: '+src)
            }
        }
        return true
    }""")
    page.get_by_role('button', name='Portrait', exact=True).first.click()
    page.click('#avatarPicker [data-index="42"]')
    inspect('[data-inspect="avatar"]', 'AVATAR_IMAGES[42]')
    page.set_viewport_size({'width': 375, 'height': 812})
    page.get_by_role('button', name='Mount', exact=True).first.click()
    page.click('#mountPicker [data-index="29"]')
    page.fill('#appMountName', 'Rush')
    inspect('[data-inspect="mount"]', 'STARTER_MOUNT_IMAGES_GLOBAL[29]')
    assert js("selectedAvatarIndex===42 && selectedMountIndex===29")
    page.set_viewport_size({'width': 1300, 'height': 920})
    page.get_by_role('button', name='License', exact=True).first.click()
    page.select_option('#appStart', 'Eshevar')
    page.click('#appSubmit')
    page.click('[data-first-job]')
    page.wait_for_function('mapLoaded && !document.body.dataset.surface')
    assert js("state.character.avatarIndex===42 && state.character.mountName==='Rush'")
    js("state.cash=500000;setTab('stable');refresh()")
    page.wait_for_selector('.stable-card .rosterPlate')
    before = js("[state.cash,state.character.mountSource,state.character.mountIndex]")
    inspect('#stableBoard .rosterPlate', 'MOUNT_IMAGES[0]')
    assert before == js("[state.cash,state.character.mountSource,state.character.mountIndex]")
    page.click('#stableBoard [data-stable-mount="28"]')
    assert js("state.character.mountSource==='stable' && state.character.stableMountIndex===28")
    js('flushLedger()')
    page.reload()
    page.click('#continueBtn')
    page.wait_for_function('mapLoaded && !document.body.dataset.surface')
    js("""setTab('account');refresh()
          for(const el of document.querySelectorAll('#tab-account details'))el.open=true""")
    assert js("state.character.starterMountIndex===29 && state.character.avatarIndex===42")
    inspect('#accountIdentity [data-inspect="saddle"]', 'MOUNT_IMAGES[28]')
    inspect('#accountIdentity [data-inspect="face"]', 'AVATAR_IMAGES[42]')


if __name__ == '__main__':
    test_portraits()
