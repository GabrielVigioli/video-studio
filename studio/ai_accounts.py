"""ChatGPT (codex) and Google (gemini, or agy for now) on the user's own login: is it signed in, open its login, open it in a channel's folder.

The agent runs in a console window of its own with its own permissions; the app sends it no prompt and reads none of its
output. Nothing here reads a login file: only the CLI's own status command is asked, and its text never leaves this module.
gemini has no status command, so it is never run to ask: installed means "unknown". Its login is its first screen (or /auth).
Every command line is fixed (ARGS). The OpenRouter models of the in-app chat (providers.py) are not touched.
Windows only for now: elsewhere supported() is False and nothing runs.
"""
import config, system
import os, re, subprocess
from concurrent.futures import ThreadPoolExecutor

AGENTS = ("codex", "gemini", "agy")
ACTIONS = ("login", "open")
ARGS = {"codex": {"status": ["login", "status"], "login": ["login"], "open": []},
        "gemini": {"login": [], "open": []},  # no "status": never probed
        "agy": {"status": ["login", "--status"], "login": ["login"], "open": []}}
# what npm's codex.cmd / gemini.cmd runs, the first that exists; a .cmd itself needs cmd.exe
NPM_JS = {"codex": (("node_modules", "@openai", "codex", "bin", "codex.js"),),
          "gemini": (("node_modules", "@google", "gemini-cli", "dist", "index.js"),
                     ("node_modules", "@google", "gemini-cli", "bundle", "gemini.js"))}
PROBE_S = 8
SECRET_ENV = re.compile(r"KEY|TOKEN|SECRET|PASSW|PASSPHRASE|CREDENTIAL", re.I)
OUT = re.compile(r"\bnot\s+(?:currently\s+)?(?:logged|signed)[ -]in\b|\b(?:logged|signed)[ -]out\b|\bnot authenticated\b", re.I)
IN = {"codex": re.compile(r"^\W*logged in using chatgpt\b", re.I | re.M),  # "using an API key" is not the ChatGPT login
      "agy": re.compile(r"^\W*(?:you are |already )*(?:logged|signed)[ -]in\b(?!.*\bapi[ -]?key\b)", re.I | re.M)}


def supported(): return system.PLATFORM == "win32"


def _safe_dirs():
    """PATH without relative entries, network shares, the current folder and anything inside the app or a channel:
    a codex.exe or node.exe dropped in a project must never run."""
    real = lambda p: os.path.normcase(os.path.realpath(p))
    roots = [real(p) for p in (config.ROOT, config.VIDEOS, config.ENTREGAS, *(c["cwd"] for c in config.CHANNELS))]
    here, out = real(os.getcwd()), []
    for d in os.environ.get("PATH", "").split(os.pathsep):
        d = d.strip().strip('"')
        if not d or not os.path.isabs(d) or d.startswith(("\\\\", "//")): continue
        r = real(d)
        if r == here or any(r == x or r.startswith(x.rstrip(os.sep) + os.sep) for x in roots) or d in out: continue
        out.append(d)
    return out


def command(agent):
    """The argv that starts the agent, every path absolute, or None. Not shutil.which: on Windows it looks in the current folder first."""
    dirs = _safe_dirs()
    for d in dirs:
        exe = os.path.join(d, agent + ".exe")
        if os.path.isfile(exe): return [exe]
        if agent in NPM_JS and os.path.isfile(os.path.join(d, agent + ".cmd")):
            js = next((j for j in (os.path.join(d, *p) for p in NPM_JS[agent]) if os.path.isfile(j)), None)
            node = next((n for n in (os.path.join(x, "node.exe") for x in (d, *dirs)) if os.path.isfile(n)), None)
            if node and js: return [node, js]
    return None


def clean_env():
    """This process's environment without any key or token (the app loads keys.json into it) and with the safe PATH."""
    saved = set(config.load_keys())
    return {k: v for k, v in os.environ.items() if k not in saved and not SECRET_ENV.search(k)} | {"PATH": os.pathsep.join(_safe_dirs())}


def _kill_tree(proc):
    """node starts the real codex.exe, so killing only node would leave that one running."""
    exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "taskkill.exe")
    try: subprocess.run([exe, "/PID", str(proc.pid), "/T", "/F"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL, timeout=5, creationflags=system.NOWIN)
    except (OSError, subprocess.SubprocessError): pass


def read_status(agent, code, text):
    """What the status command said. Anything not plainly one or the other is "unknown", never "connected"."""
    if OUT.search(text): return "signed_out"
    return "connected" if code == 0 and IN[agent].search(text) else "unknown"


def status(agent):
    argv = command(agent)
    if not argv: return {"installed": False, "status": "missing"}
    said = "unknown"
    if "status" not in ARGS[agent]: return {"installed": True, "status": said}
    try:
        p = subprocess.Popen(argv + ARGS[agent]["status"], cwd=os.path.expanduser("~"), env=clean_env(), shell=False,
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, encoding="utf-8", errors="replace", creationflags=system.NOWIN)
        # not subprocess.run: on Windows its timeout waits again, with no limit, for a grandchild that holds the pipe
        try:
            text = p.communicate(timeout=PROBE_S)[0] or ""
            said = read_status(agent, p.returncode, text)
        except subprocess.TimeoutExpired: _kill_tree(p)
    except OSError: pass
    return {"installed": True, "status": said}


def accounts():
    """{agent: {installed, status}}, all asked at once."""
    if not supported(): return {a: {"installed": False, "status": "unknown"} for a in AGENTS}
    with ThreadPoolExecutor(len(AGENTS)) as ex: return dict(zip(AGENTS, ex.map(status, AGENTS)))


def launch(agent, action, cwd=None):
    """Open the agent's login, or the agent itself in cwd, in a new console. LookupError: not installed; OSError: did not start."""
    if agent not in AGENTS or action not in ACTIONS: raise ValueError("unknown agent or action")
    if not supported(): raise NotImplementedError
    argv = command(agent)
    if not argv: raise LookupError(agent)
    subprocess.Popen(argv + ARGS[agent][action], cwd=cwd or os.path.expanduser("~"), env=clean_env(), shell=False,
                     creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
