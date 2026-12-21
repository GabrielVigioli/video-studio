"""Self-check for native_chat.py and its place in sessions.py, providers.py and /api/provider: the turns, the permissions,
the switch between providers and every way the program can end. The program, its protocol and Claude are all fakes: nothing
is started, no login is used.  Run: python tests/test_native_chat.py"""
import _path  # noqa: F401  first: it finds the app
import io, json, os, queue, shutil, subprocess, sys, tempfile, time
from types import SimpleNamespace
import config, system, episodes, automation, sessions, providers, ai_accounts, native_chat, routes, routes_brand  # noqa: F401  routes first

T = tempfile.mkdtemp(prefix="ss_native_")
config.LOGS = os.path.join(T, "logs"); os.makedirs(config.LOGS)
config.PREFS, config.KEYS, config.CHJSON = (os.path.join(T, n) for n in ("prefs.json", "keys.json", "channels.json"))
config.VIDEOS, config.SKILLS, config.ENTREGAS = (os.path.join(T, n) for n in ("videos", "skills", "deliveries"))
episodes.LAYOUT, automation.QUEUE, automation.MODES_FILE, sessions.LIMITS, sessions.EPCONV = (os.path.join(config.LOGS, f + ".json") for f in ("layout", "queue", "modes", "limits", "episodes"))
sessions.PROJECTS = os.path.join(T, "projects")  # never ~/.claude
with open(config.PREFS, "w", encoding="utf-8") as f: json.dump({"lang": "en"}, f)

C = {"id": "demo", "name": "Demo", "mono": "DM", "about": "", "skill": "demo-video", "cwd": os.path.join(config.VIDEOS, "demo"), "layout": "generic"}
config.CHANNELS[:] = [C]; config.CH.clear(); config.CH["demo"] = C
os.makedirs(os.path.join(C["cwd"], "fox"))
SKILL = os.path.join(config.SKILLS, "demo-video", "SKILL.md"); os.makedirs(os.path.dirname(SKILL)); open(SKILL, "w").close()


# ---------- the fakes
class Stdin:
    def __init__(self): self.data, self.closed = b"", False
    def write(self, b): self.data += b
    def flush(self): pass
    def close(self): self.closed = True


class Stdout:
    def __init__(self): self.q = queue.Queue()
    def __iter__(self): return iter(self.q.get, None)
    def close(self): pass


class Proc:
    """Stands in for the program: feed() is a line it writes, exit() its end."""
    pid, fail = 4242, False
    def __init__(self, argv, **kw):
        if Proc.fail: raise OSError("C:\\secret-path")
        self.argv, self.kw, self.stdin, self.stdout, self.code = argv, kw, Stdin(), Stdout(), None
        procs.append(self)
    def poll(self): return self.code
    def wait(self, timeout=None): return self.code
    def kill(self): self.exit()
    def feed(self, do, **m): self.stdout.q.put(json.dumps({"do": do, **m}).encode() + b"\n")
    def exit(self): self.code = 0; self.stdout.q.put(None)


class Adapter:
    args = ["--fake"]
    def __init__(self, io, cwd, instructions):
        self.io, self.cwd, self.instructions = io, cwd, instructions
        self.prompts, self.answers, self.stops = [], [], 0
        made.append(self)
    def start(self): self.io.send({"hello": "é"})
    def prompt(self, text): self.prompts.append(text)
    def interrupt(self): self.stops += 1
    def receive(self, m):
        do = m.pop("do")
        if do == "boom": raise ValueError("secret-token")
        if do == "perm": self.io.permission("Bash", {"command": m["cmd"]}, self.answers.append)
        else: getattr(self.io, do)(*m.values())


class ClaudeProc:
    def __init__(self, cmd, **kw): self.cmd, self.stdin, self.stdout, self.code = cmd, io.StringIO(), iter(()), None; claudes.append(self)
    def poll(self): return self.code
    def terminate(self): self.code = 1


procs, made, killed, claudes = [], [], [], []
sys.modules["native_protocols"] = SimpleNamespace(Codex=type("Codex", (Adapter,), {}), Gemini=type("Gemini", (Adapter,), {}))
native_chat.subprocess = SimpleNamespace(Popen=Proc, PIPE=subprocess.PIPE, DEVNULL=subprocess.DEVNULL, TimeoutExpired=subprocess.TimeoutExpired)
sessions.subprocess = SimpleNamespace(Popen=ClaudeProc, PIPE=subprocess.PIPE)
ai_accounts.supported = lambda: True
ai_accounts.command = lambda agent: [f"C:\\bin\\{agent}.exe"]
ai_accounts._kill_tree = lambda p: (killed.append(p), p.exit())


def until(f):
    end = time.time() + 5
    while not f():
        assert time.time() < end, "waited too long"
        time.sleep(0.005)


def evs(name): return [e for e in sessions.bus.history if e.get("ev") == name]
def texts(): return [e["text"] for e in evs("text")]
def states(): return [e["state"] for e in evs("status")]
def rest(s): until(lambda: not s.running and states()[-1:] in (["idle"], ["stopped"]))
def switch(p): return routes_brand.post_provider(None, {"ch": "demo", "provider": p}, C)


def fresh(provider="codex", ep="fox"):
    for s in list(sessions.convs.values()): s.reset()
    sessions.convs.clear(); sessions.bus.history.clear()
    for f in (sessions.EPCONV, automation.MODES_FILE):
        if os.path.exists(f): os.remove(f)
    providers.set("demo", provider)
    return sessions.conv("demo", ep)


def running(text="hi", **k):
    """A conversation whose first message reached the program."""
    s = fresh(**k); s.say(text); p, a = procs[-1], made[-1]
    p.feed("ready", model="gpt-x"); until(lambda: a.prompts == [text])
    return s, p, a


# ---------- the tests
def test_providers():
    ids = list(providers.PROVIDERS)
    assert max(ids.index("codex"), ids.index("gemini_cli")) < min(ids.index("chatgpt"), ids.index("gemini"))
    for i, label in (("codex", "ChatGPT · Codex"), ("gemini_cli", "Gemini CLI")):
        assert providers.PROVIDERS[i] == {"label": label, "base_url": "", "key": "", "experimental": True, "models": [], "native": True}
        assert providers.set("x", i) == {"provider": i, "model": None, "experimental": True} and providers.model("x") is None
        try: providers.env("x", {"PATH": "x"}); raise AssertionError("native in Claude Code")
        except RuntimeError: pass
        try: providers.set("x", i, "gpt-5.5"); raise AssertionError("a model for a native")
        except ValueError: pass
    assert providers.state()["providers"]["codex"]["native"] is True and "" not in providers.KEYS
    assert providers.PROVIDERS["chatgpt"]["key"] == providers.PROVIDERS["gemini"]["key"] == "OPENROUTER_API_KEY"


def test_turn():
    os.environ["OPENAI_API_KEY"] = "sk-never"
    try: s = fresh(); live = sessions.bus.subscribe(); s.say("hi & del x")
    finally: del os.environ["OPENAI_API_KEY"]
    p, a = procs[-1], made[-1]
    assert p.argv == ["C:\\bin\\codex.exe", "--fake"]  # nothing the user wrote is ever an argument
    assert p.kw["shell"] is False and p.kw["cwd"] == a.cwd == C["cwd"] and p.kw["stderr"] == subprocess.DEVNULL and p.kw["creationflags"] == system.NOWIN
    assert "sk-never" not in p.kw["env"].values()
    assert "fox" in a.instructions and SKILL in a.instructions and "English" in a.instructions
    assert s.busy() and not a.prompts and [e["ev"] for e in sessions.bus.history][-3:] == ["user", "status", "status"] and states()[-2:] == ["starting", "running"]
    until(lambda: p.stdin.data.endswith(b"\n")); assert json.loads(p.stdin.data) == {"hello": "é"}
    p.feed("ready", model="gpt-x"); until(lambda: a.prompts == ["hi & del x"])
    init = evs("init")[-1]; assert (init["provider"], init["model"]) == ("codex", "gpt-x") and init["auth"] and "session_id" not in init
    p.stdout.q.put(b"not json\n"); p.feed("delta", text="He"); p.feed("tool", name="Bash", summary="dir"); p.feed("text", text="Hello"); p.feed("finish")
    rest(s)
    r = evs("result")[-1]; assert r["cost"] is None and r["native"] is True and r["is_error"] is False and isinstance(r["duration_ms"], int)
    assert texts() == ["Hello"] and evs("tool")[-1]["name"] == "Bash" and states()[-1] == "idle"
    assert any(e.get("ev") == "delta" and e["text"] == "He" for e in list(live.queue)) and not evs("delta")  # live only
    sessions.bus.unsubscribe(live)
    n = len(procs); s.say("more"); until(lambda: a.prompts == ["hi & del x", "more"]); assert len(procs) == n  # the same thread
    p.feed("finish", error="The limit was reached."); rest(s)
    assert texts()[-1] == "The limit was reached." and evs("result")[-1]["is_error"] is True and s.alive()
    assert s.session_id and not os.path.exists(sessions.EPCONV) and not claudes  # exists for the queue, never saved as Claude's


def test_child_env():
    """No gateway of another tool reaches the program, and only Gemini CLI is told not to open a browser."""
    routing = ("GEMINI_BASE_URL", "GOOGLE_GEMINI_BASE_URL", "GOOGLE_GENAI_USE_VERTEXAI", "OPENAI_BASE_URL")
    names = (*routing, "NO_BROWSER", "SS_HARMLESS"); old = {k: os.environ.pop(k, None) for k in names}
    try:
        os.environ.update({k: "http://gateway.invalid" for k in routing}, SS_HARMLESS="kept")
        for provider, no_browser in (("codex", None), ("gemini_cli", "true")):
            s = fresh(provider); s.say("hi"); env = procs[-1].kw["env"]
            assert not set(routing) & set(env) and env["SS_HARMLESS"] == "kept" and env.get("NO_BROWSER") == no_browser
        assert "NO_BROWSER" not in os.environ and all(k in os.environ for k in routing)  # the app's own environment is untouched
    finally:
        for k, v in old.items():
            os.environ.pop(k, None)
            if v is not None: os.environ[k] = v


def test_queue():
    s, p, a = running("one"); s.say("two")
    assert a.prompts == ["one"]  # one turn at a time
    p.feed("finish"); until(lambda: a.prompts == ["one", "two"]); assert s.busy()
    p.feed("finish"); rest(s); assert len(evs("result")) == 2


def test_permission():
    s = fresh(); automation.mode_set("demo", "auto", []); s.say("hi"); p, a = procs[-1], made[-1]
    p.feed("ready", model="m"); p.feed("perm", cmd="dir"); until(lambda: evs("perm"))
    e = evs("perm")[-1]; assert e["tool"] == "Bash" and e["input"] == {"command": "dir"} and e["summary"] == "dir"
    time.sleep(0.05); assert a.answers == []  # not even in automatic mode
    s.answer("other", True); assert a.answers == []
    s.answer(e["rid"], True); s.answer(e["rid"], False); assert a.answers == [True]  # once
    assert [(x["rid"], x["allow"]) for x in evs("perm_done")] == [(e["rid"], True)]
    p.feed("perm", cmd="del x"); until(lambda: len(evs("perm")) == 2); s.answer(evs("perm")[-1]["rid"], False); assert a.answers == [True, False]
    p.feed("perm", cmd="late"); p.feed("finish"); rest(s)
    assert len(evs("perm_done")) == 3 and evs("perm_done")[-1]["allow"] is False  # no card stays open
    s.answer(evs("perm")[-1]["rid"], True); assert a.answers == [True, False]
    p.feed("perm", cmd="out of turn"); until(lambda: a.answers == [True, False, False]); assert len(evs("perm")) == 3


def test_interrupt():
    s, p, a = running(); s.say("waiting"); p.feed("perm", cmd="x"); until(lambda: evs("perm"))
    s.interrupt(); assert a.stops == 1 and a.answers == [False] and evs("perm_done") and "not sent: 1" in texts()[-1]
    p.feed("finish", error="interrupted"); rest(s)
    assert evs("result")[-1]["is_error"] is False and a.prompts == ["hi"] and s.alive()
    s.say("again"); assert a.prompts == ["hi", "again"]
    # before the program is ready: the message never goes
    s = fresh(); s.say("oops"); p, a = procs[-1], made[-1]; s.interrupt()
    assert not s.running and a.stops == 0 and states()[-1] == "idle"
    p.feed("ready", model="m"); until(lambda: evs("init")); assert a.prompts == []
    s.say("now"); assert a.prompts == ["now"]


def test_stuck():
    s, p, a = running(); native_chat.STOP_S = 0.05
    try: s.interrupt(); until(lambda: p in killed)
    finally: native_chat.STOP_S = 15
    assert not s.alive() and not s.running and states()[-1] == "stopped"


def test_failures():
    def failed(s):
        until(lambda: states()[-1:] == ["stopped"]); assert not s.alive() and not s.running and evs("result")[-1]["is_error"] is True and not claudes
    def retry(s):
        n = len(procs); s.say("retry"); assert len(procs) == n + 1 and s.busy()
        procs[-1].feed("ready", model="m"); until(lambda: made[-1].prompts == ["retry"])
    find = ai_accounts.command
    s = fresh("gemini_cli"); n = len(procs); ai_accounts.command = lambda agent: None
    try: s.say("hi")
    finally: ai_accounts.command = find
    failed(s); assert len(procs) == n and "gemini program is not installed" in texts()[-1]; retry(s)
    s = fresh(); Proc.fail = True
    try: s.say("hi")
    finally: Proc.fail = False
    failed(s); retry(s)
    s = fresh(); native_chat.HANDSHAKE_S = 0.05
    try: s.say("hi"); p = procs[-1]; failed(s)
    finally: native_chat.HANDSHAKE_S = 60
    until(lambda: p in killed and p.stdin.closed); retry(s)
    s, p, a = running(); p.exit(); failed(s); assert p not in killed; retry(s)  # an ended pid is never killed
    s, p, a = running(); p.feed("fail", message="Connect your account."); failed(s)
    assert texts()[-1] == "Connect your account."; until(lambda: p in killed); retry(s)
    s, p, a = running(); p.feed("boom"); failed(s); retry(s)
    assert "secret" not in json.dumps(sessions.bus.history)
    s, p, a = running(); p.feed("finish"); rest(s); n = len(evs("result"))
    p.exit(); until(lambda: not s.alive()); assert len(evs("result")) == n; retry(s)  # closed while idle


def test_switch():
    s, p, a = running(); sessions.bus.history.clear()
    assert switch("claude")[1] == 409 and providers.get("demo") == "codex" and s.alive()
    p.feed("finish"); rest(s)
    assert switch("codex")["provider"] == "codex" and s.alive()  # the same one goes on
    assert switch("gemini_cli")["provider"] == "gemini_cli"
    assert p in killed and s.session_id is None and [e["ev"] for e in sessions.bus.history] == ["reset"]
    a.io.text("late"); a.io.finish(); assert [e["ev"] for e in sessions.bus.history] == ["reset"]  # the old program is mute
    s.say("hi"); assert procs[-1].argv[0] == "C:\\bin\\gemini.exe" and type(made[-1]).__name__ == "Gemini"
    s.interrupt(); p = procs[-1]
    assert switch("claude")["provider"] == "claude" and p in killed and not claudes
    s.say("hi"); assert len(claudes) == 1 and "--resume" not in claudes[0].cmd
    claudes.clear()


def test_claude_history():
    """Claude's saved conversation never reaches a native one, and is there again with Claude."""
    sid, new = "11111111-2222-3333-4444-555555555555", "99999999-2222-3333-4444-555555555555"
    f = os.path.join(sessions.PROJECTS, "C--x", sid + ".jsonl"); os.makedirs(os.path.dirname(f), exist_ok=True)
    with open(f, "w") as fh: fh.write(json.dumps({"type": "user", "cwd": C["cwd"], "message": {"content": "old words"}}) + "\n")
    fresh("claude"); sessions.convs.clear()
    with open(sessions.EPCONV, "w") as fh: json.dump({"demo:fox": sid, "demo:new": [new, 1]}, fh)
    s = sessions.conv("demo", "fox"); assert s.session_id == sid
    switch("codex"); m = sessions.epconv()
    assert s.session_id is None and not evs("user") and m["demo:fox"] == sid and "demo:new" not in m and m["prev"] == {"demo:new": [new]}
    consoles, real = [], system.new_console; system.new_console = lambda *a, **k: consoles.append(a)
    try: s.terminal("/usage")
    finally: system.new_console = real
    was = s.model, s.effort; s.set_model("haiku"); s.set_effort("low"); s.stop_agent("x")
    assert not consoles and (s.model, s.effort) == was and not evs("model") and not evs("effort") and s.attach(sid) is False
    s.say("hi"); p = procs[-1]; p.feed("ready", model="m"); until(lambda: made[-1].prompts); assert "old words" not in made[-1].instructions
    s.set_model("haiku"); s.set_effort("low")  # with the program up too
    p.feed("finish"); rest(s); assert sessions.epconv() == m and s.alive()
    sessions.convs.clear(); s.reset(); assert sessions.conv("demo", "fox").session_id is None  # opened again on Codex: nothing restored
    switch("claude"); assert sessions.conv("demo", "fox").session_id == sid and evs("user")[-1]["text"] == "old words" and not claudes


def test_reset_and_exit():
    s, p, a = running(); s.reset()
    assert p in killed and not s.running and s.session_id is None and [e["ev"] for e in sessions.bus.history] == ["reset"]
    s.say("hi"); assert procs[-1] is not p
    s, p, a = running(); p.feed("perm", cmd="x"); until(lambda: evs("perm"))
    s.proc.terminate()  # what the exit of the app and the delete of an episode or channel do
    assert p in killed and not s.alive() and not s.running and states()[-1] == "stopped" and evs("perm_done")
    until(lambda: p.stdin.closed)


def test_adopt():
    s, p, a = running(ep="new"); time.sleep(0.05)
    owl = os.path.join(C["cwd"], "owl"); os.makedirs(owl)
    try:
        p.feed("finish"); until(lambda: s.ep == "owl")
        until(lambda: evs("episode")); assert sessions.convs["demo:owl"] is s and "demo:new" not in sessions.convs and s.alive()
        assert all(e["k"] == "demo:owl" for e in sessions.bus.history) and not os.path.exists(sessions.EPCONV)
    finally: fresh(); shutil.rmtree(owl)


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"): f(); print("ok", n)
    fresh()
    print("NATIVE_CHAT_OK")
