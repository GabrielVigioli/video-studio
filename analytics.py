"""YouTube numbers and what Claude makes of them: per channel, per video, comparisons and ideas.
"""
import config, episodes, sessions
import youtube
import json, os, re, subprocess, sys, threading, time
from datetime import datetime

YT_STATS = {}  # channel id -> (time, {video id: numbers}); YouTube is asked at most every 10 min


def yt_stats(ch, fresh=False):
    ids = [s["yt"]["id"] for s in (episodes.status(ch, sl, f) for sl, f, _ in episodes.scan(ch)) if (s.get("yt") or {}).get("id")]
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
            s = sessions.conv(c["id"], "_analytics"); s.reset()  # a new chat per analysis: the old ones stay in their files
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
    for o in sorted((o for o in config.CHANNELS if os.path.isdir(o["cwd"])), key=lambda o: o is not c):
        for sl, f, _ in episodes.scan(o):
            ep = (sl if o is c else f"{o['id']}:{sl}", f)
            ids.setdefault((episodes.status(o, sl, f).get("yt") or {}).get("id"), ep)
            titled.setdefault(norm((episodes.info(o, sl, f) or {}).get("title")), ep)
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
    if video: return config.L("\nO checklist do episódio (episode.json, campo todo; done = o usuário marcou como feito):" + ls,
                       "\nThe episode's checklist (episode.json, todo field; done = the user ticked it):" + ls,
                       "\nEl checklist del episodio (episode.json, campo todo; done = el usuario lo marcó):" + ls)
    return config.L("\nA análise anterior sugeriu para os próximos vídeos:" + ls + "\nPara cada vídeo publicado depois dela, inclua em cards um card followup "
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
    when = {"48h": config.L("48 h depois de publicar", "48 h after posting", "48 h después de publicar")}.get(stage, "")
    fu = an_follow_msg({"next": (todo or {}).get("items") or []}, True)
    return config.L(f"Analise o vídeo \"{v['title']}\" ({v['id']}){' ' + when if when else ''}. Números: a entrada dele em _analytics\\youtube.json (compare com a média do canal) "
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
        s = sessions.conv(c["id"], "_an_" + vid); s.reset()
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
    return config.L(f"Compare estes {len(vs)} vídeos, numerados nesta ordem:{ls}\nNúmeros: a entrada de cada um em _analytics\\youtube.json (e a mediana do canal) e "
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
        s = sessions.conv(c["id"], "_cmp_" + key); s.reset(); s.say(cmp_msg(vs))
        job.update(running=False, step="", error=None)
    except Exception as e:  # noqa: BLE001 - the job reports it; nothing else would
        job.update(running=False, step="", error=str(e) or type(e).__name__)


EP_SKIP = r"(?:^|[_.-])(?:sem_|(?:test_v\d*|preview_v\d*)(?=[_.-]|$))|[_.-](?:clean|ptbr|nosfx)(?=[_.-]|$)"  # side versions of an episode mp4


def ep_video(c, vid):
    """The /file url of the finished mp4 of a posted video's episode (its delivery, else the newest render), or None."""
    v = next((x for x in (an_read(c, "youtube.json") or {}).get("videos") or [] if x["id"] == vid), None)
    if not v or not v.get("folder") or not v.get("episode"): return None
    cid, slug = v["episode"].split(":", 1) if ":" in v["episode"] else (c["id"], v["episode"])
    if cid not in config.CH or not os.path.isdir(v["folder"]): return None
    fs = [f for f in episodes.assets(config.CH[cid], slug, v["folder"])["video"]["tries"] if not re.search(EP_SKIP, f["name"], re.I)]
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
    for c in config.CHANNELS:
        if c["id"] not in on: continue
        for sl, f, _ in episodes.scan(c):
            meta = ep_meta(f); yt = meta.get("youtube") or {}; vid, a = yt.get("id"), meta.get("auto_an")
            if not vid: continue
            if a:
                cur = an_current(c, vid)[0]
                if not a.get("told") and cur and os.path.getmtime(cur) > a.get("asked", 0):
                    if config.REMOTE and config.REMOTE.get("ntfy"):
                        config.ntfy(config.REMOTE["ntfy"], config.L(f"Análise de 48 h pronta: {sl}. ", f"48 h analysis ready: {sl}. ", f"Análisis de 48 h listo: {sl}. ")
                             + an_head(an_current(c, vid)[1])["title"], "default")
                    episodes.ep_update(c, sl, lambda e: e["auto_an"].update(told=time.time()))
                continue
            t0 = posted_at(yt)
            if not t0 or not 48 <= (time.time() - t0) / 3600 < 120: continue
            s = sessions.convs.get(f"{c['id']}:_an_{vid}")
            if (s and s.running) or (REPORTS.get(f"{c['id']}:{vid}") or {}).get("running"): continue
            if an_video_job(c, vid, "48h"): episodes.ep_update(c, sl, lambda e: e.update(auto_an={"asked": time.time()}))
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
    for c in config.CHANNELS:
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
    for p in (os.path.join(config.SKILLS, c["skill"], "SKILL.md"), os.path.join(c["cwd"], "_style", "brief.md"), os.path.join(c["cwd"], "CLAUDE.md")):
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
        p = subprocess.run([sessions.claude_exe(), "-p", "--model", "sonnet", "--output-format", "json"], input=prompt, capture_output=True,
                           text=True, encoding="utf-8", timeout=240, cwd=c["cwd"] if os.path.isdir(c["cwd"]) else None, creationflags=sessions.NOWIN)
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
        fu += config.L(f"\nEscopo escolhido pelo usuário: analise só estes {len(pick)} vídeos (de {since} em diante), ignore os outros em cards, padrões e médias: {ids}.",
                f"\nScope picked by the user: analyse only these {len(pick)} videos (from {since} on), leave the others out of cards, patterns and averages: {ids}.",
                f"\nAlcance elegido por el usuario: analiza solo estos {len(pick)} vídeos (desde {since}), deja los demás fuera de cards, patrones y medias: {ids}.")
    return config.L(f"Atualizei _analytics\\youtube.md e youtube.json com os números do canal {t} no YouTube ({n} vídeos). "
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
