<div align="center">

<img src="ui/icon.png" alt="" width="88">

# Video Studio

**Make YouTube videos with Claude Code, in a desktop app.**
Shorts and long videos. Free and open source.

[**Download for Windows**](https://github.com/GabrielVigioli/video-studio/releases/latest/download/VideoStudioSetup.exe) · [Watch the tour](https://youtu.be/JNyVXaey-_w) · [See the styles](https://videostudio-engines.pages.dev)

</div>

<img src="docs/screenshots/overview.png" alt="An episode in Video Studio: the newest test, the six steps and the chat with Claude" width="100%">

<sub>The bunker video comes from the author's own 3D engine, which is not included.</sub>

## What it does

You say what the video is about. Claude writes the script, makes the voice and renders the video. You approve each step.

1. **Idea**: write a topic, or let Claude find ideas on YouTube.
2. **Script**: read it, change it, approve it. Nothing renders before that.
3. **Voice** and **Test**: watch a quick version and leave notes on the frames.
4. **Final** and **Posting**: get the mp4, or post it to YouTube from the app.

It also makes short videos for a business: give it the logo, the colors and some photos.

## Styles

A style is a ready-made kind of video. You can start in three ways:

- **Included, free:** the *Starter* example channel and five simple styles come with the app.
- **Marketplace:** five more styles, each with a sample video. One is free per account, the others are paid. Download the style and double-click the file to install it.
- **Your own:** paste YouTube links or describe the look, and Claude builds a new style with you.

<img src="docs/screenshots/marketplace.png" alt="The Marketplace page with five video styles" width="100%">

## New in 1.4.1

- **Model at the top of the chat:** see which model you are using, and click to change it.
- **English and Spanish:** many texts that were still in Portuguese are now translated.
- **Episodes tab** goes back to the episode you just created.

## New in 1.4.0

- **Marketplace** of ready-made styles.
- **Guided first video**, from topic to finished video.
- **One button** installs what a style is missing, such as Blender or FFmpeg.
- **New models:** Claude Opus 5.6 and Sonnet 5.6.

All versions: [Releases](https://github.com/GabrielVigioli/video-studio/releases).

## Install

You need Windows 10 or 11 and a Claude **Pro or Max** plan. ChatGPT (Codex) and Gemini CLI also work, but they are experimental.

1. Download [VideoStudioSetup.exe](https://github.com/GabrielVigioli/video-studio/releases/latest/download/VideoStudioSetup.exe) and open it.
2. Click **Next** until the end. It installs the app and what it needs.
3. Click **Connect to Claude** and sign in.
4. Open Video Studio and click **Open the example channel** to make a first video.

Windows may warn about an unknown publisher, because the installer is not signed yet. Click **More info**, then **Run anyway**.

If something is missing, open **Setup** in the app: it shows what to fix.

macOS, Linux or install by hand: see [docs/install.md](docs/install.md). macOS and Linux are not tested on real PCs yet.

## Learn more

| Page | What it explains |
|---|---|
| [Guide](docs/guide.md) | how to make a video, and every screen of the app |
| [Post to YouTube](docs/youtube.md) | connect your channel and post from the app |
| [Bring your own engine](docs/engines.md) | make your own style and share it |
| [Phone access](docs/phone.md) | open the app on your phone |
| [Skills](skills/) | two Claude Code skills you can use without the app |

## Folders

| Folder | What is in it |
|---|---|
| `app.py` | starts the app |
| `studio/` | the Python code, one topic per file |
| `ui/` | the interface: plain HTML, CSS and JavaScript |
| `examples/` | the example channel and the free styles |
| `skills/` | Claude Code skills |
| `installer/` | the Windows installer |
| `tests/` | the tests |
| `tools/` | small developer scripts |
| `docs/` | the pages above |

Your channels, videos and keys stay in the app folder on your PC. They are never sent to this repo.

## Help out

Bugs, ideas and code are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). To run all tests: `python installer/smoke.py`.

## Privacy

The app runs on your PC and uses your own Claude account. It goes online only for:

- Claude, and any other AI or service you connect, such as YouTube or phone alerts;
- downloads you ask for, such as programs, a voice or a YouTube reference;
- a check for a new version, and the prices of the styles.

## License

[MIT](LICENSE). Other people's code and fonts keep their own licenses: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). The styles in the store have their own terms.
