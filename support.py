"""Help after the install: the notice of a new version, the error log, the text the user sends when asking for help,
and the .ssengine file opened with a double click.
"""
import config, pcsetup, sessions, system
import ctypes, getpass, json, logging, logging.handlers, os, platform, re, sys, threading, time, traceback, urllib.request

# ---------- a new version ----------
PROJECT = "https://github.com/GabrielVigioli/video-studio"
LATEST = "https://api.github.com/repos/GabrielVigioli/video-studio/releases/latest"
CHECK_EVERY = 6 * 3600
_latest = {"at": 0.0, "tag": ""}


def numbers(version):
    """"v1.4.0" -> (1, 4, 0); () when it is not a version."""
    m = re.fullmatch(r"v?(\d{1,4})\.(\d{1,4})(?:\.(\d{1,4}))?", version.strip())
    return tuple(int(n or 0) for n in m.groups()) if m else ()


def new_version():
    """The version on GitHub when it is newer than this one, or "". Asks at most every 6 h; offline it stays quiet.
    The request carries nothing about the user or this PC."""
    if time.time() - _latest["at"] > CHECK_EVERY:
        _latest["at"] = time.time()
        try:
            ask = urllib.request.Request(LATEST, headers={"User-Agent": "VideoStudio", "Accept": "application/vnd.github+json"})
            with urllib.request.urlopen(ask, timeout=8) as r: _latest["tag"] = str(json.loads(r.read(1 << 20)).get("tag_name") or "")
        except (OSError, ValueError, AttributeError): pass
    found = numbers(_latest["tag"])
    return ".".join(map(str, found)) if found > numbers(config.VERSION) else ""


# ---------- the store's prices ----------
_prices = {"at": 0.0, "sales": {}}


def store_prices():
    """{"style": "US$ 25", "bundle": "US$ 59"} as the store shows them in this country, or {} offline or while nothing is for sale."""
    if config.STORE_URL and time.time() - _prices["at"] > CHECK_EVERY:
        try:
            ask = urllib.request.Request(config.STORE_URL + "/api/config", headers={"User-Agent": "VideoStudio"})
            with urllib.request.urlopen(ask, timeout=8) as r: _prices.update(at=time.time(), sales=json.loads(r.read(1 << 20)).get("sales") or {})
        except (OSError, ValueError, AttributeError): pass
    return price_labels(_prices["sales"])


def price_labels(sales):
    reais = sales.get("country") == "BR" and sales.get("pricesBRL")
    shown = {k: str(v) for k, v in (reais or sales.get("prices") or {}).items() if re.fullmatch(r"\d{1,5}(\.\d\d)?", str(v))}
    return {k: "R$ " + v.replace(".", ",") if reais else "US$ " + v for k, v in shown.items()}


# ---------- the error log ----------
log = logging.getLogger("videostudio")
log.propagate = False


def log_file(): return os.path.join(config.LOGS, "app.log")


def start_log():
    """The app runs without a console, so an error nobody catches would leave no trace."""
    os.makedirs(config.LOGS, exist_ok=True)
    out = logging.handlers.RotatingFileHandler(log_file(), maxBytes=512_000, backupCount=1, encoding="utf-8")
    out.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    log.addHandler(out)
    sys.excepthook = lambda kind, e, tb: log_error("app", e)
    threading.excepthook = lambda a: a.exc_type is SystemExit or log_error(f"thread {a.thread.name if a.thread else ''}", a.exc_value)


def log_error(where, e):
    log.error("%s: %s", where, "".join(traceback.format_exception(e)).strip())


# ---------- the text for a support request ----------
def without_private_data(text):
    """Takes out what identifies the user or opens an account: keys, e-mails, links' secrets, the user and PC names."""
    secrets = [*config.load_keys().values(), (config.REMOTE or {}).get("token"), (config.REMOTE or {}).get("ntfy")]
    for s in secrets:
        if s: text = text.replace(s, "<key>")
    text = re.sub(r"\b(?:sk|rk|pk|whsec|sb|ghp|gho|xox[a-z]|AIza)[-_A-Za-z0-9]{12,}", "<key>", text)
    text = re.sub(r"(?i)(bearer|token|key|secret|password|authorization)(\W{1,4}(?:basic |bearer )?)[^\s\"',;&]{8,}", r"\1\2<key>", text)
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "<email>", text)
    ours = {skill for skill, _, _ in pcsetup.STYLES.values()}  # the store's styles are no secret, and support needs their names
    for c in config.CHANNELS:  # a traceback may carry a channel's folder or name
        if c.get("skill") in ours: continue
        for name in (c.get("name"), c.get("id")):
            if name and len(name) > 2: text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", "<channel>", text, flags=re.I)
    home = os.path.expanduser("~")
    for path in (home, home.replace("\\", "/"), home.replace("\\", "\\\\")): text = re.sub(re.escape(path), "~", text, flags=re.I)
    for name in (getpass.getuser(), platform.node()):
        if len(name) > 2: text = re.sub(rf"\b{re.escape(name)}\b", "<user>", text, flags=re.I)
    return text


def last_lines(path, n):
    try:
        with open(path, encoding="utf-8", errors="replace") as f: return [l.rstrip() for l in f][-n:]
    except OSError: return []


def diagnostic():
    """Plain text, in English for whoever answers. Counts channels and hides their names; no conversation is read.
    An episode's name can still show in an error, so the page says to read the text before sending it."""
    state = pcsetup.setup_state()
    mark = lambda ok: "ok" if ok else "MISSING"
    lines = [f"Video Studio {config.VERSION}", f"{platform.platform()} · Python {platform.python_version()} · {config.load_prefs()['lang']}",
             f"Channels: {len(config.CHANNELS)}", "", "Programs"]
    lines += [f"- {t['id']}: {mark(t['ok'])}" for t in state["tools"]]
    lines += ["", "Styles"]
    lines += [f"- {k}: {mark(False) + ' ' + ', '.join(s['missing'] + s['packages']) if s['missing'] or s['packages'] else 'ok'}" for k, s in state["styles"].items()]
    failed = [f"- {step}: {f['log']}" for step, f in state["fixes"].items() if f["state"] == "fail"]
    failed += ["- setup: " + l for l in last_lines(os.path.join(config.LOGS, "install.log"), 400) if "FAILED" in l][-5:]
    if failed: lines += ["", "Failed installs", *failed]
    lines += ["", "Last errors", *(last_lines(log_file(), 60) or ["none"])]
    return without_private_data("\n".join(lines))


# ---------- a .ssengine opened from the Explorer ----------
OPENED = {"path": ""}  # the pack waiting for the page, which checks it and asks before it installs anything


def on_this_pc(path):
    """False for \\\\server\\share: opening one sends the Windows login to that server."""
    return not path.replace("/", "\\").startswith("\\\\")


def pack_argument(args):
    """The .ssengine among the command-line arguments, or ""."""
    return next((os.path.abspath(a) for a in args if a.lower().endswith(".ssengine") and on_this_pc(a) and os.path.isfile(a)), "")


def open_pack(path):
    """Hands a pack to the page. The page imports it like a file the user picked: signature, details, then a yes."""
    if not path.lower().endswith(".ssengine") or not os.path.isabs(path) or not on_this_pc(path) or not os.path.isfile(path): return False
    OPENED["path"] = path
    sessions.bus.emit(False, ev="open_pack")
    return True


def hand_to_running_app(port, path):
    """The app is already open: it takes the file and comes to the front. False when something else owns the port."""
    if system.PLATFORM == "win32": ctypes.windll.user32.AllowSetForegroundWindow(-1)  # this process has the click, the other one the window
    ask = urllib.request.Request(f"http://127.0.0.1:{port}/api/open_app", json.dumps({"pack": path}).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(ask, timeout=10) as r: return json.loads(r.read(4096)).get("app") == "Video Studio"
    except (OSError, ValueError, AttributeError): return False


def show_window():
    webview = sys.modules.get("webview")  # absent with --browser
    for w in webview.windows if webview else []:
        try:
            w.show()
            if system.PLATFORM == "win32": raise_window(w.native.Handle.ToInt64())
        except Exception as e: log_error("window", e)


def raise_window(hwnd):
    """Topmost for a moment: Windows raises a window only this way when another program has the focus.
    Not pywebview's on_top: it holds Python's lock while it waits for the window's thread, which may need that lock, and the app freezes."""
    user32 = ctypes.WinDLL("user32")
    user32.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p] + [ctypes.c_int] * 4 + [ctypes.c_uint]
    if user32.IsIconic(ctypes.c_void_p(hwnd)): user32.ShowWindow(ctypes.c_void_p(hwnd), 9)  # SW_RESTORE
    for after in (-1, -2):  # HWND_TOPMOST, HWND_NOTOPMOST
        user32.SetWindowPos(hwnd, after, 0, 0, 0, 0, 0x0003)  # keep size and place
