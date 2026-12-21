"""Gallery looks as engine packs: the Starter's runtime plus one look's own preset, put together when the user picks it.

examples/looks/<id>/ holds only what is the look's own:
  style.js                                  export default ({THREE, P, ...}) => { P.<preset> = (spec, ctx) => ... }, as in the Starter's scene.html
  GUIDE.md                                  how to write scenes for it; goes inside the skill
  sample/script_v1.md, sample/scenes.json   a finished example to copy into a new episode
"""
import config
import json, os, zipfile

# id: (channel name, preset, tile letters, about)
LOOKS = {
    "lowpoly": ("Mundo low-poly", "lowpoly", "LP", "Shorts narrados em cenários 3D low-poly"),
    "comic": ("Quadrinhos", "comic", "HQ", "Shorts narrados em páginas de quadrinhos animadas"),
    "orbit": ("Ciência 3D", "science", "C3", "Shorts de ciência narrados com modelos 3D"),
    "routes": ("Mapas", "routes", "MP", "Shorts narrados com rotas e mapas animados"),
    "data": ("Dados em ação", "data", "DA", "Shorts narrados com números e gráficos animados"),
}
# by name, never the whole folder: no caches, no downloaded Piper voices
RUNTIME = ("make.py", "scene.html", "three/three.module.js", "three/three.core.js", "three/LICENSE")
SAMPLE = ("sample/script_v1.md", "sample/scenes.json")

SKILL = """---
name: {skill}
description: Use when the user wants a Short on the "{name}" channel of Video Studio ({about}), or works on an episode in its folder.
---

# {name}

A 20-45 s vertical Short told in short beats, each beat a moving scene in this channel's own look, with big captions and a free voice.
The engine is `_engine/make.py` in the channel root (the working folder). `_engine/scene.html` runs the scenes and
`_engine/style.js` draws this look: the preset `{preset}`, used by every beat.

`<slug>/scenes.json` holds one scene per beat number: `{{"1": {{"preset": "{preset}", ...}}, "2": {{...}}}}`. The options are in the guide.
A beat without a scene gets a plain title card that is not in this look, so give every beat a scene.

## Guide to this look

{guide}

## The sample

`_engine/sample/` is a finished example (`script_v1.md` and `scenes.json`). Read both before writing your first scenes.
To start an episode from it, copy it into a **new** folder, from the channel root:

`python -c "import shutil; shutil.copytree('_engine/sample', '<slug>')"`

The command stops with an error when `<slug>/` already exists. Then pick another name: never copy over an episode,
and never edit or render inside `_engine/sample/`. The copy follows the same steps and gates below, from step 2 on.

## Steps

Stop at every **gate** and wait for the user's OK in the chat. When they approve, write the gate in
`<slug>/episode.json` as the app's system prompt says.

1. **Topic.** Propose 3 ideas in one line each, chosen for what this look shows well (see the guide). The user picks one.
   Make the folder `<slug>/` (lowercase, `_` between words).
2. **Script and scenes (gate).** Write `<slug>/script_v1.md`:

   ```
   ## TITLE
   A title under 60 characters

   ## DESCRIPTION
   Two sentences and 3 hashtags.

   ## BEATS
   1. The hook: the surprising claim, in under 12 words.
   2. ...
   ```

   6 to 10 beats, 8-16 words each. Beat 1 is the hook; the last beat is the payoff and leads back to the first.
   Then write `<slug>/scenes.json` with the preset `{preset}`. Show the user each beat with its scene in one line. Rules for scenes:
   - Something moves or appears every 2-4 s.
   - Keep words in the picture under 14 characters; the captions already carry the sentence.
   - Neighbouring beats change the composition or the camera, so each cut reads as a new picture.
   A change after the user's notes goes into the next version (`script_v2.md`); never overwrite an approved script.
{common}"""


def skill_md(look, guide):
    """The look's SKILL.md: its guide and first steps, then the Starter skill's own steps from the voice on and its rules."""
    name, preset, _, about = LOOKS[look]
    with open(os.path.join(config.EXAMPLE, "skill", "SKILL.md"), encoding="utf-8") as f: starter = f.read()
    common = starter[starter.index("3. **Voice.**"):]
    common = common.replace("(camera, `view`, `pos`, `size`)", "(the options are in the guide)").replace("add a preset to `_engine/scene.html`", "change `_engine/style.js`")
    return SKILL.format(skill=f"vs-{look}-video", name=name, about=about, preset=preset, guide=guide.strip(), common=common)


def build(look, out):
    """Write the look's engine pack (what channels.import_engine reads) to out. OSError when one of its files is missing."""
    name, preset, mono, about = LOOKS[look]
    src, engine = os.path.join(config.ROOT, "examples", "looks", look), os.path.join(config.EXAMPLE, "engine", "_engine")
    with open(os.path.join(config.EXAMPLE, "engine.json"), encoding="utf-8") as f: man = json.load(f)  # its commands and needs
    man |= {"id": look, "name": name, "about": about, "skill": f"vs-{look}-video", "version": "1.0", "mono": mono}
    with open(os.path.join(src, "GUIDE.md"), encoding="utf-8-sig") as f: guide = f.read()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("engine.json", json.dumps(man, ensure_ascii=False, indent=1))
        z.writestr("skill/SKILL.md", skill_md(look, guide))
        z.writestr("engine/_engine/pack.json", json.dumps({"preset": preset}))
        for base, names in ((engine, RUNTIME), (src, ("style.js", *SAMPLE))):
            for n in names: z.write(os.path.join(base, n), "engine/_engine/" + n)
