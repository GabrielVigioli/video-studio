# Install by hand, macOS and Linux

[Back to the README](../README.md)

## Windows, by hand

Install Python 3.12+ ([python.org](https://www.python.org/downloads/), tick **Add python.exe to PATH**), [Claude Code](https://claude.com/claude-code) (run `claude` once and log in), `winget install Gyan.FFmpeg --source winget` and `winget install yt-dlp.yt-dlp --source winget`. Then:

```powershell
git clone https://github.com/GabrielVigioli/video-studio.git
cd video-studio
start.cmd
```

`start.cmd` installs `pywebview` on the first run and opens the app window.
To use your browser instead: `python app.py --browser`. The server listens on `127.0.0.1:8765`; set `SS_PORT` to change it.

## macOS and Linux

> Not tested on real macOS or Linux PCs yet. If something fails, please [open an issue](https://github.com/GabrielVigioli/video-studio/issues/new/choose).

There is no setup wizard yet: `install.sh` checks what is missing, tells you the command for each piece, then installs the Python parts in a `.venv` folder.

1. Install what the app needs, if your system does not have it yet:

   | | macOS ([Homebrew](https://brew.sh)) | Debian / Ubuntu |
   |---|---|---|
   | Python 3.12 or newer | `brew install python` | `sudo apt install python3 python3-venv` |
   | ffmpeg | `brew install ffmpeg` | `sudo apt install ffmpeg` |
   | yt-dlp (optional) | `brew install yt-dlp` | `sudo apt install yt-dlp` |
   | [Claude Code](https://claude.com/claude-code) | `curl -fsSL https://claude.ai/install.sh \| bash` | same |

   Other Linux distributions: the same programs from your package manager.
2. Get the app and run the installer:

   ```bash
   git clone https://github.com/GabrielVigioli/video-studio.git
   cd video-studio
   ./install.sh
   ```

   On a Mac you can double-click `start.command` instead: the first time it runs `install.sh`, then it opens the app. If you downloaded the ZIP, macOS blocks the file at first: allow it in **System Settings › Privacy & Security › Open Anyway**.

   It makes `.venv`, installs `pywebview` (with Qt's web view on Linux) and `playwright` with its Chromium, and writes `start.sh`.
3. Start the app with `./start.sh`, or on a Mac double-click `start.command` in Finder. The first time, the **Setup** page checks the Claude login: click **Connect to Claude** and a Terminal window opens the sign-in.

Differences from Windows:

- On a Mac the **Setup** page installs missing programs with [Homebrew](https://brew.sh). On Linux, or without Homebrew, it shows the command to run.
- The example channel speaks with Piper: the first voice run downloads it (about 60 MB). The 3D scenes use Playwright's Chromium instead of Edge.
- On Linux without a working app window (no Qt/GTK web view), the app opens in your browser instead. `./start.sh --browser` does that on purpose.
- If Chromium fails to start on Linux, install its system libraries once: `sudo .venv/bin/python -m playwright install-deps chromium`.
- Deleted episodes go to the Trash (`~/.Trash` on macOS, `~/.local/share/Trash/files` on Linux).
- Channels you create bring their own engines: a Blender engine needs Blender (on macOS the app finds it in `/Applications/Blender.app`).
