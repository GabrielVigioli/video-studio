"""Gallery looks (gallery_packs.py) through POST /api/engine_import?look=, against temp dirs: never the real videos/, skills
or channels.json. Offline, no browser, no ffmpeg.  Run: python tests/test_gallery_packs.py"""
import _path  # noqa: F401  first: it finds the app
import importlib.util, io, json, os, shutil, tempfile, zipfile
import config, gallery_packs, routes

ROOT, T = config.ROOT, tempfile.mkdtemp(prefix="ss_looks_")
config.VIDEOS, config.SKILLS, config.CHJSON = (os.path.join(T, n) for n in ("videos", "skills", "channels.json"))
config.CHANNELS.clear(); config.CH.clear()


def post(query, raw=b""):
    """(answer, status) of the route, as app.Handler would call it."""
    h = type("H", (), {"path": "/api/engine_import" + query, "headers": {"Content-Length": str(len(raw))}, "rfile": io.BytesIO(raw)})()
    r = routes.post_engine_import(h)
    return r if isinstance(r, tuple) else (r, 200)


def install_upload(raw, overwrite=False):
    info, status = post("?preview=1", raw)
    assert status == 200 and not info["verified"], (status, info)
    return post("?digest=" + info["digest"] + ("&overwrite=1" if overwrite else ""), raw)


def engine(cid):
    """The installed channel's make.py as a module."""
    spec = importlib.util.spec_from_file_location("make_" + cid, os.path.join(config.VIDEOS, cid, "_engine", "make.py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def read(*p):
    with open(os.path.join(*p), encoding="utf-8") as f: return f.read()


def write(text, *p):
    os.makedirs(os.path.dirname(os.path.join(*p)), exist_ok=True)
    with open(os.path.join(*p), "w", encoding="utf-8") as f: f.write(text)


PRESET = {"lowpoly": "lowpoly", "comic": "comic", "orbit": "science", "routes": "routes", "data": "data"}
NAMES = {"lowpoly": "Mundo low-poly", "comic": "Quadrinhos", "orbit": "Ciência 3D", "routes": "Mapas", "data": "Dados em ação"}
assert set(gallery_packs.LOOKS) == set(PRESET)

# looks made here, so this part does not depend on the real ones
config.ROOT = os.path.join(T, "root"); looks = os.path.join(config.ROOT, "examples", "looks")
for i, p in PRESET.items():
    write("export default ({ P }) => { P.%s = () => ({}); };" % p, looks, i, "style.js")
    write(f"GUIDE OF {i}: {{braces}} stay", looks, i, "GUIDE.md")
    write("## TITLE\nT\n\n## BEATS\n1. One beat.\n", looks, i, "sample", "script_v1.md")
    write(json.dumps({"1": {"preset": p}}), looks, i, "sample", "scenes.json")
    write("x", looks, i, "__pycache__", "junk.pyc")

# the pack: self-contained, only the runtime and the look's own files
out = os.path.join(T, "p.zip"); gallery_packs.build("orbit", out)
with zipfile.ZipFile(out) as z:
    E = "engine/_engine/"
    assert set(z.namelist()) == {"engine.json", "skill/SKILL.md", *(E + n for n in ("make.py", "scene.html", "pack.json", "style.js", "three/three.module.js",
        "three/three.core.js", "three/LICENSE", "sample/script_v1.md", "sample/scenes.json"))}, z.namelist()
    man, starter = json.loads(z.read("engine.json")), json.loads(read(config.EXAMPLE, "engine.json"))
    assert (man["id"], man["name"], man["skill"]) == ("orbit", "Ciência 3D", "vs-orbit-video")
    assert man["commands"] == starter["commands"] and man["needs"] == starter["needs"]
print("PACK_OK")

# a bad look installs nothing, and is never read as an upload or the example
for q in ("?look=nope", "?look=", "?look=starter", "?look=../starter", "?look=LOWPOLY", "?look=lowpoly&look=comic", "?look=nope&example=1"):
    r, code = post(q); assert code == 400 and r["error"], (q, r, code)
assert post("?x=example=1")[1] == 400 and post("", b"not a zip")[1] == 400
os.rename(os.path.join(looks, "data", "style.js"), os.path.join(looks, "data", "gone.js"))
assert post("?look=data")[1] == 500  # incomplete install
os.rename(os.path.join(looks, "data", "gone.js"), os.path.join(looks, "data", "style.js"))
assert not config.CH and not os.path.exists(config.CHJSON) and not os.path.exists(config.VIDEOS)
print("REJECT_OK")

# every look installs next to the others, with its own name, skill and preset
for i, p in PRESET.items():
    r, code = post("?look=" + i); assert code == 200 and r["id"] == i and r["name"] == NAMES[i], (r, code)
    assert config.CH[i]["skill"] == f"vs-{i}-video" and set(config.CH[i]["commands"]) == {"frame", "test", "stills"}
    m = engine(i); assert m.STYLE == p and m.PRESETS == {"globe", "orbit", "objects", "title", p}
    s = read(config.SKILLS, f"vs-{i}-video", "SKILL.md")
    assert s.startswith(f"---\nname: vs-{i}-video\n") and f"GUIDE OF {i}: {{braces}} stay" in s and f'{{"1": {{"preset": "{p}", ...}}' in s
    for part in ("copytree('_engine/sample', '<slug>')", "(gate)", "(gate: the user approves the test)", *(f"make.py {c}" for c in ("voice", "stills", "test", "final", "deliver", "clean")), "## Rules"):
        assert part in s, (i, part)
    assert "add a preset to `_engine/scene.html`" not in s and "`view`" not in s  # the Starter's own options
print("INSTALL_OK")

# again: 409, then overwrite=1 updates the engine and keeps the episodes
write("mine", config.VIDEOS, "comic", "my_ep", "script_v1.md"); write("NEW GUIDE", looks, "comic", "GUIDE.md")
for q in ("", "&overwrite=0", "&overwrite=10"):
    r, code = post("?look=comic" + q); assert code == 409 and r["error"]["exists"] == "Quadrinhos", (q, r, code)
assert post("?look=comic&overwrite=1")[1] == 200 and "NEW GUIDE" in read(config.SKILLS, "vs-comic-video", "SKILL.md")
assert read(config.VIDEOS, "comic", "my_ep", "script_v1.md") == "mine" and len(config.CHANNELS) == 5
print("OVERWRITE_OK")

# uploads and the Starter work as before; the Starter needs no extra file
with open(out, "rb") as f: assert install_upload(f.read(), True)[0]["id"] == "orbit"
r, code = post("?example=1"); assert code == 200 and r["id"] == "starter", (r, code)
e = os.path.join(config.VIDEOS, "starter", "_engine")
assert not os.path.exists(os.path.join(e, "pack.json")) and not os.path.exists(os.path.join(e, "style.js"))
m = engine("starter"); assert m.STYLE == "" and m.PRESETS == {"globe", "orbit", "objects", "title"}
assert post("?example=1")[1] == 409 and post("?example=1&overwrite=1")[1] == 200
html = read(e, "scene.html"); assert "innerHTML" not in html and "has('style')" in html
print("STARTER_OK")

# styles delivered only as a .zip: not offered by the gallery, still importable as a file
for look in ("explained3d", "tooncomedy"): assert post("?look=" + look) == ({"error": "Esse estilo não existe."}, 400)
pack = os.path.join(T, "explained3d.zip")
with zipfile.ZipFile(pack, "w") as z:
    z.writestr("engine.json", json.dumps({"id": "explained3d", "name": "3D Explained", "about": "A", "skill": "vs-explained3d-video", "version": "1.0"}))
    z.writestr("skill/SKILL.md", "one"); z.writestr("engine/_engine/make.py", "")
with open(pack, "rb") as f: assert install_upload(f.read())[0]["id"] == "explained3d"
print("ZIP_ONLY_OK")

# the example video a pack brings: _engine/preview.mp4 for any channel, assets/reference.mp4 only for 3D Explained
chs = routes.channels; eps = chs.episodes
real_scan, real_readable, real_exports = eps.scan, eps.readable, chs.EXPORTS
eps.readable, chs.EXPORTS = (lambda p: True), os.path.join(T, "exports")  # the temp dirs are outside the app's own folders
try:
    def eng(cid, *p): return os.path.join(config.VIDEOS, cid, "_engine", *p)
    def preview(cid): return chs.preview_info(config.CH[cid])
    def points(p, f):  # both URLs are the existing routes, on this file
        q = chs.quote(os.path.realpath(f))
        return set(p) == {"url", "thumb"} and p["url"].startswith(f"/file?p={q}&v=") and p["thumb"].startswith(f"/thumb?p={q}&at=1&t=")

    assert all(preview(i) is None for i in config.CH)  # absent
    write("", eng("comic", "preview.mp4")); assert preview("comic") is None  # empty
    os.remove(eng("comic", "preview.mp4")); os.makedirs(eng("comic", "preview.mp4")); assert preview("comic") is None  # a folder
    os.rmdir(eng("comic", "preview.mp4"))
    write("v", T, "outside.mp4")
    try: os.symlink(os.path.join(T, "outside.mp4"), eng("comic", "preview.mp4"))
    except OSError: print("PREVIEW_SYMLINK_SKIPPED: no right to make links")
    else: assert preview("comic") is None; os.remove(eng("comic", "preview.mp4"))

    for i in ("comic", "explained3d"): write("old", eng(i, "assets", "reference.mp4"))
    assert preview("comic") is None and points(preview("explained3d"), eng("explained3d", "assets", "reference.mp4"))
    eps.readable = lambda p: False; assert preview("explained3d") is None; eps.readable = lambda p: True

    # export, lose the files, import: the example comes back with the pack
    write("new", eng("comic", "preview.mp4"))
    for i, n in (("comic", "preview.mp4"), ("explained3d", os.path.join("assets", "reference.mp4"))):
        z = chs.export_engine(config.CH[i])[0]
        shutil.rmtree(eng(i)); assert preview(i) is None
        with open(z, "rb") as f: r, code = install_upload(f.read(), True)
        assert code == 200 and points(preview(i), eng(i, n)), (i, r, code)
    write("new", eng("explained3d", "preview.mp4")); assert points(preview("explained3d"), eng("explained3d", "preview.mp4"))  # the convention wins

    eps.scan = lambda c: []  # the state only: no scan of episodes or deliveries
    state = {c["id"]: c for c in chs.channels_state()}
    assert state["comic"]["preview"] == preview("comic") and state["comic"]["episodes"] == [] and "preview" not in state["lowpoly"]
finally: eps.scan, eps.readable, chs.EXPORTS = real_scan, real_readable, real_exports
print("PREVIEW_OK")

# the looks in the repo: complete, and each sample draws every beat with presets its engine knows
config.ROOT = ROOT
if os.path.isdir(os.path.join(ROOT, "examples", "looks")):
    for i, p in PRESET.items():
        r, code = post(f"?look={i}&overwrite=1"); assert code == 200, (i, r)
        m = engine(i); sample = os.path.join(config.VIDEOS, i, "_engine", "sample")
        title, desc, beats = m.script(sample); sc = m.scenes(sample)
        assert title and desc, i
        assert set(sc) == {str(n + 1) for n in range(len(beats))}, (i, len(beats), sorted(sc))
        assert {s["preset"] for s in sc.values()} == {p}, (i, sc)
        js = read(config.VIDEOS, i, "_engine", "style.js"); assert "export default" in js and f"P.{p}" in js, i
    print("LOOKS_OK")
else: print("LOOKS_SKIPPED: no examples/looks")

# a pack must not bring settings of the AI program: they would run commands at the first message
import engine_pack
for bad in ("engine/.claude/settings.json", "engine/.Claude/skills/x/SKILL.md", "engine/.mcp.json", "engine/a/.codex/config.toml", "skill/.gemini/settings.json"):
    evil = io.BytesIO(open(out, "rb").read())
    with zipfile.ZipFile(evil, "a") as z: z.writestr(bad, "{}")
    with zipfile.ZipFile(evil) as z:
        try: engine_pack.inspect_pack(z)
        except engine_pack.PackError as e: assert "programa de IA" in str(e), e
        else: raise AssertionError(bad)
print("PACK_SETTINGS_OK")
shutil.rmtree(T, ignore_errors=True)
