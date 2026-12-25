"""The Setup page: what this PC needs (programs, login, keys) and the button that installs each missing piece.
"""
import config, channels, sessions, system
import contextlib, importlib.util, json, os, shutil, site, subprocess, sys, threading, time


def fresh_path():
    """Adds the PATH saved in the registry: started by the installer, the app inherits the PATH from before the
    installer added Claude Code and ffmpeg. Child processes (claude, ffmpeg) get it too.
    macOS and Linux: puts the app's own .venv first, so the `python` that engines and skills tell Claude to run exists
    (a Mac only has `python3`) and has the packages install.sh put there."""
    if os.name != "nt":
        if sys.prefix != sys.base_prefix:  # in a venv; a system Python's folder is on PATH already
            first = os.path.join(sys.prefix, "bin")
            os.environ["PATH"] = os.pathsep.join([first, *(d for d in os.environ.get("PATH", "").split(os.pathsep) if d and d != first)])
        return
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
# plus "winget:<id>" for a package of PROGRAMS, so a channel's own program installs from the page too,
# "brew:<program>" for the same programs on a Mac with Homebrew,
# and "pip:<style>" for the Python packages a shipped style still lacks
BREW_STEPS = {"ffmpeg": "ffmpeg", "ytdlp": "yt-dlp", "claude": "claude"}  # FIX_STEPS that Homebrew does on a Mac -> system.install_hint name
INSTALLING = threading.Lock()  # one installer at a time: winget and pip both fail when two copies run together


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


def app_python():
    """The console Python next to the app's own one: the same that runs the engines (channels.engine_args)."""
    exe = os.path.join(os.path.dirname(sys.executable), "python.exe")
    return exe if os.name == "nt" and os.path.isfile(exe) else sys.executable


def pip_cmd(style):
    """Installs what the style lacks. The names come from STYLES, never from a pack; ready-made wheels only,
    so nothing is compiled and no package script runs on this PC."""
    user = [] if sys.prefix != sys.base_prefix else ["--user"]  # a venv has no user folder
    return [app_python(), "-m", "pip", "install", *user, "--only-binary=:all:", "--disable-pip-version-check", "--no-input",
            *style_checks()[style]["packages"]]


def see_new_packages():
    """The first --user install creates a folder Python only looks at when it starts."""
    folder = site.getusersitepackages()
    if os.path.isdir(folder) and folder not in sys.path: site.addsitedir(folder)
    importlib.invalidate_caches()


def has_brew():
    return system.PLATFORM == "darwin" and bool(shutil.which("brew"))


def brew_cmd(step):
    """The Homebrew command of a step on a Mac that has it, else []. The program comes from our own lists, never from a pack."""
    name = step[5:] if step.startswith("brew:") else ""
    program = BREW_STEPS.get(step) or (name if channels.PROGRAMS.get(name, {}).get("winget") else "")
    return system.install_hint(program).split() if program and has_brew() else []


def run_fix(step):
    """One installer step in the background; the page polls FIXES. "login" only opens Claude's login window."""
    style = step[4:] if step.startswith("pip:") else ""
    pkg = step[7:] if step.startswith("winget:") else ""
    brew = brew_cmd(step)
    if not brew and step not in FIX_STEPS and style not in STYLES and pkg not in {h["winget"] for h in channels.PROGRAMS.values() if h.get("winget")}: raise ValueError("unknown step")
    if system.PLATFORM != "win32" and step == "login":  # macOS/Linux: Claude's login in a terminal window, the browser opens on claude.ai
        system.new_console([sessions.claude_exe(), "auth", "login", "--claudeai"], "Claude login", os.path.expanduser("~"))
        FIXES[step] = {"state": "ok", "log": ""}; AUTH["at"] = 0
        return
    if system.PLATFORM != "win32" and not style and not brew: raise ValueError("install it by hand: " + (system.install_hint(pkg and next((k for k, h in channels.PROGRAMS.items() if h.get("winget") == pkg), "")) or step))  # the buttons run winget and deps.ps1
    if (FIXES.get(step) or {}).get("state") == "running": return
    FIXES[step] = {"state": "running", "log": ""}
    cmd = (brew if brew else pip_cmd(style) if style else ["winget", "install", "-e", "--id", pkg, "--source", "winget", "--silent", "--accept-package-agreements", "--accept-source-agreements", "--disable-interactivity"] if pkg
           else ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", os.path.join(config.ROOT, "installer", "deps.ps1"), "-Step", step])
    quiet = {"stdin": subprocess.DEVNULL, "env": {**os.environ, "NONINTERACTIVE": "1"}} if brew else {}  # Homebrew never waits for an answer nobody sees
    def go():
        try:
            with INSTALLING if step != "login" else contextlib.nullcontext():
                p = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=1800, creationflags=sessions.NOWIN, **quiet)
            ok, out = p.returncode == 0, p.stdout + p.stderr
        except Exception as e: ok, out = False, f"{type(e).__name__}: {e}"  # any error ends the step, or its button spins forever
        fresh_path(); system.mac_path(); see_new_packages(); AUTH["at"] = 0
        fail = [l for l in out.splitlines() if "FAILED" in l or l.startswith(("ERROR:", "Error:"))]  # pip, Homebrew
        FIXES[step] = {"state": "ok" if ok else "fail", "log": (fail[-1] if fail else out.strip()[-300:]) if not ok else ""}
    threading.Thread(target=go, daemon=True).start()


# Programs and Python imports used by the five shipped styles. Only probe known
# names, never import code or run installation instructions supplied by a pack.
STYLES = {
    "in_this_town": ("vs-in-this-town", "blender", ()),
    "explained3d": ("vs-explained3d-video", "blender", ("numpy", "PIL", "cv2")),
    "tooncapers": ("vs-tooncapers-video", "", ("numpy", "PIL", "moderngl", "cv2", "kokoro_onnx", "faster_whisper")),
    "tooncomedy": ("vs-tooncomedy-video", "msedge", ("numpy", "PIL", "playwright", "soundfile", "faster_whisper")),
    "whyitworks": ("vs-whyitworks-video", "msedge", ("numpy", "PIL", "playwright", "soundfile", "faster_whisper")),
}
PACKAGES = {"PIL": "Pillow", "cv2": "opencv-python-headless", "kokoro_onnx": "kokoro-onnx", "faster_whisper": "faster-whisper"}


def style_checks():
    importlib.invalidate_caches()
    have = {m: importlib.util.find_spec(m) is not None for _, _, mods in STYLES.values() for m in mods}
    programs = {p: bool(channels.find_program(p)) for p in ("blender", "msedge", "ffmpeg", "ffprobe")}
    checks = {}
    for key, (skill, tool, mods) in STYLES.items():
        missing = [p for p in (tool, "ffmpeg", "ffprobe") if p and not programs[p]]
        packages = [PACKAGES.get(m, m) for m in mods if not have[m]]
        steps = [program_fix(p) for p in missing] + ([f"pip:{key}"] if packages else [])
        checks[key] = {"skill": skill, "missing": missing, "packages": packages, "steps": list(dict.fromkeys(s for s in steps if s))}
    return checks


def program_fix(name):
    """The run_fix step that installs this program, or "" (on Linux, or a Mac without Homebrew, the page shows a command instead)."""
    h = channels.PROGRAMS.get(name, {})
    if has_brew(): return h.get("fix") or ("brew:" + name if h.get("winget") else "")
    if system.PLATFORM != "win32": return ""
    return h.get("fix") or (f"winget:{h['winget']}" if h.get("winget") else "")


def setup_state():
    """The Configuração page: the app's own tools, Claude's login and what each channel needs (programs, API keys)."""
    system.mac_path()  # Homebrew installed while the app was open
    have = lambda *p: all(shutil.which(x) for x in p)
    login, email = claude_login()
    win = system.PLATFORM == "win32"
    button = win or has_brew()  # without one the page shows the brew/apt command (hint) instead
    tools = [{"id": "claude", "ok": have("claude"), "fix": "claude" if button else "", "need": True, "hint": system.install_hint("claude")},
             {"id": "login", "ok": login, "fix": "login", "need": True, "who": email},
             {"id": "ffmpeg", "ok": have("ffmpeg", "ffprobe"), "fix": "ffmpeg" if button else "", "need": True, "hint": system.install_hint("ffmpeg")},
             {"id": "ytdlp", "ok": have("yt-dlp"), "fix": "ytdlp" if button else "", "need": False, "hint": system.install_hint("yt-dlp")}]
    saved, chans, styles = config.load_keys(), [], style_checks()
    for c in config.CHANNELS:
        n = channels.needs_of(c) if os.path.isdir(c["cwd"]) else None
        style_id = next((k for k, s in styles.items() if s["skill"] == c.get("skill")), "")
        style = styles.get(style_id)
        if n and (n["programs"] or n["env"] or style):
            progs = []
            if style and style["packages"]:
                exe = os.path.basename(sys.executable).lower()
                py = "py -%s.%s" % sys.version_info[:2] if win and exe in ("python.exe", "pythonw.exe") else "python3"
                progs.append({"name": "Python · " + ", ".join(style["packages"]), "ok": False,
                              "fix": f"pip:{style_id}", "hint": py + " -m pip install " + " ".join(style["packages"])})
            for p in dict.fromkeys([*n["programs"], *(style["missing"] if style else [])]):
                at, h = channels.find_program(p), channels.PROGRAMS.get(p, {})
                progs.append({"name": p, "ok": bool(at), "at": at if at and not shutil.which(p) else "",  # found outside PATH: say where
                              "fix": program_fix(p), "url": h.get("url", ""), **({"hint": system.install_hint(p)} if system.install_hint(p) else {})})
            chans.append({"id": c["id"], "name": c["name"], "programs": progs, "readme": bool(engine_readme(c)),
                          "keys": [{"name": e, "ok": bool(os.environ.get(e)), "saved": e in saved} for e in n["env"]]})
    return {"tools": tools, "channels": chans, "styles": styles, "fixes": FIXES,
            "ok": all(t["ok"] for t in tools if t["need"]), "winget": not win or have("winget"),
            "brew": has_brew() if system.PLATFORM == "darwin" else None}  # None: not a Mac


def engine_readme(c):
    """The channel engine's README (how to install what it needs), or ""."""
    for f in ("README.md", os.path.join("_engine", "README.md"), os.path.join("engine", "README.md")):
        if os.path.isfile(os.path.join(c["cwd"], f)): return os.path.join(c["cwd"], f)
    return ""


def key_names():
    """Every API key name some channel declares: the only names the page may set."""
    return {e for c in config.CHANNELS if os.path.isdir(c["cwd"]) for e in channels.needs_of(c)["env"]}
