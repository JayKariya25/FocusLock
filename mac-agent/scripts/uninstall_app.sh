#!/usr/bin/env bash
# Removes the login item and the app bundle. The device token stays in the Keychain;
# run `uv run python -m focuslock_agent unpair` to remove it too.
set -euo pipefail
BUNDLE_ID="dev.focuslock.agent"
APP="${APP_DIR:-$HOME/Applications}/FocusLock Agent.app"
PLIST="$HOME/Library/LaunchAgents/$BUNDLE_ID.plist"

osascript -e 'tell application id "dev.focuslock.agent" to quit' 2>/dev/null || true
launchctl bootout "gui/$(id -u)/$BUNDLE_ID" 2>/dev/null || true
rm -f "$PLIST"
rm -rf "$APP"
tccutil reset All "$BUNDLE_ID" >/dev/null 2>&1 || true
echo "Removed $APP and its login item."
