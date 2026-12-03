#!/usr/bin/env bash
set -euo pipefail

output=$1
source_sha=$2
pid_file="$RUNNER_TEMP/nsh-emulator.pid"
emulator_log="$RUNNER_TEMP/nsh-emulator.log"
boot=scripts/ui-baseline/boot-android.sh
mkdir -p "$output"
result=0
stop_failed=

for gpu in swiftshader_indirect lavapipe; do
  if bash "$boot" --sheet-renderer-ab "$gpu" 2>&1 | tee "$output/$gpu-boot.log"; then
    python3 -B scripts/ui-baseline/android_host_webm_probe.py \
      --pid-file "$pid_file" --source-sha "$source_sha" --gpu "$gpu" \
      --renderer-log "$emulator_log" --output "$output/$gpu" || result=1
  else
    result=1
  fi
  if [[ -f "$emulator_log" ]]; then
    cp "$emulator_log" "$output/$gpu-emulator.log"
  fi
  # Do not start the next arm until the owned emulator has completely exited.
  if ! bash "$boot" --stop 2>&1 | tee "$output/$gpu-stop.log"; then
    stop_failed=$gpu
    result=1
    break
  fi
  rm -f -- "$pid_file" "$emulator_log"
done

python3 -B - "$output" "$source_sha" "$result" "$stop_failed" <<'PYTHON'
import json
from pathlib import Path
import sys

output = Path(sys.argv[1])
source_sha, failed, stop_failed = sys.argv[2:]
names = ("swiftshader_indirect", "lavapipe")
runs = {}
for name in names:
    path = output / name / "report.json"
    runs[name] = json.loads(path.read_text()) if path.is_file() else {"status": "unverified"}

def comparable_config(report, name):
    argv = report["emulator"]["argv"].copy()
    position = argv.index("-gpu") + 1
    if argv[position] != name:
        return None
    argv[position] = "<GPU>"
    return argv

stock, mesa = runs.values()
status = "unverified"
reason = "At least one renderer arm did not verify capture or activity"
if stop_failed:
    reason = f"Could not verify the managed emulator stopped after the {stop_failed} arm"
    runs[stop_failed]["status"] = "unverified"
elif failed == "0" and all(r["status"] == "host-webm-capability-verified" and r["source_sha"] == source_sha
                         for r in runs.values()):
    config = comparable_config(stock, names[0])
    if (config is not None and config == comparable_config(mesa, names[1])
            and stock["boot_id"] != mesa["boot_id"]
            and stock["android_fingerprint"] == mesa["android_fingerprint"]
            and stock["guest_online_cpus"] == mesa["guest_online_cpus"]
            and stock["renderer"]["build"] == mesa["renderer"]["build"]):
        status = "renderer-ab-verified"
        reason = ("Both captures verified the stock scene on the same managed runner. "
                  "Vulkan changed to Lavapipe, while the Lavapipe arm used ANGLE with SwiftShader for GLES.")
    else:
        reason = "Renderer arm boot, system image, build or launch configuration receipts disagree"
report = {"status": status, "reason": reason, "source_sha": source_sha,
          "arms": {name: {key: run[key] for key in ("status", "renderer", "boot_id", "video", "reason") if key in run}
                   for name, run in runs.items()}}
(output / "comparison.json").write_text(json.dumps(report, indent=2) + "\n")
print(reason)
raise SystemExit(status != "renderer-ab-verified")
PYTHON
