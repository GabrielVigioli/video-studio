# Skills

Claude Code skills used to make the channel's videos. Each folder is one skill.

| Skill | What it does |
|---|---|
| [`shorts-rules`](shorts-rules/SKILL.md) | The rules for a YouTube Short: approval gates, hook and pacing, the Shorts safe zone, cheap test renders, voice order, sound and music licensing, the mix and a QA checklist. |
| [`dub`](dub/SKILL.md) | A finished video in another language without a new render: separates the voice, times each line to the original, makes the new voice (ElevenLabs or free Edge voices), captions it from the script and checks loudness, timing and the safe zone. |

## Install

Copy a skill folder into your Claude Code skills folder:

```
git clone https://github.com/GabrielVigioli/video-studio.git
cp -r video-studio/skills/shorts-rules video-studio/skills/dub ~/.claude/skills/
```

Claude Code picks them up in the next session. The `dub` skill needs `ffmpeg` and
`pip install numpy pillow faster-whisper edge-tts` (setup details in [`dub/SKILL.md`](dub/SKILL.md)).

## Voice

For the published voice we recommend [ElevenLabs](https://try.elevenlabs.io/drqogdbbj582). This is a referral
link: the author may get a reward if you sign up through it. The free Edge voices work for drafts.

## Other skills shown in the video

Not copied here; get them from their authors:

- three.js skills by CloudAI-X: https://github.com/CloudAI-X/threejs-skills
- earshot by Leonxlnx: https://github.com/Leonxlnx/earshot

## License

The skills are MIT, like the rest of this repository. `dub/Montserrat-Black.ttf` is under the SIL Open Font
License 1.1 (`dub/OFL.txt`).
