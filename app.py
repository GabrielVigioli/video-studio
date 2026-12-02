"""Video Studio: desktop shell over the video pipelines.

Run:  python app.py            (desktop window; or double-click start.cmd)
      python app.py --browser  (open in the default browser instead)

Each channel gets its own headless Claude Code session (`claude -p`, stream-json in and out)
on the user's own login. Every permission request goes to the UI; nothing runs unapproved.
Finished videos are gathered (hardlinked) into deliveries/<channel>/<slug>/.
"""
import editor, youtube
import urllib.request
import atexit, glob, hashlib, hmac, ipaddress, json, mimetypes, os, queue, re, shutil, socket, subprocess, sys, tempfile, threading, time, unicodedata, webbrowser
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, quote, unquote, urlsplit

ROOT = os.path.dirname(os.path.abspath(__file__))
UI = os.path.join(ROOT, "ui")
LOGS = os.path.join(ROOT, "logs")
# deliveries/<channel>/<slug>/; an install that already has entregas/ (the old name) keeps using it
ENTREGAS = next((p for p in (os.path.join(ROOT, n) for n in ("deliveries", "entregas")) if os.path.isdir(p)), os.path.join(ROOT, "deliveries"))
DESK = os.path.join(os.path.expanduser("~"), "Desktop")
VIDEOS = os.path.join(ROOT, "videos")  # one folder per channel, its episodes inside
SFX = next((d for d in (os.path.join(VIDEOS, "SFX"), os.path.join(DESK, "SFX")) if os.path.isdir(d)), os.path.join(VIDEOS, "SFX"))  # sound effects library
editor.SFX_DIR = SFX  # cue urls in the Editor timeline point into the same library /file serves
PORT = int(os.environ.get("SS_PORT", 8765))
# phone access: remote.json ({"token", "ntfy"}, made by `python app.py --remote`) turns it on; user data, kept out of git.
# Only Tailscale addresses get in (WireGuard-encrypted, no open router port), and only with the token; this PC needs neither.
REMOTE_FILE = os.path.join(ROOT, "remote.json")
TAILNET = ipaddress.ip_network("100.64.0.0/10")
try:
    with open(REMOTE_FILE, encoding="utf-8") as f: REMOTE = json.load(f)
except (OSError, ValueError): REMOTE = None

# A channel: {"id", "name", "mono" (two letters for its tile), "about", "skill" (the Claude Code skill that makes
# its videos), "cwd" (its root folder), "layout"}. Channels made in the app ("+ New channel", "Import engine")
# live in channels.json and use the layout "generic":
#   <cwd>/<episode>/script_v*.md        the script, one file per version (## TITLE, ## DESCRIPTION)
#   <cwd>/<episode>/episode.json        the user's approvals ("gates")
#   <cwd>/<episode>/out/                vo*.wav, stills/*.png, test_v*.mp4, final_v*.mp4, stems and mix
#   <cwd>/<episode>/entrega/            the delivered *.mp4 and ENTREGA.txt
#   <cwd>/_style/                       the style study of a channel made from references
#   <cwd>/_analytics/                   youtube.md/.json (the channel's YouTube numbers) and ANALISE.json (Claude's analysis, drawn as cards)
#   <cwd>/_analytics/videos/<id>/       one video's numbers (video.json) and its own ANALISE.json, from its own conversation "<ch>:_an_<id>"
try: import my_channels  # the author's own series with their older layouts; not part of the public repo
except ImportError: my_channels = None
CHANNELS = list(my_channels.CHANNELS) if my_channels else []
CH = {c["id"]: c for c in CHANNELS}
CHJSON = os.path.join(ROOT, "channels.json")  # the channels made in the app; user data, kept out of git like videos/
SKILLS = os.path.join(os.path.expanduser("~"), ".claude", "skills")
PREFS = os.path.join(ROOT, "prefs.json")  # UI language and channel order; user data, kept out of git
EXAMPLE = os.path.join(ROOT, "examples", "starter")  # an engine pack as a folder: "Example channel" in the + dialog installs it
LANGS = {"pt": "pt-BR", "en": "English", "es": "español"}  # UI language -> the language Claude speaks


try:
    import ctypes
    OS_LANG = {0x16: "pt", 0x0A: "es"}.get(ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF, "en")
except (AttributeError, OSError): OS_LANG = "en"  # not Windows


def load_prefs():
    try:
        with open(PREFS, encoding="utf-8") as f: p = json.load(f)
    except (OSError, ValueError): p = {}
    p = p if isinstance(p, dict) else {}
    p.setdefault("lang", OS_LANG)  # nothing chosen yet: the language of Windows; the UI reads its language from here too
    return p


def L(pt, en, es):
    """A message the app sends in the user's name, in the UI language."""
    return {"en": en, "es": es}.get(load_prefs().get("lang"), pt)


def save_prefs(body):
    """Merge the known keys only: lang (one of LANGS) and order (channel ids)."""
    p = load_prefs()
    if body.get("lang") in LANGS: p["lang"] = body["lang"]
    if isinstance(body.get("order"), list): p["order"] = [str(x) for x in body["order"]][:200]
    with open(PREFS, "w", encoding="utf-8") as f: json.dump(p, f, ensure_ascii=False)
    return p


KEYS = os.path.join(ROOT, "keys.json")  # API keys typed on the Configuração page, {NAME: value}; user data, kept out of git, packs and the installer
KEY_NAME = re.compile(r"[A-Z][A-Z0-9_]{1,63}")
NOT_KEY = re.compile(r"PATH\w*|COMSPEC|SYSTEMROOT|WINDIR|PYTHON\w*|USERPROFILE|HOME\w*|APPDATA|LOCALAPPDATA|TEMP|TMP|PROGRAM\w*|SS_\w+")  # never set from the UI


def load_keys():
    try:
        with open(KEYS, encoding="utf-8") as f: k = json.load(f)
    except (OSError, ValueError): return {}
    return {n: v for n, v in k.items() if isinstance(v, str) and v and KEY_NAME.fullmatch(n) and not NOT_KEY.fullmatch(n)} if isinstance(k, dict) else {}


os.environ.update(load_keys())  # Claude and the engines are child processes: they inherit the keys


def set_key(name, value, allowed):
    """Save one key a channel declares (needs.env) and put it in this process's environment; "" removes it."""
    if name not in allowed or not KEY_NAME.fullmatch(name) or NOT_KEY.fullmatch(name): raise ValueError("unknown key")
    value = str(value or "").strip()
    if len(value) > 500 or any(ch in value for ch in "\r\n\0"): raise ValueError("bad value")
    k = load_keys(); old = k.pop(name, None)
    if value: k[name] = os.environ[name] = value
    elif old is not None and os.environ.get(name) == old: os.environ.pop(name)  # a key set in Windows itself stays
    with open(KEYS, "w", encoding="utf-8") as f: json.dump(k, f, indent=1)


def read_user_channels():
    """channels.json as a list; missing = []. A broken file raises, so it is never overwritten."""
    try:
        with open(CHJSON, encoding="utf-8") as f: user = json.load(f)
    except FileNotFoundError: return []
    if not isinstance(user, list): raise ValueError("channels.json is not a list")
    return user


def load_user_channels():
    """Add the app-made channels to CHANNELS: generic layout, root inside videos/."""
    try: user = read_user_channels()
    except (OSError, ValueError): return
    videos = os.path.realpath(VIDEOS) + os.sep
    for c in user:
        if isinstance(c, dict) and re.fullmatch(r"[a-z0-9][a-z0-9_]*", str(c.get("id", ""))) and c["id"] not in CH \
                and all(isinstance(c.get(k), str) for k in ("name", "mono", "about", "skill", "cwd")) \
                and os.path.realpath(c["cwd"]).startswith(videos):
            c = {**c, "layout": "generic"}
            CHANNELS.append(c); CH[c["id"]] = c


load_user_channels()

# Stage gates common to every series (HANDOFF.md section 3). gate=True: the user approves.
# No preview stage: the 30% test is the review (user, 2026-10-30).
# gate labels in the messages sent in English / Spanish
GATE_L = {"script": ("Script", "Guion"), "test2": ("Test v2", "Prueba v2"), "retro": ("Retro", "Retro")}
STAGES = [
    ("topic", "Tema", False, "O Claude propõe 3 ideias e você escolhe uma."),
    ("script", "Roteiro", True, "Roteiro e beats. Nada roda antes da aprovação."),
    ("voice", "Voz", False, "Narração do roteiro aprovado."),
    ("stills", "Stills", False, "Quadros soltos para conferir o enquadramento e a zona segura."),
    ("test", "Teste 30%", False, "Render em 30% com voz, legendas, SFX e música, e o overlay da zona segura."),
    ("analysis", "Análise", False, "O Claude revê o teste (folha de contato e medidores de áudio) e propõe melhorias."),
    ("test2", "Teste v2", True, "As melhorias aplicadas, assistidas e aprovadas."),
    ("final", "Final", False, "Render final em qualidade total."),
    ("deliver", "Entrega", False, "Final na pasta de entregas, com o crédito da música."),
    ("clean", "Limpeza", False, "Apaga testes, frames e versões antigas."),
    ("retro", "Retro", True, "Um agente propõe melhorias nas skills. Você aprova cada trecho."),
]


# ---------- episodes and deliveries ----------
def newest(paths):
    return max(paths, key=os.path.getmtime) if paths else None


def scan(ch):
    """[(slug, episode folder, [delivered files])], read from the channel's own folders."""
    if ch.get("layout") != "generic": return my_channels.scan(ch)
    out = []
    for d in sorted(glob.glob(os.path.join(ch["cwd"], ch.get("eps", ""), "*"))):  # "eps": episodes in a subfolder of the channel root
        if os.path.isdir(d) and not os.path.basename(d).startswith("_"):  # _style, _engine... are not episodes
            out.append((os.path.basename(d), d, [f for f in glob.glob(os.path.join(d, "entrega", "*.mp4")) if "sem_narracao" not in f]))
    return out


def collect(ch, slug, files):
    """Hardlink delivered files into deliveries/<channel>/<slug>/. Never overwrites."""
    dst = os.path.join(ENTREGAS, ch["name"], slug)
    if files: os.makedirs(dst, exist_ok=True)
    for f in files:
        t = os.path.join(dst, os.path.basename(f))
        if os.path.exists(t):
            if os.path.samefile(f, t) or os.path.getsize(f) == os.path.getsize(t): continue
            root, ext = os.path.splitext(t)  # same name, new content: keep both
            t = f"{root}_{int(os.path.getmtime(f))}{ext}"
            if os.path.exists(t): continue
        try: os.link(f, t)
        except OSError: shutil.copy2(f, t)
    return dst


def status(ch, slug, folder):
    """Where an episode is: stages done (outputs on disk or gates in episode.json) and the next one."""
    g = lambda *p: [os.path.basename(f) for f in glob.glob(os.path.join(*p))]
    if ch.get("layout") == "generic":
        o, e, live = os.path.join(folder, "out"), os.path.join(folder, "entrega"), None
        fin = g(e, "*.mp4")
        has = {"script": g(folder, "script_v*.md"), "voice": g(o, "vo*.wav"), "stills": g(o, "stills", "*.png"),
               "test": g(o, "test_v*.mp4"), "test2": [f for f in g(o, "test_v*.mp4") if not f.startswith("test_v1")],
               "final": g(o, "final_v*.mp4") + fin, "deliver": fin}
    else: has, live = my_channels.has(ch, slug, folder)
    try:
        with open(os.path.join(folder, "episode.json"), encoding="utf-8") as f: meta = json.load(f)
    except (OSError, ValueError): meta = {}
    gates = meta.get("gates", {})
    ids = [s[0] for s in STAGES]
    reached = max([ids.index(k) for k, v in has.items() if v and k in ids] + [0])  # topic counts once the folder exists
    # a gate's file alone is not the user's OK: it counts once approved or once a later stage exists
    done = [i for n, (i, _, gate, _) in enumerate(STAGES) if n < reached or (n == reached and not gate) or i in gates]
    nxt = next((i for i in ids if i not in done), None)
    return {"done": done, "next": nxt, "delivered": bool(has["deliver"]), "render": live, "gates": gates, "yt": meta.get("youtube")}


# ---------- what an episode has made so far: script, audio, music, videos, every version ----------
ASSETS = [("script", "Roteiro"), ("voice", "Voz"), ("sfx", "SFX"), ("stills", "Stills"), ("music", "Música"), ("mix", "Mix"), ("video", "Vídeos")]


def assets(ch, slug, folder):
    """{group: {"tries": [file, ...] oldest first, "cues": [...]}} for one episode."""
    def files(*pats):
        fs = {f for p in pats for f in glob.glob(p) if os.path.isfile(f)}
        return [{"name": os.path.basename(f), "path": f, "url": "/file?p=" + quote(f) + "&v=%d" % os.path.getmtime(f), "at": os.path.getmtime(f), "size": os.path.getsize(f)}  # v: a still re-rendered under its own name must not show the browser's cached old picture
                for f in sorted(fs, key=lambda f: (os.path.getmtime(f), f))]  # the name breaks a date tie: v1 before v2
    J = os.path.join
    if ch.get("layout") == "generic":
        o = J(folder, "out")
        g = {"script": files(J(folder, "script_v*.md")), "voice": files(J(o, "vo*.wav"), J(o, "stems", "voice*.wav")),
             "sfx": files(J(o, "stem_sfx*.wav"), J(o, "stems", "sfx*.wav")), "music": files(J(o, "stem_music*.wav"), J(o, "stems", "music*.wav")), "credit": files(J(o, "music_credit.txt")), "mix": files(J(o, "mix*.wav")),
             "stills": files(J(o, "stills", "*.png"))[-24:], "video": files(J(o, "*.mp4"), J(folder, "entrega", "*.mp4"))}
    else: g = my_channels.groups(ch, slug, folder, files)
    g["stills"] = [f for f in g.get("stills", []) if "sheet" not in f["name"].lower()]  # loose frames only: contact sheets are hard to judge (user)
    g["stills"] = editor.current_round(g["stills"], editor.load_stills(editor.notes_home(folder, LOGS, ch["id"], slug)))  # redo stills leave once the new round lands
    out = {k: {"tries": g.get(k, [])} for k, _ in ASSETS}
    if g.get("cues"): out["sfx"]["cues"] = g["cues"]
    if g.get("credit"): out["music"]["credit"] = g["credit"][-1]["url"]
    out["info"] = info(ch, slug, folder)
    return out


def info(ch, slug, folder):
    """{title, desc} for YouTube, from the pipeline's own files, or None."""
    J = os.path.join
    if ch.get("layout") == "generic":
        srcs = [J(folder, "entrega", "ENTREGA.txt"), newest(glob.glob(J(folder, "script_v*.md")))]
    else: srcs = my_channels.info_srcs(ch, slug, folder)
    for p in filter(None, srcs):
        try:
            with open(p, encoding="utf-8") as f: txt = f.read()
        except OSError: continue
        if p.endswith(".json"):
            try: return {"title": json.loads(txt)["title"], "desc": ""}
            except (ValueError, KeyError): continue
        t = re.search(r"^(?:## )?(?:TITLE|TITULO|Title)(?: EN)?:?[ \t]*\n?[ \t]*(\S.*)$", txt, re.M)
        # the description runs until the music credit or the next header
        d = re.search(r"^(?:## )?(?:DESCRIPTION|DESCRICAO)(?: EN)?:?[ \t]*\n((?:(?!Music from|#+ |[A-Z ]{4,}:?\s*$).*\n?)*)", txt, re.M)
        g = re.search(r"^(?:## )?TAGS:?[ \t]*\n?[ \t]*(\S.*)$", txt, re.M)
        if t: return {"title": re.sub(r"\s*\(\d+ chars\)$", "", t.group(1).strip()), "desc": d.group(1).strip() if d else "",
                      "tags": [x.strip(" #") for x in g.group(1).split(",") if x.strip(" #")][:15] if g else []}
    return None


THUMBS = threading.Semaphore(3)  # ffmpeg frame grabs running at once


def readable(path):
    """Only channel folders, the SFX library and the deliveries are served to the UI."""
    real = os.path.realpath(path)
    generic = [c["cwd"] for c in CHANNELS if c.get("layout") == "generic"]
    roots = [os.path.realpath(r) for r in [*generic, *(my_channels.roots() if my_channels else []), SFX, ENTREGAS, os.path.join(LOGS, "editor")]]
    return os.path.isfile(real) and not SECRET.search(os.path.basename(real)) and any(real.startswith(r + os.sep) for r in roots)


def statuses():
    return {c["id"]: {slug: status(c, slug, folder) for slug, folder, _ in scan(c)} for c in CHANNELS}


def ep_update(ch, slug, fn):
    """Change the episode's episode.json in place with fn(dict)."""
    folder = next(f for s, f, _ in scan(ch) if s == slug)
    path = os.path.join(folder, "episode.json")
    try:
        with open(path, encoding="utf-8") as f: ep = json.load(f)
    except (OSError, ValueError): ep = {"series": ch["id"], "slug": slug}
    fn(ep)
    with open(path, "w", encoding="utf-8") as f: json.dump(ep, f, ensure_ascii=False, indent=2)


def approve(ch, slug, stage):
    """Record the user's OK for a gate in the episode's episode.json."""
    ep_update(ch, slug, lambda ep: ep.setdefault("gates", {}).__setitem__(stage, {"by": "user", "at": time.strftime("%Y-%m-%d %H:%M")}))


UPLOADS, UP_LOCK = {}, threading.Lock()  # "ch:slug" -> {running, pct, error, title}: YouTube uploads sent in the background


def ep_thumb(c, slug, path):
    """The episode's thumbnail: thumb.jpg / thumb.png next to the delivered mp4, in entrega or in out, or None."""
    folder = next((f for sl, f, _ in scan(c) if sl == slug), None)
    dirs = [os.path.dirname(path)] + ([os.path.join(folder, "entrega"), os.path.join(folder, "out")] if folder else [])
    return next((p for d in dirs for p in (os.path.join(d, "thumb.jpg"), os.path.join(d, "thumb.png")) if os.path.isfile(p)), None)


def yt_upload_job(c, slug, path, title, desc, privacy, pa, tags=()):
    """Send one episode to YouTube while the app stays usable, then its thumbnail; the page reads UPLOADS for the progress."""
    k = f"{c['id']}:{slug}"
    try:
        vid = youtube.upload(c["id"], path, title, desc, privacy, pa, tags, progress=lambda p: UPLOADS[k].update(pct=min(100, round(p * 100))))
        rec = {"id": vid, "at": time.strftime("%Y-%m-%d %H:%M"), "privacy": privacy, "publish_at": pa}
        th = ep_thumb(c, slug, path)
        if th:
            try: youtube.thumbnail(c["id"], vid, th); rec["thumb"] = True
            except youtube.YTError as e: rec["thumb_error"] = str(e)  # the video is up; the page says why the thumbnail is not
        set_youtube(c, slug, rec)
        auto = UPLOADS.pop(k, {}).get("auto")
        if auto and REMOTE and REMOTE.get("ntfy"):
            ntfy(REMOTE["ntfy"], L(f"{c['name']}: {title} agendado para {pa}", f"{c['name']}: {title} scheduled for {pa}", f"{c['name']}: {title} programado para {pa}"), "default")
    except Exception as e:  # noqa: BLE001 - the page shows it; nothing else would
        UPLOADS[k].update(running=False, error=str(e) or type(e).__name__)
        if UPLOADS[k].get("auto") and REMOTE and REMOTE.get("ntfy"):
            ntfy(REMOTE["ntfy"], L(f"{c['name']}: não postou {slug}: ", f"{c['name']}: did not post {slug}: ", f"{c['name']}: no publicó {slug}: ") + UPLOADS[k]["error"][:200])


def set_youtube(ch, slug, rec):
    """episode.json "youtube": {id, at, privacy, publish_at} (None removes it); a posted video moves to the Posted folder."""
    todo = rec and an_todo(ch)
    def put(ep):
        if rec: ep["youtube"] = rec; todo and ep.setdefault("todo", todo)
        else: ep.pop("youtube", None)
    ep_update(ch, slug, put)
    lay = layout(); me = lay.setdefault(ch["id"], {"order": [], "posted": []})
    me["posted"] = [s for s in me.get("posted", []) if s != slug] + ([slug] if rec else [])
    os.makedirs(LOGS, exist_ok=True)
    with open(LAYOUT, "w", encoding="utf-8") as f: json.dump(lay, f, ensure_ascii=False, indent=1)


YT_STATS = {}  # channel id -> (time, {video id: numbers}); YouTube is asked at most every 10 min


def yt_stats(ch, fresh=False):
    ids = [s["yt"]["id"] for s in (status(ch, sl, f) for sl, f, _ in scan(ch)) if (s.get("yt") or {}).get("id")]
    t, got = YT_STATS.get(ch["id"], (0, {}))
    if fresh or time.time() - t > 600 or set(ids) - set(got):
        got = youtube.stats(ch["id"], ids); YT_STATS[ch["id"]] = (time.time(), got)
    return got


AN_CMP = re.compile(r"_cmp_([\w-]{11}(?:\.[\w-]{11}){1,7})")  # comparing 2 to 8 videos: "<ch>:_cmp_<id>.<id>"; "<ch>:_numbers" is the Analytics tab's chat
AN_EP = re.compile(r"_an_([\w-]{11})")  # the conversation about one YouTube video: "<ch>:_an_<video id>"


AN_KEY = r"[\w-]{11}(?:\.[\w-]{11}){0,7}"  # one video id, or a comparison: 2 to 8 ids joined by dots


def an_dir(c, vid=None):
    """<cwd>/_analytics, _analytics/videos/<id> for one video's own analyses, or _analytics/cmp/<id>.<id>... for a comparison's."""
    return os.path.join(c["cwd"], "_analytics", *(("cmp" if "." in vid else "videos", vid) if vid else ()))


def an_read(c, name, vid=None):
    """A file of <cwd>/_analytics (or of one video's folder): json as a dict, a .md as text, None when missing."""
    try:
        with open(os.path.join(an_dir(c, vid), name), encoding="utf-8") as f: out = json.load(f) if name.endswith(".json") else f.read()
    except (OSError, ValueError): return None
    if name == "youtube.json" and not vid and isinstance(out, dict): youtube.flag_skipped(out.get("videos") or [])  # also files saved before the flag
    return out


def an_history(c, vid=None):
    """Claude's earlier analyses, newest first: analises/<date>.json (or .md, the old text format), moved there when a new one is asked."""
    try: return sorted((n for n in os.listdir(os.path.join(an_dir(c, vid), "analises")) if n.endswith((".json", ".md"))), reverse=True)
    except OSError: return []


AN_FILES = ("ANALISE.json", "ANALISE.md")  # the current analysis: cards (json) or, from before, text


def an_current(c, vid=None):
    """The newest of ANALISE.json / ANALISE.md as (path, content), or (None, None)."""
    got = [os.path.join(an_dir(c, vid), n) for n in AN_FILES]
    got = sorted((x for x in got if os.path.isfile(x)), key=os.path.getmtime, reverse=True)
    for x in got:
        v = an_read(c, os.path.basename(x), vid)
        if v: return x, v
    return None, None


def an_archive(c, vid=None):
    """Before a new analysis: the current one moves to analises/<its date>, so the page keeps the history. Returns it,
    so the new one can check whether its suggestions worked."""
    d, prev = an_dir(c, vid), an_current(c, vid)[1]
    for n in AN_FILES:
        x = os.path.join(d, n)
        if not os.path.isfile(x): continue
        os.makedirs(os.path.join(d, "analises"), exist_ok=True)
        os.replace(x, os.path.join(d, "analises", time.strftime("%Y-%m-%d_%H%M", time.localtime(os.path.getmtime(x))) + os.path.splitext(n)[1]))
    return prev


def an_state(c, vid=None):
    """What the Análises pages show: the current analysis, when it was written and the earlier ones."""
    cur, doc = an_current(c, vid)
    return {"analysis": doc, "analysis_at": time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(cur))) if cur else None,
            "history": [{"n": n, **an_head(an_read(c, os.path.join("analises", n), vid))} for n in an_history(c, vid)]}


def an_todo(c):
    """The "next video" suggestions of the channel's current analysis, as an episode checklist, or None."""
    cur, doc = an_current(c)
    if not isinstance(doc, dict): return None
    items = [{"do": str(x["do"]), "why": str(x.get("why") or ""), "done": False} for x in doc.get("next") or [] if isinstance(x, dict) and x.get("do")]
    return {"from": time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(cur))), "items": items} if items else None


def ep_meta(folder):
    try:
        with open(os.path.join(folder, "episode.json"), encoding="utf-8") as f: return json.load(f)
    except (OSError, ValueError, TypeError): return {}


def an_head(text):
    """The title and summary of an analysis (cards: headline/summary; text: the # and > lines), for the list on the Análises page."""
    if isinstance(text, dict): return {"title": str(text.get("headline") or ""), "summary": str(text.get("summary") or "")}
    t = m = ""
    for l in (text or "").splitlines():
        if not t and l.startswith("# "): t = l[2:].strip()
        elif not m and l.startswith("> "): m = l[2:].strip()
    return {"title": t, "summary": m}


REPORTS = {}  # channel id -> {"running", "step", "error", "at"}: the YouTube fetch runs in a thread, the page polls it


def yt_report_job(c, analyze, scope=""):
    """The fetch behind the "Atualizar números" and "Nova análise" buttons; before a new analysis the current
    ANALISE.json / .md moves to _analytics/analises/<its date> so the Análises page keeps the history."""
    job = REPORTS[c["id"]]
    try:
        rep = yt_report(c, lambda t: job.update(step=t))
        if analyze:
            prev = an_archive(c)
            s = conv(c["id"], "_analytics"); s.reset()  # a new chat per analysis: the old ones stay in their files
            s.say(analysis_msg(c, rep, prev, scope))
        job.update(running=False, step="", error=None, at=rep["at"])
    except (youtube.YTError, OSError, KeyError) as e: job.update(running=False, step="", error=str(e))


YT_VIDEO = {}  # (channel, video id) -> (time, numbers): one video's dashboard page asks YouTube at most every 10 min


def yt_report(c, progress=lambda t: None):
    """Fetch the channel's YouTube report, tie each video to its episode and write <cwd>/_analytics/youtube.md and .json.
    One YouTube channel can carry several app channels, so every app channel's episodes are looked at (this one wins):
    by the linked video id, else by the same title (a video posted outside the app)."""
    rep = youtube.report(c["id"], prev=an_read(c, "youtube.json"), progress=progress)
    norm = lambda t: re.sub(r"\W+", " ", str(t or "")).strip().casefold()
    ids, titled = {}, {}
    for o in sorted((o for o in CHANNELS if os.path.isdir(o["cwd"])), key=lambda o: o is not c):
        for sl, f, _ in scan(o):
            ep = (sl if o is c else f"{o['id']}:{sl}", f)
            ids.setdefault((status(o, sl, f).get("yt") or {}).get("id"), ep)
            titled.setdefault(norm((info(o, sl, f) or {}).get("title")), ep)
    ids.pop(None, None); titled.pop("", None)
    for v in rep["videos"]:
        ep = ids.get(v["id"]) or titled.get(norm(v["title"]))
        if ep: v["episode"], v["folder"] = ep
    d = os.path.join(c["cwd"], "_analytics"); os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "youtube.json"), "w", encoding="utf-8") as f: json.dump(rep, f, ensure_ascii=False, indent=1)
    with open(os.path.join(d, "youtube.md"), "w", encoding="utf-8") as f: f.write(youtube.markdown(rep))
    return rep


AN_SCHEMA = """{"headline": "<the main conclusion, one short sentence>", "summary": "<1 or 2 sentences>",
 "cards": [
  {"kind": "best_retention", "video": "<id>", "why": ["<reason>"]},
  {"kind": "worst_retention", "video": "<id>", "why": ["<reason>"], "fix": ["<change>"]},
  {"kind": "most_views", "video": "<id>", "why": ["<reason>"]},
  {"kind": "best_subs", "video": "<id>", "why": ["<reason>"]},
  {"kind": "hook", "video": "<id, best hook>", "vs": "<id, worst hook>", "why": ["<reason>"], "fix": ["<change>"]},
  {"kind": "pattern", "title": "<a pattern across videos>", "why": ["<evidence>"]}
 ],
 "next": [{"do": "<action for the next video>", "why": "<which card it comes from>"}],
 "engine": [{"do": "<change to the skill or engine>", "why": "<reason>"}]}"""
AN_FOLLOW = """{"kind": "followup", "video": "<id of a video posted after the last analysis>",
  "items": [{"do": "<a suggestion of the last analysis>", "done": "yes|no|partly", "worked": "yes|no|unclear", "why": "<evidence, a number>"}]}"""


def an_follow_msg(prev, video=False):
    """The part of an analysis request that checks the last analysis' suggestions (its "next" list)."""
    nxt = [str(x["do"]) for x in (prev.get("next") or []) if isinstance(x, dict) and x.get("do")] if isinstance(prev, dict) else []
    if not nxt: return ""
    ls = "".join(f"\n{i}. {x}" for i, x in enumerate(nxt, 1))
    if video: return L("\nO checklist do episódio (episode.json, campo todo; done = o usuário marcou como feito):" + ls,
                       "\nThe episode's checklist (episode.json, todo field; done = the user ticked it):" + ls,
                       "\nEl checklist del episodio (episode.json, campo todo; done = el usuario lo marcó):" + ls)
    return L("\nA análise anterior sugeriu para os próximos vídeos:" + ls + "\nPara cada vídeo publicado depois dela, inclua em cards um card followup "
             "(o episode.json do episódio, campo todo, diz o que o usuário marcou como feito):\n" + AN_FOLLOW,
             "\nThe previous analysis suggested for the next videos:" + ls + "\nFor each video posted after it, add a followup card to cards "
             "(the episode's episode.json, todo field, says what the user ticked as done):\n" + AN_FOLLOW,
             "\nEl análisis anterior sugirió para los próximos vídeos:" + ls + "\nPara cada vídeo publicado después, añade a cards un card followup "
             "(el episode.json del episodio, campo todo, dice qué marcó el usuario como hecho):\n" + AN_FOLLOW)


VID_SCHEMA = """{"headline": "<the main conclusion, one short sentence>", "summary": "<1 or 2 sentences>",
 "worked": ["<what held viewers, with the second>"], "hurt": ["<what lost viewers, with the second>"],
 "moments": [{"at": <second of the video>, "what": "<what happens there and why viewers stay or leave>"}],
 "followup": [{"do": "<a checklist item>", "done": "yes|no|partly", "worked": "yes|no|unclear", "why": "<evidence>"}],
 "next": [{"do": "<action for the next video>", "why": "<reason>"}]}"""


def video_msg(c, v, stage, todo):
    """One video's analysis: Claude writes _analytics/videos/<id>/ANALISE.json, drawn on its page and on its episode."""
    p = f"_analytics\\videos\\{v['id']}"
    when = {"48h": L("48 h depois de publicar", "48 h after posting", "48 h después de publicar")}.get(stage, "")
    fu = an_follow_msg({"next": (todo or {}).get("items") or []}, True)
    return L(f"Analise o vídeo \"{v['title']}\" ({v['id']}){' ' + when if when else ''}. Números: a entrada dele em _analytics\\youtube.json (compare com a média do canal) "
             f"e {p}\\video.json (views por dia, tráfego, curva de retenção com 100 pontos). Abra o roteiro e a timeline do episódio (campo folder) para dizer em que segundo e por quê "
             f"as pessoas ficam ou saem. Grave {p}\\ANALISE.json em JSON válido, neste formato:\n" + VID_SCHEMA + fu +
             "\nRegras: itens de até 15 palavras; moments com 2 a 5 segundos da curva (quedas e picos); followup só com os itens do checklist, senão []; next com 2 a 4 ações. "
             "Textos em português. No chat, responda só com a conclusão em 2 frases. Não mude a skill nem a engine sem o meu OK.",
             f"Analyse the video \"{v['title']}\" ({v['id']}){' ' + when if when else ''}. Numbers: its entry in _analytics\\youtube.json (compare with the channel average) "
             f"and {p}\\video.json (daily views, traffic, a 100-point retention curve). Open the episode's script and timeline (folder field) to say at which second and why "
             f"people stay or leave. Write {p}\\ANALISE.json as valid JSON, in this format:\n" + VID_SCHEMA + fu +
             "\nRules: items of up to 15 words; moments with 2 to 5 seconds of the curve (drops and peaks); followup only with the checklist items, else []; next with 2 to 4 actions. "
             "Texts in English. In the chat, answer only with the conclusion in 2 sentences. Do not change the skill or the engine without my OK.",
             f"Analiza el vídeo \"{v['title']}\" ({v['id']}){' ' + when if when else ''}. Números: su entrada en _analytics\\youtube.json (compara con la media del canal) "
             f"y {p}\\video.json (vistas por día, tráfico, curva de retención de 100 puntos). Abre el guion y la timeline del episodio (campo folder) para decir en qué segundo y por qué "
             f"la gente se queda o se va. Guarda {p}\\ANALISE.json en JSON válido, en este formato:\n" + VID_SCHEMA + fu +
             "\nReglas: ítems de hasta 15 palabras; moments con 2 a 5 segundos de la curva (caídas y picos); followup solo con los ítems del checklist, si no []; next con 2 a 4 acciones. "
             "Textos en español. En el chat, responde solo con la conclusión en 2 frases. No cambies la skill ni el engine sin mi OK.")


def an_videos(c, ids, job):
    """Fresh numbers of these videos: the channel report (refetched when older than 1 h or missing one) and each video's
    _analytics/videos/<id>/video.json. Returns their report entries, in order."""
    rep, p = an_read(c, "youtube.json"), os.path.join(an_dir(c), "youtube.json")
    if not rep or time.time() - os.path.getmtime(p) > 3600 or not set(ids) <= {x["id"] for x in rep["videos"]}:
        rep = yt_report(c, lambda t: job.update(step=t))
    by = {x["id"]: x for x in rep["videos"]}
    if not set(ids) <= set(by): raise youtube.YTError("video not in this channel")
    for i, vid in enumerate(ids, 1):
        job.update(step=f"vídeo {i}/{len(ids)}" if len(ids) > 1 else "vídeo")
        got = youtube.video(c["id"], vid, by[vid]["published"]); YT_VIDEO[(c["id"], vid)] = (time.time(), got)
        d = an_dir(c, vid); os.makedirs(d, exist_ok=True)
        tmp = os.path.join(d, f"video.json.{threading.get_ident()}")
        with open(tmp, "w", encoding="utf-8") as f: json.dump({"video": by[vid], **got}, f, ensure_ascii=False, indent=1)
        os.replace(tmp, os.path.join(d, "video.json"))
    return [by[i] for i in ids]


def an_video_job(c, vid, stage="manual"):
    """One video's "Nova análise": fresh numbers into _analytics/videos/<id>/video.json, then a new chat in its own
    conversation writes ANALISE.json there. True when Claude was asked."""
    job = REPORTS.setdefault(f"{c['id']}:{vid}", {})
    job.update(running=True, step="", error=None)
    try:
        v = an_videos(c, [vid], job)[0]
        an_archive(c, vid)
        s = conv(c["id"], "_an_" + vid); s.reset()
        s.say(video_msg(c, v, stage, ep_meta(v.get("folder")).get("todo")))
        job.update(running=False, step="", error=None)
        return True
    except Exception as e:  # noqa: BLE001 - the job reports it; nothing else would
        job.update(running=False, step="", error=str(e) or type(e).__name__)
        return False


CMP_SCHEMA = """{"headline": "<the main conclusion, one short sentence>", "summary": "<1 or 2 sentences>",
 "best": <the number of the video that did best>, "why": ["<what the best did differently from the others, with the second>"],
 "repeat": ["<what to repeat in the next videos>"], "avoid": ["<what to stop doing>"],
 "next": [{"do": "<action for the next video>", "why": "<reason>"}]}"""


def cmp_msg(vs):
    """A comparison's analysis: Claude writes _analytics/cmp/<ids>/ANALISE.json, drawn as cards on the comparison page."""
    p = "_analytics\\cmp\\" + ".".join(v["id"] for v in vs)
    ls = "".join(f"\n{i}. \"{' '.join(str(v['title']).split())[:100]}\" ({v['id']})" for i, v in enumerate(vs, 1))
    return L(f"Compare estes {len(vs)} vídeos, numerados nesta ordem:{ls}\nNúmeros: a entrada de cada um em _analytics\\youtube.json (e a mediana do canal) e "
             f"_analytics\\videos\\<id>\\video.json (views por dia, tráfego, curva de retenção). Abra o roteiro e a timeline de cada episódio (campo folder) e diga o que o melhor "
             f"fez de diferente: gancho dos 3 primeiros segundos, ritmo, planos, assunto, título. Grave {p}\\ANALISE.json em JSON válido, neste formato:\n" + CMP_SCHEMA +
             "\nRegras: itens de até 15 palavras; cite os vídeos pelo número (vídeo 1, vídeo 2); why, repeat e avoid com 2 a 4 itens; next com 2 a 4 ações. "
             "Textos em português. No chat, responda só com a conclusão em 2 frases. Não mude a skill nem a engine sem o meu OK.",
             f"Compare these {len(vs)} videos, numbered in this order:{ls}\nNumbers: each one's entry in _analytics\\youtube.json (and the channel median) and "
             f"_analytics\\videos\\<id>\\video.json (daily views, traffic, retention curve). Open each episode's script and timeline (folder field) and say what the best one "
             f"did differently: the hook of the first 3 seconds, pace, shots, topic, title. Write {p}\\ANALISE.json as valid JSON, in this format:\n" + CMP_SCHEMA +
             "\nRules: items of up to 15 words; name the videos by number (video 1, video 2); why, repeat and avoid with 2 to 4 items; next with 2 to 4 actions. "
             "Texts in English. In the chat, answer only with the conclusion in 2 sentences. Do not change the skill or the engine without my OK.",
             f"Compara estos {len(vs)} vídeos, numerados en este orden:{ls}\nNúmeros: la entrada de cada uno en _analytics\\youtube.json (y la mediana del canal) y "
             f"_analytics\\videos\\<id>\\video.json (vistas por día, tráfico, curva de retención). Abre el guion y la timeline de cada episodio (campo folder) y di qué hizo "
             f"distinto el mejor: el gancho de los 3 primeros segundos, ritmo, planos, tema, título. Guarda {p}\\ANALISE.json en JSON válido, en este formato:\n" + CMP_SCHEMA +
             "\nReglas: ítems de hasta 15 palabras; nombra los vídeos por número (vídeo 1, vídeo 2); why, repeat y avoid con 2 a 4 ítems; next con 2 a 4 acciones. "
             "Textos en español. En el chat, responde solo con la conclusión en 2 frases. No cambies la skill ni el engine sin mi OK.")


def an_cmp_job(c, key):
    """A comparison's "Análise da comparação": fresh numbers of each video, then a new chat in the comparison's
    conversation writes _analytics/cmp/<ids>/ANALISE.json."""
    job = REPORTS.setdefault(f"{c['id']}:{key}", {})
    job.update(running=True, step="", error=None)
    try:
        vs = an_videos(c, key.split("."), job)
        an_archive(c, key)
        s = conv(c["id"], "_cmp_" + key); s.reset(); s.say(cmp_msg(vs))
        job.update(running=False, step="", error=None)
    except Exception as e:  # noqa: BLE001 - the job reports it; nothing else would
        job.update(running=False, step="", error=str(e) or type(e).__name__)


EP_SKIP = r"(?:^|[_.-])(?:sem_|(?:test_v\d*|preview_v\d*)(?=[_.-]|$))|[_.-](?:clean|ptbr|nosfx)(?=[_.-]|$)"  # side versions of an episode mp4


def ep_video(c, vid):
    """The /file url of the finished mp4 of a posted video's episode (its delivery, else the newest render), or None."""
    v = next((x for x in (an_read(c, "youtube.json") or {}).get("videos") or [] if x["id"] == vid), None)
    if not v or not v.get("folder") or not v.get("episode"): return None
    cid, slug = v["episode"].split(":", 1) if ":" in v["episode"] else (c["id"], v["episode"])
    if cid not in CH or not os.path.isdir(v["folder"]): return None
    fs = [f for f in assets(CH[cid], slug, v["folder"])["video"]["tries"] if not re.search(EP_SKIP, f["name"], re.I)]
    best = next((f for f in reversed(fs) if os.sep + "entrega" + os.sep in f["path"]), fs[-1] if fs else None)
    return best and best["url"]


def posted_at(yt):
    """When an episode's video went public (a scheduled one: its publish time), epoch seconds, or None."""
    try:
        if yt.get("publish_at"): return datetime.fromisoformat(yt["publish_at"].replace("Z", "+00:00")).timestamp()
        if yt.get("privacy") == "private": return None  # ponytail: made public later on YouTube = no automatic analysis; the button still works
        return time.mktime(time.strptime(yt["at"], "%Y-%m-%d %H:%M"))
    except (KeyError, ValueError, TypeError, AttributeError): return None


def an_auto_tick():
    """Only the first analysis of a posted video runs by itself, 48 h after it went up (until day 5, so old videos are
    left alone); later ones only from the button (user 2026-11-25). When Claude has written it, ntfy tells the phone."""
    on = youtube.state()["channels"]
    for c in CHANNELS:
        if c["id"] not in on: continue
        for sl, f, _ in scan(c):
            meta = ep_meta(f); yt = meta.get("youtube") or {}; vid, a = yt.get("id"), meta.get("auto_an")
            if not vid: continue
            if a:
                cur = an_current(c, vid)[0]
                if not a.get("told") and cur and os.path.getmtime(cur) > a.get("asked", 0):
                    if REMOTE and REMOTE.get("ntfy"):
                        ntfy(REMOTE["ntfy"], L(f"Análise de 48 h pronta: {sl}. ", f"48 h analysis ready: {sl}. ", f"Análisis de 48 h listo: {sl}. ")
                             + an_head(an_current(c, vid)[1])["title"], "default")
                    ep_update(c, sl, lambda e: e["auto_an"].update(told=time.time()))
                continue
            t0 = posted_at(yt)
            if not t0 or not 48 <= (time.time() - t0) / 3600 < 120: continue
            s = convs.get(f"{c['id']}:_an_{vid}")
            if (s and s.running) or (REPORTS.get(f"{c['id']}:{vid}") or {}).get("running"): continue
            if an_video_job(c, vid, "48h"): ep_update(c, sl, lambda e: e.update(auto_an={"asked": time.time()}))
            return  # one per tick: never several Claude sessions at once


def an_auto_loop():
    time.sleep(120)
    while True:
        try: an_auto_tick()
        except Exception as e: print("an_auto:", repr(e), file=sys.stderr)  # the loop must outlive one bad episode.json
        time.sleep(1800)


def overview():
    """The Channels page: every app channel with saved YouTube numbers, one entry per YouTube channel (one YouTube
    channel can carry several app channels). Read from the saved reports, no YouTube call."""
    out = {}
    for c in CHANNELS:
        rep = an_read(c, "youtube.json")
        if not rep or not rep.get("channel"): continue
        yid = rep["channel"].get("id") or c["id"]
        if yid in out: out[yid]["names"].append(c["name"]); continue
        doc = an_current(c)[1]
        out[yid] = {"ch": c["id"], "names": [c["name"]], "at": rep.get("at"), "channel": rep["channel"], "daily": (rep.get("daily") or [])[-56:],
                    "videos": [{k: v.get(k) for k in ("id", "title", "published", "views", "avg_pct", "rel", "subs", "duration_s", "retention")} for v in rep.get("videos", [])[:80]],
                    "analysis": an_head(doc) if doc else None,
                    "money": "revenue" in (rep.get("errors") or {})}  # the login predates the revenue permission: reconnect
    return list(out.values())


PICK_LANG = {"pt": "Brazilian Portuguese", "en": "English", "es": "Spanish"}


def pick_ideas(c, vids, lang="pt"):
    """The Ideias page's "Escolher com o Claude": one claude -p call, no tools, ranks the hunted videos for this
    channel's style and its own YouTube numbers. Returns {"picks": [{"id", "why", "angle", "title"}]}."""
    style = ""
    for p in (os.path.join(SKILLS, c["skill"], "SKILL.md"), os.path.join(c["cwd"], "_style", "brief.md"), os.path.join(c["cwd"], "CLAUDE.md")):
        try:
            with open(p, encoding="utf-8") as f: style = f.read()[:6000]; break
        except OSError: pass
    mine = [v for v in (an_read(c, "youtube.json") or {}).get("videos") or [] if v.get("views") is not None]
    own = lambda vs: "\n".join(f'- "{v["title"]}": {v["views"]} views, {v.get("avg_pct") or "?"}% watched, retention score {v.get("rel") if v.get("rel") is not None else "?"}/100' for v in vs)
    hunt = "\n".join(f'{v.get("id")} | "{str(v.get("title"))[:140]}" | {v.get("channel")} | {v.get("views")} views | {v.get("x")}x its channel average | '
                     f'{v.get("subs") if v.get("subs") is not None else "?"} subs | {v.get("duration_s")} s | {v.get("published")}' for v in vids[:40])
    prompt = (f'You pick video ideas for the YouTube channel "{c["name"]}". Its style:\n<style>\n{style or c.get("about") or "(no style file)"}\n</style>\n\n'
              f'Its own best videos by views:\n{own(sorted(mine, key=lambda v: -v["views"])[:8]) or "(no numbers yet)"}\n'
              f'Its weakest recent videos:\n{own(sorted(mine[:20], key=lambda v: v["views"])[:4]) or "(none)"}\n\n'
              f"Videos found on YouTube that beat their own channel's average (id | title | channel | views | times average | subs | length | date):\n{hunt}\n\n"
              "Pick the 3 ideas this channel should replicate. Weigh: how far it beat its channel average and its views per day "
              "(a small channel beating its average is a stronger signal than a big channel), whether the premise fits this channel's style "
              "and format and can be made with it, and what already works on this channel. Never copy: keep the promise, give our own story and angle.\n"
              f"Write why, angle and title in {PICK_LANG.get(lang, 'Brazilian Portuguese')}; title in the language this channel posts in.\n"
              'Answer with only this JSON: {"picks": [{"id": "<video id from the list>", "why": "<1-2 sentences: the numbers and the fit>", '
              '"angle": "<our episode in 1-2 sentences>", "title": "<a title for our video>"}]}')
    try:
        p = subprocess.run([claude_exe(), "-p", "--model", "sonnet", "--output-format", "json"], input=prompt, capture_output=True,
                           text=True, encoding="utf-8", timeout=240, cwd=c["cwd"] if os.path.isdir(c["cwd"]) else None, creationflags=NOWIN)
        txt = json.loads(p.stdout).get("result") or ""
        got = json.loads(txt[txt.index("{"):txt.rindex("}") + 1])
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        raise ValueError(f"Claude did not answer ({type(e).__name__})") from e
    ids = {v.get("id") for v in vids}
    return {"picks": [x for x in got.get("picks") or [] if isinstance(x, dict) and x.get("id") in ids][:3]}


def an_scope(vids, scope):
    """The videos a "Nova análise" reads (newest first): scope "" all, "d<days>" published in the last days, "n<count>" the newest."""
    m = re.fullmatch(r"([dn])(\d{1,4})", scope or "")
    if not m: return vids
    k = int(m.group(2))
    return [v for v in vids if v["published"] >= youtube._ago(k)] if m.group(1) == "d" else vids[:k]


def analysis_msg(c, rep, prev=None, scope=""):
    """The "Nova análise" request: Claude writes ANALISE.json, the app draws it as cards next to each video's own numbers.
    prev: the analysis before it, whose suggestions get a followup card. scope: which videos (an_scope)."""
    n, t, fu = len(rep["videos"]), rep["channel"]["title"], an_follow_msg(prev)
    pick = an_scope(rep["videos"], scope)
    if len(pick) < n:  # the user narrowed it: old videos are no reference any more
        ids, since = ", ".join(v["id"] for v in pick) or "-", pick[-1]["published"] if pick else "-"
        fu += L(f"\nEscopo escolhido pelo usuário: analise só estes {len(pick)} vídeos (de {since} em diante), ignore os outros em cards, padrões e médias: {ids}.",
                f"\nScope picked by the user: analyse only these {len(pick)} videos (from {since} on), leave the others out of cards, patterns and averages: {ids}.",
                f"\nAlcance elegido por el usuario: analiza solo estos {len(pick)} vídeos (desde {since}), deja los demás fuera de cards, patrones y medias: {ids}.")
    return L(f"Atualizei _analytics\\youtube.md e youtube.json com os números do canal {t} no YouTube ({n} vídeos). "
             "Analise os vídeos principais, os melhores e os piores: abra os roteiros e as entregas dos episódios (campo folder) para dizer POR QUE cada número saiu assim. "
             "Grave _analytics\\ANALISE.json (substitua o anterior), em JSON válido, neste formato. O app desenha cada card com a miniatura, a curva de retenção e os números do vídeo, "
             "então escreva só o porquê e o que mudar:\n" + AN_SCHEMA + fu + "\nRegras: ids de youtube.json, só vídeos com 100 views ou mais e sem skip: true (o YouTube não mostrou no feed); why e fix com 1 a 3 itens de até 15 palavras, "
             "concretos (segundo, plano, palavra do título); 0 a 2 cards pattern; next com 3 a 5 ações para o próximo vídeo; engine pode ser []. "
             "Textos em português. No chat, responda só com a conclusão em 2 frases. Não mude a skill nem a engine sem o meu OK.",
             f"I updated _analytics\\youtube.md and youtube.json with the YouTube numbers of the channel {t} ({n} videos). "
             "Analyse the main videos, the best and the worst: open the episode scripts and deliveries (folder field) to say WHY each number came out that way. "
             "Write _analytics\\ANALISE.json (replace the previous one), as valid JSON, in this format. The app draws each card with the video's thumbnail, retention curve and numbers, "
             "so write only the why and what to change:\n" + AN_SCHEMA + fu + "\nRules: ids from youtube.json, only videos with 100 views or more and without skip: true (YouTube did not show them in the feed); why and fix with 1 to 3 items of up to 15 words, "
             "concrete (second, shot, title word); 0 to 2 pattern cards; next with 3 to 5 actions for the next video; engine may be []. "
             "Texts in English. In the chat, answer only with the conclusion in 2 sentences. Do not change the skill or the engine without my OK.",
             f"Actualicé _analytics\\youtube.md y youtube.json con los números del canal {t} en YouTube ({n} vídeos). "
             "Analiza los vídeos principales, los mejores y los peores: abre los guiones y las entregas de los episodios (campo folder) para decir POR QUÉ cada número salió así. "
             "Guarda _analytics\\ANALISE.json (reemplaza el anterior), en JSON válido, en este formato. La app dibuja cada card con la miniatura, la curva de retención y los números del vídeo, "
             "así que escribe solo el porqué y qué cambiar:\n" + AN_SCHEMA + fu + "\nReglas: ids de youtube.json, solo vídeos con 100 vistas o más y sin skip: true (YouTube no los mostró en el feed); why y fix con 1 a 3 ítems de hasta 15 palabras, "
             "concretos (segundo, plano, palabra del título); 0 a 2 cards pattern; next con 3 a 5 acciones para el próximo vídeo; engine puede ser []. "
             "Textos en español. En el chat, responde solo con la conclusión en 2 frases. No cambies la skill ni el engine sin mi OK.")


def next_version(folder, base, text):
    """Write text in folder as the next free <base stem without _vN>_v<N+1><ext> (no _vN: _v2). Never overwrites."""
    stem, ext = os.path.splitext(base)
    m = re.fullmatch(r"(.*)_v(\d+)", stem)
    stem, n = (m.group(1), int(m.group(2))) if m else (stem, 1)
    while True:
        n += 1
        p = os.path.join(folder, f"{stem}_v{n}{ext}")
        try:
            with open(p, "x", encoding="utf-8", newline="") as f: f.write(text)
            return p
        except FileExistsError: continue


LAYOUT = os.path.join(LOGS, "layout.json")  # {channel: {"order": [slug, ...], "posted": [slug, ...]}}, set by dragging cards


def layout():
    try:
        with open(LAYOUT, encoding="utf-8") as f: return json.load(f)
    except (OSError, ValueError): return {}


def channels_state():
    res, lay = [], layout()
    for c in CHANNELS:
        if not os.path.isdir(c["cwd"]): continue  # a built-in series whose engine is not on this PC
        eps = []
        for slug, folder, files in scan(c):
            dst = collect(c, slug, files)
            got = sorted(os.listdir(dst)) if os.path.isdir(dst) else []
            eps.append({"slug": slug, "folder": folder, "status": status(c, slug, folder),
                        "files": [{"name": n, "url": f"/entregas/{c['name']}/{slug}/{n}"} for n in got]})
        eps.sort(key=lambda e: -os.path.getmtime(e["folder"]))
        L = lay.get(c["id"], {}); order = L.get("order", [])
        eps.sort(key=lambda e: order.index(e["slug"]) if e["slug"] in order else -1)  # stable: unplaced (new) ones stay newest first, on top
        for e in eps: e["posted"] = e["slug"] in L.get("posted", [])
        res.append({k: c.get(k) for k in ("id", "name", "mono", "about", "skill", "style", "lang", "layout")} | {"episodes": eps, "study": style_info(c), "mode": mode_get(c["id"])})
    return res


def style_info(c):
    """A channel made in the app: its style study (state, STYLE.md, example frames in _style/). None for the others."""
    d = os.path.join(c["cwd"], "_style")
    if c.get("layout") != "generic" or not os.path.isdir(d): return None
    try:
        with open(os.path.join(d, "STYLE.md"), encoding="utf-8", errors="replace") as f: md = f.read(200000)
    except OSError: md = ""
    ready = os.path.isfile(os.path.join(SKILLS, c["skill"], "SKILL.md"))
    pngs = sorted(glob.glob(os.path.join(d, "*.png")), key=os.path.getmtime)[-12:]
    return {"state": "ready" if ready else "waiting" if md.strip() else "studying", "md": md,
            "frames": [{"name": os.path.basename(f), "path": f, "url": "/file?p=" + quote(f), "at": os.path.getmtime(f)} for f in pngs]}


def slugify(name):
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")[:32].strip("_")


def new_channel(name, refs, prompt):
    """ "+ Novo canal": validate, make videos/<id>/_style/ (refs.txt, brief.md) and add it to channels.json.
    Returns (channel, None) or (None, (error, http status))."""
    name, refs, prompt = (str(x or "").strip() for x in (name, refs, prompt))
    base = slugify(name)
    if not name: return None, ("Dê um nome ao canal.", 400)
    # the name is also a folder in entregas/
    if len(name) > 40 or not base or not re.fullmatch(r"[\w][\w ()&'!,.+-]*", name) or name.endswith("."):
        return None, ("Use um nome curto, só com letras, números e espaços.", 400)
    if not (refs or prompt): return None, ("Coloque referências, uma descrição ou as duas.", 400)
    if len(refs) + len(prompt) > 20000: return None, ("Texto longo demais.", 400)
    with CONVS:
        if any(c["name"].casefold() == name.casefold() and os.path.isdir(c["cwd"]) for c in CHANNELS): return None, ("Já existe um canal com esse nome.", 409)
        try: user = read_user_channels()
        except (OSError, ValueError): return None, ("Não consegui ler channels.json.", 500)
        cid, n = base, 1
        while cid in CH or os.path.exists(os.path.join(VIDEOS, cid)) or os.path.exists(os.path.join(SKILLS, cid + "-video")):
            n += 1; cid = f"{base}_{n}"
        words = [w for w in base.split("_") if w]
        lines = [l.strip() for l in refs.splitlines() if l.strip()]
        c = {"id": cid, "name": name, "mono": (words[0][0] + words[1][0] if len(words) > 1 else words[0][:2]).upper(),
             "about": prompt.splitlines()[0][:80] if prompt else "Estilo a partir de referências", "skill": cid + "-video",
             "cwd": os.path.join(VIDEOS, cid), "layout": "generic", "created": time.strftime("%Y-%m-%d %H:%M")}
        st = os.path.join(c["cwd"], "_style")
        os.makedirs(st)
        with open(os.path.join(st, "refs.txt"), "w", encoding="utf-8") as f: f.write("".join(l + "\n" for l in lines))
        with open(os.path.join(st, "brief.md"), "w", encoding="utf-8") as f:
            f.write(f"# {name}\n\nCanal criado no Video Studio em {c['created']}. Skill a criar: {c['skill']}.\n\n"
                    f"## Prompt (o estilo em palavras)\n\n{prompt or '(sem prompt: só referências)'}\n\n## Referências\n\n"
                    + ("".join(f"- {l}\n" for l in lines) or "(nenhuma: crie o estilo a partir do prompt)\n"))
        with open(CHJSON, "w", encoding="utf-8") as f: json.dump([*user, c], f, ensure_ascii=False, indent=1)
        CHANNELS.append(c); CH[cid] = c
    return c, None


def recycle(p):
    """Send a folder to the Windows Recycle Bin (the user can restore it), never a plain delete. A folder too big for the
    Bin is not destroyed silently: Windows asks first (FOF_WANTNUKEWARNING), and a no raises OSError."""
    import ctypes
    from ctypes import wintypes
    class Op(ctypes.Structure):  # SHFILEOPSTRUCTW
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR), ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_uint16),
                    ("fAnyOperationsAborted", wintypes.BOOL), ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]
    # FO_DELETE with ALLOWUNDO | NOCONFIRMATION | SILENT | NOERRORUI | WANTNUKEWARNING; pFrom ends with a double NUL
    op = Op(None, 3, os.path.abspath(p) + "\0", None, 0x40 | 0x10 | 0x4 | 0x400 | 0x4000)
    r = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if r or op.fAnyOperationsAborted or os.path.exists(p): raise OSError(r or 1, "not sent to the Recycle Bin", p)


def delete_episode(cid, slug):
    """"Excluir episódio": every folder of the episode (its own, its deliveries) goes to the Recycle Bin; a video already
    on YouTube stays there. Refused while its Claude conversation works or a render of it is live, and for a folder that
    is a link (an archive on another disk). Returns None or (error, http status)."""
    c = CH.get(cid)
    hit = next((f for s, f, _ in scan(c) if s == slug), None) if c else None
    if not hit: return "Episódio não encontrado.", 404
    if status(c, slug, hit).get("render"): return "Este episódio está renderizando agora. Espere acabar para excluir.", 409
    real = os.path.realpath
    inside = lambda d, root: real(d).startswith(real(root) + os.sep)
    dirs = [os.path.join(ENTREGAS, c["name"], slug)] + (my_channels.ep_dirs(c, slug, hit) if c.get("layout") != "generic" else [hit])
    dirs = [d for d in dict.fromkeys(dirs) if os.path.isdir(d)]
    for d in dirs:  # only the episode's own folders: never the channel's root, an engine (_...), or anything above them
        if os.path.islink(d) or os.path.isjunction(d): return f"A pasta {d} é um atalho para outro disco. Apague à mão.", 409
        if (os.path.basename(d).startswith("_") or real(d) == real(c["cwd"]) or inside(c["cwd"], d)
                or not (inside(d, c["cwd"]) or inside(d, ENTREGAS) or slug in os.path.basename(d))):
            return f"Não exclui {d}: não parece uma pasta só deste episódio.", 400
    with CONVS:
        s = convs.get(f"{cid}:{slug}")
        if s and s.running: return "O Claude está trabalhando neste episódio. Pare a conversa antes de excluir.", 409
        if s:
            convs.pop(f"{cid}:{slug}")
            if s.alive(): s.proc.terminate()
    try:
        for d in sorted(dirs, key=len):
            if os.path.isdir(d): recycle(d)  # an inner folder went with its parent
    except OSError: return "Não consegui mover a pasta para a Lixeira. Feche o que estiver usando ela (Blender, o vídeo, o Explorer).", 409
    m = epconv()
    if f"{cid}:{slug}" in m:
        with open(EPCONV, "w", encoding="utf-8") as f: json.dump({k: v for k, v in m.items() if k != f"{cid}:{slug}"}, f, indent=1)
    lay = layout(); me = lay.get(cid)
    if me:
        lay[cid] = {k: [x for x in me.get(k, []) if x != slug] for k in ("order", "posted")}
        with open(LAYOUT, "w", encoding="utf-8") as f: json.dump(lay, f, ensure_ascii=False, indent=1)
    return None


def delete_channel(cid):
    """"Excluir estilo": a channel made in the app (channels.json) leaves the app; its videos/<id> folder and its skill go
    to the Recycle Bin. The built-in channels (my_channels.py) are refused. Returns None or (error, http status)."""
    with CONVS:
        try: user = read_user_channels()
        except (OSError, ValueError): return "Não consegui ler channels.json.", 500
        c = CH.get(cid)
        if not c or not any(isinstance(u, dict) and u.get("id") == cid for u in user): return "Só canais criados no app podem ser excluídos.", 400
        for k in [k for k in convs if k.split(":")[0] == cid]:
            s = convs.pop(k)
            if s.alive(): s.proc.terminate()
        try:
            for d, root in ((c["cwd"], VIDEOS), (os.path.join(SKILLS, c["skill"]), SKILLS)):
                if os.path.isdir(d) and os.path.realpath(d).startswith(os.path.realpath(root) + os.sep): recycle(d)
        except OSError: return "Não consegui mover a pasta para a Lixeira. Feche o que estiver usando ela.", 409
        with open(CHJSON, "w", encoding="utf-8") as f: json.dump([u for u in user if not (isinstance(u, dict) and u.get("id") == cid)], f, ensure_ascii=False, indent=1)
        CHANNELS[:] = [x for x in CHANNELS if x["id"] != cid]; CH.pop(cid, None)
        m = epconv()
        if any(k.split(":")[0] == cid for k in m):
            with open(EPCONV, "w", encoding="utf-8") as f: json.dump({k: v for k, v in m.items() if k.split(":")[0] != cid}, f, indent=1)
    return None


def import_engine(path, overwrite=False):
    """Install an engine pack (.zip / .ssengine) as a channel. The pack holds engine.json
    {"id", "name", "about", "skill", "version"?, "mono"?, "needs"?: {"programs": [...], "env": [...]}},
    skill/ (copied to ~/.claude/skills/<skill>/) and engine/ (copied to videos/<id>/, generic layout).
    An installed engine is replaced only with overwrite; its episodes stay. Returns (result, None) or (None, (error, status))."""
    import zipfile
    try: z = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile): return None, ("O arquivo não é um pacote de engine (.zip).", 400)
    with z:
        names = [n for n in z.namelist() if not n.endswith("/")]
        top = "" if "engine.json" in names else next((n[:-len("engine.json")] for n in names if n.count("/") == 1 and n.endswith("/engine.json")), None)
        if top is None: return None, ("Falta engine.json no pacote.", 400)
        try: m = json.loads(z.read(top + "engine.json").decode("utf-8-sig"))
        except (ValueError, UnicodeDecodeError): return None, ("engine.json está quebrado.", 400)
        if not isinstance(m, dict): return None, ("engine.json está quebrado.", 400)
        cid, name, skill = (str(m.get(k) or "") for k in ("id", "name", "skill"))
        if not re.fullmatch(r"[a-z0-9][a-z0-9_]{0,31}", cid) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", skill) \
                or not re.fullmatch(r"[\w][\w ()&'!,.+-]{0,39}", name) or name.endswith("."):
            return None, ("engine.json precisa de id, name e skill válidos.", 400)
        if f"{top}skill/SKILL.md" not in names: return None, ("Falta skill/SKILL.md no pacote.", 400)
        dest = {"skill/": os.path.join(SKILLS, skill), "engine/": os.path.join(VIDEOS, cid)}
        files = []
        for n in names:
            rel = n[len(top):]
            d = next((d for p, d in dest.items() if rel.startswith(p)), None)
            if d is None: continue
            out = os.path.realpath(os.path.join(d, rel.split("/", 1)[1]))
            if not out.startswith(os.path.realpath(d) + os.sep): return None, (f"Caminho inválido no pacote: {n}", 400)
            files.append((n, out))
        with CONVS:
            try: user = read_user_channels()
            except (OSError, ValueError): return None, ("Não consegui ler channels.json.", 500)
            mine = next((c for c in user if isinstance(c, dict) and c.get("id") == cid), None)
            if cid in CH and not mine: return None, (f'"{cid}" já é um canal deste app.', 409)
            if any(c["name"].casefold() == name.casefold() and c["id"] != cid for c in CHANNELS): return None, ("Já existe um canal com esse nome.", 409)
            if (mine or any(os.path.exists(d) for d in dest.values())) and not overwrite:
                return None, ({"exists": name, "version": (mine or {}).get("engine", "")}, 409)
            for n, out in files:
                os.makedirs(os.path.dirname(out), exist_ok=True)
                with z.open(n) as src, open(out, "wb") as f: shutil.copyfileobj(src, f)
            os.makedirs(dest["engine/"], exist_ok=True)
            words = [w for w in cid.split("_") if w]
            c = {"id": cid, "name": name, "mono": str(m.get("mono") or (words[0][0] + words[1][0] if len(words) > 1 else words[0][:2]))[:2].upper(),
                 "about": str(m.get("about") or "")[:80], "skill": skill, "cwd": dest["engine/"], "layout": "generic",
                 "engine": str(m.get("version") or "")[:20], "needs": m.get("needs") if isinstance(m.get("needs"), dict) else {},
                 "commands": commands_of(m), "created": (mine or {}).get("created") or time.strftime("%Y-%m-%d %H:%M")}
            with open(CHJSON, "w", encoding="utf-8") as f:
                json.dump([c if x is mine else x for x in user] + ([] if mine else [c]), f, ensure_ascii=False, indent=1)
            if cid in CH: CH[cid].update(c)
            else: CHANNELS.append(c); CH[cid] = c
    return {"id": cid, "name": name, "files": len(files), "missing": lacking(needs_of(c))}, None


EXPORTS = os.path.join(ROOT, "exports")  # engine packs made by "Export engine"; kept out of git
NOT_ENGINE = {"refs", "__pycache__", ".git", "_analytics"}  # reference videos (other people's work), caches and the channel's numbers stay home
SECRET = re.compile(r"(^\.env|\.key$|\.pem$|^youtube\.json$|^instagram\.json$|^remote\.json$|^keys\.json$|token)", re.I)


def export_engine(c):
    """A channel as an engine pack others can import: engine.json, skill/ and engine/ (the channel root minus its
    episodes, the reference videos and anything that looks like a secret). Returns (path, files, bytes)."""
    import zipfile
    skill = os.path.join(SKILLS, c["skill"])
    if not os.path.isfile(os.path.join(skill, "SKILL.md")): raise ValueError("no skill")
    eps = {os.path.realpath(f) for _, f, _ in scan(c)}
    files = []
    for base, arc in ((skill, "skill"), (c["cwd"], "engine")):
        for d, dirs, names in os.walk(base):
            dirs[:] = [x for x in dirs if x not in NOT_ENGINE and os.path.realpath(os.path.join(d, x)) not in eps]
            files += [(os.path.join(d, n), arc + "/" + os.path.relpath(os.path.join(d, n), base).replace(os.sep, "/"))
                      for n in names if not SECRET.search(n) and not n.endswith(".pyc")]
    warn, keys = portability(c, files)
    n = needs_of(c); n["env"] = sorted(set(n["env"]) | keys)  # a key the code reads is asked for on the other PC's Configuração page
    man = {"id": c["id"], "name": c["name"], "about": c.get("about", ""), "skill": c["skill"], "version": c.get("engine") or "1.0",
           "mono": c.get("mono", ""), "needs": n, **({"commands": cm} if (cm := commands(c)) else {})}
    os.makedirs(EXPORTS, exist_ok=True)
    out = os.path.join(EXPORTS, f"{c['id']}_{man['version']}.zip")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("engine.json", json.dumps(man, ensure_ascii=False, indent=1))
        for src, arc in files: z.write(src, arc)
    return out, len(files), os.path.getsize(out), warn


TEXT_EXT = (".md", ".py", ".json", ".ps1", ".txt", ".cmd", ".bat", ".js", ".yml", ".yaml", ".toml")


def portability(c, files):
    """What would tie a pack to this PC: this user's home or a network share written in a file, or another skill of this
    PC that does not go in the pack. Also the *_API_KEY names its files read. Returns ([warning, ...], {key, ...})."""
    home = os.path.expanduser("~").lower()
    others = [n for n in (os.listdir(SKILLS) if os.path.isdir(SKILLS) else []) if "-" in n and n != c["skill"]]  # one-word names hit plain words
    warn, keys = [], set()
    for src, arc in files:
        if not src.lower().endswith(TEXT_EXT) or os.path.getsize(src) > 2_000_000: continue
        try:
            with open(src, encoding="utf-8", errors="replace") as f: t = f.read()
        except OSError: continue
        flat = t.lower().replace("\\\\", "\\").replace("/", "\\")
        if home in flat or re.search(r"\\\\\d{1,3}(?:\.\d{1,3}){3}\\", flat):
            warn.append(f"{arc}: " + L("caminho deste PC", "a path of this PC", "una ruta de este PC"))
        used = [s for s in others if re.search(rf"(?<![\w-]){re.escape(s)}(?![\w-])", t)]
        if used: warn.append(f"{arc}: " + L("usa a skill ", "uses the skill ", "usa la skill ") + ", ".join(used) + L(", que não vai no pacote", ", which is not in the pack", ", que no va en el paquete"))
        keys |= set(re.findall(r"\b[A-Z][A-Z0-9_]*_API_KEY\b", t))
    return warn, keys


CMDS = ("frame", "stills", "test", "final")  # what an engine.json "commands" block may name


def commands_of(m):
    """engine.json "commands": {"frame": "python _engine/make.py frame {ep} {t}", ...}, only the known names."""
    cm = m.get("commands") if isinstance(m.get("commands"), dict) else {}
    return {k: str(cm[k])[:300] for k in CMDS if isinstance(cm.get(k), str) and cm[k].strip()}


def engine_json(c):
    """<channel folder>/engine.json as a dict, or None. A channel made in the app writes its own there; edits count at once."""
    try:
        with open(os.path.join(c["cwd"], "engine.json"), encoding="utf-8") as f: m = json.load(f)
    except (OSError, ValueError): return None
    return m if isinstance(m, dict) else None


def commands(c):
    """The channel's engine commands: its engine.json when it has a "commands" block, else what the pack or channel list gave."""
    m = engine_json(c)
    return commands_of(m) if m and "commands" in m else dict(c.get("commands") or {})


def needs_of(c):
    """{"programs": [...], "env": [...]}: what the channel needs on this PC, from its engine.json or else its pack."""
    m = engine_json(c)
    n = m["needs"] if m and isinstance(m.get("needs"), dict) else c.get("needs") if isinstance(c.get("needs"), dict) else {}
    return {k: [x for x in (n.get(k) if isinstance(n.get(k), list) else []) if isinstance(x, str) and x][:20] for k in ("programs", "env")}


# How Configuração helps with a program a channel needs: the winget package that installs it, the official download page,
# and the folders a normal install puts it in when it does not go on PATH (Blender, for one, never does).
PROGRAMS = {
    "blender": {"winget": "BlenderFoundation.Blender", "url": "https://www.blender.org/download/",
                "dirs": [r"%ProgramFiles%\Blender Foundation\Blender*", r"%LOCALAPPDATA%\Programs\Blender Foundation\Blender*"]},
    "ffmpeg": {"fix": "ffmpeg", "url": "https://www.gyan.dev/ffmpeg/builds/"},
    "ffprobe": {"fix": "ffmpeg", "url": "https://www.gyan.dev/ffmpeg/builds/"},
    "yt-dlp": {"fix": "ytdlp", "url": "https://github.com/yt-dlp/yt-dlp#installation"},
    "node": {"winget": "OpenJS.NodeJS.LTS", "url": "https://nodejs.org/en/download"},
    "npx": {"winget": "OpenJS.NodeJS.LTS", "url": "https://nodejs.org/en/download"},
    "python": {"winget": "Python.Python.3.13", "url": "https://www.python.org/downloads/"},
    "git": {"winget": "Git.Git", "url": "https://git-scm.com/download/win"},
}


def find_program(name):
    """Where a program is: on PATH, or in a known install folder of PROGRAMS (newest version first). "" if nowhere."""
    hit = shutil.which(name)
    if hit or os.name != "nt": return hit or ""
    for d in PROGRAMS.get(name, {}).get("dirs", []):
        for f in sorted(glob.glob(os.path.join(os.path.expandvars(d), name + ".exe")), reverse=True):
            return f
    return ""


def lacking(n):
    """The programs not on this PC and the keys not set, of a needs_of() dict."""
    return [p for p in n["programs"] if not find_program(p)] + [e for e in n["env"] if not os.environ.get(e)]


RUNS, RUNS_LOCK = {}, threading.Lock()  # channel id: {cmd, slug, code, log}: the engine command last run from the Review tab (one at a time per channel)


ENGINE_TIMEOUT = 3 * 3600  # s; a hung engine would keep the channel "busy" until the app restarts


def engine_args(c, tpl, ep, t):
    """A command template as argv, never through a shell. {ep} is the episode folder relative to the channel folder.
    Only python (run with the app's own Python, so the Store's python alias or an old PATH cannot get in the way) or a
    program inside the channel folder: an imported pack cannot start any other program from a Review button."""
    import shlex
    args = [a[1:-1] if len(a) > 1 and a[0] == a[-1] == '"' else a for a in shlex.split(tpl, posix=False)]  # keeps C:\ paths
    args = [a.replace("{ep}", ep).replace("{t}", f"{t:.2f}") for a in args]
    if not args: raise ValueError("empty command")
    if args[0].lower() in ("python", "python3", "py", "python.exe"):
        exe = os.path.join(os.path.dirname(sys.executable), "python.exe" if os.name == "nt" else os.path.basename(sys.executable))
        args[0] = exe if os.path.isfile(exe) else sys.executable  # pythonw under the shortcut: its python.exe sits next to it
    elif not ((p := os.path.realpath(os.path.join(c["cwd"], args[0]))).startswith(os.path.realpath(c["cwd"]) + os.sep) and os.path.isfile(p)):
        raise ValueError("the command must start with python or a program in the channel folder")
    return args


def engine_cmd(c, slug, cmd, t=0.0, folder=None):
    """Run one of the channel's engine commands in its folder, in the background, {ep} and {t} filled in per argument.
    Returns the run (see RUNS); "frame" adds the png it printed last, when readable."""
    tpl = commands(c).get(cmd)
    if not tpl: raise ValueError("no such command")
    if slug.startswith("-"): raise ValueError("bad episode name")  # would read as an option
    args = engine_args(c, tpl, os.path.relpath(folder, c["cwd"]) if folder else slug, t)
    log = os.path.join(LOGS, "editor", c["id"], f"{slug}_{cmd}.log")
    os.makedirs(os.path.dirname(log), exist_ok=True)
    with RUNS_LOCK:
        if (RUNS.get(c["id"]) or {}).get("code", 0) is None: raise RuntimeError("busy")
        RUNS[c["id"]] = run = {"cmd": cmd, "slug": slug, "code": None, "log": log}
    def go():
        try:
            with open(log, "w", encoding="utf-8", errors="replace") as f:
                p = subprocess.run(args, cwd=c["cwd"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   text=True, errors="replace", timeout=ENGINE_TIMEOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                f.write(p.stdout)
            code, out = p.returncode, p.stdout
            if cmd == "frame" and code == 0:
                last = (out.strip().splitlines() or [""])[-1].strip()
                png = os.path.realpath(os.path.join(c["cwd"], last)) if last else ""
                if png.lower().endswith(".png") and os.path.isfile(png) and readable(png): run["png"] = png
                else: code, out = 1, out + "\nno png on the last line"
        except Exception as e: code, out = -1, f"{type(e).__name__}: {e}"  # any error ends the run, or the channel stays busy
        run["out"] = out; run["code"] = code  # code last: a poller that sees it also sees out and png
    threading.Thread(target=go, daemon=True).start()
    return run


QUEUE = os.path.join(LOGS, "queue.json")  # {channel id: [topic, ...]}: episodes to start one after another


def queue_get():
    try:
        with open(QUEUE, encoding="utf-8") as f: q = json.load(f)
        return q if isinstance(q, dict) else {}
    except (OSError, ValueError): return {}


QLOCK = threading.Lock()  # the queue loop pops while the UI adds or removes: one read-change-write at a time


def queue_edit(cid, fn):
    """fn(current topics) -> new topics, read and written under QLOCK. Returns the saved list."""
    with QLOCK:
        q = queue_get(); q[cid] = [str(x).strip()[:300] for x in fn(list(q.get(cid, []))) if str(x).strip()][:50]
        os.makedirs(LOGS, exist_ok=True)
        with open(QUEUE, "w", encoding="utf-8") as f: json.dump(q, f, ensure_ascii=False, indent=1)
        return q[cid]


def queue_set(cid, topics): return queue_edit(cid, lambda _: topics)


def queue_op(cid, body):
    """The Ideias page and the channel's queue box: {"add": topic, "first"?: bool} | {"remove": topic} | {"up": topic} | {"topics": [...]}."""
    def fn(q):
        if isinstance(body.get("topics"), list): return body["topics"]
        t = str(body.get("add") or body.get("remove") or body.get("up") or "").strip()[:300]
        if "add" in body: return ([t] + q if body.get("first") else q + [t]) if t and t not in q else q
        if "remove" in body: return [x for x in q if x != t]
        if "up" in body and t in q and (i := q.index(t)) > 0: q[i - 1], q[i] = q[i], q[i - 1]
        return q
    return queue_edit(cid, fn)


def queue_tick():
    """Start the next queued topic of a channel once nothing of that channel is working and no new episode is under way.
    Each one runs to its script gate and waits there, so a night of queue = scripts to approve in the morning."""
    for cid, topics in queue_get().items():
        c = CH.get(cid)
        if not topics or not c: continue
        with CONVS:
            new = convs.get(f"{cid}:new")
            if any(s.running for s in convs.values() if s.ch is c) or f"{cid}:new" in epconv() or (new and new.session_id): continue
            got = []
            queue_edit(cid, lambda q: got.extend(q[:1]) or q[1:])  # pop under the lock: a topic the UI just removed is not started
            if not got: continue
            topic = got[0]
            s = conv(cid, "new"); s.new_at = time.time()
        if mode_get(cid)["mode"] == "auto":
            s.say(L(f"Episódio novo da fila do Video Studio, sobre: {topic}\nModo automático: siga a skill do canal do começo até a entrega, sem parar e sem me perguntar nada.",
                    f"New episode from the Video Studio queue, about: {topic}\nAutomatic mode: follow the channel's skill from start to delivery, without stopping or asking me anything.",
                    f"Episodio nuevo de la cola de Video Studio, sobre: {topic}\nModo automático: sigue la skill del canal de principio a entrega, sin parar ni preguntarme nada."))
            continue
        s.say(L(f"Episódio novo da fila do Video Studio, sobre: {topic}\nSiga a skill do canal: crie a pasta do episódio, escolha você o melhor ângulo, "
                "escreva o roteiro e pare no portão do roteiro para eu aprovar. Não me pergunte nada antes disso.",
                f"New episode from the Video Studio queue, about: {topic}\nFollow the channel's skill: make the episode folder, pick the best angle yourself, "
                "write the script and stop at the script gate for my OK. Do not ask me anything before that.",
                f"Episodio nuevo de la cola de Video Studio, sobre: {topic}\nSigue la skill del canal: crea la carpeta del episodio, elige tú el mejor ángulo, "
                "escribe el guion y detente en la puerta del guion para mi OK. No me preguntes nada antes de eso."))


def queue_loop():
    n = 0
    while True:
        time.sleep(20); n += 1
        try: queue_tick()
        except Exception as e: print("queue:", e, file=sys.stderr)
        if n % 6: continue
        try: auto_post_tick()
        except Exception as e: print("auto post:", repr(e), file=sys.stderr)


# ---------- automation per channel: review (every gate waits for you), mixed (only the script waits), auto (nothing waits) ----------
MODES_FILE = os.path.join(LOGS, "modes.json")  # {channel id: {"mode", "times": ["HH:MM", ...], "since": epoch}}
MODES = ("review", "mixed", "auto")


def modes_all():
    try:
        with open(MODES_FILE, encoding="utf-8") as f: m = json.load(f)
        return m if isinstance(m, dict) else {}
    except (OSError, ValueError): return {}


def mode_get(cid):
    m = modes_all().get(cid) or {}
    return {"mode": m.get("mode") if m.get("mode") in MODES else "review", "times": m.get("times") or ["18:00"], "since": m.get("since", 0)}


def mode_set(cid, mode, times):
    if mode not in MODES: raise ValueError("bad mode")
    times = sorted({t for t in (str(x).strip() for x in times or []) if re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t)})[:8] or ["18:00"]
    m = modes_all(); old = m.get(cid) or {}
    # since: only episodes delivered after automation went on post by themselves, never the old backlog
    since = old.get("since") if old.get("mode") in ("mixed", "auto") and mode != "review" else time.time()
    m[cid] = {"mode": mode, "times": times, "since": since}
    os.makedirs(LOGS, exist_ok=True)
    with open(MODES_FILE, "w", encoding="utf-8") as f: json.dump(m, f, indent=1)
    return mode_get(cid)


def next_slot(c, times, now=None):
    """The next free posting time of a channel (ISO 8601 UTC): its first daily time (local clock) that is 15 min away
    and after its latest scheduled or posted video. One video per time."""
    now = now or time.time()
    last = max([posted_at(s["yt"]) or 0 for s in (status(c, sl, f) for sl, f, _ in scan(c)) if s.get("yt")] + [0])
    start, day = max(now + 900, last + 60), datetime.fromtimestamp(max(now + 900, last + 60)).date()
    for d in range(60):
        for t in sorted(times):
            ts = datetime.combine(day + timedelta(days=d), datetime.strptime(t, "%H:%M").time()).timestamp()
            if ts >= start: return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return None


def auto_post_tick():
    """Mixed and auto channels: a delivered episode goes to YouTube by itself, public at the channel's next free time.
    One upload per channel at a time, so two episodes never take the same time. A failed one waits for the user (the
    error stays in UPLOADS until the app restarts)."""
    on = youtube.state()["channels"]
    for c in CHANNELS:
        m = mode_get(c["id"])
        if m["mode"] == "review" or c["id"] not in on or not os.path.isdir(c["cwd"]): continue
        with UP_LOCK:
            if any(u.get("running") for k, u in UPLOADS.items() if k.startswith(c["id"] + ":")): continue
            for sl, f, files in scan(c):
                k = f"{c['id']}:{sl}"
                if not files or k in UPLOADS or status(c, sl, f).get("yt"): continue
                path = newest(files)
                if os.path.getmtime(path) < m["since"]: continue
                inf = info(c, sl, f) or {}
                if not inf.get("title"): continue  # ponytail: no title in the script, no post; the episode waits for the user
                pa = next_slot(c, m["times"])
                if not pa: continue
                UPLOADS[k] = {"running": True, "pct": 0, "error": None, "title": youtube.clean(inf["title"], 100), "auto": True, "publish_at": pa}
                threading.Thread(target=yt_upload_job, args=(c, sl, path, inf["title"], inf.get("desc", ""), "public", pa, inf.get("tags", [])),
                                 daemon=True).start()
                break


AUTO_MSG = {  # added to an episode conversation's system prompt in mixed and auto channels
    "mixed": ("Este canal está no modo Misto do Video Studio: só o roteiro espera o OK do usuário. Depois desse OK, siga sozinho até a entrega, sem perguntar nada: ",
              "This channel is in Video Studio's Mixed mode: only the script waits for the user's OK. After that OK, carry on alone to the delivery without asking anything: ",
              "Este canal está en el modo Mixto de Video Studio: solo el guion espera el OK del usuario. Después de ese OK, sigue solo hasta la entrega sin preguntar nada: "),
    "auto": ("Este canal está no modo Automático do Video Studio: nenhuma etapa espera o usuário e ele não responde perguntas. Escolha você o ângulo, aprove você mesmo o roteiro e siga até a entrega: ",
             "This channel is in Video Studio's Automatic mode: no step waits for the user and nobody answers questions. Pick the angle yourself, approve the script yourself and carry on to the delivery: ",
             "Este canal está en el modo Automático de Video Studio: ninguna etapa espera al usuario y nadie responde preguntas. Elige tú el ángulo, aprueba tú mismo el guion y sigue hasta la entrega: "),
}


def auto_rules():
    """The mixed/auto rules in the UI language (L reads the prefs at call time)."""
    return L(
        "nas portas que seriam do usuário, aprove você mesmo depois das checagens da skill e grave em episode.json \"gates\": {\"<etapa>\": {\"by\": \"claude\", \"at\": \"AAAA-MM-DD HH:MM\"}}; "
        "um defeito visível que as checagens acham você corrige antes de aprovar. Entregue o final em entrega\\ com ## TITLE, ## DESCRIPTION e ## TAGS (separadas por vírgula) no roteiro; "
        "vídeo horizontal leva thumbnail 1280x720 em entrega\\thumb.jpg. O app posta no YouTube sozinho, agendado. Não faça a limpeza nem a retro: escreva as melhorias propostas em "
        "retro_pendente.md na pasta do episódio e grave a porta retro como by claude. Não mude skills nem engine.",
        "at the gates that would be the user's, approve yourself after the skill's checks and record in episode.json \"gates\": {\"<stage>\": {\"by\": \"claude\", \"at\": \"YYYY-MM-DD HH:MM\"}}; "
        "fix a visible defect the checks find before approving. Deliver the final in entrega\\ with ## TITLE, ## DESCRIPTION and ## TAGS (comma separated) in the script; "
        "a horizontal video gets a 1280x720 thumbnail at entrega\\thumb.jpg. The app posts to YouTube by itself, scheduled. Skip cleanup and the retro: write the proposed improvements to "
        "retro_pendente.md in the episode folder and record the retro gate as by claude. Do not change skills or the engine.",
        "en las puertas que serían del usuario, aprueba tú mismo después de las comprobaciones de la skill y graba en episode.json \"gates\": {\"<etapa>\": {\"by\": \"claude\", \"at\": \"AAAA-MM-DD HH:MM\"}}; "
        "corrige un defecto visible que encuentren las comprobaciones antes de aprobar. Entrega el final en entrega\\ con ## TITLE, ## DESCRIPTION y ## TAGS (separadas por comas) en el guion; "
        "un video horizontal lleva miniatura 1280x720 en entrega\\thumb.jpg. La app publica en YouTube sola, programado. No hagas la limpieza ni la retro: escribe las mejoras propuestas en "
        "retro_pendente.md en la carpeta del episodio y graba la puerta retro como by claude. No cambies skills ni el motor.")


def auto_msg(cid):
    """The system prompt lines of a mixed or auto channel, "" in review."""
    m = mode_get(cid)["mode"]
    if m == "review": return ""
    pt, en, es = AUTO_MSG[m]
    return " " + L(pt, en, es) + auto_rules()


def skills(*names):
    """The names whose skill is installed on this PC; the author's skills are not part of this repo."""
    return [n for n in names if os.path.isfile(os.path.join(SKILLS, n, "SKILL.md"))]


def style_msg(c):
    """First message of a new channel's style conversation; its cwd is the channel root."""
    models, rules = skills(*getattr(my_channels, "MODEL_SKILLS", ())), skills("shorts-quality", "render-farm")
    skill = os.path.join(SKILLS, c['skill'], 'SKILL.md')
    lay = ("<slug>\\script_v*.md (## TITLE, ## DESCRIPTION), <slug>\\episode.json, out\\vo*.wav, out\\stills\\*.png, "
           "out\\test_v*.mp4, out\\final_v*.mp4, out\\timeline.json (beats, words, shots for the Review timeline), entrega\\*.mp4, entrega\\ENTREGA.txt; "
           "for the Review tab: next to each out\\test_vN.mp4 / final_vN.mp4 a sidecar out\\test_vN.json (that render's beats, words, shots, "
           "sfx, stills with t and shot, checks; the format is in the example engine's README), and engine.json in this folder with "
           "\"commands\" (frame <ep> <t> printing the png path last, test, stills) and \"needs\" ({\"programs\": [...], \"env\": [API key names, never their values]}), as in the example engine.json")
    pt = (f'Você está criando um canal novo no Video Studio: "{c["name"]}". Esta pasta é a raiz do canal; cada episódio vai depois em <slug>\\.\n'
          "1. Leia _style\\brief.md e _style\\refs.txt.\n"
          "2. Se houver referências: links do YouTube, baixe com yt-dlp em _style\\refs\\ (link de canal: os ~8 Shorts mais vistos, ou os mais novos; diga quais). "
          "Caminhos locais (mp4 ou pasta): leia no lugar, nunca copie. Antes de downloads grandes ou de qualquer coisa que gaste créditos, me pergunte.\n"
          "3. Para cada referência, com ffmpeg/ffprobe: folha de contato, duração dos planos e cortes, palavras por segundo "
          "(não há whisper: use as legendas automáticas, yt-dlp --write-auto-subs --skip-download; sem legenda, me pergunte), "
          "o gancho dos primeiros 2 s, câmera, paleta, personagens, densidade de SFX e música, títulos. "
          "Sem referências, monte o estilo a partir do prompt.\n"
          "4. Escreva _style\\STYLE.md: o que faz funcionar; números (duração do plano, palavras/s, duração do vídeo); visual; som; "
          "fórmula da história; fórmula do título; quadros de exemplo (png em _style\\, o app mostra); e uma seção \"Não copiar\" "
          "(nomes, personagens, arte, música; a nossa marca própria no lugar).\n"
          f"5. Me peça no chat para aprovar o STYLE.md. Só depois do meu OK escreva a skill {skill}"
          + (f", no modelo das skills {' e '.join(models)} (leia)" if models else f", no modelo do engine de exemplo em {EXAMPLE} (leia o README, a skill e _engine\\make.py)")
          + (f", copiando para dentro dela as regras de {' e '.join(rules)} que valem para o canal (o canal tem que funcionar num PC sem essas skills; nada de caminhos deste PC)" if rules else ", sem caminhos deste PC")
          + f", com o layout de pastas que o app lê: {lay}.")
    en = (f'You are creating a new channel in Video Studio: "{c["name"]}". This folder is the channel root; each episode goes in <slug>\\ later.\n'
          "1. Read _style\\brief.md and _style\\refs.txt.\n"
          "2. If there are references: YouTube links, download them with yt-dlp into _style\\refs\\ (a channel link: its ~8 most viewed Shorts, or the newest; say which). "
          "Local paths (mp4 or folder): read them in place, never copy. Before big downloads or anything that spends credits, ask me.\n"
          "3. For each reference, with ffmpeg/ffprobe: contact sheet, shot lengths and cuts, words per second "
          "(there is no whisper: use the auto captions, yt-dlp --write-auto-subs --skip-download; no captions, ask me), "
          "the hook of the first 2 s, camera, palette, characters, SFX and music density, titles. "
          "No references: build the style from the prompt.\n"
          "4. Write _style\\STYLE.md: what makes it work; numbers (shot length, words/s, video length); look; sound; "
          "story formula; title formula; example frames (png in _style\\, the app shows them); and a \"Do not copy\" section "
          "(names, characters, art, music; our own brand instead).\n"
          f"5. Ask me in the chat to approve STYLE.md. Only after my OK, write the skill {skill}"
          + (f", modeled on the skills {' and '.join(models)} (read them)" if models else f", modeled on the example engine in {EXAMPLE} (read its README, skill and _engine\\make.py)")
          + (f", copying into it the rules of {' and '.join(rules)} that apply to the channel (the channel must work on a PC without those skills; no paths of this PC)" if rules else ", with no paths of this PC")
          + f", with the folder layout the app reads: {lay}.")
    es = (f'Estás creando un canal nuevo en Video Studio: "{c["name"]}". Esta carpeta es la raíz del canal; cada episodio va después en <slug>\\.\n'
          "1. Lee _style\\brief.md y _style\\refs.txt.\n"
          "2. Si hay referencias: enlaces de YouTube, descárgalos con yt-dlp en _style\\refs\\ (enlace de canal: sus ~8 Shorts más vistos, o los más nuevos; di cuáles). "
          "Rutas locales (mp4 o carpeta): léelas en su lugar, nunca copies. Antes de descargas grandes o de cualquier cosa que gaste créditos, pregúntame.\n"
          "3. Para cada referencia, con ffmpeg/ffprobe: hoja de contacto, duración de los planos y cortes, palabras por segundo "
          "(no hay whisper: usa los subtítulos automáticos, yt-dlp --write-auto-subs --skip-download; sin subtítulos, pregúntame), "
          "el gancho de los primeros 2 s, cámara, paleta, personajes, densidad de SFX y música, títulos. "
          "Sin referencias, arma el estilo a partir del prompt.\n"
          "4. Escribe _style\\STYLE.md: lo que lo hace funcionar; números (duración del plano, palabras/s, duración del video); imagen; sonido; "
          "fórmula de la historia; fórmula del título; fotogramas de ejemplo (png en _style\\, la app los muestra); y una sección \"No copiar\" "
          "(nombres, personajes, arte, música; nuestra marca propia en su lugar).\n"
          f"5. Pídeme en el chat que apruebe el STYLE.md. Solo después de mi OK escribe la skill {skill}"
          + (f", siguiendo el modelo de las skills {' y '.join(models)} (léelas)" if models else f", siguiendo el motor de ejemplo en {EXAMPLE} (lee su README, la skill y _engine\\make.py)")
          + (f", copiando dentro de ella las reglas de {' y '.join(rules)} que valen para el canal (el canal tiene que funcionar en un PC sin esas skills; nada de rutas de este PC)" if rules else ", sin rutas de este PC")
          + f", con la estructura de carpetas que lee la app: {lay}.")
    return L(pt, en, es)


# ---------- events to the UI ----------
class Bus:
    """Fan-out of UI events over SSE, with history so a reload replays the session."""
    def __init__(self):
        self.history, self.clients, self.lock = [], [], threading.Lock()

    def emit(self, keep=True, **ev):
        ev["t"] = time.time()
        with self.lock:
            if keep: self.history.append(ev)
            for q in self.clients: q.put(ev)

    def forget(self, k):
        with self.lock: self.history = [e for e in self.history if e.get("k") != k]

    def rekey(self, old, new):
        with self.lock:
            self.history = [e for e in self.history if e.get("k") != new]
            for e in self.history:
                if e.get("k") == old: e["k"] = new

    def subscribe(self):
        q = queue.Queue()
        with self.lock:
            for ev in self.history: q.put(ev)
            self.clients.append(q)
        return q

    def unsubscribe(self, q):
        with self.lock: self.clients.remove(q)


bus = Bus()


def summarize(name, inp):
    """One line for the chat: a shell command shows its plain description (what it does), not the script itself."""
    keys = ("description", "command") if name in ("Bash", "PowerShell") else ("command", "file_path", "pattern", "url", "description", "skill")
    for k in keys:
        if isinstance(inp, dict) and inp.get(k): return str(inp[k])[:300]
    return json.dumps(inp, ensure_ascii=False)[:300]


# ---------- consoles for background work ----------


def tail_console(sid, task, title):
    """A console that follows a background task's output file, written by Claude Code under %TEMP%\\claude."""
    q = lambda s: s.replace("'", "''")
    pat = os.path.join(tempfile.gettempdir(), "claude", "*", sid, "tasks", task + ".output")
    ps = (f"$host.UI.RawUI.WindowTitle = '{q(title)}'; "
          f"while (-not ($f = Get-ChildItem '{q(pat)}' -ErrorAction SilentlyContinue | Select-Object -First 1)) {{ Start-Sleep 1 }}; "
          f"Get-Content -LiteralPath $f.FullName -Wait -Tail 80")
    subprocess.Popen(["powershell", "-NoProfile", "-NoExit", "-Command", ps], creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))


def task_output(sid, task, size=24000):
    f = next(iter(glob.glob(os.path.join(tempfile.gettempdir(), "claude", "*", sid, "tasks", task + ".output"))), None)
    if not f: return ""
    with open(f, "rb") as fh:
        fh.seek(max(0, os.path.getsize(f) - size))
        return fh.read().decode("utf-8", "replace")


# ---------- plan limits and Claude Code conversations on disk ----------
PROJECTS = os.path.join(os.path.expanduser("~"), ".claude", "projects")
LIMITS = os.path.join(LOGS, "limits.json")
EPCONV = os.path.join(LOGS, "episodes.json")  # "channel:slug" -> the app's own session for that episode
_counts = {}


def episode_conv(ch, slug):
    """The outside conversation that worked most on this episode, by how often it names the episode's folders."""
    if ch.get("layout") == "generic":
        d = [os.path.basename(ch["cwd"])] + ([ch["eps"]] if ch.get("eps") else [])
        needles = ("\\\\".join(d + [slug]).encode(), "/".join(d + [slug]).encode())
    else: needles = my_channels.needles(ch, slug)
    best, top = None, 20  # fewer mentions is a passing reference
    for f in glob.glob(os.path.join(PROJECTS, re.sub(r"[^A-Za-z0-9]", "-", DESK) + "*", "*.jsonl")):
        if os.path.basename(os.path.dirname(f)) == re.sub(r"[^A-Za-z0-9]", "-", ROOT): continue  # the app's own dev chats
        mt, key = os.path.getmtime(f), (f, needles)
        if _counts.get(key, (None,))[0] != mt:
            with open(f, "rb") as fh: b = fh.read()
            _counts[key] = (mt, sum(b.count(n) for n in needles))
        if _counts[key][1] > top: best, top = os.path.basename(f)[:-6], _counts[key][1]
    return best


def epconv():
    try:
        with open(EPCONV, encoding="utf-8") as f: return json.load(f)
    except (OSError, ValueError): return {}


def load_limits():
    """Newest of: what a session in the app last saw, and what any Claude Code window cached in ~/.claude.json."""
    best = None
    try:
        with open(LIMITS, encoding="utf-8") as f: best = json.load(f)
    except (OSError, ValueError): pass
    try:
        with open(os.path.expanduser("~/.claude.json"), encoding="utf-8") as f: c = json.load(f).get("cachedUsageUtilization") or {}
        u = c.get("utilization") or {}
        w = {k: {"utilization": u[k]["utilization"] / 100,
                 "resetsAt": datetime.fromisoformat(u[k]["resets_at"]).timestamp()} for k in ("five_hour", "seven_day") if u.get(k)}
        if w and c.get("fetchedAtMs", 0) / 1000 > (best or {}).get("seen", 0): best = w | {"seen": c["fetchedAtMs"] / 1000}
    except (OSError, ValueError, KeyError, TypeError): pass
    return best


def _texts(m):
    """Readable text of a transcript line: user prompts and assistant replies, not tool traffic or reminders."""
    if m.get("type") not in ("user", "assistant") or m.get("isMeta") or m.get("isSidechain") or m.get("isCompactSummary"): return []
    c = m.get("message", {}).get("content")
    parts = [c] if isinstance(c, str) else [b.get("text", "") for b in c or [] if b.get("type") == "text"]
    return [t.strip() for t in parts if t.strip() and not t.lstrip().startswith("<")]


def conversations(limit=25):
    """Recent Claude Code conversations (terminal, desktop app, this app), newest first."""
    out = []
    for f in sorted(glob.glob(os.path.join(PROJECTS, "*", "*.jsonl")), key=os.path.getmtime, reverse=True)[:limit]:
        cwd = title = None
        with open(f, encoding="utf-8", errors="replace") as fh:
            for i, line in enumerate(fh):
                if i > 400 or (cwd and title): break
                try: m = json.loads(line)
                except ValueError: continue
                cwd = cwd or m.get("cwd")
                if not title and m.get("type") == "user": title = (_texts(m) or [None])[0]
        if cwd and title and "\\AppData\\Local\\Temp\\" not in cwd:
            out.append({"id": os.path.basename(f)[:-6], "cwd": cwd, "title": title[:120],
                        "at": os.path.getmtime(f), "mb": round(os.path.getsize(f) / 1e6, 1)})
    return out


def history(sid, keep=30):
    """The last messages of a conversation, to show in the chat when it is opened."""
    f = next(iter(glob.glob(os.path.join(PROJECTS, "*", sid + ".jsonl"))), None)
    if not f: return None, []
    msgs, cwd = [], None
    with open(f, "rb") as fh:
        fh.seek(max(0, os.path.getsize(f) - (30 << 20)))
        for line in fh:
            try: m = json.loads(line.decode("utf-8", "replace"))
            except ValueError: continue
            cwd = m.get("cwd") or cwd
            msgs += [(m["type"], t) for t in _texts(m)]
    return cwd, msgs[-keep:]


# ---------- one Claude Code session per episode ----------
def claude_exe():
    """The real claude.exe: the npm claude.cmd shim goes through cmd.exe, which flashes a console
    and reads the < > in the system prompt as redirections."""
    w = shutil.which("claude") or "claude"
    exe = os.path.join(os.path.dirname(w), "node_modules", "@anthropic-ai", "claude-code", "bin", "claude.exe")
    return exe if w.lower().endswith(".cmd") and os.path.isfile(exe) else w


EFFORTS = ("low", "medium", "high", "xhigh", "max")
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
class Claude:
    """Headless Claude Code. Restarts with --resume when the process ends."""
    def __init__(self, ch, ep=None, model="opus", effort="high"):
        self.ch, self.cwd, self.model, self.effort = ch, ch["cwd"], model, effort
        self.proc, self.session_id, self.wlock, self.n = None, None, threading.Lock(), 0
        self.pending = {}  # permission request id -> tool input, needed for the allow reply
        self.tasks = {}    # subagent task_id -> its Agent tool_use id (the node id in the UI)
        self.agents = set()
        self.fork = False  # resume an outside conversation as a copy, so its own window keeps working
        self.ep = ep       # the episode this conversation is about; None: a new one, until it makes its folder
        self.running = False
        self.quiet = 0     # replies to our own /effort commands, kept out of the chat
        self.new_at = None if ep else time.time()  # the first episode folder made after this is adopted
        self.shells = {}   # background task node id -> (session id, task id, description)
        self.cmds = {}     # tool_use id -> its shell command, to tell renders apart

    @property
    def key(self): return f"{self.ch['id']}:{self.ep or 'new'}"

    def emit(self, keep=True, **ev): bus.emit(keep, ch=self.ch["id"], k=self.key, **ev)

    def _prompt(self):
        talk = lambda: LANGS.get(load_prefs().get("lang"), "pt-BR")
        c = self.ch
        if self.ep == "_analytics":
            return (f"Você está no Video Studio analisando os números do canal {c['name']} (skill {c['skill']}) para sugerir mudanças. "
                    f"Fale com o usuário em {talk()}. O YouTube é a plataforma principal. Dados: _analytics\\youtube.md (resumo) e "
                    f"_analytics\\youtube.json (tudo, com descrições e a curva de retenção). Os episódios ficam nas pastas <slug> do canal; em youtube.json, o campo folder dá a pasta de cada vídeo (também de outros canais do app). "
                    f"Uma análise nova vai em _analytics\\ANALISE.json, no formato que a mensagem pede. Não mude a skill nem a engine sem o OK do usuário.")
        if self.ep == "_numbers":
            return (f"Você está no Video Studio, na aba Analytics do canal {c['name']} (skill {c['skill']}): o usuário olha o painel de números e tira dúvidas aqui. "
                    f"Fale com o usuário em {talk()}. Dados: _analytics\\youtube.md (resumo), _analytics\\youtube.json (tudo, com a curva de retenção) e "
                    f"_analytics\\videos\\<id>\\video.json (números de cada vídeo já aberto no app). Responda com os números. A análise completa do canal fica na aba Análises: "
                    f"não grave ANALISE.json aqui. Não mude a skill nem a engine sem o OK do usuário.")
        if m := AN_CMP.fullmatch(self.ep or ""):
            ids = m[1].split(".")
            return (f"Você está no Video Studio comparando {len(ids)} vídeos do canal {c['name']} (skill {c['skill']}), numerados pelo app nesta ordem: "
                    f"{', '.join(f'{i + 1} = {v}' for i, v in enumerate(ids))} (ids do YouTube). Fale com o usuário em {talk()}. "
                    f"Dados: a entrada de cada vídeo em _analytics\\youtube.json (o campo folder dá a pasta do episódio, com roteiro e timeline) e "
                    f"_analytics\\videos\\<id>\\video.json (views por dia, tráfego, curva de retenção). Explique as diferenças pelos números, pelo roteiro e pelos planos. "
                    f"Uma análise nova vai em _analytics\\cmp\\{m[1]}\\ANALISE.json, no formato que a mensagem pede. Não mude a skill nem a engine sem o OK do usuário.")
        if m := AN_EP.fullmatch(self.ep or ""):
            return (f"Você está no Video Studio analisando um vídeo do canal {c['name']} (skill {c['skill']}): o vídeo {m[1]} no YouTube. "
                    f"Fale com o usuário em {talk()}. Dados: a entrada do vídeo em _analytics\\youtube.json (e os outros vídeos, para a média do canal) e "
                    f"_analytics\\videos\\{m[1]}\\video.json (views por dia, tráfego, curva de retenção). O campo folder em youtube.json dá a pasta do episódio (roteiro, timeline). "
                    f"Uma análise nova vai em _analytics\\videos\\{m[1]}\\ANALISE.json, no formato que a mensagem pede. Não mude a skill nem a engine sem o OK do usuário.")
        if self.ep == "_style":
            return (f"Você está no Video Studio criando o estilo do canal novo {c['name']}. Fale com o usuário em {talk()}. "
                    f"A skill {c['skill']} ainda não existe: escreva-a só depois que o usuário aprovar _style\\STYLE.md.")
        sq = c.get("layout") != "generic" and skills("shorts-quality")  # an app channel's skill carries its own rules: same on every PC
        p = (f"Você está no Video Studio, no canal {c['name']}. Use a skill {c['skill']}{' e a shorts-quality' if sq else ''}. "
             f"Fale com o usuário em {talk()}. Ao entregar um episódio, copie o final para "
             f"{os.path.join(ENTREGAS, c['name'])}\\<slug>\\ sem sobrescrever nada. "
             f"Quando o usuário aprovar uma etapa no chat, grave na pasta do episódio, em episode.json, "
             f'"gates": {{"<etapa>": {{"by": "user", "at": "AAAA-MM-DD HH:MM"}}}}. '
             f"Etapas: {', '.join(i for i, *_ in STAGES)}. O app mostra o estado a partir dos arquivos; "
             f"não gaste tokens listando pastas que a mensagem já descreve. "
             f"Stills para o usuário avaliar: um PNG por quadro, inteiro (no tamanho do vídeo, 1080x1920 ou 1920x1080, ou o do teste), em out\\stills\\still_<frame>.png; "
             f"nunca uma folha de contato com vários quadros lado a lado: o usuário não consegue avaliar. "
             f"Folhas de contato são só para a sua própria revisão e ficam fora de out\\stills (por exemplo out\\review). "
             f"Numa revisão de stills, apague os PNGs antigos dos quadros refeitos antes de gravar os novos: "
             f"a pasta de stills só guarda a rodada atual, nunca os velhos ao lado dos novos. "
             f"A thumbnail escolhida do episódio fica em entrega\\thumb.jpg (ou .png, até 2 MB) e as tags em ## TAGS no roteiro: o app manda as duas ao postar.")
        return (p + (f" Estilo deste canal: {c['style']}." if c.get("style") else "") + auto_msg(c["id"])
                + (f" Episódio atual: {self.ep}." if self.ep else " O usuário quer um episódio novo.")
                + (" Números do canal no YouTube: _analytics\\youtube.md; conclusões da última análise: _analytics\\ANALISE.json."
                   " Leia antes de propor temas, títulos ou roteiros. O checklist do episódio (episode.json, todo) vem do next dessa análise: siga-o." if os.path.isfile(os.path.join(c["cwd"], "_analytics", "youtube.md")) else "")
                + " Outras conversas do app podem estar trabalhando em outros episódios ao mesmo tempo: GPU um job por vez,"
                  " confira Get-Process blender e python antes de usar. Rode renders e TTS longos em segundo plano"
                  " (run_in_background), assim o app mostra o progresso num console.")

    def _start(self):
        cmd = [claude_exe(), "-p", "--verbose", "--include-partial-messages",
               "--input-format", "stream-json", "--output-format", "stream-json",
               "--permission-prompt-tool", "stdio", "--forward-subagent-text",
               "--model", self.model, "--effort", self.effort, "--append-system-prompt", self._prompt()]
        if self.session_id: cmd += ["--resume", self.session_id]
        self.base = None if self.session_id else (0, 0, 0)  # a resumed process reports the old conversation's totals too
        if self.fork: cmd += ["--fork-session"]; self.fork = False
        os.makedirs(LOGS, exist_ok=True)
        self.proc = subprocess.Popen(cmd, cwd=self.cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=open(os.path.join(LOGS, "claude.stderr.log"), "a"),
                                     text=True, encoding="utf-8", bufsize=1,
                                     creationflags=NOWIN)
        threading.Thread(target=self._read, args=(self.proc,), daemon=True).start()
        self._control({"subtype": "initialize"})
        self.emit(ev="status", state="starting")

    def alive(self): return self.proc and self.proc.poll() is None

    def _send(self, msg):
        with self.wlock:
            self.proc.stdin.write(json.dumps(msg) + "\n"); self.proc.stdin.flush()

    def _control(self, request):
        if self.alive():
            self.n += 1
            self._send({"type": "control_request", "request_id": f"ss{self.n}", "request": request})

    def say(self, text):
        lang = load_prefs().get("lang", "pt")
        if self.alive() and getattr(self, "lang", lang) != lang:
            text += "\n\n" + L("(Fale comigo em pt-BR a partir de agora.)", "(Talk to me in English from now on.)", "(Háblame en español a partir de ahora.)")
        self.lang = lang
        if not self.alive(): self._start()
        self.running = True
        self.emit(ev="user", text=text)
        self.emit(ev="status", state="running")
        self._send({"type": "user", "message": {"role": "user", "content": text}})

    def answer(self, rid, allow, answers=None):
        inp = self.pending.pop(rid, None)
        if inp is None: return
        if answers: inp = inp | {"answers": answers}  # AskUserQuestion: {question text: chosen label(s)}
        r = {"behavior": "allow", "updatedInput": inp} if allow else \
            {"behavior": "deny", "message": "O usuário negou no Video Studio."}
        self._send({"type": "control_response", "response": {"subtype": "success", "request_id": rid, "response": r}})
        self.emit(ev="perm_done", rid=rid, allow=allow, answers=answers)

    RISKY = re.compile(r"\b(rm|rmdir|del|erase|Remove-Item|Clear-Content|shutdown|Stop-Computer|Restart-Computer)\b|git\s+(push|reset|clean)|--force", re.I)

    def _auto_perm(self, rid, tool, inp):
        """Mixed and auto channels answer Claude's permission asks themselves, except deletes, pushes and shutdowns: those
        still wait for the user, and the phone is told. Auto also sends questions back to Claude. True = answered."""
        mode = mode_get(self.ch["id"])["mode"]
        if mode == "review" or (self.ep or "").startswith("_"): return False
        if tool == "AskUserQuestion":
            if mode != "auto": return False
            self.pending.pop(rid, None)
            self._send({"type": "control_response", "response": {"subtype": "success", "request_id": rid, "response": {
                "behavior": "deny", "message": L("Modo automático: ninguém responde perguntas. Decida você pela skill e siga.",
                                                 "Automatic mode: nobody answers questions. Decide yourself by the skill and carry on.",
                                                 "Modo automático: nadie responde preguntas. Decide tú por la skill y sigue.")}}})
            return True
        if not self.RISKY.search(json.dumps(inp, ensure_ascii=False)):
            self.answer(rid, True)
            self.emit(ev="text", agent=None, text=L("Permitido pelo modo automático: ", "Allowed by automatic mode: ", "Permitido por el modo automático: ") + summarize(tool, inp))
            return True
        if REMOTE and REMOTE.get("ntfy"):
            ntfy(REMOTE["ntfy"], L(f"{self.ch['name']} espera você: ", f"{self.ch['name']} waits for you: ", f"{self.ch['name']} te espera: ") + summarize(tool, inp)[:200], "default")
        return False

    def interrupt(self): self._control({"subtype": "interrupt"})

    def stop_agent(self, node_id):
        task = next((k for k, v in self.tasks.items() if v == node_id), None)
        if task: self._control({"subtype": "stop_task", "task_id": task})

    def set_model(self, model):
        self.model = model
        self._control({"subtype": "set_model", "model": model})
        self.emit(ev="model", model=model)

    def set_effort(self, effort):
        """Takes effect on the running process through /effort, and on the next start through --effort."""
        if effort not in EFFORTS: return
        self.effort = effort
        if self.alive():
            self.quiet += 1
            self._send({"type": "user", "message": {"role": "user", "content": f"/effort {effort}"}})
        self.emit(ev="effort", effort=effort)

    def terminal(self, text):
        """Interactive Claude Code in its own window, on a copy of this conversation, running the command.
        A copy, so the terminal and the app never write to the same conversation at once."""
        cmd = [claude_exe()] + (["--resume", self.session_id, "--fork-session"] if self.session_id else []) + [text]
        subprocess.Popen(cmd, cwd=self.cwd, creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))

    def _adopt(self):
        if self.ep or not self.new_at: return
        made = [(os.path.getctime(f), s) for s, f, _ in scan(self.ch) if os.path.getctime(f) >= self.new_at]
        if not made: return
        with CONVS:  # the new episode's conversation becomes that episode's
            old, slug = self.key, min(made)[1]
            other = convs.pop(f"{self.ch['id']}:{slug}", None)
            if other and other.alive(): other.proc.terminate()
            self.ep, self.new_at = slug, None
            convs[self.key] = convs.pop(old)
            bus.rekey(old, self.key)
            self._remember()
            self.emit(ev="episode", slug=slug, old=old)

    def reset(self):
        """Start a fresh conversation for this channel."""
        if self.alive(): self.proc.terminate()
        self.proc, self.session_id, self.cwd, self.fork, self.running = None, None, self.ch["cwd"], False, False
        self.pending.clear(); self.tasks.clear(); self.agents.clear(); self.shells.clear()
        bus.forget(self.key)
        self.emit(ev="reset")

    def attach(self, sid, fork=True):
        """Continue a conversation started elsewhere (terminal, desktop app) in this channel."""
        cwd, msgs = history(sid)
        if not cwd: return False
        self.reset()
        self.session_id, self.cwd, self.fork = sid, cwd, fork
        self.emit(ev="attached", cwd=cwd)
        for kind, text in msgs: self.emit(ev="user" if kind == "user" else "text", agent=None, text=text, hist=True)
        return True

    def restore(self):
        """On first open: the app's own conversation for this episode, else a copy of the outside one that made it.
        The new episode's is saved as "<channel>:new" until it makes its folder."""
        saved = epconv().get(self.key)
        if not self.ep:
            if saved and self.attach(saved[0], fork=False): self.new_at = saved[1]
            return
        found = saved or episode_conv(self.ch, self.ep)
        if found and self.attach(found, fork=not saved): self._remember()

    def _remember(self):
        if not self.session_id or self.fork: return
        m, new = epconv(), f"{self.ch['id']}:new"
        if self.ep:
            m[f"{self.ch['id']}:{self.ep}"] = self.session_id
            if (m.get(new) or [None])[0] == self.session_id: del m[new]  # adopted: it has a folder now
        elif self.new_at: m[new] = [self.session_id, self.new_at]
        else: return
        with open(EPCONV, "w", encoding="utf-8") as f: json.dump(m, f, indent=1)

    def _read(self, proc):
        raw = open(os.path.join(LOGS, "claude.jsonl"), "a", encoding="utf-8")
        for line in proc.stdout:
            raw.write(line); raw.flush()
            try: m = json.loads(line)
            except ValueError: continue
            if proc is not self.proc: break  # reset while reading
            t, sub, parent = m.get("type"), m.get("subtype"), m.get("parent_tool_use_id")
            if self.quiet:
                if t == "result": self.quiet -= 1
                if t in ("assistant", "result", "stream_event"): continue
            if t == "stream_event":
                d = (m.get("event") or {}).get("delta") or {}
                if not parent and d.get("type") == "text_delta": self.emit(False, ev="delta", text=d.get("text", ""))
                continue
            if t == "system" and sub == "thinking_tokens":
                if not parent: self.emit(False, ev="thinking", tokens=m.get("estimated_tokens"))
                continue
            if t == "system" and sub == "init":
                self.session_id = m.get("session_id")
                self._remember()
                self.emit(ev="init", session_id=self.session_id, model=m.get("model"), auth=m.get("apiKeySource"))
            elif t == "system" and sub in ("task_started", "task_progress"):
                self.tasks[m["task_id"]] = m.get("tool_use_id")
                if sub == "task_started" and m.get("task_type") != "local_agent" and m.get("is_backgrounded"):
                    tid, desc = m.get("tool_use_id"), m.get("description", "")
                    self.shells[tid] = (m.get("session_id") or self.session_id, m["task_id"], desc)
                    self.emit(ev="shell_start", id=tid, desc=desc, parent=self.tasks.get(m.get("parent_task_id")),
                              cmd=self.cmds.get(tid, ""))
                u = m.get("usage") or {}
                self.emit(ev="agent_progress", id=m.get("tool_use_id"), desc=m.get("description", ""),
                          tokens=u.get("total_tokens"))
            elif t == "system" and sub == "task_notification":  # subagent really ended
                self.emit(ev="agent_end", id=m.get("tool_use_id") or self.tasks.get(m["task_id"]),
                          status=m.get("status"), summary=m.get("summary", ""))
            elif t == "assistant":
                if parent in self.agents and m["message"].get("model"):  # the model the subagent really runs on
                    self.emit(False, ev="agent_model", id=parent, model=m["message"]["model"])
                for c in m["message"]["content"]:
                    if c["type"] == "text" and c["text"].strip():
                        self.emit(ev="text", agent=parent, text=c["text"])
                    elif c["type"] == "tool_use":
                        inp = c.get("input", {})
                        if c["name"] in ("Agent", "Task"):
                            self.agents.add(c["id"])
                            self.emit(ev="agent_start", id=c["id"], parent=parent,
                                      desc=inp.get("description", "agente"),
                                      kind=inp.get("subagent_type", "general-purpose"), model=inp.get("model", ""),
                                      effort=inp.get("effort") or self.effort)  # no effort given: the subagent inherits ours
                        else:
                            self.cmds[c["id"]] = str(inp.get("command", ""))
                            self.emit(ev="tool", agent=parent, id=c["id"], name=c["name"], summary=summarize(c["name"], inp))
            elif t == "user" and isinstance(m.get("message", {}).get("content"), list):
                for c in m["message"]["content"]:
                    if c.get("type") != "tool_result": continue
                    # an Agent tool_result only means "launched"; task_notification marks its end
                    if c["tool_use_id"] not in self.agents:
                        self.emit(ev="tool_done", id=c["tool_use_id"], is_error=bool(c.get("is_error")))
                    elif c.get("is_error"):
                        self.emit(ev="agent_end", id=c["tool_use_id"], status="failed", summary="")
                self._adopt()  # the folder a tool just made is this episode's now, not at the end of a long first turn
            elif t == "rate_limit_event":
                w = (m.get("rate_limit_info") or {}).get("unifiedWindows")
                if w:
                    with open(LIMITS, "w", encoding="utf-8") as f: json.dump(w | {"seen": time.time()}, f)
                    self.emit(ev="limits", limits=w | {"seen": time.time()})
            elif t == "control_response" and m["response"].get("subtype") == "error":
                self.emit(ev="text", agent=None, text="Erro de controle: " + str(m["response"].get("error")))
            elif t == "control_request":
                r = m["request"]
                if r.get("subtype") == "can_use_tool":
                    self.pending[m["request_id"]] = r.get("input", {})
                    if self._auto_perm(m["request_id"], r.get("tool_name"), r.get("input", {})): continue
                    self.emit(ev="perm", rid=m["request_id"], tool=r.get("tool_name"),
                              summary=summarize(r.get("tool_name"), r.get("input", {})),
                              input=r.get("input", {}), agent=self.tasks.get(r.get("agent_id")))
                else:  # nothing else is registered by this host
                    self._send({"type": "control_response", "response": {
                        "subtype": "error", "request_id": m["request_id"], "error": "unsupported"}})
            elif t == "result":
                # modelUsage adds up over one claude process, subagents included, like total_cost_usd
                mu = (m.get("modelUsage") or {}).values()
                tot = (m.get("total_cost_usd") or 0,
                       sum(u.get("inputTokens", 0) + u.get("cacheReadInputTokens", 0) + u.get("cacheCreationInputTokens", 0) for u in mu),
                       sum(u.get("outputTokens", 0) for u in mu))
                # ponytail: the first turn after a resume counts as 0, its own share cannot be told apart from the old totals
                if self.base is None: self.base = tot
                cost, tok_in, tok_out = (a - b for a, b in zip(tot, self.base))
                self.emit(ev="result", cost=cost, duration_ms=m.get("duration_ms"), is_error=m.get("is_error"),
                          tok_in=tok_in, tok_out=tok_out)
                self.running = False
                self.emit(ev="status", state="idle")
                self._adopt()
        if proc is self.proc: self.emit(ev="status", state="stopped")


convs = {}                  # "channel:slug" or "channel:new" -> Claude, made on first use
CONVS = threading.RLock()   # one conversation made or switched at a time


def conv(ch, ep):
    """The conversation of one episode of one channel ("new": the episode without a folder yet)."""
    c = CH.get(ch)
    style = c and ep in ("_style", "_analytics") and os.path.isdir(os.path.join(c["cwd"], ep))  # style study; numbers analysis
    style = style or (c and (ep == "_numbers" or AN_EP.fullmatch(ep or "") or AN_CMP.fullmatch(ep or "")) and os.path.isdir(an_dir(c)))  # Analytics, one video, a comparison
    if not c or not (ep == "new" or style or any(e[0] == ep for e in scan(c))): return None
    with CONVS:
        k = f"{ch}:{ep}"
        if k not in convs and f"{ch}:new" in convs: convs[f"{ch}:new"]._adopt()  # opened from the grid: the new episode's chat if it made this folder
        if k not in convs:
            prev = next((s for s in reversed(convs.values()) if s.ch is c), None)  # same model and effort as the last one
            convs[k] = s = Claude(c, None if ep == "new" else ep, *((prev.model, prev.effort) if prev else ()))
            s.restore()
        return convs[k]


atexit.register(lambda: [s.proc.terminate() for s in convs.values() if s.alive()])


# ---------- HTTP ----------
class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k): super().__init__(*a, directory=UI, **k)
    def log_message(self, *a): pass
    def end_headers(self):  # the UI files revalidate, so a phone never keeps an old app.js
        if not self.path.startswith(("/api", "/file", "/thumb", "/entregas/", "/events")): self.send_header("Cache-Control", "no-cache")
        super().end_headers()
    def foreign(self):
        """A request another web page made: a cross-site fetch or form (CSRF), or a DNS-rebinding name in Host.
        Only top-level visits to the page and to the YouTube login's way back may come from another site."""
        site, path = self.headers.get("Sec-Fetch-Site", ""), self.path.partition("?")[0]
        if site in ("cross-site", "same-site") and not (self.command == "GET" and self.headers.get("Sec-Fetch-Mode") == "navigate" and path in ("/", "/yt/callback")):
            return True
        org = self.headers.get("Origin")
        if self.command != "GET" and org is not None and urlsplit(org).netloc != self.headers.get("Host", ""): return True
        host = urlsplit("//" + self.headers.get("Host", "")).hostname or ""
        try: ipaddress.ip_address(host); return False
        except ValueError: return host != "localhost" and ipaddress.ip_address(self.client_address[0]).is_loopback
    def parse_request(self):
        if not super().parse_request(): return False
        if self.foreign(): self.send_error(403); return False
        ip = ipaddress.ip_address(self.client_address[0])
        if ip.is_loopback: return True
        if REMOTE and ip in TAILNET:
            tok = REMOTE["token"].encode()
            cookie = dict(c.strip().partition("=")[::2] for c in self.headers.get("Cookie", "").split(";"))
            if hmac.compare_digest(cookie.get("ss_t", "").encode(), tok): return True
            if hmac.compare_digest(parse_qs(self.path.partition("?")[2]).get("t", [""])[0].encode(), tok):  # the link sent to the phone
                self.send_response(302); self.send_header("Location", "/"); self.send_header("Content-Length", "0")
                self.send_header("Set-Cookie", f"ss_t={REMOTE['token']}; Max-Age=31536000; Path=/; HttpOnly; SameSite=Lax")
                self.end_headers(); return False
        self.send_error(403); return False
    def guess_type(self, p):  # ui/*.js without a charset read as cp1252 in a plain browser ("—" showed as "â€”")
        t = super().guess_type(p)
        return t + "; charset=utf-8" if t.startswith("text/") else t

    def _json(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def _file(self, path):
        """Serve a delivery with Range support, so the video player can seek."""
        size = os.path.getsize(path)
        start, end, rng = 0, size - 1, self.headers.get("Range", "")
        if rng.startswith("bytes="):
            a, _, b = rng[6:].partition("-")
            start = int(a) if a else size - int(b)
            end = min(int(b), size - 1) if a and b else size - 1
            end = min(end, start + (4 << 20) - 1)  # short answers keep the browser's 6 connections free for /events
            self.send_response(206); self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(200)
        kind = mimetypes.guess_type(path)[0] or ("text/plain" if path.endswith((".md", ".txt", ".py")) else "application/octet-stream")
        self.send_header("Content-Type", kind + ("; charset=utf-8" if kind.startswith("text/") else ""))
        self.send_header("X-Content-Type-Options", "nosniff")
        if not kind.startswith(("video/", "audio/", "image/")) or "svg" in kind: self.send_header("Content-Security-Policy", "sandbox")
        self.send_header("Accept-Ranges", "bytes"); self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        try:
            with open(path, "rb") as f:
                f.seek(start); left = end - start + 1
                while left > 0 and (chunk := f.read(min(1 << 20, left))):
                    self.wfile.write(chunk); left -= len(chunk)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError): pass

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/state":
            return self._json({"stages": [{"id": i, "label": l, "gate": g, "desc": d} for i, l, g, d in STAGES],
                               "channels": channels_state(),
                               "models": {k: s.model for k, s in convs.items()}, "efforts": {k: s.effort for k, s in convs.items()},
                               "fresh": [c["id"] for c in CHANNELS if f"{c['id']}:new" in epconv() or getattr(convs.get(f"{c['id']}:new"), "session_id", None)],
                               "limits": load_limits(), "prefs": load_prefs(), "deliveries": os.path.basename(ENTREGAS), "root": os.path.basename(ROOT)})
        if path == "/api/prefs": return self._json(load_prefs())
        if path == "/api/setup":
            if "fresh=1" in self.path: AUTH["at"] = 0
            return self._json(setup_state())
        if path == "/api/conversations": return self._json(conversations())
        if path == "/api/status": return self._json(statuses())
        if path == "/api/limits": return self._json(load_limits())
        q = {k: v[0] for k, v in parse_qs(self.path.partition("?")[2]).items()}
        if path == "/api/yt": return self._json(youtube.state())
        if path == "/api/yt/uploads": return self._json(UPLOADS)
        if path == "/api/yt/report":  # the last saved report (no YouTube call), Claude's conclusions and a running fetch
            c = CH.get(q.get("ch"))
            if not c: return self._json({"error": "unknown channel"}, 404)
            return self._json({"report": an_read(c, "youtube.json"), "job": REPORTS.get(c["id"]), **an_state(c)})
        if path == "/api/an/video":  # one video's analyses (its page and its episode) and a running "Nova análise"
            c, vid = CH.get(q.get("ch")), q.get("v", "")
            if not c or not re.fullmatch(AN_KEY, vid): return self._json({"error": "bad request"}, 400)
            return self._json({"job": REPORTS.get(f"{c['id']}:{vid}"), **an_state(c, vid)})
        if path == "/api/an/episode":  # the episode's checklist (saved, else the channel analysis' next list) and its video
            c = CH.get(q.get("ch"))
            folder = next((f for s, f, _ in scan(c) if s == q.get("slug")), None) if c else None
            if not folder: return self._json({"error": "not found"}, 404)
            m = ep_meta(folder)
            return self._json({"todo": m.get("todo") or an_todo(c), "saved": bool(m.get("todo")), "vid": (m.get("youtube") or {}).get("id")})
        if path == "/api/yt/overview": return self._json(overview())
        if path == "/api/yt/analysis":  # one earlier analysis, by its file name (v: of one video)
            c, n, vid = CH.get(q.get("ch")), q.get("n", ""), q.get("v") or None
            if not c or (vid and not re.fullmatch(AN_KEY, vid)) or n not in an_history(c, vid): return self._json({"error": "not found"}, 404)
            return self._json({"text": an_read(c, os.path.join("analises", n), vid)})
        if path == "/api/yt/video":  # one video's daily numbers, traffic and retention curve for the dashboard
            c, vid, pub = CH.get(q.get("ch")), q.get("id", ""), q.get("pub", "")
            if not c or not re.fullmatch(r"[\w-]{11}", vid) or not re.fullmatch(r"\d{4}-\d\d-\d\d", pub): return self._json({"error": "bad request"}, 400)
            t, got = YT_VIDEO.get((c["id"], vid), (0, None))
            if time.time() - t > 600:
                try: got = youtube.video(c["id"], vid, pub); YT_VIDEO[(c["id"], vid)] = (time.time(), got)
                except youtube.YTError as e: return self._json({"error": str(e)}, 502)
            return self._json({**got, "file": ep_video(c, vid)})  # file: the episode's mp4, played on the retention chart
        if path == "/api/yt/stats":  # {video id: numbers} of one channel's posted episodes
            c = CH.get(q.get("ch"))
            if not c: return self._json({"error": "unknown channel"}, 404)
            try: return self._json(yt_stats(c, q.get("fresh") == "1"))
            except youtube.YTError as e: return self._json({"error": str(e)}, 502)
        if path == "/yt/callback":  # Google sends the browser back here after the user allows the app
            try: YT_STATS.pop(youtube.finish(q.get("code", ""), q.get("state", ""), f"http://127.0.0.1:{self.server.server_port}/yt/callback"), None); ok = True
            except (youtube.YTError, KeyError) as e: ok, err = False, str(e)
            b = (L("YouTube conectado. Pode fechar esta aba e voltar ao Video Studio.", "YouTube connected. You can close this tab and go back to Video Studio.",
                   "YouTube conectado. Puedes cerrar esta pestaña y volver a Video Studio.") if ok else "YouTube: " + err + (" " + q["error"] if q.get("error") else "")).encode()
            self.send_response(200 if ok else 400); self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b); return
        if path == "/api/queue": return self._json(queue_get().get(q.get("ch", ""), []))
        if path == "/api/yt/outliers":  # the idea hunt: videos about a niche that beat their channel's average, via this channel's YouTube login
            if q.get("ch") not in CH: return self._json({"error": "unknown channel"}, 400)
            if not q.get("q", "").strip(): return self._json({"error": "empty search"}, 400)
            try: return self._json(youtube.outliers(q["ch"], q["q"].strip()[:100], int(q.get("days") or 0), q.get("kind", "any"), q.get("lang") or None, n=150,
                                                   region=(q.get("region") or "")[:100] or None, order=q.get("order", "viewCount")))
            except (youtube.YTError, ValueError) as e: return self._json({"error": str(e)}, 502)
        if path == "/api/task_out":
            s = convs.get(q.get("k", "")); sh = s and s.shells.get(q.get("id"))
            return self._json({"text": task_output(*sh[:2])} if sh else {}, 200 if sh else 404)
        if path == "/api/assets":
            c = CH.get(q.get("ch"))
            folder = next((f for s, f, _ in scan(c) if s == q.get("slug")), None) if c else None
            return self._json(assets(c, q["slug"], folder) if folder else {}, 200 if folder else 404)
        if path == "/api/timeline":  # the Editor tab: one video of one episode with its lanes
            c = CH.get(q.get("ch"))
            folder = next((f for s, f, _ in scan(c) if s == q.get("slug")), None) if c else None
            tl = editor.timeline(c["id"], folder, assets(c, q["slug"], folder), q.get("video")) if folder else None
            if tl:  # what the engine lets the Review tab run itself, and the posted video (retention curve)
                tl["commands"] = sorted(commands(c))
                try:
                    with open(os.path.join(folder, "episode.json"), encoding="utf-8") as f: tl["yt"] = (json.load(f).get("youtube") or {}).get("id")
                except (OSError, ValueError, AttributeError): tl["yt"] = None
            return self._json(tl or {"error": "not found"}, 200 if tl else 404)
        if path == "/api/issues":  # black, frozen, silent stretches and loudness of one video, by ffmpeg
            p = q.get("p", "")
            if not (readable(p) and p.lower().endswith(".mp4")): return self._json({"error": "forbidden"}, 403)
            return self._json(editor.issues(os.path.realpath(p), os.path.join(LOGS, "issues")))
        if path == "/api/yt/retention":  # audience retention of an episode's posted video
            c = CH.get(q.get("ch"))
            folder = next((f for s, f, _ in scan(c) if s == q.get("slug")), None) if c else None
            try:
                with open(os.path.join(folder or "", "episode.json"), encoding="utf-8") as f: vid = (json.load(f).get("youtube") or {}).get("id")
            except (OSError, ValueError, AttributeError): vid = None
            if not vid: return self._json({"error": "not posted"}, 404)
            try: return self._json({"id": vid, "curve": youtube.retention(c["id"], vid)})
            except youtube.YTError as e: return self._json({"error": str(e)}, 502)
        if path == "/api/engine_cmd":  # the command last run from the Review tab for this channel, while it runs and after
            run = RUNS.get(q.get("ch", "")) or {}
            return self._json({k: run.get(k) for k in ("cmd", "slug", "code", "png")} | ({"tail": run.get("out", "")[-600:]} if run.get("code") else {}))
        if path in ("/api/notes", "/api/stills"):  # stills: the user's ✓/✗ on each loose frame (Teste page, Revisar)
            c = CH.get(q.get("ch"))
            folder = next((f for s, f, _ in scan(c) if s == q.get("slug")), None) if c else None
            if not folder: return self._json({"error": "not found"}, 404)
            home = editor.notes_home(folder, LOGS, c["id"], q["slug"])
            if path == "/api/notes": return self._json(editor.load_notes(home))
            return self._json(editor.live_ratings(editor.load_stills(home), assets(c, q["slug"], folder)["stills"]["tries"]))
        if path == "/api/peaks":  # waveform of a stem or video, 10 ms buckets
            p = q.get("p", "")
            if not readable(p): return self._json({"error": "forbidden"}, 403)
            return self._json(editor.peaks(os.path.realpath(p), os.path.join(LOGS, "peaks")))
        if path == "/file":
            if readable(q.get("p", "")): return self._file(os.path.realpath(q["p"]))
            return self._json({"error": "not found"}, 404)
        if path == "/thumb":  # one frame at 1 s (or at "at" s), cached per file version, so previews show without loading the video
            p = q.get("p", "")
            if not (readable(p) and os.path.isfile(p) and p.lower().endswith((".mp4", ".png"))): return self._json({"error": "not found"}, 404)
            try: at = min(600, max(0, round(float(q.get("at", 1)))))
            except (ValueError, OverflowError): at = 1
            t = os.path.join(LOGS, "thumbs", hashlib.md5(f"{p}{os.path.getmtime(p)}{'' if at == 1 else at}".encode()).hexdigest() + ".jpg")
            if not os.path.exists(t):
                os.makedirs(os.path.dirname(t), exist_ok=True)
                tmp = f"{t}.{threading.get_ident()}.jpg"
                with THUMBS: subprocess.run(["ffmpeg", "-v", "error", "-n", *(["-ss", str(at)] if p.lower().endswith(".mp4") else []), "-i", p, "-frames:v", "1", "-vf", "scale=270:-2", tmp],
                               capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                if not os.path.exists(tmp): return self._json({"error": "no frame"}, 500)
                os.replace(tmp, t)
            return self._file(t)
        if path.startswith("/entregas/"):
            real = os.path.realpath(os.path.join(ENTREGAS, unquote(path[len("/entregas/"):])))
            if real.startswith(os.path.realpath(ENTREGAS) + os.sep) and os.path.isfile(real): return self._file(real)
            return self._json({"error": "not found"}, 404)
        if path == "/events":
            self.send_response(200); self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache"); self.end_headers()
            q = bus.subscribe()
            try:
                while True:
                    try: data = "data: " + json.dumps(q.get(timeout=15), ensure_ascii=False) + "\n\n"
                    except queue.Empty: data = ": ping\n\n"
                    self.wfile.write(data.encode()); self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError): pass
            finally: bus.unsubscribe(q)
            return
        return super().do_GET()

    def do_POST(self):
        if self.path.split("?")[0] == "/api/engine_import":  # body = the pack file itself; ?example=1: the bundled example channel
            fd, tmp = tempfile.mkstemp(suffix=".zip")
            try:
                with os.fdopen(fd, "wb") as f:
                    left = int(self.headers.get("Content-Length", 0))
                    while left > 0:
                        b = self.rfile.read(min(left, 1 << 20))
                        if not b: break
                        f.write(b); left -= len(b)
                if "example=1" in self.path: shutil.make_archive(tmp[:-4], "zip", EXAMPLE)
                r, err = import_engine(tmp, "overwrite=1" in self.path)
            finally: os.remove(tmp)
            return self._json({"error": err[0]} if err else r, err[1] if err else 200)
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        c = CH.get(body.get("ch"))
        if self.path == "/api/prefs": return self._json(save_prefs(body))
        if self.path == "/api/setup/fix":  # an installer step again, from the Configuração page
            try: run_fix(str(body.get("step", "")))
            except ValueError as e: return self._json({"error": str(e)}, 400)
            return self._json({"ok": True})
        if self.path == "/api/setup/readme":  # the channel engine's README, in the PC's own viewer
            f = engine_readme(c) if c else ""
            if not f: return self._json({"error": "no README"}, 404)
            os.startfile(f)
            return self._json({"ok": True})
        if self.path == "/api/setup/key":  # an API key a channel declares; the value never comes back to the page
            try: set_key(str(body.get("name", "")), body.get("value"), key_names())
            except (ValueError, OSError) as e: return self._json({"error": str(e)}, 400)
            return self._json({"ok": True})
        if self.path == "/api/open":  # only the deliveries root or a known episode/delivery folder
            target = ENTREGAS
            if c:
                ep = next((e for e in scan(c) if e[0] == body.get("slug")), None)
                if ep: target = ep[1] if body.get("which") == "folder" else collect(c, ep[0], ep[2])  # collect: the links exist even if no delivery pass ran yet
            os.makedirs(target, exist_ok=True) if target.startswith(ENTREGAS) else None
            os.startfile(target)
            return self._json({"ok": True})
        if self.path == "/api/reveal":  # open Explorer with the file selected
            p = str(body.get("p", ""))
            if not (readable(p) and os.path.isfile(p)): return self._json({"error": "not found"}, 404)
            subprocess.Popen(f'explorer /select,"{os.path.normpath(p)}"')
            return self._json({"ok": True})
        if self.path == "/api/layout":  # order and "Postados" folder of one channel's episodes
            if not c: return self._json({"error": "unknown channel"}, 400)
            lay = layout()
            lay[c["id"]] = {k: [str(x) for x in body.get(k, [])] for k in ("order", "posted")}
            os.makedirs(LOGS, exist_ok=True)
            with open(LAYOUT, "w", encoding="utf-8") as f: json.dump(lay, f, ensure_ascii=False, indent=1)
            return self._json({"ok": True})
        if self.path in ("/api/note", "/api/note_frame", "/api/notes_send", "/api/note_delete", "/api/still_rate", "/api/stills_send", "/api/word"):  # the Editor tab, inside one known episode
            folder = next((f for sl, f, _ in scan(c) if sl == body.get("slug")), None) if c else None
            if not folder: return self._json({"error": "unknown episode"}, 404)
            lanes_folder, folder = folder, editor.notes_home(folder, LOGS, c["id"], body["slug"])  # notes never go into out/
            if self.path in ("/api/still_rate", "/api/stills_send"):  # only names of this episode's own stills, never a path
                tries = assets(c, body["slug"], lanes_folder)["stills"]["tries"]; paths = {f["name"]: f["path"] for f in tries}
                if self.path == "/api/still_rate":
                    name = str(body.get("name", ""))
                    if name not in paths: return self._json({"error": "unknown still"}, 404)
                    return self._json(editor.live_ratings(editor.rate_still(folder, name, body.get("r"), body.get("why"), body.get("text")), tries))
                try: n = editor.send_stills(folder, body["slug"], paths, conv(c["id"], body["slug"]).say, L)
                except Exception as e: return self._json({"error": str(e)}, 500)
                return self._json({"sent": n})
            if self.path == "/api/word":  # a caption fix on the Speech lane: out/timeline.json when the engine keeps one, and a note for Claude
                old, new = str(body.get("old", "")), str(body.get("w", "")).strip()[:60]
                if not new or new == old: return self._json({"error": "nothing to change"}, 400)
                try: t0 = float(body.get("t0"))
                except (TypeError, ValueError): return self._json({"error": "bad word"}, 400)
                v = str(body.get("path", ""))
                fixed = editor.set_word(lanes_folder, old, new, t0, v if v and readable(v) else None)
                n = editor.save_note(folder, {"video": str(body.get("video", "")), "t0": t0, "t1": t0, "frame": int(body.get("frame", 0)),
                                              "text": L(f"Legenda: “{old}” → “{new}”" + (" (já gravado em out/timeline.json; refaça o vídeo)" if fixed else ""),
                                                        f"Caption: “{old}” → “{new}”" + (" (already saved in out/timeline.json; render the video again)" if fixed else ""),
                                                        f"Subtítulo: “{old}” → “{new}”" + (" (ya guardado en out/timeline.json; vuelve a renderizar)" if fixed else ""))})
                return self._json({"fixed": fixed, "note": n})
            if self.path == "/api/note":
                n = editor.save_note(folder, body.get("note") or {})
                return self._json(n) if n else self._json({"error": "unknown note"}, 404)
            if self.path == "/api/note_delete":
                return self._json({"ok": True}) if editor.delete_note(folder, str(body.get("id", ""))) else self._json({"error": "unknown note"}, 404)
            if self.path == "/api/note_frame":
                v = str(body.get("video", ""))
                still = v.lower().endswith(".png") and os.path.normcase(os.path.realpath(v)) in {
                    os.path.normcase(os.path.realpath(f["path"])) for f in assets(c, body["slug"], lanes_folder)["stills"]["tries"]}  # a loose frame of this episode
                if not (readable(v) and (v.lower().endswith(".mp4") or still)): return self._json({"error": "forbidden"}, 403)
                if not any(n["id"] == body.get("id") for n in editor.load_notes(folder)): return self._json({"error": "unknown note"}, 404)
                frames = [int(f) for f in (body["frames"] if isinstance(body.get("frames"), list) else [body.get("frame", 0)])][:16]
                return self._json({"imgs": editor.note_frame(folder, os.path.realpath(v), frames, body.get("drawings") or body.get("drawing"), body["id"],
                                                             keep=bool(body.get("keep")), redo=body.get("redo") or (), strokes=body.get("strokes"))})
            if self.path == "/api/notes_send":  # one message to the episode's own conversation; notes stay open if it fails
                sl = body["slug"]
                tl = editor.timeline(c["id"], lanes_folder, assets(c, sl, lanes_folder), None) or {"lanes": {}}
                stills = {f["name"]: f["path"] for f in assets(c, sl, lanes_folder)["stills"]["tries"]}
                try: n = editor.send(folder, tl["lanes"], set(body.get("ids") or []), conv(c["id"], sl).say, stills, L)
                except Exception as e: return self._json({"error": str(e)}, 500)
                return self._json({"sent": n})
        if self.path == "/api/engine_cmd":  # run the engine's own frame / stills / test / final command, no Claude needed
            slug = body.get("slug")
            folder = next((f for sl, f, _ in scan(c) if sl == slug), None) if c else None
            if not folder: return self._json({"error": "unknown episode"}, 404)
            try: t = max(0.0, float(body.get("t") or 0))
            except (TypeError, ValueError): return self._json({"error": "bad time"}, 400)
            try: r = engine_cmd(c, slug, str(body.get("cmd", "")), t, folder)
            except ValueError as e: return self._json({"error": str(e)}, 400)
            except RuntimeError as e: return self._json({"error": str(e)}, 409 if str(e) == "busy" else 500)
            return self._json({k: r.get(k) for k in ("cmd", "code", "png")})
        if self.path == "/api/script_save":  # the Roteiro page: an edited script becomes the next version, then Claude is told
            slug, base, text = body.get("ep"), str(body.get("base", "")), body.get("text")
            folder = next((f for sl, f, _ in scan(c) if sl == slug), None) if c else None
            if not folder: return self._json({"error": "unknown episode"}, 400)
            if not isinstance(text, str) or not text.strip(): return self._json({"error": "empty script"}, 400)
            real, root = os.path.realpath(base), os.path.realpath(folder)
            known = {os.path.realpath(f["path"]) for f in assets(c, slug, folder)["script"]["tries"]}
            if real not in known or not real.startswith(root + os.sep) or not real.lower().endswith((".md", ".txt")):
                return self._json({"error": "not an editable script of this episode"}, 400)
            with open(real, "rb") as f: crlf = b"\r\n" in f.read()  # keep the base's line endings, so the diff shows only the edit
            text = text.replace("\r\n", "\n")
            try: new = next_version(os.path.dirname(real), os.path.basename(real), text.replace("\n", "\r\n") if crlf else text)
            except OSError as e: return self._json({"error": str(e)}, 409)
            conv(c["id"], slug).say(L(
                f"Salvei pelo Video Studio uma versão nova do roteiro de {slug}: {new}, editada a partir de {real}. "
                f"Compare as duas (diff) e refaça só o que a mudança pede. Antes de etapas caras (voz paga, render final), me pergunte.",
                f"I saved a new version of the script of {slug} from Video Studio: {new}, edited from {real}. "
                f"Compare the two (diff) and redo only what the change asks for. Before costly steps (paid voice, final render), ask me.",
                f"Guardé desde Video Studio una versión nueva del guion de {slug}: {new}, editada a partir de {real}. "
                f"Compara las dos (diff) y rehaz solo lo que pide el cambio. Antes de pasos caros (voz de pago, render final), pregúntame."))
            return self._json({"file": new})
        if self.path == "/api/yt/report":  # the channel's numbers into _analytics/ in a thread; analyze=1 also asks Claude to read them
            if not c: return self._json({"error": "unknown channel"}, 400)
            job = REPORTS.setdefault(c["id"], {})
            if not job.get("running"):
                job.update(running=True, step="", error=None)
                threading.Thread(target=yt_report_job, args=(c, bool(body.get("analyze")), str(body.get("scope") or "")), daemon=True).start()
            return self._json(job)
        if self.path == "/api/an/video":  # one video's "Nova análise"
            vid = str(body.get("v") or "")
            if not c or not re.fullmatch(AN_KEY, vid): return self._json({"error": "bad request"}, 400)
            job = REPORTS.setdefault(f"{c['id']}:{vid}", {})
            if not job.get("running"):
                job.update(running=True, step="", error=None)
                threading.Thread(target=an_cmp_job if "." in vid else an_video_job, args=(c, vid), daemon=True).start()
            return self._json(job)
        if self.path == "/api/an/todo":  # the episode checklist's ticks
            ep = next((e for e in scan(c) if e[0] == body.get("slug")), None) if c else None
            items = body.get("items")
            if not ep or not isinstance(items, list): return self._json({"error": "bad request"}, 400)
            items = [{"do": str(x.get("do", ""))[:300], "why": str(x.get("why", ""))[:300], "done": bool(x.get("done"))} for x in items[:12] if isinstance(x, dict)]
            ep_update(c, ep[0], lambda e: e.update(todo={"from": str(body.get("from") or "")[:20], "items": items}))
            return self._json({"ok": True})
        if self.path == "/api/yt/analysis_delete":  # the Apagar button on the Análises page: n "" = the current one, else a file in analises/
            n, vid = str(body.get("n") or ""), body.get("v") or None
            if not c or (vid and not re.fullmatch(AN_KEY, str(vid))): return self._json({"error": "bad request"}, 400)
            x = an_current(c, vid)[0] if not n else os.path.join(an_dir(c, vid), "analises", n) if n in an_history(c, vid) else None
            if not x: return self._json({"error": "not found"}, 404)
            os.remove(x)
            return self._json({"ok": True})
        if self.path == "/api/yt/client":  # the user's OAuth client JSON, pasted in the YouTube dialog
            try: youtube.set_client(str(body.get("text", "")))
            except youtube.YTError as e: return self._json({"error": str(e)}, 400)
            return self._json(youtube.state())
        if self.path == "/api/yt/connect":  # Google's consent page in the default browser; it comes back to /yt/callback
            if not c: return self._json({"error": "unknown channel"}, 400)
            try: webbrowser.open(youtube.auth_url(f"http://127.0.0.1:{self.server.server_port}/yt/callback", c["id"]))
            except youtube.YTError as e: return self._json({"error": str(e)}, 400)
            return self._json({"ok": True})
        if self.path == "/api/yt/forget":
            if c: youtube.forget(c["id"]); YT_STATS.pop(c["id"], None)
            return self._json(youtube.state())
        if self.path in ("/api/yt/upload", "/api/yt/link"):
            ep = next((e for e in scan(c) if e[0] == body.get("slug")), None) if c else None
            if not ep: return self._json({"error": "unknown episode"}, 404)
            if self.path == "/api/yt/link":  # an episode posted outside the app, or "" to unlink it
                url = str(body.get("url", "")).strip(); vid = youtube.video_id(url)
                if url and not vid: return self._json({"error": "not a YouTube link"}, 400)
                set_youtube(c, ep[0], vid and {"id": vid, "at": time.strftime("%Y-%m-%d %H:%M")})
                return self._json({"id": vid})
            if not ep[2]: return self._json({"error": "not delivered"}, 400)
            pa = str(body.get("publish_at") or "") or None
            if pa and not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d(\.\d+)?)?Z", pa): return self._json({"error": "bad publish_at"}, 400)
            k = f"{c['id']}:{ep[0]}"
            with UP_LOCK:
                if UPLOADS.get(k, {}).get("running"): return self._json({"error": "already uploading"}, 409)
                UPLOADS[k] = {"running": True, "pct": 0, "error": None, "title": youtube.clean(body.get("title"), 100)}
            tags = [str(t) for t in body.get("tags") or [] if str(t).strip()] if isinstance(body.get("tags"), list) else []
            threading.Thread(target=yt_upload_job, args=(c, ep[0], newest(ep[2]), body.get("title"), body.get("desc"),
                                                          str(body.get("privacy", "private")), pa, tags), daemon=True).start()
            return self._json({"started": True})
        if self.path == "/api/mode":
            if not c: return self._json({"error": "unknown channel"}, 400)
            try: return self._json(mode_set(c["id"], body.get("mode"), body.get("times")))
            except ValueError as e: return self._json({"error": str(e)}, 400)
        if self.path == "/api/yt/pick":  # Ideias: Claude picks the best hunted videos for this channel
            if not c or not isinstance(body.get("videos"), list): return self._json({"error": "bad request"}, 400)
            try: return self._json(pick_ideas(c, body["videos"], str(body.get("lang") or "pt")))
            except ValueError as e: return self._json({"error": str(e)}, 502)
        if self.path == "/api/queue":
            if not c: return self._json({"error": "unknown channel"}, 400)
            return self._json(queue_op(c["id"], body))
        if self.path == "/api/engine_export":
            if not c or c.get("layout") != "generic": return self._json({"error": "unknown channel"}, 400)
            try: out, n, size, warn = export_engine(c)
            except (ValueError, OSError) as e: return self._json({"error": str(e)}, 400)
            if body.get("reveal"): subprocess.Popen(f'explorer /select,"{os.path.normpath(out)}"')
            return self._json({"path": out, "files": n, "size": size, "warnings": warn})
        if self.path == "/api/channel_new":  # then Claude studies the style in the conversation "<id>:_style"
            c, err = new_channel(body.get("name"), body.get("refs"), body.get("prompt"))
            if err: return self._json({"error": err[0]}, err[1])
            try: conv(c["id"], "_style").say(style_msg(c))
            except Exception as e: return self._json({"id": c["id"], "error": str(e)})
            return self._json({"id": c["id"]})
        if self.path == "/api/episode_delete":
            err = delete_episode(str(body.get("ch", "")), str(body.get("slug", "")))
            return self._json({"error": err[0]}, err[1]) if err else self._json({"ok": True})
        if self.path == "/api/channel_delete":
            err = delete_channel(str(body.get("ch", "")))
            return self._json({"error": err[0]}, err[1]) if err else self._json({"ok": True})
        s = conv(body.get("ch"), body.get("ep") or "new")
        if not s: return self._json({"error": "unknown channel or episode"}, 400)
        if self.path == "/api/say": s.say(body["text"])
        elif self.path == "/api/perm": s.answer(body["rid"], body["allow"], body.get("answers"))
        elif self.path == "/api/interrupt": s.interrupt()
        elif self.path == "/api/stop_agent": s.stop_agent(body["id"])
        elif self.path == "/api/model": s.set_model(body["model"])
        elif self.path == "/api/effort": s.set_effort(body.get("effort"))
        elif self.path == "/api/episode": pass  # conv() above made it, with its saved conversation
        elif self.path == "/api/new_episode":  # a new episode already under way is kept, "Nova conversa" drops it
            return self._json({"kept": bool(s.session_id or s.running)})
        elif self.path in ("/api/reset", "/api/attach"):
            with CONVS:
                if self.path == "/api/reset":
                    s.reset()
                    if not s.ep:
                        s.new_at = time.time(); m = epconv()
                        if m.pop(s.key, None):
                            with open(EPCONV, "w", encoding="utf-8") as f: json.dump(m, f, indent=1)
                else:
                    if s.alive() and s.pending: return self._json({"error": "busy"}, 409)
                    if not s.attach(str(body.get("id", ""))): return self._json({"error": "not found"}, 404)
        elif self.path == "/api/task_open":
            sh = s.shells.get(body.get("id"))
            if not sh: return self._json({"error": "not found"}, 404)
            tail_console(*sh)
        elif self.path == "/api/terminal":
            text = str(body.get("text", ""))
            if not re.fullmatch(r"/[\w:-]+( [^\r\n]*)?", text): return self._json({"error": "not a command"}, 400)
            s.terminal(text)
        elif self.path == "/api/approve":
            # "final_ok": the user's OK on the finished video (Aprovar final), not a stage gate; cleanup and retro follow
            gate = "Final" if body.get("stage") == "final_ok" else next((l for i, l, g, _ in STAGES if g and i == body.get("stage")), None)
            if not gate or not any(e[0] == body.get("slug") for e in scan(s.ch)): return self._json({"error": "bad stage"}, 400)
            approve(s.ch, body["slug"], body["stage"])
            slug, en_g, es_g = body["slug"], *GATE_L.get(body["stage"], (gate, gate))
            s.say(L(f"Aprovei o vídeo final do episódio {slug} no Video Studio (gravado em episode.json). Agora:\n"
                    "1. Limpeza: liste o que vai apagar (testes, frames, versões antigas) e me pergunte se pode. Só apague depois do meu OK.\n"
                    "2. Retro: proponha as melhorias nas skills e no motor e me mostre cada trecho para aprovar antes de gravar.",
                    f"I approved the final video of episode {slug} in Video Studio (saved in episode.json). Now:\n"
                    "1. Cleanup: list what you will delete (tests, frames, old versions) and ask me first. Delete only after my OK.\n"
                    "2. Retro: propose the improvements to the skills and the engine, and show me each piece to approve before saving it.",
                    f"Aprobé el video final del episodio {slug} en Video Studio (guardado en episode.json). Ahora:\n"
                    "1. Limpieza: enumera lo que vas a borrar (pruebas, fotogramas, versiones viejas) y pregúntame si puedo. Borra solo después de mi OK.\n"
                    "2. Retro: propón las mejoras en las skills y en el motor, y muéstrame cada parte para aprobarla antes de guardarla.")
                  if body["stage"] == "final_ok" else
                  L(f"Aprovei a etapa {gate} do episódio {slug} no Video Studio (gravado em episode.json). Pode seguir.",
                    f"I approved the {en_g} step of episode {slug} in Video Studio (saved in episode.json). Go ahead.",
                    f"Aprobé la etapa {es_g} del episodio {slug} en Video Studio (guardado en episode.json). Puedes seguir."))
        else: return self._json({"error": "not found"}, 404)
        self._json({"ok": True})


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


def remote_setup():
    """`python app.py --remote`: makes remote.json once and prints the phone link."""
    import secrets
    if not os.path.exists(REMOTE_FILE):
        with open(REMOTE_FILE, "w", encoding="utf-8") as f:
            json.dump({"token": secrets.token_urlsafe(24), "ntfy": "ss-" + secrets.token_hex(8)}, f)
    with open(REMOTE_FILE, encoding="utf-8") as f: r = json.load(f)
    ts = shutil.which("tailscale") or r"C:\Program Files\Tailscale\tailscale.exe"
    try: ip = subprocess.run([ts, "ip", "-4"], capture_output=True, text=True, timeout=10).stdout.split()[0]
    except (OSError, IndexError, subprocess.SubprocessError): ip = "<IP do Tailscale>"
    print(f"Link do celular: http://{ip}:{PORT}/?t={r['token']}")
    print(f"Avisos de temperatura: app ntfy, assinar o topico {r['ntfy']}")


def ntfy(topic, msg, prio="high"):
    """A note on the phone (the ntfy app, subscribed to the topic in remote.json)."""
    try: urllib.request.urlopen(urllib.request.Request(f"https://ntfy.sh/{topic}", data=msg.encode(), headers={"Title": "Video Studio", "Priority": prio}), timeout=10)
    except OSError: pass


def temp_alarm(topic):
    """While the phone link is on: ntfy alert when the CPU (LibreHardwareMonitor :8085) or GPU runs hot, and after
    60 s critical it stops local Blender, like ~/.claude/tools/tempwatch.ps1 (a farm chunk is freed and re-rendered)."""
    hot, last = 0, 0.0
    while True:
        time.sleep(15)
        cpu = gpu = 0.0
        try:
            j = urllib.request.urlopen("http://localhost:8085/data.json", timeout=3).read().decode("utf-8", "replace")
            if m := re.search(r'"Text":"CPU Package","Min":"[^"]*","Value":"([\d.,]+)[^"]*","Max"[^}]*?"Type":"Temperature"', j): cpu = float(m[1].replace(",", "."))
        except (OSError, ValueError): pass
        try: gpu = float(subprocess.run(["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10,
                                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.split()[0])
        except (OSError, IndexError, ValueError, subprocess.SubprocessError): pass
        hot = hot + 1 if cpu >= 97 or gpu >= 90 else 0
        if hot >= 4:
            subprocess.run(["taskkill", "/IM", "blender.exe", "/F"], capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            ntfy(topic, f"CRITICO: CPU {cpu:.0f} °C, GPU {gpu:.0f} °C. Parei o Blender deste PC."); hot = 0
        elif (cpu >= 88 or gpu >= 83) and time.time() - last >= 600:
            ntfy(topic, f"PC quente: CPU {cpu:.0f} °C, GPU {gpu:.0f} °C."); last = time.time()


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
            p = subprocess.run([claude_exe(), "auth", "status", "--json"], capture_output=True, text=True, timeout=20, creationflags=NOWIN)
            j = json.loads(p.stdout or "{}"); v = (bool(j.get("loggedIn")), str(j.get("email") or ""))
        except (OSError, ValueError, subprocess.TimeoutExpired): pass
    AUTH.update(at=time.time(), v=v)
    return v


def run_fix(step):
    """One installer step in the background; the page polls FIXES. "login" only opens Claude's login window."""
    pkg = step[7:] if step.startswith("winget:") else ""
    if step not in FIX_STEPS and pkg not in {h["winget"] for h in PROGRAMS.values() if h.get("winget")}: raise ValueError("unknown step")
    if (FIXES.get(step) or {}).get("state") == "running": return
    FIXES[step] = {"state": "running", "log": ""}
    cmd = (["winget", "install", "-e", "--id", pkg, "--silent", "--accept-package-agreements", "--accept-source-agreements", "--disable-interactivity"] if pkg
           else ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", os.path.join(ROOT, "installer", "deps.ps1"), "-Step", step])
    def go():
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=1800, creationflags=NOWIN)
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
    saved, chans = load_keys(), []
    for c in CHANNELS:
        n = needs_of(c) if os.path.isdir(c["cwd"]) else None
        if n and (n["programs"] or n["env"]):
            progs = []
            for p in n["programs"]:
                at, h = find_program(p), PROGRAMS.get(p, {})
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
    return {e for c in CHANNELS if os.path.isdir(c["cwd"]) for e in needs_of(c)["env"]}


def main():
    threading.Thread(target=queue_loop, daemon=True).start()
    os.makedirs(ENTREGAS, exist_ok=True)
    fresh_path()
    if "--remote" in sys.argv: return remote_setup()
    class Srv(ThreadingHTTPServer):
        allow_reuse_address = False  # on Windows SO_REUSEADDR let a second server share the port and the window showed it
    try:
        # Windows lets a 127.0.0.1 bind sit on top of a running copy's 0.0.0.0 one, so ask the port first
        try: socket.create_connection(("127.0.0.1", PORT), 0.5).close(); raise OSError("port in use")
        except (ConnectionError, TimeoutError): pass
        srv = Srv(("0.0.0.0" if REMOTE else "127.0.0.1", PORT), Handler)
    except OSError:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, L(f"O Video Studio já está aberto, ou outro programa usa a porta {PORT}. Feche-o e abra o Video Studio de novo.",
                                              f"Video Studio is already open, or another program uses port {PORT}. Close it and open Video Studio again.",
                                              f"Video Studio ya está abierto, o otro programa usa el puerto {PORT}. Ciérralo y abre Video Studio de nuevo."), "Video Studio", 0x10)
        sys.exit(1)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    threading.Thread(target=an_auto_loop, daemon=True).start()
    if REMOTE and REMOTE.get("ntfy"): threading.Thread(target=temp_alarm, args=(REMOTE["ntfy"],), daemon=True).start()
    url = f"http://127.0.0.1:{PORT}/"
    try: import webview
    except ImportError: webview = None  # its install failed: the browser still shows the app, instead of nothing at all
    if "--browser" in sys.argv or not webview:
        webbrowser.open(url); print("Video Studio:", url, "(Ctrl+C)")
        threading.Event().wait()
    else:
        import ctypes
        # own taskbar group, so Windows shows the app icon instead of Python's
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("GabrielVigioli.ShortsStudio")
        webview.create_window("Video Studio", url, width=1560, height=940, min_size=(1100, 680),
                              background_color="#181b22", text_select=True)
        # not private: localStorage (open tabs, last channel and page) survives closing the app
        webview.start(icon=os.path.join(UI, "icon.ico"), private_mode=False, storage_path=os.path.join(LOGS, "webview"))


if __name__ == "__main__":
    main()
