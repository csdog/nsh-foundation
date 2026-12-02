#!/usr/bin/env bash
# Collect a single Drawer redraw diagnostic on the existing managed emulator.
set -euo pipefail

device=${1:?Expected the managed emulator serial}
ref=refs/heads/baseline-android-drawer-redraw-probe
if [[ "$device" != emulator-5554 || "${GITHUB_EVENT_NAME:-}" != workflow_dispatch ||
      "${GITHUB_REF:-}" != "$ref" ||
      "${GITHUB_WORKFLOW_REF:-}" != "csdog/nsh-foundation/.github/workflows/ui-baseline.yml@$ref" ]]; then
    echo 'The Drawer redraw capture requires the managed Android diagnostic dispatch.' >&2
    exit 1
fi

here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../../.."
output=target/ui-motion/android
trace=scripts/ui-baseline/android-cancel/input-trace.textproto
mkdir -p "$output"
adb_device=(adb -s "$device")
timeout 5 "${adb_device[@]}" emu avd name > "$output/redraw-avd.log"
[[ $(tr -d '\r' < "$output/redraw-avd.log") == $'nsh-baseline\nOK' ]]
[[ $(timeout 5 "${adb_device[@]}" shell id -u | tr -d '\r') == 0 ]]

timeout 8 "${adb_device[@]}" shell perfetto --query > "$output/redraw-providers.log"
for provider in android.surfaceflinger.frametimeline android.surfaceflinger.frame; do
    if ! awk -v name="$provider" '$1 == name { found=1 } END { exit !found }' "$output/redraw-providers.log"; then
        echo "Unverified: managed Android image did not list $provider" >&2
        exit 1
    fi
done

work=$(mktemp -d "$RUNNER_TEMP/nsh-drawer-redraw.XXXXXX")
cp nsh.json "$work/nsh.json"
cp "$trace" "$work/input-trace.textproto"
started=false
finish() {
    local status=$?
    trap - EXIT
    if $started; then
        local logcat_status=0
        timeout 10 "${adb_device[@]}" logcat -d -v threadtime -b main -s NshDrawerRedraw:I \
            > "$output/redraw-logcat.log" 2> "$output/redraw-logcat.stderr" || logcat_status=$?
        {
            printf 'logcat_exit=%s\n' "$logcat_status"
            if grep -Fq "nonce=$NSH_DRAWER_REDRAW_PROBE " "$output/redraw-logcat.log"; then
                echo 'nonce_observed=true'
            else
                echo 'nonce_observed=false'
            fi
        } > "$output/redraw-logcat-status.txt"
    fi
    cp "$work/nsh.json" nsh.json
    cp "$work/input-trace.textproto" "$trace"
    rm -rf -- "$work"
    exit "$status"
}
trap finish EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

export NSH_DRAWER_REDRAW_PROBE
NSH_DRAWER_REDRAW_PROBE=$(python -c 'from uuid import uuid4; print(uuid4().hex)')
printf '%s\n' "$NSH_DRAWER_REDRAW_PROBE" > "$output/redraw-nonce.txt"

{
    timeout --kill-after=5 240 nsh component add android
    curl --proto '=https' --fail --location --max-time 45 --output "$work/android.crate" \
        https://static.crates.io/crates/nsh-platform-android/nsh-platform-android-0.7.0.crate
    timeout --kill-after=5 120 "$here/stage-runtime.sh" "$work/android.crate" "$RUNNER_TEMP/nsh/runtime" "$work/runtime"
    sha256sum "$work/runtime/android/dev/classes.dex"
} 2>&1 | tee "$output/redraw-staging.log"
export NSH_RUNTIME="$work/runtime"

python - <<'PY'
import json
from pathlib import Path

path = Path("nsh.json")
config = json.loads(path.read_text())
environment = config.setdefault("capabilities", {}).setdefault("process", {}).setdefault("env", [])
name = "NSH_DRAWER_REDRAW_PROBE"
if name not in environment:
    environment.append(name)
path.write_text(json.dumps(config, indent=2) + "\n")
PY
cat >> "$trace" <<'TRACE'
buffers { size_kb: 8192 fill_policy: RING_BUFFER }
data_sources {
  config { name: "android.surfaceflinger.frametimeline" target_buffer: 1 }
}
data_sources {
  config { name: "android.surfaceflinger.frame" target_buffer: 1 }
}
TRACE
cp "$trace" "$output/redraw-perfetto.textproto"
started=true
python -B scripts/ui-baseline/native_motion.py --platform android --device "$device" --android-drawer-cancel
