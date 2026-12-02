"""Recognize a managed Drawer probe's confirmed disconnect before any input."""

from datetime import datetime
from pathlib import Path
import re
import sys
from xml.etree import ElementTree


DEVICE = "emulator-5554"
HOST = "com.longbridge.nsh.host"
SUITE = ".nsh/ui-baseline-native.test.ts"
TRIALS = ("drawer-cancel", "drawer-cancel-up", "drawer-cancel-no-move")
THREADTIME = re.compile(r"^(\d\d-\d\d \d\d:\d\d:\d\d\.\d+)\s+(\d+)\s+\d+\s+[VDIWEFA]\s+([^:]+):\s+(.*)$")


def exact_junit(path, first_failure="the host left"):
    root = ElementTree.parse(path).getroot()
    if (root.tag != "testsuites" or root.get("name") != "nsh test" or len(root) != 1
            or root[0].tag != "testsuite" or root[0].get("name") != SUITE):
        return False
    suite = root[0]
    counters = {"tests": "3", "failures": "3", "errors": "0", "skipped": "0"}
    if len(suite) != len(TRIALS) or any(node.get(key) != value for node in (root, suite) for key, value in counters.items()):
        return False
    messages = (first_failure, *(["Previous Android Drawer evidence was not archived"] * 2))
    for case, trial, message in zip(suite, TRIALS, messages):
        if (case.tag != "testcase" or case.get("classname") != SUITE or case.get("name") != f"{trial}-light-motion"
                or len(case) != 1 or case[0].tag != "failure" or len(case[0]) or case[0].get("message") != message
                or (case[0].text or "").split("\n", 1)[0] != message):
            return False
    return True


def recorded_disconnect(guest_log):
    rows = [(datetime.strptime(f"2000-{stamp}", "%Y-%m-%d %H:%M:%S.%f"), pid, tag.rstrip(), message)
            for line in guest_log.splitlines() if (parsed := THREADTIME.fullmatch(line))
            for stamp, pid, tag, message in (parsed.groups(),)]
    hosts = {match[1] for _, _, tag, message in rows if tag == "ActivityManager"
             and (match := re.match(rf"Start proc (\d+):{re.escape(HOST)}/", message))}
    if len(hosts) != 1:
        return False
    host, = hosts
    offline = []
    reset = []
    for when, pid, tag, message in rows:
        if ((HOST in message and (tag in {"AndroidRuntime", "DEBUG", "am_crash", "am_anr", "am_proc_died", "am_kill", "lmkd"}
                                or (tag == "ActivityManager" and message.startswith("Killing "))))
                or (pid == host and tag in {"libc", "DEBUG"} and "Fatal signal" in message)
                or (pid == host and tag in {"nsh", "RustStdoutStderr"} and "panicked at" in message)):
            return False
        if tag == "adbd" and re.fullmatch(r"host-\d+: offline", message):
            offline.append(when)
        if (pid == host and tag == "nsh" and message.startswith("nsh_dev::client: dev server connection error:")
                and "Connection reset without closing handshake" in message):
            reset.append(when)
    return any(abs((transport - websocket).total_seconds()) <= 2 for transport in offline for websocket in reset)


def retry_eligible(device, output):
    if device != DEVICE or (output / "first-attempt").exists():
        return False
    state = (output / "drawer-adb-state.log").read_text().strip()
    if not re.fullmatch(r"(?:(?:adb|error): )?(?:offline|device offline|device disconnected|device 'emulator-5554' not found)", state):
        return False
    if (output / "drawer-guest-status.log").read_text().strip() != "0":
        return False
    if not all((output / name).stat().st_size for name in ("drawer-cancel-bootstrap.log", "drawer-emulator.log")):
        return False
    attempt, = (output / "drawer-cancel-probe").glob("run-*")
    if {path.name for path in attempt.iterdir()} - {*TRIALS, "install.log", "injector.apk", "injector.apk.idsig",
                                                    "native-test.log", "native-test.xml", "report.md"}:
        return False
    if any(not (attempt / trial).is_dir() or any((attempt / trial).iterdir()) for trial in TRIALS):
        return False
    report = (attempt / "report.md").read_text()
    return ("- Drawer cancellation setup failed (Native test exited with status 1 before drawer-cancel/ready.png)" in report.splitlines()
            and (attempt / "native-test.log").stat().st_size > 0
            and exact_junit(attempt / "native-test.xml")
            and recorded_disconnect((output / "drawer-guest.log").read_text()))


if __name__ == "__main__":
    device, output = sys.argv[1:]
    try:
        eligible = retry_eligible(device, Path(output))
    except (OSError, ValueError, ElementTree.ParseError) as error:
        print(f"Drawer startup retry unavailable ({error})", file=sys.stderr)
        eligible = False
    if not eligible:
        print("Drawer startup failure is outside the managed transport retry scope", file=sys.stderr)
    raise SystemExit(not eligible)
