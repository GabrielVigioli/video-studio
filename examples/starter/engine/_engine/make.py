"""Starter engine: a narrated Short from a script, with only Windows and ffmpeg.

  python _engine/make.py <stage> <episode folder>      (run from the channel root)

Stages, in order: voices (list the voices), setup-piper (optional better voice), voice, images (optional free pictures),
stills, test, final, deliver, clean. Also: frame <episode> <seconds>.

The script is <episode>/script_v*.md (the newest one) with three sections:
  ## TITLE         one line
  ## DESCRIPTION   the YouTube description
  ## BEATS         numbered lines, one per beat: "1. Octopuses have three hearts."
A beat line may end with a search hint for `images`, never spoken or captioned: "1. Octopuses have three hearts. {octopus}"
A picture for beat 3 goes in <episode>/images/03.jpg (.png, .webp) or a clip 03.mp4; a beat without one gets a colour card.
`images` fills the gaps from Pexels (env PEXELS_API_KEY; SS_CLIPS=1 for vertical videos) or, without a key, Openverse,
and writes images/CREDITS.txt, which `deliver` adds to the description.

Outputs follow the Video Studio layout: out/vo.wav, out/stills/*.png, out/test_v*.mp4, out/final_v*.mp4,
entrega/<episode>.mp4 + ENTREGA.txt, and out/timeline.json (beats, words, shots, stills) for the app's Review timeline.
Every test/final video also gets a sidecar out/<same name>.json: that render's timeline plus "script", "stills" and "checks".
`frame <episode> <t>` renders one full-quality frame at t seconds to out/stills/frame_<t>.png (the path is the last line printed).
The voice is Windows' own speech (SAPI): free, offline, exact word times. Set SS_VOICE to a name from `voices` and SS_RATE (-10..10).
Better voice: `setup-piper` installs Piper and a model into _engine/voices/; it is then used automatically (SS_TTS=sapi forces
SAPI, SS_TTS=piper forces Piper). With Piper, SS_VOICE may name a model file stem.
"""
import glob, json, os, re, shutil, subprocess, sys, urllib.parse, urllib.request, wave

W, H, FPS = 1080, 1920, 30
GAP, TAIL = 0.15, 0.6  # silence after each beat, and after the last one
PALETTE = [("0x3a0ca3", "0xf72585"), ("0x023e8a", "0x00b4d8"), ("0x1b4332", "0x95d5b2"), ("0x9d0208", "0xffba08"),
           ("0x5a189a", "0x4cc9f0"), ("0x7f5539", "0xe6ccb2")]  # colour cards: slow two-colour gradients
# YouTube Shorts safe zone on 1080x1920: captions stay in x 60..880, y 240..1540 (the like/comment buttons cover x > 880)
SAFE_L, SAFE_R, CAP_BOTTOM = 60, 880, 1400
CAP_WORD, CAP_LINE = 12, 26  # caption check: longest word that fits the safe width, longest caption chunk (characters)
BLOCKED = [(0, 0, W, 240), (0, 1540, W, H - 1540), (0, 240, 60, 1300), (960, 240, W - 960, 1300), (880, 720, 80, 820)]
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
VOICES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "voices")  # Piper models (.onnx + .onnx.json)
UA = {"User-Agent": "ShortsStudio-starter/1.0"}
STOP = set("a an the and or but of to in on at for with from by as is are was were be been it its this that these those he she they "
           "them his her their you your we our i not no so than then there here has have had do does did will would can could "
           "just about into over only also very more most what which who how why when where".split())


def ff(*args, cwd=None):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True, cwd=cwd, creationflags=NOWIN)


def script(ep):
    files = sorted(glob.glob(os.path.join(ep, "script_v*.md")), key=lambda f: int(re.search(r"_v(\d+)", f).group(1)))
    if not files: sys.exit("no script_v*.md in " + ep)
    txt = open(files[-1], encoding="utf-8").read()
    sec = lambda name: (re.search(rf"^## {name}[^\n]*\n(.*?)(?=^## |\Z)", txt, re.M | re.S) or [None, ""])[1].strip()
    lines = [m.group(1).strip() for m in re.finditer(r"^\s*\d+[.)]\s+(.+)$", sec("BEATS"), re.M)]
    if not lines: sys.exit("the script has no numbered lines under ## BEATS")
    hints = [(re.search(r"\{([^}]*)\}", l) or [None, ""])[1].strip() for l in lines]
    beats = [re.sub(r"\s*\{[^}]*\}\s*", " ", l).strip() for l in lines]  # the {hint} is never spoken or captioned
    return sec("TITLE"), sec("DESCRIPTION"), beats, hints


def sapi(jobs):
    """Speak each {"text", "wav"} with Windows SAPI; each job gets "ev": its word events [[char position, seconds], ...]."""
    job = os.path.join(os.path.dirname(jobs[0]["wav"]), "jobs.json")
    json.dump(jobs, open(job, "w", encoding="utf-8"))
    ps = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
          "if ($env:SS_VOICE) { $s.SelectVoice($env:SS_VOICE) }; $s.Rate = [int]$env:SS_RATE; $ev = New-Object System.Collections.ArrayList; "
          "$s.add_SpeakProgress({ param($o, $e) [void]$ev.Add(@($e.CharacterPosition, [math]::Round($e.AudioPosition.TotalSeconds, 3))) }); "
          "foreach ($j in (Get-Content -Raw -Encoding UTF8 $env:SS_JOB | ConvertFrom-Json)) { $ev.Clear(); $s.SetOutputToWaveFile($j.wav); "
          "$s.Speak($j.text); $s.SetOutputToNull(); ConvertTo-Json -Compress -InputObject @($ev) | Set-Content -Encoding UTF8 ($j.wav + '.json') }")
    env = {**os.environ, "SS_JOB": job, "SS_RATE": os.environ.get("SS_RATE", "1")}
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True, env=env, creationflags=NOWIN)
    os.remove(job)
    for j in jobs:
        try: ev = json.load(open(j["wav"] + ".json", encoding="utf-8-sig"))
        except (OSError, ValueError): ev = []
        j["ev"] = [ev] if ev and not isinstance(ev[0], list) else ev  # a single event comes back unwrapped


def piper_model():
    names = sorted(glob.glob(os.path.join(VOICES, "*.onnx")))
    pick = [m for m in names if os.path.basename(m)[:-5] == os.environ.get("SS_VOICE")]
    return (pick or names or [None])[0]


def piper(jobs, model):
    """Speak each job with Piper. It has no word events, so word times fall back to letter weights."""
    try: from piper import PiperVoice
    except ImportError: sys.exit("Piper is not installed: run  python _engine/make.py setup-piper")
    v = PiperVoice.load(model)
    for j in jobs:
        with wave.open(j["wav"], "wb") as w: v.synthesize_wav(j["text"], w)
        j["ev"] = []


def word_starts(text, ev, speech):
    """Start second of every word of text: measured from SAPI events when there are any, else spread by letter count."""
    words = [(m.start(), m.group()) for m in re.finditer(r"\S+", text)]
    if not ev:
        weight = [len(w) + 2 for _, w in words]; at = 0.0; ts = []
        for k in weight: ts.append(at); at += speech * k / sum(weight)
        return ts
    ts = []
    for k, (p, _) in enumerate(words):
        q = words[k + 1][0] if k + 1 < len(words) else 1 << 30
        hit = [t for c, t in ev if p <= c < q]
        ts.append(min(max(min(hit) if hit else 0, ts[-1] if ts else 0), speech))  # monotonic, inside the speech
    return ts


def voice(ep):
    """out/vo.wav and out/timeline.json from the newest script."""
    _, _, beats, _ = script(ep)
    out = os.path.join(ep, "out"); tmp = os.path.join(out, "beats")
    os.makedirs(tmp, exist_ok=True)
    jobs = [{"text": t, "wav": os.path.join(tmp, f"{i + 1:02}.wav")} for i, t in enumerate(beats)]
    want = os.environ.get("SS_TTS", "")
    model = None if want == "sapi" else piper_model()
    if want == "piper" and not model: sys.exit("no Piper model in _engine/voices: run  python _engine/make.py setup-piper")
    if model: piper(jobs, model)
    else: sapi(jobs)
    tl, t, frames, params = {"beats": [], "words": [], "shots": [], "sfx": [], "beds": []}, 0.0, [], None
    for i, (text, j) in enumerate(zip(beats, jobs)):
        with wave.open(j["wav"]) as w:
            params = params or w.getparams()
            pcm = w.readframes(w.getnframes())
            speech = w.getnframes() / w.getframerate()
        pad = GAP if i < len(beats) - 1 else TAIL
        seg = round((speech + pad) * FPS) / FPS  # whole frames, so picture and sound cut together
        frames.append(pcm + b"\0" * (round((seg - speech) * params.framerate) * params.sampwidth * params.nchannels))
        tl["beats"].append({"n": i + 1, "text": text, "t0": t, "t1": t + speech})
        words, ts = text.split(), word_starts(text, j["ev"], speech)
        for w, t0, t1 in zip(words, ts, ts[1:] + [speech]):  # a word ends where the next one starts
            tl["words"].append({"w": w, "t0": round(t + t0, 3), "t1": round(t + t1, 3), "beat": i + 1})
        tl["shots"].append({"id": f"b{i + 1:02}", "set": "", "beat": i + 1, "t0": t, "t1": t + seg})
        t += seg
    tl["duration"] = t
    with wave.open(os.path.join(out, "vo.wav"), "wb") as w:
        w.setparams(params); w.writeframes(b"".join(frames))
    json.dump(tl, open(os.path.join(out, "timeline.json"), "w", encoding="utf-8"), indent=1)
    shutil.rmtree(tmp)
    print(f"voice: {len(beats)} beats, {t:.1f} s -> out/vo.wav")


def picture(ep, n):
    return next(iter(sorted(f for e in ("jpg", "jpeg", "png", "webp", "mp4") for p in (f"{n:02}", str(n))
                            for f in glob.glob(os.path.join(ep, "images", f"{p}.{e}")))), None)


def ass_time(t):
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02}:{t % 60:05.2f}"


def chunks(tl):
    """Caption chunks of two to three words: (upper-case text, start, end)."""
    for b in tl["beats"]:
        ws = [w for w in tl["words"] if w["beat"] == b["n"]]
        chunks, cur = [], []
        for w in ws:
            cur.append(w)
            if len(cur) == 3 or re.search(r"[.,!?;:]$", w["w"]): chunks.append(cur); cur = []
        if cur: chunks.append(cur)
        for c, nxt in zip(chunks, chunks[1:] + [None]):
            end = nxt[0]["t0"] if nxt else b["t1"] + 0.1
            yield " ".join(w["w"] for w in c).upper().replace("\\", "").replace("{", "(").replace("}", ")"), c[0]["t0"], end


def captions(tl, path):
    """Big two-to-three-word captions, bottom-centred inside the safe zone."""
    lines = [f"Dialogue: 0,{ass_time(t0)},{ass_time(t1)},Cap,,0,0,0,,{text}" for text, t0, t1 in chunks(tl)]
    head = ("[Script Info]\nScriptType: v4.00+\nPlayResX: %d\nPlayResY: %d\nWrapStyle: 0\n\n[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
            "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
            "Style: Cap,Arial Black,92,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,7,3,2,%d,%d,%d,1\n\n"
            "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n") % (W, H, SAFE_L, W - SAFE_R, H - CAP_BOTTOM)
    open(path, "w", encoding="utf-8").write(head + "\n".join(lines) + "\n")


def checks(ep, tl):
    """Problems cheap to detect: captions too wide or long, beats without a picture or a credit line."""
    found = []
    try: credits = open(os.path.join(ep, "images", "CREDITS.txt"), encoding="utf-8").read()
    except OSError: credits = None
    for s in tl["shots"]:
        n = s["beat"]
        if not picture(ep, n): found.append({"t": round(s["t0"], 2), "t1": round(s["t1"], 2), "kind": "no-picture", "text": f"beat {n} has no picture (colour card)"})
        elif credits is not None and f"beat {n}:" not in credits:
            found.append({"t": round(s["t0"], 2), "t1": round(s["t1"], 2), "kind": "no-credit", "text": f"beat {n} picture has no line in images/CREDITS.txt (fine if it is your own)"})
    for text, t0, t1 in chunks(tl):
        if max(len(w) for w in text.split()) > CAP_WORD: kind, msg = "caption-wide", f"a word may not fit the safe width: {text}"
        elif len(text) > CAP_LINE: kind, msg = "caption-long", f"caption wraps to extra lines ({len(text)} characters): {text}"
        else: continue
        found.append({"t": round(t0, 2), "t1": round(t1, 2), "kind": kind, "text": msg})
    return found


def duration_of(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path], capture_output=True, text=True, creationflags=NOWIN)
    return round(float(r.stdout.strip()), 3)


def sidecar(ep, tl, dst):
    """out/<video stem>.json: the timeline of exactly this render, plus script name, stills and checks."""
    files = sorted(glob.glob(os.path.join(ep, "script_v*.md")), key=lambda f: int(re.search(r"_v(\d+)", f).group(1)))
    side = {**tl, "duration": duration_of(dst), "script": os.path.basename(files[-1]), "stills": tl.get("stills", []), "checks": checks(ep, tl)}
    json.dump(side, open(os.path.splitext(dst)[0] + ".json", "w", encoding="utf-8"), indent=1)


def render(ep, dst, scale, overlay, side=False, frame=None):
    """The whole video: one picture or colour card per beat, slow push-in, captions, the voice.
    side: also write the sidecar json. frame=(shot index, seconds): render only that one frame, as a png (no scale, no overlay)."""
    out = os.path.join(ep, "out")
    try: tl = json.load(open(os.path.join(out, "timeline.json"), encoding="utf-8"))
    except OSError: sys.exit("run the voice stage first")
    args, chains = [], []
    pick = [frame[0]] if frame else range(len(tl["shots"]))
    for k, i in enumerate(pick):
        s = tl["shots"][i]
        d, pic = s["t1"] - s["t0"], picture(ep, s["beat"])
        s["set"] = os.path.basename(pic) if pic else "colour card"
        n = round(d * FPS)
        if pic and pic.endswith(".mp4"):  # a clip: cover-crop, loop or trim to the beat, muted (only the voice is heard)
            args += ["-stream_loop", "-1", "-t", f"{d:.3f}", "-i", pic]
            chains.append(f"[{k}:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},setpts=PTS-STARTPTS,setsar=1,format=yuv420p[v{k}]")
        elif pic:
            args += ["-loop", "1", "-framerate", str(FPS), "-t", f"{d:.3f}", "-i", pic]
            chains.append(f"[{k}:v]scale={W * 3 // 2}:{H * 3 // 2}:force_original_aspect_ratio=increase,crop={W * 3 // 2}:{H * 3 // 2},"
                          f"zoompan=z='1+0.12*on/{n}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s={W}x{H}:fps={FPS},setsar=1,format=yuv420p[v{k}]")
        else:
            c0, c1 = PALETTE[i % len(PALETTE)]
            args += ["-f", "lavfi", "-i", f"gradients=s={W}x{H}:r={FPS}:d={d:.3f}:c0={c0}:c1={c1}:n=2:speed=0.004:seed={i}"]
            chains.append(f"[{k}:v]vignette=PI/5,setsar=1,format=yuv420p[v{k}]")
    json.dump(tl, open(os.path.join(out, "timeline.json"), "w", encoding="utf-8"), indent=1)  # shots now name their picture
    captions(tl, os.path.join(out, "captions.ass"))
    n = len(pick)
    post = "subtitles=captions.ass"
    if overlay: post += "".join(f",drawbox={x}:{y}:{w}:{h}:black@0.45:t=fill" for x, y, w, h in BLOCKED)
    if scale != 1: post += f",scale={round(W * scale / 2) * 2}:{round(H * scale / 2) * 2}"
    if frame:  # stamp the shot with its absolute time so the captions line up, then keep the one frame at t
        post = f"setpts=PTS+{tl['shots'][frame[0]]['t0']:.3f}/TB," + post
        ff(*args, "-filter_complex", f"{chains[0]};[v0]{post}[v]", "-map", "[v]", "-ss", f"{frame[1]:.3f}", "-frames:v", "1", dst, cwd=out)
        return tl
    graph = ";".join(chains) + ";" + "".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[bg];[bg]{post}[v]"
    ff(*args, "-i", os.path.join(out, "vo.wav"), "-filter_complex", graph, "-map", "[v]", "-map", f"{n}:a",
       "-c:v", "libx264", "-preset", "veryfast" if scale < 1 else "medium", "-crf", "20", "-pix_fmt", "yuv420p",
       "-c:a", "aac", "-b:a", "192k", "-t", f"{tl['duration']:.3f}", "-movflags", "+faststart", dst, cwd=out)
    if side: sidecar(ep, tl, dst)
    return tl


def get(url, headers=None):
    return urllib.request.urlopen(urllib.request.Request(url, headers={**UA, **(headers or {})}), timeout=60).read()


def find_pexels(q, clips, key):
    """Candidates (url, extension, credit) from Pexels: portrait photos, or vertical mp4 clips <= 1080 wide."""
    h, kind = {"Authorization": key}, "videos/search" if clips else "v1/search"
    r = json.loads(get(f"https://api.pexels.com/{kind}?" + urllib.parse.urlencode({"query": q, "orientation": "portrait", "per_page": 8}), h))
    for v in r.get("videos", []):
        fs = [f for f in v["video_files"] if f.get("file_type") == "video/mp4" and f["width"] <= 1080 and f["height"] > f["width"]]
        if fs: yield max(fs, key=lambda f: f["width"])["link"], "mp4", ("Pexels video", v["user"]["name"], "Pexels License", v["url"])
    for p in r.get("photos", []):
        yield p["src"]["portrait"], "jpg", (p.get("alt") or "Pexels photo", p["photographer"], "Pexels License", p["url"])


def find_openverse(q):
    """Candidates from Openverse (no key): tall images under licenses that allow commercial use. Each keeps its own CC license."""
    r = json.loads(get("https://api.openverse.org/v1/images/?" + urllib.parse.urlencode(
        {"q": q, "license_type": "commercial", "aspect_ratio": "tall", "page_size": 8})))
    for p in r.get("results", []):
        if p.get("filetype") not in ("gif", "svg", "webp"):  # filetype is often missing; ffmpeg reads the real format
            lic = "CC0" if p["license"] == "cc0" else f"CC {p['license'].upper()} {p.get('license_version') or ''}".strip()
            yield p["url"], "png" if p["url"].lower().endswith(".png") else "jpg", (p.get("title") or "untitled", p.get("creator") or "unknown", lic, p["foreign_landing_url"])


def images(ep):
    """For every beat without a picture, search a free source and save images/NN.jpg (or NN.mp4); log images/CREDITS.txt."""
    _, _, beats, hints = script(ep)
    folder = os.path.join(ep, "images"); os.makedirs(folder, exist_ok=True)
    key, clips = os.environ.get("PEXELS_API_KEY"), os.environ.get("SS_CLIPS") == "1"
    for n, (text, hint) in enumerate(zip(beats, hints), 1):
        if picture(ep, n): continue
        kw = sorted({w for w in re.findall(r"[a-z]+", text.lower()) if w not in STOP and len(w) > 2}, key=len, reverse=True)
        q = hint or " ".join(kw[:3])  # the longest words are the most specific; a miss retries with fewer words (Openverse wants every word to match)
        try:
            for url, ext, (title, who, lic, page) in (c for qq in dict.fromkeys([q, *(" ".join(q.split()[:k]) for k in (2, 1))]) for c in (find_pexels(qq, clips, key) if key else find_openverse(qq))):
                dst = os.path.join(folder, f"{n:02}.{ext}")
                try: data = get(url)
                except OSError: continue  # that file is gone or blocked: next candidate
                open(dst, "wb").write(data)
                open(os.path.join(folder, "CREDITS.txt"), "a", encoding="utf-8").write(f"beat {n}: {title} by {who}, {lic}, {page}\n")
                print(f"images: beat {n} '{q}' -> {os.path.basename(dst)} ({who}, {lic})"); break
            else: print(f"images: beat {n} '{q}': nothing found (add a {{hint}} to the line or drop a picture in images/)")
        except OSError as e: print(f"images: beat {n} '{q}': search failed ({e})")


def setup_piper(name="en_US-lessac-medium"):
    """pip install piper-tts and download one voice into _engine/voices/ (about 60 MB)."""
    subprocess.run([sys.executable, "-m", "pip", "install", "piper-tts"], check=True)
    lang, speaker, quality = name.split("-")
    base = f"https://huggingface.co/rhasspy/piper-voices/resolve/main/{lang.split('_')[0]}/{lang}/{speaker}/{quality}/{name}"
    os.makedirs(VOICES, exist_ok=True)
    for ext in (".onnx", ".onnx.json"):
        open(os.path.join(VOICES, name + ext), "wb").write(get(base + ext + "?download=true"))
    print("piper voice ready:", name)


def next_name(folder, stem):
    n = 1 + max([int(m.group(1)) for f in glob.glob(os.path.join(folder, stem + "_v*.mp4")) if (m := re.search(r"_v(\d+)\.mp4$", f))] + [0])
    return os.path.join(folder, f"{stem}_v{n}.mp4")


def stills(ep):
    out = os.path.join(ep, "out"); st = os.path.join(out, "stills"); tmp = os.path.join(out, "_stills.mp4")
    tl = render(ep, tmp, 0.5, True)
    shutil.rmtree(st, ignore_errors=True); os.makedirs(st)
    tl["stills"] = []
    for b, s in zip(tl["beats"], tl["shots"]):
        t = round((b["t0"] + b["t1"]) / 2, 3)  # the still is the frame at the beat's midpoint
        ff("-ss", f"{t:.3f}", "-i", tmp, "-frames:v", "1", os.path.join(st, f"{b['n']:02}.png"))
        tl["stills"].append({"file": f"stills/{b['n']:02}.png", "shot": s["id"], "t": t})
    os.remove(tmp)
    json.dump(tl, open(os.path.join(out, "timeline.json"), "w", encoding="utf-8"), indent=1)
    print(f"stills: {len(tl['beats'])} in out/stills (shaded = outside the safe zone)")


def frame(ep, t):
    """One full-quality frame at t seconds -> out/stills/frame_<t>.png (same picture and caption code as the video)."""
    try: tl = json.load(open(os.path.join(ep, "out", "timeline.json"), encoding="utf-8"))
    except OSError: sys.exit("no out/timeline.json: run the voice stage first")
    if not os.path.exists(os.path.join(ep, "out", "vo.wav")): sys.exit("no out/vo.wav: run the voice stage first")
    if not 0 <= t < tl["duration"]: sys.exit(f"t={t} is outside the video (0 to {tl['duration']:.2f} s)")
    st = os.path.join(ep, "out", "stills"); os.makedirs(st, exist_ok=True)
    dst = os.path.join(st, "frame_" + f"{t:.2f}".replace(".", "_") + ".png")
    i = next(i for i, s in enumerate(tl["shots"]) if t < s["t1"] or i == len(tl["shots"]) - 1)
    render(ep, dst, 1, False, frame=(i, t))
    print(dst)


def deliver(ep):
    title, desc, _, _ = script(ep)
    finals = sorted(glob.glob(os.path.join(ep, "out", "final_v*.mp4")), key=os.path.getmtime)
    if not finals: sys.exit("no final yet")
    e = os.path.join(ep, "entrega"); os.makedirs(e, exist_ok=True)
    dst = os.path.join(e, os.path.basename(os.path.normpath(ep)) + ".mp4")
    if os.path.exists(dst): dst = next_name(e, os.path.basename(os.path.normpath(ep)))
    shutil.copy2(finals[-1], dst)
    try: desc += "\n\nCredits:\n" + open(os.path.join(ep, "images", "CREDITS.txt"), encoding="utf-8").read().strip()
    except OSError: pass
    open(os.path.join(e, "ENTREGA.txt"), "w", encoding="utf-8").write(f"## TITLE\n{title}\n\n## DESCRIPTION\n{desc}\n")
    print("delivered:", dst)


def clean(ep):
    out = os.path.join(ep, "out")
    finals = sorted(glob.glob(os.path.join(out, "final_v*.mp4")), key=os.path.getmtime)
    for f in glob.glob(os.path.join(out, "test_v*.mp4")) + finals[:-1] + glob.glob(os.path.join(out, "_*")):
        for g in (f, os.path.splitext(f)[0] + ".json"):  # a video's sidecar goes with it
            if os.path.exists(g): os.remove(g); print("removed", g)
    shutil.rmtree(os.path.join(out, "stills"), ignore_errors=True)


def main():
    stage, ep = (sys.argv[1:] + [None, None])[:2]
    if stage == "voices":
        ps = ("Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer).GetInstalledVoices() | "
              "ForEach-Object { $_.VoiceInfo.Name + ' (' + $_.VoiceInfo.Culture + ')' }")
        subprocess.run(["powershell", "-NoProfile", "-Command", ps])
        return print("Piper models:", ", ".join(os.path.basename(m)[:-5] for m in glob.glob(os.path.join(VOICES, "*.onnx"))) or "none (run setup-piper)")
    if stage == "setup-piper": return setup_piper(*sys.argv[2:3])
    if stage == "frame":
        try: t = float(sys.argv[3])
        except (IndexError, ValueError): sys.exit("usage: make.py frame <episode> <seconds>")
        if not ep or not os.path.isdir(ep): sys.exit("no such episode folder: " + str(ep))
        return frame(os.path.abspath(ep), t)
    if stage not in ("voice", "images", "stills", "test", "final", "deliver", "clean") or not ep or not os.path.isdir(ep):
        sys.exit(__doc__)
    ep = os.path.abspath(ep)  # ffmpeg runs inside out/ (the subtitles filter takes a plain relative path)
    out = os.path.join(ep, "out"); os.makedirs(out, exist_ok=True)
    if stage == "voice": voice(ep)
    elif stage == "images": images(ep)
    elif stage == "stills": stills(ep)
    elif stage == "test": print("test:", render(ep, dst := next_name(out, "test"), 0.3, True, True) and dst)
    elif stage == "final": print("final:", render(ep, dst := next_name(out, "final"), 1, False, True) and dst)
    elif stage == "deliver": deliver(ep)
    else: clean(ep)


if __name__ == "__main__":
    main()
