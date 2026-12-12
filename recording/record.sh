#!/bin/bash
set -euo pipefail
mkdir -p evidence
out="$PWD/evidence"
ditto -x -k download/TGEdited-Simulator.zip "$RUNNER_TEMP/package"
device=$(xcrun simctl list devices available -j | python3 -c 'import json,sys; print(next(d["udid"] for _,devices in sorted(json.load(sys.stdin)["devices"].items(),reverse=True) for d in devices if d["name"].startswith("iPhone")))')
xcrun simctl bootstatus "$device" -b &
boot=$!
if ! command -v xcodegen >/dev/null; then HOMEBREW_NO_AUTO_UPDATE=1 brew install xcodegen; fi
cd recording
xcodegen generate
args=(-project Interaction.xcodeproj -scheme Interaction -destination "platform=iOS Simulator,id=$device" -parallel-testing-enabled NO -derivedDataPath "$RUNNER_TEMP/DerivedData" -collect-test-diagnostics never)
xcodebuild "${args[@]}" build-for-testing
wait "$boot"
app=$(find "$RUNNER_TEMP/package" -type d -name '*.app' -prune | head -1)
xcrun simctl install "$device" "$app"
xcrun simctl io "$device" recordVideo --codec=h264 --force "$out/Pavel.mp4" > "$out/record.log" 2>&1 &
rec=$!
finish() {
  kill -INT "$rec" || true
  wait "$rec" || true
  xcrun simctl io "$device" screenshot "$out/final.png" || true
}
trap finish EXIT
xcodebuild "${args[@]}" test-without-building -resultBundlePath "$RUNNER_TEMP/Replay.xcresult"
xcrun xcresulttool export attachments --path "$RUNNER_TEMP/Replay.xcresult" --output-path "$out/stills"
