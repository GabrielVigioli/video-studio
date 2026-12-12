"""Every HTTP route of the app, over a real socket, against temp folders and a fake conversation:
never your real channels, Claude or YouTube.  Run: python test_routes.py

It fails when: a route answers another status than the one written here, a route has no request here,
the UI calls a path that has no route, or a route sits in the wrong table (GET / POST / SESSION in routes.py),
or a module imports app (app.py runs as "__main__", so that import would make a second copy of everything).
So a new route needs one `expect(...)` line below.
"""
import glob, inspect, json, os, re, tempfile, threading, time, urllib.error, urllib.request
from urllib.parse import quote
from http.server import ThreadingHTTPServer
import app, config, episodes, channels, automation, sessions, routes, pcsetup, youtube

# ---------- a sandbox: one channel "demo" with one episode "fox", every file the app writes inside a temp folder
T = tempfile.mkdtemp(prefix="ss_routes_")
config.LOGS = os.path.join(T, "logs"); os.makedirs(config.LOGS)
episodes.LAYOUT, automation.QUEUE, automation.MODES_FILE, sessions.LIMITS, sessions.EPCONV = (os.path.join(config.LOGS, f + ".json") for f in ("layout", "queue", "modes", "limits", "episodes"))
config.PREFS, config.KEYS, config.CHJSON = (os.path.join(T, n) for n in ("prefs.json", "keys.json", "channels.json"))
config.VIDEOS, config.SKILLS, channels.EXPORTS, config.ENTREGAS = (os.path.join(T, n) for n in ("videos", "skills", "exports", "deliveries"))
youtube.FILE = os.path.join(T, "youtube.json")  # no YouTube login: nothing here reaches Google
pcsetup.claude_login = lambda: (False, "")
opened = []; os.startfile = opened.append  # /api/open would open Explorer

C = {"id": "demo", "name": "Demo", "mono": "DM", "about": "", "skill": "demo-video", "cwd": os.path.join(config.VIDEOS, "demo"), "layout": "generic"}
config.CHANNELS[:] = [C]; config.CH.clear(); config.CH["demo"] = C
EP = os.path.join(C["cwd"], "fox"); os.makedirs(os.path.join(EP, "out", "stills"))
SCRIPT = os.path.join(EP, "script_v1.md")
with open(SCRIPT, "w", encoding="utf-8") as f: f.write("## TITLE\nFox\n")
open(os.path.join(EP, "out", "stills", "S1_a.png"), "wb").close()


class Fake:
    """Stands in for the episode's Claude conversation: records what it was asked, runs nothing."""
    ch, ep, key, session_id, running, pending, shells = C, "fox", "demo:fox", None, False, None, {}
    def __init__(self): self.calls = []
    def alive(self): return False
    def attach(self, sid, fork=True): return False
    def __getattr__(self, name): return lambda *a, **k: self.calls.append((name, *a))


fake = Fake()
sessions.conv = lambda ch, ep: fake if ch == "demo" else None
srv = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler); threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_port}"
hit, log = set(), []


def expect(status, path, body=None, raw=None):
    """GET path, or POST it with a JSON body (raw: the bytes as they are). Returns the answer, JSON when it is JSON."""
    data = raw if raw is not None else None if body is None else json.dumps(body).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(URL + path, data, {"Content-Type": "application/json"}), timeout=60) as r: code, got = r.status, r.read()
    except urllib.error.HTTPError as e: code, got = e.code, e.read()
    try: got = json.loads(got)
    except ValueError: got = got.decode("utf-8", "replace")
    assert code == status, (path, body, code, got)
    hit.add(("GET" if data is None else "POST", path.split("?")[0])); log.append((path, body, code, got))
    return got


D, Q = {"ch": "demo", "slug": "fox"}, "ch=demo&slug=fox"

# ---------- GET
st = expect(200, "/api/state")
assert [c["id"] for c in st["channels"]] == ["demo"] and len(st["stages"]) == len(config.STAGES) and st["deliveries"] == "deliveries"
assert "lang" in expect(200, "/api/prefs")
assert {t["id"] for t in expect(200, "/api/setup?fresh=1")["tools"]} == {"claude", "login", "ffmpeg", "ytdlp"}
assert isinstance(expect(200, "/api/conversations"), list)
assert "demo" in expect(200, "/api/status")
expect(200, "/api/limits")
assert expect(200, "/api/yt") == {"client": False, "channels": {}, "money": []}
assert expect(200, "/api/yt/uploads") == {}
assert expect(200, "/api/yt/report?ch=demo")["report"] is None
expect(404, "/api/yt/report?ch=nope")
expect(200, "/api/an/video?ch=demo&v=abcdefghijk")
expect(400, "/api/an/video?ch=demo&v=..")
assert expect(200, f"/api/an/episode?{Q}")["saved"] is False
expect(404, "/api/an/episode?ch=demo&slug=nope")
assert expect(200, "/api/yt/overview") == []
expect(404, "/api/yt/analysis?ch=demo&n=x.md")
expect(400, "/api/yt/video?ch=demo&id=bad&pub=2026-01-01")
expect(404, "/api/yt/stats?ch=nope")
assert expect(400, "/yt/callback?code=x&state=y").startswith("YouTube: ")  # plain text, for the browser tab Google sent back
assert expect(200, "/api/queue?ch=demo") == []
expect(400, "/api/yt/outliers?ch=nope&q=cats")
expect(400, "/api/yt/outliers?ch=demo&q=")
expect(404, "/api/task_out?k=demo:fox&id=1")
assert "S1_a.png" in {s["name"] for s in expect(200, f"/api/assets?{Q}")["stills"]["tries"]}
expect(404, "/api/assets?ch=demo&slug=nope")
expect(404, "/api/timeline?ch=nope&slug=fox")
expect(403, "/api/issues?p=" + quote(SCRIPT))  # only an mp4
expect(404, f"/api/yt/retention?{Q}")  # not posted
assert expect(200, "/api/engine_cmd?ch=demo") == {"cmd": None, "slug": None, "code": None, "png": None}
assert expect(200, f"/api/notes?{Q}") == [] and expect(200, f"/api/stills?{Q}") == {}
expect(404, "/api/notes?ch=demo&slug=nope"); expect(404, "/api/stills?ch=nope&slug=fox")
expect(403, "/api/peaks?p=" + quote(os.path.join(T, "prefs.json")))  # outside the channel folders
assert expect(200, "/file?p=" + quote(SCRIPT)).startswith("## TITLE")
expect(404, "/file?p=" + quote(config.PREFS)); expect(404, "/file?p=" + quote(os.path.join(EP, "..", "..", "..", "prefs.json")))
expect(404, "/thumb?p=" + quote(SCRIPT))  # only mp4 and png
expect(404, "/entregas/nope.mp4"); expect(404, "/entregas/..%2F..%2Fprefs.json")
assert 'id="setup"' in expect(200, "/") and "function" in expect(200, "/app.js")  # the UI's own files
expect(404, "/api/nope")

# /events: the page's event stream gets what the bus emits
got = []
def listen():
    with urllib.request.urlopen(URL + "/events", timeout=30) as r:
        while not got:
            line = r.readline().decode()
            if line.startswith("data: ") and json.loads(line[6:]).get("probe"): got.append(line)
th = threading.Thread(target=listen, daemon=True); th.start()
for _ in range(100):
    if got: break
    sessions.bus.emit(False, probe=1); time.sleep(0.05)
assert got, "/events sent nothing"
hit.add(("GET", "/events"))

# ---------- POST: the app itself
assert expect(200, "/api/prefs", {"lang": "en", "bogus": 1}) == {"lang": "en"}
expect(400, "/api/setup/fix", {"step": "nope"})
expect(404, "/api/setup/readme", {"ch": "demo"})
expect(400, "/api/setup/key", {"name": "PATH", "value": "x"})
expect(200, "/api/open", {}); assert opened == [config.ENTREGAS]
expect(200, "/api/open", {**D, "which": "folder"}); assert opened[-1] == EP
expect(404, "/api/reveal", {"p": os.path.join(EP, "nope.mp4")})
expect(200, "/api/layout", {"ch": "demo", "order": ["fox"], "posted": []}); expect(400, "/api/layout", {})
assert json.load(open(episodes.LAYOUT))["demo"] == {"order": ["fox"], "posted": []}
expect(400, "/api/mode", {"ch": "demo", "mode": "bogus"}); expect(400, "/api/mode", {})
assert expect(200, "/api/queue", {"ch": "demo", "add": "a fox"}) == ["a fox"] and expect(200, "/api/queue?ch=demo") == ["a fox"]
expect(400, "/api/queue", {"add": "x"})
expect(400, "/api/engine_import", raw=b"not a zip")
expect(400, "/api/engine_export", {"ch": "nope"})
expect(400, "/api/channel_new", {})
expect(404, "/api/episode_delete", {"ch": "demo", "slug": "nope"})
expect(400, "/api/channel_delete", {"ch": "nope"})
expect(400, "/api/engine_cmd", {**D, "cmd": "nope"}); expect(404, "/api/engine_cmd", {"ch": "demo", "slug": "nope", "cmd": "frame"})

# the Editor tab: notes and stills of one known episode
for p in ("/api/note", "/api/note_frame", "/api/notes_send", "/api/note_delete", "/api/still_rate", "/api/stills_send", "/api/word"):
    expect(404, p, {"ch": "demo", "slug": "nope"}); expect(404, p, {"ch": "nope", "slug": "fox"})
note = expect(200, "/api/note", {**D, "note": {"video": "test_v1.mp4", "t0": 1.5, "text": "too dark"}})
assert note["text"] == "too dark" and note["status"] == "aberta" and expect(200, f"/api/notes?{Q}") == [note]
expect(404, "/api/note", {**D, "note": {"id": "n0", "text": "x"}})
expect(403, "/api/note_frame", {**D, "id": note["id"], "video": SCRIPT})
assert expect(200, "/api/notes_send", {**D, "ids": [note["id"]]}) == {"sent": 1} and "too dark" in fake.calls[-1][1]
expect(200, "/api/note_delete", {**D, "id": note["id"]}); expect(404, "/api/note_delete", {**D, "id": note["id"]})
expect(404, "/api/still_rate", {**D, "name": "../episode.json", "r": "ok"})
assert expect(200, "/api/still_rate", {**D, "name": "S1_a.png", "r": "ok"})["S1_a.png"]["r"] == "ok"
assert expect(200, "/api/stills_send", D) == {"sent": 1} and "S1_a.png" in fake.calls[-1][1]
expect(400, "/api/word", {**D, "old": "a", "w": "a"}); expect(400, "/api/word", {**D, "old": "a", "w": "b", "t0": "x"})

# the script page
expect(400, "/api/script_save", {"ch": "demo", "ep": "fox", "base": SCRIPT, "text": " "})
expect(400, "/api/script_save", {"ch": "demo", "ep": "fox", "base": os.path.join(EP, "episode.json"), "text": "x"})
new = expect(200, "/api/script_save", {"ch": "demo", "ep": "fox", "base": SCRIPT, "text": "## TITLE\nFox two\n"})["file"]
assert os.path.basename(new) == "script_v2.md" and open(new).read() == "## TITLE\nFox two\n" and "script_v2.md" in fake.calls[-1][1]

# YouTube and the analyses, without a login
expect(400, "/api/yt/report", {}); expect(400, "/api/an/video", {"ch": "demo", "v": ".."})
expect(200, "/api/an/todo", {**D, "items": [{"do": "hook", "done": True}], "from": "x"}); expect(400, "/api/an/todo", D)
assert expect(200, f"/api/an/episode?{Q}")["todo"]["items"] == [{"do": "hook", "why": "", "done": True}]
expect(404, "/api/yt/analysis_delete", {"ch": "demo", "n": "x.md"}); expect(400, "/api/yt/analysis_delete", {})
expect(400, "/api/yt/client", {"text": "not json"}); expect(400, "/api/yt/connect", {})
assert expect(200, "/api/yt/forget", {}) == {"client": False, "channels": {}, "money": []}
expect(400, "/api/yt/link", {**D, "url": "not a link"}); expect(404, "/api/yt/link", {"ch": "demo", "slug": "nope"})
assert expect(200, "/api/yt/link", {**D, "url": "https://youtu.be/abcdefghijk"}) == {"id": "abcdefghijk"}
assert expect(200, f"/api/an/episode?{Q}")["vid"] == "abcdefghijk"
expect(400, "/api/yt/upload", D); expect(404, "/api/yt/upload", {"ch": "demo", "slug": "nope"})  # fox is not delivered
expect(400, "/api/yt/pick", {})

# ---------- POST to the episode's conversation
E = {"ch": "demo", "ep": "fox"}
said = lambda: fake.calls[-1]
assert expect(200, "/api/say", {**E, "text": "hi"}) == {"ok": True} and said() == ("say", "hi")
expect(200, "/api/perm", {**E, "rid": "r1", "allow": True}); assert said() == ("answer", "r1", True, None)
expect(200, "/api/interrupt", E); assert said() == ("interrupt",)
expect(200, "/api/stop_agent", {**E, "id": "a1"}); assert said() == ("stop_agent", "a1")
expect(200, "/api/model", {**E, "model": "opus"}); assert said() == ("set_model", "opus")
expect(200, "/api/effort", {**E, "effort": "high"}); assert said() == ("set_effort", "high")
n = len(fake.calls); expect(200, "/api/episode", E); assert len(fake.calls) == n
assert expect(200, "/api/new_episode", E) == {"kept": False}
expect(200, "/api/reset", E); assert said() == ("reset",)
expect(404, "/api/attach", {**E, "id": "nope"}); expect(404, "/api/task_open", {**E, "id": "nope"})
expect(400, "/api/terminal", {**E, "text": "rm -rf"}); expect(200, "/api/terminal", {**E, "text": "/compact now"}); assert said() == ("terminal", "/compact now")
expect(400, "/api/approve", {**E, "slug": "fox", "stage": "voice"})  # not a gate
expect(200, "/api/approve", {**E, "slug": "fox", "stage": "script"}); assert said()[0] == "say" and "fox" in said()[1]
assert episodes.status(C, "fox", EP)["next"] != "script"
expect(400, "/api/say", {"ch": "nope", "text": "hi"}); expect(404, "/api/nope", E)

# ---------- the permission mode: app-wide, saved in prefs.json, applied to every open chat
sessions.convs["demo:fox"] = fake
expect(400, "/api/perm_mode", {"perm": "everything"}); expect(400, "/api/perm_mode", {})
assert expect(200, "/api/perm_mode", {"perm": "auto"})["perm"] == "auto" and said() == ("apply_perm", "auto") and sessions.perm_mode() == "auto"
assert expect(200, "/api/prefs", {"perm": "all"})["perm"] == "auto"  # only /api/perm_mode changes it, so open chats always hear of it
assert expect(200, "/api/perm_mode", {"perm": "ask"})["perm"] == "ask" and sessions.perm_mode() == "ask"
del sessions.convs["demo:fox"]

# ---------- the route tables
want = {("GET", p) for p in routes.GET} | {("POST", p) for p in (*routes.POST, *routes.SESSION, "/api/engine_import")}
assert not want - hit, f"routes without a request in test_routes.py: {sorted(want - hit)}"
assert not set(routes.POST) & set(routes.SESSION), "a path in POST hides the same path in SESSION"
for table, n in ((routes.GET, 2), (routes.POST, 3), (routes.SESSION, 2)):  # fn(h, q) / fn(h, body, c) / fn(body, s)
    for p, fn in table.items(): assert len(inspect.signature(fn).parameters) == n, f"{p}: {fn.__name__} is in the wrong table"
known = set(routes.GET) | set(routes.POST) | set(routes.SESSION) | {"/api/engine_import"}
ui = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui")
for f in glob.glob(os.path.join(ui, "*.js")):
    for p in set(re.findall(r"""['"`](/api/[a-z_/]+|/file|/thumb|/events)(?=['"`?])""", open(f, encoding="utf-8").read())):
        assert p in known, f"{os.path.basename(f)} calls {p}, which has no route in routes.py"
for f in glob.glob(os.path.join(os.path.dirname(ui), "*.py")):
    if not re.match(r"(test_\w+|check)\.py$", os.path.basename(f)):
        assert not re.search(r"^\s*(import|from)\s+app\b", open(f, encoding="utf-8").read(), re.M), f"{os.path.basename(f)} imports app"
print(f"ROUTES_OK {len(want)} routes, {len(log)} requests")
