## Look: Comic (`preset: "comic"`)

Each beat is one live comic panel: ink outlines, halftone, an articulated hero, props, balloons and sound words.
Best for a short gag told as setup, turn, punchline. Use `"preset": "comic"` on every beat.

```json
{"1": {"preset": "comic", "setting": "night", "zoom": [1, 1.05],
  "hero": {"x": 300, "keys": [
    {"at": 0, "mood": "stern", "pose": "hips", "look": [0.6, 0]},
    {"at": "50%", "mood": "hungry", "pose": "reach", "look": [1, 0.2]}]},
  "props": [{"kind": "table", "x": 705}, {"kind": "cookie", "x": 705, "y": 886, "shine": true}],
  "balloons": [{"text": "ONE BITE?", "kind": "thought", "at": "60%", "x": 420, "y": 350}],
  "sfx": [{"text": "GRRROWL", "at": "45%", "x": 350, "y": 1030, "size": 104, "anim": "wave"}]}}
```

**Time.** `at` and `until` are seconds into the beat (`1.2`) or a share of it (`"40%"`). Prefer shares: they follow the voice.
**Space.** Pixels on the 1080x1920 frame. Keep the action in x 95-860, y 260-1110. The ground is y 1085.

- `setting`: `day` and `night` (the same room), `burst` (impact rays, for the punchline).
  `colors` overrides `wall`, `stripe`, `dots`, `trim`, `floorA`, `floorB`, `sky`, `frame`.
- `hero` (`false` for none): `x`, `y`, `size` (1 is about 550 px tall), `flip`, `badge`, `colors` {`body`, `belly`, `accent`, `shoes`}, `keys`.
  At size 1 the hero's `x` is kept within 300-655, so the limbs stay in the safe area. Each key: `at`, `mood`, `pose`, `look` [-1..1, -1..1], optional `x` (the hero hops there). Keep keys at least 0.4 s apart.
  - `mood`: `happy`, `proud`, `sneaky`, `stern`, `angry`, `hungry`, `shock`, `sheepish`, `sad`, `sleepy`.
  - `pose`: `rest`, `hips`, `present`, `cheer`, `belly`, `reach`, `shrug`, `think`, `duck`. `present` and `reach` point right; `flip` mirrors the hero.
- `props`: `kind`, `x`, `y` (base), `size`, `rot`, `at`, `enter` (`pop`, `lower`, `drop`: it falls, shakes the panel and kicks up dust), `front` (draw over the hero).
  - `table` (top at 200 px), `box` (`color`, `color2`), `sign` (`text`, `color`), `clock` (`hours` [from, to]; `y` is its centre).
  - `cookie`: `bites` 0-3, `shine`, or `hold` `"L"`/`"R"` to put it in a hand. Only the cookie can be held, one per beat.
  - `cage`: `w`, `h`, `rope`. The hero stands between its back and front bars.
- `balloons`: `text` (`\n` breaks a line), `x`, `y`, `at`, `until`, `kind` (`speech`, `thought`, `shout`), `size`, `color`, `to` [x, y] (default: the hero's head), `tail: false`.
- `sfx`: `text`, `x`, `y`, `at`, `until`, `size`, `rot`, `color`, `color2`, `burst` (`true` or a colour), `anim` (`slam`, `wave`).
- `focus`: `true` or {`at`, `until`}: radial ink lines for a shock. `zoom`: [from, to], 1 to 1.06.

**Direct the gag**
- Give each beat one idea, two or three keys, and a clearly different face. Put the sound word on the spoken word it matches.
- Show one balloon or sound word at a time in the same area. Use 1-3 words: captions already carry the sentence.
- Save `burst`, `drop` and `focus` for the punchline. Keep hero colours and prop positions the same between beats.

**Limits.** One hero per panel; new prop kinds are an engine change. Text is fitted and clamped to the safe box; props are not.
Sound words are drawings only: this engine has no sound effects.
