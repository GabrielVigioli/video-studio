"""Check a finished Starter 3D delivery. Offline and read-only; needs ffmpeg and ffprobe.

  python installer/verify_starter.py <episode folder> [--min-seconds 10] [--max-seconds 15]

Exit code: 0 = the delivery is good, 1 = a check failed (the reason is printed), 2 = wrong arguments.
"""
import argparse, filecmp, glob, json, os, re, shutil, subprocess, sys

W, H = 1080, 1920
SLACK = 0.15  # seconds: AAC padding and frame rounding
QUIET = -50.0  # dB mean volume: digital silence reads about -91, the engine's narration about -17
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def need(ok, msg):
    if not ok: sys.exit("FAIL: " + msg)


def run(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, creationflags=NOWIN)


def versions(folder, pattern):
    """{version: path} of the mp4 files whose whole stem matches pattern; group 1 is the version, 0 when absent."""
    return {int(m[1] or 0): f for f in glob.glob(os.path.join(glob.escape(folder), "*.mp4"))
            if (m := re.fullmatch(pattern + r"\.mp4", os.path.basename(f))) and os.path.isfile(f)}


def pick(ep, slug):
    """(latest delivery, final it must equal), chosen the way the engine's deliver stage names and picks them."""
    finals = versions(os.path.join(ep, "out"), r"final_v([1-9][0-9]*)")
    need(finals, "no out/final_vN.mp4")
    sent = versions(os.path.join(ep, "entrega"), re.escape(slug) + r"(?:_v([1-9][0-9]*))?")
    need(0 in sent, f"missing entrega/{slug}.mp4")
    return sent[max(sent)], finals[max(finals, key=lambda n: (os.path.getmtime(finals[n]), n))]


def check_text(path):
    need(os.path.isfile(path), "missing entrega/ENTREGA.txt")
    try:
        with open(path, encoding="utf-8-sig") as f: txt = f.read()
    except (OSError, ValueError) as e: need(False, f"cannot read ENTREGA.txt: {e}")
    need(re.search(r"^## TITLE[^\n]*\n\s*(?!##)\S", txt, re.M), "ENTREGA.txt has no title under ## TITLE")
    need(re.search(r"^## DESCRIPTION", txt, re.M), "ENTREGA.txt has no ## DESCRIPTION section")


def check_sidecar(path):
    """Validate the final's metadata and return its duration."""
    name = os.path.basename(path)
    need(os.path.isfile(path), f"missing sidecar out/{name}")
    try:
        with open(path, encoding="utf-8") as f: side = json.load(f)
        d, checks, shots, words = float(side["duration"]), side["checks"], side["shots"], side["words"]
        need(checks == [], f"{name} reports problems: {checks}")
        need(shots, f"{name} has no shots")
        need(words, f"{name} has no words")
        for kind, items in (("shot", shots), ("word", words)):
            for i, x in enumerate(items, 1):
                need(0 <= x["t0"] <= x["t1"] <= d + SLACK, f"{name}: {kind} {i} has bad times ({x['t0']} to {x['t1']}, video {d} s)")
        end = max(s["t1"] for s in shots)
        need(abs(end - d) <= SLACK, f"{name}: shots end at {end:.2f} s but the duration is {d:.2f} s")
    except (OSError, ValueError, KeyError, TypeError) as e:
        need(False, f"{name} is not a valid sidecar: {type(e).__name__}: {e}")
    return d


def check_video(path, want):
    """Validate streams, durations, full decode and audio level. Returns (seconds, mean dB)."""
    r = run("ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,codec_name,width,height,duration", "-of", "json", path)
    need(r.returncode == 0, "ffprobe cannot read the video: " + r.stderr.strip()[-500:])
    info = json.loads(r.stdout)
    by = {s.get("codec_type"): s for s in info.get("streams", [])}
    v, a = by.get("video", {}), by.get("audio", {})
    got = (v.get("codec_name"), v.get("width"), v.get("height"))
    need(got == ("h264", W, H), f"expected h264 {W}x{H} video, got {got}")
    need(a.get("codec_name") == "aac", f"expected aac audio, got {a.get('codec_name')}")
    d = float(info.get("format", {}).get("duration", 0))
    for what, s in (("file", d), ("video stream", float(v.get("duration", 0))), ("audio stream", float(a.get("duration", 0)))):
        need(abs(s - want) <= SLACK, f"{what} lasts {s:.2f} s but the sidecar says {want:.2f} s")
    r = run("ffmpeg", "-v", "error", "-xerror", "-i", path, "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-")
    need(r.returncode == 0 and not r.stderr.strip(), f"decoding failed (exit {r.returncode}): {r.stderr.strip()[-500:]}")
    r = run("ffmpeg", "-hide_banner", "-nostats", "-i", path, "-map", "0:a:0", "-af", "volumedetect", "-f", "null", "-")
    m = re.search(r"mean_volume: (-?[\d.]+) dB", r.stderr)
    need(r.returncode == 0 and m, "could not measure the audio level")
    need(float(m[1]) > QUIET, f"the audio is silent or almost silent (mean {m[1]} dB)")
    return d, float(m[1])


def main():
    ap = argparse.ArgumentParser(description="Check a finished Starter 3D delivery (offline, read-only).")
    ap.add_argument("episode", help="episode folder, the one with out/ and entrega/")
    ap.add_argument("--min-seconds", type=float, default=0)
    ap.add_argument("--max-seconds", type=float, default=float("inf"))
    args = ap.parse_args()
    if not args.min_seconds <= args.max_seconds: ap.error("--min-seconds must not be above --max-seconds")
    ep = os.path.abspath(args.episode)
    if not os.path.isdir(ep): ap.error("no such episode folder: " + ep)
    for tool in ("ffmpeg", "ffprobe"): need(shutil.which(tool), tool + " is not on PATH")

    mp4, final = pick(ep, os.path.basename(ep))
    sent, name = os.path.basename(mp4), os.path.basename(final)
    check_text(os.path.join(ep, "entrega", "ENTREGA.txt"))
    need(filecmp.cmp(mp4, final, shallow=False), f"entrega/{sent} is not the same file as out/{name}")
    d, db = check_video(mp4, check_sidecar(os.path.splitext(final)[0] + ".json"))
    need(args.min_seconds <= d <= args.max_seconds, f"the video lasts {d:.2f} s, outside {args.min_seconds:g} to {args.max_seconds:g} s")
    print(f"OK: {sent} matches {name}, {d:.2f} s, {W}x{H}, h264 + aac, mean audio {db:g} dB, full decode clean")


if __name__ == "__main__":
    main()
