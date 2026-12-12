#!/usr/bin/env bash
# Video Studio on a Mac, from source: double-click this file in Finder, or run ./start.command
# First run makes a private Python environment (.venv) and installs pywebview + playwright into it.
cd "$(dirname "$0")" || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"   # Finder starts scripts with a bare PATH
PY=$(command -v python3.13 || command -v python3.12 || command -v python3)
if [ -z "$PY" ] || ! "$PY" -c 'import sys; sys.exit(sys.version_info < (3, 12))'; then
  echo "Video Studio needs Python 3.12 or newer. Install it with:  brew install python@3.13"
  read -r -p "Press Return to close." _; exit 1
fi
if [ ! -x .venv/bin/python ]; then "$PY" -m venv .venv || { read -r -p "Could not make .venv. Press Return." _; exit 1; }; fi
.venv/bin/python -c 'import webview' 2>/dev/null || .venv/bin/python -m pip install -r requirements.txt || { read -r -p "pip failed. Press Return." _; exit 1; }
exec .venv/bin/python app.py "$@"
