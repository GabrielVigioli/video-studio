"""Simple mode's HTTP paths: brands, their videos, export, store, library, phone share, providers and the /media/ files
of a brand video. They go in routes' GET / POST tables; routes.py imports this module last, after the tables exist."""
import config, episodes, sessions
import brands, brandscan, project, render, strips, skills_store, library, share, providers, connectors, ai_accounts
import hmac, ipaddress, os, sys, threading
from urllib.parse import parse_qs, quote
from routes import GET, POST, route, brand_of, new_ai, keep_ai

def in_video(fn):
    """A POST on one video of one brand: fn also gets the video folder."""
    def run(h, body, c):
        d = brand_of(c) and brands.video_dir(c, body.get("slug"))
        if not d: return {"error": "Vídeo não encontrado."}, 404
        return fn(h, body, c, d)
    return run


@route(GET, "/api/brands")
def get_brands(h, q):
    return {"brands": [brands.state(c) for c in config.CHANNELS if brands.is_brand(c) and os.path.isdir(c["cwd"])],
            "kinds": brands.KINDS, "lengths": brands.LENGTHS, "fonts": brands.FONTS, "formats": {k: project.FORMATS[k] for k in brands.FORMATS}}


@route(POST, "/api/brand_new")
def post_brand_new(h, body, c):
    ai, bad = new_ai(body)
    if bad: return bad
    b, err = brands.new(body.get("name"), body.get("about", ""), body.get("handle", ""))
    if err: return {"error": err[0]}, err[1]
    if isinstance(body.get("kit"), dict): brands.save(b, body["kit"])
    if bad := keep_ai(b, ai): return bad
    music_pack()
    return brands.state(b)


@route(POST, "/api/brand_from")
def post_brand_from(h, body, c):  # Nova marca: links and folders; the brand is made at once and the chosen AI completes it
    ai, bad = new_ai(body)
    if bad: return bad
    b, err = brands.from_sources(body.get("sources"), brandscan.scan_all)
    if err: return {"error": err[0]}, err[1]
    if bad := keep_ai(b, ai): return bad
    fail = {}
    try:
        s = sessions.conv(b["id"], brands.KIT)
        if s: s.say(brands.sources_message(b))
    except Exception as e: fail = {"error": str(e)}  # the brand exists: the page opens it and says why the chat did not start
    music_pack()
    return {**brands.state(b), **fail}


@route(POST, "/api/brand_scan")
def post_brand_scan(h, body, c):  # the brand form: read the site and/or Instagram, the owner checks the rest
    urls = body.get("urls")
    r = brandscan.scan_all(urls if isinstance(urls, list) else [body.get("url")])
    return (r, 400) if "error" in r else r


@route(POST, "/api/brand_save")
def post_brand_save(h, body, c):
    if not brand_of(c): return {"error": "Marca não encontrada."}, 404
    if not isinstance(body.get("kit"), dict): return {"error": "Dados da marca inválidos."}, 400
    return {"kit": brands.save(c, body["kit"])}


def post_brand_upload(h):  # raw body (the file itself): ?ch=&slug=&name=&role=
    q = {k: v[0] for k, v in parse_qs(h.path.partition("?")[2]).items()}
    c = brand_of(config.CH.get(q.get("ch")))
    try: size = int(h.headers.get("Content-Length", 0))
    except ValueError: size = 0

    def refuse(msg, code):
        h.close_connection = True  # the unread body must not be taken for the next request
        if 0 < size <= 1 << 20:  # a small one is drained: Windows may reset the connection and lose the answer
            h.connection.settimeout(1)  # part of it may be read already
            try: h.rfile.read(size)
            except OSError: pass
        return {"error": msg}, code

    if not c: return refuse("Marca não encontrada.", 404)
    rel, err = brands.upload(c, q.get("slug") or None, q.get("name", ""), h.rfile, size, q.get("role"))
    if err: return refuse(*err)
    return {"rel": rel, "media": brands.media(c, q.get("slug") or None), "kit": brands.kit(c)}


@route(POST, "/api/video_new")
def post_video_new(h, body, c):
    if not brand_of(c): return {"error": "Marca não encontrada."}, 404
    slug, err = brands.video_new(c, body.get("brief") or {})
    if err: return {"error": err[0]}, err[1]
    s = sessions.conv(c["id"], slug)
    if s: s.say(brands.first_message(c, slug))
    return {"slug": slug}


@route(POST, "/api/video_variation")
@in_video
def post_video_variation(h, body, c, d):  # a local copy with another offer: no session starts, unlike video_new
    slug, err = brands.video_variation(c, body["slug"], body.get("topic"), body.get("texts"), body.get("media"))
    return ({"error": err[0]}, err[1]) if err else {"slug": slug}


@route(POST, "/api/media_tag")
def post_media_tag(h, body, c):
    if not brand_of(c): return {"error": "Marca não encontrada."}, 404
    err = brands.tag_media(c, body.get("rel"), body.get("tag"))
    return ({"error": err[0]}, err[1]) if err else {"media": brands.media(c)}


@route(POST, "/api/media_use")
@in_video
def post_media_use(h, body, c, d):  # the brand's library into the open video's media panel
    try: rels = brands.take_media(c, d, body.get("media"))
    except OSError: return {"error": "Não consegui copiar os arquivos."}, 500
    return {"added": rels, "media": brands.media(c, body["slug"])} if rels else ({"error": "Escolha pelo menos um arquivo."}, 400)


@route(GET, "/api/project")
def get_project(h, q):
    c = brand_of(config.CH.get(q.get("ch")))
    r = c and brands.project_state(c, q.get("slug"))
    return r or ({"error": "Vídeo não encontrado."}, 404)


@route(POST, "/api/project_edit")
@in_video
def post_project_edit(h, body, c, d):
    try: project.edit(d, body.get("changes"), body.get("add"), body.get("format"), body.get("remove"), body.get("tracks"), body.get("newtrack"))
    except (KeyError, ValueError, TypeError, AttributeError) as e: return {"error": str(e).strip("'")}, 400  # a malformed edit is the page's error
    return brands.project_state(c, body["slug"])


@route(POST, "/api/project_undo")
@in_video
def post_project_undo(h, body, c, d):
    project.undo(d, bool(body.get("redo")))
    return brands.project_state(c, body["slug"])


@route(POST, "/api/media_info")
@in_video
def post_media_info(h, body, c, d):
    """For the timeline: a filmstrip of a video file, the waveform of anything with sound, its length."""
    rel = body.get("rel")
    real = project.inside(d, rel)
    if not real or not os.path.isfile(real): return {"error": "Arquivo não encontrado."}, 404
    ext = os.path.splitext(real)[1].lower()
    kind = brands.UPLOAD_EXT.get(ext) or ("audio" if ext in (".ogg", ".flac", ".aac", ".opus") else None)
    if not kind: return {"strip": None, "peaks": [], "dur": None, "per_s": strips.PEAKS_PER_S}
    return {"strip": strips.strip(d, rel) if kind == "video" else None,
            "peaks": strips.peaks(d, rel) if kind in ("video", "audio") else [],
            "dur": library.probe(real) if kind != "image" else None, "per_s": strips.PEAKS_PER_S}


@route(POST, "/api/project_music")
@in_video
def post_project_music(h, body, c, d):
    try: return brands.use_music(c, body["slug"], body.get("path"))
    except (KeyError, ValueError, OSError) as e: return {"error": str(e).strip("'")}, 400


def music_pack():  # the free music pack, in the background: a brand's first video already has music to pick
    threading.Thread(target=library.music_pack, daemon=True).start()


@route(GET, "/api/voices")
def get_voices(h, q):  # Editar marca: the account's ElevenLabs voices, to pick the brand's own
    try: return {"voices": brands.voices()}
    except ValueError as e: return {"error": str(e)}, 400


def _exports(): return os.path.join(config.LOGS, "exports.json")  # ended cards survive an app restart until closed


EXPORT = {k: v for k, v in (brands._read(_exports(), {}) or {}).items() if v.get("stage") in ("done", "error")}  # "ch:slug" -> last progress event of an export running or ended and not yet seen (the sidebar card)
EXPORTING = threading.Lock()  # taken by the request, so a double click cannot start two (render.LOCK waits, it never refuses)


@route(POST, "/api/export")
@in_video
def post_export(h, body, c, d):
    if not EXPORTING.acquire(blocking=False): return {"error": "Já tem um vídeo sendo exportado. Espere ele terminar."}, 409
    key, scale = f"{c['id']}:{body['slug']}", 1.0 if body.get("quality") != "draft" else 0.5
    title = brands._read(os.path.join(d, "brief.json"), {}).get("topic") or body["slug"]

    def say(ev):
        EXPORT[key] = ev = {**ev, "ch": c["id"], "slug": body["slug"], "title": title}
        sessions.bus.emit(False, ev="export", **ev)
        if ev["stage"] in ("done", "error"): brands._write(_exports(), EXPORT)

    def job():
        try:
            r = render.export(d, scale=scale, progress=say)
            say({"stage": "done", "mp4": r["mp4"], "url": "/file?p=" + quote(r["mp4"])})
        except Exception as e:  # shown to the user in the export card; the app stays up
            say({"stage": "error", "error": str(e)[:300]})
        finally: EXPORTING.release()
    say({"stage": "start"})
    threading.Thread(target=job, daemon=True).start()
    return {"ok": True}


@route(GET, "/api/export")
def get_export(h, q): return list(EXPORT.values())  # the page puts the cards back after a reload


@route(POST, "/api/export_seen")
def post_export_seen(h, body, c):  # the owner closed the card of an ended export
    ev = EXPORT.get(key := f"{c['id']}:{body.get('slug')}")
    if ev and ev["stage"] in ("done", "error"): EXPORT.pop(key); brands._write(_exports(), EXPORT)
    return {"ok": True}


@route(POST, "/api/share")
def post_share(h, body, c):
    d = brand_of(c) and brands.video_dir(c, body.get("slug"))
    if not d: return {"error": "Vídeo não encontrado."}, 404
    path = os.path.realpath(os.path.join(d, "out", os.path.basename(str(body.get("name", "")))))
    if not path.endswith(".mp4") or not os.path.isfile(path): return {"error": "Exporte o vídeo antes."}, 400
    try: return share.start(path)
    except (OSError, ValueError) as e: return {"error": str(e)}, 400


@route(POST, "/api/share_stop")
def post_share_stop(h, body, c):
    share.stop(); return {"ok": True}


@route(GET, "/api/store")
def get_store(h, q):
    c = config.CH.get(q.get("ch"))
    return {"catalog": skills_store.catalog(), "installed": skills_store.installed(c) if c else {}}


@route(POST, "/api/store_install")
def post_store_install(h, body, c):
    if not c: return {"error": "Escolha um canal ou marca."}, 400
    try: return {"installed": {**skills_store.installed(c)}, "done": skills_store.install(c, str(body.get("id", "")))}
    except ValueError as e: return {"error": str(e)}, 400


@route(POST, "/api/store_remove")
def post_store_remove(h, body, c):
    if not c: return {"error": "Escolha um canal ou marca."}, 400
    try: return {"installed": skills_store.remove(c, str(body.get("id", "")))}
    except ValueError as e: return {"error": str(e)}, 400


@route(GET, "/api/library")
def get_library(h, q):
    try: lim = max(1, min(500, int(q.get("limit", 200))))
    except ValueError: lim = 200
    return {"items": library.search(q.get("q", ""), q.get("kind", ""), lim, q.get("cleared") == "1")}


@route(POST, "/api/library_meta")
def post_library_meta(h, body, c):
    try: return library.set_meta(str(body.get("path", "")), body.get("meta") or {})
    except ValueError as e: return {"error": str(e)}, 400


@route(POST, "/api/library_fetch")
def post_library_fetch(h, body, c):  # Freesound, CC0 only: a search, or one sound into the library
    key = os.environ.get("FREESOUND_API_KEY", "")
    try:
        if body.get("item"): return library.freesound_get(body["item"], key, kind=body.get("kind", "sfx"))
        return {"items": library.freesound(str(body.get("q", ""))[:100], key)}
    except ValueError as e: return {"error": str(e)}, 400


@route(GET, "/api/connectors")
def get_connectors(h, q):
    return {"connectors": connectors.get(q["ch"])} if q.get("ch") in config.CH else ({"error": "unknown channel"}, 400)


@route(POST, "/api/connectors")
def post_connectors(h, body, c):
    if not c: return {"error": "unknown channel"}, 400
    try: return {"connectors": connectors.set(c["id"], str(body.get("id", "")), bool(body.get("on")))}
    except ValueError as e: return {"error": str(e)}, 400


@route(GET, "/api/providers")
def get_providers(h, q): return providers.state()


@route(POST, "/api/provider")
def post_provider(h, body, c):
    if not c: return {"error": "unknown channel"}, 400
    with sessions.CONVS:
        old = providers.get(c["id"])
        who = providers.PROVIDERS[old]["label"] if providers.native(old) else "Claude"
        if any(s.ch is c and s.busy() for s in sessions.convs.values()):  # never cut a render or a tool call
            return {"error": config.L(f"O {who} está trabalhando neste canal. Troque o modelo quando ele terminar.",
                                      f"{who} is working on this channel. Change the model when it is done.",
                                      f"{who} está trabajando en este canal. Cambia el modelo cuando termine.")}, 409
        try: r = providers.set(c["id"], str(body.get("provider", "")), body.get("model") or None)
        except ValueError as e: return {"error": str(e)}, 400
        if providers.native(old) or providers.native(r["provider"]):
            if r["provider"] != old: sessions.switched(c)  # another program: its conversation starts clean; the same one goes on
            return r
        for s in sessions.convs.values():  # an idle conversation keeps its old provider: end it, the next message starts on the new one
            if s.ch is c and s.alive(): s.proc.terminate()
    return r


def on_this_pc(h, post=False):
    """The request comes from the app's own page on this PC (never the phone link): a loopback client, this server's own
    name and port in Host, and the same Origin. A POST must carry the Origin; a same-origin GET has none."""
    host, org = (h.headers.get("Host") or "").lower(), h.headers.get("Origin")
    try: local = ipaddress.ip_address(h.client_address[0]).is_loopback
    except ValueError: local = False
    return (local and host in {f"{n}:{h.server.server_port}" for n in ("127.0.0.1", "localhost", "[::1]")}
            and (org.lower() == "http://" + host if org is not None else not post))


@route(GET, "/api/ai_accounts")
def get_ai_accounts(h, q):  # ChatGPT and Google logins on this PC; asks the CLIs only for the page on this PC
    if not on_this_pc(h) or not ai_accounts.supported():
        return {"local": False, "accounts": {a: {"installed": False, "status": "unknown"} for a in ai_accounts.AGENTS}}
    return {"local": True, "accounts": ai_accounts.accounts()}


@route(POST, "/api/ai_account")
def post_ai_account(h, body, c):  # a click: the login, or the agent in the channel's folder, in a console window of its own
    if not on_this_pc(h, post=True):
        return {"error": config.L("Só dá para abrir no próprio PC.", "This only opens on the PC itself.", "Esto solo se abre en el propio PC.")}, 403
    if h.headers.get_content_type() != "application/json": return {"error": "JSON only"}, 415
    agent, action = body.get("agent"), body.get("action")
    if agent not in ai_accounts.AGENTS or action not in ai_accounts.ACTIONS: return {"error": "unknown agent or action"}, 400
    if not c and (action == "open" or body.get("ch") is not None): return {"error": "unknown channel"}, 400
    if action == "open" and not os.path.isdir(c["cwd"]):
        return {"error": config.L("A pasta do canal não existe.", "The channel's folder does not exist.", "La carpeta del canal no existe.")}, 400
    if not ai_accounts.supported():
        return {"error": config.L("Por enquanto, só no Windows.", "Windows only for now.", "Por ahora, solo en Windows.")}, 501
    try: ai_accounts.launch(agent, action, c["cwd"] if action == "open" else None)  # the login needs no project: it opens in the home folder
    except LookupError:
        return {"error": config.L(f"O programa {agent} não está instalado neste PC.", f"The {agent} program is not installed on this PC.",
                                  f"El programa {agent} no está instalado en este PC.")}, 404
    except OSError as e:
        print("ai_account:", agent, type(e).__name__, file=sys.stderr)
        return {"error": config.L(f"Não consegui abrir o {agent}.", f"Could not open {agent}.", f"No pude abrir {agent}.")}, 500
    return {"ok": True}


def media_key(path):
    """True when a /media/<key>/... path carries this run's key (brands.MEDIA_KEY)."""
    parts = path.split("/", 3)
    return len(parts) == 4 and parts[1] == "media" and hmac.compare_digest(parts[2].encode(), brands.MEDIA_KEY.encode())


def media_path(rest):
    """The real path of /media/<brand>/<video>/<rel>, or None. Only inside that video's folder, never a secret file.
    Scenes (html/js/css) only from the video's scenes/ folder, which Claude writes: an upload can never be one."""
    parts = rest.split("/", 2)
    if len(parts) != 3: return None
    c = brand_of(config.CH.get(parts[0]))
    d = c and brands.video_dir(c, parts[1])
    real = d and project.inside(d, parts[2])
    if not real or not os.path.isfile(real) or episodes.SECRET.search(os.path.basename(real)): return None
    if real.lower().endswith((".html", ".js", ".mjs", ".css")) and not real.startswith(os.path.realpath(os.path.join(d, "scenes")) + os.sep): return None
    return real
