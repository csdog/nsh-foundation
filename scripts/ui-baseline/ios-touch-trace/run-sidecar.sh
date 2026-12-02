#!/usr/bin/env bash
set -euo pipefail

case_name=$1
export SIMULATOR=$2
output=$3
scope=scripts/ui-baseline/ios-touch-trace
mkdir -p "$output"
output=$(cd "$output" && pwd -P)
build=$(mktemp -d "${RUNNER_TEMP:-${TMPDIR:-/tmp}}/nsh-ios-home.XXXXXX")
build_report="$output/sidecar-build.json"
archive="$build/nsh-platform-ios-0.7.0.crate"

simctl() {
  local limit=$1
  shift
  if [[ "$case_name" == carousel-foreground-pan-diagnostic ]]; then
    python3 -B -c 'import subprocess, sys; sys.exit(subprocess.run(["xcrun", "simctl", *sys.argv[2:]], timeout=int(sys.argv[1])).returncode)' "$limit" "$@"
  else
    xcrun simctl "$@"
  fi
}

prepare_host_inputs() {
  if ! command -v ffprobe >/dev/null; then brew install ffmpeg; fi
  curl --proto '=https' --fail --location --silent --show-error --retry 2 --max-time 45 \
    https://static.crates.io/crates/nsh-platform-ios/nsh-platform-ios-0.7.0.crate -o "$archive"
}

device_state=$(simctl 75 list -j devices available | python3 -c '
import json, os, re, sys
requested = os.environ["SIMULATOR"]
devices = json.load(sys.stdin)["devices"]
matches = []
for runtime, entries in devices.items():
    match = re.fullmatch(r"com[.]apple[.]CoreSimulator[.]SimRuntime[.]iOS-([0-9-]+)", runtime)
    if not match:
        continue
    version = tuple(map(int, match[1].split("-")))
    matches.extend((version, runtime, d["udid"], d["state"]) for d in entries
                   if d["isAvailable"] and requested in (d["name"], d["udid"]))
if not matches:
    sys.exit(f"Unavailable iOS simulator: {requested}")
_, runtime, udid, state = max(matches)
print(runtime, file=sys.stderr)
print(udid, state)
')
read -r device state <<< "$device_state"
if [[ "$state" != Booted ]]; then simctl 45 boot "$device"; fi
if [[ "$case_name" == carousel-foreground-pan-diagnostic ]]; then
  simctl 180 bootstatus "$device" -b | tee "$output/simulator-boot.log"
  prepare_host_inputs
  repo=$(pwd -P)
  python3 -B "$scope/prepare_host.py" --archive "$archive" --foreground-pan --check
  exec python3 -B "$scope/prepare_host.py" --archive "$archive" --project "$repo" --foreground-pan -- \
    python3 -B "$repo/$scope/foreground_pan_witness.py" --project "$repo" --udid "$device" \
    --output "$output/carousel-foreground-pan-diagnostic"
fi
simctl 180 bootstatus "$device" -b
python3 -B "$scope/nsh_ios_home_xcode.py" \
  --source "$scope/NSHHomeInterruptionTests.swift" \
  --output "$build/sidecar" --udid "$device" --build-for-testing | tee "$build_report"

if [[ "$case_name" == ios-home-sidecar ]]; then exit 0; fi
run_file=$(python3 -c 'import json,sys; print(json.load(sys.stdin)["xctestrun"])' < "$build_report")
python3 -B "$scope/nsh_ios_home_smoke.py" --xctestrun "$run_file" \
  --udid "$device" --output "$output/reachability" | tee "$output/loopback-summary.json"
if [[ "$case_name" == ios-home-loopback ]]; then exit 0; fi

repo=$(pwd -P)
prepare_host_inputs
python3 -B "$scope/prepare_host.py" --archive "$archive" --check
python3 -B "$scope/prepare_host.py" --archive "$archive" --project "$repo" -- \
  python3 -B "$repo/$scope/nsh_ios_home_harness.py" --project "$repo" --udid "$device" \
    --xctestrun "$run_file" --reachability-report "$output/reachability/reachability.json" \
    --output "$output/carousel-home-diagnostic" | tee "$output/paired-host-summary.log"
