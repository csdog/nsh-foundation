"""Classify the redraw-only, pre-input ADB failure before an owned reboot."""

import json
from pathlib import Path
import re
import subprocess
import sys
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from android_drawer_retry import DEVICE, THREADTIME, TRIALS, exact_junit, recorded_disconnect

RECORDER_FILES = {"display.png", "ready.png", "recorder-adb.log", "recorder-process.json"}
WINDOW_SNAPSHOT_FILES = {"before.png", "density.log", "trial.json", "windows-before.log"}
WINDOW_SNAPSHOT_FAILURE = (
    "- drawer-cancel input collection failed (Command '['adb', '-s', 'emulator-5554', "
    "'shell', 'dumpsys', 'input']' returned non-zero exit status 255.)"
)
SESSION_FILES = {"injector.apk", "injector.apk.idsig", "install.log", "native-test.log", "native-test.xml", "report.md"}
FILTERS = (
    "NshDrawerRecovery:I NshDrawerRedraw:I AndroidRuntime:E DEBUG:E libc:F ActivityManager:I ActivityTaskManager:I "
    "nsh:V RustStdoutStderr:V am_proc_died:I am_kill:I am_crash:I am_anr:I lmkd:I adbd:I '*:S'"
)
BOOT_ID = re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
OFFLINE_STATE = re.compile(r"(?:(?:adb|error): )?(?:offline|device offline|device disconnected|device 'emulator-5554' not found)")


def offline_attempt(output, *, standalone=False):
    root, = (output / "drawer-cancel-probe").glob("run-*")
    cancel = root / TRIALS[0]
    files = {path.name for path in cancel.iterdir()}
    region, = (name for name in files if re.fullmatch(r"region_(?:-?[0-9]+_){5}-?[0-9]+\.png", name))
    early = RECORDER_FILES | {region}
    report = (root / "report.md").read_text().splitlines()
    first_failure = "the host left"
    ready = (cancel / "ready.png").read_bytes()
    if standalone and files == early | WINDOW_SNAPSHOT_FILES:
        # The archive is from the pre-injection window query. Reboot only after
        # independent guest evidence confirms why both connections were lost.
        first_failure = "no host that takes test steps is connected"
        trial = json.loads((cancel / "trial.json").read_text())
        failure_matches = (
            "Fixture `variant_drawer_swipe_handle` · standalone app window" in report
            and WINDOW_SNAPSHOT_FAILURE in report
            and len((cancel / "windows-before.log").read_bytes()) == 4096
            and (cancel / "before.png").read_bytes() == ready
            and trial["mode"] == "cancel" and trial["display_pixels"] == [1080, 2400]
            and trial["scale"] == 2.625
        )
    else:
        failure_matches = files == early and (
            "- drawer-cancel input collection failed (Native test exited with status 1 before drawer-cancel/before.png)"
            in report
        )
    if (not failure_matches or {path.name for path in root.iterdir()} - (SESSION_FILES | set(TRIALS))
            or any(any((root / trial).iterdir()) for trial in TRIALS[1:])
            or not exact_junit(root / "native-test.xml", first_failure)):
        return False
    receipt = json.loads((cancel / "recorder-process.json").read_text())
    native_log = (root / "native-test.log").read_text()
    return (
        bool(ready) and ready == (cancel / region).read_bytes() and (cancel / "display.png").stat().st_size > 0
        and bool(native_log) and not re.search(r"(?i)panicked at|segmentation fault|fatal signal|SIGSEGV", native_log)
        and receipt["recorder_status_before_stop"] == receipt["recorder_exit_status"] == 255
        and receipt["guest_recorder_pid"] > 1
        and re.search(r"(?m)^adb: error: failed to get feature set: device offline\s*$",
                      (cancel / "recorder-adb.log").read_text()) is not None
    )


def guest_continuity(log, nonce):
    rows = []
    for line in log.splitlines():
        if row := THREADTIME.fullmatch(line):
            rows.append(row)
        elif line and not re.fullmatch(r"-{9} (?:beginning of|switch to) (?:main|system|crash|events)", line):
            return False
    boundaries = [(index, row[4]) for index, row in enumerate(rows) if row[3].strip() == "NshDrawerRecovery"]
    if [value for _, value in boundaries] != [f"begin:{nonce}", f"end:{nonce}"]:
        return False
    section = rows[boundaries[0][0] + 1:boundaries[1][0]]
    if (not section or any(row[3].strip() in {"AndroidRuntime", "am_crash", "am_anr"}
                           or "Fatal signal" in row[4] or "panicked at" in row[4]
                           or ("com.longbridge.nsh.host" in row[4] and ("has died" in row[4] or "Force finishing" in row[4]))
                           for row in rows[boundaries[0][0] + 1:])):
        return False
    return recorded_disconnect("\n".join(row[0] for row in section))


def adb(device, *args, timeout=5):
    return subprocess.run(["adb", "-s", device, *args], capture_output=True, text=True, timeout=timeout, check=True).stdout


def guest_path(nonce):
    if not re.fullmatch(r"[a-f0-9]{32}", nonce):
        raise ValueError("Invalid Drawer recovery nonce")
    return f"/data/local/tmp/nsh-drawer-recovery-{nonce}.log"


def start(device, output, nonce):
    path = guest_path(nonce)
    boot = adb(device, "shell", "cat", "/proc/sys/kernel/random/boot_id").strip()
    if not BOOT_ID.fullmatch(boot):
        raise ValueError("Missing Drawer guest boot identity")
    (output / "redraw-guest-boot.txt").write_text(boot + "\n")
    # A background compound command can retain the ADB shell streams.
    adb(device, "shell", "-T", 'test "$(id -u)" = 0 && '
        f"test ! -e {path} && test ! -L {path} && test ! -e {path}.1 && test ! -L {path}.1 || exit 1; "
        "nohup timeout 1440 logcat -T 1 -v threadtime "
        f"-b crash -b events -b main -b system -f {path} -r 256 -n 1 -s {FILTERS} "
        "</dev/null >/dev/null 2>&1 &")
    adb(device, "shell", f"test -f {path} || (sleep 1; test -f {path})")
    adb(device, "shell", "log", "-p", "i", "-t", "NshDrawerRecovery", f"begin:{nonce}")
    begin = f"grep -E ' NshDrawerRecovery:[[:space:]]+begin:{nonce}$' {path}"
    receipt = adb(device, "shell", f"{begin} || (sleep 1; {begin})")
    row = THREADTIME.fullmatch(receipt.rstrip("\n"))
    if not row or row[3].strip() != "NshDrawerRecovery" or row[4] != f"begin:{nonce}":
        raise ValueError("Missing exact Drawer guest journal begin receipt")
    (output / "redraw-guest-begin.log").write_text(receipt)
    return True


def recover(device, output, nonce, *, standalone=False):
    path = guest_path(nonce)
    if (output / "first-attempt").exists() or not offline_attempt(output, standalone=standalone):
        return False
    state = subprocess.run(["adb", "-s", device, "get-state"], capture_output=True, text=True, timeout=5)
    (output / "redraw-adb-state.log").write_text(state.stdout + state.stderr)
    if not OFFLINE_STATE.fullmatch((state.stdout + state.stderr).strip()):
        return False
    # Read the detached guest journal only if the same transport naturally returns.
    adb(device, "wait-for-device", timeout=12)
    boot = adb(device, "shell", "cat", "/proc/sys/kernel/random/boot_id").strip()
    if not BOOT_ID.fullmatch(boot) or boot != (output / "redraw-guest-boot.txt").read_text().strip():
        return False
    adb(device, "shell", "log", "-p", "i", "-t", "NshDrawerRecovery", f"end:{nonce}")
    log = adb(device, "shell", f"set -e; test ! -e {path}.1; "
              f"grep -q 'end:{nonce}' {path} || (sleep 1; grep -q 'end:{nonce}' {path}); "
              f"test ! -e {path}.1; test $(wc -c < {path}) -lt 262144; cat {path}; test ! -e {path}.1")
    (output / "redraw-guest.log").write_text(log)
    return guest_continuity(log, nonce)


if __name__ == "__main__":
    action, device, directory, nonce, probe = sys.argv[1:]
    if (device != DEVICE or action not in ("start", "recover")
            or probe not in ("drawer-cancel-redraw-probe", "drawer-cancel-standalone-probe")):
        raise SystemExit("Drawer guest observation requires the managed emulator and a Drawer probe")
    try:
        if action == "start":
            result = start(device, Path(directory), nonce)
        else:
            result = recover(device, Path(directory), nonce, standalone=probe == "drawer-cancel-standalone-probe")
    except (OSError, ValueError, KeyError, TypeError, ElementTree.ParseError, subprocess.SubprocessError) as error:
        print(f"Drawer {action} evidence unavailable ({error})", file=sys.stderr)
        result = False
    raise SystemExit(not result)
