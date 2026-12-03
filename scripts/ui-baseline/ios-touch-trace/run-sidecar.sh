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

capture_startup() {
  local stage=$1 limit=$2
  shift 2
  python3 -B - "$output" "$stage" "$limit" "$@" <<'PY'
import json
from pathlib import Path
import subprocess
import sys
import time

directory, stage, limit, *args = sys.argv[1:]
log = Path(directory) / stage
started = time.monotonic()
timed_out = False
with log.with_suffix(".stdout").open("wb") as stdout, log.with_suffix(".stderr").open("wb") as stderr:
    try:
        result = subprocess.run(args, stdout=stdout, stderr=stderr, timeout=int(limit)).returncode
    except subprocess.TimeoutExpired:
        timed_out, result = True, 124
    except OSError as error:
        stderr.write(f"{error}\n".encode())
        result = 1
log.with_suffix(".json").write_text(json.dumps({
    "command": args, "elapsed_seconds": round(time.monotonic() - started, 3),
    "timeout_seconds": int(limit), "timed_out": timed_out, "exit": result,
}) + "\n")
sys.stdout.buffer.write(log.with_suffix(".stdout").read_bytes())
sys.stderr.buffer.write(log.with_suffix(".stderr").read_bytes())
if timed_out:
    print(f"{stage} timed out after {limit}s", file=sys.stderr)
sys.exit(result)
PY
}

simctl() {
  local limit=$1
  shift
  if [[ "$case_name" == carousel-foreground-pan-diagnostic ]]; then
    capture_startup "simulator-$1" "$limit" xcrun simctl "$@"
  else
    xcrun simctl "$@"
  fi
}

prepare_host_inputs() {
  if ! command -v ffprobe >/dev/null; then brew install ffmpeg; fi
  curl --proto '=https' --fail --location --silent --show-error --retry 2 --max-time 45 \
    https://static.crates.io/crates/nsh-platform-ios/nsh-platform-ios-0.7.0.crate -o "$archive"
}

direct=()
if [[ "$case_name" == carousel-foreground-pan-diagnostic && "${NSH_IOS_FOREGROUND_DIRECT:-0}" == 1 ]]; then
  # Build before starting CoreSimulator. Every simulator receipt is obtained live after compilation.
  cli_archive="$build/nsh-cli-0.7.0.crate"
  curl --proto '=https' --fail --location --silent --show-error --max-time 45 \
    https://static.crates.io/crates/nsh-cli/nsh-cli-0.7.0.crate -o "$cli_archive"
  python3 -B "$scope/prepare_cli.py" --archive "$cli_archive" --directory "$build" --output "$output"
  direct=(--direct-cli-receipt "$output/direct-cli-build.json")
fi

if [[ "$case_name" == carousel-foreground-pan-diagnostic ]]; then
  # Use the stock job's first CoreSimulator query before selecting a device.
  capture_startup simulator-warmup 120 xcrun simctl list devices booted available
  capture_startup simulator-toolchain 20 xcrun --find simctl
  capture_startup simulator-xcode 20 xcodebuild -version
fi

device_state=$(simctl 75 list -j devices available | python3 -c '
import json, os, pathlib, re, sys
case, output = sys.argv[1:]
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
version, runtime, udid, state = max(matches)
if case == "carousel-foreground-pan-diagnostic":
    if (sum(entry[0] == version for entry in matches) != 1
            or not re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", udid)
            or sum(d["udid"] == udid for entries in devices.values() for d in entries) != 1
            or state != "Shutdown"):
        sys.exit("Expected one available, shut down iOS simulator at the selected runtime")
    (pathlib.Path(output) / "simulator-selection.json").write_text(json.dumps({
        "device": requested, "runtime": runtime, "udid": udid, "initial_state": state,
    }) + "\n")
print(runtime, file=sys.stderr)
print(udid, state)
' "$case_name" "$output")
read -r device state <<< "$device_state"
if [[ "$state" != Booted ]]; then simctl 45 boot "$device"; fi
if [[ "$case_name" == carousel-foreground-pan-diagnostic ]]; then
  simctl 180 bootstatus "$device" -b | tee "$output/simulator-boot.log"
  if [[ "${NSH_IOS_FOREGROUND_DIRECT:-0}" == 1 ]]; then
    python3 -B "$scope/owned_simulator.py" --output "$output" --capture-home
  else
    capture_startup simulator-owned-home 30 xcrun simctl getenv "$device" HOME >/dev/null
    python3 -B "$scope/owned_simulator.py" --output "$output"
    # Preflight the exact inventory request made by the pinned stock CLI.
    capture_startup simulator-nsh-inventory 75 xcrun simctl list devices available --json >/dev/null
    python3 -B "$scope/owned_simulator.py" --output "$output" --nsh-inventory
  fi
  prepare_host_inputs
  repo=$(pwd -P)
  python3 -B "$scope/prepare_host.py" --archive "$archive" --foreground-pan --check
  exec python3 -B "$scope/prepare_host.py" --archive "$archive" --project "$repo" --foreground-pan -- \
    python3 -B "$repo/$scope/foreground_pan_witness.py" --project "$repo" --udid "$device" \
    --output "$output/carousel-foreground-pan-diagnostic" "${direct[@]}"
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
