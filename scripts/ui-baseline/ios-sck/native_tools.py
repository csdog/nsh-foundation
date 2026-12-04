#!/usr/bin/env python3
"""Record bounded stock iOS test tool stages without archiving command arguments."""

import json
import os
from pathlib import Path
import select
import signal
import subprocess
import sys
from time import monotonic_ns, sleep


TOOLS = {"open": "/usr/bin/open", "codesign": "/usr/bin/codesign", "xcrun": "/usr/bin/xcrun"}
HOST = "com.longbridge.nsh.host"
TIMELINE = "native-tool-timeline.jsonl"
MAX_TIMELINE = 16_384
DEADLINES = {
    "device-list": 25,
    "device-boot": 30,
    "device-bootstatus": 150,
    "simulator-open": 25,
    "host-sign": 40,
    "host-install": 70,
    "host-launch": 45,
    "host-terminate": 15,
}


def stage_for(tool, arguments, udid, bundle):
    if tool == "open":
        if arguments == ["-g", "-b", "com.apple.iphonesimulator"] or (
            len(arguments) == 2 and arguments[0] == "-g"
            and Path(arguments[1]).is_absolute()
            and Path(arguments[1]).parts[-3:] == ("..", "Applications", "DeviceHub.app")
        ):
            return "simulator-open"
    elif tool == "codesign":
        if arguments == ["--force", "--sign", "-", "--timestamp=none", str(bundle)]:
            return "host-sign"
    elif tool == "xcrun":
        if arguments == ["simctl", "list", "devices", "available", "--json"]:
            return "device-list"
        if arguments == ["simctl", "boot", udid]:
            return "device-boot"
        if arguments == ["simctl", "bootstatus", udid, "-b"]:
            return "device-bootstatus"
        if arguments == ["simctl", "install", udid, str(bundle)]:
            return "host-install"
        if (len(arguments) == 9
                and arguments[:6] == ["simctl", "launch", "--terminate-running-process", udid, HOST, "--dev-server"]
                and arguments[7] == "--data-dir"):
            return "host-launch"
        if arguments == ["simctl", "terminate", udid, HOST]:
            return "host-terminate"
    return None


def append(path, tool, stage, status, exit_code=None):
    row = {"tool": tool, "stage": stage, "status": status, "host_ns": monotonic_ns()}
    if exit_code is not None:
        row["exit"] = exit_code
    raw = (json.dumps(row, sort_keys=True) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW)
    with os.fdopen(fd, "ab", buffering=0) as stream:
        if os.fstat(stream.fileno()).st_size + len(raw) > MAX_TIMELINE:
            raise RuntimeError("Native tool timeline exceeded its byte budget")
        stream.write(raw)


def verify_timeline(raw):
    """Require a complete bounded timeline before accepting a passing native probe."""
    required = ("device-list", "device-boot", "device-bootstatus", "host-sign", "host-install", "host-launch")
    stages, previous = [], 0
    if not 0 < len(raw) <= MAX_TIMELINE or not raw.endswith(b"\n"):
        raise ValueError("Incomplete native tool timeline")
    rows = [json.loads(line) for line in raw.splitlines()]
    if not rows or len(rows) % 2:
        raise ValueError("Incomplete native tool timeline")
    for start, finish in zip(rows[::2], rows[1::2]):
        stage = start["stage"]
        tool = {"simulator-open": "open", "host-sign": "codesign"}.get(stage, "xcrun")
        if (start.keys() != {"tool", "stage", "status", "host_ns"}
                or finish.keys() != {"tool", "stage", "status", "host_ns", "exit"}
                or stage not in DEADLINES or finish["stage"] != stage or start["tool"] != tool or finish["tool"] != tool
                or (start["status"], finish["status"]) != ("started", "finished")
                or not all(type(row["host_ns"]) is int for row in (start, finish))
                or not previous < start["host_ns"] < finish["host_ns"]
                or type(finish["exit"]) is not int
                or stage in required and finish["exit"] != 0):
            raise ValueError("Invalid original native tool timeline")
        previous = finish["host_ns"]
        if stage in required:
            stages.append(stage)
    if tuple(stages) != required:
        raise ValueError("The native timeline is missing an ordered stock iOS tool stage")


def run_tool(executable, tool, arguments, stage, timeline, timeout, *, env=None):
    append(timeline, tool, stage, "started")
    try:
        # Inherit the CLI's pipes and process group. Preserve the real tool's stdout,
        # stderr and result for the caller, and keep only stage metadata in the archive.
        result = subprocess.run([executable, *arguments], timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        append(timeline, tool, stage, "timed-out")
        return 124
    except OSError:
        append(timeline, tool, stage, "spawn-failed")
        return 126
    append(timeline, tool, stage, "finished", result.returncode)
    return result.returncode if result.returncode >= 0 else 128 - result.returncode


def stop_owned_group(process):
    # Do not reap the private session leader until after signalling the whole group.
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(process.pid, sig)
        except ProcessLookupError:
            break
        if sig == signal.SIGTERM:
            sleep(.25)
    process.wait(timeout=2)


def run_cli(argv, work, env, timeout):
    def interrupt(_sig, _frame):
        raise InterruptedError("Native stock test interrupted")

    previous = signal.signal(signal.SIGTERM, interrupt)
    try:
        command = [sys.executable, "-B", str(Path(__file__).resolve()), "--supervise", *argv]
        with subprocess.Popen(command, cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, start_new_session=True) as process:
            try:
                readable, _, _ = select.select([process.stdout], [], [], timeout)
                if not readable:
                    return None, "timed-out"
                receipt = process.stdout.readline(16)
                if not receipt.endswith(b"\n"):
                    raise RuntimeError("Native stock test supervisor did not report an exit status")
                return int(receipt), "finished"
            finally:
                signal.signal(signal.SIGTERM, signal.SIG_IGN)
                stop_owned_group(process)
    finally:
        signal.signal(signal.SIGTERM, previous)


def main():
    tool = Path(sys.argv[0]).name
    arguments = sys.argv[1:]
    if tool == Path(__file__).resolve().name and arguments[:1] == ["--supervise"]:
        result = subprocess.run(arguments[1:], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL)
        print(result.returncode, flush=True)
        # Keep the private session leader allocated even if a tool left children.
        signal.pause()
        return 0
    stage = stage_for(tool, arguments, os.environ["NSH_STOCK_OWNED_UUID"], Path(os.environ["NSH_STOCK_HOST_BUNDLE"]))
    timeline = os.environ["NSH_STOCK_TOOL_TIMELINE"]
    if stage is None:
        append(timeline, tool, "unexpected-command", "rejected")
        return 126
    # Limit the shim PATH to subprocesses launched directly by the stock CLI.
    tool_env = {key: value for key, value in os.environ.items() if not key.startswith("NSH_STOCK_")}
    tool_env["PATH"] = os.environ["NSH_STOCK_REAL_PATH"]
    return run_tool(TOOLS[tool], tool, arguments, stage, timeline, DEADLINES[stage], env=tool_env)


if __name__ == "__main__":
    sys.exit(main())
