# Starter engine

The example channel of Video Studio: narrated fact Shorts with big captions.

- Voice: Windows speech (SAPI), free and offline, with exact word times for the captions. More voices: Windows Settings > Time & language > Speech.
  Better voice (optional): `python _engine/make.py setup-piper [voice]` installs Piper (`pip install piper-tts`, works on Python 3.14)
  and downloads a model (default `en_US-lessac-medium`, about 60 MB) into `_engine/voices/`. It is then used automatically.
  `SS_TTS=sapi` forces Windows speech, `SS_TTS=piper` forces Piper. Piper has no word events, so its caption timing is estimated.
  `python _engine/make.py voices` lists both kinds.
- Pictures: your own, in `<episode>/images/01.jpg`, `02.png`, or a clip `03.mp4` (muted, looped or trimmed), by beat; otherwise colour cards.
- Automatic pictures: `python _engine/make.py images my_episode` fills every beat that has none. Add a search hint at the end of a
  beat line, `2. Bees add an enzyme. {bee on honeycomb}`; the hint is never spoken or captioned. Without a hint it searches
  the beat's main words. Look at the pictures it picked and replace any you dislike (drop your own file in `images/`).
- Needs: ffmpeg and ffprobe on PATH, and PowerShell (Windows).

Environment variables, all optional: `SS_VOICE`, `SS_RATE` (-10..10), `SS_TTS` (`sapi` or `piper`),
`PEXELS_API_KEY` (use Pexels instead of Openverse), `SS_CLIPS=1` (with a Pexels key: vertical video clips instead of photos).

Credits and licenses: `images` writes `images/CREDITS.txt` and `deliver` adds it to the description in `ENTREGA.txt` under "Credits:".
Pexels files use the Pexels License. Openverse items keep their own Creative Commons licenses (the search asks for ones that allow
commercial use, but many require attribution, and the match is not guaranteed): read each license before monetising a video.

Install it from the app: **+** in the sidebar, then **Example channel**.
Or zip this folder and use **Import engine…**.

Run by hand from the channel root (`videos/starter/`):

```
python _engine/make.py voice  my_episode
python _engine/make.py images my_episode   # optional
python _engine/make.py stills my_episode
python _engine/make.py test   my_episode
python _engine/make.py final  my_episode
python _engine/make.py deliver my_episode
```

It also writes `out/timeline.json`, which the app's **Review** timeline reads (beats, words, shots and stills).
The captions are drawn from its `words`, so a fix there shows on the next stills/test render.

**Sidecar.** Each `out/test_vN.mp4` / `final_vN.mp4` gets `out/test_vN.json` / `final_vN.json`: that render's timeline
(`duration` from ffprobe, `beats`, `words`, `shots`) plus `"script"` (script file used),
`"stills": [{"file": "stills/01.png", "shot": "b01", "t": 1.09}]` (path relative to `out/`, `t` = seconds in the video) and
`"checks": [{"t": 2.33, "t1": 6.0, "kind": "no-picture", "text": "..."}]` (`t1` optional; empty list when clean).
Checks: `no-picture` (colour card), `no-credit`, `caption-wide`, `caption-long`.

**Frame.** `python _engine/make.py frame my_episode 4.5` renders one full-quality 1080x1920 frame to
`out/stills/frame_4_50.png` and prints that path as its last line (non-zero exit with a message if `t` is out of range
or the voice is missing).

**Commands.** `engine.json` has a `commands` block (`frame`, `test`, `stills`) that the app runs itself from the channel folder,
replacing `{ep}` (episode folder name) and `{t}` (seconds).
Use it as the model for your own engine: copy this folder, change `engine.json`, the skill and `make.py`.
