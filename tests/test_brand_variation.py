"""A brand video's variation and the brand's library, on temp folders: no AI, no network, no real channel.
Run: python tests/test_brand_variation.py"""
import _path  # noqa: F401  first: it finds the app
import json, os, shutil, tempfile

import brands, project

T = tempfile.mkdtemp(prefix="ss_variation_")
C = {"id": "padaria", "name": "Padaria", "kind": "brand", "cwd": os.path.join(T, "padaria")}
KIT, D = os.path.join(C["cwd"], "_marca"), os.path.join(C["cwd"], "pao")


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f: f.write(data if isinstance(data, bytes) else data.encode() if isinstance(data, str) else json.dumps(data).encode())


def read(path):
    with open(path, "rb") as f: return f.read()


def tree(top): return {os.path.relpath(os.path.join(d, f), top).replace("\\", "/"): read(os.path.join(d, f)) for d, _, fs in os.walk(top) for f in fs}


try:
    put(os.path.join(KIT, "media", "ana.png"), b"ana from the brand")
    put(os.path.join(KIT, "media", "forno.png"), b"forno")
    put(os.path.join(KIT, "media", "som.mp3"), b"som")
    put(os.path.join(KIT, "brand.json"), {"name": "Padaria"})
    # the original: its own ana.png (another picture), a hand edit, and the states a copy must not take
    put(os.path.join(D, "media", "ana.png"), b"ana from the video")
    put(os.path.join(D, "media", "musica.mp3"), b"musica")
    put(os.path.join(D, "media", "words.json"), [{"w": "oi", "t0": 0, "t1": 1}])
    put(os.path.join(D, "media", "voz.json"), {"log": 1})
    put(os.path.join(D, "scenes", "abre.html"), "<p>abre</p>")
    put(os.path.join(D, "out", "video_v1.mp4"), b"mp4")
    put(os.path.join(D, "editor", "notes.json"), [])
    put(os.path.join(D, "post.txt"), "o post do original")
    put(os.path.join(T, "secret.png"), b"secret")
    put(os.path.join(D, "brief.json"), {"topic": "Pão em dobro", "kind": "promo", "format": "feed", "length": 30, "media": ["media/ana.png", "media/gone.png"], "created": "2020-01-01 00:00"})
    put(os.path.join(D, "project.json"), {"version": 1, "format": "feed", "brand": {"name": "Padaria", "colors": ["#112233"]}, "captions": {"src": "media/words.json", "style": "pop"}, "tracks": [
        {"id": "base", "kind": "visual", "clips": [{"id": "s", "type": "scene", "src": "scenes/abre.html", "at": 0, "dur": 2}, {"id": "i", "type": "image", "src": "media/ana.png", "at": 2, "dur": 3},
                                                 {"id": "x", "type": "image", "src": "../../secret.png", "at": 5, "dur": 1}]},
        {"id": "texto", "kind": "overlay", "clips": [{"id": "t", "type": "text", "text": "Pão", "at": 0, "dur": 2}, {"id": "p", "type": "block", "block": "price", "was": "R$ 9", "now": "R$ 5", "at": 2, "dur": 2}]},
        {"id": "audio", "kind": "audio", "clips": [{"id": "m", "type": "audio", "src": "media/musica.mp3", "credit": "Fulano, CC BY", "at": 0, "dur": 5}]}]})
    project.edit(D, {"t": {"text": "Pão quente", "color": "#ABCDEF"}})

    # ---------- the library
    assert brands.tag_media(C, "media/ana.png", "personagem") is None and brands.tag_media(C, "media/forno.png", "cenario") is None
    assert {m["name"]: m.get("tag") for m in brands.media(C)} == {"ana.png": "personagem", "forno.png": "cenario", "som.mp3": None}
    for rel, tag, status in (("media/ana.png", "vilao", 400), ("media/som.mp3", "cenario", 404), ("media/no.png", "cenario", 404), ("brand.json", "cenario", 404), ("../pao/media/ana.png", "cenario", 404), (None, "cenario", 404)):
        assert brands.tag_media(C, rel, tag)[1] == status, rel
    assert brands.tag_media(C, "media/forno.png", "") is None and brands.tags(C) == {"ana.png": "personagem"}

    # ---------- the variation
    before = tree(C["cwd"])
    slug, err = brands.video_variation(C, "pao", "Bolo de cenoura", {"t": {"text": "Bolo"}, "p": {"now": "R$ 39"}}, ["media/ana.png", "../pao/media/musica.mp3", "brand.json"])
    assert err is None and slug == "bolo_de_cenoura"
    N = os.path.join(C["cwd"], slug); new = tree(N)
    assert set(new) == {"brief.json", "project.json", "post.txt", "media/ana.png", "media/ana_2.png", "media/musica.mp3", "media/words.json", "scenes/abre.html"}, sorted(new)
    assert new["media/ana.png"] == b"ana from the video" and new["media/ana_2.png"] == b"ana from the brand"
    assert new["post.txt"].decode() == "Música: Fulano, CC BY"  # the author, never the original's post
    p, _ = project.load(N); clips = project.clips(p)
    assert clips["t"]["text"] == "Bolo" and clips["t"]["color"] == "#ABCDEF", "the hand edit is part of the copy"
    assert clips["p"]["now"] == "R$ 39" and clips["p"]["was"] == "R$ 9" and p["brand"]["colors"] == ["#112233"] and p["format"] == "feed"
    assert p["captions"]["words"][0]["w"] == "oi" and not project.history(N)["steps"]
    b = json.loads(new["brief.json"])
    assert b["topic"] == "Bolo de cenoura" and b["length"] == 30 and b["media"] == ["media/ana.png", "media/ana_2.png"] and b["created"] != "2020-01-01 00:00"
    now = tree(C["cwd"])
    assert {k: v for k, v in now.items() if not k.startswith(slug + "/")} == before, "the original and the brand stay as they were"

    # independent: a change in place in one does not reach the other
    with open(os.path.join(N, "media", "ana.png"), "wb") as f: f.write(b"changed")
    with open(os.path.join(N, "media", "ana_2.png"), "wb") as f: f.write(b"changed")
    project.edit(N, {"t": {"text": "Outro"}})
    assert read(os.path.join(D, "media", "ana.png")) == b"ana from the video" and read(os.path.join(KIT, "media", "ana.png")) == b"ana from the brand"
    assert project.clips(project.load(D)[0])["t"]["text"] == "Pão quente"

    # the same topic again, or a folder with that name: always a new folder
    os.mkdir(os.path.join(C["cwd"], "bolo_de_cenoura_2"))
    assert brands.video_variation(C, "pao", "Bolo de cenoura")[0] == "bolo_de_cenoura_3" and read(os.path.join(N, "media", "ana.png")) == b"changed"
    assert not os.listdir(os.path.join(C["cwd"], "bolo_de_cenoura_2"))

    # refused, and nothing is left behind
    dirs = sorted(os.listdir(C["cwd"]))
    for args, status in ((("nope", "Bolo"), 404), (("../padaria", "Bolo"), 404), (("pao", " a "), 400), (("pao", None), 400), (("pao", "Bolo", {"gone": {"text": "x"}}), 409), (("pao", "Bolo", {"i": {"src": "media/x.png"}}), 409),
                         (("pao", "Bolo", {"t": {"src": "x"}}), 400), (("pao", "Bolo", {"t": {"now": "x"}}), 400), (("pao", "Bolo", {"t": "x"}), 400), (("pao", "Bolo", ["x"]), 400)):
        assert brands.video_variation(C, *args)[1][1] == status, args
    copy2 = shutil.copy2
    def full(src, dst):  # the disk fills up at the second file
        if os.path.basename(src) != "ana.png": raise OSError("disk full")
        return copy2(src, dst)
    shutil.copy2 = full
    try: assert brands.video_variation(C, "pao", "Sem disco")[1][1] == 500
    finally: shutil.copy2 = copy2
    put(os.path.join(C["cwd"], "vazio", "brief.json"), {"topic": "vazio"}); project.new(os.path.join(C["cwd"], "vazio"))
    assert brands.video_variation(C, "vazio", "Bolo")[1][1] == 409
    assert sorted(os.listdir(C["cwd"])) == sorted([*dirs, "vazio"])

    # ---------- the library in an existing video: once each, never over the video's own file
    assert brands.take_media(C, D, ["media/ana.png", "media/ana.png", "../secret.png"]) == ["media/ana_2.png"]
    assert brands.take_media(C, D, ["media/ana.png"]) == ["media/ana_2.png"] and read(os.path.join(D, "media", "ana.png")) == b"ana from the video"
    assert brands.take_media(C, D, "media/ana.png") == []
    print("ok: variation and library")
finally:
    shutil.rmtree(T, ignore_errors=True)
