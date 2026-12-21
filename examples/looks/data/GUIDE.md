## Look: Data in motion (`preset: "data"`)

An editorial bar chart that builds from beat to beat. Horizontal bars share one linear scale that starts at zero.
Best for comparing 2 to 4 quantities in the same unit. Use `"preset": "data"` on every beat.

```json
{"2": {"preset": "data", "kicker": "Equatorial diameter", "title": "Venus comes close", "unit": "km",
  "items": [{"id": "mars", "name": "Mars", "value": 6792}, {"id": "earth", "name": "Earth", "value": 12756}, {"id": "venus", "name": "Venus", "value": 12104}],
  "shown": ["mars", "earth"], "reveal": [{"id": "venus", "at": 0.05}], "highlight": ["venus"],
  "compare": {"a": "venus", "b": "earth", "mode": "difference", "at": "46%", "text": "narrower\nthan Earth"},
  "source": "NASA Planetary Fact Sheet"}}
```

`at` is seconds into the beat (`1.2`) or a share of it (`"40%"`). Prefer shares: they follow the voice.

- `items`: `id`, `name`, `value` (zero or more), optional `color` (highlighted) and `dim` (not highlighted).
  **Repeat the full list on every beat**, also the items not shown yet: the scale comes from the largest value in it.
- `shown`: ids already on screen when the beat starts. `reveal`: ids that grow in, with `at`. Without `reveal`, items not in `shown` grow in one by one; use `[]` for none.
- `highlight`: ids in dark ink, or a sequence `[{"at": 0, "ids": [...]}, {"at": "60%", "ids": [...]}]`. Default: all.
- `order`: `{"at": 0.1}` ranks the bars from largest to smallest; `ids` sets another order. Use it after the last reveal.
- `compare`: hatches the gap between the bars `a` and `b` to scale and shows a number computed from the data.
  `mode`: `percent` (a as a share of b) or `difference`. `text`: one or two short lines. Both bars must be on screen.
- `title` (up to 2 lines with `\n`), `kicker` (what is measured), `unit`, `decimals` (default 0), `source` (short name on screen).
- `ticks`: axis step (automatic by default). `max`: a longer axis; it never cuts a bar.
- `colors`: `paper`, `paper2`, `ink`, `dim`, `light`.

**Build the story**
- Make one point per beat: reveal a bar, then compare it. Finish with `order`, or with the most surprising gap.
- Start each beat with the rows in the order the last one ended, so the cut is invisible.
- Put exact numbers on the chart and round them in the voice ("about half"). Check every spoken claim against the values.
- Use verified figures with the same definition, unit and date. Put the source URL in `## DESCRIPTION`.

**Limits.** No negative values, log scale, cut axis or mixed units. Four rows at most stay readable on a phone.
Keep names under 12 characters and titles under 20 per line; longer text shrinks to fit.
