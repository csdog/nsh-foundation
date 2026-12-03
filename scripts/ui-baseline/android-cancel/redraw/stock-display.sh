#!/usr/bin/env bash
set -euo pipefail

device="$1"
output="$2"
ref=${GITHUB_REF:-}
recovery_ref=refs/heads/baseline-android-drawer-owned-recovery
[[ "$device" == emulator-5554 && "${GITHUB_EVENT_NAME:-}" == workflow_dispatch &&
   ("$ref" == refs/heads/main || "$ref" == refs/heads/baseline-android-drawer-standalone ||
    ("$ref" == "$recovery_ref" && "${MOTION_CASE:-}" == drawer-cancel-owned-recovery &&
     "${RUNNER_ENVIRONMENT:-}" == github-hosted)) &&
   "${GITHUB_WORKFLOW_REF:-}" == "csdog/nsh-foundation/.github/workflows/ui-baseline.yml@$ref" ]]
adb_device=(adb -s "$device")
profile=com.android.internal.emulation.pixel_6

guest() {
    timeout 8 "${adb_device[@]}" shell "$@"
}

# Read the provider's cached values without waiting for the probe. A complete
# sample must end strictly before the overlay request on the same guest boot.
# An already-enabled overlay, equal timestamps, or overlap gives no ordering.
sample_cache() {
    local file="$1"
    {
        timeout --kill-after=0.1s 0.65s "${adb_device[@]}" shell '
            printf "cache_sample_started_uptime="; cat /proc/uptime
            printf "cache_sample_boot_id="; cat /proc/sys/kernel/random/boot_id
            dumpsys -T 350 activity service com.android.systemui/.SystemUIService StatusBarInsetsProvider
            status=$?
            printf "cache_sample_ended_uptime="; cat /proc/uptime
            exit "$status"
        ' || printf 'cache_sample_exit=%s\n' "$?"
    } > "$file" 2>&1
}

overlays="$output/display-overlays.log"
sample_cache "$output/display-cache-before-overlay.log" &
guest cmd overlay list --user 0 android > "$overlays"
if ! grep -Fxq "[x] $profile" "$overlays"; then
    grep -Fxq "[ ] $profile" "$overlays"
    guest "printf 'overlay_request_boot_id='; cat /proc/sys/kernel/random/boot_id
        printf 'overlay_request_started_uptime='; cat /proc/uptime
        cmd overlay enable-exclusive --category --user 0 $profile
        status=\$?
        printf 'overlay_request_ended_uptime='; cat /proc/uptime
        exit \$status" | tee "$output/display-overlay-request.log"
    guest cmd overlay list --user 0 android > "$overlays"
else
    printf '%s\n' 'overlay_already_enabled=true' > "$output/display-overlay-request.log"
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
sampled_stock_geometry=false
for attempt in {1..15}; do
    if read_geometry "$output/display-geometry.log"; then
        if ! "$sampled_stock_geometry"; then
            cp "$output/display-geometry.log" "$output/display-cache-first-stock-window.log" || true
            sample_cache "$output/display-cache-first-stock-geometry.log" &
            sampled_stock_geometry=true
        fi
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
