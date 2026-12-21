"""Install or update an engine pack: read it once, stage every file, then commit all of it or put everything back.

channels.import_engine is the door; engine_pack.inspect_pack says what the pack holds and whether its signature is good.
Nothing of the pack runs here. Messages go to the page, so they never carry a path of this PC.
"""
import channels, config, episodes, sessions
import engine_pack, engine_recovery
from engine_recovery import is_link, plain, present, sha, sync_dirs
import hashlib, json, os, shutil, time, uuid, zipfile, zlib

USER_DATA = {"_analytics", "_marca", ".git"}  # folders of the channel root that belong to the user, never to an engine
BROKEN = "O pacote está corrompido."


class Refused(Exception):
    """An answer for the user: (message or {"exists": ...}, http status)."""
    def __init__(self, what, status):
        super().__init__(status)
        self.answer = what, status


# ---------- reading the pack ----------
def digest_of(f):
    """SHA-256 of the whole open file, never reading past the size limit."""
    h, size = hashlib.sha256(), 0
    f.seek(0)
    while b := f.read(1 << 20):
        size += len(b)
        if size > engine_pack.MAX_PACK: raise Refused("O pacote é grande demais.", 413)
        h.update(b)
    f.seek(0)
    return h.hexdigest()


def inspect(z, signed):
    """(manifest, [(ZipInfo, "skill" or "engine", [path parts])], verified). inspect_pack already refused bad paths, names
    that are the same file on Windows, a file that is also a folder, and sizes over its limits."""
    try: man, entries, verified = engine_pack.inspect_pack(z, require_signed=signed)
    except engine_pack.PackError as e: raise Refused(str(e)[:200] or BROKEN, 400) from None
    except (zipfile.BadZipFile, zlib.error, RuntimeError, EOFError, KeyError, ValueError, OSError): raise Refused(BROKEN, 400) from None
    verified = verified is True
    if signed and not verified: raise Refused("O pacote não tem uma assinatura válida.", 400)
    files = []
    for info, rel in entries:
        kind, *parts = rel.split("/")
        files.append((info, kind, parts))
    return man, files, verified


# ---------- checks on this PC ----------
def same(a, b): return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def has_links(root, skip=()):
    """Any symlink or junction in the tree. The folders in skip (episodes, which an install never touches) are not opened."""
    if is_link(root): return True
    todo = [root] if present(root) else []
    while todo:
        with os.scandir(todo.pop()) as it:
            for e in it:
                if os.path.normcase(e.path) in skip: continue
                if e.is_symlink() or e.is_junction(): return True
                if e.is_dir(follow_symlinks=False): todo.append(e.path)
    return False


def registered(cid, skill, name, version, dest, user, verified, overwrite):
    """The channels.json entry this pack updates, or None for a new install. Refuses whatever would mix with another channel,
    and an older version: always for a signed pack, until the user confirms for a plain one."""
    mine = next((c for c in user if isinstance(c, dict) and c.get("id") == cid), None)
    live = config.CH.get(cid)
    if live and not mine: raise Refused(f'"{cid}" já é um canal deste app.', 409)
    if mine:
        if "engine" not in mine or mine.get("kind") or mine.get("layout") != "generic": raise Refused("Esse canal não veio de um pacote de engine.", 409)
        for c in filter(None, (mine, live)):
            if c.get("skill") != skill: raise Refused("Esse canal usa outra skill.", 409)
            if not isinstance(c.get("cwd"), str) or not same(c["cwd"], dest["engine"]): raise Refused("Esse canal fica em outra pasta.", 409)
    others = [c for c in (*config.CHANNELS, *user) if isinstance(c, dict) and c.get("id") != cid]
    if any(str(c.get("name", "")).casefold() == name.casefold() for c in others): raise Refused("Já existe um canal com esse nome.", 409)
    if any(str(c.get("skill", "")).casefold() == skill.casefold() for c in others): raise Refused("Outro canal já usa essa skill.", 409)
    if not mine:
        if present(dest["skill"]): raise Refused("Já existe uma skill com esse nome.", 409)
        if present(dest["engine"]): raise Refused("Já existe uma pasta com o id dessa engine.", 409)
        return None
    if mine.get("signed_install") and not verified: raise Refused("Essa engine foi instalada com assinatura. Use um pacote assinado.", 409)
    # an update never deletes files: old unsigned code could stay in a channel marked as signed
    if verified and not mine.get("signed_install"): raise Refused("Essa engine foi instalada sem assinatura. Não instalo um pacote assinado por cima dela.", 409)
    new, now = engine_pack.version_key(version), engine_pack.version_key(mine.get("engine"))
    older = bool(new and now and new < now)
    if older and verified: raise Refused("Você já tem uma versão mais nova dessa engine. Não instalo a anterior por cima dela.", 409)
    if not overwrite: raise Refused({"exists": name, "version": mine.get("engine", ""), "older": older}, 409)
    return mine


def protect(c, files, dest):
    """An update writes only engine files: never an episode (what episodes.scan lists, or would list), the channel's own
    data or a key. Returns the episode folders."""
    eps = {os.path.normcase(f) for _, f, _ in episodes.scan(c)}
    home = [p.casefold() for p in str(c.get("eps") or "").replace("\\", "/").split("/") if p]
    for _, kind, parts in files:
        if kind != "engine": continue
        low, out = [p.casefold() for p in parts], os.path.join(dest["engine"], *parts)
        inner = low[len(home):] if low[:len(home)] == home else []
        if (len(inner) > 1 and not inner[0].startswith("_")) or any(os.path.normcase(out).startswith(e + os.sep) for e in eps):
            raise Refused("O pacote mexe em pastas de episódios.", 409)
        if low[0] in USER_DATA or low[:2] == ["_style", "refs"] or (episodes.SECRET.search(parts[-1]) and present(out)):
            raise Refused("O pacote mexe em dados do canal.", 409)
    return eps


def working(cid):
    """A conversation or an engine command of this channel is under way (call it under CONVS and RUNS_LOCK)."""
    return any(k.split(":")[0] == cid and s.busy() for k, s in sessions.convs.items()) or (channels.RUNS.get(cid) or {}).get("code", 0) is None


# ---------- writing ----------
def make_dirs(p, made):
    """os.makedirs that notes the folders it made, so a failed install can take them away."""
    todo = []
    while not os.path.isdir(p):
        todo.append(p)
        if os.path.dirname(p) == p: raise FileNotFoundError("no such drive")
        p = os.path.dirname(p)
    for d in reversed(todo): os.mkdir(d); made.append(d)


def roll_back(done, made):
    """Undo the commit, last file first. False when a file could not be put back: its backup must then stay."""
    ok = True
    for out, old in reversed(done):
        try:
            if old is None:
                if present(out): os.unlink(out)
            elif present(old): os.replace(old, out)
            else: os.lstat(out)  # no backup: the original never left its place, so it must be there
        except OSError: ok = False
    for d in reversed(made):
        try: os.rmdir(d)
        except OSError: pass  # not empty: something else is in it
    return ok


def journal_of(tx, tmp, files, hashes, dest, roots):
    """What engine_recovery needs to finish or undo this install. Taken before any target changes."""
    listed, dirs, seen = [], [], set()
    for i, (_, kind, parts) in enumerate(files):
        if not plain(dest[kind], parts): raise Refused("Há um atalho ou uma pasta no lugar de um arquivo da engine.", 409)
        listed.append([kind, parts, hashes[i], sha(os.path.join(dest[kind], *parts))])
        for n in range(1, len(parts)):
            d = os.path.join(dest[kind], *parts[:n])
            if os.path.normcase(d) in seen: continue
            seen.add(os.path.normcase(d))
            if not present(d): dirs.append([i, n])
    return {"v": 1, "tx": tx, "id": os.path.basename(dest["engine"]), "skill": os.path.basename(dest["skill"]),
            "old": sha(config.CHJSON), "new": sha(tmp), "files": listed, "dirs": dirs,
            "made": [k for k, d in dest.items() if not present(d)], "roots": roots}


def write_all(z, f, digest, files, dest, user):
    """Stage every file and the new channels.json next to where they go, note it in the journal, then swap them in. All or
    nothing, also when the app dies halfway: the next start runs engine_recovery.recover()."""
    made, done, stages, hashes, roots, keep, saved, noted = [], [], {}, [], [], False, False, False
    tx = uuid.uuid4().hex
    tmp = engine_recovery.tmp_path(tx)
    try:
        for kind, d in dest.items():  # in videos/ and skills/ themselves: the same volume as the target
            root = os.path.dirname(d)
            if not present(root): roots.append(kind)
            make_dirs(root, made)
            stage = engine_recovery.stage_path(d, tx)
            os.mkdir(stage); stages[kind] = stage
            for n in ("new", "old"): os.mkdir(os.path.join(stage, n))
        for i, (info, kind, _) in enumerate(files):
            h = hashlib.sha256()
            with open(os.path.join(stages[kind], "new", str(i)), "xb") as t:
                try:
                    with z.open(info) as src:
                        while b := src.read(1 << 20): h.update(b); t.write(b)
                except OSError: raise
                except Exception: raise Refused(BROKEN, 400) from None  # bad CRC, bad stream, password
                t.flush(); os.fsync(t.fileno())
            hashes.append(h.hexdigest())
        if digest_of(f) != digest: raise Refused("O pacote mudou durante a instalação.", 409)
        with open(tmp, "x", encoding="utf-8") as t:
            try: json.dump(user, t, ensure_ascii=False, indent=1)
            except ValueError: raise Refused("engine.json está quebrado.", 400) from None  # text that is not valid Unicode
            t.flush(); os.fsync(t.fileno())
        sync_dirs(p for s in stages.values() for p in (os.path.join(s, "new"), s, os.path.dirname(s)))
        record = journal_of(tx, tmp, files, hashes, dest, roots)
        noted = True  # before the call: it may fail with the journal already in place
        engine_recovery.write_journal(record)

        for d in dest.values(): make_dirs(d, made)
        for i, (_, kind, parts) in enumerate(files):
            new, out = os.path.join(stages[kind], "new", str(i)), os.path.join(dest[kind], *parts)
            if not plain(dest[kind], parts): raise Refused("Há um atalho ou uma pasta no lugar de um arquivo da engine.", 409)
            make_dirs(os.path.dirname(out), made)
            old = os.path.join(stages[kind], "old", str(i)) if present(out) else None
            if (old is None) != (record["files"][i][3] is None): raise OSError("the target changed after the journal")
            done.append((out, old))  # before the moves: roll_back sees by the backup how far this one got
            if old:
                if os.name != "nt": shutil.copymode(out, new)
                os.replace(out, old)
            os.replace(new, out)
        sync_dirs([p for out, _ in done for p in (out, os.path.dirname(out)) if os.path.isdir(p)] + [os.path.dirname(d) for d in made]
                  + [os.path.join(s, n) for s in stages.values() for n in ("new", "old")])
        os.replace(tmp, config.CHJSON)  # last: from here on the install counts
        saved = True
    except BaseException as e:
        keep = not roll_back(done, made)
        if keep: raise Refused("A instalação falhou e nem tudo voltou ao lugar. Guardei as cópias antigas.", 500) from e
        if isinstance(e, PermissionError): raise Refused("Não consegui gravar a engine. Feche o que estiver usando ela.", 409) from e
        if isinstance(e, OSError): raise Refused("Não consegui gravar a engine. Nada mudou.", 500) from e
        raise
    finally:
        if not keep:  # else the staging, tmp and the journal all stay: the next start tries again with them
            if saved:
                try: sync_dirs([os.path.dirname(config.CHJSON)])
                except OSError: pass
            for s in stages.values(): shutil.rmtree(s, ignore_errors=True)
            try: os.unlink(tmp)  # after the files are back: recovery reads a missing tmp as "nothing left to undo"
            except OSError: pass
            for d in reversed([] if saved else made):  # roll_back could not remove videos/ or skills/ while the staging was in it
                try: os.rmdir(d)
                except OSError: pass
            if noted:
                try: engine_recovery.drop(engine_recovery.journal_path())  # last
                except OSError: pass  # the next start finds everything settled and removes it


def version_of(man): return str(man.get("version") or "")[:20]


def entry(man, mine, name, cwd, verified):
    """The channels.json entry: only known fields of the pack, over what the channel already had."""
    cid = man["id"]
    words = [w for w in cid.split("_") if w]
    c = {**(mine or {}), "id": cid, "name": name,
         "mono": str(man.get("mono") or (words[0][0] + words[1][0] if len(words) > 1 else words[0][:2]))[:2].upper(),
         "about": str(man.get("about") or "")[:80], "skill": man["skill"], "cwd": cwd, "layout": "generic",
         "engine": version_of(man), "needs": man.get("needs") if isinstance(man.get("needs"), dict) else {},
         "commands": channels.commands_of(man), "created": (mine or {}).get("created") or time.strftime("%Y-%m-%d %H:%M")}
    if verified: c["signed_install"] = True  # our own check, never something the pack says
    return c


def put(z, f, digest, man, files, verified, overwrite):
    """The install itself, with every conversation and engine command held. Returns the channel."""
    cid, skill = man["id"], man["skill"]
    dest = engine_recovery.targets(cid, skill)
    with sessions.CONVS, channels.RUNS_LOCK:
        try: pending = present(engine_recovery.journal_path())
        except OSError: pending = True
        if pending:
            raise Refused(config.L("Uma instalação anterior foi interrompida. Feche e abra o Video Studio para recuperar.",
                                   "An earlier install was interrupted. Close and reopen Video Studio to recover it.",
                                   "Una instalación anterior se interrumpió. Cierra y vuelve a abrir Video Studio para recuperarla."), 409)
        try: user = config.read_user_channels()
        except (OSError, ValueError): raise Refused("Não consegui ler channels.json.", 500) from None
        old = next((c for c in user if isinstance(c, dict) and c.get("id") == cid), None)
        name = str((old or {}).get("name") or man["name"])  # an update keeps the name: deliveries/<name>/ hangs on it
        try:  # nothing is written yet: a folder that cannot be checked stops the install here
            mine = registered(cid, skill, name, version_of(man), dest, user, verified, overwrite)
            if working(cid): raise Refused("Há um trabalho em andamento nesse canal. Espere acabar ou pare a conversa.", 409)
            eps = protect({**mine, "cwd": dest["engine"]}, files, dest) if mine else set()
            if is_link(config.CHJSON) or any(is_link(os.path.dirname(d)) for d in dest.values()) or has_links(dest["skill"]) or has_links(dest["engine"], eps):
                raise Refused("Há um atalho nas pastas da engine. Não instalo por cima dele.", 409)
            if not all(plain(dest[kind], parts) for _, kind, parts in files): raise Refused("Há uma pasta no lugar de um arquivo da engine.", 409)
        except OSError: raise Refused("Não consegui conferir as pastas da engine.", 500) from None
        c = entry(man, mine, name, dest["engine"], verified)
        write_all(z, f, digest, files, dest, [c if x is mine else x for x in user] if mine else [*user, c])
        if cid in config.CH: config.CH[cid].update(c)
        else: config.CHANNELS.append(c); config.CH[cid] = c
    return c


def install(path, overwrite=False, *, require_signed=False, preview=False, expected_digest=None):
    """See channels.import_engine. One open file serves the hash, the check and the extraction."""
    signed = bool(require_signed) or os.fspath(path).lower().endswith(".ssengine")
    try: f = open(path, "rb")
    except OSError: return None, ("Não consegui abrir o pacote.", 400)
    try:
        with f:
            try:
                if os.fstat(f.fileno()).st_size > engine_pack.MAX_PACK: raise Refused("O pacote é grande demais.", 413)
                digest = digest_of(f)
            except OSError: raise Refused("Não consegui ler o pacote.", 400) from None
            if expected_digest is not None and str(expected_digest).lower() != digest: raise Refused("O pacote mudou depois da conferência. Escolha o arquivo de novo.", 409)
            try: z = zipfile.ZipFile(f)
            except (OSError, ValueError, RuntimeError, zipfile.BadZipFile): raise Refused("O arquivo não é um pacote de engine (.zip).", 400) from None
            with z:
                man, files, verified = inspect(z, signed)
                if preview:
                    return {"id": man["id"], "name": man["name"], "version": version_of(man), "verified": verified,
                            "files": len(files), "digest": digest}, None
                c = put(z, f, digest, man, files, verified, overwrite)
    except Refused as e: return None, e.answer
    return {"id": c["id"], "name": c["name"], "files": len(files), "missing": channels.lacking(channels.needs_of(c))}, None
