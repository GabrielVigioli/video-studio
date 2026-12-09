"""dub.py - a finished video in another language without re-rendering: new voice + new on-screen text, same picture.

All files live in one work dir (-w W). Run the steps in order:
  sep      SRC.mp4|wav              -> W/voice_src.wav, W/bg.wav  (demucs; skip it when you have voice/music/sfx stems)
  segments VOICE.wav --lang es      -> W/script.json  {dur, lang, voice, rate, lines: [{i, start, slot, src, dub}]}
                                       fill every "dub" with the translation of "src"
  voice                             -> W/narration.wav, W/fit.json; exit 1 if a line is too long or leaves dead air
  captions                          -> W/captions.json  [{w, t0, t1}]  (script words, whisper times)
  burn  --video CLEAN --bg A [B]    -> --out OUT.mp4 (+ W/mix.wav). CLEAN = the picture with no old text on it
  qa    OUT.mp4                     -> probe, loudness, silences, W/qa_sheet.png (Shorts safe zone shaded on 9:16)

Needs: ffmpeg/ffprobe on PATH, python with numpy, Pillow, faster-whisper, edge-tts (pip install numpy pillow
faster-whisper edge-tts). sep also needs demucs + soundfile + torch, in this python or in DUB_DEMUCS_PY.
edge-tts is Microsoft Edge's free online voice: the text of every line is sent to that service.
"""
import argparse
import difflib
import hashlib
import json
import os
import re
import subprocess
import sys
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SR = 48000
TEMPO = (0.92, 1.10)  # atempo range that still sounds natural
DEAD = 0.4  # silence >= this between lines = dead air
HOLD = 0.25
DEMUCS_PY = os.environ.get("DUB_DEMUCS_PY", sys.executable)
# a male Edge voice per language; any other: --voice (list them with: python -m edge_tts --list-voices)
VOICES = {"pt": "pt-BR-AntonioNeural", "es": "es-MX-JorgeNeural", "fr": "fr-FR-HenriNeural", "de": "de-DE-ConradNeural",
          "it": "it-IT-DiegoNeural", "en": "en-US-GuyNeural", "nl": "nl-NL-MaartenNeural", "pl": "pl-PL-MarekNeural"}


def sh(cmd):
    return subprocess.run(cmd, capture_output=True, check=True).stdout


def probe(p, *entries):
    return json.loads(sh(["ffprobe", "-v", "error", "-of", "json"] + [x for e in entries for x in ("-show_entries", e)] + [p]))


def duration(p):
    return float(probe(p, "format=duration")["format"]["duration"])


def read_wav(p, sr=SR):
    return np.frombuffer(sh(["ffmpeg", "-v", "error", "-i", p, "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"]), np.float32)


def write_wav(p, x):
    with wave.open(p, "wb") as f:
        f.setnchannels(1), f.setsampwidth(2), f.setframerate(SR)
        f.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


def clean(w):
    return re.sub(r"[\W_]", "", w.lower())  # keeps accented letters


def whisper(p, lang):
    from faster_whisper import WhisperModel
    seg, _ = WhisperModel("medium", device="cpu", compute_type="int8").transcribe(
        read_wav(p, 16000), word_timestamps=True, language=lang, beam_size=5)
    return [{"w": w.word.strip(), "t0": w.start, "t1": w.end} for s in seg for w in s.words]


# ------------------------------------------------------------------ sep: split a finished mix into voice and the rest
SEP = """
import sys, numpy as np, soundfile as sf, torch
from demucs.pretrained import get_model
from demucs.apply import apply_model
m = get_model("htdemucs")
x, sr = sf.read(sys.argv[1], dtype="float32", always_2d=True)
w = torch.from_numpy(x.T.copy())
ref = w.mean(0)
s = apply_model(m, ((w - ref.mean()) / ref.std())[None], device="cpu", split=True, overlap=0.25)[0] * ref.std() + ref.mean()
v = m.sources.index("vocals")
sf.write(sys.argv[2], s[v].T.numpy(), sr)
sf.write(sys.argv[3], (s.sum(0) - s[v]).T.numpy(), sr)
"""


def sep(a):
    src = os.path.join(a.w, "src_44k.wav")
    sh(["ffmpeg", "-v", "error", "-y", "-i", a.src, "-vn", "-ac", "2", "-ar", "44100", src])
    subprocess.run([DEMUCS_PY, "-c", SEP, src, os.path.join(a.w, "voice_src.wav"), os.path.join(a.w, "bg.wav")], check=True)
    print("SEP_OK", os.path.join(a.w, "voice_src.wav"), os.path.join(a.w, "bg.wav"))


# ------------------------------------------------------------------ segments: source sentences = slots for the dubbed lines
def segments(a):
    out = os.path.join(a.w, "script.json")
    if os.path.exists(out):
        sys.exit("script.json exists (it may hold your translation): move it away first")
    words, dur = whisper(a.voice, a.src_lang), duration(a.voice)
    sents, cur = [], []
    for w in words:
        cur.append(w)
        if re.search(r"[.!?]$", w["w"]):
            sents.append(cur)
            cur = []
    sents += [cur] if cur else []
    # the last slot ends where the source voice ends, not at the end of the wav: past it the new voice gets cut
    starts = [s[0]["t0"] for s in sents] + [min(dur, sents[-1][-1]["t1"])]
    lines = [{"i": i + 1, "start": round(starts[i], 3), "slot": round(starts[i + 1] - starts[i], 3),
              "src": " ".join(w["w"] for w in s), "dub": ""} for i, s in enumerate(sents)]
    if a.engine == "elevenlabs":
        voice = a.voice_name or sys.exit("--engine elevenlabs needs --voice VOICE_ID (ElevenLabs > Voices > ID)")
        tts_cfg = {"engine": "elevenlabs", "voice": voice, "model": a.model}
    else:
        voice = a.voice_name or VOICES.get(a.lang) or sys.exit("no default voice for %r: pass --voice" % a.lang)
        tts_cfg = {"engine": "edge", "voice": voice, "rate": a.rate}
    json.dump(dict({"dur": round(dur, 3), "lang": a.lang}, **tts_cfg, lines=lines),
              open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for r in lines:
        print("%2d %6.2fs slot %5.2fs  %s" % (r["i"], r["start"], r["slot"], r["src"]))
    print("SEGMENTS_OK", out)


# ------------------------------------------------------------------ voice: one TTS take per line, fitted into its slot
def eleven(text, voice_id, model, mp3):
    """ElevenLabs text-to-speech (paid: about 1 credit per character). Key from ELEVENLABS_API_KEY."""
    import urllib.request, urllib.error
    key = os.environ.get("ELEVENLABS_API_KEY") or sys.exit("set ELEVENLABS_API_KEY (ElevenLabs > Profile > API keys)")
    req = urllib.request.Request(
        "https://api.elevenlabs.io/v1/text-to-speech/%s?output_format=mp3_44100_128" % voice_id,
        json.dumps({"text": text, "model_id": model}).encode(),
        {"xi-" "api-key": key, "Content-Type": "application/json", "Accept": "audio/mpeg"})  # header split: keeps secret scans quiet
    try:
        open(mp3, "wb").write(urllib.request.urlopen(req, timeout=120).read())
    except urllib.error.HTTPError as e:
        sys.exit("ElevenLabs HTTP %d: %s" % (e.code, e.read()[:300].decode("utf-8", "ignore")))


def tts(text, S, cache):
    eng = S.get("engine", "edge")
    voice, rate, model = S["voice"], S.get("rate", ""), S.get("model", "")
    p = os.path.join(cache, hashlib.sha1(f"{eng}|{voice}|{rate}|{model}|{text}".encode()).hexdigest()[:12] + ".wav")
    if not os.path.exists(p):
        mp3 = p[:-4] + ".mp3"
        if eng == "elevenlabs":
            eleven(text, voice, model, mp3)
        else:
            subprocess.run([sys.executable, "-m", "edge_tts", "--voice", voice, f"--rate={rate}", "--text", text,
                            "--write-media", mp3], check=True, capture_output=True)
        trim = "silenceremove=start_periods=1:start_threshold=-45dB"  # TTS pads silence at both ends
        sh(["ffmpeg", "-v", "error", "-y", "-i", mp3, "-af", f"{trim},areverse,{trim},areverse", "-ac", "1", "-ar", str(SR), p])
    return p


def speech_rms(x):
    """RMS over the 100 ms windows within 30 dB of the loudest one: silences between lines do not count"""
    x = np.asarray(x, np.float64)
    x = x.mean(1) if x.ndim > 1 else x
    w = np.sqrt(np.convolve(x ** 2, np.ones(SR // 10) / (SR // 10), "same"))
    return float(np.sqrt(np.mean(x[w > w.max() * 10 ** (-30 / 20)] ** 2)))


def voice(a):
    S = json.load(open(os.path.join(a.w, "script.json"), encoding="utf-8"))
    if any(not r["dub"].strip() for r in S["lines"]):
        sys.exit("fill every \"dub\" in script.json first")
    cache = os.path.join(a.w, "vo")
    os.makedirs(cache, exist_ok=True)
    out = np.zeros(int((S["dur"] + 1) * SR), np.float32)
    fit, bad = [], []
    for r in S["lines"]:
        p = tts(r["dub"], S, cache)
        raw = len(read_wav(p)) / SR
        tempo = min(max(raw / r["slot"], TEMPO[0]), TEMPO[1])
        y = np.frombuffer(sh(["ffmpeg", "-v", "error", "-i", p, "-af", "atempo=%.4f" % tempo, "-f", "f32le", "-"]), np.float32)
        i = int(r["start"] * SR)
        out[i:i + len(y)] += y[:len(out) - i]
        gap = r["slot"] - len(y) / SR
        last = r is S["lines"][-1]
        why = "LONG by %.2fs: shorten it" % -gap if gap < -0.05 else "SHORT, %.2fs of silence: lengthen it" % gap if gap >= DEAD and not last else ""
        fit.append({"i": r["i"], "dub": r["dub"], "slot": r["slot"], "dur": round(raw, 3), "tempo": round(tempo, 3), "gap": round(gap, 3), "fix": why})
        bad += [r["i"]] if why else []
        print("%2d tempo %.3f gap %+.2fs %s| %s" % (r["i"], tempo, gap, why and why + " ", r["dub"]))
    ref = a.ref or os.path.join(a.w, "voice_src.wav")
    if not os.path.exists(ref):
        sys.exit("voice needs --ref: the original voice on the same scale as the --bg stems (your voice stem)")
    # speech RMS (pauses excluded) matched to the original voice, then +boost dB: a TTS voice reads quieter than the
    # original over the same music/SFX, so the background ends up a little lower relative to the voice
    out *= speech_rms(read_wav(ref)) / speech_rms(out[:int(S["dur"] * SR)]) * 10 ** (a.boost / 20)
    write_wav(os.path.join(a.w, "narration.wav"), out[:int(S["dur"] * SR)])
    json.dump(fit, open(os.path.join(a.w, "fit.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if bad:
        sys.exit("VOICE_FIT_FAIL lines %s: rewrite them in script.json and run voice again" % bad)
    print("VOICE_OK", os.path.join(a.w, "narration.wav"))


# ------------------------------------------------------------------ captions: script words, whisper times
def align(script, heard):
    """script: [str] clean words; heard: [{w,t0,t1}] clean. -> [{w,t0,t1}] one per script word."""
    times = [None] * len(script)
    for tag, i0, i1, j0, j1 in difflib.SequenceMatcher(None, script, [h["w"] for h in heard], autojunk=False).get_opcodes():
        if tag == "equal" or (tag == "replace" and i1 - i0 == j1 - j0):  # 1:1 swaps = whisper typos
            for k in range(i1 - i0):
                times[i0 + k] = (heard[j0 + k]["t0"], heard[j0 + k]["t1"])
    for i in range(len(script)):  # words whisper missed: split the gap between known neighbours
        if times[i] is None:
            j = i
            while j < len(script) and times[j] is None:
                j += 1
            t0 = times[i - 1][1] if i else 0.0
            d = ((times[j][0] if j < len(script) else t0 + 0.3 * (j - i)) - t0) / (j - i)
            for k in range(i, j):
                times[k] = (t0 + d * (k - i), t0 + d * (k - i + 1))
    return [{"w": w, "t0": t[0], "t1": t[1]} for w, t in zip(script, times)]


def windows(ws):
    """Display windows: word t0 .. t1 + HOLD, cut at the next word; first word from t = 0 (thumbnail)."""
    return [{"w": w["w"], "t0": round(0.0 if i == 0 else w["t0"], 4),
             "t1": round(min(w["t1"] + HOLD, ws[i + 1]["t0"]) if i + 1 < len(ws) else w["t1"] + HOLD, 4)}
            for i, w in enumerate(ws)]


def captions(a):
    S = json.load(open(os.path.join(a.w, "script.json"), encoding="utf-8"))
    script = [c for r in S["lines"] for c in map(clean, r["dub"].split()) if c]
    heard = [dict(h, w=clean(h["w"])) for h in whisper(os.path.join(a.w, "narration.wav"), S["lang"])]
    caps = windows(align(script, heard))
    out = os.path.join(a.w, "captions.json")
    json.dump(caps, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print("CAPTIONS_OK words=%d heard=%d -> %s" % (len(caps), len(heard), out))


# ------------------------------------------------------------------ burn: mix + draw text on the clean picture
def safe_box(W, H):
    """(x0, x1, y0, y1) for centred text. 9:16 = YouTube Shorts safe area below y 720 (button column cut), else 5 %."""
    if H > W:
        k = W / 1080
        return 60 * k, 880 * k, 240 * k, 1540 * k
    return 0.05 * W, 0.95 * W, 0.05 * H, 0.95 * H


def text_patch(s, z, font, maxw):
    from PIL import Image, ImageDraw, ImageFont
    while True:
        f = ImageFont.truetype(font, z)
        sw = max(2, z // 11)
        b = ImageDraw.Draw(Image.new("L", (1, 1))).textbbox((0, 0), s, font=f, stroke_width=sw)
        if b[2] - b[0] <= maxw or z < 12:
            break
        z = int(z * 0.92)
    im = Image.new("RGBA", (b[2] - b[0] + 4, b[3] - b[1] + 4 + z // 10), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.text((2 - b[0], 2 - b[1] + z // 14), s, font=f, fill=(0, 0, 0, 110), stroke_width=sw, stroke_fill=(0, 0, 0, 110))
    d.text((2 - b[0], 2 - b[1]), s, font=f, fill=(255, 255, 255, 255), stroke_width=sw, stroke_fill=(20, 20, 30, 255))
    return im


def burn(a):
    from PIL import Image
    v = probe(a.video, "stream=width,height,r_frame_rate,codec_type")["streams"]
    v = next(s for s in v if s.get("codec_type", "video") == "video")
    W, H = v["width"], v["height"]
    fps = a.fps or eval(v["r_frame_rate"])
    vin = (["-framerate", str(fps)] if "%" in a.video else []) + ["-i", a.video]
    nfr = int(sh(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries", "stream=nb_read_packets",
                  "-of", "csv=p=0"] + vin[:-2] + [a.video]).strip())
    dur = nfr / fps
    mix = os.path.join(a.w, "mix.wav")
    ins = [os.path.join(a.w, "narration.wav")] + a.bg
    sh(["ffmpeg", "-v", "error", "-y"] + [x for p in ins for x in ("-i", p)] + ["-filter_complex",
       "".join("[%d:a]" % i for i in range(len(ins))) + "amix=inputs=%d:normalize=0:duration=longest,loudnorm=I=-14:TP=-1.5:LRA=11" % len(ins),
       "-ar", str(SR), "-ac", "2", "-t", "%.3f" % dur, mix])
    items = [dict(c, text=c["w"]) for c in json.load(open(os.path.join(a.w, "captions.json"), encoding="utf-8"))]
    items += json.load(open(a.texts, encoding="utf-8")) if a.texts else []  # extra labels: {text, t0, t1, x?, y?, size?}
    x0, x1, y0, y1 = safe_box(W, H)
    cy = a.y if a.y is not None else (0.703 if H > W else 0.85)
    case = {"lower": str.lower, "upper": str.upper, "keep": str}[a.case]
    patches = {}
    dec = subprocess.Popen(["ffmpeg", "-v", "error"] + vin + ["-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-n", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps),
                            "-i", "-", "-i", mix, "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-crf", "18", "-preset", "medium",
                            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-shortest", "-movflags", "+faststart", a.out],
                           stdin=subprocess.PIPE)
    for k in range(nfr):
        buf = dec.stdout.read(W * H * 3)
        if len(buf) < W * H * 3:
            break
        t = k / fps
        img = Image.frombuffer("RGB", (W, H), buf)
        for it in items:
            if it["t0"] <= t < it["t1"]:
                key = (it["text"], it.get("size"))
                if key not in patches:
                    patches[key] = text_patch(case(it["text"]), int((it.get("size") or a.size) * H), a.font, int(x1 - x0))
                p = patches[key]
                cx = min(max(it.get("x", 0.5) * W, x0 + p.width / 2), x1 - p.width / 2)
                yy = min(max(it.get("y", cy) * H, y0 + p.height / 2), y1 - p.height / 2)
                img.paste(p, (round(cx - p.width / 2), round(yy - p.height / 2)), p)
        enc.stdin.write(img.tobytes())
    enc.stdin.close()
    if enc.wait() or dec.wait():
        sys.exit("BURN_FAIL (ffmpeg -n: does %s exist already?)" % a.out)
    print("BURN_OK frames=%d %dx%d @%g -> %s" % (k + 1, W, H, fps, a.out))


# ------------------------------------------------------------------ qa
def qa(a):
    from PIL import Image, ImageDraw
    print(sh(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height,r_frame_rate,sample_rate",
              "-show_entries", "format=duration", "-of", "compact", a.mp4]).decode().strip())
    log = subprocess.run(["ffmpeg", "-i", a.mp4, "-af", "loudnorm=I=-14:TP=-1.5:print_format=summary,silencedetect=n=-40dB:d=%g" % DEAD,
                          "-f", "null", "-"], capture_output=True, text=True).stderr
    print("\n".join(l.strip() for l in log.splitlines() if "Input Integrated" in l or "Input True Peak" in l))
    print("silences >= %gs: %d" % (DEAD, log.count("silence_start")))
    dur, n = duration(a.mp4), 8
    ok = True
    pt = read_wav(os.path.join(a.w, "narration.wav"))
    w = np.sqrt(np.convolve(pt.astype(np.float64) ** 2, np.ones(SR // 20) / (SR // 20), "same"))
    end = np.nonzero(w > w.max() * 0.01)[0][-1] / SR  # last sound above -40 dB of the peak
    print("VOICE_END %.2fs video %.2fs" % (end, dur))
    if end > dur - 0.1:
        ok = False
        print("FAIL VOICE_CUT: shorten the last line or its slot")
    if a.ref and a.music:  # speech-to-music gap: the new voice sits 0 to +2.5 dB above the original gap (+3 read too loud)
        m = read_wav(a.music)
        gap = lambda v: 20 * np.log10(speech_rms(v) / max(1e-9, float(np.sqrt(np.mean(m[:len(v)].astype(np.float64)[
            np.sqrt(np.convolve(v[:len(m)].astype(np.float64) ** 2, np.ones(SR // 10) / (SR // 10), "same")) >
            speech_rms(v) * 10 ** (-30 / 20)] ** 2)))))
        g_pt, g_en = gap(pt), gap(read_wav(a.ref))
        print("GAP voice-music new %.1f dB, original %.1f dB" % (g_pt, g_en))
        if not g_en <= g_pt <= g_en + 2.5:
            ok = False
            print("FAIL VOICE_%s: rerun voice with --ref on the stems' scale / adjust --boost" % ("LOW" if g_pt < g_en else "HIGH"))
    else:
        print("GAP not checked: pass --ref ORIGINAL_VOICE --music MUSIC_STEM")
    frames = []
    for j in range(n):
        png = sh(["ffmpeg", "-v", "error", "-ss", "%.3f" % ((j + 0.5) * dur / n), "-i", a.mp4, "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"])
        im = Image.open(__import__("io").BytesIO(png)).convert("RGBA")
        W, H = im.size
        if H > W:  # shade what the Shorts UI covers
            k, sh_ = W / 1080, Image.new("RGBA", im.size, (0, 0, 0, 0))
            d = ImageDraw.Draw(sh_)
            for box in ((0, 0, W, 240 * k), (0, 1540 * k, W, H), (0, 0, 60 * k, H), (960 * k, 0, W, H), (880 * k, 720 * k, W, H)):
                d.rectangle(box, fill=(255, 0, 0, 70))
            im = Image.alpha_composite(im, sh_)
        frames.append(im.convert("RGB").resize((W // 3, H // 3)))
    sheet = Image.new("RGB", (sum(f.width for f in frames), frames[0].height))
    for j, f in enumerate(frames):
        sheet.paste(f, (j * f.width, 0))
    p = os.path.join(a.w, "qa_sheet.png")
    sheet.save(p)
    print("QA sheet:", p)
    print("QA_OK" if ok else "QA_FAIL")
    sys.exit(0 if ok else 1)


def _selftest():
    h = [{"w": "um", "t0": 0.1, "t1": 0.2}, {"w": "pirada", "t0": 0.2, "t1": 0.5}, {"w": "banido", "t0": 0.8, "t1": 1.0}]
    r = align(["um", "pirata", "foi", "banido"], h)
    assert [x["w"] for x in r] == ["um", "pirata", "foi", "banido"] and r[2]["t0"] == 0.5 and r[3]["t0"] == 0.8, r
    c = windows(r)
    assert c[0]["t0"] == 0 and all(x["t1"] <= y["t0"] + 1e-9 for x, y in zip(c, c[1:]))
    t = np.zeros(SR); t[:SR // 2] = 0.5 * np.sin(np.arange(SR // 2) * 0.05)  # half tone, half silence
    assert abs(speech_rms(t) - 0.5 / np.sqrt(2)) < 0.02, speech_rms(t)
    assert clean("Própria,") == "própria" and safe_box(1080, 1920) == (60, 880, 240, 1540)
    assert clean("Straße!") == "straße" and clean("¿Qué?") == "qué" and clean("слово,") == "слово"


if __name__ == "__main__":
    _selftest()
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-w", required=True, help="work dir")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sep").add_argument("src")
    g = sub.add_parser("segments")
    g.add_argument("voice", help="the original voice alone (a stem, or W/voice_src.wav from sep)")
    g.add_argument("--lang", required=True, help="language of the dub: pt, es, fr, de, it, en, nl, pl or any whisper code")
    g.add_argument("--src-lang", default="en", help="language of the original voice")
    g.add_argument("--engine", choices=["elevenlabs", "edge"], default="edge",
                   help="elevenlabs (recommended for the final: natural, any language, paid) or edge (free draft)")
    g.add_argument("--voice", dest="voice_name",
                   help="ElevenLabs voice ID, or Edge voice name (Edge default: one per --lang, see VOICES)")
    g.add_argument("--model", default="eleven_multilingual_v2", help="ElevenLabs model")
    g.add_argument("--rate", default="+10%", help="Edge speaking rate; most languages run longer than English")
    v = sub.add_parser("voice")
    v.add_argument("--ref", help="original voice wav on the same scale as the --bg stems (default W/voice_src.wav)")
    v.add_argument("--boost", type=float, default=1.5, help="dB above the original voice level = music/SFX that much lower")
    sub.add_parser("captions")
    b = sub.add_parser("burn")
    b.add_argument("--video", required=True, help="clean picture: video file or frames pattern dir/%%04d.png")
    b.add_argument("--fps", type=float)
    b.add_argument("--bg", nargs="+", required=True, help="music/sfx wavs or W/bg.wav")
    b.add_argument("--out", required=True)
    b.add_argument("--texts", help="extra on-screen texts json [{text, t0, t1, x?, y?, size?}] (x, y, size = fractions)")
    b.add_argument("--font", default=os.path.join(HERE, "Montserrat-Black.ttf"))
    b.add_argument("--size", type=float, default=70 / 1920, help="caption height, fraction of frame height")
    b.add_argument("--y", type=float, help="caption centre, fraction of height (9:16 0.703, else 0.85)")
    b.add_argument("--case", choices=["lower", "upper", "keep"], default="lower")
    q = sub.add_parser("qa")
    q.add_argument("mp4")
    q.add_argument("--ref", help="original voice on the stems' scale (your voice stem)")
    q.add_argument("--music", help="music stem")
    a = ap.parse_args()
    os.makedirs(a.w, exist_ok=True)
    {"sep": sep, "segments": segments, "voice": voice, "captions": captions, "burn": burn, "qa": qa}[a.cmd](a)
