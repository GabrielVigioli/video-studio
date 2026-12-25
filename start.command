#!/usr/bin/env bash
# Video Studio on a Mac: double-click this file in Finder. The first time it runs install.sh; after that it only opens the app.
cd "$(dirname "$0")" || exit 1
for d in /opt/homebrew/bin /usr/local/bin "$HOME/.local/bin"; do  # Homebrew and Claude Code, when the Terminal does not have them on PATH
  case ":$PATH:" in *":$d:"*) ;; *) PATH="$PATH:$d" ;; esac
done
export PATH
stop() { echo; read -r -p "$1 Press Return to close." _; exit 1; }  # keep the window open, or the message is gone
[ -x start.sh ] || ./install.sh || stop "The install did not finish: see above."  # install.sh writes start.sh last
./start.sh "$@" || stop "Video Studio closed with an error: see above."
