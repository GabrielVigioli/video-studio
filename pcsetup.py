"""The Setup page: what this PC needs (programs, login, keys) and the button that installs each missing piece.
"""
import config, channels, sessions
import json, os, shutil, subprocess, threading, time


def fresh_path():
    """Adds the PATH saved in the registry: started by the installer, the app inherits the PATH from before the
    installer added Claude Code and ffmpeg. Child processes (claude, ffmpeg) get it too."""
    if os.name != "nt": return
    import winreg
    parts = [os.environ.get("PATH", "")]
    for root, key in ((winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                      (winreg.HKEY_CURRENT_USER, "Environment")):
        try:
            with winreg.OpenKey(root, key) as k: parts.append(os.path.expandvars(winreg.QueryValueEx(k, "Path")[0]))
        except OSError: pass
    parts += [os.path.expanduser(r"~\.local\bin"), os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Links")]
    os.environ["PATH"] = os.pathsep.join(dict.fromkeys(d for p in parts for d in p.split(os.pathsep) if d))  # called again after each install: no repeats


# ---------- Configuração: what this PC needs, with a button for each missing piece ----------
AUTH = {"at": 0.0, "v": (False, "")}  # `claude auth status`, asked at most every 30 s
FIXES = {}  # deps.ps1 step -> {"state": "running" | "ok" | "fail", "log": its failure line}
FIX_STEPS = ("ffmpeg", "ytdlp", "claude", "login")  # the installer's own steps (installer/deps.ps1), run again from the page
# plus "winget:<id>" for a package of PROGRAMS, so a channel's own program installs from the page too


def claude_login():
    """(logged in, account email) of Claude Code on this PC."""
    if time.time() - AUTH["at"] < 30: return AUTH["v"]
    v = (False, "")
    if shutil.which("claude"):
        try:
            p = subprocess.run([sessions.claude_exe(), "auth", "status", "--json"], capture_output=True, text=True, timeout=20, creationflags=sessions.NOWIN)
            j = json.loads(p.stdout or "{}"); v = (bool(j.get("loggedIn")), str(j.get("email") or ""))
        except (OSError, ValueError, subprocess.TimeoutExpired): pass
    AUTH.update(at=time.time(), v=v)
    return v


def run_fix(step):
    """One installer step in the background; the page polls FIXES. "login" only opens Claude's login window."""
    pkg = step[7:] if step.startswith("winget:") else ""
    if step not in FIX_STEPS and pkg not in {h["winget"] for h in channels.PROGRAMS.values() if h.get("winget")}: raise ValueError("unknown step")
    if (FIXES.get(step) or {}).get("state") == "running": return
    FIXES[step] = {"state": "running", "log": ""}
    cmd = (["winget", "install", "-e", "--id", pkg, "--silent", "--accept-package-agreements", "--accept-source-agreements", "--disable-interactivity"] if pkg
           else ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", os.path.join(config.ROOT, "installer", "deps.ps1"), "-Step", step])
    def go():
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=1800, creationflags=sessions.NOWIN)
            ok, out = p.returncode == 0, p.stdout + p.stderr
        except Exception as e: ok, out = False, f"{type(e).__name__}: {e}"  # any error ends the step, or its button spins forever
        fresh_path(); AUTH["at"] = 0
        fail = [l for l in out.splitlines() if "FAILED" in l]
        FIXES[step] = {"state": "ok" if ok else "fail", "log": (fail[-1] if fail else out.strip()[-300:]) if not ok else ""}
    threading.Thread(target=go, daemon=True).start()


def setup_state():
    """The Configuração page: the app's own tools, Claude's login and what each channel needs (programs, API keys)."""
    have = lambda *p: all(shutil.which(x) for x in p)
    login, email = claude_login()
    tools = [{"id": "claude", "ok": have("claude"), "fix": "claude", "need": True},
             {"id": "login", "ok": login, "fix": "login", "need": True, "who": email},
             {"id": "ffmpeg", "ok": have("ffmpeg", "ffprobe"), "fix": "ffmpeg", "need": True},
             {"id": "ytdlp", "ok": have("yt-dlp"), "fix": "ytdlp", "need": False}]
    saved, chans = config.load_keys(), []
    for c in config.CHANNELS:
        n = channels.needs_of(c) if os.path.isdir(c["cwd"]) else None
        if n and (n["programs"] or n["env"]):
            progs = []
            for p in n["programs"]:
                at, h = channels.find_program(p), channels.PROGRAMS.get(p, {})
                progs.append({"name": p, "ok": bool(at), "at": at if at and not shutil.which(p) else "",  # found outside PATH: say where
                              "fix": h.get("fix") or (f"winget:{h['winget']}" if h.get("winget") else ""), "url": h.get("url", "")})
            chans.append({"id": c["id"], "name": c["name"], "programs": progs, "readme": bool(engine_readme(c)),
                          "keys": [{"name": e, "ok": bool(os.environ.get(e)), "saved": e in saved} for e in n["env"]]})
    return {"tools": tools, "channels": chans, "fixes": FIXES, "ok": all(t["ok"] for t in tools if t["need"]), "winget": have("winget")}


def engine_readme(c):
    """The channel engine's README (how to install what it needs), or ""."""
    for f in ("README.md", os.path.join("_engine", "README.md"), os.path.join("engine", "README.md")):
        if os.path.isfile(os.path.join(c["cwd"], f)): return os.path.join(c["cwd"], f)
    return ""


def key_names():
    """Every API key name some channel declares: the only names the page may set."""
    return {e for c in config.CHANNELS if os.path.isdir(c["cwd"]) for e in channels.needs_of(c)["env"]}
