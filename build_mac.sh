#!/usr/bin/env bash
# Builds "Video Studio.app" (and a .dmg) on a Mac. Run it on a Mac: PyInstaller cannot build a Mac app from Windows or Linux.
#   ./build_mac.sh                       unsigned app + dmg in dist/  (first open: right-click > Open)
#   CODESIGN_ID="Developer ID Application: Your Name (TEAMID)" ./build_mac.sh     signed with your Apple Developer ID
#   ... plus NOTARY_PROFILE=<name from `xcrun notarytool store-credentials`>      signed and notarized, opens with a double-click
#   ./build_mac.sh dmg                   only the dmg again, from the app already in dist/
set -euo pipefail
cd "$(dirname "$0")"
APP="dist/Video Studio.app"
VOL="Video Studio"

make_dmg() {
  # The usual Mac dmg: the app and a shortcut to Applications side by side (drag one onto the other), the app's icon on
  # the mounted disk. Made read-write first, so the icon and the Finder window can be set, then compressed.
  local stage=dist/dmg-stage rw=dist/rw.dmg out=dist/VideoStudio.dmg att dev mnt name
  rm -rf "$stage" "$rw"; mkdir -p "$stage"
  ditto "$APP" "$stage/$(basename "$APP")"
  ln -s /Applications "$stage/Applications"
  hdiutil create -volname "$VOL" -srcfolder "$stage" -fs HFS+ -format UDRW -ov "$rw" >/dev/null 2>&1
  # where it really mounted: with an older "Video Studio" still open it is "Video Studio 1"
  att=$(hdiutil attach "$rw" -readwrite -noverify -noautoopen 2>/dev/null | grep Apple_HFS | head -n 1)
  dev=$(echo "$att" | awk '{print $1}'); mnt=$(echo "$att" | cut -f 3-); name=$(basename "$mnt")
  [ -d "$mnt" ] || { echo "could not mount $rw"; exit 1; }
  # the window: big icons, the app on the left, Applications on the right. Finder may ask once to be controlled
  # from Terminal; without it the dmg still works, just with Finder's default window.
  osascript <<OSA >/dev/null 2>&1 || echo "(Finder window layout skipped: allow Terminal to control Finder for the arranged window)"
tell application "Finder"
  tell disk "$name"
    open
    set current view of container window to icon view
    set toolbar visible of container window to false
    set statusbar visible of container window to false
    set the bounds of container window to {200, 120, 760, 470}
    set opts to the icon view options of container window
    set arrangement of opts to not arranged
    set icon size of opts to 128
    set text size of opts to 13
    set position of item "$(basename "$APP")" of container window to {140, 150}
    set position of item "Applications" of container window to {420, 150}
    update without registering applications
    delay 1
    close
  end tell
end tell
OSA
  # the disk's icon: .VolumeIcon.icns at its root, and the custom icon flag (kHasCustomIcon in its Finder info).
  # After the Finder step: its "update" deletes both.
  cp ui/icon.icns "$mnt/.VolumeIcon.icns"
  xattr -wx com.apple.FinderInfo 0000000000000000040000000000000000000000000000000000000000000000 "$mnt"
  sync
  hdiutil detach "$dev" -quiet || hdiutil detach "$dev" -force -quiet
  hdiutil convert "$rw" -format UDZO -imagekey zlib-level=9 -ov -o "$out" >/dev/null 2>&1
  rm -rf "$stage" "$rw"
}

if [ "${1:-}" = dmg ]; then
  [ -d "$APP" ] || { echo "no $APP yet: run ./build_mac.sh first"; exit 1; }
  make_dmg; echo "Done: dist/VideoStudio.dmg"; exit 0
fi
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
[ -d "$APP" ] || { echo "build failed"; exit 1; }
if [ -n "${CODESIGN_ID:-}" ]; then
  codesign --deep --force --options runtime --timestamp --sign "$CODESIGN_ID" "$APP"
  codesign --verify --deep --strict "$APP" && echo "signed"
fi
make_dmg
if [ -n "${CODESIGN_ID:-}" ] && [ -n "${NOTARY_PROFILE:-}" ]; then
  xcrun notarytool submit dist/VideoStudio.dmg --keychain-profile "$NOTARY_PROFILE" --wait
  xcrun stapler staple dist/VideoStudio.dmg
fi
echo "Done: $APP and dist/VideoStudio.dmg"
