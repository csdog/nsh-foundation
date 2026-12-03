"""Verify this job's selected simulator before building the iOS diagnostic host."""
import argparse
import json
import os
from pathlib import Path
import plistlib
import re
import stat
from subprocess import TimeoutExpired
import sys
import time
from xml.parsers.expat import ExpatError

from startup_xcrun import REAL_XCRUN, run_owned


UUID = re.compile(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")
MAX_PLIST = 64 * 1024
DEVICE_SET_PARTS = ("Library", "Developer", "CoreSimulator", "Devices")
DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
HOME_TIMEOUT = 30
HOME_REPROBE_TIMEOUT = 75
PRIMARY_HOME = "simulator-owned-home-primary"
REPROBE_HOME = "simulator-owned-home-reprobe"


def expect(condition, reason):
    if not condition:
        raise ValueError(reason)


def receipt(output, stage, command, *, real_xcrun=False):
    data = json.loads((output / f"{stage}.json").read_bytes())
    expect(data["command"] == [REAL_XCRUN if real_xcrun else "xcrun", "simctl", *command]
           and type(data["exit"]) is int and data["exit"] == 0 and data["timed_out"] is False,
           f"{stage} did not succeed for the exact command")
    return (output / f"{stage}.stdout").read_bytes()


def selected_device(data, selected, state):
    devices = json.loads(data)["devices"]
    matches = [(runtime, dev) for runtime, entries in devices.items() for dev in entries
               if dev["udid"].casefold() == selected["udid"].casefold()]
    expect(len(matches) == 1, "Simulator identity is missing or duplicated")
    runtime, dev = matches[0]
    expect(runtime == selected["runtime"] and dev["state"] == state and dev["isAvailable"] is True,
           f"The exact simulator is not available in the expected {state} state and runtime")
    return dev


def device_properties(canonical_home, udid):
    directory = os.open(canonical_home, DIRECTORY)
    try:
        for component in (*DEVICE_SET_PARTS, udid):
            child = os.open(component, DIRECTORY, dir_fd=directory)
            os.close(directory)
            directory = child
        home = os.stat("data", dir_fd=directory, follow_symlinks=False)
        expect(stat.S_ISDIR(home.st_mode), "The exact simulator data path is not a real directory")
        fd = os.open("device.plist", os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=directory)
        with os.fdopen(fd, "rb") as file:
            expect(stat.S_ISREG(os.fstat(file.fileno()).st_mode), "device.plist is not a regular file")
            data = file.read(MAX_PLIST + 1)
    finally:
        os.close(directory)
    expect(0 < len(data) <= MAX_PLIST, "device.plist is bounded and nonempty")
    return data


def verify_boot(output, host_home):
    selected = json.loads((output / "simulator-selection.json").read_bytes())
    udid = selected["udid"]
    expect(UUID.fullmatch(udid) and selected["initial_state"] == "Shutdown",
           "Expected an identified simulator the job selected in Shutdown")
    initial = selected_device(
        receipt(output, "simulator-list", ["list", "-j", "devices", "available"]), selected, "Shutdown")
    name, requested = initial["name"], selected["device"]
    expect(isinstance(name, str) and bool(name)
           and (requested == name or requested == udid),
           "The requested simulator does not match the Shutdown inventory name or UUID")
    selected = dict(selected, device=name)
    receipt(output, "simulator-boot", ["boot", udid])
    boot = receipt(output, "simulator-bootstatus", ["bootstatus", udid, "-b"]).decode()
    header = f'Monitoring boot status for {selected["device"]} ({udid}).'
    expect(boot.startswith(header + "\n") and boot.rstrip().endswith("\tFinished")
           and "isTerminal=YES" in boot, "Exact simulator bootstatus did not report terminal Finished")

    canonical_home = host_home.resolve(strict=True)
    # macOS can expose the trusted host home through /var as well as /private/var.
    homes = {str(anchor.joinpath(*DEVICE_SET_PARTS, udid, "data"))
             for anchor in (host_home, canonical_home)}
    expect(initial["dataPath"] in homes, "The Shutdown inventory belongs to another device set")
    return selected, canonical_home, homes


def verify_booted_properties(canonical_home, selected, evidence):
    raw = device_properties(canonical_home, selected["udid"])
    evidence.write_bytes(raw)
    properties = plistlib.loads(raw)
    expect(properties["UDID"] == selected["udid"] and properties["name"] == selected["device"]
           and properties["runtime"] == selected["runtime"]
           and type(properties["state"]) is int and properties["state"] == 3,
           "The original device.plist does not attest the expected Booted simulator")


def verify(output, host_home, *, nsh_inventory=False, home_stage="simulator-owned-home"):
    selected, canonical_home, homes = verify_boot(output, host_home)
    udid = selected["udid"]
    home = receipt(output, home_stage, ["getenv", udid, "HOME"], real_xcrun=home_stage != "simulator-owned-home")
    expect(home in {(path + "\n").encode() for path in homes}
           and not (output / f"{home_stage}.stderr").read_bytes(),
           "Direct simulator HOME does not identify the original device data directory")
    plist_name = ("simulator-owned-device.plist" if home_stage == "simulator-owned-home"
                  else f"{home_stage}.plist")
    verify_booted_properties(canonical_home, selected, output / plist_name)
    if nsh_inventory:
        data = receipt(output, "simulator-nsh-inventory", ["list", "devices", "available", "--json"])
        booted = selected_device(data, selected, "Booted")
        expect(booted["name"] == selected["device"], "The exact simulator name changed before NSH startup")
        expect(booted["dataPath"] in homes, "The Booted inventory belongs to another device set")
    return selected


def capture_home_probe(output, stage, udid, limit):
    """Record the exact owned getenv command and report a full-length deadline expiry."""
    command = [REAL_XCRUN, "simctl", "getenv", udid, "HOME"]
    started = time.monotonic()
    cleanup_timed_out = False
    with (output / f"{stage}.stdout").open("xb") as stdout, (output / f"{stage}.stderr").open("xb") as stderr:
        try:
            status, timed_out = run_owned(command, limit, stdout=stdout, stderr=stderr)
        except TimeoutExpired:
            # run_owned only lets this escape when the killed process group cannot be reaped.
            status, timed_out, cleanup_timed_out = None, True, True
        except OSError as error:
            stderr.write(f"{error}\n".encode())
            status, timed_out = 1, False
    elapsed = time.monotonic() - started
    with (output / f"{stage}.json").open("x") as evidence:
        json.dump({"command": command, "elapsed_seconds": round(elapsed, 3),
                   "timeout_seconds": limit, "timed_out": timed_out,
                   "cleanup_timed_out": cleanup_timed_out, "exit": status}, evidence)
        evidence.write("\n")
    return status == 124 and timed_out is True and elapsed >= limit


def capture_owned_home(output, host_home):
    selected, _, _ = verify_boot(output, host_home)
    udid = selected["udid"]
    stage = PRIMARY_HOME
    if (capture_home_probe(output, stage, udid, HOME_TIMEOUT)
            and (output / f"{stage}.stdout").stat().st_size == 0
            and (output / f"{stage}.stderr").stat().st_size == 0):
        current, canonical_home, _ = verify_boot(output, host_home)
        expect(current == selected, "The selected simulator changed before the HOME re-probe")
        verify_booted_properties(canonical_home, current, output / "simulator-device-before-home-reprobe.plist")
        print(f"Re-probing the same booted simulator HOME once after {HOME_TIMEOUT}s without output", file=sys.stderr)
        stage = REPROBE_HOME
        capture_home_probe(output, stage, udid, HOME_REPROBE_TIMEOUT)
    proof = verify(output, host_home, home_stage=stage)
    expect(proof == selected, "The selected simulator changed during the HOME probe")


def prove_live_uuid(output: Path, expected: str) -> str:
    """Recheck the admitted booted device immediately before the private CLI launch."""
    stage = "simulator-direct-home"
    expect(UUID.fullmatch(expected), "Invalid explicit device UUID for direct selection")
    selected = json.loads((output / "simulator-selection.json").read_bytes())
    expect(selected["udid"] == expected, "The foreground witness requested another simulator")
    capture_home_probe(output, stage, expected, HOME_TIMEOUT)
    proof = verify(output, Path.home(), home_stage=stage)
    return proof["udid"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--nsh-inventory", action="store_true", help="Also verify the exact NSH prebuild query")
    mode.add_argument("--capture-home", action="store_true", help="Capture and verify HOME on the owned diagnostic device")
    args = parser.parse_args()
    try:
        if args.capture_home:
            capture_owned_home(args.output, Path.home())
        else:
            verify(args.output, Path.home(), nsh_inventory=args.nsh_inventory)
    except (OSError, ValueError, KeyError, TypeError, plistlib.InvalidFileException, ExpatError) as error:
        sys.exit(f"iOS simulator readiness: {error}")


if __name__ == "__main__":
    main()
