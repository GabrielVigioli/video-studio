"""Run with python installer/native_ui.py [output-directory] on a machine with Playwright.
The native chat providers (codex, gemini_cli) of a channel and of a brand: pick one in Ajustes, reload, go back to Claude.
Serves a clean copy with a temp HOME. /api/providers and /api/provider are the real routes, writing in that copy; accounts,
setup and YouTube are mocked, and the server can start no process and open no connection.
"""
from pathlib import Path
from http.server import ThreadingHTTPServer
import os, re, shutil, socket, subprocess, sys, tempfile, threading
from playwright.sync_api import sync_playwright, expect
from gallery_ui import ROOT, ACCOUNTS, FIRST_RUN, SETUP, open_offline  # it takes the output directory from the same argument

# the name at the top of the chat panel
LABEL = {'claude': re.compile(r'^\s*Claude\s*$'),
         'codex': re.compile(r'^(?!.*Claude).*(ChatGPT|Codex)', re.S),
         'gemini_cli': re.compile(r'^(?!.*Claude).*Gemini', re.S)}
NATIVE = ('codex', 'gemini_cli')
# choosing a provider must need none of these
FORBIDDEN = re.compile(r'/api/(say|ai_account|model|effort|setup/\w+)$')
BLOCKED = []  # what the server tried to start or connect to


class NoProcess:
    """In place of subprocess.Popen (subprocess.run uses it too)."""
    def __init__(self, args, *a, **k):
        BLOCKED.append(('process', args))
        raise FileNotFoundError('processes are off in this test')


def no_connection(address, *a, **k):
    BLOCKED.append(('connection', address))
    raise OSError('the network is off in this test')


class Place:
    """A channel or a brand on screen: its settings dialog and its chat panel."""
    def __init__(self, page, url, ch, brand, shot):
        self.page, self.url, self.ch, self.brand, self.shot = page, url, ch, brand, shot
        self.q, self.dlg = page.locator, page.locator('#chset')
        self.select = self.dlg.locator('[data-cs=provider]')
        self.settings = self.q('.sm-home [data-act=settings]' if brand else '#ep-tools [data-tool=ai]')
        self.name = 'brand' if brand else 'channel'

    def ready(self):
        expect(self.q('#side [aria-current=true]')).to_have_attribute('data-ch', self.ch)
        expect(self.settings).to_be_visible()

    def visit(self):
        self.chat(False)
        self.q(f'#chlist [data-ch="{self.ch}"]').first.click()
        self.ready()

    def reload(self):
        self.page.reload()
        self.ready()

    def chat(self, on):
        """Show or hide the chat panel; on a phone it covers the page."""
        if self.page.evaluate("document.body.classList.contains('chat-off')") == on:
            if not on: self.q('#chat-close').click()
            else: self.q('#simple [data-act=chat]' if self.brand else '#chat-toggle').click()
        expect(self.q('#chat')).to_be_visible(visible=on)

    def saved(self):
        chosen = self.page.request.get(self.url + 'api/providers').json()['channels']
        return chosen.get(self.ch, {}).get('provider', 'claude')

    def choose(self, provider, was):
        self.chat(False)
        self.settings.click()
        expect(self.select).to_have_value(was)
        for native in NATIVE:
            expect(self.select.locator(f'option[value={native}]')).to_have_count(1)
        events = self.page.evaluate('window.__providerEvents')
        with self.page.expect_response(lambda r: r.url == self.url + 'api/provider') as got:
            self.select.select_option(provider)
        assert got.value.ok, (self.name, provider, got.value.status, got.value.text())
        expect(self.select).to_be_enabled()  # the dialog was painted again with the saved choice
        expect(self.select).to_have_value(provider)
        expect(self.dlg.locator('.cs-top [role=alert]:not(:empty)')).to_have_count(0)
        expect(self.dlg.locator('.cs-key')).to_have_count(0)  # no API key is asked for
        self.page.wait_for_function('n => window.__providerEvents > n', arg=events)
        assert self.saved() == provider, (self.name, provider, self.saved())
        wide = self.dlg.evaluate("el => [el, ...el.querySelectorAll('.cs-body')].some(x => x.scrollWidth > x.clientWidth + 2)")
        assert not wide, (self.name, provider, 'the settings overflow sideways')
        self.shot(f'native-{self.name}-{provider}-settings')
        self.dlg.locator('[data-close]').click()
        expect(self.dlg).not_to_be_visible()

    def check_model(self, provider, named):
        """The model beside the name: Claude's chosen one, or the one a native program names (hidden when it names none)."""
        chip, model = self.q('#chat-model'), self.q('#model option:checked').text_content()
        if provider != 'claude':
            model = 'a-model-with-a-very-long-name-2026-12-21'
            if not named: return expect(chip).not_to_be_visible()
            self.page.evaluate('([p, m]) => { cs().aiModel = { p, m }; paintAi(); }', [provider, model])
        expect(chip).to_have_text(model)
        expect(chip).to_have_attribute('aria-label', re.compile(': ' + re.escape(model) + '$'))
        wide = self.q('.chat-head').evaluate("el => el.scrollWidth > el.clientWidth || el.querySelector('#chat-more').getBoundingClientRect().right > innerWidth")
        assert not wide, (self.name, provider, 'the chat header overflows sideways')
        # exact widths: a fraction of a pixel is enough for the browser to draw "Opus 5…"
        cut = self.page.evaluate('''ids => ids.filter(i => {
            const e = document.querySelector(i), c = getComputedStyle(e), r = document.createRange();
            r.selectNodeContents(e);
            const end = e.getBoundingClientRect().right - parseFloat(c.paddingRight) - parseFloat(c.borderRightWidth);
            return r.getBoundingClientRect().right > end + 0.05;
        })''', ['#state'] + ['#chat-model'] * (provider == 'claude'))
        assert not cut, (self.name, provider, 'cut short in the chat header', cut)
        small = self.page.evaluate("['#chat-convs', '#chat-more', '#chat-close'].filter(i => document.querySelector(i).offsetWidth < 32)")
        assert not small, (self.name, provider, 'squeezed buttons in the chat header', small)
        chip.click()
        expect(self.q('#chat-menu')).to_be_visible()
        expect(self.q('#chat-menu')).to_be_in_viewport(ratio=1)
        self.page.keyboard.press('Escape')
        expect(self.q('#chat-menu')).not_to_be_visible()

    def check(self, provider, name=None):
        """The chat shows this provider; model and effort are Claude's only. Returns their values (None when native)."""
        self.chat(True)
        label = self.q('#chat-name')
        expect(label).to_be_visible()
        expect(label).to_have_text(LABEL[provider])
        expect(self.q('#chat')).to_have_attribute('aria-label', LABEL[provider])
        said = self.page.evaluate('ch => [studioProvider(ch), studioAssistant(ch)]', self.ch)
        assert said == [provider, label.text_content()], (self.name, provider, said)
        self.check_model(provider, named=not name)
        self.q('#chat-more').click()
        expect(self.q('#chat-menu')).to_be_visible()  # else the controls below would be hidden for the wrong reason
        expect(self.q('#ch-settings')).to_be_visible()
        values = None
        for control in ('#model', '#effort', '#f-model', '#f-effort'):  # the f- ones hold the control and its name
            expect(self.q(control)).to_be_visible(visible=provider == 'claude')
        expect(self.q('#f-ai-model')).to_be_visible(visible=provider != 'claude')  # the program's own model, only to read
        if provider == 'claude':
            expect(self.q('#model')).to_be_enabled()
            expect(self.q('#effort')).to_be_enabled()
            values = self.q('#model').input_value(), self.q('#effort').input_value()
            assert all(values), (self.name, values)
        if name: self.shot(f'native-{self.name}-{name}')
        self.page.keyboard.press('Escape')
        expect(self.q('#chat-menu')).not_to_be_visible()
        return values


# texts whose first words also fit a shorter pattern of the dictionary: the longer one must win
LONGEST = {'en': {'Volume do vídeo: 7 LUFS': 'Video loudness: 7 LUFS', 'Abrir 7 no Revisar': 'Open 7 in Review'},
           'es': {'Volume do vídeo: 7 LUFS': 'Volumen del video: 7 LUFS', 'Nota em 7 neste ponto': 'Nota en 7 en este punto'}}
# texts that used to stay in Portuguese
ONCE_MISSING = 'Comparar vídeos', 'Pedir ideias ao Claude', 'Progresso do render'


def check_texts(page, lang):
    for text, want in LONGEST.get(lang, {}).items():
        got = page.evaluate('t => I18N.t(t)', text)
        assert got == want, (lang, text, got)
    same = page.evaluate('ts => ts.filter(t => I18N.t(t) === t)', list(ONCE_MISSING))
    assert lang == 'pt' or not same, (lang, 'not translated', same)


def check_new_episode(page, ch):
    """The Episódios tab goes back to an episode just created, unless another one was opened meanwhile."""
    adopt = '''([ch, last]) => { stOf(ch + ':new'); store.set('ss.lastep.' + ch, last);
        SSE.onmessage({ data: JSON.stringify({ ev: 'episode', k: ch + ':made', old: ch + ':new', slug: 'made' }) });
        return store.get('ss.lastep.' + ch, ''); }'''
    for last, want in ('', 'made'), ('another', 'another'):
        got = page.evaluate(adopt, [ch, last])
        assert got == want, ('new episode', last, got)


def test_native(page, url, lang):
    forbidden = []
    page.add_init_script("""window.__providerEvents = 0;
        window.addEventListener('studio-provider', () => { window.__providerEvents++; }, true);""")  # capture: also when sent to document
    page.on('request', lambda r: forbidden.append(r.url) if r.method == 'POST' and FORBIDDEN.search(r.url) else None)
    errors, shot = open_offline(page, url, lang, {"setup*": {**SETUP, "channels": []}, "yt": FIRST_RUN["yt"], "yt/overview": [],
                                                  "ai_accounts*": ACCOUNTS})
    q = page.locator

    # one example channel from the welcome page, and one brand
    expect(q('#welcome')).to_be_visible()
    assert page.evaluate('I18N.lang') == lang
    q('#wel-example').click()
    expect(q('#newch')).not_to_be_visible(timeout=20000)
    q('#chlist [data-ch="starter"]').first.click()  # the setup page opens instead when this PC lacks something it needs
    expect(q('#side [aria-current=true]')).to_have_attribute('data-ch', 'starter')
    made = page.request.post(url + 'api/brand_new', data={'name': 'Café Aurora', 'about': 'Grãos especiais'})
    assert made.ok, made.text()
    channel = Place(page, url, 'starter', False, shot)
    brand = Place(page, url, made.json()['id'], True, shot)
    channel.reload()  # the page now lists the brand
    missing = page.evaluate("['studioProvider', 'studioAssistant'].filter(f => typeof window[f] !== 'function')")
    assert not missing, ('the page does not define', missing)

    check_texts(page, lang)
    normal = {}
    for place in (channel, brand):
        place.visit()
        normal[place] = place.check('claude')  # for the brand: the channel's choice stayed in the channel
        was = 'claude'
        for provider in NATIVE:
            place.choose(provider, was)
            place.check(provider)
            place.reload()
            place.check(provider, provider)
            was = provider

    # both are on Gemini now; each goes back on its own
    for place, other in ((brand, channel), (channel, brand)):
        place.visit()
        before = other.saved()
        place.choose('claude', 'gemini_cli')
        assert place.check('claude') == normal[place], (place.name, 'model or effort changed')
        place.reload()
        assert place.check('claude', 'claude') == normal[place], (place.name, 'model or effort changed after a reload')
        assert other.saved() == before, (other.name, 'changed with', place.name)

    # a brand made by hand with an AI picked in the form: saved by the creation itself, before any page opens the brand
    made = page.request.post(url + 'api/brand_new', data={'name': 'Gemini Teste', 'provider': 'gemini_cli'})
    assert made.ok, made.text()
    saved = Place(page, url, made.json()['id'], True, shot).saved()
    assert saved == 'gemini_cli', ('new brand', saved)
    assert (channel.saved(), brand.saved()) == ('claude', 'claude'), 'the new brand changed another choice'

    check_new_episode(page, 'starter')
    assert not forbidden, forbidden
    assert not BLOCKED, BLOCKED
    assert not errors, errors
    print('NATIVE_OK', lang)


def main():
    with tempfile.TemporaryDirectory(prefix='vs_native_') as temp, sync_playwright() as pw:
        folder = Path(temp)
        browser = pw.chromium.launch(channel='msedge' if sys.platform == 'win32' else None)
        shutil.copy2(ROOT / 'app.py', folder)
        shutil.copytree(ROOT / 'studio', folder / 'studio', ignore=shutil.ignore_patterns('my_channels.py', '__pycache__'))
        for d in ('ui', 'skills/brand-video', 'examples/starter'):
            shutil.copytree(ROOT / d, folder / d)
        shutil.copy2(ROOT / 'skills/catalog.json', folder / 'skills/catalog.json')
        for name in ('HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA'):
            os.environ[name] = str(folder)
        for name in list(os.environ):  # this PC's keys and CLI folders
            if re.search(r'_API_KEY$|_TOKEN$|^(CODEX|GEMINI|CLAUDE|ANTHROPIC)_', name, re.I): del os.environ[name]
        subprocess.Popen = NoProcess  # the browser is already running
        socket.create_connection = no_connection
        sys.path.insert(0, str(folder))
        import app, config, sessions, episodes, automation, routes_brand, ai_accounts, support
        assert Path(config.ROOT) == folder and not config.CHANNELS
        routes_brand.music_pack = lambda: None
        support._latest["at"] = support._prices["at"] = 9e12  # already asked: no request for the version or the prices
        ai_accounts.command = lambda agent: None
        server = ThreadingHTTPServer(('127.0.0.1', 0), app.Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            for lang, width, height in [('pt', 1366, 768), ('en', 390, 844), ('es', 1100, 720)]:
                # each language starts clean: a starter skill left by the one before makes the example's import answer 409
                config.VIDEOS, config.SKILLS, config.LOGS = (str(folder / lang / d) for d in ('videos', 'skills', 'logs'))
                config.CHJSON = str(folder / lang / 'channels.json')
                for d in (config.VIDEOS, config.SKILLS, config.LOGS): Path(d).mkdir(parents=True)
                # these took their path from config.LOGS when imported
                episodes.LAYOUT, automation.QUEUE, automation.MODES_FILE, sessions.LIMITS, sessions.EPCONV = (
                    str(Path(config.LOGS) / f'{f}.json') for f in ('layout', 'queue', 'modes', 'limits', 'episodes'))
                config.CHANNELS.clear()
                config.CH.clear()
                sessions.convs.clear()
                page = browser.new_page(viewport=dict(width=width, height=height), reduced_motion='reduce')
                test_native(page, f'http://127.0.0.1:{server.server_port}/', lang)
                page.close()
        finally:
            browser.close()
            server.shutdown()
            server.server_close()


if __name__ == '__main__':
    main()
