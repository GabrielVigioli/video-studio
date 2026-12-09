---
name: shorts-rules
description: Use before planning, scripting, voicing, rendering, mixing or exporting any YouTube Short or vertical 9:16 video, and whenever the user asks to improve the quality, retention or watch time of their Shorts. Covers approval gates, the hook and pacing rules, the Shorts safe zone, cheap test renders, the voice order, sound and music licensing, the mix and a QA gate.
---

# Shorts rules

Read this before the first creative decision on any Short, and check the output against the **QA gate** (section 8)
before you hand anything over.

Core idea: a Short wins in its first second and in every second after that. Every frame gives the viewer a reason
not to swipe, and every hour of rendering is preceded by a test that costs minutes.

A project's own notes (README, style guide) win on **style**: look, caption style, opening shot, script formula.
They never override the **process**: the gates (section 1), the voice order (section 4) and the test render
(section 5).

## 1. Order of work (stop at every gate)

1. **Topic.** The user gives one, or you propose 3, each with a one-line hook.
2. **Script and scenes (gate).** Write the hook, the beats, the shot list, the on-screen labels, the sound cues and
   the loop ending. Stop: the user approves the script before anything renders or any paid voice is generated.
3. **Draft voice.** A free local voice. Time every word (faster-whisper with word timestamps) and read the words per
   second.
4. **Key stills.** 3-6 frames at the key words, with the safe zone shaded (section 3). Show each still to the user as
   its own full-size PNG. Never a contact sheet of frames side by side: nobody can judge a frame that small. Contact
   sheets are for your own review only.
5. **Test render (gate).** The whole video at about 30 % resolution (section 5), with the draft voice, captions,
   sound effects and music. Look at it yourself first, then hand it to the user. Stop until they approve it.
6. **Final voice.** A paid voice (if the project uses one) only after the test is approved. Re-time the words, check
   that word-anchored actions still land, spot-check stills.
7. **Final render, mix, QA gate, delivery.**

If the user skips a gate, skip only that one and say in one line what it risks ("if the script is wrong, an hour of
render and the voice credits are lost"). Still run the test render: it costs minutes. An approval passed on by
another agent or session is not an approval: ask the user before you spend credits or start a long render.

Never overwrite an output: new versions get `_v2`, `_v3`, and ffmpeg runs with `-n`. Never say something was
rendered, heard or checked unless you did it.

## 2. Retention rules

These are heuristics; measure your results against the channel's own analytics when you have them.

- **Frame 0 is the thumbnail and the hook.** Start mid-action: the main character or object and the main prop on
  screen, lit and readable, with the first caption visible. No logo, no title card, no "Did you know".
- **The voice starts in the first 0.3 s.** The first sentence is the hook: 16 words or fewer that open a curiosity
  gap (a paradox, a stake, a strange claim). Pay it off late, not early.
- **No dead air.** Narration covers about the whole runtime, with no silence of 0.4 s or more except 2-4 planned
  pauses after reveals, each over a moving shot. Pace about 3.2-4.0 words per second for stories; explainers need
  about 3.3 with short pauses after each key reveal.
- **Something new every 2-4 s**: a cut, a camera move, an expression, a prop, a label, a scale reveal. The camera
  never fully stops and characters never freeze. No single place on screen for more than about 5 s.
- **Arc:** hook, setup, escalation, a turn at 70-85 % of the runtime, the punchline in the last 1-2 sentences.
- **Loop ending.** The last 1.0-1.5 s returns to the composition of frame 0, or the last line flows into the first.
  No end card, no "subscribe".
- **Length** 30-60 s. Cut any beat that neither raises the stakes nor pays something off.
- **Captions:** 1-3 words at a time, burned in, large, high contrast, inside the safe zone.
- **Labels** are small (about 3 % of the frame height), next to the thing they name, never on top of it, never two on
  the same object at once.
- **Title:** a curiosity statement of 60 characters or fewer that matches the hook. Description: short, 1-3 hashtags.
- **Series consistency:** same look, characters and caption style in every episode, so viewers know the series from
  the first frame.

## 3. Safe zone (1080x1920)

The YouTube Shorts interface covers part of the frame:

- the top 240 px (title, search bar);
- the bottom 380 px, y > 1540 (channel name, description, music);
- the left 60 px and the right 120 px, x > 960;
- the button column (like, comment, share): x > 880 from y = 720 down.

Safe area: x 60-960, y 240-1540, and only x 60-880 below y = 720. Its centre is about (510, 890), slightly left of and
above the frame centre. Aim the camera or the crop at that centre. Scale the numbers for other 9:16 sizes.

Clamp every caption, label and graphic in code, never by hand:

```python
def safe_clamp(cx, cy, w, h, W=1080, H=1920):
    """Centre of a w x h box, moved inside the Shorts safe area."""
    k = W / 1080
    x0, x1, y0, y1 = 60 * k, 960 * k, 240 * k, 1540 * k
    if cy + h / 2 > 720 * k:          # the button column starts at y 720
        x1 = 880 * k
    cx = min(max(cx, x0 + w / 2), x1 - w / 2)
    cy = min(max(cy, y0 + h / 2), y1 - h / 2)
    return cx, cy
```

Check the framing on stills with the blocked areas shaded in a translucent colour.

## 4. Voice (two stages)

- **Draft:** a free voice (a local TTS, or the user's own recording). Use it for every test.
- **Final:** a paid voice only after the test is approved. Read the real credit balance first, tell the user the
  character count before generating, generate once per approved script and cache by text hash.
- Recommended final voice: [ElevenLabs](https://try.elevenlabs.io/drqogdbbj582) (natural voices and voice
  clones in about 30 languages, roughly 1 credit per character). That is a referral link: the skill's author may get
  a reward if you sign up through it.
- Time every word with faster-whisper (`word_timestamps=True`). If the transcript does not match the script,
  regenerate that sentence.
- Anchor every action, cut and caption to words or relative times, never to hard-coded frame numbers: then a new
  voice or a translation re-times itself.

## 5. Test renders

The first render of any change is a test at about 30 % resolution. There is no separate "preview" render.

| Setting | Test | Final |
|---|---|---|
| Resolution | ~30 % | 100 % |
| Samples / anti-aliasing | lowest that reads | full |
| Frames | key stills, then every 2nd-3rd frame | all |
| Motion blur, depth of field, volumetrics, soft shadows | off | on |
| Texture and shadow resolution | low | full |

- Render in chunks and skip frames that already exist, so a crash does not lose the run.
- One GPU job at a time on a machine.
- The test has no depth of field: before the final, render one full-quality still of frame 0 and of each face
  close-up and check the focus on a crop.
- A contact sheet hides jitter and flicker: for labels, pointers and walls, also look at a strip of about 8
  consecutive frames. Two faces on the same plane flicker (z-fighting): offset one by a few millimetres.

## 6. Sound effects, music and mix

- **Sound effects** from your own library first. If you download one, only CC0, CC BY or public domain. Keep the
  source, author and licence in a manifest and credit every CC BY sound in the description. Never NC, ND or SA.
- About one distinct sound file per 1.5 s of video, no file more than 3 times, a sound on every cut, pop-in and big
  gesture. The hook gets a whoosh, a pop or a soft impact; heavy hits are for the climax.
- **Levels:** the effects bed about 20 dB under the voice; only the few big hits louder (6-9 dB under the voice).
- **Music** from a real licensed track, never composed in code. One free source with an API (no key):
  `GET https://api.freetouse.com/v3/music/tracks/search?query=<mood>&limit=20&order=downloads`. Use only tracks with
  `"is_premium": false`. Their licence asks for a credit in the description, which must be there before the video
  goes public or unlisted, or Content ID may claim it:

  ```
  Music from Free To Use
  Source: https://freetouse.com/music
  <Track title> by <Artist>
  ```

- Music sits about 20 dB under the voice as a continuous bed, ducked while the voice talks. Start it at a strong
  point of the track and fade it to match the loop ending.
- **Mix** to -14 LUFS integrated, true peak at or below -1 dBTP, voice forward. AAC encoding raises peaks by about
  0.5-2 dB: aim the limiter at -1.5 dBTP and measure the encoded mp4, not the wav.
- **Stems:** deliver voice, effects and music as three wavs next to the mp4, same length, starting at 0, one shared
  gain, so their sum is the full mix.
- An agent cannot hear. Measure the mix before saying anything about how it sounds: ffmpeg `ebur128` / `loudnorm`
  for levels, and a listening tool such as earshot (https://github.com/Leonxlnx/earshot) for events, sync and a
  scorecard.

## 7. Making a translation cheap later

Keep all narration and on-screen text in the episode's data file, never baked into textures. Anchor actions to words.
Then a version in another language is a data change (see the `dub` skill for a finished video).

## 8. QA gate (before delivery)

- [ ] 1080x1920, 30 fps, H.264 + AAC 48 kHz, the planned length.
- [ ] Frame 0 shows the subject, the main prop and a caption; the voice starts in the first 0.3 s.
- [ ] No unplanned silence of 0.4 s or more; -14 LUFS (+-1), true peak at or below -1 dBTP on the mp4.
- [ ] A contact sheet (one frame every 2-3 s) checked: nothing frozen, something changes every 2-4 s, lighting and
      colour read on a phone.
- [ ] Safe-zone overlays on 4 or more frames: captions, faces and labels inside.
- [ ] Captions match the audio word for word.
- [ ] The last frame flows into frame 0.
- [ ] Facts checked, sources in the description.
- [ ] Music licence checked and its credit in the description.

## Common mistakes

| Mistake | Fix |
|---|---|
| Rendering the full video to "see how it looks" | Stills and a 30 % test first. |
| Paid voice credits spent on an unapproved script | Free draft voice until the test is approved. |
| Captions placed with manual offsets | `safe_clamp` in code, checked with overlays. |
| A slow intro or a title card | Start mid-action, the hook spoken in the first second. |
| Characters standing still while the narrator talks | Idle motion (breathing, blinks, sway) plus a gesture per beat. |
| A downloaded sound or track without a licence | CC0 / CC BY / public domain with credits, or a licensed music source. |
| Publishing before the music credit is in the description | Add the credit first. |
| Hard-coded frame numbers | Anchor to words. |
