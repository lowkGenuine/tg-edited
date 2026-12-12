#!/bin/bash
set -euo pipefail
mkdir -p evidence
ditto -x -k download/TGEdited-Simulator.zip "$RUNNER_TEMP/package"
runtime=$(xcrun simctl list runtimes available -j | python3 -c 'import json,sys; print(max((r for r in json.load(sys.stdin)["runtimes"] if r["identifier"].split(".")[-1].startswith("iOS-27-")),key=lambda r: tuple(map(int,r["version"].split("."))))["identifier"])')
device=$(xcrun simctl create "Pavel-$GITHUB_RUN_ID" com.apple.CoreSimulator.SimDeviceType.iPhone-18-Pro "$runtime")
defaults write com.apple.iphonesimulator ConnectHardwareKeyboard -bool NO
xcrun simctl boot "$device"
xcrun simctl bootstatus "$device" -b &
boot=$!
export HOMEBREW_NO_AUTO_UPDATE=1
brew install cameroncooke/axe/axe tddworks/tap/baguette
command -v ffmpeg >/dev/null || brew install ffmpeg
python3 -m pip install -r showtime/requirements.txt
xcrun swiftc -O recording/Read.swift -o vision
wait "$boot"
baguette heal --udid "$device"
for attempt in {1..8}; do
  if axe displays --udid "$device"; then break; fi
  if [ "$attempt" -eq 8 ]; then exit 1; fi
  sleep 3
done
python3 showtime/scripts/showtime_doctor.py --record --axe "$(command -v axe)"
app=$(find "$RUNNER_TEMP/package" -type d -name '*.app' -prune | head -1)
collect_diagnostics() {
  xcrun simctl io "$device" screenshot evidence/failure.png || true
  xcrun simctl spawn "$device" log show --last 3m --predicate 'process == "Telegram"' > evidence/simulator.log || true
}
trap collect_diagnostics ERR
python3 recording/record.py --simulator "$device" --app "$app" --showtime showtime --output evidence
