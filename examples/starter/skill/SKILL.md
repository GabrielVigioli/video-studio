---
name: starter-video
description: Use when the user wants a Short on the Starter channel of Video Studio (a narrated fact with big captions, made with the free Windows voice and ffmpeg), or works on an episode in its folder.
---

# Starter channel

A 20-45 s vertical Short: one surprising fact, told in short beats, with big captions.
The engine is `_engine/make.py` in the channel root (the working folder). It needs only Windows and ffmpeg.

## Steps

Stop at every **gate** and wait for the user's OK in the chat. When they approve, write the gate in
`<slug>/episode.json` as the app's system prompt says.

1. **Topic.** Propose 3 facts in one line each. The user picks one. Make the folder `<slug>/` (lowercase, `_` between words).
2. **Script (gate).** Write `<slug>/script_v1.md`:

   ```
   ## TITLE
   A title under 60 characters

   ## DESCRIPTION
   Two sentences and 3 hashtags.

   ## BEATS
   1. The hook: the surprising claim, in under 10 words.
   2. ... {bee on honeycomb}
   ```

   A `{hint}` at the end of a line is a picture search (2-4 concrete words); it is never spoken or captioned.

   6 to 10 beats, 8-16 words each, about 2.5 words per second in total. Beat 1 is the hook; the last beat is the payoff.
   A change after the user's notes goes into the next version (`script_v2.md`); never overwrite an approved script.
3. **Voice.** `python _engine/make.py voice <slug>`. Write the script in the language of the voice:
   `python _engine/make.py voices` lists them; set `SS_VOICE` to one name (and `SS_RATE`, -10..10, default 1) before the command.
   Windows speech is the free default. For a more natural voice offer Piper once: `python _engine/make.py setup-piper`
   (installs `piper-tts` and one English voice, about 60 MB); it is then used automatically (`SS_TTS=sapi` goes back).
4. **Pictures.** The user may drop pictures or `.mp4` clips in `<slug>/images/`, named by beat (`01.jpg`, `03.mp4`).
   For the rest run `python _engine/make.py images <slug>`: it searches free sources (Openverse, or Pexels with
   `PEXELS_API_KEY`; `SS_CLIPS=1` for clips) using each beat's `{hint}` or its main words, and writes `images/CREDITS.txt`.
   Show the user the picked files (open them or list them with their credits) before the test; replace any they reject
   with a better `{hint}` (delete that `NN.jpg` and run `images` again) or their own file. A beat left without a picture gets a colour card.
5. **Stills.** `python _engine/make.py stills <slug>` writes one frame per beat in `out/stills/`, with the
   blocked parts of the YouTube Shorts screen shaded. Look at them: every caption must sit in the clear area.
6. **Test.** `python _engine/make.py test <slug>` renders `out/test_vN.mp4` at 30 %. Tell the user to open it with
   **Review**. Next to each video the engine writes a sidecar `out/test_vN.json` (that render's timeline, the script used,
   `stills` with shot id and time, and `checks`: colour-card beats, missing credits, too-wide or too-long captions).
   Read `checks` and fix what it lists before showing the test. The app can also run `frame <slug> <t>` (one full-quality
   frame), `test` and `stills` itself (see `commands` in `engine.json`), so the user may ask for a frame or a re-render
   from Review; a caption fix in `out/timeline.json` shows on the next stills/test run. Their notes arrive as one message: fix the script or the pictures, then run voice (if the words
   changed) and test again.
7. **Final (gate: the user approves the test).** `python _engine/make.py final <slug>`.
8. **Deliver.** `python _engine/make.py deliver <slug>` copies the final to `<slug>/entrega/` with `ENTREGA.txt`
   (title and description for YouTube, with the picture credits when `images` was used; keep them in the description).
9. **Clean.** List what `python _engine/make.py clean <slug>` removes (tests, stills, older finals), ask, then run it.

## Rules

- One fact per video, and it must be true: name the source in the description when it is not common knowledge.
- No music or sound effects in this engine. Say so if the user asks; adding them is an engine change.
- Do not edit `_engine/make.py` unless the user asks for an engine change.
