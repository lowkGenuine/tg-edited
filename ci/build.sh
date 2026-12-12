#!/bin/bash
set -euo pipefail
cd upstream
mkdir -p "$HOME/tg-cache"
cat >> .bazelrc <<'EOF'

build --//Telegram:disableExtensions
build --//Telegram:disableProvisioningProfiles
build --jobs=4
build --disk_cache_gc_max_size=6G
build --progress_report_interval=30
EOF
python3 -u build-system/Make/Make.py --overrideXcodeVersion --cacheDir="$HOME/tg-cache" build \
  --configurationPath=../ci/simulator.json --xcodeManagedCodesigning \
  --buildNumber=100001 --configuration=debug_sim_arm64
