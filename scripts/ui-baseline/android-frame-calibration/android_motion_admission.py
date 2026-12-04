"""Read-only admission on the stock, owned Android animation runner."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from uuid import UUID

from PIL import Image

from android_launcher_prebuild import managed_launch_arguments


ADB_HOST = ("-H", "127.0.0.1", "-P", "5037")
ADB = ["adb", *ADB_HOST]
ADB_OVERRIDES = ("ADB_SERVER_SOCKET", "ADB_SERVER_PORT", "ANDROID_ADB_SERVER_ADDRESS", "ANDROID_ADB_SERVER_PORT")
LISTENERS = ["ss", "-H", "-ltnp", "( sport = :5037 or sport = :5554 or sport = :5555 )"]
SYSTEM_UI = "com.android.systemui"
LAUNCHER = "com.google.android.apps.nexuslauncher"
TARGETS = {SYSTEM_UI, LAUNCHER}
BOOT_PATH = "/proc/sys/kernel/random/boot_id"
END = "=== nsh-admission: complete ==="
MAX_DUMP = 8 * 1024 * 1024
WINDOW_HEADER = "WINDOW MANAGER WINDOWS (dumpsys window windows)\n"
ACTIVITY_HEADER = "ACTIVITY MANAGER RUNNING PROCESSES (dumpsys activity processes)\n"
BAD_DUMP = re.compile(
    r"(?mi)^[ \t]*(?:\*+[ \t]*)?(?:DUMP TIMEOUT|Error in poll while dumping service|"
    r"Error with service .* while dumping|Permission Denial:|Can't find service:|"
    r"Failure dumping|Failed to dump|Unknown argument:)"
)


def canonical_boot(value):
    try:
        return str(UUID(value)) == value and UUID(value).int != 0
    except ValueError:
        return False


def complete_dump(path, header):
    with path.open("rb") as raw:
        data = raw.read(MAX_DUMP + 1)
    if len(data) > MAX_DUMP:
        raise ValueError("Oversized Android service dump")
    text = data.decode().replace("\r\n", "\n")
    trailer = f"\n{END}\n"
    if (not text.startswith(header) or not text.endswith(trailer)
            or text.count(END) != 1 or BAD_DUMP.search(text)):
        raise ValueError(f"Incomplete {path.name}")
    return text.removesuffix(trailer)


def window_errors(text):
    rows = re.findall(r"(?m)^  Window #(\d+) Window\{[a-f0-9]+ u(\d+) ([^\n]*)\}:\n((?: {4}[^\n]*\n)*)", text)
    headers = re.findall(r"(?m)^  Window #", text)
    if (not rows or len(rows) != len(headers)
            or [int(row[0]) for row in rows] != list(range(len(rows)))
            or re.findall(r"(?m)^  mTopFocusedDisplayId=(\d+)$", text) != ["0"]
            or len(re.findall(r"(?m)^  Animation settings: disabled=(?:true|false) .* animator=[\d.]+$", text)) != 1):
        raise ValueError("Missing complete primary-display WindowManager inventory")
    alerts = set()
    for _, user, title, fields in rows:
        match = re.fullmatch(r"(?:Application Not Responding|Application Error): (\S+)(?: EXITING)?", title)
        if match and match[1] in TARGETS:
            if (user != "0" or re.findall(r"(?m)^    mDisplayId=(\d+)\b", fields) != ["0"]
                    or re.findall(r"(?m)^    mOwnerUid=(\d+)\b", fields) != ["1000"]):
                raise ValueError(f"Unverified system error window for {match[1]}")
            alerts.add(match[1])
    return sorted(alerts)


def activity_errors(text):
    if (text.count("\n  All known processes:\n") != 1 or text.count("\n  PID mappings:\n") != 1
            or len(re.findall(r"(?m)^  mProcessesReady=true mSystemReady=true mBooted=true mFactoryTest=\d+$", text)) != 1
            or not re.search(r"(?m)^  mForceBackgroundCheck=(?:true|false)\s*\Z", text)):
        raise ValueError("Missing complete booted ActivityManager process inventory")
    rows = re.finditer(r"(?m)^  \*(?:PERS|APP)\* UID \d+ ProcessRecord\{[a-f0-9]+ "
                       r"([1-9]\d*):([^/\n]+)/[^\n}]+\}\n((?: {4}[^\n]*\n)*)", text)
    records = {}
    for row in rows:
        name = row[2]
        if name not in TARGETS:
            continue
        mappings = re.findall(
            rf"(?m)^    PID #{row[1]}: ProcessRecord\{{[a-f0-9]+ {row[1]}:{re.escape(name)}/", text,
        )
        errors = re.findall(r"(?m)^     mCrashing=[^\n]*$", row[3])
        state = re.fullmatch(r"     mCrashing=(true|false) .* mNotResponding=(true|false) .*", errors[0]) if errors else None
        if (name in records or len(mappings) != 1 or not row[3].startswith("    user #0 uid=")
                or (errors and (len(errors) != 1 or state is None))):
            raise ValueError(f"Ambiguous or incomplete ActivityManager process record for {name}")
        records[name] = state is not None and "true" in state.groups()
    if records.keys() != TARGETS:
        raise ValueError("System UI or Launcher is absent from the live ActivityManager process list")
    return sorted(name for name, failed in records.items() if failed)


def image_errors(text):
    lines = {" ".join(line.casefold().replace("’", "'").split()) for line in text.splitlines()}
    return sorted(name for name, titles in {
        SYSTEM_UI: {"system ui isn't responding", "system ui keeps stopping", "system ui has stopped"},
        LAUNCHER: {"pixel launcher isn't responding", "pixel launcher keeps stopping", "pixel launcher has stopped"},
    }.items() if lines & titles)


def owned_listeners(text, expected):
    """Every observed listener must be loopback and owned by the expected process."""
    seen = set()
    for line in text.splitlines():
        match = re.fullmatch(r"LISTEN +\d+ +\d+ +(127\.0\.0\.1|\[::1\]):(5037|5554|5555) +\S+ +(.+)", line)
        if (not match or match[2] not in expected
                or set(re.findall(r"\bpid=([1-9][0-9]*),", match[3])) != {expected[match[2]]}):
            raise ValueError("Foreign, non-loopback, or unattributed Android listener")
        seen.add(match[2])
    return seen


def require_listeners(text, emulator_pid, adb_pid):
    expected = {"5037": adb_pid, "5554": emulator_pid, "5555": emulator_pid}
    if owned_listeners(text, expected) != expected.keys():
        raise ValueError("Missing owned local ADB, emulator console, or emulator transport listener")


def require_transport(text, transport_id):
    heading, _, devices = text.partition("\n")
    rows = devices.strip().splitlines()
    if (heading != "List of devices attached" or len(rows) != 1
            or not re.fullmatch(r"emulator-5554[ \t]+device[ \t]+[^\n]*transport_id:" + transport_id, rows[0])):
        raise ValueError("Unexpected or changed local ADB transport")


def require_adb_process(pid, start):
    process = Path("/proc") / pid
    fields = (process / "stat").read_text().rsplit(") ", 1)[1].split()
    adb_exe = shutil.which(ADB[0])
    if (len(fields) < 20 or fields[0] == "Z" or fields[19] != start or not adb_exe
            or process.stat().st_uid != os.getuid()
            or (process / "exe").resolve(strict=True) != Path(adb_exe).resolve(strict=True)):
        raise ValueError("Local ADB server PID, start time or executable changed")


class Admission:
    def __init__(self, output, owner, boot, stock_scripts, adb_owner, transport_id):
        self.output = output
        self.owner = owner
        self.boot = boot
        self.stock_scripts = stock_scripts
        self.adb_owner = adb_owner
        self.transport_id = transport_id
        self.guest = [*ADB, "-t", transport_id]
        self.deadline = time.monotonic() + 28
        self.commands = {}

    def capture(self, filename, command):
        path = self.output / filename
        start = time.monotonic_ns()
        status = {"returncode": None, "timed_out": False}
        self.commands[filename] = status
        try:
            remaining = self.deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Android admission deadline elapsed")
            with path.open("xb") as stdout, path.with_suffix(path.suffix + ".stderr").open("xb") as stderr:
                result = subprocess.run(command, stdout=stdout, stderr=stderr, timeout=min(6, remaining))
            status["returncode"] = result.returncode
            result.check_returncode()
            if path.with_suffix(path.suffix + ".stderr").stat().st_size:
                raise ValueError(f"{filename} emitted stderr")
            return path
        except subprocess.TimeoutExpired:
            status["timed_out"] = True
            raise
        finally:
            status.update(start_ns=start, finish_ns=time.monotonic_ns())

    def identity(self, phase):
        if any(key in os.environ for key in ADB_OVERRIDES):
            raise ValueError("Android admission requires the runner-local ADB server")
        owner = self.capture(f"{phase}-owner.log", ["bash", str(self.stock_scripts / "boot-android.sh"), "--owner"])
        if owner.read_text().splitlines() != [self.owner]:
            raise ValueError("Managed Android host PID or start time changed")
        pid = self.owner.split()[0]
        if not managed_launch_arguments((Path("/proc") / pid / "cmdline").read_bytes()):
            raise ValueError("Managed Android owner does not have the expected AVD and port")
        adb_pid, adb_start = self.adb_owner.split()
        require_adb_process(adb_pid, adb_start)
        listeners = self.capture(f"{phase}-listeners.log", LISTENERS)
        require_listeners(listeners.read_text(), pid, adb_pid)
        transports = self.capture(f"{phase}-transports.log", [*ADB, "devices", "-l"])
        require_transport(transports.read_text(), self.transport_id)
        avd = self.capture(f"{phase}-avd.log", [*ADB, "-s", "emulator-5554", "emu", "avd", "name"])
        guest = self.capture(f"{phase}-guest.log", [*self.guest, "shell", "-T",
            f"id -u && getprop ro.build.version.sdk && getprop sys.boot_completed && cat {BOOT_PATH}"])
        if avd.read_text().splitlines() != ["nsh-baseline", "OK"] or guest.read_text().splitlines() != [
            "2000", "35", "1", self.boot,
        ]:
            raise ValueError("Managed Android AVD, API, shell UID, readiness or boot UUID changed")

    def dump(self, name, command, header):
        original = self.capture(f"{name}.log", [*self.guest, "shell", "-T",
            f"dumpsys -T 3500 {command} && printf '\\n%s\\n' '{END}'"])
        return complete_dump(original, header)

    def screen(self):
        original = self.capture("display.png", [*self.guest, "exec-out", "screencap", "-p"])
        with Image.open(original) as image:
            if image.format != "PNG" or image.size != (1080, 2400):
                raise ValueError("Expected original 1080×2400 Android display PNG")
            image.verify()
        text = self.capture("display-ocr.log", [
            "tesseract", str(original), "stdout", "-l", "eng", "--psm", "11", "--dpi", "420",
        ])
        return hashlib.sha256(original.read_bytes()).hexdigest(), image_errors(text.read_text())

    def check(self, *, identity_only=False):
        receipt = {"status": "unknown", "launcher": self.owner, "boot": self.boot, "adb_owner": self.adb_owner,
                   "transport_id": self.transport_id, "identity_only": identity_only, "commands": self.commands}
        try:
            if any(key in os.environ for key in ADB_OVERRIDES):
                raise ValueError("Android admission requires the runner-local ADB server")
            self.identity("begin")
            if identity_only:
                receipt["status"] = "owned"
                return receipt
            receipt["display_sha256"], receipt["screen_errors"] = self.screen()
            receipt["window_errors"] = window_errors(self.dump("window", "window -a windows", WINDOW_HEADER))
            receipt["activity_errors"] = activity_errors(
                self.dump("activity", "activity -a processes", ACTIVITY_HEADER),
            )
            self.identity("end")
            receipt["status"] = "blocked" if any(receipt[key] for key in (
                "screen_errors", "window_errors", "activity_errors",
            )) else "admitted"
        except (OSError, IndexError, SyntaxError, ValueError, Image.DecompressionBombError, subprocess.SubprocessError) as error:
            receipt["reason"] = str(error)
        return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--launcher-owner", required=True)
    parser.add_argument("--adb-server-owner", required=True)
    parser.add_argument("--transport-id", required=True)
    parser.add_argument("--boot-id", required=True)
    parser.add_argument("--stock-scripts", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--identity-only", action="store_true", help="Confirm the same lease after capture")
    args = parser.parse_args()
    owner_format = r"[1-9][0-9]* [1-9][0-9]*"
    if (not all(re.fullmatch(owner_format, owner) for owner in (args.launcher_owner, args.adb_server_owner))
            or not re.fullmatch(r"[1-9][0-9]*", args.transport_id) or not canonical_boot(args.boot_id)):
        parser.error("Expected canonical emulator and ADB PID/start times, transport ID and boot UUID")
    args.output.mkdir(parents=True, exist_ok=False)
    result = Admission(args.output, args.launcher_owner, args.boot_id, args.stock_scripts,
                       args.adb_server_owner, args.transport_id).check(identity_only=args.identity_only)
    (args.output / "admission.json").write_text(json.dumps(result, indent=2) + "\n")
    print(f"Android motion admission {result['status']}")
    return {"admitted": 0, "owned": 0, "blocked": 3, "unknown": 2}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
