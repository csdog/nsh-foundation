"""Calibrate the owned AVD, with at most one proven SystemUI restart, for standalone Drawer capture."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shlex
import stat
import subprocess
import time

from PIL import Image

DEVICE = "emulator-5554"
REF = "refs/heads/baseline-android-drawer-owned-recovery"
CASE = "drawer-cancel-owned-recovery"
BASELINE = "e3af922664e58e4b3c879d4d78145880f94764ad"
APPROVED = "a933aaaefcc510b9ee745490034602bd27aee368312d50b3f9b7ee0f6de30b9c"
STALE = "8987ec4e0dce28f4e7e123007bd2dc8664d2a519579c4bcc1759c476ecd8c96b"
PACKAGE = "com.android.systemui"
SERVICE = ("dumpsys", "-T", "1600", "activity", "service", f"{PACKAGE}/.SystemUIService")
SYSTEMUI = re.compile(rb"(?m)^SERVICE com\.android\.systemui/\.SystemUIService ([0-9a-f]+) pid=(\d+) user=0$")
CACHE = re.compile(rb"(?m)^[ \t]*CacheKey\(rotation=0, displaySize=Rect\(0, 0 - 1080, 2400\), "
                   rb"displayCutout=DisplayCutout[^\n]*Rect\(492, 0 - 610, 128\)[^\n]*"
                   rb" -> Rect\((\d+), 0 - 1027, 128\)$")
SATELLITE = re.compile(rb"Updating carrier text\. shouldActuallyShow=(true|false) connectionState=")
BOOT = re.compile(rb"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
DIR = Path(__file__).resolve().parent
AVD_PROPERTIES = (b"hw.device.name", b"image.sysdir.1", b"image.sysdir.2", b"abi.type", b"tag.id")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def setting(receipt, name):
    values = re.findall(rf"(?m)^{re.escape(name)}=(.*)$", receipt)
    require(len(values) == 1, f"Missing or ambiguous preflight field: {name}")
    return values[0]


def avd_provenance(data, record):
    selected = {key: [] for key in AVD_PROPERTIES}
    for line in data.splitlines():
        key, separator, _ = line.partition(b"=")
        key = key.strip(b" \t")
        if separator and key in selected:
            selected[key].append(line)

    for key, lines in selected.items():
        # Preserve the spelling around '=' without exposing the remaining AVD config.
        raw = repr([line[:256] for line in lines[:3]]).replace(":", r"\x3a").replace("#", r"\x23")
        record(f"AVD property {key.decode()} count={len(lines)} raw={raw}")

    expected = {
        b"hw.device.name": b"pixel_6",
        b"image.sysdir.1": b"system-images/android-35/google_apis/x86_64/",
    }
    def matches(key, value):
        # avdmanager emits 'key=value'; emulator first-boot writes 'key = value'.
        lines = selected[key]
        return len(lines) == 1 and lines[0] in (key + b"=" + value, key + b" = " + value)

    for key, value in expected.items():
        require(matches(key, value),
                f"Dedicated AVD has unexpected {key.decode()} for the Pixel 6 Google API 35 image")

    corroboration = {b"image.sysdir.2": b"", b"abi.type": b"x86_64", b"tag.id": b"google_apis"}
    for key, value in corroboration.items():
        require(not selected[key] or matches(key, value),
                f"Dedicated AVD has conflicting {key.decode()} for the Pixel 6 Google API 35 image")


def process_start(data):
    fields = data.rpartition(b") ")[2].split()
    require(len(fields) >= 20 and fields[0] != b"Z" and fields[19].isdigit(),
            "Missing live process start time")
    return fields[19]


def observation(data):
    data = data.replace(b"\r", b"")
    identity = SYSTEMUI.findall(data)
    offsets = CACHE.findall(data)
    require(len(identity) == len(offsets) == 1 and b"Bottom margin overrides: {}" in data,
            "Missing or ambiguous stock SystemUI status bar cache")
    require(SATELLITE.findall(data)[-1:] == [b"false"], "Satellite suppression changed")
    return identity[0][1], int(offsets[0])


def resources(data):
    resources = re.split(rb"(?m)^Resolution for (0x[0-9a-f]+)(?: ([^\n]*))?\n", data)
    expected = {
        b"android:dimen/rounded_corner_content_padding": b"50.0px",
        b"com.android.systemui:dimen/rounded_corner_content_padding": b"50.0px",
        b"com.android.systemui:dimen/ongoing_appops_dot_min_padding": b"20.0dip",
    }
    require(len(resources) == 10, "Missing exact stock resource readbacks")
    seen = set()
    for resource_id, name, details in zip(resources[1::3], resources[2::3], resources[3::3]):
        # The Framework lookup has no name in the Google API 35 overlay dump.
        if resource_id == b"0x09020000" and not name and b"EmulationPixel6Overlay.apk" in details:
            name = b"android:dimen/rounded_corner_content_padding"
        value = details.strip().splitlines()[-1].rsplit(b" -> ", 1)[-1]
        require(name in expected and name not in seen and value == expected[name],
                f"Unexpected stock resource: {name!r}")
        seen.add(name)


def screenshot_hash(path):
    raw = path.read_bytes()
    with Image.open(path) as image:
        require(image.format == "PNG" and image.size == (1080, 2400), "Unexpected original PNG geometry")
        bar = image.convert("RGB").tobytes()[:128 * 1080 * 3]
    return sha256(raw).hexdigest(), sha256(bar).hexdigest()


def verify_samples(folder, boot, pid, wanted_bar, offset):
    receipt = (folder / "systemui-preflight.log").read_text()
    spacing = int(setting(receipt, "hidden_capture_spacing_ns"))
    slots = setting(receipt, "hide_slots_expected")
    require(spacing >= 10_000_000_000 and re.fullmatch(r"(?:[a-z0-9_]+,)*wifi", slots)
            and setting(receipt, "hide_slots_applied") == slots
            and setting(receipt, "wifi_radio_before") == setting(receipt, "wifi_radio_after") == "1",
            "Changed Wi-Fi state or early repeat capture")
    require(setting(receipt, "calibration_bar_sha256") == APPROVED
            and b"type=statusBars frame=[0,0][1080,128] visible=true"
            in (folder / "systemui-preflight-insets.log").read_bytes(),
            "Missing original calibration or visible 128 px system bar")
    expected_end = ("systemui_preflight_passed=true" if wanted_bar == APPROVED else
                    "Original hidden status-bar scanlines differ from the accepted calibration")
    require(receipt.rstrip().splitlines()[-1] == expected_end, "Wrong preflight exit reason")
    full_hashes = []
    for phase in ("first", "repeat"):
        stem = f"systemui-wifi-hidden-{phase}"
        path = folder / f"{stem}.png"
        full, bar = screenshot_hash(path)
        require(bar == wanted_bar and f"{stem} full_sha256={full} bar_sha256={bar}" in receipt.splitlines(),
                "PNG does not match the original screenshot receipt and expected pixels")
        context = (folder / f"{stem}-context.log").read_bytes().replace(b"\r", b"")
        require(re.findall(rb"(?m)^cache_sample_boot_id=(.+)$", context) == [boot]
                and b"_dump_exit=" not in context and b"_lookup_exit=" not in context
                and observation(context) == (pid, offset), "Guest boot or cache did not match its screenshot")
        wifi = (folder / f"{stem}.log").read_bytes().replace(b"\r", b"")
        require(SYSTEMUI.findall(wifi) == SYSTEMUI.findall(context), "Wi-Fi and inset receipts came from different processes")
        resources(context)
        full_hashes.append(full)
    require(full_hashes[0] == full_hashes[1], "The two complete original PNGs differ")
    return slots


class Diagnostic:
    def __init__(self, output):
        self.output = output
        self.receipt = output / "systemui-restart.log"
        self.temp = Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)

    def record(self, message):
        with self.receipt.open("a") as output:
            print(f"{time.monotonic_ns()} {message}", file=output)

    def adb(self, *arguments, allow_absent=False):
        self.record(f"adb {arguments!r}")
        result = subprocess.run(["adb", "-s", DEVICE, *arguments], capture_output=True, timeout=8)
        output = result.stdout.replace(b"\r", b"").strip()
        self.record(f"exit={result.returncode} stdout={output!r} stderr={result.stderr!r}")
        if allow_absent and result.returncode == 1 and not output and not result.stderr:
            return b""
        result.check_returncode()
        return output

    def shell(self, *arguments, allow_absent=False):
        return self.adb("shell", *arguments, allow_absent=allow_absent)

    def owner(self):
        path = self.temp / "nsh-emulator.pid"
        receipt = path.lstat()
        require(stat.S_ISREG(receipt.st_mode) and receipt.st_uid == os.getuid(),
                "Missing regular owned emulator receipt")
        owner = path.read_bytes().strip()
        require(re.fullmatch(rb"[1-9][0-9]* [0-9]+", owner), "Invalid emulator host identity")
        pid, started = owner.split()
        proc = Path("/proc") / pid.decode()
        command = (proc / "cmdline").read_bytes().split(b"\0")
        require(proc.stat().st_uid == os.getuid() and process_start((proc / "stat").read_bytes()) == started
                and (proc / "comm").read_text().startswith(("emulator", "qemu-system-"))
                and any(command[index:index + 2] == [b"-avd", b"nsh-baseline"] for index in range(len(command)))
                and b"-no-snapshot" in command and self.adb("emu", "avd", "name") == b"nsh-baseline\nOK",
                "Managed disposable emulator host or AVD identity changed")
        return owner

    def guest(self):
        require(self.shell("id", "-u") == b"0" and self.shell("getprop", "ro.build.version.sdk") == b"35"
                and self.shell("getprop", "ro.build.type") == b"userdebug"
                and self.shell("getprop", "sys.boot_completed") == b"1"
                and b"1" in (self.shell("getprop", "ro.boot.qemu"), self.shell("getprop", "ro.kernel.qemu")),
                "Expected a rooted disposable API 35 userdebug emulator")
        boot = self.shell("cat", "/proc/sys/kernel/random/boot_id")
        require(BOOT.fullmatch(boot), "Invalid guest boot identity")
        return boot

    def stock(self):
        overlays = self.shell("cmd", "overlay", "list", "--user", "0", "android")
        require(self.shell("wm", "size") == b"Physical size: 1080x2400"
                and self.shell("wm", "density") == b"Physical density: 420"
                and b"[x] com.android.internal.emulation.pixel_6" in overlays.splitlines()
                and b"[x] com.android.internal.display.cutout.emulation." not in overlays,
                "Stock Pixel 6 physical geometry or display profile changed")

    def network_slots(self):
        require(self.shell("settings", "get", "global", "wifi_on") == b"1",
                "Physical Wi-Fi no longer matches the original screenshot")
        return self.shell("settings", "--user", "0", "get", "secure", "icon_blacklist").decode()

    def dedicated_avd(self):
        avd_home = self.temp / "nsh-avd"
        require(Path(os.environ["ANDROID_AVD_HOME"]).resolve(strict=True) == avd_home
                and not avd_home.is_symlink(), "Unexpected mutable AVD directory")
        config = (avd_home / "nsh-baseline.avd" / "config.ini").read_bytes()
        avd_provenance(config, self.record_avd_property)

    def record_avd_property(self, message):
        self.record(message)
        print(message, flush=True)

    def process(self, allow_absent=False):
        pid = self.shell("pidof", PACKAGE, allow_absent=allow_absent)
        if not pid:
            require(allow_absent, "Missing SystemUI process")
            return None
        require(re.fullmatch(rb"[1-9][0-9]*", pid), "Ambiguous SystemUI process")
        proc = f"/proc/{pid.decode()}"
        command = self.shell("cat", f"{proc}/cmdline").partition(b"\0")[0]
        require(command == PACKAGE.encode(), "Guest PID belongs to another process")
        return pid, process_start(self.shell("cat", f"{proc}/stat"))

    def same_guest(self, owner, boot):
        require(self.owner() == owner and self.guest() == boot, "Managed emulator owner or guest boot changed")

    def signal_once(self, owner, boot, process):
        self.same_guest(owner, boot)
        require(self.process() == process, "SystemUI changed before its one restart")
        pid, started = (value.decode() for value in process)
        # Recheck boot, package and process start time next to the guest signal.
        # A PID that has already exited or been reused must not be signaled.
        command = f"""
set -eu
test "$(id -u)" = 0
test "$(pidof {PACKAGE})" = {pid}
test "$(cat /proc/sys/kernel/random/boot_id)" = {shlex.quote(boot.decode())}
test "$(tr '\\000' '\\n' < /proc/{pid}/cmdline | head -n 1)" = {PACKAGE}
line=$(cat /proc/{pid}/stat)
set -- ${{line##*) }}
shift 19
test "$1" = {started}
kill -TERM {pid}
"""
        self.shell(command)

    def wait_for_replacement(self, owner, boot, original):
        deadline = time.monotonic() + 35
        while time.monotonic() < deadline:
            process = self.process(allow_absent=True)
            if process is not None and process != original:
                self.same_guest(owner, boot)
                require(process[0] != original[0] and int(process[1]) > int(original[1]),
                        "SystemUI replacement did not receive a new process identity")
                return process
            time.sleep(1)
        raise ValueError("SystemUI did not restart within 35 seconds; the original evidence remains")

    def calibrate(self, folder, previous=None):
        folder.mkdir()
        with (folder / "stock-display.log").open("wb") as log:
            subprocess.run(["bash", DIR / "stock-display.sh", DEVICE, folder], check=True,
                           stdout=log, stderr=subprocess.STDOUT, timeout=90)
        self.stock()
        preflight = ["bash", DIR / "systemui-preflight.sh", DEVICE, folder]
        if previous is not None:
            preflight.append(previous)
        with (folder / "preflight-exit.log").open("wb") as log:
            return subprocess.run(preflight, stdout=log, stderr=subprocess.STDOUT, timeout=90).returncode


def run(diagnostic):
    diagnostic.dedicated_avd()
    owner, boot = diagnostic.owner(), diagnostic.guest()
    original = diagnostic.process()
    before = diagnostic.output / "systemui-before-restart"
    code = diagnostic.calibrate(before)
    diagnostic.same_guest(owner, boot)
    require(diagnostic.process() == original, "SystemUI changed during the initial raw captures")
    if code == 0:
        slots = verify_samples(before, boot, original[0], APPROVED, 50)
        require(diagnostic.network_slots() == slots, "Live icon settings changed after calibration")
        diagnostic.record("systemui_already_calibrated=true")
        print("systemui_already_calibrated=true", flush=True)
        return approved_state(owner, boot, original, slots, "stock")
    require(code == 1, "Initial calibration exited for an unrelated reason")
    slots = verify_samples(before, boot, original[0], STALE, 0)
    require(observation(diagnostic.shell(*SERVICE, "StatusBarInsetsProvider", "DeviceBasedSatelliteInputLog"))
            == (original[0], 0), "The live status bar no longer reproduces the historical bad cache")
    diagnostic.stock()
    require(diagnostic.network_slots() == slots, "Live icon settings changed before the restart")
    diagnostic.signal_once(owner, boot, original)
    replacement = diagnostic.wait_for_replacement(owner, boot, original)
    after = diagnostic.output / "systemui-after-restart"
    require(diagnostic.calibrate(after, before) == 0, "Restarted SystemUI failed the unchanged calibration")
    diagnostic.same_guest(owner, boot)
    require(diagnostic.process() == replacement, "SystemUI restarted again during recovered captures")
    require(verify_samples(after, boot, replacement[0], APPROVED, 50) == slots
            and diagnostic.network_slots() == slots,
            "Restart changed the effective hidden icon settings")
    diagnostic.record("systemui_restart_recovered=true")
    print("systemui_restart_recovered=true", flush=True)
    return approved_state(owner, boot, replacement, slots, "recovered")


def approved_state(owner, boot, process, slots, calibration):
    return {
        "owner": owner.decode(),
        "guest_boot": boot.decode(),
        "systemui_pid": process[0].decode(),
        "systemui_start": process[1].decode(),
        "slots": slots,
        "calibration": calibration,
    }


def run_scope(env):
    scope = {key: env[key] for key in ("GITHUB_SHA", "GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT")}
    require(all(re.fullmatch(r"[1-9][0-9]*", scope[key]) for key in ("GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT")),
            "Missing exact hosted run and attempt identity")
    return {**scope, "baseline_revision": BASELINE}


def write_receipt(path, receipt):
    with path.open("x") as output:
        json.dump(receipt, output, indent=2)
        output.write("\n")


def check_capture(diagnostic, phase, scope):
    output = diagnostic.output
    ready = json.loads((output / "systemui-approved.json").read_text())
    require(ready["run"] == scope, "Drawer calibration belongs to a different source, run or attempt")
    calibration = ready["calibration"]
    require(calibration in ("stock", "recovered"), "Unknown Drawer calibration path")
    owner = ready["owner"].encode()
    boot = ready["guest_boot"].encode()
    process = (ready["systemui_pid"].encode(), ready["systemui_start"].encode())
    diagnostic.same_guest(owner, boot)
    require(diagnostic.process() == process, "SystemUI changed since Drawer calibration")
    diagnostic.stock()
    require(observation(diagnostic.shell(*SERVICE, "StatusBarInsetsProvider", "DeviceBasedSatelliteInputLog"))
            == (process[0], 50), "Live status bar no longer has its approved stock inset")
    approved = output / ("systemui-before-restart" if calibration == "stock" else "systemui-after-restart")
    require(verify_samples(approved, boot, process[0], APPROVED, 50) == ready["slots"]
            and diagnostic.network_slots() == ready["slots"], "Approved original status bar or icon settings changed")
    if phase == "after-test":
        before = json.loads((output / "systemui-before-test.json").read_text())
        require(before == {**ready, "phase": "before-test"}, "Missing this capture's original pre-test witness")
    write_receipt(output / f"systemui-{phase}.json", {**ready, "phase": phase})


def authorize(device, env):
    flags = {
        "GITHUB_ACTIONS": "true",
        "RUNNER_ENVIRONMENT": "github-hosted",
        "GITHUB_REPOSITORY": "csdog/nsh-foundation",
        "GITHUB_EVENT_NAME": "workflow_dispatch",
        "GITHUB_REF": REF,
        "GITHUB_WORKFLOW_REF": f"csdog/nsh-foundation/.github/workflows/ui-baseline.yml@{REF}",
        "MOTION_CASE": CASE,
    }
    require(device == DEVICE and all(env.get(key) == value for key, value in flags.items()),
            "SystemUI restart requires the exact GitHub-hosted diagnostic dispatch")
    inputs = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_text())["inputs"]
    require({**inputs, "component": inputs.get("component") or ""} == {
        "platform": "android", "mode": "motion", "case": CASE, "device": DEVICE,
        "baseline_revision": BASELINE, "component": "",
    }, "SystemUI restart requires its exact unnormalized workflow inputs")
    sha = env["GITHUB_SHA"]
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, timeout=5).strip()
    require(re.fullmatch(r"[0-9a-f]{40}", sha) and head == sha, "Diagnostic source differs from its dispatch SHA")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("device")
    parser.add_argument("output", type=Path)
    parser.add_argument("phase", choices=("prepare", "before-test", "after-test"))
    args = parser.parse_args()
    try:
        authorize(args.device, os.environ)
        require(args.output.resolve() == Path("target/ui-motion/android").resolve(),
                "Drawer calibration requires the managed motion evidence directory")
        scope = run_scope(os.environ)
        diagnostic = Diagnostic(args.output)
        if args.phase == "prepare":
            write_receipt(args.output / "systemui-approved.json", {**run(diagnostic), "run": scope})
        else:
            check_capture(diagnostic, args.phase, scope)
    except (KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError) as error:
        raise SystemExit(str(error))
