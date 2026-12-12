#!/bin/bash
set -euo pipefail
mkdir -p evidence
# Prefer the same single-screen device used by the video capture.
# On iPhone Duo, simctl io requires a display selection.
device=$(xcrun simctl list devices available -j | python3 -c '
import json,sys
runtimes = json.load(sys.stdin)["devices"]
for name in ("iPhone 18 Pro", "iPhone 17 Pro", "iPhone 17"):
    for runtime in sorted(runtimes, key=lambda x: (not x.endswith("iOS-27-0"), x)):
        for device in runtimes[runtime]:
            if device["name"] == name:
                print(device["udid"])
                sys.exit(0)
sys.exit("No single-display iPhone simulator found")
')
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
test -s evidence/chat.png
grep -q 'TGEdited: draft ready' evidence/errors.log evidence/app.log
