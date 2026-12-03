"""Classify the redraw-only, pre-input ADB failure before an owned reboot."""

import json
import os
from pathlib import Path
import re
from shlex import quote
import subprocess
import sys
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from android_drawer_retry import DEVICE, THREADTIME, TRIALS, exact_junit, recorded_disconnect
from android_input_snapshot import PREFIX

RECORDER_FILES = {"display.png", "ready.png", "recorder-adb.log", "recorder-process.json"}
WINDOW_SNAPSHOT_FILES = {"before.png", "density.log", "trial.json", "windows-before.log"}
BUFFERED_WINDOW_FILES = (WINDOW_SNAPSHOT_FILES - {"windows-before.log"}) | {"windows-before-guest-cleanup.log"}
INPUT_FAILURE = "- drawer-cancel input collection failed ("
WINDOW_PULL_FAILURE = re.compile(
    re.escape(INPUT_FAILURE + "Command '['adb', '-s', 'emulator-5554', 'pull', '")
    + re.escape(PREFIX) + r"([0-9A-Za-z]{8})', '(/[^'\n]{1,1024})"
    + re.escape("']' returned non-zero exit status 1.)")
)
WINDOW_SNAPSHOT_FAILURE = (
    "- drawer-cancel input collection failed (Command '['adb', '-s', 'emulator-5554', "
    "'shell', 'dumpsys', 'input']' returned non-zero exit status 255.)"
)
SESSION_FILES = {"injector.apk", "injector.apk.idsig", "install.log", "native-test.log", "native-test.xml", "report.md"}
FILTERS = (
    "NshDrawerRecovery:I NshDrawerRedraw:I AndroidRuntime:E DEBUG:E libc:F ActivityManager:I ActivityTaskManager:I "
    "nsh:V RustStdoutStderr:V am_proc_died:I am_kill:I am_crash:I am_anr:I lmkd:I adbd:I '*:S'"
)
JOURNAL_LIMIT = 262144
BOOT_ID = re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
OFFLINE_STATE = re.compile(r"(?:(?:adb|error): )?(?:offline|device offline|device disconnected|device 'emulator-5554' not found)")


def failed_buffered_window(root, cancel, report):
    failures = [line for line in report if line.startswith(INPUT_FAILURE)]
    match = WINDOW_PULL_FAILURE.fullmatch(failures[0]) if len(failures) == 1 else None
    if match is None:
        return False
    expected = ("target", "ui-motion", "android", "drawer-cancel-probe", root.name, cancel.name,
                "windows-before.log.partial")
    parts = Path(match[2]).parts
    if parts[-len(expected):] != expected or ".." in parts:
        return False
    cleanup = subprocess.CalledProcessError(
        1, ["adb", "-s", DEVICE, "shell", "-T", "rm", "-f", "--", PREFIX + match[1]],
    )
    return (cancel / "windows-before-guest-cleanup.log").read_text() == f"{cleanup}\n"


def offline_attempt(output, *, standalone=False, allow_buffered=False):
    root, = (output / "drawer-cancel-probe").glob("run-*")
    cancel = root / TRIALS[0]
    files = {path.name for path in cancel.iterdir()}
    region, = (name for name in files if re.fullmatch(r"region_(?:-?[0-9]+_){5}-?[0-9]+\.png", name))
    early = RECORDER_FILES | {region}
    report = (root / "report.md").read_text().splitlines()
    first_failure = "the host left"
    ready = (cancel / "ready.png").read_bytes()
    direct_snapshot = files == early | WINDOW_SNAPSHOT_FILES
    buffered_snapshot = allow_buffered and files == early | BUFFERED_WINDOW_FILES
    if standalone and (direct_snapshot or buffered_snapshot):
        # The exact buffered failure leaves neither a partial nor a promoted
        # local dump. Both shapes still need an independent same-boot journal.
        first_failure = "no host that takes test steps is connected"
        trial = json.loads((cancel / "trial.json").read_text())
        if direct_snapshot:
            snapshot_failed = (WINDOW_SNAPSHOT_FAILURE in report
                               and len((cancel / "windows-before.log").read_bytes()) == 4096)
        else:
            snapshot_failed = failed_buffered_window(root, cancel, report)
        failure_matches = (
            "Fixture `variant_drawer_swipe_handle` · standalone app window" in report
            and snapshot_failed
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
        and (not buffered_snapshot or re.fullmatch(r"/sdcard/nsh-baseline-[1-9][0-9]{0,9}-drawer-cancel\.mp4",
                                                  receipt["remote_path"]) is not None)
        and re.search(r"(?m)^adb: error: failed to get feature set: device offline\s*$",
                      (cancel / "recorder-adb.log").read_text()) is not None
    )


def guest_continuity(log, nonce):
    if not log.endswith("\n") or len(log.encode()) >= JOURNAL_LIMIT:
        return False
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


def journal_command(path):
    # Stock logcat line-flushes stdout, but buffers -f files. Toybox head
    # writes received bytes directly and stops at the hard evidence limit.
    fresh = " && ".join(f"test ! -e {quote(name)} && test ! -L {quote(name)}"
                        for name in (path, path + ".1", path + ".stderr"))
    pipeline = (f"logcat -T 1 -v threadtime -b crash -b events -b main -b system -s {FILTERS} "
                f"| head -c {JOURNAL_LIMIT} > {quote(path)}")
    return (f'umask 077; test "$(id -u)" = 0 && {fresh} || exit 1; '
            f"nohup timeout 1440 sh -c {quote(pipeline)} </dev/null >/dev/null 2>{quote(path + '.stderr')} &")


def healthy_journal(path):
    journal, rotated, errors = (quote(name) for name in (path, path + ".1", path + ".stderr"))
    return (f"test -f {journal} && test ! -L {journal} && test ! -e {rotated} && test ! -L {rotated} && "
            f"test -f {errors} && test ! -L {errors} && test ! -s {errors} && "
            f'test "$(wc -c < {journal})" -lt {JOURNAL_LIMIT}')


def start(device, output, nonce):
    path = guest_path(nonce)
    boot = adb(device, "shell", "cat", "/proc/sys/kernel/random/boot_id").strip()
    if not BOOT_ID.fullmatch(boot):
        raise ValueError("Missing Drawer guest boot identity")
    (output / "redraw-guest-boot.txt").write_text(boot + "\n")
    # A background compound command can retain the ADB shell streams.
    adb(device, "shell", "-T", journal_command(path))
    health = healthy_journal(path)
    adb(device, "shell", "-T", f"{health} || (sleep 1; {health})")
    adb(device, "shell", "log", "-p", "i", "-t", "NshDrawerRecovery", f"begin:{nonce}")
    begin = f"grep -E ' NshDrawerRecovery:[[:space:]]+begin:{nonce}$' {quote(path)}"
    receipt = adb(device, "shell", "-T", f"set -e; {begin} || (sleep 1; {begin}); {health}")
    row = THREADTIME.fullmatch(receipt.rstrip("\n"))
    if not row or row[3].strip() != "NshDrawerRecovery" or row[4] != f"begin:{nonce}":
        raise ValueError("Missing exact Drawer guest journal begin receipt")
    (output / "redraw-guest-begin.log").write_text(receipt)
    return True


def recover(device, output, nonce, *, standalone=False, allow_buffered=False):
    path = guest_path(nonce)
    if (output / "first-attempt").exists() or not offline_attempt(
        output, standalone=standalone, allow_buffered=allow_buffered,
    ):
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
    health = healthy_journal(path)
    end = f"grep -E -q ' NshDrawerRecovery:[[:space:]]+end:{nonce}$' {quote(path)}"
    log = adb(device, "shell", "-T", f"set -e; {health} || exit 1; {end} || (sleep 1; {end}); "
              f"{health} || exit 1; cat {quote(path)}; {health}")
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
            standalone = probe == "drawer-cancel-standalone-probe"
            allow_buffered = (
                standalone and os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
                and os.environ.get("GITHUB_REF") == "refs/heads/main"
                and os.environ.get("GITHUB_WORKFLOW_REF")
                == "csdog/nsh-foundation/.github/workflows/ui-baseline.yml@refs/heads/main"
            )
            result = recover(device, Path(directory), nonce, standalone=standalone, allow_buffered=allow_buffered)
    except (OSError, ValueError, KeyError, TypeError, ElementTree.ParseError, subprocess.SubprocessError) as error:
        print(f"Drawer {action} evidence unavailable ({error})", file=sys.stderr)
        result = False
    raise SystemExit(not result)
