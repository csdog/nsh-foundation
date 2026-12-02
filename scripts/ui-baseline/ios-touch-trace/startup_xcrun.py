#!/usr/bin/env python3
"""Bound only the foreground diagnostic's exact simulator startup calls."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

REAL_XCRUN = "/usr/bin/xcrun"
BUNDLE_ID = "com.longbridge.nsh.host"
LIMITS = {"list": 25, "boot": 45, "bootstatus": 150, "install": 70, "launch": 45, "appearance": 20}
PRELAUNCH = ("list", "boot", "bootstatus", "install")


def operation(args, udid, bundle):
    if args == ["simctl", "list", "devices", "available", "--json"]:
        return "list"
    if args == ["simctl", "boot", udid]:
        return "boot"
    if args == ["simctl", "bootstatus", udid, "-b"]:
        return "bootstatus"
    if len(args) == 4 and args[:3] == ["simctl", "install", udid] and Path(args[3]).resolve() == bundle:
        return "install"
    if (len(args) == 9 and args[:6] == ["simctl", "launch", "--terminate-running-process", udid,
                                         BUNDLE_ID, "--dev-server"]
            and args[7] == "--data-dir"):
        return "launch"
    if args in (["simctl", "ui", udid, "appearance"], ["simctl", "ui", udid, "appearance", "light"]):
        return "appearance"
    return None


def run_owned(command, seconds):
    child = subprocess.Popen(command, start_new_session=True)
    try:
        return child.wait(timeout=seconds), False
    except subprocess.TimeoutExpired:
        return 124, True
    finally:
        if child.poll() is None:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.wait(timeout=5)


def record(path, udid, name, outcome, **receipt):
    with path.open("a") as log:
        log.write(json.dumps({"udid": udid, "operation": name, "outcome": outcome,
                              "monotonic_s": time.monotonic(), **receipt}) + "\n")


def retryable(receipts, udid, trial):
    """A warm retry is allowed only for a completed pre-launch timeout."""
    if (trial.pid is not None or trial.recorder is not None or trial.geometry or trial.record_marker.exists()
            or trial.finalize_marker.exists() or any(trial.folder.iterdir())):
        return False
    if not receipts.is_file() or receipts.stat().st_size > 8192:
        return False
    raw = receipts.read_bytes()
    if not raw.endswith(b"\n"):
        return False
    try:
        rows = [json.loads(line) for line in raw.splitlines()]
        names = [row["operation"] for row in rows[::2]]
        sequences = (PRELAUNCH, ("list", "bootstatus", "install"))
        if (not names or len(rows) != 2 * len(names)
                or not any(tuple(names) == sequence[:len(names)] for sequence in sequences)):
            return False
        for index, (begin, end) in enumerate(zip(rows[::2], rows[1::2])):
            if (begin["udid"] != udid or end["udid"] != udid or begin["operation"] != end["operation"]
                    or begin["outcome"] != "started" or begin["monotonic_s"] >= end["monotonic_s"]):
                return False
            if index < len(names) - 1 and (end["outcome"] != "finished" or end["exit"] != 0):
                return False
        begin, end = rows[-2:]
        limit = LIMITS[names[-1]]
        return (end["outcome"] == "timed-out" and end["exit"] == 124 and begin["timeout_s"] == limit
                and end["monotonic_s"] - begin["monotonic_s"] >= limit)
    except (KeyError, TypeError, ValueError):
        return False


def main():
    args = sys.argv[1:]
    command = [REAL_XCRUN, *args]
    udid = os.environ.get("NSH_IOS_STARTUP_UDID")
    bundle = os.environ.get("NSH_IOS_STARTUP_BUNDLE")
    receipts = os.environ.get("NSH_IOS_STARTUP_RECEIPTS")
    name = operation(args, udid, Path(bundle)) if udid and bundle and receipts else None
    if name is None:
        os.execv(REAL_XCRUN, command)

    def interrupt(signum, _frame):
        raise SystemExit(128 + signum)

    signal.signal(signal.SIGTERM, interrupt)
    limit = LIMITS[name]
    path = Path(receipts)
    record(path, udid, name, "started", timeout_s=limit)
    status, timed_out = run_owned(command, limit)
    record(path, udid, name, "timed-out" if timed_out else "finished", exit=status)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
