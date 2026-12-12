"""The few things that differ between Windows and macOS: opening files, the trash, a terminal window, PATH, the OS language.

Imports nothing of the app, so every module can. Windows behaviour is unchanged; macOS is the new branch; any other OS
(Linux) gets the plain POSIX fallback so the tests and `python app.py --browser` still run there.
"""
import glob, os, shlex, shutil, subprocess, sys, tempfile

IS_WIN = os.name == "nt"
IS_MAC = sys.platform == "darwin"
FROZEN = bool(getattr(sys, "frozen", False))  # inside the PyInstaller .app
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)       # 0 off Windows: Popen accepts creationflags=0 everywhere
NEWCON = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
NAME = "Video Studio"


def data_dir(root):
    """Where user data lives (channels, videos, logs, keys). Next to the code, as always, except inside the macOS .app:
    a signed bundle must not be written to, so it uses ~/Library/Application Support/Video Studio. VS_DATA overrides both."""
    if os.environ.get("VS_DATA"): return os.path.abspath(os.path.expanduser(os.environ["VS_DATA"]))
    if IS_MAC and FROZEN: return os.path.join(os.path.expanduser("~/Library/Application Support"), NAME)
    return root


def open_path(p):
    """Open a file or folder with the OS's default program."""
    if IS_WIN: os.startfile(p)
    else: subprocess.Popen(["open" if IS_MAC else "xdg-open", p])


def reveal(p):
    """Show a file selected in Explorer / Finder."""
    if IS_WIN: subprocess.Popen(f'explorer /select,"{os.path.normpath(p)}"')
    elif IS_MAC: subprocess.Popen(["open", "-R", p])
    else: subprocess.Popen(["xdg-open", os.path.dirname(p)])


def recycle(p):
    """Send a folder to the Recycle Bin / Trash (the user can restore it), never a plain delete. Raises OSError if it did not go."""
    if IS_WIN:
        import ctypes
        from ctypes import wintypes
        class Op(ctypes.Structure):  # SHFILEOPSTRUCTW
            _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR), ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_uint16),
                        ("fAnyOperationsAborted", wintypes.BOOL), ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]
        # FO_DELETE with ALLOWUNDO | NOCONFIRMATION | SILENT | NOERRORUI | WANTNUKEWARNING; pFrom ends with a double NUL
        op = Op(None, 3, os.path.abspath(p) + "\0", None, 0x40 | 0x10 | 0x4 | 0x400 | 0x4000)
        r = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
        if r or op.fAnyOperationsAborted or os.path.exists(p): raise OSError(r or 1, "not sent to the Recycle Bin", p)
    elif IS_MAC:
        try:  # NSFileManager's trash: needs no Automation permission, which a signed app would have to ask for
            from Foundation import NSFileManager, NSURL
            ok, _, err = NSFileManager.defaultManager().trashItemAtURL_resultingItemURL_error_(NSURL.fileURLWithPath_(os.path.abspath(p)), None, None)
            if ok and not os.path.exists(p): return
            raise OSError(1, "not sent to the Trash: " + str(err and err.localizedDescription()), p)
        except ImportError: pass  # no pyobjc (it comes with pywebview): Finder's own delete, which may ask for permission
        r = subprocess.run(["osascript", "-e", "on run argv", "-e", 'tell application "Finder" to delete (POSIX file (item 1 of argv) as alias)', "-e", "end run", os.path.abspath(p)],
                           capture_output=True, text=True, timeout=60)
        if r.returncode or os.path.exists(p): raise OSError(r.returncode or 1, "not sent to the Trash: " + r.stderr.strip(), p)
    else: raise OSError(1, "no trash on this OS", p)


def os_lang():
    """pt / es / en from the OS's own language."""
    try:
        if IS_WIN:
            import ctypes
            return {0x16: "pt", 0x0A: "es"}.get(ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF, "en")
        tag = ""
        if IS_MAC:
            out = subprocess.run(["defaults", "read", "-g", "AppleLanguages"], capture_output=True, text=True, timeout=5).stdout
            tag = next((l.strip(' ",()\t') for l in out.splitlines() if l.strip(' ",()\t')), "")
        tag = tag or os.environ.get("LC_ALL") or os.environ.get("LANG") or ""
        return {"pt": "pt", "es": "es"}.get(tag.lower()[:2], "en")
    except (AttributeError, OSError, subprocess.SubprocessError): return "en"


MAC_BIN = ("/opt/homebrew/bin", "/opt/homebrew/sbin", "/usr/local/bin", "/usr/local/sbin", "~/.local/bin", "~/.claude/local")


def fresh_path():
    """Windows: add the PATH saved in the registry (the app was started before the installer added Claude Code and ffmpeg).
    macOS: an app opened from Finder gets a bare PATH (/usr/bin:/bin...), so add Homebrew's and Claude Code's folders."""
    if IS_WIN:
        import winreg
        parts = [os.environ.get("PATH", "")]
        for root, key in ((winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                          (winreg.HKEY_CURRENT_USER, "Environment")):
            try:
                with winreg.OpenKey(root, key) as k: parts.append(os.path.expandvars(winreg.QueryValueEx(k, "Path")[0]))
            except OSError: pass
        parts += [os.path.expanduser(r"~\.local\bin"), os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Links")]
    elif IS_MAC:
        parts = [os.environ.get("PATH", "")] + [os.path.expanduser(d) for d in MAC_BIN]
        if FROZEN and os.path.isfile(os.path.join(engine_venv(), "bin", "python")):  # the app's own engine Python goes first
            parts.insert(0, os.path.join(engine_venv(), "bin"))
    else: return
    os.environ["PATH"] = os.pathsep.join(dict.fromkeys(d for p in parts for d in p.split(os.pathsep) if d))  # called again after each install: no repeats
    if IS_MAC: python_shim()


def engine_venv():
    """Inside the macOS .app: the private Python environment the engines run in (made by the Setup page's "pyenv" step,
    with playwright in it). The .app's own Python is frozen and the system's has no playwright."""
    return os.path.join(data_dir(os.path.dirname(os.path.abspath(__file__))), "engine-python")


def engine_venv_ready():
    v = engine_venv()
    return os.path.isfile(os.path.join(v, "bin", "python")) and bool(glob.glob(os.path.join(v, "lib", "python3*", "site-packages", "playwright")))


def python_shim():
    """macOS ships `python3` only, but the engines and skills tell Claude to run `python`. Give it one: a symlink in
    <data>/bin, put first on PATH (children inherit it, Claude Code included). Does nothing when `python` already exists."""
    if shutil.which("python") or not (py := shutil.which("python3")): return
    d = os.path.join(data_dir(os.path.dirname(os.path.abspath(__file__))), "bin")
    try:
        os.makedirs(d, exist_ok=True)
        link = os.path.join(d, "python")
        if not os.path.lexists(link): os.symlink(py, link)
        os.environ["PATH"] = d + os.pathsep + os.environ["PATH"]
    except OSError: pass


def real_python():
    """A python to run engine commands with. Normally this one; inside the .app sys.executable is the app itself, so use the
    engine environment (engine_venv), else the system's."""
    if not FROZEN: return sys.executable
    if os.path.isfile(v := os.path.join(engine_venv(), "bin", "python")): return v
    return next((w for n in ("python3", "python") if (w := shutil.which(n))), "python3")


def terminal(script, cwd=None):
    """Run a shell script in a new, visible terminal window (the user can watch it and type in it)."""
    if IS_WIN: raise NotImplementedError("Windows opens its own consoles")
    if not IS_MAC: return subprocess.Popen(["x-terminal-emulator", "-e", "bash", "-lc", script], cwd=cwd)
    # a .command file opened in Terminal: no Apple Events, so a signed app needs no Automation permission. It deletes itself.
    fd, f = tempfile.mkstemp(prefix="videostudio-", suffix=".command")
    with os.fdopen(fd, "w") as fh: fh.write('#!/bin/bash\nrm -f "$0"\n' + (f"cd {shlex.quote(cwd)} || exit 1\n" if cwd else "") + script + "\n")
    os.chmod(f, 0o700)
    return subprocess.Popen(["open", "-a", "Terminal", f])


def alert(text, title=NAME):
    """A blocking error box, before the window exists."""
    if IS_WIN:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, text, title, 0x10)
    elif IS_MAC:
        q = lambda s: s.replace("\\", "\\\\").replace('"', '\\"')
        subprocess.run(["osascript", "-e", f'display dialog "{q(text)}" with title "{q(title)}" buttons {{"OK"}} default button 1 with icon stop'], capture_output=True)
    else: print(f"{title}: {text}", file=sys.stderr)


def kill_program(name):
    """Stop every running copy of a program by name (Blender)."""
    if IS_WIN: subprocess.run(["taskkill", "/IM", name + ".exe", "/F"], capture_output=True, creationflags=NOWIN)
    else: subprocess.run(["pkill", "-x", name.capitalize() if IS_MAC else name], capture_output=True)  # macOS: the process is "Blender"
