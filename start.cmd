@echo off
cd /d %~dp0
python -c "import sys; sys.exit(sys.version_info < (3, 12))" 2>nul || (
  echo Video Studio needs Python 3.12 or newer: https://www.python.org/downloads/
  echo In the installer, tick "Add python.exe to PATH".
  pause & exit /b 1
)
python -c "import webview" 2>nul || python -m pip install -r requirements.txt || (pause & exit /b 1)
start "" pythonw app.py
