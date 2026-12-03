#!/usr/bin/env bash
set -euo pipefail

log="$RUNNER_TEMP/nsh-emulator.log"
pid_file="$RUNNER_TEMP/nsh-emulator.pid"

emulator_start_time() {
  local stat
  local -a fields
  read -r stat 2>/dev/null < "/proc/$1/stat" || return 1
  # proc(5) fields 3 (state) and 22 (start time) follow the final ') '.
  read -r -a fields <<< "${stat##*) }"
  [[ "${fields[0]:-}" != Z && -n "${fields[19]:-}" ]] || return 1
  printf '%s\n' "${fields[19]}"
}

emulator_running() {
  local started
  started=$(emulator_start_time "$1") || return 1
  [[ "$started" == "$2" ]]
}

wait_for_emulator_exit() {
  local elapsed
  for ((elapsed=0; elapsed<$3; elapsed++)); do
    if ! emulator_running "$1" "$2"; then return 0; fi
    sleep 1
  done
  ! emulator_running "$1" "$2"
}

if [[ "${1:-}" == --stop ]]; then
  read -r emulator_pid emulator_started < "$pid_file"
  [[ "$emulator_pid" =~ ^[1-9][0-9]*$ && "$emulator_started" =~ ^[0-9]+$ ]]
  timeout 5 adb -s emulator-5554 emu kill || true
  if ! emulator_running "$emulator_pid" "$emulator_started"; then exit 0; fi
  case "$(ps -o comm= -p "$emulator_pid")" in
    emulator*|qemu-system-*) ;;
    '') exit 0 ;;
    *) echo '::error::The saved Android emulator PID belongs to a different process.'; exit 1 ;;
  esac
  if emulator_running "$emulator_pid" "$emulator_started"; then
    kill "$emulator_pid" 2>/dev/null || true
  fi
  if wait_for_emulator_exit "$emulator_pid" "$emulator_started" 20; then exit 0; fi
  if emulator_running "$emulator_pid" "$emulator_started"; then
    kill -KILL "$emulator_pid" 2>/dev/null || true
  fi
  if wait_for_emulator_exit "$emulator_pid" "$emulator_started" 5; then exit 0; fi
  echo '::error::The previous Android emulator is still running after shutdown.'
  exit 1
fi

gpu=swiftshader_indirect
cpu_args=()
fresh_args=()
if [[ "${1:-}" == --sheet-renderer-ab ]]; then
  [[ "$#" == 2 && ("$2" == swiftshader_indirect || "$2" == lavapipe) &&
     "${ANDROID_AVD_HOME:-}" == "$RUNNER_TEMP/nsh-avd" ]]
  gpu="$2"
  cpu_args=(-cores 4)
  fresh_args=(-wipe-data)
  grep -E '^Pkg\.(Revision|BuildId)=' "$ANDROID_HOME/emulator/source.properties"
elif [[ "${1:-}" == --sheet-sched-4vcpu ]]; then
  cpu_args=(-cores 4)
  grep -E '^Pkg\.Revision=' "$ANDROID_HOME/emulator/source.properties"
fi

"$ANDROID_HOME/emulator/emulator" -avd nsh-baseline -port 5554 -no-window -no-audio \
  -no-snapshot -no-boot-anim -gpu "$gpu" "${cpu_args[@]}" "${fresh_args[@]}" \
  > "$log" 2>&1 &
emulator_pid=$!
if ! emulator_started=$(emulator_start_time "$emulator_pid"); then
  cat "$log"
  exit 1
fi
printf '%s %s\n' "$emulator_pid" "$emulator_started" > "$pid_file"
for ((elapsed=0; elapsed<300; elapsed+=2)); do
  if ! emulator_running "$emulator_pid" "$emulator_started"; then break; fi
  if [[ $(adb -s emulator-5554 shell getprop sys.boot_completed 2>/dev/null | tr -d '\r' || true) == 1 ]] &&
    adb -s emulator-5554 shell cmd package path android 2>/dev/null | grep -q '^package:'; then
    if ((${#cpu_args[@]})); then
      online=$(timeout 8 adb -s emulator-5554 shell cat /sys/devices/system/cpu/online | tr -d '\r')
      printf 'guest_online_cpus=%s\n' "$online"
      if [[ "$online" != 0-3 ]]; then
        echo '::error::The Sheet CPU diagnostic requires exactly guest CPUs 0 through 3 online.'
        exit 1
      fi
    fi
    adb -s emulator-5554 shell input keyevent 82
    exit 0
  fi
  sleep 2
done
cat "$log"
exit 1
