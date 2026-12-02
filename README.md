<div align="center">

<img src="ui/icon.png" width="96" alt="Video Studio icon">

# Video Studio

**A desktop studio for making YouTube videos, vertical Shorts and horizontal long-form, with Claude Code.**
One channel per series, one conversation per episode, and you approve every step.

<img src="docs/screenshots/overview.png" alt="An episode in Video Studio: the final video, its YouTube title and description, the five steps and the Claude chat" width="100%">

</div>

---

Video Studio is a small Windows app that sits on top of [Claude Code](https://claude.com/claude-code).
You talk to Claude in a chat panel. Claude writes the script, makes the voice, renders the test and the final video with your own pipeline.
The app shows where each episode is, puts every file on screen, and stops at the points where your OK is needed.

It is the **skeleton**: the app, its UI and the flow that turns references into a new channel.
It ships with **no video engine**. Your channels bring their own (Blender, Remotion, ffmpeg, anything Claude Code can run), described in a Claude Code skill.

> The interface speaks **English, Português and Español**: it starts in the language of your Windows, you change it at the bottom of the sidebar, and Claude answers in it too. The screenshots show the English UI on the built-in example channel; the chat text is a sample.

## Highlights

- **Channels, not projects.** Each series is a channel with its own skill, folder and episode list. Drag channels in the sidebar to put them in your order.
- **Make a channel from references.** Paste YouTube links, local mp4s or a prompt. Claude studies the style, writes a style report for you to approve, then writes the channel's skill.
- **One Claude session per episode.** Headless `claude -p` runs in the background. You can close the tab and come back; the conversation is kept.
- **Five clear steps.** Idea, Script, Voice, Test, Final. The script and the final test wait for your approval. Nothing renders before the script is OK.
- **Every file in view.** Scripts, voice takes, music, SFX, stills, tests and finals appear as nodes as soon as they land on disk.
- **Review on the frame.** Watch a test, click the picture to pin a note to that frame, and send all notes to Claude in one message.
- **A timeline that reads the episode.** Scenes, beats, words, sound effects, voice, music and your notes on one ruler, plus a mixer.
- **Post to YouTube from the app.** Upload a delivered episode with its title and description, now or scheduled, and see its views and average watch percentage on the episode.
- **An episode queue.** List topics; each one starts when the channel is free and stops at its script for your OK.
- **Share a channel.** **Export engine** packs a channel's skill and engine (no episodes) into a zip anyone can import.
- **Deliveries in one place.** Every final video from every channel in one grid, with the folder one click away.
- **Plan usage at a glance.** The 5-hour and weekly Claude limits sit in the sidebar.
- **Permission requests in the app.** When Claude needs to run something outside its allow list, the request shows in the chat for you to accept or deny.

## A tour

### Episodes

Each channel opens on its episodes: what is in progress, what is delivered, and the next step for each one.
The chat on the right is the channel's Claude. Ask for a new episode there, or press **New episode**.

<img src="docs/screenshots/episodes.png" alt="Channel page with episode cards and the chat" width="100%">

### Overview

Open an episode to see its video, the YouTube title and description, what is happening now, and the five steps.
The step strip at the top marks what is done and what waits for you.

### Advanced

**Advanced** opens the full pipeline: eleven stages and a graph of every file the episode made, grouped by kind, with each try and its time.
Click a node to see its log, play it or open its folder.

<img src="docs/screenshots/advanced.png" alt="Advanced view: the stage strip and the graph of an episode's files" width="100%">

### Review

**Review** opens a test or a final in the editor.
Click the video to drop a note on that frame, draw on it, and check the timeline below: scenes, beats, speech, SFX, voice and music.
**Send to Claude** sends the open notes as one message, with the frame and the line of script each note belongs to.

The editor also checks the video for you:

- **Checks** marks black frames, frozen picture, silences and the loudness (YouTube plays Shorts at about -14 LUFS). It also marks a slow hook, fast speech and long shots. Click a mark to turn it into a note.
- **Pace** shows the words per second of each beat. Shots longer than 4 s are drawn in red.
- **Compare** puts another version beside the open one, or under a wipe, synced by the speech. A note follows its words to a newer version, which asks you whether it is fixed there.
- **Player preview** (the phone button) draws the YouTube Shorts buttons and texts over a vertical video, or YouTube's player title and controls over a horizontal one. The safe-zone button shades the matching blocked areas. Each video sets its own shape, so one channel can mix 9:16 and 16:9.
- **Music lane**: click it to turn the music up or down (heard at once, sent as a note) or to write a note about the music at that instant.
- **Retention** shows YouTube's audience retention curve on a posted final.
- **Render frame** asks the engine to render the current instant and opens it as a loose frame, when the engine offers it (see [engine commands](#engine-packs)).

<img src="docs/screenshots/review.png" alt="Review editor: video with notes, the notes list and the multi-lane timeline" width="100%">

### Deliveries

**Deliveries** collects the final videos of all channels. The files stay in the episode folders; the app links to them, so they take no extra space.

<img src="docs/screenshots/deliveries.png" alt="Deliveries grid with the final videos of a channel" width="100%">

### New channel

**+ New channel** takes a name plus references, a prompt, or both.
Claude downloads and studies the references, writes `videos/<channel>/_style/STYLE.md`, and waits for your OK.
After that it writes the channel's skill in `~/.claude/skills/<channel>-video/`, and the channel is ready for episodes.

<img src="docs/screenshots/new-channel.png" alt="The new channel dialog with name, references and prompt" width="100%">

## Install

Windows 10 or 11, 64-bit.

1. Download **[VideoStudioSetup.exe](https://github.com/GabrielVigioli/shorts-studio/releases/latest/download/VideoStudioSetup.exe)**.
2. Double-click it. Pick English, Português or Español, then click **Next** through the steps.
3. The setup copies the app to `%USERPROFILE%\ShortsStudio` and installs what it needs, skipping what your PC already has:

   | What | Why |
   |---|---|
   | Python 3.13 + pywebview | runs the app and its window |
   | ffmpeg | thumbnails, waveforms, timeline |
   | yt-dlp | studies YouTube references for a new channel |
   | Claude Code | does the work |

4. **Connect your Claude plan.** Video Studio runs on your own Claude Pro or Max plan, with no API key. Click **Connect to Claude**, sign in on claude.ai in the browser, click **Authorize**, then **Check**. The page shows **Connected** with your account. Already logged in to Claude Code? The page says so and you click **Next**.
5. On the last page, tick **Open Video Studio**.

The app opens from the desktop or Start menu shortcut, in the language you picked for the setup. The first time, it offers the example channel: it makes a simple Short in a few minutes, with no 3D, so you see the whole path before you create your own channel.
Windows may warn that the file is from an unknown publisher: click **More info**, then **Run anyway**.
If a part fails to install, the setup says which one; run it again, or read `logs\install.log` in the app folder.
To remove the app, use **Settings > Apps**; your channels and videos stay in the folder.

<details>
<summary>Install by hand instead</summary>

Install Python 3.12+ ([python.org](https://www.python.org/downloads/), tick **Add python.exe to PATH**), [Claude Code](https://claude.com/claude-code) (run `claude` once and log in), `winget install Gyan.FFmpeg` and `winget install yt-dlp.yt-dlp`. Then:

```powershell
git clone https://github.com/GabrielVigioli/shorts-studio.git
cd shorts-studio
start.cmd
```

`start.cmd` installs `pywebview` on the first run and opens the app window.
To use your browser instead: `python app.py --browser`. The server listens on `127.0.0.1:8765`; set `SS_PORT` to change it.

</details>

## How to use it

0. **Try the example first (optional).** Click **+** in the sidebar, then **Example channel**. It installs *Starter*: narrated fact Shorts with the free Windows voice, captions and ffmpeg, no API key. Ask its chat for a video about any fact and follow the steps below. Its files are in [`examples/starter/`](examples/starter/), a model for your own engines.
1. **Create a channel.** Click **+** in the sidebar. Give it a name and paste references (YouTube links, a channel URL, or paths to mp4s), a prompt describing the style, or both. Press **Create channel**.
2. **Approve the style.** Claude studies the references and writes a style report. Read it in the chat, ask for changes, and say OK. Claude then writes the channel's skill.
3. **Start an episode.** Press **New episode** or type in the chat, for example *"let's make a new video about the Lighthouse of Alexandria"*. Claude proposes ideas, you pick one.
4. **Approve the script.** The **Script** page shows the script. Edit it in place or ask for changes. Nothing renders before your OK.
5. **Check the test.** Claude makes the voice, stills and a low-resolution test. Open it with **Review**, leave notes on the frames, and press **Send to Claude**.
6. **Approve the final.** When the test is right, say so. Claude renders the final, writes the YouTube title and description, and the episode moves to **Deliveries**.
7. **Close it out.** Watch the final and click **Approve final**. The video's folder opens. Claude lists the test files it wants to delete and asks first, then proposes its lessons for the channel's skill, one piece at a time, for your OK.

8. **Post it.** On the Overview, **Post to YouTube** uploads the delivered video (see [YouTube](#youtube)). Or post it yourself and paste the link with **Already posted**: the episode moves to **Posted** and shows its numbers.

To line up several episodes, open **Episode queue** on the channel page and write one topic per line. When the channel has nothing running, the next topic starts a new episode on its own and stops at the script, so you come back to scripts waiting for approval.

Tip: the chat accepts everything Claude Code does. Ask for a still, a different voice, a shorter hook, or "show me the test again".

## YouTube

Posting uses your own Google app, so no one else's quota or keys are involved. Set it up once:

1. Open [console.cloud.google.com](https://console.cloud.google.com/) and create a project.
2. In **APIs & Services**, enable **YouTube Data API v3** and **YouTube Analytics API**.
3. On the **OAuth consent screen**, pick **External** and add your Google account as a test user.
4. In **Credentials**, create an **OAuth client ID** of type **Desktop app** and download its JSON.
5. In the app, open a delivered episode, click **Set up YouTube** (also on the channel page), paste the JSON and click **Connect**. Sign in with the channel's account in the browser tab that opens and allow access.

The client and its tokens are saved in `youtube.json` next to `app.py`, on your PC only, and kept out of git. **Forget account** in the same dialog deletes them.
A post can be private, unlisted or public, or scheduled: a scheduled video stays private until its time. Vertical videos up to 3 minutes become Shorts.
Views and likes refresh every 10 minutes at most; the average watch percentage comes from YouTube Analytics, which lags about two days.
While your Google app is in testing mode, Google may ask you to sign in again after a week; publishing the consent screen avoids that.

## Where things live

```
shorts-studio/
  app.py              the server, the channel list and the Claude sessions
  youtube.py          posting and numbers (YouTube Data and Analytics APIs, standard library only)
  editor.py           the review editor's backend: timeline lanes, waveforms, notes
  ui/                 the interface (plain HTML, CSS and JavaScript, no build step)
  examples/starter/   the example channel as an engine pack folder (ffmpeg + the Windows voice)
  channels.json       your channels (created on first use, not in git)
  prefs.json          the UI language and the channel order (not in git)
  videos/<channel>/   each channel's episodes and its _style/ report (not in git)
  deliveries/         links to delivered videos (not in git)
  exports/            engine packs made by Export engine (not in git)
  youtube.json        your Google OAuth client and tokens (not in git)
~/.claude/skills/<channel>-video/SKILL.md   how Claude makes that channel's videos
```

An episode is a folder in `videos/<channel>/<episode>/`. The app reads it; it never needs a database.

```
videos/<channel>/<episode>/
  script_v1.md, script_v2.md   the script, one file per version (## TITLE, ## DESCRIPTION)
  episode.json                 your approvals and the YouTube video id once posted
  out/                         vo*.wav, stills/*.png, test_v*.mp4, final_v*.mp4, stems and the mix
  out/<video>.json             optional: what the Review timeline shows for out/<video>.mp4 (see below)
  out/timeline.json            optional: the same, for every video without its own file
  entrega/                     the delivered *.mp4 and ENTREGA.txt (title and description)
```

Steps count as done when their files exist (a script, a voice track, a test mp4, a final mp4) or when you approve them, which is written to the episode's `episode.json`.

## Bring your own engine

The app does not render anything itself. It runs Claude Code with the channel's skill, and the skill says how videos are made: which scripts to run, where the outputs go, which checks to pass.
A good channel skill names:

- the folder layout of an episode, so the app finds the script, voice, tests and finals;
- the commands for a test render and a final render;
- the quality rules (length, framing, captions, loudness) and the points where Claude must stop for approval.

The skill that **+ New channel** writes is a starting point. Edit it as your pipeline grows.
[`examples/starter/`](examples/starter/) is a complete small engine to copy from: one Python script, one skill.

### The Review timeline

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
python editor.py fixed <notes folder> test_v3.mp4 #n123 #n124
```

The editor then shows **Fixed in test_v3.mp4 · Compare** on those notes.

### Engine packs

An engine pack installs a ready-made channel: its skill and its engine files. In the **+** dialog, click **Import engine…** and pick the pack (`.zip` or `.ssengine`). **Example channel** installs the pack in `examples/starter/`.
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
A channel made in the app (**Create my channel**) has no pack: Claude writes `engine.json` with its `commands` in the channel folder, and the app reads that file each time, so edits count at once.

`id` uses `a-z`, `0-9` and `_`; `skill` uses `a-z`, `0-9` and `-`. Episodes follow the generic layout: `<episode>/script_v*.md`, `out/test_v*.mp4`, `out/final_v*.mp4`, `entrega/*.mp4`.
To share one of your channels, click **Export engine** on its page. The app writes `exports/<id>_<version>.zip` with `engine.json`, the skill and the channel folder, leaving out the episodes, the reference videos in `_style/refs/`, and files that look like secrets (`.env`, `*.key`, `*.pem`, tokens). Check the zip before you send it.
Pack only files you are allowed to share: many character, music and sound libraries forbid redistributing their raw files.

## Development

- `python check.py`, `python test_engine.py` and `python test_editor.py` run the tests. They work on temp folders, never on your channels.
- `app.py` reads top to bottom: channels, episodes and their files, Claude sessions, HTTP. The comment above `CHANNELS` describes a channel and the episode folder layout.
- `python make_icon.py` rebuilds `ui/icon.ico` and `ui/icon.png`.
- The setup is `installer/ShortsStudio.iss` ([Inno Setup 6](https://jrsoftware.org/isinfo.php)) plus `installer/deps.ps1`, one step per dependency. Build it with `ISCC installer\ShortsStudio.iss`; the exe lands in `installer/Output/`.
- Translations live in `ui/lang/en.js` and `ui/lang/es.js`: Portuguese source text on the left, translation on the right; `{}` stands for a value. `ui/i18n.js` applies them as the UI renders.
- The UI is static files in `ui/`. Reload the window to see a change; restart `app.py` only for backend changes.

## Privacy

Everything runs on your PC. The app talks to the local Claude Code CLI, which uses your own Claude account, and to Google only if you connect YouTube. The example engine downloads free-licensed pictures from Openverse (or Pexels, with your key) and lists their credits in the description.
Your channels, episodes and deliveries stay in folders that are kept out of git.

## License

[MIT](LICENSE).

---

<div align="center">
Made with Claude Code by <a href="https://github.com/GabrielVigioli">GabrielVigioli</a>.
</div>
