"""Self-check for ai_accounts.py: fake programs in temp folders, a fake subprocess. Never runs codex, gemini, agy or node.
Run: python tests/test_ai_accounts.py"""
import _path  # noqa: F401  first: it finds the app
import os, subprocess, tempfile
from types import SimpleNamespace
import config, system, ai_accounts, routes, routes_brand  # noqa: F401  routes first: it fills the tables routes_brand uses

T = tempfile.mkdtemp(prefix="ss_ai_")
config.ROOT, config.VIDEOS, config.ENTREGAS, config.LOGS = (os.path.join(T, "app", *p) for p in ((), ("videos",), ("deliveries",), ("logs",)))
config.PREFS, config.KEYS = os.path.join(T, "prefs.json"), os.path.join(T, "keys.json")
CWD = os.path.join(T, "channel"); os.makedirs(CWD); os.makedirs(config.VIDEOS)
config.CHANNELS[:] = [{"id": "demo", "name": "Demo", "cwd": CWD}]
with open(config.KEYS, "w", encoding="utf-8") as f: f.write('{"MY_SERVICE": "saved-value"}')
system.PLATFORM = "win32"


def put(*parts):
    """An empty file under T; returns its path."""
    p = os.path.join(T, *parts); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "wb").close()
    return p


CODEX, GEMINI, AGY = (put("bin", n + ".exe") for n in ("codex", "gemini", "agy"))
BIN = os.path.dirname(CODEX)
ran, killed = [], []
answer = {"out": "", "code": 0, "hang": False}


class Popen:
    """Records the start; communicate() gives what `answer` says."""
    pid = 4242
    def __init__(self, argv, **k):
        if answer.get("fail"): raise OSError("cannot start")
        ran.append((argv, k)); self.returncode = None
    def communicate(self, timeout=None):
        assert timeout and timeout <= 10, "a probe without a limit"
        if answer["hang"]: raise subprocess.TimeoutExpired("x", timeout)
        self.returncode = answer["code"]
        return answer["out"], None


# only this module sees the fake: everything else of subprocess stays real
ai_accounts.subprocess = SimpleNamespace(
    Popen=Popen, run=lambda argv, **k: killed.append(argv), DEVNULL=subprocess.DEVNULL, PIPE=subprocess.PIPE, STDOUT=subprocess.STDOUT,
    TimeoutExpired=subprocess.TimeoutExpired, SubprocessError=subprocess.SubprocessError, CREATE_NEW_CONSOLE=16)


def path(*dirs): os.environ["PATH"] = os.pathsep.join(dirs)


def ask(agent, out, code=0, **k):
    answer.update(out=out, code=code, hang=False, fail=False); answer.update(k)
    return ai_accounts.status(agent)["status"]


def test_lookup():
    path(BIN); assert ai_accounts.command("codex") == [CODEX] and ai_accounts.command("agy") == [AGY]
    path(); assert ai_accounts.command("codex") is None
    path("bin", "."); assert ai_accounts.command("codex") is None  # relative entries
    put("app", "tools", "codex.exe"); put("channel", "codex.exe"); put("app", "videos", "x", "codex.exe")
    bad = [os.path.join(T, "app", "tools"), CWD, os.path.join(config.VIDEOS, "x")]
    path(*bad); assert ai_accounts.command("codex") is None  # planted in the app or a channel
    path(*bad, BIN); assert ai_accounts.command("codex") == [CODEX]
    old = os.getcwd(); os.chdir(BIN)
    try: path(BIN); assert ai_accounts.command("codex") is None  # the current folder
    finally: os.chdir(old)


def test_npm():
    cmd = put("npm", "codex.cmd"); d = os.path.dirname(cmd); put("npm", "agy.cmd")
    path(d); assert ai_accounts.command("codex") is None  # the shim alone: never run through cmd.exe
    js = put("npm", "node_modules", "@openai", "codex", "bin", "codex.js")
    assert ai_accounts.command("codex") is None  # no node
    node = put("nodejs", "node.exe"); put("channel", "node.exe")
    path(CWD, d, os.path.dirname(node)); assert ai_accounts.command("codex") == [node, js]  # not the channel's node.exe
    assert ai_accounts.command("agy") is None


def test_npm_gemini():
    node = put("nodejs", "node.exe"); nodes = os.path.dirname(node)
    d = os.path.dirname(put("npmg", "gemini.cmd")); pkg = ("npmg", "node_modules", "@google", "gemini-cli")
    path(d, nodes); assert ai_accounts.command("gemini") is None  # the shim alone
    bundle = put(*pkg, "bundle", "gemini.js"); assert ai_accounts.command("gemini") == [node, bundle]
    dist = put(*pkg, "dist", "index.js"); assert ai_accounts.command("gemini") == [node, dist]
    path(d); assert ai_accounts.command("gemini") is None  # no node
    path(BIN, d, nodes); assert ai_accounts.command("gemini") == [GEMINI]
    put("channel", "gemini.exe"); path(CWD); assert ai_accounts.command("gemini") is None  # planted in a channel
    path(d, nodes); ran.clear(); answer.update(fail=False)
    assert ai_accounts.status("gemini") == {"installed": True, "status": "unknown"} and not ran
    ai_accounts.launch("gemini", "login"); assert ran[-1][0] == [node, dist]


def test_status():
    path(BIN)
    assert ask("codex", "Logged in using ChatGPT\n") == "connected"
    assert ask("codex", "WARNING: something\nLogged in using ChatGPT\n") == "connected"
    assert ask("codex", "Logged in using an API key - sk-***\n") == "unknown"
    assert ask("codex", "Not logged in\n", 1) == "signed_out"
    assert ask("codex", "Logged in using ChatGPT\n", 1) == "unknown" and ask("codex", "") == "unknown"
    assert ask("agy", "Logged in as someone\n") == "connected" and ask("agy", "You are already signed in.\n") == "connected"
    assert ask("agy", "You are not logged in.\n") == "signed_out" and ask("agy", "Signed out\n", 1) == "signed_out"
    assert ask("agy", "Logged in with an API key\n") == "unknown" and ask("agy", "unknown flag: --status\n", 2) == "unknown"
    assert ask("agy", "Usage: agy login\n  Get logged in to your account\n") == "unknown"
    assert not killed and ask("codex", "", hang=True) == "unknown"
    assert killed[-1][1:] == ["/PID", "4242", "/T", "/F"] and os.path.basename(killed[-1][0].replace("\\", "/")) == "taskkill.exe"
    assert ask("codex", "", fail=True) == "unknown"
    ran.clear(); answer.update(out="Logged in using ChatGPT", code=0, hang=False, fail=False)
    got = ai_accounts.accounts()
    assert got == {"codex": {"installed": True, "status": "connected"}, "gemini": {"installed": True, "status": "unknown"},
                   "agy": {"installed": True, "status": "connected"}}, got  # each its own login: the others' never counts for gemini
    assert sorted(a for a, _ in ran) == sorted([[CODEX, "login", "status"], [AGY, "login", "--status"]])  # gemini is never run to ask
    assert all(k["shell"] is False and k["stdin"] == subprocess.DEVNULL and k["cwd"] == os.path.expanduser("~") for _, k in ran)
    ran.clear(); path()
    assert ai_accounts.accounts() == {a: {"installed": False, "status": "missing"} for a in ("codex", "gemini", "agy")} and not ran


def test_launch():
    path(BIN, CWD); answer.update(fail=False); ran.clear()
    secrets = {"OPENAI_API_KEY": "s1", "OPENROUTER_API_KEY": "s2", "ANTHROPIC_AUTH_TOKEN": "s3", "my_password": "s4", "MY_SERVICE": "saved-value",
               "GEMINI_API_KEY": "s5", "GOOGLE_API_KEY": "s6", "GOOGLE_APPLICATION_CREDENTIALS": "s7"}
    os.environ.update(secrets); os.environ["SS_PLAIN"] = "kept"
    try:
        for a in ("codex", "gemini", "agy"): ai_accounts.launch(a, "login")
        for a in ("codex", "gemini", "agy"): ai_accounts.launch(a, "open", CWD)
    finally:
        for k in (*secrets, "SS_PLAIN"): os.environ.pop(k, None)
    home = os.path.expanduser("~")
    assert [(a, k["cwd"]) for a, k in ran] == [([CODEX, "login"], home), ([GEMINI], home), ([AGY, "login"], home),
                                                  ([CODEX], CWD), ([GEMINI], CWD), ([AGY], CWD)]
    for _, k in ran:
        assert k["shell"] is False and k["creationflags"] == 16 and "stdout" not in k
        assert not set(secrets.values()) & set(k["env"].values()) and k["env"]["SS_PLAIN"] == "kept" and k["env"]["PATH"] == BIN


def test_refused():
    ran.clear(); path()
    def raises(kind, *a):
        try: ai_accounts.launch(*a)
        except kind: return True
        return False
    assert raises(LookupError, "codex", "login") and raises(ValueError, "claude", "login") and raises(ValueError, "codex", "status")
    path(BIN); system.PLATFORM = "linux"
    try:
        assert raises(NotImplementedError, "codex", "login")
        assert ai_accounts.accounts()["codex"] == {"installed": False, "status": "unknown"}
    finally: system.PLATFORM = "win32"
    assert not ran


def test_local():
    def req(ip="127.0.0.1", host="127.0.0.1:8765", org=None):
        return SimpleNamespace(client_address=(ip, 5), server=SimpleNamespace(server_port=8765), headers={k: v for k, v in (("Host", host), ("Origin", org)) if v})
    ok, O = routes_brand.on_this_pc, "http://127.0.0.1:8765"
    assert ok(req()) and ok(req(org=O), True) and ok(req(host="localhost:8765", org="http://localhost:8765"), True)
    assert not ok(req(), True)  # a POST without an Origin
    assert not ok(req(ip="100.64.0.7", org=O), True) and not ok(req(ip="100.64.0.7"))  # the phone link
    assert not ok(req(host="evil.example:8765")) and not ok(req(host="127.0.0.1:1")) and not ok(req(host=None))
    assert not ok(req(org="http://127.0.0.1:1"), True) and not ok(req(org="http://evil.example")) and not ok(req(org="null"), True)


if __name__ == "__main__":
    saved = os.environ.get("PATH", "")
    try:
        for n, f in list(globals().items()):
            if n.startswith("test_"): f(); print("ok", n)
    finally: os.environ["PATH"] = saved
    print("AI_ACCOUNTS_OK")
