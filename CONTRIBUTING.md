# Contributing to Video Studio

Thanks for helping. Bug reports, ideas and pull requests are all welcome.

## Report a bug or ask for a feature

Open an [issue](https://github.com/GabrielVigioli/video-studio/issues/new/choose) and pick a form. For a bug, the steps to repeat it and the log matter most.

Before you paste a log or a screenshot, remove tokens, keys and anything personal.

Found a security problem? Do not open a public issue: see [SECURITY.md](SECURITY.md).

## Run it from source

You need Python 3.12+, Claude Code, ffmpeg and yt-dlp. [docs/install.md](docs/install.md) has the commands for each system.

Windows:

```powershell
git clone https://github.com/GabrielVigioli/video-studio.git
cd video-studio
start.cmd
```

macOS and Linux: `./install.sh`, then `./start.sh`.

`python app.py --browser` opens it in your browser instead of the app window. Set `SS_PORT` to use another port.

## Before you open a pull request

1. Run the tests. They work on temp folders, never on your channels:

   ```powershell
   python installer/smoke.py
   ```

   It runs every test on a clean copy and starts the app once. One test alone: `python tests/test_routes.py`.

2. Keep the pull request to one change. A small pull request gets reviewed fast.
3. For a big change or a new dependency, open an issue first so we agree on the idea before you write the code.

## How the code is laid out

| Folder | What is in it |
|---|---|
| `app.py` | starts the server and the window; the list of modules is at the top |
| `studio/` | the app's Python code, one topic per file |
| `ui/` | the interface: plain HTML, CSS and JavaScript |
| `tests/` | the tests |
| `examples/` | the example channel and the free styles |
| `skills/` | Claude Code skills |
| `installer/` | the Windows installer and the full check |
| `tools/` | small developer scripts |

- A new HTTP route is one function in `studio/routes.py` plus one `expect(...)` line in `tests/test_routes.py`.
- The UI is static files in `ui/`, with no build step. Reload the window to see a change; restart `app.py` only for backend changes.
- UI text is written in Portuguese in the code. Add the English and Spanish text to `ui/lang/en.js` and `ui/lang/es.js`. `{}` stands for a value.
- The Windows installer is `installer/ShortsStudio.iss` ([Inno Setup 6](https://jrsoftware.org/isinfo.php)). Build it with `ISCC installer\ShortsStudio.iss`; the exe lands in `installer/Output/`.
- `python tools/make_icon.py` rebuilds the app icon.
- Engines are separate from the app. To add your own, read [docs/engines.md](docs/engines.md).

## What not to commit

Channels, episodes, videos, keys and tokens (`youtube.json`, `remote.json`) stay out of git. Check `git status` before you commit.

## Other systems

The app is made and tested on Windows. macOS and Linux have an installer (`install.sh`) but still need testing on real PCs: reports and fixes are welcome.

## Licence

By contributing, you agree that your work is released under the [MIT licence](LICENSE).
