#!/usr/bin/env bash
# Check SystemUI on the owned stock emulator before building a Drawer fixture.
set -euo pipefail

device=${1:?Expected the managed emulator serial}
output=${2:?Expected the diagnostic artifact directory}
previous=${3:-}
calibrated_bar=a933aaaefcc510b9ee745490034602bd27aee368312d50b3f9b7ee0f6de30b9c
ref=${GITHUB_REF:-}
density_ref=refs/heads/baseline-android-drawer-density-preflight
restart_ref=refs/heads/baseline-android-drawer-systemui-restart
[[ "$device" == emulator-5554 && "${GITHUB_EVENT_NAME:-}" == workflow_dispatch &&
   ( "$ref" == refs/heads/main ||
     ( "$ref" == "$density_ref" && "${MOTION_CASE:-}" == drawer-cancel-standalone-probe ) ||
     ( "$ref" == "$restart_ref" && "${MOTION_CASE:-}" == drawer-systemui-restart-preflight ) ) &&
   "${GITHUB_WORKFLOW_REF:-}" == "csdog/nsh-foundation/.github/workflows/ui-baseline.yml@$ref" ]]

adb_device=(adb -s "$device")
guest() {
    timeout 8 "${adb_device[@]}" shell "$@"
}
wait_wifi_view() {
    local state="$1" file="$2" views
    for attempt in {1..8}; do
        # The controller dumps every loggable icon manager. An inactive manager
        # can retain a Wi-Fi view even when the one collecting state is hidden.
        if guest dumpsys -T 1600 activity service com.android.systemui/.SystemUIService StatusBarIconControllerImpl > "$file" &&
           views=$(awk -v slot="ModernStatusBarWifiView(slot='wifi'," '
               index($0, slot) {
                   if ($0 ~ /, isCollecting=true,/) {
                       active = $0
                       count++
                   } else if ($0 !~ /, isCollecting=false,/) {
                       malformed = 1
                   }
               }
               END { if (malformed || count != 1) exit 1; print active }
           ' "$file") &&
           grep -Eq "viewString=com\.android\.systemui\.[^{}]+\{[0-9a-f]+ $state\." <<< "$views"; then
            return 0
        fi
        sleep 1
    done
    echo "SystemUI Wi-Fi view never reached state $state" >&2
    return 1
}
screenshot() {
    timeout 8 "${adb_device[@]}" exec-out screencap -p > "$output/$1.png"
}
monotonic_ns() {
    python3 -c 'import time; print(time.monotonic_ns())'
}
record_status_bar_context() {
    # Adjacent readbacks are diagnostic. They are not a presented-frame witness.
    if [[ "$ref" == "$restart_ref" ]]; then
        guest 'printf "cache_sample_boot_id="; cat /proc/sys/kernel/random/boot_id
            dumpsys -T 1600 activity service com.android.systemui/.SystemUIService \
                StatusBarInsetsProvider DeviceBasedSatelliteInputLog' ||
            printf 'status_bar_context_dump_exit=%s\n' "$?"
    else
        guest dumpsys -T 1600 activity service com.android.systemui/.SystemUIService \
            StatusBarInsetsProvider DeviceBasedSatelliteInputLog ||
            printf 'status_bar_context_dump_exit=%s\n' "$?"
    fi
    local resource package
    for resource in android:dimen/rounded_corner_content_padding \
        com.android.systemui:dimen/rounded_corner_content_padding \
        com.android.systemui:dimen/ongoing_appops_dot_min_padding; do
        package=${resource%%:*}
        guest cmd overlay lookup --user 0 --verbose "$package" "$resource" ||
            printf 'status_bar_resource_lookup_exit=%s resource=%s\n' "$?" "$resource"
    done
}

wifi_before=$(guest settings get global wifi_on | tr -d '\r')
blacklist=$(guest settings --user 0 get secure icon_blacklist | tr -d '\r')
printf 'wifi_radio_before=%s\nhide_slots_readback_before=%s\n' "$wifi_before" "$blacklist" > "$output/systemui-preflight.log"
{
    printf '%s\n' 'calibration_source=14d1945939a21a1b7aa164b8589878218b3fec27'
    printf '%s\n' 'calibration_artifact=https://github.com/csdog/nsh-foundation/actions/runs/47003612992/artifacts/15671196982'
    printf '%s\n' 'calibration_archive_sha256=e328a9cfa8a5df10493a339b7389474bf6fd2c87bc1e1ada8e7d0cbe0b5188de'
    printf 'calibration_bar_sha256=%s\n' "$calibrated_bar"
} >> "$output/systemui-preflight.log"
[[ "$wifi_before" == 1 ]]
previous_bar=""
if [[ "$ref" == "$restart_ref" && -n "$previous" ]]; then
    # The restart diagnostic already authenticated the failed original cohort.
    # Retain its real secure icon settings and apply the ordinary good PNG gate below.
    expected=$(sed -n 's/^hide_slots_expected=//p' "$previous/systemui-preflight.log")
    [[ "$expected" =~ ^([a-z0-9_]+,)*wifi$ && "$blacklist" == "$expected" ]]
elif [[ -n "$previous" ]]; then
    receipt="$previous/systemui-preflight.log"
    [[ $(tail -n 1 "$receipt") == 'systemui_preflight_passed=true' ]]
    expected=$(sed -n 's/^hide_slots_expected=//p' "$receipt")
    [[ "$expected" =~ ^([a-z0-9_]+,)*wifi$ && "$blacklist" == "$expected" &&
       $(sed -n 's/^hide_slots_applied=//p' "$receipt") == "$expected" &&
       $(sed -n 's/^wifi_radio_after=//p' "$receipt") == "$wifi_before" ]]
    for sample in systemui-wifi-hidden-first systemui-wifi-hidden-repeat; do
        record=$(grep -E "^$sample full_sha256=[0-9a-f]{64} bar_sha256=[0-9a-f]{64}$" "$receipt")
        [[ "$record" != *$'\n'* ]]
        read -r _ full bar <<< "$record"
        actual=$(sha256sum "$previous/$sample.png")
        [[ "${actual%% *}" == "${full#full_sha256=}" &&
           ( -z "$previous_bar" || "$previous_bar" == "${bar#bar_sha256=}" ) ]]
        previous_bar="${bar#bar_sha256=}"
    done
    [[ "$previous_bar" == "$calibrated_bar" ]]
else
    if [[ "$blacklist" == null ]]; then
        # The secure override replaces the resource defaults. Keep those other slots.
        defaults=$(guest cmd overlay lookup --user 0 com.android.systemui \
            com.android.systemui:array/config_statusBarIconsToExclude | tr -d '\r')
        blacklist=${defaults//$'\n'/,}
    fi
    [[ "$blacklist" =~ ^([a-z0-9_]+(,[a-z0-9_]+)*)?$ && ",$blacklist," != *,wifi,* ]]
    expected="${blacklist:+$blacklist,}wifi"
fi
printf 'hide_slots_before=%s\nhide_slots_expected=%s\n' \
    "$blacklist" "$expected" >> "$output/systemui-preflight.log"

if [[ -z "$previous" ]]; then
    guest settings --user 0 put secure icon_blacklist "$expected"
fi
# Hide only the icon through the secure slot list. A demo network "hide" makes
# the Wi-Fi model inactive and can make the satellite icon appear asynchronously.
guest am broadcast -a com.android.systemui.demo -e command network -e airplane hide \
    -e wifi show -e level 4 -e mobile hide > "$output/systemui-network-show.log"
grep -Fq 'Broadcast completed: result=0' "$output/systemui-network-show.log"
if [[ "$ref" == "$density_ref" ]]; then
    [[ -z "$previous" ]]
    guest cat /proc/sys/kernel/random/boot_id > "$output/density-original-boot.log"
fi
wait_wifi_view G "$output/systemui-wifi-hidden-first.log"
first_capture_ns=$(monotonic_ns)
screenshot systemui-wifi-hidden-first
record_status_bar_context > "$output/systemui-wifi-hidden-first-context.log" 2>&1
sleep 10
wait_wifi_view G "$output/systemui-wifi-hidden-repeat.log"
repeat_capture_ns=$(monotonic_ns)
screenshot systemui-wifi-hidden-repeat
record_status_bar_context > "$output/systemui-wifi-hidden-repeat-context.log" 2>&1
capture_spacing_ns=$((repeat_capture_ns - first_capture_ns))
printf 'hidden_capture_spacing_ns=%s\n' "$capture_spacing_ns" >> "$output/systemui-preflight.log"
(( capture_spacing_ns >= 10000000000 ))

wifi_after=$(guest settings get global wifi_on | tr -d '\r')
applied=$(guest settings --user 0 get secure icon_blacklist | tr -d '\r')
printf 'wifi_radio_after=%s\nhide_slots_applied=%s\n' "$wifi_after" "$applied" >> "$output/systemui-preflight.log"
[[ "$wifi_after" == "$wifi_before" && "$applied" == "$expected" ]]
guest 'dumpsys -T 1500 window displays | grep -m1 "InsetsSource.*type=statusBars"' \
    > "$output/systemui-preflight-insets.log"
grep -Fq 'type=statusBars frame=[0,0][1080,128] visible=true' "$output/systemui-preflight-insets.log"

if [[ "$ref" == "$density_ref" ]]; then
    python3 -B "$(dirname "$0")/density-preflight.py" "$device" "$output" 2>&1 |
        tee "$output/density-canary-verdict.log"
    exit
fi

# Check only the status-bar scanlines here. Save and fingerprint each full original PNG.
python3 - "$output" "$calibrated_bar" <<'PY' 2>&1 | tee -a "$output/systemui-preflight.log"
from hashlib import sha256
from pathlib import Path
import sys

from PIL import Image

folder = Path(sys.argv[1])
calibrated_bar = sys.argv[2]
names = ["systemui-wifi-hidden-first", "systemui-wifi-hidden-repeat"]
stride = 1080 * 3
frames = []
for name in names:
    path = folder / (name + ".png")
    with Image.open(path) as image:
        if image.format != "PNG" or image.size != (1080, 2400):
            raise SystemExit(f"Unexpected original display PNG: {name}")
        rows = image.convert("RGB").tobytes()[:128 * stride]
    frames.append(rows)
    print(f"{name} full_sha256={sha256(path.read_bytes()).hexdigest()} bar_sha256={sha256(rows).hexdigest()}")
first, repeat = frames[-2:]
if first != repeat:
    raise SystemExit("Original status-bar scanlines differ between the two hidden samples")
if sha256(first).hexdigest() != calibrated_bar:
    raise SystemExit("Original hidden status-bar scanlines differ from the accepted calibration")
PY
printf 'systemui_preflight_passed=true\n' >> "$output/systemui-preflight.log"
