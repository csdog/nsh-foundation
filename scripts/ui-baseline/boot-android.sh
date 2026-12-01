#!/usr/bin/env bash
set -euo pipefail

log="$RUNNER_TEMP/nsh-emulator.log"
pid_file="$RUNNER_TEMP/nsh-emulator.pid"

emulator_running() {
  local state
  read -r state <<< "$(ps -o stat= -p "$1" 2>/dev/null || true)"
  [[ -n "$state" && "$state" != Z* ]]
}

if [[ "${1:-}" == --stop ]]; then
  read -r emulator_pid < "$pid_file"
  [[ "$emulator_pid" =~ ^[1-9][0-9]*$ ]]
  timeout 5 adb -s emulator-5554 emu kill || true
  if ! emulator_running "$emulator_pid"; then exit 0; fi
  case "$(ps -o comm= -p "$emulator_pid")" in
    emulator*|qemu-system-*) ;;
    '') exit 0 ;;
    *) echo '::error::The saved Android emulator PID belongs to a different process.'; exit 1 ;;
  esac
  kill "$emulator_pid" 2>/dev/null || true
  for ((elapsed=0; elapsed<20; elapsed++)); do
    if ! emulator_running "$emulator_pid"; then exit 0; fi
    sleep 1
  done
  kill -KILL "$emulator_pid" 2>/dev/null || true
  for ((elapsed=0; elapsed<5; elapsed++)); do
    if ! emulator_running "$emulator_pid"; then exit 0; fi
    sleep 1
  done
  echo '::error::The previous Android emulator is still running after shutdown.'
  exit 1
fi

"$ANDROID_HOME/emulator/emulator" -avd nsh-baseline -port 5554 -no-window -no-audio \
  -no-snapshot -no-boot-anim -gpu swiftshader_indirect \
  > "$log" 2>&1 &
emulator_pid=$!
echo "$emulator_pid" > "$pid_file"
for ((elapsed=0; elapsed<300; elapsed+=2)); do
  if ! emulator_running "$emulator_pid"; then break; fi
  if [[ $(adb -s emulator-5554 shell getprop sys.boot_completed 2>/dev/null | tr -d '\r' || true) == 1 ]] &&
    adb -s emulator-5554 shell cmd package path android 2>/dev/null | grep -q '^package:'; then
    adb -s emulator-5554 shell input keyevent 82
    exit 0
  fi
  sleep 2
done
cat "$log"
exit 1
