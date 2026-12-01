#!/usr/bin/env bash
set -euo pipefail

log="$RUNNER_TEMP/nsh-emulator.log"
"$ANDROID_HOME/emulator/emulator" -avd nsh-baseline -port 5554 -no-window -no-audio \
  -no-snapshot -no-boot-anim -gpu swiftshader_indirect \
  > "$log" 2>&1 &
emulator_pid=$!
echo "$emulator_pid" > "$RUNNER_TEMP/nsh-emulator.pid"
for ((elapsed=0; elapsed<300; elapsed+=2)); do
  if ! kill -0 "$emulator_pid" 2>/dev/null; then break; fi
  if [[ $(adb -s emulator-5554 shell getprop sys.boot_completed 2>/dev/null | tr -d '\r' || true) == 1 ]] &&
    adb -s emulator-5554 shell cmd package path android 2>/dev/null | grep -q '^package:'; then
    adb -s emulator-5554 shell input keyevent 82
    exit 0
  fi
  sleep 2
done
cat "$log"
exit 1
