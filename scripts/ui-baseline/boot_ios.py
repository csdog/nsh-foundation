"""Boot one available iOS simulator and print its exact UDID."""
import argparse
import json
import re
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("device", help="Available simulator name or exact UDID")
    name = parser.parse_args().device
    available = subprocess.check_output(["xcrun", "simctl", "list", "-j", "devices", "available"], timeout=20)
    devices = json.loads(available)["devices"]
    matches = []
    for runtime, entries in devices.items():
        match = re.fullmatch(r"com\.apple\.CoreSimulator\.SimRuntime\.iOS-([0-9-]+)", runtime)
        if not match:
            continue
        version = tuple(map(int, match[1].split("-")))
        matches.extend((version, runtime, device["udid"], device["state"]) for device in entries
                       if device["isAvailable"] and name in (device["name"], device["udid"]))
    if not matches:
        parser.error(f"Unavailable iOS simulator: {name}")
    _, runtime, selected, state = max(matches)
    print(runtime, file=sys.stderr)
    if state != "Booted":
        subprocess.run(["xcrun", "simctl", "boot", selected], stdout=sys.stderr, check=True, timeout=30)
    subprocess.run(["xcrun", "simctl", "bootstatus", selected, "-b"], stdout=sys.stderr, check=True, timeout=360)
    print(selected)


if __name__ == "__main__":
    main()
