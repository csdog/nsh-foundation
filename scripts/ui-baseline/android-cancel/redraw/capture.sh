#!/usr/bin/env bash
# Collect a single Drawer redraw diagnostic on the existing managed emulator.
set -euo pipefail

device=${1:?Expected the managed emulator serial}
probe=${2:-drawer-cancel-redraw-probe}
case "$probe" in
    drawer-cancel-redraw-probe)
        ref=refs/heads/baseline-android-drawer-redraw-probe
        fixture=--android-drawer-cancel
        ;;
    drawer-cancel-standalone-probe)
        ref=refs/heads/baseline-android-drawer-standalone
        fixture=--android-drawer-cancel-standalone
        ;;
    drawer-cancel-owned-recovery)
        ref=refs/heads/baseline-android-drawer-owned-recovery
        fixture=--android-drawer-cancel-standalone
        ;;
    *) exit 1 ;;
esac
if [[ "$probe" == drawer-cancel-standalone-probe && "${GITHUB_REF:-}" == refs/heads/main ]]; then
    ref=refs/heads/main
fi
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

check_owner() {
    local pid start stat
    local -a fields
    read -r pid start < "$RUNNER_TEMP/nsh-emulator.pid" || return 1
    [[ "$pid" =~ ^[1-9][0-9]*$ && "$start" =~ ^[0-9]+$ ]] || return 1
    read -r stat < "/proc/$pid/stat" || return 1
    read -r -a fields <<< "${stat##*) }" || return 1
    [[ "${fields[0]:-}" != Z && "${fields[19]:-}" == "$start" ]] || return 1
    case "$(ps -o comm= -p "$pid")" in emulator*|qemu-system-*) ;; *) return 1 ;; esac
}

check_device() {
    check_owner || return 1
    timeout 5 "${adb_device[@]}" emu avd name > "$output/redraw-avd.log"
    [[ $(tr -d '\r' < "$output/redraw-avd.log") == $'nsh-baseline\nOK' ]]
    [[ $(timeout 5 "${adb_device[@]}" shell getprop ro.build.version.sdk | tr -d '\r') == 35 ]]
    [[ $(timeout 5 "${adb_device[@]}" shell getprop sys.boot_completed | tr -d '\r') == 1 ]]
    local type
    type=$(timeout 5 "${adb_device[@]}" shell getprop ro.build.type | tr -d '\r')
    [[ "$type" == userdebug || "$type" == eng ]]
    if [[ "${1:-}" == root ]]; then
        timeout 10 "${adb_device[@]}" root
        timeout 30 bash -c '
            adb -s "$1" wait-for-device || exit
            until [[ $(adb -s "$1" shell id -u 2>/dev/null | tr -d "\r") == 0 ]]; do sleep 1; done
        ' _ "$device"
    fi
    [[ $(timeout 5 "${adb_device[@]}" shell id -u | tr -d '\r') == 0 ]]
    timeout 8 "${adb_device[@]}" shell perfetto --query > "$output/redraw-providers.log"
    local provider
    for provider in android.surfaceflinger.frametimeline android.surfaceflinger.frame; do
        awk -v name="$provider" '$1 == name { found=1 } END { exit !found }' "$output/redraw-providers.log"
    done
}
check_device

prepare_stock_display() {
    [[ "$probe" == drawer-cancel-standalone-probe &&
       ("$ref" == refs/heads/main || "$ref" == refs/heads/baseline-android-drawer-standalone) ]] || return 0
    bash "$here/stock-display.sh" "$device" "$output"
    local evidence="$output/systemui-initial" previous=""
    if [[ "${1:-}" == warm ]]; then
        evidence="$output/systemui-warm-retry"
        previous="$output/first-attempt/systemui-initial"
    fi
    mkdir "$evidence"
    bash "$here/systemui-preflight.sh" "$device" "$evidence" "$previous"
}
if [[ "$probe" == drawer-cancel-owned-recovery ]]; then
    python -B "$here/systemui-restart.py" "$device" "$output" prepare
else
    prepare_stock_display
fi

work=$(mktemp -d "$RUNNER_TEMP/nsh-drawer-redraw.XXXXXX")
cp nsh.json "$work/nsh.json"
cp "$trace" "$work/input-trace.textproto"
started=false
collect_redraw() {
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
    started=false
}
finish() {
    local status=$?
    trap - EXIT
    if $started; then collect_redraw; fi
    cp "$work/nsh.json" nsh.json
    cp "$work/input-trace.textproto" "$trace"
    rm -rf -- "$work"
    exit "$status"
}
trap finish EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

export NSH_DRAWER_REDRAW_PROBE
new_nonce() {
    NSH_DRAWER_REDRAW_PROBE=$(python -c 'from uuid import uuid4; print(uuid4().hex)')
    printf '%s\n' "$NSH_DRAWER_REDRAW_PROBE" > "$output/redraw-nonce.txt"
}

{
    timeout --kill-after=5 240 nsh component add android
    curl --proto '=https' --fail --location --max-time 45 --output "$work/android.crate" \
        https://static.crates.io/crates/nsh-platform-android/nsh-platform-android-0.7.0.crate
    timeout --kill-after=5 120 "$here/stage-runtime.sh" "$work/android.crate" "$RUNNER_TEMP/nsh/runtime" "$work/runtime"
    sha256sum "$work/runtime/android/dev/classes.dex"
} 2>&1 | tee "$output/redraw-staging.log"
export NSH_RUNTIME="$work/runtime"

python - "$probe" <<'PY'
import json
from pathlib import Path
import sys

path = Path("nsh.json")
config = json.loads(path.read_text())
if sys.argv[1] in ("drawer-cancel-standalone-probe", "drawer-cancel-owned-recovery"):
    # Native Shell 0.7 only applies ancestor config to its named entry.
    entry = Path("apps/docs/tests/ui-baseline-drawer-cancel-standalone.tsx")
    if not entry.is_file() or entry.with_name("nsh.json").exists():
        raise ValueError("Expected the standalone Drawer entry to use the root configuration")
    config["entry"] = entry.as_posix()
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
new_nonce
if [[ "$probe" == drawer-cancel-owned-recovery ]]; then
    python -B "$here/systemui-restart.py" "$device" "$output" before-test
    started=true
    result=0
    python -B scripts/ui-baseline/native_motion.py --platform android --device "$device" "$fixture" || result=$?
    python -B "$here/systemui-restart.py" "$device" "$output" after-test || result=1
    collect_redraw
    if [[ "$result" == 0 ]]; then
        # Package only the untouched native evidence for the existing strict verifier.
        (cd "$output" && zip -q -r "$work/standalone-originals.zip" drawer-cancel-probe)
        python -B scripts/ui-baseline/verify_android_drawer_cancel.py "$work/standalone-originals.zip" \
            --source "$GITHUB_SHA" --standalone > "$output/standalone-strict.json"
    fi
    exit "$result"
fi

owner=$(cat "$RUNNER_TEMP/nsh-emulator.pid")
journal=false
if python -B "$here/retry.py" start "$device" "$output" "$NSH_DRAWER_REDRAW_PROBE" "$probe" \
        > "$output/redraw-guest-start.log" 2>&1; then
    journal=true
fi
started=true
result=0
python -B scripts/ui-baseline/native_motion.py --platform android --device "$device" "$fixture" || result=$?
retry=false
if [[ "$result" == 1 ]] && $journal && check_owner &&
    cp "$RUNNER_TEMP/nsh-emulator.log" "$output/redraw-emulator.log" &&
    python -B "$here/retry.py" recover "$device" "$output" "$NSH_DRAWER_REDRAW_PROBE" "$probe" \
        > "$output/redraw-guest-recovery.log" 2>&1; then
    retry=true
fi
collect_redraw
if ! $retry; then exit "$result"; fi

# Preserve all original files before touching the owned emulator or installed sentinel.
mkdir "$output/first-attempt"
for file in "$output"/*; do
    if [[ "$file" != "$output/first-attempt" ]]; then mv -- "$file" "$output/first-attempt/"; fi
done
[[ $(cat "$RUNNER_TEMP/nsh-emulator.pid") == "$owner" ]]
check_owner
{
    timeout --kill-after=5 40 bash scripts/ui-baseline/boot-android.sh --stop
    timeout --kill-after=5 330 bash scripts/ui-baseline/boot-android.sh
    check_device root
    timeout 5 "${adb_device[@]}" shell cat /proc/sys/kernel/random/boot_id | tr -d '\r' > "$output/redraw-guest-boot.txt"
    second_boot=$(cat "$output/redraw-guest-boot.txt")
    [[ "$second_boot" =~ ^[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}$ &&
        "$second_boot" != "$(cat "$output/first-attempt/redraw-guest-boot.txt")" ]]
    prepare_stock_display warm
    # The diagnostic injector is signed with a fresh key on every capture.
    # A warm emulator restart keeps user data and the first installed APK.
    injector=com.nshfoundation.baseline.inputprobe
    installed=$(timeout 5 "${adb_device[@]}" shell pm list packages --user 0 "$injector" | tr -d '\r')
    if [[ -n "$installed" ]]; then
        [[ "$installed" == "package:$injector" ]]
        [[ $(timeout 15 "${adb_device[@]}" uninstall "$injector" | tr -d '\r') == Success ]]
    fi
    rm -f .nsh/test/android/installed
} > "$output/redraw-restart.log" 2>&1
# Use the same staged runtime and warm native build in a new diagnostic session.
cp "$trace" "$output/redraw-perfetto.textproto"
new_nonce
started=true
python -B scripts/ui-baseline/native_motion.py --platform android --device "$device" "$fixture"
