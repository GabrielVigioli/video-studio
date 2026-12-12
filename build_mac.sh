#!/usr/bin/env bash
# Builds "Video Studio.app" (and a .dmg) on a Mac. Run it on a Mac: PyInstaller cannot build a Mac app from Windows or Linux.
#   ./build_mac.sh                       unsigned app + dmg in dist/  (first open: right-click > Open)
#   CODESIGN_ID="Developer ID Application: Your Name (TEAMID)" ./build_mac.sh     signed with your Apple Developer ID
#   ... plus NOTARY_PROFILE=<name from `xcrun notarytool store-credentials`>      signed and notarized, opens with a double-click
set -euo pipefail
cd "$(dirname "$0")"
PY=${PYTHON:-$(command -v python3.13 || command -v python3.12 || command -v python3)}
"$PY" -c 'import sys; sys.exit(sys.version_info < (3, 12))' || { echo "Python 3.12+ needed: brew install python@3.13"; exit 1; }
[ -x .venv-build/bin/python ] || "$PY" -m venv .venv-build
. .venv-build/bin/activate
python -m pip install --quiet --upgrade pip pyinstaller -r requirements.txt
[ -f ui/icon.icns ] || python make_icon.py
python check.py && python test_routes.py && python test_editor.py && python test_engine.py   # the app must pass its own tests before it ships
rm -rf build dist
pyinstaller --noconfirm --windowed --name "Video Studio" --icon ui/icon.icns \
  --osx-bundle-identifier com.gabrielvigioli.videostudio \
  --add-data "ui:ui" --add-data "examples:examples" --add-data "skills:skills" \
  --add-data "editor.py:." --add-data "plat.py:." \
  --collect-submodules webview $([ -f my_channels.py ] && echo --hidden-import my_channels) \
  app.py 2>&1 | grep -v "^$" | tail -n 25 || true
APP="dist/Video Studio.app"
[ -d "$APP" ] || { echo "build failed"; exit 1; }
if [ -n "${CODESIGN_ID:-}" ]; then
  codesign --deep --force --options runtime --timestamp --sign "$CODESIGN_ID" "$APP"
  codesign --verify --deep --strict "$APP" && echo "signed"
fi
hdiutil create -volname "Video Studio" -srcfolder "$APP" -ov -format UDZO dist/VideoStudio.dmg >/dev/null
if [ -n "${CODESIGN_ID:-}" ] && [ -n "${NOTARY_PROFILE:-}" ]; then
  xcrun notarytool submit dist/VideoStudio.dmg --keychain-profile "$NOTARY_PROFILE" --wait
  xcrun stapler staple dist/VideoStudio.dmg
fi
echo "Done: $APP and dist/VideoStudio.dmg"
