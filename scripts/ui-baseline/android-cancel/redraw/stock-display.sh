#!/usr/bin/env bash
set -euo pipefail

device="$1"
output="$2"
ref=${GITHUB_REF:-}
density_ref=refs/heads/baseline-android-drawer-density-preflight
restart_ref=refs/heads/baseline-android-drawer-systemui-restart
[[ "$device" == emulator-5554 && "${GITHUB_EVENT_NAME:-}" == workflow_dispatch &&
   ( "$ref" == refs/heads/main ||
     ( "$ref" == "$density_ref" && "${MOTION_CASE:-}" == drawer-cancel-standalone-probe ) ||
     ( "$ref" == "$restart_ref" && "${MOTION_CASE:-}" == drawer-systemui-restart-preflight ) ) &&
   "${GITHUB_WORKFLOW_REF:-}" == "csdog/nsh-foundation/.github/workflows/ui-baseline.yml@$ref" ]]
adb_device=(adb -s "$device")
profile=com.android.internal.emulation.pixel_6

guest() {
    timeout 8 "${adb_device[@]}" shell "$@"
}

overlays="$output/display-overlays.log"
guest cmd overlay list --user 0 android > "$overlays"
if ! grep -Fxq "[x] $profile" "$overlays"; then
    grep -Fxq "[ ] $profile" "$overlays"
    guest cmd overlay enable-exclusive --category --user 0 "$profile"
    guest cmd overlay list --user 0 android > "$overlays"
fi
grep -Fx "[x] $profile" "$overlays"
if grep -E '^\[x\] com\.android\.internal\.display\.cutout\.emulation\.' "$overlays"; then
    echo 'Unexpected custom display cutout configuration' >&2
    exit 1
fi

# Prove the actual stock window geometry before spending time building the app.
read_geometry() {
    local file="$1"
    guest 'dumpsys -T 1500 display | grep -E "^[ ]*(DisplayDeviceInfo|mBaseDisplayInfo=DisplayInfo)[{]\"Built-in Screen\""' > "$file" || return 1
    guest 'dumpsys -T 1500 window displays | grep -m1 "InsetsSource.*type=statusBars"' >> "$file" || return 1
    grep -Fq 'real 1080 x 2400' "$file" &&
        grep -Fq 'Rect(492, 0 - 610, 128)' "$file" &&
        grep -Fq 'type=statusBars frame=[0,0][1080,128] visible=true' "$file"
}
stable=false
for attempt in {1..15}; do
    if read_geometry "$output/display-geometry.log"; then
        sleep 1
        if read_geometry "$output/display-confirmed.log"; then
            stable=true
            break
        fi
    fi
    sleep 1
done
"$stable"
guest wm density | tr -d '\r' | grep -Fx 'Physical density: 420'

# Android SystemUI's supported screenshot mode fixes the clock and icons.
guest settings put global sysui_demo_allowed 1
demo() {
    guest am broadcast -a com.android.systemui.demo -e command "$@"
}
{
    demo enter
    demo clock -e hhmm 0941
    demo battery -e level 100 -e plugged false
    demo network -e airplane hide -e wifi show -e level 4 -e mobile hide
    demo notifications -e visible false
} > "$output/display-demo.log"

enabled=false
for attempt in {1..8}; do
    if guest 'dumpsys -T 1600 activity service com.android.systemui/.SystemUIService DemoModeController | grep -E "isInDemoMode|isDemoModeAllowed"' > "$output/display-demo-state.log" &&
       grep -Eq '^[[:space:]]*isInDemoMode=true$' "$output/display-demo-state.log" &&
       grep -Eq '^[[:space:]]*isDemoModeAllowed=true$' "$output/display-demo-state.log"; then
        enabled=true
        break
    fi
    sleep 1
done
"$enabled"
