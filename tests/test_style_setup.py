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


def main():
    check_install_button()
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
