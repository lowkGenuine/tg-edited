#!/bin/bash
set -euo pipefail
mkdir -p evidence
ditto -x -k download/TGEdited-Simulator.zip "$RUNNER_TEMP/package"
xcrun simctl list runtimes available
xcrun simctl list devicetypes | grep -E 'iPhone (17|18) Pro'
defaults write com.apple.iphonesimulator ConnectHardwareKeyboard -bool NO
device=""
for model in 18 17; do
  for runtime in com.apple.CoreSimulator.SimRuntime.iOS-27-0 com.apple.CoreSimulator.SimRuntime.iOS-27-1; do
    echo "Preparing iPhone $model Pro on $runtime"
    if device=$(xcrun simctl create "Pavel-$GITHUB_RUN_ID-$model" "com.apple.CoreSimulator.SimDeviceType.iPhone-$model-Pro" "$runtime"); then
      if xcrun simctl boot "$device"; then break 2; fi
      device=""
    fi
  done
done
test -n "$device"
export PHONE_MODEL="iphone-$model-pro-silver"
echo "Screen frame: $PHONE_MODEL"
defaults write com.apple.iphonesimulator ConnectHardwareKeyboard -bool NO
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
  if python3 -c 'import subprocess,sys;subprocess.run(["axe","displays","--udid",sys.argv[1]],check=True,timeout=14)' "$device"; then break; fi
  if [ "$attempt" -eq 8 ]; then exit 1; fi
  if [ "$attempt" -eq 4 ]; then
    xcrun simctl shutdown "$device"
    xcrun simctl bootstatus "$device" -b
    baguette heal --udid "$device"
  fi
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
