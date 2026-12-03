"""Read-only prebuild admission for an owned Android 15 baseline emulator."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import time

from PIL import Image

from android_drawer_input_trace import current_dispatcher_state
from android_input_snapshot import MANAGED, read_complete_input_dump


HERE = Path(__file__).resolve().parent
LAUNCHER_ALERT = "Application Not Responding: com.google.android.apps.nexuslauncher"
BOOT_ID = "/proc/sys/kernel/random/boot_id"


def focused_launcher_anr(dump):
    current = current_dispatcher_state(dump)
    if re.findall(r"(?m)^  FocusedDisplayId: (\d+)$", current) != ["0"]:
        raise ValueError("Missing unique current InputDispatcher display zero")
    blocks = re.findall(r"(?m)^  FocusedWindows:[^\n]*\n((?:    [^\n]+\n)*)", current)
    focus = re.fullmatch(r"    displayId=0, name='([a-f0-9]+ [^'\n]+)'\n", blocks[0]) if len(blocks) == 1 else None
    if not focus:
        raise ValueError("Missing unique focused window on display zero")
    name = focus[1]
    if name.split(" ", 1)[1] != LAUNCHER_ALERT:
        return None
    rows = re.findall(rf"(?m)^ +\d+: name={re.escape(name)}, id=([1-9]\d*), displayId=0, "
                      r"[^\n]*?ownerPid=([1-9]\d*), ownerUid=(\d+),", current)
    if len(rows) != 1 or rows[0][2] != "1000":
        raise ValueError("Missing unique system-owned Launcher ANR window")
    return name, *rows[0][:2]


def managed_launch_arguments(cmdline):
    if not cmdline.endswith(b"\0"):
        return False
    args = cmdline.split(b"\0")[1:-1]
    if any(arg == b"-ports" or arg.startswith((b"@", b"-ports=", b"-port=", b"-avd=")) for arg in args):
        return False
    for flag, value in ((b"-avd", b"nsh-baseline"), (b"-port", b"5554")):
        if args.count(flag) != 1 or args[args.index(flag) + 1:args.index(flag) + 2] != [value]:
            return False
    return True


class PrebuildAdmission:
    def __init__(self, output, owner, boot):
        self.output = output
        self.owner = owner
        self.boot = boot
        self.deadline = time.monotonic() + 8

    def capture(self, name, command, extension="log"):
        out = self.output / f"{name}.{extension}"
        status = {"returncode": None, "timed_out": False}
        start = time.monotonic_ns()
        with out.open("xb") as stdout, (self.output / f"{name}.stderr").open("xb") as stderr:
            try:
                remaining = self.deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("Android Launcher preflight exceeded its time budget")
                result = subprocess.run(command, stdout=stdout, stderr=stderr, timeout=min(2, remaining))
                status["returncode"] = result.returncode
                result.check_returncode()
            except subprocess.TimeoutExpired:
                status["timed_out"] = True
                raise
            finally:
                status.update(start_ns=start, finish_ns=time.monotonic_ns())
                (self.output / f"{name}.status.json").write_text(json.dumps(status) + "\n")
        return out

    def adb(self, name, *args, extension="log"):
        return self.capture(name, [*MANAGED, *args], extension)

    def require_owner(self, phase):
        owner = self.capture(f"{phase}-owner", ["bash", str(HERE / "boot-android.sh"), "--owner"])
        if owner.read_text().strip() != self.owner:
            raise ValueError("Managed Android launcher process changed")
        pid = self.owner.split()[0]
        if not managed_launch_arguments((Path("/proc") / pid / "cmdline").read_bytes()):
            raise ValueError("The Android launcher does not own the expected AVD and console port")
        avd = self.adb(f"{phase}-avd", "emu", "avd", "name")
        guest = self.adb(f"{phase}-guest", "shell", "-T",
                         f"id -u && getprop ro.build.version.sdk && cat {BOOT_ID}")
        if avd.read_text().splitlines() != ["nsh-baseline", "OK"] or guest.read_text().splitlines() != ["2000", "35", self.boot]:
            raise ValueError("The managed Android AVD, shell identity, API, or boot changed")

    def snapshot(self, phase):
        receipt = self.adb(f"{phase}-input", "shell", "-T", "dumpsys", "-T", "1200", "input")
        return focused_launcher_anr(read_complete_input_dump(receipt))

    def check(self):
        outcome = {"status": "unknown", "launcher": self.owner, "boot": self.boot}
        try:
            self.require_owner("begin")
            first = self.snapshot("first")
            if first is None:
                self.require_owner("end")
                outcome["status"] = "not_observed"
                return outcome
            outcome["first_window"] = first
            display = self.adb("obstructed-display", "exec-out", "screencap", "-p", extension="png")
            with Image.open(display) as image:
                if image.format != "PNG" or image.size != (1080, 2400):
                    raise ValueError("Expected an original 1080×2400 Android display PNG")
                image.verify()
            outcome["display_sha256"] = sha256(display.read_bytes()).hexdigest()
            confirmed = self.snapshot("confirmed")
            self.require_owner("end")
            outcome["confirmed_window"] = confirmed
            if first == confirmed:
                outcome["status"] = "blocked"
            else:
                outcome["reason"] = "Focused Launcher window changed between observations"
        except (OSError, SyntaxError, ValueError, Image.DecompressionBombError, subprocess.SubprocessError) as error:
            outcome["reason"] = str(error)
        return outcome


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--launcher-owner", required=True)
    parser.add_argument("--boot-id", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if (not re.fullmatch(r"[1-9]\d* \d+", args.launcher_owner)
            or not re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", args.boot_id)):
        parser.error("Expected the managed emulator owner and boot ID")
    args.output.mkdir(parents=True)
    outcome = PrebuildAdmission(args.output, args.launcher_owner, args.boot_id).check()
    (args.output / "prebuild.json").write_text(json.dumps(outcome, indent=2) + "\n")
    print(f"Android Launcher prebuild: {outcome['status']}", flush=True)
    return int(outcome["status"] == "blocked")


if __name__ == "__main__":
    raise SystemExit(main())
