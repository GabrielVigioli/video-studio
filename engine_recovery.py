"""The journal of an engine install, and its recovery when the app died halfway through one.

engine_install.write_all writes the journal (.engine-install.json, next to channels.json) after staging every file and before
touching a target folder. channels.json is swapped last, so it says how far the install got: still the old one, everything
goes back; already the new one, only the staging is left to clean. recover() never writes channels.json.
The journal holds ids, relative parts and hashes, never a full path, and is checked again before use. Whatever does not match
raises RecoveryError before the first change: the journal and the backups stay. Its messages never carry a path of this PC.
"""
import config, engine_pack
import hashlib, json, os, re, stat, time

if os.name == "nt": import msvcrt
else: import fcntl

KINDS = ("skill", "engine")
KEYS = {"v", "tx", "id", "skill", "old", "new", "files", "dirs", "made", "roots"}
MAX_JOURNAL = 16 * engine_pack.MB


class RecoveryError(Exception):
    """The interrupted install could not be settled safely; the journal is still there."""


# ---------- files (engine_install uses these too) ----------
def present(p):
    """os.path.lexists, but a path that cannot be looked at raises OSError instead of passing for absent."""
    try: os.lstat(p)
    except (FileNotFoundError, NotADirectoryError): return False
    return True


def is_link(p): return os.path.islink(p) or os.path.isjunction(p)


def plain(root, parts):
    """No link from the parent of root down to the target, folders are folders, the target is a file or absent, and the
    name is the real one (a Windows short name such as _ANALY~1 is not)."""
    p = os.path.dirname(root)
    if is_link(p): return False
    want = os.path.join(os.path.realpath(p), os.path.basename(root), *parts)
    if os.path.normcase(os.path.realpath(os.path.join(root, *parts))) != os.path.normcase(want): return False
    names = [os.path.basename(root), *parts]
    for n, name in enumerate(names):
        p = os.path.join(p, name)
        if is_link(p): return False
        if not present(p): return True
        if not (os.path.isfile(p) if parts and n == len(names) - 1 else os.path.isdir(p)): return False
    return True


def sha(p):
    """SHA-256 of a real file, None when there is nothing there."""
    if not present(p): return None
    need(not is_link(p) and os.path.isfile(p), "a link or a folder took the place of a file")
    with open(p, "rb") as f: return hashlib.file_digest(f, "sha256").hexdigest()


def sync_dirs(paths):
    """Make renames and new names in these folders durable. Windows has no such call for a folder."""
    if os.name == "nt": return
    for p in set(paths):
        fd = os.open(p, os.O_RDONLY)
        try: os.fsync(fd)
        finally: os.close(fd)


def drop(p, folder=False):
    """Remove one file or one empty folder, with a few tries: an antivirus may hold it for a moment."""
    for left in range(5, -1, -1):
        try: return os.rmdir(p) if folder else os.unlink(p)
        except FileNotFoundError: return
        except OSError:
            if not left: raise
            if os.name == "nt" and not folder:  # a read-only file cannot be deleted on Windows
                try: os.chmod(p, stat.S_IWRITE)
                except OSError: pass
            time.sleep(0.05)


# ---------- one app per data folder ----------
def lock_path(): return os.path.join(os.path.dirname(config.CHJSON), ".studio.lock")


def hold_data():
    """Reserve this data folder for this process: the open file, to be kept until the app ends. OSError when another app
    has it (the port only stops a second app on the same port). The system frees it when the process dies, so the file
    itself means nothing and stays."""
    f = open(lock_path(), "a+b")
    try:
        f.seek(0)
        if os.name == "nt": msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else: fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BaseException:
        f.close()
        raise
    return f


# ---------- the journal ----------
def journal_path(): return os.path.join(os.path.dirname(config.CHJSON), ".engine-install.json")


def tmp_path(tx): return os.path.join(os.path.dirname(config.CHJSON), f".channels-{tx}.tmp")


def stage_path(target, tx): return os.path.join(os.path.dirname(target), ".ss-install-" + tx)


def targets(cid, skill): return {"skill": os.path.join(config.SKILLS, skill), "engine": os.path.join(config.VIDEOS, cid)}


def write_journal(record):
    """Whole or not at all: a synced temporary file, then a rename."""
    tmp = os.path.join(os.path.dirname(config.CHJSON), f".channels-{record['tx']}-journal.tmp")
    try:
        with open(tmp, "x", encoding="utf-8") as f:
            json.dump(record, f, ensure_ascii=False)
            f.flush(); os.fsync(f.fileno())
        os.replace(tmp, journal_path())
        sync_dirs([os.path.dirname(tmp)])
    except BaseException:
        try: os.unlink(tmp)
        except OSError: pass
        raise


def need(ok, why):
    if not ok: raise RecoveryError(why)


def _match(pattern, s): return isinstance(s, str) and re.fullmatch(pattern, s) is not None


def _hash(s): return _match(r"[0-9a-f]{64}", s)


def _part(p):
    return (isinstance(p, str) and p not in ("", ".", "..") and len(p) <= 255 and p[-1] not in ". " and "/" not in p
            and not engine_pack.FORBIDDEN.search(p) and not engine_pack._reserved(p))


def _load(path):
    """The journal, with every field checked: nothing in it can name a place outside the two target folders."""
    bad = "the install journal is not valid"
    need(not is_link(path) and os.path.isfile(path) and os.path.getsize(path) <= MAX_JOURNAL, bad)
    with open(path, "rb") as f: j = engine_pack._json(f.read(), "utf-8", "journal")
    need(set(j) == KEYS and type(j["v"]) is int and j["v"] == 1 and _match(r"[0-9a-f]{32}", j["tx"]), bad)
    need(_match(r"[a-z0-9][a-z0-9_]{0,31}", j["id"]) and _match(r"[a-z0-9][a-z0-9-]{0,63}", j["skill"])
         and not engine_pack._reserved(j["id"]) and not engine_pack._reserved(j["skill"]), bad)
    need(_hash(j["new"]) and (j["old"] is None or _hash(j["old"])), bad)
    need(all(isinstance(j[k], list) for k in ("files", "dirs", "made", "roots")) and 0 < len(j["files"]) <= engine_pack.MAX_ENTRIES, bad)
    names, parents = set(), set()
    for x in j["files"]:
        need(isinstance(x, list) and len(x) == 4, bad)
        kind, parts, new, old = x
        need(kind in KINDS and isinstance(parts, list) and 0 < len(parts) < engine_pack.MAX_DEPTH and all(map(_part, parts)), bad)
        need(_hash(new) and (old is None or _hash(old)), bad)
        rel = "/".join([kind, *parts])
        key = engine_pack._key(rel)
        need(len(rel) <= engine_pack.MAX_PATH and key not in names, bad)
        names.add(key)
        while "/" in key:
            key = key.rsplit("/", 1)[0]; parents.add(key)
    need(not names & parents, bad)
    for x in j["dirs"]:  # [file number, depth]: the first parts of that file's path
        need(isinstance(x, list) and len(x) == 2 and all(type(n) is int for n in x) and 0 <= x[0] < len(j["files"]), bad)
        need(0 < x[1] < len(j["files"][x[0]][1]), bad)
    need(all(k in KINDS for k in j["made"] + j["roots"]), bad)
    return j


# ---------- recovery ----------
def _staged(stage, kind, files):
    """{"new": numbers, "old": numbers} still in the staging folder. Anything the install did not put there is a conflict."""
    got = {"new": set(), "old": set()}
    if not present(stage): return got
    odd = "the staging folder holds something else"
    need(plain(stage, ()), odd)
    allowed = {str(i): i for i, x in enumerate(files) if x[0] == kind}
    for name in os.listdir(stage):
        need(name in got and plain(os.path.join(stage, name), ()), odd)
        for n in os.listdir(os.path.join(stage, name)):
            p = os.path.join(stage, name, n)
            need(n in allowed and not is_link(p) and os.path.isfile(p), odd)
            got[name].add(allowed[n])
    return got


def _listed(path, j):
    """The new channels.json does register this engine."""
    with open(path, encoding="utf-8") as f: user = json.load(f)
    need(isinstance(user, list) and any(isinstance(c, dict) and c.get("id") == j["id"] and c.get("skill") == j["skill"] for c in user),
         "the channel list does not match the journal")


def _undo(j, outs, stages, got):
    """[(backup or None, target)] that puts the old files back. Raises when any file is not in a state the install leaves."""
    todo = []
    for i, (kind, _, new, old) in enumerate(j["files"]):
        now, staged = sha(outs[i]), i in got[kind]["new"]
        if i in got[kind]["old"]:  # the original was moved away
            backup = os.path.join(stages[kind], "old", str(i))
            need(old is not None and sha(backup) == old and (now is None or (now == new and not staged)), "a file changed after the interruption")
            todo.append((backup, outs[i]))
        elif old is not None: need(now == old, "an original file is missing or changed")  # never moved, or already back
        elif now is not None:
            need(now == new and not staged, "a file changed after the interruption")
            todo.append((None, outs[i]))
    return todo


def _recover(path):
    j = _load(path)
    dest, files, tmp = targets(j["id"], j["skill"]), j["files"], tmp_path(j["tx"])
    stages = {k: stage_path(dest[k], j["tx"]) for k in KINDS}
    outs = [os.path.join(dest[kind], *parts) for kind, parts, _, _ in files]
    link = "a link or a folder took the place of a file"
    need(all(plain(dest[k], ()) for k in KINDS) and all(plain(dest[kind], parts) for kind, parts, _, _ in files), link)
    got = {k: _staged(stages[k], k, files) for k in KINDS}

    # everything is decided here, before the first change; undo None: the install had finished
    now, waiting = sha(config.CHJSON), sha(tmp)
    unmoved = any(got[k]["new"] for k in KINDS)
    if waiting is not None:  # channels.json was not swapped
        need(waiting == j["new"] and now == j["old"], "the channel list changed after the interruption")
        _listed(tmp, j)
        undo = _undo(j, outs, stages, got)
    else:
        need(now in (j["old"], j["new"]), "the channel list changed after the interruption")
        # a reinstall can leave channels.json identical: then the files themselves have to tell
        done = now == j["new"] and (j["old"] != j["new"] or (not unmoved and all(sha(o) == x[2] for o, x in zip(outs, files))))
        if done:
            need(not unmoved, "the install is registered but incomplete")
            _listed(config.CHJSON, j)
            undo = None
        else:
            undo = _undo(j, outs, stages, got)
            need(not undo, "the new channel list is missing")  # tmp only goes away after every file is back

    if undo is not None:
        for backup, out in reversed(undo):
            if backup: os.replace(backup, out)
            else: drop(out)
        folders = [os.path.join(dest[files[i][0]], *files[i][1][:n]) for i, n in sorted(j["dirs"], key=lambda x: -x[1])]
        for d in [*folders, *(dest[k] for k in j["made"])]:
            if present(d) and not os.listdir(d): drop(d, folder=True)  # with something of the user inside, it stays
        sync_dirs(p for o in outs for p in [os.path.dirname(o)] if os.path.isdir(p))
    for k in KINDS:
        for name, numbers in got[k].items():
            for i in numbers:
                p = os.path.join(stages[k], name, str(i))
                if present(p): drop(p)
            if present(os.path.join(stages[k], name)): drop(os.path.join(stages[k], name), folder=True)
        if present(stages[k]): drop(stages[k], folder=True)
    if present(tmp): drop(tmp)
    if undo is not None:
        for k in j["roots"]:  # videos/ or skills/ itself
            root = os.path.dirname(dest[k])
            if present(root) and not os.listdir(root): drop(root, folder=True)
    sync_dirs(p for p in (os.path.dirname(path), *(os.path.dirname(d) for d in dest.values())) if os.path.isdir(p))
    drop(path)  # last: until here a new start repeats the recovery


def recover():
    """Settle an install the app did not finish. True when there was one, False when there is no journal. RecoveryError
    leaves the journal in place. Call it with hold_data() held and before anything reads or writes the channels."""
    try:
        path = journal_path()
        if not present(path): return False
        _recover(path)
        return True
    except (OSError, ValueError, RecursionError) as e:
        raise RecoveryError("the interrupted install could not be read or undone") from e
