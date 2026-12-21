# Science 3D (`science`)

A lit model of the Sun, the Moon and Earth. It shows the shadow cone from the side, then flies the camera into the shadow,
where the Moon covers the Sun and the corona lights up. Use it for eclipses, transits, shadows and alignments.
(The preset is `science`; `orbit` is a different, simpler preset of the Starter engine.)

## Options (`scenes.json`, every one optional)

| option | values | default |
|---|---|---|
| `view` | `"side"` (diagram with the shadow cone), `"align"` (seen from inside the shadow), or a pair such as `["side", "align"]` to fly between them | `"side"` |
| `moon` | `[from, to]` or one number: offset of the Moon from the Sun-Earth line, in Sun widths. 0 is aligned, beyond -1 or 1 is clear of the Sun | `[-1.9, 0]` |
| `type` | `total`, `annular` (the Moon is too small and leaves a ring), `transit` (a small planet crosses the Sun) | `"total"` |
| `yaw`, `pitch` | degrees of the side view; `yaw` one number or `[from, to]` | `[116, 106]`, 18 |
| `zoom` | `[from, to]`, 0.8 to 1.3 | `[1, 1.04]` |
| `sunColor`, `moonColor` | colours, for another star or planet | yellow, grey |
| `earth` | `false` hides Earth, its orbit line and its horizon | true |
| `label`, `labelOn`, `labelAt`, `big` | one label; `labelOn`: `sun`, `moon`, `earth`, `shadow`, `corona` | |
| `labels` | several: `[{"text", "on", "at", "big"}]` | |
| `scaleNote` | text of the small note, or `false` | `"Illustrative scale"` |
| `seed`, `bg` | star field, CSS background | |

What happens by itself: the corona appears only in `align` with the Sun fully covered; the bright bead flashes when the
last or first sliver of Sun shows; the air on the horizon turns orange during totality; the dark spot on Earth follows the Moon.

## Examples

```json
{"1": {"preset": "science", "view": "align", "type": "annular", "moon": [-1.1, 0], "label": "Ring of fire", "labelOn": "corona", "labelAt": 2.5},
 "2": {"preset": "science", "view": "align", "moon": [0.55, 0.35], "label": "Partial", "labelOn": "corona"},
 "3": {"preset": "science", "view": "align", "type": "transit", "earth": false, "moon": [-0.6, 0.6], "sunColor": "#ff7a3c", "moonColor": "#4d6fa8"}}
```

## Direction

- Explain with `side` first, then fly: `["side", "align"]` needs about 3.5 s, and the Sun is covered at 72% of the beat.
  Time the word that names the corona to that moment.
- For the light coming back, use `"moon": [0, 1.15]` in `align`; the bead flashes in the first third.
- Start a beat with the `yaw` the previous beat ended on, so the cut does not jump.

## Limits and accuracy

- Sizes and distances are not real, and they stretch during the flight. Keep the scale note on, or say so in the description.
- Sun, one body in front, and Earth only: no lunar eclipse, no other planets or orbits.
- In `align`, label only `sun` or `corona`; Earth and the shadow are behind the camera.
- Cite the source in the description. For eclipses: https://science.nasa.gov/eclipses/types/
- When a video invites people to watch one, add that the Sun needs proper eye protection outside totality.
