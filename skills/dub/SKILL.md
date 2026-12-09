---
name: dub
description: Use when the user wants a finished video (a Short or 16:9) in another language by swapping only the narration and the text drawn over the picture, with no new render. Triggers include "dub this video", "translate the video", "Spanish version", "Portuguese version", "just swap the audio and captions".
---

# Dub a finished video (voice + overlay text only)

The picture stays as it is. Only two things are new: the narration, and the text drawn on top of the picture
(captions and labels). The final mp4 is a poor source: it already has the old voice mixed in and the old text
burned in. Find three things first:

| Need | Best source | Fallback |
|---|---|---|
| Clean picture (no overlay text) | the project's frames or render from before the text pass | none: ask the user whether to keep the old text or cover it |
| Audio without the old voice | the project's music and SFX stems | `dub.py sep final.mp4` (demucs splits the voice from the rest) |
| Old voice, for timing and level | the voice stem | `W/voice_src.wav` from `sep` |

Text that is part of the picture (signs, props, UI in a recording) stays in the original language. Tell the user
this up front. If the project has its own compositing step (code that draws the captions onto frames), point its
text source at the new captions and use the project's own style instead of `burn`.

## Voice: ElevenLabs recommended

Use [ElevenLabs](https://try.elevenlabs.io/drqogdbbj582) for the voice you publish: natural voices and voice clones
in about 30 languages, roughly 1 credit per character. (Referral link: the skill's author may get a reward if you
sign up through it.) Microsoft Edge's free online voices (`edge-tts`) are the default engine and are fine for
drafts and tests.

- Put the key in the environment as `ELEVENLABS_API_KEY`. Never print it or write it into a file.
- The voice ID is on the ElevenLabs Voices page (your own clone keeps your voice in every language).
- Paid calls are opt-in: run the free Edge draft until the translation is approved, then tell the user the
  character count of all `dub` lines before generating with ElevenLabs.

## Setup

- `ffmpeg` and `ffprobe` on PATH.
- `pip install numpy pillow faster-whisper edge-tts` (whisper runs locally on CPU).
- Only for `sep`: `pip install demucs soundfile torch`, in the same python or in another one named by
  `DUB_DEMUCS_PY`.

Install the skill by copying this folder to `~/.claude/skills/dub/`. `Montserrat-Black.ttf` (SIL OFL, see
`OFL.txt`) is the default caption font.

## Steps

Tool: `python dub.py -w <W> <step>` (this folder). Run `-h` on any step to see every flag. Put W next to the
episode outputs, for example `out/dub_es/`.

1. `sep FINAL.mp4`: only when there are no stems. About 1 min per minute of video on CPU.
2. `segments VOICE.wav --lang es` writes `script.json`, one line per source sentence with its time slot.
   For ElevenLabs add `--engine elevenlabs --voice <VOICE_ID>` (model `--model eleven_multilingual_v2` by default).
   For Edge, `--voice` is optional (one male voice per common language; list them with
   `python -m edge_tts --list-voices`). The last slot ends where the original voice ends. If the video ends before
   that, shorten the last slot to video end minus 0.2 s.
3. Fill `"dub"` for every line. Translate idiomatically: keep the hook at 16 words or fewer, keep the
   punchline's rhythm, use the target language's number format and units, and plain everyday words. Most
   languages run 15-25 % longer than English: cut words rather than speed the voice up.
4. Show the user a source | dub table. **Stop until they approve it.**
5. `voice --ref ORIGINAL_VOICE` makes one take per line and fits it into its slot with atempo 0.92-1.10.
   `--ref` is the original voice on the same scale as the music/SFX stems (the voice stem, never a raw TTS file).
   It matches the new speech level to the original and adds `--boost` (default +1.5 dB), so the background sits a
   little lower than before. On `VOICE_FIT_FAIL`, rewrite the lines marked LONG (too long) or SHORT (leaves dead
   air) and run it again; cached lines are not generated twice.
6. `captions` takes the words from the script and the times from whisper, so whisper typos never reach the screen.
7. `burn --video CLEAN --bg STEMS... --out <name>_<lang>_v1.mp4`. Frames work as a pattern: `dir/%04d.png --fps 30`.
   Extra labels: `--texts labels.json` with `[{text, t0, t1, x, y, size}]`, x, y and size as fractions of the
   frame. On 9:16 the captions are clamped to the YouTube Shorts safe area.
8. `qa OUT.mp4 --ref ORIGINAL_VOICE --music MUSIC_STEM` prints the probe, loudness (target -14 LUFS +-1, true peak
   at or below -1 dBTP), silences of 0.4 s or more, `VOICE_END` (fails if the new voice runs past the video), the
   voice-to-music `GAP` (fails unless it is 0 to +2.5 dB over the original gap) and `W/qa_sheet.png`. It ends with
   `QA_OK` or `QA_FAIL`. Deliver only after `QA_OK`, and look at the sheet: captions in the new language with their
   accents, inside the safe area, no old text left.
9. Deliver the mp4 with the translated title, description and hashtags (keep any music credit line). Say plainly
   that you did not listen to it.

## Common mistakes

| Mistake | Fix |
|---|---|
| New captions burned onto the final mp4 | Use the clean picture, or the old captions stay underneath. |
| New voice over the original mix | Use the stems, or run `sep`: otherwise the old voice is audible. |
| Captions lose accents | `dub.py` keeps every Unicode letter; check the regex in a project's own text code. |
| Voice cut off at the end | The last slot must end by the video end; read `VOICE_END` in `qa`. |
| Voice too low under the music | `voice --ref` with the voice stem on the stems' scale; keep `--boost` near 1.5 dB (3 dB read too loud). |
| Speeding a long line past 1.10 | Shorten the text instead. |
| Paid voice spent on an unapproved translation | Edge draft first, ElevenLabs once the table is approved. |
| Overwriting outputs | A separate W and a `_<lang>_vN` name; `burn` runs ffmpeg with `-n`. |
| Private text sent online | Edge and ElevenLabs both receive every line's text. For private text, ask first. |
