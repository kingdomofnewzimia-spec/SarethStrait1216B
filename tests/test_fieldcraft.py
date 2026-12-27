"""Run with python tests/test_fieldcraft.py after installing Playwright and Chromium."""

import shutil
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright


def test_fieldcraft():
    root = Path(__file__).resolve().parents[1]
    handler = partial(SimpleHTTPRequestHandler, directory=str(root))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as playwright:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            browser = playwright.chromium.launch(executable_path=shutil.which("chromium"))
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            check_camp(page)
            assert not errors, errors
        finally:
            server.shutdown()


def check_camp(page):
    js = page.evaluate

    def act(key):
        assert js("""key => {
          const button = document.querySelector('[data-wc="' + key + '"]')
          if (!button || button.disabled) return false
          button.click()
          return true
        }""", key), key

    def camp(origin, dest, mode, progress):
        js("""([from, to, mode, progress]) => {
          state.location = from
          const plan = playerPlan(from, to, mode)
          const animMs = 40000000
          state.travel = {...plan, from, to, mode, animMs, hrs:quotePlan(plan).hrs,
            start:performance.now()-progress*animMs, clockProgress:progress, opportunity:null}
          Object.assign(state, {fatigue:10, hunger:20, thirst:30, hour:12})
          Waycamp.enter()
        }""", [origin, dest, mode, progress])
        act('tab3')

    def snapshot():
        return js("""[state.travel.clockProgress, state.travel.campHours, raceTime(),
                     state.waycamp.stock, state.waycamp.notes, state.travel.outings]""")

    page.click('.seaMenu .gilded')
    page.click('#startNew')
    page.click('#appSubmit')
    page.click('[data-first-job]')
    page.wait_for_function('mapLoaded && !document.body.dataset.surface')
    # An old kit must retain its storage upgrade and have no discoveries.
    js("""() => {
      showPortLedger(false)
      state.waycamp = {gear:[0,0,0,1], stock:[2,0], halfway:false}
      state.cash = 5000
      refresh()
    }""")
    camp('Karzefan', 'Sahraket', 'highway', .16)
    assert js("el('campBook').innerText.includes('Dry washes')")
    js("""window.climate = skyReport
          skyReport = (...args) => ({...climate(...args), severity:'Green'})
          state.hour = daylightSchedule().rise/60""")
    act('tab3')
    assert js("el('campBook').innerText.includes('78% hunting chance')")
    js("""skyReport = (...args) => ({...climate(...args), severity:'Red'})
          state.hour = 1
          state.fatigue = 99""")
    act('tab3')
    assert js("el('campBook').innerText.includes('26% hunting chance')")
    assert js("document.querySelectorAll('.wcField:disabled').length===3")
    js("skyReport = climate; state.hour = 12; state.fatigue = 10")
    act('tab3')
    start = snapshot()
    assert start[3:5] == [[2, 0], []]
    act('field-watch')
    assert js("el('campBook').innerText.includes('Scouted +18')")
    # Exercise both outcomes without relying on a random career seed.
    js("window.realRoll = randKey; randKey = key => String(key).startsWith('hunt|') ? 0 : realRoll(key)")
    act('field-game')
    act('field-plant')
    saved = snapshot()
    assert saved[:3] == [start[0], 3.5, start[2]+3.5]
    assert saved[3:5] == [[5, 0], ['basin.watch', 'basin.game', 'basin.plant']]
    assert js("state.fatigue===19 && state.hunger===24 && state.thirst===36")
    assert js("document.querySelectorAll('.wcField:disabled').length===3")
    assert js("document.querySelector('.wcField .wcYield').innerText==='Try again in 40 km'")
    page.reload()
    page.click('#continueBtn')
    page.wait_for_selector('#campBook[open]')
    act('tab3')
    assert snapshot() == saved
    assert js("document.querySelectorAll('.wcField:disabled').length===3")
    act('tab0')
    act('rest2')
    act('leave')
    js("""() => {
      const t = state.travel
      t.start = performance.now() - t.animMs*(t.clockProgress + 41/t.km)
      Waycamp.enter()
    }""")
    act('tab3')
    assert js("document.querySelectorAll('.wcField:enabled').length===3")
    js("window.realRoll = randKey; randKey = key => String(key).startsWith('hunt|') ? .99 : realRoll(key)")
    act('field-game')
    assert snapshot()[3:5] == [[4, 0], saved[4]]
    assert js("el('campBook').innerText.includes('No catch')")
    act('leave')
    camp('Eshevar', 'Meruvet', 'ferry', .5)
    assert js("el('campBook').innerText.includes('Fish · Glassfin')")
    act('field-plant')
    assert snapshot()[3] == [5, 0]
    assert js("document.querySelector('[data-wc=field-game]').disabled")
    act('leave')
    camp('Sahraket', 'Meruvet', 'railroad', .5)
    assert js("document.querySelector('.wcField') === null")
    assert js("el('campBook').innerText.includes('Meruvet lamp lily')")
    act('leave')


if __name__ == "__main__":
    test_fieldcraft()
