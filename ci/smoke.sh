#!/bin/bash
set -euo pipefail
mkdir -p evidence
device=$(xcrun simctl list devices available -j | python3 -c 'import json,sys; print(next(d["udid"] for _,devices in sorted(json.load(sys.stdin)["devices"].items(),reverse=True) for d in devices if d["name"].startswith("iPhone")))')
defaults write com.apple.iphonesimulator ConnectHardwareKeyboard -bool NO
xcrun simctl boot "$device"
xcrun simctl bootstatus "$device" -b
xcrun simctl install "$device" "$APP_PATH"
xcrun simctl launch --stdout="$PWD/evidence/app.log" --stderr="$PWD/evidence/errors.log" "$device" org.lowkgenuine.TGEdited
for i in {1..120}; do
  if grep -q 'TGEdited: draft ready' evidence/errors.log evidence/app.log; then break; fi
  sleep 1
done
xcrun simctl io "$device" screenshot evidence/chat.png
grep -q 'TGEdited: draft ready' evidence/errors.log evidence/app.log
