#!/bin/bash
set -euo pipefail
mkdir -p evidence
ditto -x -k download/TGEdited-Simulator.zip "$RUNNER_TEMP/package"
device=$(xcrun simctl list devices available -j | python3 -c 'import json,sys; print(next(d["udid"] for _,devices in sorted(json.load(sys.stdin)["devices"].items(),reverse=True) for d in devices if d["name"] == "iPhone 18 Pro"))')
defaults write com.apple.iphonesimulator ConnectHardwareKeyboard -bool NO
xcrun simctl boot "$device"
xcrun simctl bootstatus "$device" -b &
boot=$!
export HOMEBREW_NO_AUTO_UPDATE=1
brew install cameroncooke/axe/axe
command -v ffmpeg >/dev/null || brew install ffmpeg
python3 -m pip install -r showtime/requirements.txt
xcrun swiftc -O recording/Read.swift -o vision
wait "$boot"
python3 showtime/scripts/showtime_doctor.py --record --axe "$(command -v axe)"
app=$(find "$RUNNER_TEMP/package" -type d -name '*.app' -prune | head -1)
python3 recording/record.py --simulator "$device" --app "$app" --showtime showtime --output evidence
