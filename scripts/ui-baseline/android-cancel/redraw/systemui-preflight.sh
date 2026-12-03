#!/usr/bin/env bash
# Check SystemUI on the owned stock emulator before building a Drawer fixture.
set -euo pipefail

device=${1:?Expected the managed emulator serial}
output=${2:?Expected the diagnostic artifact directory}
ref=refs/heads/baseline-android-drawer-launcher-home-preflight
[[ "$device" == emulator-5554 && "${GITHUB_EVENT_NAME:-}" == workflow_dispatch &&
   "${GITHUB_REF:-}" == "$ref" &&
   "${GITHUB_WORKFLOW_REF:-}" == "csdog/nsh-foundation/.github/workflows/ui-baseline.yml@$ref" ]]

adb_device=(adb -s "$device")
guest() {
    timeout 8 "${adb_device[@]}" shell "$@"
}
demo_wifi() {
    guest am broadcast -a com.android.systemui.demo -e command network -e airplane hide \
        -e wifi "$1" -e level 4 -e mobile hide
}
wait_wifi_view() {
    local state="$1" file="$2" views
    for attempt in {1..8}; do
        if guest dumpsys -T 1600 activity service com.android.systemui/.SystemUIService StatusBarIconControllerImpl > "$file"; then
            views=$(grep -F "ModernStatusBarWifiView(slot='wifi'," "$file" || true)
            if [[ "$views" != *$'\n'* ]] &&
               grep -Eq "isCollecting=true.*viewString=com\.android\.systemui\.[^{}]+\{[0-9a-f]+ $state" <<< "$views"; then
                return 0
            fi
        fi
        sleep 1
    done
    echo "SystemUI Wi-Fi view never reached state $state" >&2
    return 1
}
screenshot() {
    timeout 8 "${adb_device[@]}" exec-out screencap -p > "$output/$1.png"
}

wifi_before=$(guest settings get global wifi_on | tr -d '\r')
[[ "$wifi_before" =~ ^[0-3]$ ]]
blacklist=$(guest settings --user 0 get secure icon_blacklist | tr -d '\r')
if [[ "$blacklist" == null ]]; then
    # The secure override replaces the resource defaults. Keep those other slots.
    defaults=$(guest cmd overlay lookup --user 0 com.android.systemui \
        com.android.systemui:array/config_statusBarIconsToExclude | tr -d '\r')
    blacklist=${defaults//$'\n'/,}
fi
[[ "$blacklist" =~ ^([a-z0-9_]+(,[a-z0-9_]+)*)?$ && ",$blacklist," != *,wifi,* ]]
expected="${blacklist:+$blacklist,}wifi"
printf 'wifi_radio_before=%s\nhide_slots_before=%s\nhide_slots_expected=%s\n' \
    "$wifi_before" "$blacklist" "$expected" > "$output/systemui-preflight.log"

demo_wifi show > "$output/systemui-network-show.log"
wait_wifi_view V "$output/systemui-wifi-shown.log"
screenshot systemui-wifi-shown
guest settings --user 0 put secure icon_blacklist "$expected"
demo_wifi hide > "$output/systemui-network-hide.log"
wait_wifi_view G "$output/systemui-wifi-hidden-first.log"
screenshot systemui-wifi-hidden-first
sleep 1
wait_wifi_view G "$output/systemui-wifi-hidden-repeat.log"
screenshot systemui-wifi-hidden-repeat

wifi_after=$(guest settings get global wifi_on | tr -d '\r')
applied=$(guest settings --user 0 get secure icon_blacklist | tr -d '\r')
printf 'wifi_radio_after=%s\nhide_slots_applied=%s\n' "$wifi_after" "$applied" >> "$output/systemui-preflight.log"
[[ "$wifi_after" == "$wifi_before" && "$applied" == "$expected" ]]
guest 'dumpsys -T 1500 window displays | grep -m1 "InsetsSource.*type=statusBars"' \
    > "$output/systemui-preflight-insets.log"
grep -Fq 'type=statusBars frame=[0,0][1080,128] visible=true' "$output/systemui-preflight-insets.log"

# Check only the status-bar scanlines here. Save and fingerprint each full original PNG.
python3 - "$output" <<'PY' 2>&1 | tee -a "$output/systemui-preflight.log"
from hashlib import sha256
from pathlib import Path
import sys

from PIL import Image

folder = Path(sys.argv[1])
names = ["systemui-wifi-shown", "systemui-wifi-hidden-first", "systemui-wifi-hidden-repeat"]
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
shown, first, repeat = frames
if first != repeat:
    raise SystemExit("Original status-bar scanlines differ between the two hidden samples")
if not any(shown[row + 610 * 3:row + stride] != first[row + 610 * 3:row + stride]
           for row in range(0, len(first), stride)):
    raise SystemExit("The SystemUI icon group did not change after hiding the visible Wi-Fi control")
PY
