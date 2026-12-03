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
PAIR_TRIALS = ("lift", "foreground-pan")
CANCEL_ARM = b"original ordinary lift archived"
FOREGROUND_ENV = "SIMCTL_CHILD_NSH_IOS_FOREGROUND_PAN"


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


def reap_owned_group(child):
    try:
        os.killpg(child.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    child.wait(timeout=5)


def run_owned(command, seconds, **kwargs):
    child = subprocess.Popen(command, start_new_session=True, **kwargs)
    try:
        return child.wait(timeout=seconds), False
    except subprocess.TimeoutExpired:
        # The leader can exit at the deadline while its children still hold the capture files.
        reap_owned_group(child)
        return 124, True
    except BaseException:
        if child.poll() is None:
            reap_owned_group(child)
        raise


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


def verify_direct_bootstatus(receipts, udid):
    """Require the private selector's real bootstatus before any install or launch."""
    with receipts.open("rb") as stream:
        raw = stream.read(8193)
    if len(raw) > 8192 or not raw.endswith(b"\n"):
        raise ValueError("Private selector did not retain complete startup receipts")
    rows = [json.loads(line) for line in raw.splitlines()]
    if len(rows) < 2:
        raise ValueError("Private selector did not record bootstatus")
    before, after = rows[:2]
    if (any(row["udid"] != udid or row["operation"] != "bootstatus" for row in (before, after))
            or before["outcome"] != "started" or before["timeout_s"] != LIMITS["bootstatus"]
            or after["outcome"] != "finished" or after["exit"] != 0
            or not before["monotonic_s"] < after["monotonic_s"]
            or any(row["operation"] in ("boot", "list", "bootstatus") for row in rows[2:])):
        raise ValueError("Private selector did not finish one exact bootstatus before launch")


def paired_launches(receipts, udid):
    """Check the owned install and completed launches before either trial can start."""
    with receipts.open("rb") as stream:
        raw = stream.read(8193)
    if len(raw) > 8192 or not raw.endswith(b"\n"):
        raise ValueError("The paired startup receipts are incomplete")
    rows = [json.loads(line) for line in raw.splitlines()]
    startup = [row for row in rows if row["operation"] in ("install", "launch")]
    expected = [("install", None), *(("launch", trial) for trial in PAIR_TRIALS)]
    if not startup or len(startup) % 2 or len(startup) > len(expected) * 2:
        raise ValueError("The paired witness requires one install and two ordered launches")
    for (begin, end), (operation_name, trial) in zip(zip(startup[::2], startup[1::2]), expected):
        if (any(row["udid"] != udid or row["operation"] != operation_name or row.get("trial") != trial
                for row in (begin, end))
                or begin["outcome"] != "started" or end["outcome"] != "finished" or end["exit"] != 0
                or not begin["monotonic_s"] < end["monotonic_s"]):
            raise ValueError("The paired startup receipt does not bind a successful owned command")
    return PAIR_TRIALS[:len(startup) // 2 - 1]


def authorize_paired_launch(receipts, udid, permit):
    launches = paired_launches(receipts, udid)
    if not launches and not permit.exists() and not permit.is_symlink():
        return PAIR_TRIALS[0]
    if (launches == PAIR_TRIALS[:1] and not permit.is_symlink()
            and permit.is_file() and permit.stat().st_size == len(CANCEL_ARM)
            and permit.read_bytes() == CANCEL_ARM):
        permit.unlink()
        return PAIR_TRIALS[1]
    raise ValueError("The owned foreground launch lacks its one-use ordinary lift permit")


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
    details = {}
    permit = os.environ.get("NSH_IOS_CANCEL_ARM")
    if name == "launch" and permit:
        # Only this exact launch can restore the otherwise cleared flag.
        os.environ.pop(FOREGROUND_ENV, None)
        details["trial"] = authorize_paired_launch(path, udid, Path(permit))
        if details["trial"] == PAIR_TRIALS[1]:
            os.environ[FOREGROUND_ENV] = "1"
    record(path, udid, name, "started", timeout_s=limit, **details)
    status, timed_out = run_owned(command, limit)
    record(path, udid, name, "timed-out" if timed_out else "finished", exit=status, **details)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
