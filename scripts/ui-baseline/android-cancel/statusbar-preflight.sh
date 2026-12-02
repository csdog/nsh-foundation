#!/usr/bin/env bash
set -euo pipefail

device="$1"
output="$2"
[[ "$device" == emulator-5554 ]]
[[ "$GITHUB_EVENT_NAME" == workflow_dispatch && "$GITHUB_REF" == refs/heads/baseline-android-drawer-statusbar-preflight ]]
adb_device=(adb -s "$device")
package_prefix=com.android.internal.display.cutout.emulation

guest() {
    timeout 8 "${adb_device[@]}" shell "$@"
}

snapshot() {
    local stage="$1"
    {
        guest getprop ro.build.fingerprint || return 1
        guest wm size || return 1
        guest wm density || return 1
        guest cmd overlay list --user 0 android || return 1
        guest cmd overlay lookup --verbose --user 0 android android:dimen/status_bar_height_default || return 1
        guest 'dumpsys -T 1500 display | grep -E "DisplayDeviceInfo\{|mBaseDisplayInfo|mOverrideDisplayInfo|DisplayCutout|[Dd]isplayCutout"' || return 1
        guest 'dumpsys -T 1500 window displays | grep -E "mDisplayFrames|InsetsSource.*type=statusBars|mDisplayCutout"' || return 1
    } > "$output/$stage.txt"
    grep -F 'Physical size: 1080x2400' "$output/$stage.txt" || return 1
    grep -F 'Physical density: 420' "$output/$stage.txt" || return 1
    grep -m1 -E 'type=statusBars.*frame=' "$output/$stage.txt"
}

"$ANDROID_HOME/emulator/emulator" -version > "$output/emulator-version.txt"
cp "$ANDROID_HOME/system-images/android-35/google_apis/x86_64/source.properties" "$output/image-revision.txt"
snapshot stock
for candidate in tall noCutout; do
    overlay="$package_prefix.$candidate"
    grep -F "$overlay" "$output/stock.txt"
    guest cmd overlay enable-exclusive --category --user 0 "$overlay" > "$output/$candidate-enable.txt"
    verified=false
    for attempt in {1..12}; do
        if snapshot "$candidate" && grep -F "[x] $overlay" "$output/$candidate.txt"; then
            verified=true
            break
        fi
        sleep 1
    done
    "$verified"
done
