"""Checks an engine pack (.zip / .ssengine) before channels.import_engine writes anything to disk.

A plain pack holds engine.json, skill/ and engine/, at the root or inside one wrapper folder. An official pack is flat and
also has release.json (size and SHA-256 of every other file) and release.sig (raw Ed25519 signature of release.json's exact
bytes). A pack with either release file is official or refused: it is never read as a plain one.
"""
import hashlib, json, re, stat, unicodedata, zipfile, zlib

MB = 1024 * 1024
MAX_PACK = 256 * MB  # the pack file itself
MAX_ENTRIES, MAX_TOTAL, MAX_FILE = 4096, 512 * MB, 192 * MB
MAX_MANIFEST, MAX_RELEASE = 256 * 1024, 2 * MB
MAX_PATH, MAX_DEPTH = 512, 32

# key_id: the 32 raw bytes of an Ed25519 public key. Only here in the code, never read from a file, the environment or a pack.
TRUSTED_KEYS: dict[str, bytes] = {
    "release-2026": bytes.fromhex("cd5a42789eed799a41b2d6fb7bdf5492c56dcf9dcb2c14d958b3d7a5c94d8155"),
}

RELEASE, SIGNATURE = "release.json", "release.sig"
RESERVED = {"con", "prn", "aux", "nul", "conin$", "conout$", "clock$", *(p + n for p in ("com", "lpt") for n in "0123456789¹²³")}
FORBIDDEN = re.compile(r'[\x00-\x1f<>:"|?*\\]')


def version_key(v):
    """(1, 10) for "1.10", to compare versions; None when it is not one to four numbers with dots. "1.0" equals "1"."""
    if not isinstance(v, str) or not re.fullmatch(r"[0-9]{1,4}(\.[0-9]{1,4}){0,3}", v): return None
    parts = [int(n) for n in v.split(".")]
    while len(parts) > 1 and not parts[-1]: parts.pop()
    return tuple(parts)


class PackError(ValueError):
    """A pack that must not be installed; str(e) is the message for the user."""


def _key(path):
    """Two paths with the same key are the same file on Windows (or on a disk that normalizes Unicode)."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", path).casefold())


def _reserved(part):
    return part.split(".")[0].rstrip(" ").lower() in RESERVED


AGENT_SETTINGS = {".claude", ".codex", ".gemini", ".mcp.json"}


def _check_path(info):
    """The entry's path without a directory's final slash; PackError when Windows could not hold it or it leaves the pack."""
    path = info.filename.removesuffix("/")
    parts = path.split("/")
    # orig_filename: zipfile cuts filename at a NUL and turns \ into / on Windows
    if ("\\" in info.orig_filename or "\0" in info.orig_filename or FORBIDDEN.search(path)
            or len(path) > MAX_PATH or len(parts) > MAX_DEPTH
            or any(p in ("", ".", "..") or p[-1] in ". " or len(p) > 255 or _reserved(p) for p in parts)):
        raise PackError("O pacote tem um caminho inválido.")
    return path


def _check_entries(z):
    """Limits and paths of every entry, from the ZIP directory alone. Returns (files {path: info}, nodes {key: is a file})."""
    z.fp.seek(0, 2)  # every zipfile read seeks on its own, so moving here is safe
    infos = z.infolist()
    if z.fp.tell() > MAX_PACK or sum(i.file_size for i in infos) > MAX_TOTAL or any(i.file_size > MAX_FILE for i in infos):
        raise PackError("O pacote é grande demais.")
    if len(infos) > MAX_ENTRIES: raise PackError("O pacote tem arquivos demais.")
    files, nodes, parents = {}, {}, set()
    for i in infos:
        path, folder, kind = _check_path(i), i.filename.endswith("/"), stat.S_IFMT(i.external_attr >> 16)
        if kind not in (0, stat.S_IFREG, stat.S_IFDIR) or (kind == stat.S_IFDIR and not folder) or i.external_attr & 0x400:  # 0x400: Windows reparse point
            raise PackError("O pacote tem um atalho ou arquivo especial.")
        if i.flag_bits & (0x1 | 0x40 | 0x2000): raise PackError("O pacote está protegido por senha.")
        if i.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED): raise PackError("O pacote usa uma compressão não aceita.")
        if folder and i.file_size: raise PackError("O pacote está corrompido.")
        k = _key(path)
        if k in nodes: raise PackError("O pacote tem arquivos repetidos.")
        nodes[k] = not folder
        if not folder: files[path] = i
        while "/" in k:
            k = k.rsplit("/", 1)[0]; parents.add(k)
    if any(nodes.get(k) for k in parents): raise PackError("O pacote tem arquivos repetidos.")  # a file that is also a folder
    return files, nodes | {k: False for k in parents}


def _stream(z, info, sink):
    """Feed the file to sink in blocks. zipfile checks the CRC at the end; the size must be the declared one."""
    n = 0
    try:
        with z.open(info) as f:
            while block := f.read(MB):
                n += len(block)
                if n > info.file_size: break
                sink(block)
    except (zipfile.BadZipFile, zlib.error, EOFError, OSError, RuntimeError, ValueError):  # RuntimeError: also NotImplementedError
        raise PackError("O pacote está corrompido.") from None
    if n != info.file_size: raise PackError("O pacote está corrompido.")


def _read(z, info, limit, name):
    if info.file_size > limit: raise PackError(f"{name} é grande demais.")
    data = bytearray()
    _stream(z, info, data.extend)
    return bytes(data)


def _unique(pairs):
    d = dict(pairs)
    if len(d) != len(pairs): raise ValueError("duplicate key")
    return d


def _constant(name):
    raise ValueError(name)  # NaN and Infinity are not JSON


def _json(raw, encoding, name):
    """raw as a JSON object, without repeated keys or text that cannot be written back as UTF-8."""
    try:
        d = json.loads(raw.decode(encoding), object_pairs_hook=_unique, parse_constant=_constant)
        json.dumps(d, ensure_ascii=False).encode("utf-8")  # a lone surrogate would break channels.json halfway through the write
    except (ValueError, RecursionError): raise PackError(f"{name} está quebrado.") from None
    if not isinstance(d, dict): raise PackError(f"{name} está quebrado.")
    return d


def _verify_signature(key_id, signature, data):
    public = TRUSTED_KEYS.get(key_id) if isinstance(key_id, str) else None
    if public is None: raise PackError("O pacote foi assinado por uma chave desconhecida.")
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except ImportError: raise PackError("Falta um componente para verificar a assinatura. Reinstale o app.") from None
    try: Ed25519PublicKey.from_public_bytes(public).verify(signature, data)
    except (InvalidSignature, ValueError): raise PackError("A assinatura do pacote não é válida.") from None


def _verify_release(z, files, nodes):
    """An official pack: the signature, then every file against the signed list."""
    if RELEASE not in files or SIGNATURE not in files: raise PackError("A assinatura do pacote está incompleta.")
    if files[SIGNATURE].file_size != 64: raise PackError("A assinatura do pacote não é válida.")
    raw = _read(z, files[RELEASE], MAX_RELEASE, RELEASE)
    rel = _json(raw, "utf-8", RELEASE)
    _verify_signature(rel.get("key_id"), _read(z, files[SIGNATURE], 64, SIGNATURE), raw)
    listed = rel.get("files")
    if set(rel) != {"schema", "key_id", "files"} or type(rel["schema"]) is not int or rel["schema"] != 1 or not isinstance(listed, dict):
        raise PackError("O formato deste pacote não é aceito.")
    content = {p: i for p, i in files.items() if p not in (RELEASE, SIGNATURE)}
    if (set(listed) != set(content) or any(p != "engine.json" and not p.startswith(("engine/", "skill/")) for p in content)
            or any(k.split("/")[0] not in ("engine.json", RELEASE, SIGNATURE, "engine", "skill") for k in nodes)):
        raise PackError("Os arquivos do pacote não conferem com a assinatura.")
    for p, info in content.items():
        want = listed[p]
        if (not isinstance(want, dict) or set(want) != {"size", "sha256"} or type(want["size"]) is not int
                or not isinstance(want["sha256"], str) or not re.fullmatch(r"[0-9a-fA-F]{64}", want["sha256"])):
            raise PackError("O formato deste pacote não é aceito.")
        h = hashlib.sha256()
        if want["size"] == info.file_size: _stream(z, info, h.update)
        if want["size"] != info.file_size or h.hexdigest() != want["sha256"].lower():
            raise PackError("Os arquivos do pacote não conferem com a assinatura.")


def _manifest(z, info):
    m = _json(_read(z, info, MAX_MANIFEST, "engine.json"), "utf-8-sig", "engine.json")
    cid, name, skill = (m.get(k) for k in ("id", "name", "skill"))
    if (not all(isinstance(v, str) for v in (cid, name, skill))
            or not re.fullmatch(r"[a-z0-9][a-z0-9_]{0,31}", cid) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", skill)
            or not re.fullmatch(r"[\w][\w ()&'!,.+-]{0,39}", name) or name.endswith(".")
            or any(map(_reserved, (cid, name, skill)))):  # each one names a folder
        raise PackError("engine.json precisa de id, name e skill válidos.")
    return m


def inspect_pack(z: zipfile.ZipFile, require_signed=False) -> tuple[dict, list[tuple[zipfile.ZipInfo, str]], bool]:
    """Check an open pack without writing anything. Returns (manifest, entries, verified): entries are the files to install as
    (ZipInfo, "engine/..." or "skill/..."), without the wrapper folder; verified is True only for a pack signed by a trusted
    key. Every file in entries was read to the end. Raises PackError. Extract from this same z, by ZipInfo."""
    files, nodes = _check_entries(z)
    signed = RELEASE in nodes or SIGNATURE in nodes
    if require_signed and not signed: raise PackError("Este pacote não tem assinatura.")
    top = ""
    if signed: _verify_release(z, files, nodes)
    elif "engine.json" not in files:
        tops = [p[:-len("engine.json")] for p in files if p.count("/") == 1 and p.endswith("/engine.json")]
        if len(tops) > 1: raise PackError("O pacote tem mais de uma engine.")
        top = tops[0] if tops else ""
        if top and (_key(top + RELEASE) in nodes or _key(top + SIGNATURE) in nodes):  # an official pack zipped again inside a folder
            raise PackError("O pacote assinado foi alterado. Baixe de novo.")
    if top + "engine.json" not in files: raise PackError("Falta engine.json no pacote.")
    manifest = _manifest(z, files[top + "engine.json"])
    if signed and version_key(manifest.get("version")) is None: raise PackError("A versão do pacote assinado não é válida.")  # an update compares it
    if top + "skill/SKILL.md" not in files: raise PackError("Falta skill/SKILL.md no pacote.")
    entries = [(i, p[len(top):]) for p, i in files.items() if p.startswith((top + "engine/", top + "skill/"))]
    # the pack's folder becomes the AI program's working folder: its settings there would run commands with no question
    if any(part in AGENT_SETTINGS for _, p in entries for part in p.lower().split("/")):
        raise PackError("O pacote tenta mudar as configurações do programa de IA.")
    if not signed:
        for info, _ in entries: _stream(z, info, lambda block: None)  # a damaged pack fails here, not halfway through the install
    return manifest, entries, signed
