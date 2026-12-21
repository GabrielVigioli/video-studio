"""Run with python installer/gallery_ui.py [output-directory] on a machine with Playwright.
Serve a clean copy using the app's HTTP handler. Stub the Claude turn and setup, never touch real channels.
"""
from pathlib import Path
from http.server import ThreadingHTTPServer
import base64, json, os, re, shutil, sys, tempfile, threading
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
shots = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None


def test_gallery(page, url, lang, folder):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("response", lambda r: errors.append((r.status, r.url)) if r.status >= 400 else None)
    page.set_default_timeout(5000)
    page.route("**/api/prefs", lambda r: r.fulfill(json={"lang": lang}))
    page.route("**/api/setup*", lambda r: r.fulfill(json={"ok": True, "tools": [], "channels": []}))
    page.route("**/events", lambda r: r.fulfill(status=204))
    page.goto(url)
    q = page.locator
    expect(q('#welcome')).to_be_visible()
    assert q('#wel-looks img').evaluate_all('imgs => imgs.length === 5 && imgs.every(i=>i.naturalWidth)')
    def shot(name):
        if shots:
            shots.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(shots / (name + '-' + lang + '.png')), animations="disabled")
    shot('start')
    q('#wel-looks button').nth(1).click()
    expect(q('#sty-on')).to_be_checked()
    expect(q('#new-looks button').nth(1)).to_have_attribute("aria-pressed", "true")
    shot('picker')
    for sel in ('#newch', '#new-looks'):
        assert q(sel).evaluate('el=>el.scrollWidth <= el.clientWidth + 1')
    q('#look-clear').click()
    expect(q('#sty-on')).not_to_be_checked()
    q('#newch [name=prompt]').fill('Keep my idea')
    for i in range(5):
        button = q('#new-looks button').nth(i)
        button.click()
        expect(button).to_have_attribute("aria-pressed", "true")
        expect(q('#sty-on')).to_be_checked()
        expect(q('#newch [name=prompt]')).to_have_value('Keep my idea')
    q('#newch-close').click()
    q('#new-ch').click()
    expect(q('#sty-on')).not_to_be_checked()
    assert not q('#new-looks [aria-pressed=true]').count()
    q('#sty summary').click()
    expect(q('#sty-on')).not_to_be_checked()
    q('#sty-rand').click()
    expect(q('#sty-on')).to_be_checked()
    q('#sty-gal button').nth(1).click()
    q('#sty summary').click()
    expect(q('#sty-on')).to_be_checked()
    q('#new-looks button').first.click()
    q('#look-clear').click()
    expect(q('[name=sty_bg]')).to_have_value('#1a1310')
    expect(q('#sty-on')).to_be_checked()
    q('#sty-on').uncheck()
    q('#newch [name=name]').fill('Sample')
    q('#newch-ok').click()
    expect(q('#newch .nf-err')).not_to_be_empty()
    q('#new-looks button').nth(3).click()
    desc = q('#look-note').inner_text()
    q('#newch [name=prompt]').fill('Keep my idea')
    q('#newch [name=refs]').fill('sample.mp4')
    q('#newch-ok').click()
    expect(q('#newch')).not_to_be_visible()
    study = folder / 'videos' / 'sample' / '_style'
    text = (study / 'brief.md').read_text(encoding='utf8')
    assert 'Keep my idea' in text and desc in text and '#efe4cf' in text, text
    assert 'sample.mp4' in (study / 'refs.txt').read_text(encoding='utf8')
    expect(q('#chlist [data-ch="sample"]').first).to_be_visible()
    q('#new-ch').click()
    q('#newch [name=name]').fill('Manual')
    q('#newch [name=prompt]').fill('My custom prompt')
    q('#sty summary').click()
    q('#sty-gal button').nth(0).click()
    q('#sty summary').click()
    q('#sty-on').uncheck()
    q('#newch-ok').click()
    expect(q('#newch')).not_to_be_visible()
    manual = (folder / 'videos/manual/_style/brief.md').read_text(encoding='utf8')
    assert 'My custom prompt' in manual and 'Estilo próprio' not in manual and desc not in manual, manual
    if lang == 'pt':
        q('#new-ch').click()
        q('#newch-example').click()
        expect(q('#newch')).not_to_be_visible()
        assert (folder / 'videos/starter/_engine/make.py').exists()
        q('#new-ch').click()
        q('#newch-example').click()
        expect(q('#newch')).not_to_be_visible()
        check_starter_home(page, shot)
    assert not errors, errors
    print('GALLERY_OK', lang, desc[:38])


def check_starter_home(page, shot):
    """The example channel before its first episode: the sample plays, a topic only fills the chat box, and a draft
    edited by hand survives picking another topic. Nothing is sent to Claude."""
    q, said = page.locator, []
    page.on("request", lambda r: said.append(r.post_data) if r.url.endswith('/api/say') else None)
    expect(q('#starter-watch')).to_be_visible()
    q('#starter-watch').click()
    expect(q('#starter-preview')).to_be_visible()
    page.keyboard.press('Escape')
    expect(q('#starter-preview')).not_to_be_visible()
    shot('starter-home')

    q('[data-starter-topic]').first.click()
    expect(q('#studio')).to_be_visible()
    expect(q('#input')).to_be_visible()
    expect(q('#input')).not_to_have_value('')
    mine = 'Meu próprio tema, escrito à mão'
    q('#input').fill(mine)
    q('#tabs [data-pin=""] .tab-go').click()
    expect(q('#studio')).not_to_be_visible()
    q('[data-starter-topic]').nth(1).click()
    expect(q('#studio')).to_be_visible()  # shown after the draft was decided
    expect(q('#input')).to_have_value(mine)
    assert not said, said


# Offline answers: one optional tool and one key missing, and a channel with 56 days of saved YouTube numbers.
SETUP = {"ok": True, "winget": True, "fixes": {}, "tools": [
    {"id": "claude", "ok": True, "need": True}, {"id": "login", "ok": True, "need": True},
    {"id": "ffmpeg", "ok": True, "need": True}, {"id": "ytdlp", "ok": False, "need": False, "fix": "ytdlp"}],
    "channels": [{"id": "sample", "name": "Sample", "programs": [], "readme": False,
                  "keys": [{"name": "ELEVENLABS_API_KEY", "ok": False, "saved": False}]}]}
YOUTUBE = {"client": True, "channels": {"sample": "Sample on YouTube"}, "money": ["sample"]}
OVERVIEW = [{"ch": "sample", "names": ["Sample"], "at": "2026-11-28 10:00", "videos": [], "analysis": None, "money": False,
             "channel": {"title": "Sample on YouTube", "subscribers": 1234, "revenue_28": 56.7, "revenue_prev_28": 43.2},
             "daily": [{"day": f"2026-{m}-{d:02}", "views": 900 + m * d, "averageViewPercentage": 72, "subscribersGained": 9,
                        "subscribersLost": 2} for m in (10, 11) for d in range(1, 29)]}]
# The heading and rows of the jump dialog's pages, in the order it lists them.
PAGES = {'pt': ('Páginas', ['Canais', 'Produção', 'Ideias', 'Marketplace', 'Configuração']),
         'en': ('Pages', ['Channels', 'Production', 'Ideas', 'Marketplace', 'Setup']),
         'es': ('Páginas', ['Canales', 'Producción', 'Ideas', 'Marketplace', 'Configuración'])}
VIEWS = ['overview', 'entregas', 'ideas', 'market', 'setup']


# A new PC: everything is installed except the Claude login, and there are no channels.
FIRST_RUN = {"setup*": {"ok": False, "winget": True, "fixes": {}, "channels": [], "tools": [
    {"id": "claude", "ok": True, "need": True, "fix": "claude", "hint": ""},
    {"id": "login", "ok": False, "need": True, "fix": "login", "who": ""},
    {"id": "ffmpeg", "ok": True, "need": True, "fix": "ffmpeg", "hint": ""},
    {"id": "ytdlp", "ok": True, "need": False, "fix": "ytdlp", "hint": ""}]},
    "yt": {"client": False, "channels": {}, "money": []}, "yt/overview": []}


def open_offline(page, url, lang, answers={}):
    """Open the app with mocked services; answers replaces some of them. Returns (errors, shot); a request to any other
    host is aborted and is an error."""
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("response", lambda r: errors.append((r.status, r.url)) if r.status >= 400 else None)
    page.set_default_timeout(4500)

    def external(route):
        errors.append(('external request', route.request.url))
        route.abort()
    page.route(lambda u: u.startswith('http') and not u.startswith(url), external)
    page.route("**/events", lambda r: r.fulfill(status=204))
    for path, answer in {"prefs": {"lang": lang}, "setup*": SETUP, "voices*": {"voices": []}, "yt": YOUTUBE,
                         "yt/stats*": {}, "yt/overview": OVERVIEW, **answers}.items():
        page.route("**/api/" + path, lambda r, *, answer=answer: r.fulfill(json=answer))
    page.goto(url)

    def shot(name):
        if shots:
            shots.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(shots / (name + '-' + lang + '.png')), animations="disabled")
        wide = page.locator('.view:visible').evaluate_all('els => els.filter(e => e.scrollWidth > e.clientWidth + 2).map(e => e.id)')
        assert not wide, (lang, name, 'overflows sideways', wide)
        assert not errors, errors
    return errors, shot


def test_first_run(page, url, lang, folder):
    """No channels and no Claude login: the welcome stays on screen, the bundled demo plays, and the setup page is one
    click away and back. Looking around saves nothing."""
    files, writes = sorted(folder.rglob('*')), []
    page.on("request", lambda r: writes.append((r.method, r.url)) if r.method != 'GET' else None)
    errors, shot = open_offline(page, url, lang, FIRST_RUN)
    q = page.locator

    # the badge is filled in the same step that could open the setup page, so the answer was handled by now
    expect(q('#setup-badge')).not_to_be_empty()
    expect(q('#welcome')).to_be_visible()
    expect(q('#setup')).not_to_be_visible()
    expect(q('#wel-setup')).to_be_visible()
    shot('first-run')

    q('#wel-preview').click()
    expect(q('#starter-preview')).to_be_visible()
    expect(q('#starter-video')).to_be_visible()
    page.wait_for_function("() => document.querySelector('#starter-video').currentTime > 0")
    src, width, height = q('#starter-video').evaluate('v => [v.currentSrc, v.videoWidth, v.videoHeight]')
    assert src.partition('?')[0] == url + 'gallery/starter-demo.mp4', src
    assert height > width > 0, (width, height)
    shot('preview')
    page.keyboard.press('Escape')
    expect(q('#starter-preview')).not_to_be_visible()
    page.wait_for_function("() => document.querySelector('#starter-video')?.paused !== false")
    expect(q('#welcome')).to_be_visible()

    q('#wel-setup').click()
    expect(q('#setup .setup-sum')).to_be_visible()
    expect(q('#welcome')).not_to_be_visible()
    q('#setup-welcome').click()
    expect(q('#welcome')).to_be_visible()
    expect(q('#setup')).not_to_be_visible()

    assert page.request.get(url + 'api/state').json()['channels'] == []
    assert sorted(folder.rglob('*')) == files, 'files changed in the user folder'
    assert not writes, writes
    assert not errors, errors
    print('FIRST_RUN_OK', lang)


def check_brand_scan(page, url, logo):
    """Editar marca > Buscar with a mocked answer: the fields it fills are locked while it reads and free afterwards, also
    when it fails, and a logo picked by hand stays. Closes without saving, so the brand is left as it was."""
    q, held = page.locator, []
    before = page.request.get(url + 'api/brands').json()['brands'][0]['kit']
    page.route('**/api/brand_scan', lambda r: held.append(r))  # answered below, so the form can be checked meanwhile
    q('.sm-aside [data-act=kit]').click()
    expect(q('#sm-voice')).to_be_enabled()
    name, tone, locked = q('#sm-dlg [name=name]'), q('#sm-dlg [name=tone]'), q('#sm-dlg .sm-field[inert]')
    q('#sm-dlg [name=logo]').set_input_files(dict(name='manual.png', mimeType='image/png', buffer=logo))
    q('#sm-dlg [name=link]').fill('aurora.example')

    def search():
        q('#sm-dlg .sm-scan-b').click()
        for _ in range(100):
            if held:
                break
            page.wait_for_timeout(20)
        expect(locked).to_have_count(7)  # name, @, WhatsApp, about, colors, font, logo
        return held.pop()

    scan = search()
    assert not name.evaluate('el => { el.focus(); return el === document.activeElement; }'), 'name can be edited during the scan'
    expect(q('#sm-voice')).to_be_enabled()
    expect(q('#sm-dlg [data-close]')).to_be_enabled()
    tone.fill('Direto')  # not a field the scan fills: still free, and the preview redraws without error
    scan.fulfill(json={'found': {'name': 'Aurora Torrefação', 'colors': ['#112233', None, None],
                                 'logo': {'data': 'data:image/png;base64,' + base64.b64encode(logo).decode(), 'ext': 'png', 'from': 'site'}},
                       'missing': ['about', 'handle', 'whatsapp', 'font'], 'from': ['site'], 'failed': []})
    expect(name).to_have_value('Aurora Torrefação')
    expect(locked).to_have_count(0)
    expect(q('#sm-dlg .sm-scan-b')).to_be_enabled()
    expect(q('#sm-dlg [name=c0]')).to_have_value('#112233')
    expect(q('#sm-dlg [name=c1]')).to_have_value(before['colors'][1])
    expect(q('#sm-dlg [name=about]')).to_have_value(before['about'])
    expect(tone).to_have_value('Direto')
    expect(q('#sm-dlg .sm-file-n')).to_have_text('manual.png')
    assert q('#sm-dlg img.sm-logo').get_attribute('src').startswith('blob:')

    name.fill('Nome corrigido')
    search().abort()
    expect(q('#sm-dlg .sm-scan-msg.bad')).to_be_visible()
    expect(locked).to_have_count(0)
    expect(q('#sm-dlg .sm-scan-b')).to_be_enabled()
    expect(name).to_have_value('Nome corrigido')
    q('#sm-dlg [data-close]').click()
    expect(q('#sm-dlg')).not_to_be_visible()
    page.unroute('**/api/brand_scan')
    assert page.request.get(url + 'api/brands').json()['brands'][0]['kit'] == before


def test_workspace(page, url, lang):
    errors, shot = open_offline(page, url, lang)
    q = page.locator

    q('#new-brand').click()
    expect(q('.sm-from')).to_be_visible()
    shot('sources')
    q('.sm-from [name=sources]').fill('aurora.example')
    q('.sm-manual').click()
    q('.sm-kit [name=name]').fill('Café Aurora')
    q('.sm-kit [name=about]').fill('Grãos especiais torrados em pequenos lotes')
    q('.sm-kit [name=handle]').fill('@cafeaurora')
    for i, color in enumerate(['#f6ae4b', '#202f2b', '#fffae9']):
        q(f'.sm-kit [name=c{i}]').fill(color)
    q('.sm-auto').click()
    expect(q('.sm-from [name=sources]')).to_have_value('aurora.example')
    q('.sm-manual').click()
    expect(q('.sm-newb-live .sm-name')).to_have_text('Café Aurora')
    page.evaluate("document.querySelector('#simple').scrollTop=0")
    shot('brand')
    logo = q('.sm-newb-live .sm-logo').screenshot()
    q('.sm-kit [name=logo]').set_input_files(dict(name='cafe.png', mimeType='image/png', buffer=logo))
    expect(q('.sm-newb-live img.sm-logo')).to_be_visible()
    q('.sm-kit [type=submit]').click()
    expect(q('.sm-home')).to_be_visible()
    if q('#chat-close').is_visible():
        q('#chat-close').click()
    expect(q('.sm-home img.sm-logo')).to_be_visible()
    expect(q('.sm-start')).to_have_count(9)
    shot('home')

    # edit the brand: one field changes, the uploaded logo stays
    logo_src = q('.sm-home img.sm-logo').get_attribute('src')
    tone = 'Próximo e acolhedor'
    q('.sm-aside [data-act=kit]').click()
    expect(q('#sm-voice')).to_be_enabled()
    expect(q('#sm-dlg [name=name]')).to_have_value('Café Aurora')
    expect(q('#sm-dlg img.sm-logo')).to_have_attribute('src', logo_src)
    q('#sm-dlg [name=tone]').fill(tone)
    q('#sm-dlg [type=submit]').click()
    expect(q('#sm-dlg')).not_to_be_visible()
    expect(q('.sm-facts')).to_contain_text(tone)
    expect(q('.sm-home img.sm-logo')).to_have_attribute('src', logo_src)
    assert q('.sm-home img.sm-logo').evaluate('img => img.decode().then(() => img.naturalWidth > 0)')
    kit = page.request.get(url + 'api/brands').json()['brands'][0]['kit']
    assert (kit['name'], kit['tone'], kit.get('logo')) == ('Café Aurora', tone, 'logo.png'), kit
    check_brand_scan(page, url, logo)
    expect(q('.sm-home img.sm-logo')).to_have_attribute('src', logo_src)

    topic = 'Como preparar um café coado em casa'
    q('[data-new=aula]').click()
    q('.sm-form [name=topic]').fill(topic)
    q('.sm-form [name=format][value=youtube] + span').click()
    expect(q('.sm-hook')).to_have_text(topic)
    q('.sm-phone').scroll_into_view_if_needed()
    expect(q('.sm-phone')).to_be_in_viewport()
    shot('new-video')
    q('.sm-form [name=mins]').fill('61')
    q('.sm-form [type=submit]').click()
    expect(q('.sm-form .sm-err')).not_to_be_empty()
    q('.sm-form [name=mins]').fill('0.5')
    expect(q('.sm-form [value=other]')).to_be_checked()
    with page.expect_request('**/api/video_new') as sent:
        q('.sm-form [type=submit]').click()
    brief = sent.value.post_data_json['brief']
    assert (brief['topic'], brief['format'], brief['length']) == (topic, 'youtube', 30), brief
    expect(q('.sm-ed')).to_be_visible()
    if q('#chat-close').is_visible():
        assert page.viewport_size['width'] > 700
        q('#chat-close').click()
    expect(q('.sm-bar [data-act=export]')).to_be_disabled()
    shot('editor')
    q('.sm-bar [data-act=home]').click()
    expect(q('.sm-library')).to_be_visible()
    q('.sm-library input').fill('cafe')
    expect(q('.sm-tile')).to_be_visible()
    q('.sm-library select').select_option('exported')
    expect(q('.sm-tile')).not_to_be_visible()
    q('.sm-no-match [data-clear]').click()
    expect(q('.sm-tile')).to_be_visible()
    shot('library')
    page.keyboard.press('Control+k')
    expect(q('#jump-q')).to_be_focused()
    shot('jump')
    q('#jump-q').fill('cafe')
    expect(q('#jump-list button')).to_have_count(1)
    q('#jump-q').press('Enter')
    expect(q('#jump')).not_to_be_visible()
    expect(q('.sm-home .sm-name').first).to_have_text('Café Aurora')
    assert not errors, errors
    print('WORKSPACE_OK', lang)


ACCOUNTS = {"local": True, "accounts": {"codex": {"installed": True, "status": "connected"},
                                        "gemini": {"installed": True, "status": "unknown"},
                                        "agy": {"installed": True, "status": "signed_out"}}}


def test_ai(page, url, lang):
    """The AI accounts from the setup page, a channel and a brand. Opening the settings starts nothing; only a click on
    login or open does, and open names the channel on screen. Every request that could start or save something is mocked."""
    launches, writes = [], []

    def launch(route):
        launches.append((route.request.method, route.request.post_data_json))
        route.fulfill(json={"ok": True})

    def write(route):
        if route.request.method == 'GET':
            return route.fallback()
        writes.append(route.request.url)  # the address only, never a key's value
        route.fulfill(json={"ok": True})
    page.route("**/api/ai_account", launch)
    for path in ('setup/*', 'provider', 'connectors', 'store_*', 'say'):
        page.route("**/api/" + path, write)
    errors, shot = open_offline(page, url, lang, {"ai_accounts*": ACCOUNTS})
    q, dlg = page.locator, page.locator('#chset')
    login, start = dlg.locator('[data-ai-login=agy]'), dlg.locator('[data-ai-open=codex]')
    gemini = dlg.locator('[data-ai=gemini]')
    gemini_login, gemini_open = gemini.locator('[data-ai-login=gemini]'), gemini.locator('[data-ai-open=gemini]')
    sent = []

    def press(button, **want):
        with page.expect_response('**/api/ai_account'):
            button.click()
        sent.append(want)
        assert len(launches) == len(sent), launches
        method, body = launches[-1]
        assert method == 'POST' and {k: body.get(k) for k in want} == want, (method, body, want)

    def close():
        dlg.locator('[data-close]').click()
        expect(dlg).not_to_be_visible()

    # an ordinary channel
    expect(q('#side [aria-current=true]')).to_have_attribute('data-ch', 'sample')
    q('#ep-tools [data-tool=ai]').click()
    expect(dlg).to_be_visible()
    expect(login).to_be_visible()
    expect(start).to_be_visible()
    expect(gemini_login).to_be_visible()
    expect(gemini_open).to_be_visible()
    rows = dlg.locator('[data-ai]').evaluate_all('els => els.map(e => e.dataset.ai)')
    assert rows == ['codex', 'gemini', 'agy'], rows
    expect(gemini).to_have_attribute('data-status', 'unknown')  # the app cannot check this login
    expect(gemini.locator('[data-ai-tip]')).to_contain_text({'pt': 'Na janela', 'en': 'In the window', 'es': 'En la ventana'}[lang])
    expect(gemini.locator('[data-ai-tip]')).to_contain_text('/auth')
    for provider in ('chatgpt', 'gemini'):
        expect(dlg.locator(f'[data-cs=provider] option[value={provider}]')).to_have_count(1)
    shot('accounts')
    assert dlg.evaluate('''el => [el, ...el.querySelectorAll('.cs-body')].every(x => x.scrollWidth <= x.clientWidth + 2)'''), \
        (lang, 'the accounts dialog overflows sideways')
    box = dlg.bounding_box()
    assert box['x'] >= 0 and box['x'] + box['width'] <= page.viewport_size['width'], (lang, box)
    assert not launches, launches
    press(login, agent='agy', action='login')
    press(start, agent='codex', action='open', ch='sample')
    press(gemini_login, agent='gemini', action='login')
    expect(gemini).to_have_attribute('data-status', 'unknown')  # an open window is not a login
    press(gemini_open, agent='gemini', action='open', ch='sample')
    close()

    # a brand opens the same dialog, and open follows the brand
    brand = page.request.get(url + 'api/brands').json()['brands'][0]['id']
    q(f'#chlist [data-ch="{brand}"]').click()
    q('.sm-home [data-act=settings]').click()
    expect(dlg).to_be_visible()
    expect(start).to_be_visible()
    assert len(launches) == len(sent), launches
    press(start, agent='codex', action='open', ch=brand)
    close()

    # the setup page: the accounts, with no channel needed
    q('#go-setup').click()
    q('#setup-ai').click()
    expect(q('dialog[open] [data-ai-login=agy]')).to_be_visible()
    expect(q('dialog[open] [data-ai-login=gemini]')).to_be_visible()

    # Gemini CLI not installed: how to install it, and nothing to start
    missing = {**ACCOUNTS, "accounts": {**ACCOUNTS["accounts"], "gemini": {"installed": False, "status": "missing"}}}
    page.route("**/api/ai_accounts*", lambda r: r.fulfill(json=missing))
    dlg.locator('[data-ai-refresh]').click()
    expect(gemini).to_have_attribute('data-status', 'missing')
    expect(gemini.locator('code')).to_have_text('npm install -g @google/gemini-cli')
    expect(gemini.locator('a.btn')).to_have_attribute('href', 'https://geminicli.com/')
    expect(gemini.locator('button')).to_have_count(0)
    page.wait_for_timeout(300)  # time for a launch nobody asked for
    assert len(launches) == len(sent), launches
    assert not writes, writes
    assert not errors, errors
    print('AI_OK', lang)


def test_navigation(page, url, lang):
    """Every global page and a channel through the jump dialog. Returns the UI problems found, so main() can finish
    the other languages before it fails."""
    errors, shot = open_offline(page, url, lang)
    q = page.locator
    view, rows, (heading, labels) = q('.view:visible'), q('#jump-list button'), PAGES[lang]

    def jump(text):
        page.keyboard.press('Control+k')
        expect(q('#jump-q')).to_be_focused()
        q('#jump-q').fill(text)

    # the app has started: the first channel is on screen and the YouTube state has loaded
    expect(q('#side [aria-current=true]')).to_have_attribute('data-ch', 'sample')
    expect(q('#ep-tools [data-tool=yt]')).to_have_text('Sample on YouTube')

    # Esc closes from the search box and from a result, and goes nowhere
    jump('')
    page.keyboard.press('Escape')
    expect(q('#jump')).not_to_be_visible()
    jump(heading)
    expect(rows).to_have_text(labels)
    page.keyboard.press('ArrowUp')  # wraps to the last result
    expect(rows.last).to_be_focused()
    page.keyboard.press('Escape')
    expect(q('#jump')).not_to_be_visible()
    expect(view).to_have_attribute('id', 'episodes')

    # arrows and Enter open each page; ready: what the page shows once it is painted
    for name, target, ready in [('ideas', 'ideas', '#ideas .ideas-filt'), ('production', 'entregas', '#prod-seg [aria-selected=true]'),
                                ('overview', 'overview', '#ovall .ovall-c'), ('market', 'market', '#market .mk-play:visible >> nth=0'),
                                ('setup', 'setup', '#setup .setup-sum')]:
        i = VIEWS.index(target)
        jump(heading)
        expect(rows).to_have_text(labels)
        for _ in range(i + 1):
            page.keyboard.press('ArrowDown')
        expect(rows.nth(i)).to_be_focused()
        page.keyboard.press('Enter')
        expect(q('#jump')).not_to_be_visible()
        expect(view).to_have_attribute('id', target)
        expect(q('#title')).to_have_text(labels[i])
        expect(q('#side [aria-current=true]')).to_have_attribute('data-view', target)
        expect(q(ready)).to_be_visible()
        shot(name)

    jump('Sample')
    expect(rows).to_have_count(1)
    page.keyboard.press('Enter')
    expect(q('#jump')).not_to_be_visible()
    expect(view).to_have_attribute('id', 'episodes')
    expect(q('#title')).to_have_text('Sample')
    expect(q('#study .study')).to_be_visible()
    shot('channel')

    # a page's exact name and Enter should open that page
    problems = []
    for target, label in zip(VIEWS, labels):
        jump(label)
        page.keyboard.press('Enter')
        expect(q('#jump')).not_to_be_visible()
        got = view.get_attribute('id')
        if got != target:
            problems.append(f'{lang}: "{label}" + Enter in the jump dialog opened #{got}, not #{target}')
    assert not errors, errors
    print('NAVIGATION_FAIL' if problems else 'NAVIGATION_OK', lang, *problems)
    return problems


# Each gallery look in the order the dialog lists it, with the AI picked for its channel (claude is the dialog's default).
LOOKS = {'lowpoly': 'codex', 'comic': 'gemini_cli', 'orbit': 'claude', 'routes': 'codex', 'data': 'gemini_cli'}
LOOK_BUTTON = {'pt': ('Instalar engine', 'Abrir o canal'), 'en': ('Install engine', 'Open the channel'),
               'es': ('Instalar engine', 'Abrir el canal')}


def test_looks(page, url, lang, folder, skills, logs):
    """The five gallery engines: each installs with no name typed and keeps the AI picked, its sample only fills the chat
    box, and picking it again opens the channel that is already there. Nothing is sent to an AI."""
    installs, sent, dialogs = [], [], []

    def send(route):
        sent.append(route.request.url)
        route.fulfill(json={"ok": True})
    for path in ('say', 'ai_account'):
        page.route("**/api/" + path, send)
    page.on("request", lambda r: installs.append(r.url) if '/api/engine_import' in r.url else None)

    # a failed provider save or an "already installed" question: noted, then answered with its first button (no)
    page.expose_function("noteQuestion", lambda text: dialogs.append(text))
    page.add_init_script("""new MutationObserver(() => {
        const box = document.querySelector('dialog.ask[open]:not([data-noted])');
        if (!box) return;
        box.dataset.noted = 1;
        noteQuestion(box.textContent);
        box.querySelector('button').click();
    }).observe(document, { childList: true, subtree: true, attributes: true, attributeFilter: ['open'] })""")
    errors, shot = open_offline(page, url, lang, {"ai_accounts*": ACCOUNTS})
    q = page.locator
    current, install = q('#side [aria-current=true]'), q('#look-install')
    new, installed = LOOK_BUTTON[lang]

    def pick(i, label):
        if q('#chat-close').is_visible():  # on a phone the chat covers the page
            q('#chat-close').click()
        q('#new-ch').click()
        expect(install).not_to_be_visible()
        q('#new-looks button').nth(i).click()
        expect(install).to_have_text(label)
        expect(q('#newch [name=name]')).to_have_value('')

    def saved():  # claude is stored as no entry
        file = logs / 'providers.json'
        choices = json.loads(file.read_text(encoding='utf8')) if file.exists() else {}
        return {look: choices.get(look, {}).get('provider', 'claude') for look in LOOKS}

    def channel_ids():
        ids = [c['id'] for c in page.request.get(url + 'api/state').json()['channels']]
        assert len(ids) == len(set(ids)), ids
        return ids

    expect(current).to_have_count(1)  # the app has started
    before = channel_ids()
    for i, (look, provider) in enumerate(LOOKS.items()):
        pick(i, new)
        q(f'#newch-ai [value={provider}] + span').click()
        expect(q(f'#newch-ai [value={provider}]')).to_be_checked()
        for sel in ('#newch', '#new-looks', '#look-engine'):
            assert q(sel).evaluate('el => el.scrollWidth <= el.clientWidth + 1'), (lang, look, sel, 'overflows sideways')
        install.click()
        expect(q('#newch')).not_to_be_visible()
        expect(current).to_have_attribute('data-ch', look)
        expect(q('#look-sample')).to_be_visible()
        shot('look-' + look)

        source, engine = ROOT / 'examples/looks' / look,folder / 'videos' / look / '_engine'
        for name in ('style.js', 'sample/script_v1.md', 'sample/scenes.json'):
            data = (engine / name).read_bytes()
            assert data and data == (source / name).read_bytes(), (look, name)
        assert (skills / f'vs-{look}-video/SKILL.md').stat().st_size, look
        assert saved()[look] == provider, (look, saved())

        q('#look-sample').click()
        expect(q('#studio')).to_be_visible()
        expect(q('#input')).to_have_value(re.compile(r'_engine/sample/script_v1\.md.*_engine/sample/scenes\.json', re.S))
        box = q('#input').bounding_box()
        assert box['x'] >= 0 and box['x'] + box['width'] <= page.viewport_size['width'], (lang, look, box)
        shot('look-sample-' + look)
    assert len(installs) == len(LOOKS), installs
    assert channel_ids() == before + list(LOOKS), channel_ids()
    assert saved() == LOOKS, saved()

    # again, from a fresh page: the dialog is back on claude, and an edit made to an engine must survive
    page.reload()
    expect(current).to_have_count(1)
    for i, look in enumerate(LOOKS):
        style = folder / 'videos' / look / '_engine/style.js'
        mine = style.read_bytes() + b'\n// edited by hand\n'
        style.write_bytes(mine)
        pick(i, installed)
        install.click()
        expect(q('#newch')).not_to_be_visible()
        expect(current).to_have_attribute('data-ch', look)
        expect(q('#look-sample')).to_be_visible()
        assert style.read_bytes() == mine, look
    assert len(installs) == len(LOOKS), installs
    assert channel_ids() == before + list(LOOKS), channel_ids()
    assert saved() == LOOKS, saved()
    page.wait_for_timeout(300)  # time for a message nobody asked for
    assert not sent, sent
    assert not dialogs, dialogs
    assert not errors, errors
    print('LOOKS_OK', lang)


def main():
    with tempfile.TemporaryDirectory(prefix='vs_gallery_') as temp, sync_playwright() as pw:
        folder = Path(temp)
        browser = pw.chromium.launch(channel='msedge' if sys.platform == 'win32' else None)
        shutil.copy2(ROOT / 'app.py', folder)
        shutil.copytree(ROOT / 'studio', folder / 'studio', ignore=shutil.ignore_patterns('my_channels.py', '__pycache__'))
        shutil.copytree(ROOT / 'ui', folder / 'ui')
        shutil.copytree(ROOT / 'skills/brand-video', folder / 'skills/brand-video')
        shutil.copy2(ROOT / 'skills/catalog.json', folder / 'skills/catalog.json')
        for d in ('starter', 'looks'):
            shutil.copytree(ROOT / 'examples' / d, folder / 'examples' / d)
        os.environ['HOME'] = os.environ['USERPROFILE'] = str(folder)
        sys.path.insert(0, str(folder))
        import app, config, sessions, episodes, automation, channels, routes_brand, ai_accounts
        routes_brand.music_pack = lambda: None
        channels.lacking = lambda needs: []  # an install opens its channel, not the setup page, whatever this PC has
        ai_accounts.command = lambda agent: None  # no AI program is found, so none can start even if a request misses its mock
        assert Path(config.ROOT) == folder and not config.CHANNELS
        sessions.Claude.say = lambda self, text: None
        server = ThreadingHTTPServer(('127.0.0.1', 0), app.Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        problems = []
        try:
            for lang, width, height in [('pt', 1366, 768), ('en', 390, 844), ('es', 1100, 720)]:
                config.VIDEOS = str(folder / lang / 'videos')
                config.CHJSON = str(folder / lang / 'channels.json')
                # skills and logs per language too: a look's skill left by the one before would make its install answer 409
                skills, logs = folder / 'skills_home' / lang, folder / 'logs' / lang
                config.SKILLS, config.LOGS = str(skills), str(logs)
                for d in (Path(config.VIDEOS), skills, logs): d.mkdir(parents=True)
                # these took their path from config.LOGS when imported
                episodes.LAYOUT, automation.QUEUE, automation.MODES_FILE, sessions.LIMITS, sessions.EPCONV = (
                    str(logs / f'{f}.json') for f in ('layout', 'queue', 'modes', 'limits', 'episodes'))
                config.CHANNELS.clear()
                config.CH.clear()
                sessions.convs.clear()
                page = browser.new_page(viewport=dict(width=width, height=height), reduced_motion='reduce')
                test_first_run(page, f'http://127.0.0.1:{server.server_port}/', lang, folder / lang)
                page.close()
                page = browser.new_page(viewport=dict(width=width, height=height), reduced_motion='reduce')
                test_gallery(page, f'http://127.0.0.1:{server.server_port}/', lang, folder / lang)
                page.close()
                page = browser.new_page(viewport=dict(width=width, height=height), reduced_motion='reduce')
                test_workspace(page, f'http://127.0.0.1:{server.server_port}/', lang)
                page.close()
                page = browser.new_page(viewport=dict(width=width, height=height), reduced_motion='reduce')
                test_ai(page, f'http://127.0.0.1:{server.server_port}/', lang)
                page.close()
                page = browser.new_page(viewport=dict(width=width, height=height), reduced_motion='reduce')
                problems += test_navigation(page, f'http://127.0.0.1:{server.server_port}/', lang)
                page.close()
                page = browser.new_page(viewport=dict(width=width, height=height), reduced_motion='reduce')
                test_looks(page, f'http://127.0.0.1:{server.server_port}/', lang, folder / lang, skills, logs)
                page.close()
        finally:
            browser.close()
            server.shutdown()
            server.server_close()
        assert not problems, '\n'.join(problems)


if __name__ == '__main__':
    main()
