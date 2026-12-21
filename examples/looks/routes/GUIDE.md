# Routes look

A printed atlas sheet: textured paper, engraved water lines, a compass rose, and a red itinerary that draws itself stop by stop.
Use it for journeys, migrations, trade, expeditions, or "where is it" stories. Every beat uses the preset `routes`.

```json
{"1": {"preset": "routes", "title": "Portugal", "kicker": "AN IMAGINED JOURNEY", "to": 1, "view": ["all", [1]],
       "map": {"stops": [{"name": "Porto", "at": [-8.621947, 41.151952]}, {"name": "Lisbon", "at": [-9.146812, 38.724669]}]}},
 "2": {"preset": "routes", "to": 2, "view": [[1, 2], "all"]}}
```

## Beat options

- `to`: the stop number (from 1) the red line reaches in this beat. It starts where the last beat stopped. Omit it to hold.
- `view`: camera targets, visited in order during the beat, starting from where the last beat ended. A target is `"all"` (whole outline),
  a list of stop numbers such as `[1, 2]`, or `{"at": [lon, lat], "zoom": 1.4}` (zoom 0.8 to 2.2). Default `["all"]`. Use one or two per beat.
- `title`, `kicker`: a title plate at the top of the map for this beat. Best on beat 1: under 14 characters, and under 28 for the kicker.
- `at`: second when the first stop drops in (default 0.5).
- `map`: the map itself. Put it on the first beat only: later beats inherit the map, the drawn route and the camera. A new `map` starts over.

## Map options

- `stops`: `name`, `at` [longitude, latitude], and optionally `note` (second line; default is the coordinates, `""` hides it),
  `side` (`"left"` or `"right"` for the name card), `bend` (curve of the line arriving here, default 0.15; negative bows the other way).
- `outline`: one closed ring of [longitude, latitude]. Omit it for the built-in mainland Portugal.
- `coast`: omit it for an island; `"none"` for a landlocked region; or `[[lon, lat], [lon, lat]]`, the two ends of the shore, read
  **clockwise** along the outline. The rest of the ring becomes a dashed land border.
- `beyond`: two compass bearings in degrees, the direction the neighbour's shore takes after each end of `coast`. That edge fades out.
- `texts`: map lettering, `{"text", "at", "size", "rotate", "on"}`; `on: "land"` uses dark ink, otherwise it is sea lettering.
- `rose`: [lon, lat] of the compass, or `false`. Omitted on a custom outline, it finds the emptiest area.
- `theme`: `"atlas"` (deep teal, default) or `"antique"` (pale sepia). `colors` overrides any of `sea`, `shallow`, `line`, `land`,
  `band`, `neighbour`, `ink`, `route`, `card`; write them as `#rrggbb`.
- `source`: the credit shown on the map. Always set it with a custom outline.

A small invented island, in the other theme:

```json
{"1": {"preset": "routes", "to": 2, "view": ["all"], "map": {"theme": "antique", "source": "Invented island",
  "outline": [[10, 50], [11.2, 50.4], [12, 49.8], [11.6, 48.9], [10.4, 48.7], [9.7, 49.3]],
  "stops": [{"name": "North Bay", "at": [10.9, 50.1]}, {"name": "Old Port", "at": [10.6, 48.95], "bend": -0.2}]}}}
```

## Data and honesty

- Built-in data: [Natural Earth](https://github.com/nvkelso/natural-earth-vector/tree/master/geojson), public domain. The outline is
  `ne_50m_admin_0_countries.geojson`, mainland Portugal only, simplified to 0.035 degrees and rounded to 3 decimals; the cities are
  `ne_10m_populated_places_simple.geojson`. Cite the URL and layers in the video description.
- Projection: equirectangular, with longitude scaled by the cosine of the outline's middle latitude.
- The red line is an illustrative arc between places. It is not a road, a track or navigation advice: never narrate it as one, and
  never read travel times or distances from it. Get coordinates and outlines from a named source; do not estimate them.

## Limits

- The outline must not cross the 180th meridian. Keep it to a country or a region: shapes distort across a continent or near the poles.
- Use 20 to 300 outline points, one ring (no lakes or extra islands), and 2 to 5 stops. Stops closer than about a seventh of the map's
  height have overlapping name cards in the `"all"` view: give them opposite `side` values or frame them alone.
- Keep one map per episode (two at most): each is a large sheet held in memory.
- Names over about 9 characters shrink to fit. Content stays in x 95-860, y 260-1110, clear of the captions.
- Give a beat with a new leg at least 2.5 s (about 7 words).
