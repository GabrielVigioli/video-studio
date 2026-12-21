"""Make ui/gallery/starter-demo.mp4: the first-run sample, a real Short rendered by the bundled Starter 3D engine.

  python installer/starter_demo.py

Works offline on a temporary copy of examples/starter/engine, so the repo only gains the finished video.
Windows only (it speaks with a local English SAPI voice). Needs ffmpeg, ffprobe, Microsoft Edge and playwright.
"""
import importlib.util, json, os, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = os.path.join(ROOT, "examples", "starter", "engine")
DST = os.path.join(ROOT, "ui", "gallery", "starter-demo.mp4")
EP = "starter_demo"
W, H, MAX_BYTES = 540, 960, 2_000_000
SHORTEST, LONGEST = 9.0, 12.0
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)

SCRIPT = """## TITLE
You Are Never Standing Still

## DESCRIPTION
Earth spins on its tilted axis while it travels around the Sun, and you ride along.

## BEATS
1. You feel perfectly still. But your planet is spinning.
2. Every day, Earth turns once on its tilted axis.
3. And all the while, it carries you around the Sun.
"""
SCENES = {
    "1": {"preset": "globe", "pin": [-23.5, -46.6], "label": "You are here"},
    "2": {"preset": "globe", "axis": True, "view": "wide", "spin": 0.9},
    "3": {"preset": "orbit"},  # no counter or label: the pullback and the captions tell it
}


def read(*cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", creationflags=NOWIN)
    if r.returncode: sys.exit(f"{cmd[0]} failed: {r.stderr.strip()[-500:]}")
    return r.stdout


def english_voice():
    """An installed English SAPI voice, the stock Zira or David first."""
    out = read("powershell", "-NoProfile", "-Command",
               "Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer).GetInstalledVoices() | "
               "Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -like 'en-*' } | ForEach-Object { $_.VoiceInfo.Name }")
    names = sorted(n.strip() for n in out.splitlines() if n.strip())
    if not names: sys.exit("No local English voice. Add one in Windows Settings > Time & language > Speech, then run this again.")
    return next((n for want in ("Zira", "David") for n in names if want in n), names[0])


def stage(channel, name, env):
    print(f"[{name}]", flush=True)
    r = subprocess.run([sys.executable, os.path.join(channel, "_engine", "make.py"), name, EP], cwd=channel, env=env)
    if r.returncode: sys.exit(f"The engine's {name} stage failed (exit {r.returncode}); {DST} was not changed.")


def load(path):
    with open(path, encoding="utf-8") as f: return json.load(f)


def speak(channel, ep, env):
    """The voice stage, at the speaking rate nearest to normal that lands safely inside 9 to 12 seconds."""
    rate = 0
    for _ in range(7):
        stage(channel, "voice", {**env, "SS_RATE": str(rate)})
        d = load(os.path.join(ep, "out", "timeline.json"))["duration"]
        if SHORTEST + 0.4 <= d <= LONGEST - 0.4: return
        rate += 1 if d > LONGEST - 0.4 else -1
    sys.exit(f"The narration does not fit {SHORTEST:g} to {LONGEST:g} s with this voice (last try: {d:.1f} s).")


def delivered(ep):
    """The delivered video, after checking that the engine drew every scene and found no caption problem."""
    side = load(os.path.join(ep, "out", "final_v1.json"))
    drawn, want = [s["set"] for s in side["shots"]], [s["preset"] for s in SCENES.values()]
    if side["checks"] or drawn != want: sys.exit(f"The engine reported problems: {side['checks']}, scenes {drawn}")
    mp4 = os.path.join(ep, "entrega", EP + ".mp4")
    for f in (mp4, os.path.join(ep, "entrega", "ENTREGA.txt")):
        if not os.path.isfile(f) or not os.path.getsize(f): sys.exit("Delivery is incomplete, missing " + os.path.basename(f))
    return mp4


def compress(src, dst):
    """The best quality that stays under the size limit."""
    for crf in (19, 21, 23, 25, 27):
        read("ffmpeg", "-v", "error", "-y", "-i", src, "-map", "0:v:0", "-map", "0:a:0", "-map_metadata", "-1",
             "-vf", f"scale={W}:{H}:flags=lanczos:out_range=tv,setsar=1,format=yuv420p", "-color_range", "tv",
             "-c:v", "libx264", "-preset", "slow", "-profile:v", "high", "-crf", str(crf),
             "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-movflags", "+faststart", dst)
        if os.path.getsize(dst) < MAX_BYTES: return
    sys.exit(f"The video is still over {MAX_BYTES / 1e6:g} MB at the lowest quality allowed.")


def verify(path):
    info = json.loads(read("ffprobe", "-v", "error", "-show_entries",
                           "format=duration:stream=codec_type,codec_name,pix_fmt,width,height", "-of", "json", path))
    by = {s["codec_type"]: s for s in info["streams"]}
    v, a, d = by.get("video", {}), by.get("audio", {}), float(info["format"]["duration"])
    got = (v.get("codec_name"), v.get("pix_fmt"), v.get("width"), v.get("height"), a.get("codec_name"))
    if got != ("h264", "yuv420p", W, H, "aac"): sys.exit(f"Unexpected streams: {got}")
    if not SHORTEST <= d <= LONGEST: sys.exit(f"Unexpected duration: {d:.2f} s")
    with open(path, "rb") as f: data = f.read()
    if not 0 <= data.find(b"moov") < data.find(b"mdat"): sys.exit("The video is not faststart.")
    return d


def publish(src):
    """Copy next to the destination first, so the swap is atomic even when the temp folder is on another drive."""
    os.makedirs(os.path.dirname(DST), exist_ok=True)
    part = f"{DST}.{os.getpid()}.part"
    try:
        shutil.copyfile(src, part)
        os.replace(part, DST)
    finally:
        if os.path.exists(part): os.remove(part)


def main():
    if sys.platform != "win32": return print("Skipped: the starter demo needs Windows (local SAPI voice and Microsoft Edge).")
    missing = [t for t in ("ffmpeg", "ffprobe", "powershell") if not shutil.which(t)]
    if not importlib.util.find_spec("playwright"): missing.append("playwright (Python package)")
    if missing: sys.exit("Missing: " + ", ".join(missing) + ". Nothing was installed or changed.")
    env = {**os.environ, "SS_TTS": "sapi", "SS_VOICE": english_voice(), "PYTHONIOENCODING": "utf-8"}
    print("voice:", env["SS_VOICE"])
    with tempfile.TemporaryDirectory(prefix="starter_demo_", ignore_cleanup_errors=True) as tmp:
        channel = os.path.join(tmp, "channel"); ep = os.path.join(channel, EP)
        shutil.copytree(ENGINE, channel, ignore=shutil.ignore_patterns("__pycache__", "voices"))
        os.makedirs(ep)
        with open(os.path.join(ep, "script_v1.md"), "w", encoding="utf-8") as f: f.write(SCRIPT)
        with open(os.path.join(ep, "scenes.json"), "w", encoding="utf-8") as f: json.dump(SCENES, f, indent=1)
        speak(channel, ep, env)
        for name in ("stills", "test", "final", "deliver"): stage(channel, name, env)
        small = os.path.join(tmp, "small.mp4")
        compress(delivered(ep), small)
        d = verify(small)
        publish(small)
    print(f"OK: {d:.2f} s, {W}x{H}, h264 + aac, {os.path.getsize(DST) / 1e6:.2f} MB")
    print(DST)


if __name__ == "__main__":
    main()
