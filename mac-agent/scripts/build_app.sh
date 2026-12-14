#!/usr/bin/env bash
# Builds "FocusLock Agent.app" (menu bar only, no Dock icon) that runs this checkout's venv.
#
#   scripts/build_app.sh            # build into ~/Applications
#   scripts/build_app.sh --login    # ...and start it at login (LaunchAgent)
#
# Env: APP_DIR (default ~/Applications)
set -euo pipefail

AGENT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
APP_DIR="${APP_DIR:-$HOME/Applications}"
APP="$APP_DIR/FocusLock Agent.app"
BUNDLE_ID="dev.focuslock.agent"
PLIST="$HOME/Library/LaunchAgents/$BUNDLE_ID.plist"
LOGIN=0
[[ "${1:-}" == "--login" ]] && LOGIN=1

if [[ ! -x "$AGENT_DIR/.venv/bin/python" ]]; then
  echo "No venv yet — running uv sync…"
  (cd "$AGENT_DIR" && uv sync --no-dev)
fi

BUILD="$(mktemp -d)"
trap 'rm -rf "$BUILD"' EXIT
# C string literal for the path (escape backslashes and quotes).
ESCAPED="$(printf '%s' "$AGENT_DIR" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g')"
printf '#define AGENT_DIR "%s"\n' "$ESCAPED" > "$BUILD/launcher_config.h"
xcrun clang -O2 -Wall -Wextra -mmacosx-version-min=13.0 -I "$BUILD" \
  -o "$BUILD/focuslock-agent" "$AGENT_DIR/scripts/launcher.c"

rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS"
cp "$BUILD/focuslock-agent" "$APP/Contents/MacOS/focuslock-agent"
cat > "$APP/Contents/Info.plist" <<PLIST_EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleExecutable</key><string>focuslock-agent</string>
  <key>CFBundleIdentifier</key><string>$BUNDLE_ID</string>
  <key>CFBundleName</key><string>FocusLock Agent</string>
  <key>CFBundleDisplayName</key><string>FocusLock Agent</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>0.1.0</string>
  <key>CFBundleVersion</key><string>1</string>
  <key>LSMinimumSystemVersion</key><string>13.0</string>
  <key>LSUIElement</key><true/>
  <key>NSCameraUsageDescription</key>
  <string>FocusLock checks that you're at your desk while studying. Frames are analysed on this Mac and discarded immediately — never stored or uploaded.</string>
  <key>NSAppleEventsUsageDescription</key>
  <string>FocusLock reads the address of the active browser tab to check its domain against your allowlist. Only the domain is kept.</string>
</dict>
</plist>
PLIST_EOF
codesign --force --sign - "$APP" >/dev/null
echo "Built: $APP"

if [[ $LOGIN -eq 1 ]]; then
  mkdir -p "$(dirname "$PLIST")"
  cat > "$PLIST" <<PLIST_EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$BUNDLE_ID</string>
  <key>ProgramArguments</key>
  <array><string>/usr/bin/open</string><string>-g</string><string>-a</string><string>$APP</string></array>
  <key>RunAtLoad</key><true/>
</dict>
</plist>
PLIST_EOF
  launchctl bootout "gui/$(id -u)/$BUNDLE_ID" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$PLIST"
  echo "Starts at login: $PLIST"
fi

echo "Open it with:  open \"$APP\""
echo "Note: rebuilding changes the ad-hoc signature, so macOS may ask for permissions again."
