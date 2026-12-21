# Low-poly World (`lowpoly`)

A faceted floating island at dusk. A log cabin, or your own pieces, flies in and locks together part by part while the
camera arcs around it. Use it for building, making, nature, home, "how it comes together" and cozy stories.

## Options (`scenes.json`, every one optional)

| option | values | default |
|---|---|---|
| `build` | `[from, to]`: how much is built at the start and end of the beat. Stages `site`, `base`, `walls`, `gables`, `roof`, `chimney`, `done`, or numbers 0..1 | `["site", "done"]` |
| `focus` | `island`, `cabin`, `roof`, `chimney`, `door`, a point `[x, y, z]`, or a pair to travel between | `"island"` |
| `yaw`, `pitch` | degrees, one number or `[from, to]`. 0 faces the door | `[-28, 24]`, `[9, 12]` |
| `dist` | camera distance, 8 (detail) to 32 (whole island), one number or `[from, to]` | from `focus` |
| `time` | `sunset`, `day`, `night` | `"sunset"` |
| `palette` | `forest`, `autumn`, `snow` | `"forest"` |
| `roof`, `door` | colours | from `palette` |
| `trees`, `seed` | number of trees (0 to 30), another island and layout | 22, 3 |
| `grow` | trees pop up at the start of the beat | true when `build` starts at `site` |
| `lights` | windows, smoke and fireflies: `true` from the start, `false` never | on when the build reaches `done` |
| `landmark` | `"none"` removes the cabin, for a build made only of `pieces` | cabin |
| `pieces` | list of `{shape, color, pos, size, rot}`, built in list order | none |
| `at` | seconds before the first piece flies in | 0.15 |
| `label`, `labelOn`, `labelAt`, `big` | one label; `labelOn` takes a `focus` name or `[x, y, z]` | |
| `labels` | several: `[{"text", "on", "at", "big"}]` | |
| `bg` | CSS background | from `time` |

`shape`: `box`, `cylinder`, `cone`, `pyramid`, `blob`. `pos` is the centre of the piece, ground at y 0, door side at +z.
The clear ground is about x -1.6..1.6 and z -1.3..1.3; `rot` is in degrees.

## Examples

```json
{"1": {"preset": "lowpoly", "build": ["walls", "roof"], "focus": "roof", "yaw": [-20, 25]},
 "2": {"preset": "lowpoly", "build": "done", "time": "night", "palette": "snow", "focus": ["door", "island"]},
 "3": {"preset": "lowpoly", "landmark": "none", "focus": [0, 1.3, 0], "dist": [17, 15], "label": "Lighthouse", "labelOn": [0, 3.2, 0],
       "pieces": [{"shape": "cylinder", "color": "#fff1dc", "pos": [0, 0.6, 0], "size": [1.3, 1.2, 1.3]},
                  {"shape": "cylinder", "color": "#e2562b", "pos": [0, 1.65, 0], "size": [1.1, 0.9, 1.1]},
                  {"shape": "cylinder", "color": "#ffd15c", "pos": [0, 2.35, 0], "size": [0.8, 0.5, 0.8]},
                  {"shape": "cone", "color": "#1f7a6b", "pos": [0, 2.9, 0], "size": [1.2, 0.6, 1.2]}]}}
```

## Direction

- Carry the build across beats: start each `build` where the last one ended, and give neighbouring beats another `focus`.
- Build small spans. One or two stages per beat read well; the whole cabin needs 5 s or more.
- Finish with `focus` pulling back to `island` as the windows light up.

## Limits

- No characters or animals, and one landmark per island. Larger pieces than the clear ground cut into the trees.
- Keep `yaw` within -50..50: tall trees stand behind the cabin and hide it from the back.
- Smoke comes only from the cabin chimney. Keep `dist` at 32 or less, or the far clouds cross the camera.
