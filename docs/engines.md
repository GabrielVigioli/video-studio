# Bring your own engine

[Back to the README](../README.md)

The app does not render anything itself. It runs Claude Code with the channel's skill, and the skill says how videos are made: which scripts to run, where the outputs go, which checks to pass.
A good channel skill names:

- the folder layout of an episode, so the app finds the script, voice, tests and finals;
- the commands for a test render and a final render;
- the quality rules (length, framing, captions, loudness) and the points where Claude must stop for approval.

The skill that **New channel** writes is a starting point. Edit it as your pipeline grows.
[`examples/starter/`](../examples/starter/) is a complete small engine to copy from: one Python script, one three.js scene page, one skill.

## The Review timeline

The Review editor shows the waveforms and runs the ffmpeg checks by itself. For scenes, beats, words, stills and sound effects, have your engine write one JSON file next to each video it renders: `out/test_v2.mp4` gets `out/test_v2.json` (times in seconds). A video without its own file uses `out/timeline.json`.

```json
{
  "duration": 21.4,
  "script": "script_v1.md",
  "beats":  [{ "n": 1, "t0": 0.0, "t1": 3.2, "text": "Octopuses have three hearts." }],
  "words":  [{ "w": "Octopuses", "t0": 0.0, "t1": 0.6, "beat": 1 }],
  "shots":  [{ "id": "b01", "set": "colour card", "beat": 1, "t0": 0.0, "t1": 3.2 }],
  "stills": [{ "file": "stills/b01.png", "shot": "b01", "t": 1.6 }],
  "checks": [{ "t": 3.2, "t1": 4.0, "kind": "caption-wide", "text": "Caption wider than the safe zone" }],
  "sfx":    [{ "t": 1.5, "file": "whoosh.wav", "gain_db": -6 }],
  "beds":   [{ "file": "music.wav", "t0": 0.0, "t1": 21.4, "gain_db": -18 }]
}
```

Only `duration` is required; leave out the lanes you do not have.

- `stills` (paths under `out/`) puts each still on its shot: click it to open it, and its rating goes to that shot.
- `checks` are your engine's own warnings, shown on the **Checks** lane next to the ffmpeg ones.
- Notes sent to Claude name the shot, beat and words under them. A note keeps the beat and word it was made on, so it lands on the same words in a re-timed version.
- When the video's length differs from `duration` by more than 0.5 s, the editor warns that the timeline is out of date.

To fix a caption, double-click its word on the **Speech** lane and type the right one. The app changes the word in the video's JSON file (and in `out/timeline.json`) and adds a note for Claude, so an engine that draws captions from that file (like the example) picks the fix up on the next render.

Each note sent to Claude carries its id, and the message ends with the command that marks notes fixed after a new render:

```
python studio/editor.py fixed <notes folder> test_v3.mp4 #n123 #n124
```

The editor then shows **Fixed in test_v3.mp4 · Compare** on those notes.

## Engine packs

An engine pack installs a ready-made channel: its skill and its engine files. In the **New channel** dialog, click **Import a ready channel…** and pick the pack (`.zip` or `.ssengine`). **Start from an example channel** installs the pack in `examples/starter/`.
The app copies `skill/` to `~/.claude/skills/<skill>/` and `engine/` to `videos/<id>/`, adds the channel, and lists what the engine needs that this PC lacks.
Importing a newer version of an installed engine asks first and replaces its files; the episodes stay.

A pack is a zip with this layout (everything may also sit inside one top folder):

```
engine.json
skill/SKILL.md        and the rest of the skill folder
engine/               the channel root: engine scripts, templates, assets
README.md             optional: setup, licenses, credits
```

```json
{
  "id": "quick_tales",
  "name": "Quick Tales",
  "about": "Fast stories in 2D",
  "skill": "quicktales-video",
  "version": "1.0",
  "needs": { "programs": ["blender", "ffmpeg"], "env": ["ELEVENLABS_API_KEY"] },
  "commands": {
    "frame": "python _engine/make.py frame {ep} {t}",
    "test":  "python _engine/make.py test {ep}"
  }
}
```

`commands` is optional. With it, the editor runs the engine itself, in the channel folder, without Claude: `{ep}` is the episode folder (relative to the channel folder) and `{t}` the time in seconds.
`frame` renders one instant and prints the png's path as its last line (the **Render frame** button; the engine picks the quality). `test` and `stills` re-render after a caption fix (**Redo the test now**). `final` is also accepted. One command runs at a time per channel, for at most 3 hours; the log goes to `logs/editor/`.
A command starts with `python` (the app runs it with its own Python) or with a program inside the channel folder; anything else is refused. No shell: pipes and `&&` do not work.
A channel made in the app has no pack: Claude writes `engine.json` with its `commands` in the channel folder, and the app reads that file each time, so edits count at once.

`id` uses `a-z`, `0-9` and `_`; `skill` uses `a-z`, `0-9` and `-`. Episodes follow the generic layout: `<episode>/script_v*.md`, `out/test_v*.mp4`, `out/final_v*.mp4`, `entrega/*.mp4`.
To share one of your channels, click **Export channel** in the **…** menu on its page. The app writes `exports/<id>_<version>.zip` with `engine.json`, the skill and the channel folder, leaving out the episodes, the reference videos in `_style/refs/`, and files that look like secrets (`.env`, `*.key`, `*.pem`, tokens). Check the zip before you send it.
Pack only files you are allowed to share: many character, music and sound libraries forbid redistributing their raw files.

## Where things live

```
video-studio/
  app.py              starts the server and the window
  studio/             the app's Python code, one topic per file
  ui/                 the interface (plain HTML, CSS and JavaScript, no build step)
  examples/starter/   the example channel as an engine pack folder (three.js + ffmpeg + a free offline voice)
  channels.json       your channels (created on first use, not in git)
  prefs.json          the UI language and the channel order (not in git)
  keys.json           API keys you enter on the Setup page (not in git)
  videos/<channel>/   each channel's episodes and its _style/ report (not in git)
  deliveries/         links to delivered videos (not in git)
  exports/            engine packs made by Export channel (not in git)
  youtube.json        your Google OAuth client and tokens (not in git)
  logs/               app, install and editor logs, and which conversation belongs to which episode (not in git)
~/.claude/skills/<channel>-video/SKILL.md   how Claude makes that channel's videos
```

An episode is a folder in `videos/<channel>/<episode>/`. The app reads it; it never needs a database.

```
videos/<channel>/<episode>/
  script_v1.md, script_v2.md   the script, one file per version (## TITLE, ## DESCRIPTION)
  episode.json                 your approvals and the YouTube video id once posted
  out/                         vo*.wav, stills/*.png, test_v*.mp4, final_v*.mp4, stems and the mix
  out/<video>.json             optional: what the Review timeline shows for out/<video>.mp4 (see The Review timeline above)
  out/timeline.json            optional: the same, for every video without its own file
  editor/notes.json            your Review notes
  entrega/                     the delivered *.mp4, ENTREGA.txt (title and description) and an optional thumb
```

Steps count as done when their files exist (a script, a voice track, a test mp4, a final mp4) or when you approve them, which is written to the episode's `episode.json`.
