"""Checks for Marketplace setup, sample detection and actual editor render progress."""
import _path  # noqa: F401  first: it finds the app
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch
import channels, pcsetup


def check_install_button():
    """The button may only run pip with our own package names, and must report what pip said when it fails."""
    for bad in ("pip:", "pip:evil", "pip:numpy", "pip:in_this_town;x", "winget:", "other"):
        try: pcsetup.run_fix(bad)
        except ValueError: continue
        raise AssertionError(f"accepted {bad!r}")
    calls = []
    def fake(cmd, **k):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 1, "Collecting numpy\n", "ERROR: No space left\nmore text\n")
    with patch("importlib.util.find_spec", return_value=None), patch.object(pcsetup.subprocess, "run", fake):
        pcsetup.run_fix("pip:explained3d")
        for _ in range(100):
            if pcsetup.FIXES["pip:explained3d"]["state"] != "running": break
            time.sleep(.03)
    assert calls[0][1:4] == ["-m", "pip", "install"] and calls[0][-3:] == ["numpy", "Pillow", "opencv-python-headless"], calls
    assert "--only-binary=:all:" in calls[0] and "pythonw" not in calls[0][0]
    assert pcsetup.FIXES.pop("pip:explained3d") == {"state": "fail", "log": "ERROR: No space left"}


def check_homebrew():
    """On a Mac with Homebrew the buttons run brew, only for our own programs. Without it, or on Linux, there is no button."""
    def on(plat, brew):
        return (patch.object(pcsetup.system, "PLATFORM", plat), patch.object(pcsetup.system, "mac_path"),
                patch.object(pcsetup.shutil, "which", lambda p: "/opt/homebrew/bin/brew" if p == "brew" and brew else None),
                patch.object(pcsetup, "claude_login", return_value=(False, "")), patch.object(channels, "find_program", return_value=""))
    def state(plat, brew):
        a, b, c, d, e = on(plat, brew)
        with a, b, c, d, e:
            s = pcsetup.setup_state()
            return s["brew"], [t["fix"] for t in s["tools"] if t["id"] != "login"], pcsetup.program_fix("blender"), pcsetup.program_fix("msedge")
    assert state("darwin", True) == (True, ["claude", "ffmpeg", "ytdlp"], "brew:blender", "")
    assert state("darwin", False) == (False, ["", "", ""], "", "")
    assert state("linux", True) == (None, ["", "", ""], "", "")
    ran = []
    def fake(cmd, **k):
        ran.append((cmd, k)); return subprocess.CompletedProcess(cmd, 1, "", "Error: No such keg\nmore text\n")
    a, b, c, d, e = on("darwin", True)
    with a, b, c, d, e, patch.object(pcsetup.subprocess, "run", fake):
        for bad in ("brew:", "brew:evil", "brew:msedge", "brew:--cask"):
            try: pcsetup.run_fix(bad)
            except ValueError: continue
            raise AssertionError(f"accepted {bad!r}")
        for step in ("ffmpeg", "ytdlp", "claude", "brew:blender", "brew:npx"):
            pcsetup.run_fix(step)
            for _ in range(100):
                if pcsetup.FIXES[step]["state"] != "running": break
                time.sleep(.03)
            assert pcsetup.FIXES.pop(step) == {"state": "fail", "log": "Error: No such keg"}
    assert [" ".join(cmd) for cmd, _ in ran] == ["brew install ffmpeg", "brew install yt-dlp", "brew install --cask claude-code",
                                                 "brew install blender", "brew install nodejs"], ran
    assert all(k["env"]["NONINTERACTIVE"] == "1" and k["stdin"] == subprocess.DEVNULL for _, k in ran)
    a, b, c, d, e = on("linux", True)
    with a, b, c, d, e:
        try: pcsetup.run_fix("ffmpeg")
        except ValueError as x: assert "sudo apt install" in str(x) or "by hand" in str(x)
        else: raise AssertionError("Linux ran an installer")


def main():
    check_install_button()
    check_homebrew()
    with patch.object(channels, "find_program", side_effect=lambda p: "" if p == "blender" else p), \
         patch("importlib.util.find_spec", side_effect=lambda m: None if m == "cv2" else True):
        checks = pcsetup.style_checks()
    assert len(checks) == 5
    assert checks["in_this_town"]["missing"] == ["blender"]
    assert checks["explained3d"]["packages"] == ["opencv-python-headless"]
    assert checks["tooncapers"]["missing"] == [] and checks["tooncapers"]["packages"]
    assert not checks["whyitworks"]["packages"] and checks["whyitworks"]["steps"] == []
    assert checks["explained3d"]["steps"][-1] == "pip:explained3d"
    with tempfile.TemporaryDirectory() as t:
        d = Path(t)
        c = dict(id="teststyle", layout="generic", cwd=t, commands={"test": "python render_test.py"})
        f = d / "_engine" / "sample" / "script_v1.md"
        assert not channels.sample_script(c)
        f.parent.mkdir(parents=True)
        f.touch()
        assert not channels.sample_script(c)
        f.write_text("Sample", encoding="utf-8")
        assert channels.sample_script(c) and not channels.sample_script({**c, "layout": "other"})
        (d / "render_test.py").write_text(
            "import time\nfrom pathlib import Path\nprint('frame 20/100',flush=True)\n"
            "for i in range(150):\n if Path('ok').exists():break\n time.sleep(.04)\n", encoding="utf-8")
        with patch.object(channels.config, "LOGS", t):
            run = channels.engine_cmd(c, "first", "test")
            try:
                for _ in range(100):
                    sample = channels.render_progress(run)
                    if sample and sample.get("n"): break
                    time.sleep(.04)
                assert (sample["n"], sample["of"]) == (20, 100)
            finally:
                (d / "ok").touch()
                for _ in range(100):
                    if run["code"] is not None: break
                    time.sleep(.03)
            assert run["code"] == 0 and channels.render_progress(run) is None
        for line in ("frame 23 of 80", "frame 101 (23/80)", "video.mp4: frame 23/80, 4 fps"):
            assert channels.FRAME_COUNT.findall(line) == [("23", "80")]
    check_python_on_path()
    print("STYLE_SETUP_OK")


def check_python_on_path():
    """Off Windows the app's .venv comes first on PATH, once, and a system Python changes nothing."""
    if os.name == "nt": return
    with patch.dict(os.environ, {"PATH": "/usr/bin:/v/bin:/bin"}), patch.object(sys, "prefix", "/v"), patch.object(sys, "base_prefix", "/usr"):
        pcsetup.fresh_path(); pcsetup.fresh_path()
        assert os.environ["PATH"] == "/v/bin:/usr/bin:/bin", os.environ["PATH"]
    with patch.dict(os.environ, {"PATH": "/usr/bin:/bin"}), patch.object(sys, "prefix", "/usr"), patch.object(sys, "base_prefix", "/usr"):
        pcsetup.fresh_path()
        assert os.environ["PATH"] == "/usr/bin:/bin"


if __name__ == "__main__":
    main()
