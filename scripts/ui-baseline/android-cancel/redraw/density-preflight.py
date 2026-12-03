"""Test one reversible SystemUI cache refresh on the owned API 35 emulator."""

import argparse
from hashlib import sha256
import os
from pathlib import Path
import re
import signal
import subprocess
import time

from PIL import Image

DEVICE = "emulator-5554"
REF = "refs/heads/baseline-android-drawer-density-preflight"
PIN = "a933aaaefcc510b9ee745490034602bd27aee368312d50b3f9b7ee0f6de30b9c"
STALE = "8987ec4e0dce28f4e7e123007bd2dc8664d2a519579c4bcc1759c476ecd8c96b"
ORIGINAL_DENSITY = b"Physical density: 420"
PULSE_DENSITY = ORIGINAL_DENSITY + b"\nOverride density: 421"
CUTOUT = b"Rect(492, 0 - 610, 128)"
INSET = b"type=statusBars frame=[0,0][1080,128] visible=true"
SERVICE = ("dumpsys", "-T", "1600", "activity", "service", "com.android.systemui/.SystemUIService")
SYSTEMUI = re.compile(rb"(?m)^SERVICE com\.android\.systemui/\.SystemUIService (\w+) pid=(\d+) user=0$")
CACHE = re.compile(rb"(?m)^[ \t]*CacheKey\(rotation=0, displaySize=Rect\(0, 0 - 1080, 2400\), "
                   rb"displayCutout=DisplayCutout.*" + re.escape(CUTOUT) + rb".* -> Rect\((\d+), 0 - 1027, 128\)$")
SATELLITE = re.compile(rb"Updating carrier text\. shouldActuallyShow=(true|false) connectionState=")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def screenshot_hash(path):
    raw = path.read_bytes()
    with Image.open(path) as image:
        require(image.format == "PNG" and image.size == (1080, 2400), "Unexpected original PNG geometry")
        bar = image.convert("RGB").tobytes()[:128 * 1080 * 3]
    return sha256(raw).hexdigest(), sha256(bar).hexdigest()


def context(data):
    data = data.replace(b"\r", b"")
    identity = SYSTEMUI.findall(data)
    left = CACHE.findall(data)
    misses = re.findall(rb"LruCache\[maxSize=\d+,hits=\d+,misses=(\d+),", data)
    require(len(identity) == len(left) == len(misses) == 1, "Missing exact SystemUI/cache geometry evidence")
    require(SATELLITE.findall(data)[-1:] == [b"false"], "Satellite suppression changed")
    return identity[0], int(left[0]), int(misses[0])


def reported_density(data, pid, density):
    marker = rb"(?m)^  \*(?:PERS|APP)\* UID \d+ ProcessRecord\{\w+ " + pid + rb":com\.android\.systemui/[^\n]+"
    starts = list(re.finditer(marker, data))
    if len(starts) != 1:
        return False
    section = re.split(rb"(?m)^  \*(?:PERS|APP)\* UID ", data[starts[0].end():], maxsplit=1)[0]
    # Android 15's ProcessRecord and WindowProcessController contribute four plus one spaces.
    rows = re.findall(rb"(?m)^[ \t]{1,8}mLastReportedConfiguration=([^\r\n]+)\r?$", section)
    return (len(rows) == 1 and re.fullmatch(rb"\{[^\r\n]+\}", rows[0]) is not None
            and b" " + str(density).encode() + b"dpi " in rows[0])


class Canary:
    def __init__(self, output):
        self.output = output
        self.receipt = output / "density-canary.log"

    def adb(self, *command, image=False):
        started = time.monotonic_ns()
        with self.receipt.open("ab") as receipt:
            receipt.write(f"{started} {command!r}\n".encode())
            result = subprocess.run(["adb", "-s", DEVICE, *command], capture_output=True, timeout=8)
            if not image:
                receipt.write(result.stdout)
            receipt.write(result.stderr)
            receipt.write(f"\nexit={result.returncode}\n".encode())
        result.check_returncode()
        return result.stdout.replace(b"\r", b"").strip() if not image else result.stdout

    def shell(self, *command):
        return self.adb("shell", *command)

    def owner(self):
        receipt = Path(os.environ["RUNNER_TEMP"]) / "nsh-emulator.pid"
        identity = receipt.read_text().strip()
        require(re.fullmatch(r"[1-9][0-9]* [0-9]+", identity), "Invalid owned emulator host receipt")
        pid, started = identity.split()
        proc = Path("/proc") / pid
        fields = (proc / "stat").read_text().rpartition(") ")[2].split()
        process = (proc / "comm").read_text().strip()
        require(len(fields) >= 20 and fields[0] != "Z" and fields[19] == started
                and process.startswith(("emulator", "qemu-system-"))
                and self.adb("emu", "avd", "name") == b"nsh-baseline\nOK",
                "Managed emulator host or AVD identity changed")
        return identity

    def boot(self):
        boot = self.shell("cat", "/proc/sys/kernel/random/boot_id")
        require(re.fullmatch(rb"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", boot), "Invalid guest boot ID")
        return boot

    def provider(self):
        return context(self.shell(*SERVICE, "StatusBarInsetsProvider", "DeviceBasedSatelliteInputLog"))

    def display_state(self):
        density = self.shell("wm", "density")
        size = self.shell("wm", "size")
        overlays = self.shell("cmd", "overlay", "list", "--user", "0", "android")
        window = self.shell("dumpsys -T 1500 window displays | grep -m1 'InsetsSource.*type=statusBars'")
        demo = self.shell(*SERVICE, "DemoModeController")
        wifi = self.shell("settings", "get", "global", "wifi_on")
        hidden = self.shell("settings", "--user", "0", "get", "secure", "icon_blacklist")
        require(size == b"Physical size: 1080x2400" and INSET in window
                and b"[x] com.android.internal.emulation.pixel_6" in overlays.splitlines()
                and b"isInDemoMode=true" in demo.split()
                and wifi == b"1" and b"wifi" in hidden.split(b","),
                "Original stock display or the active demo/hidden Wi-Fi condition changed")
        return density, size, overlays, wifi, hidden

    def observe_transition(self, identity, initial_misses, expected_density, density_dpi):
        for _ in range(5):
            density = self.shell("wm", "density")
            processes = self.shell("dumpsys", "-T", "1800", "activity", "processes", "com.android.systemui")
            current, _, misses = self.provider()
            require(current == identity, "SystemUI restarted before density delivery was witnessed")
            if density == expected_density and reported_density(processes, identity[1], density_dpi) and misses > initial_misses:
                print(f"density_canary_dpi={density_dpi} provider_misses_before={initial_misses} after={misses}", flush=True)
                return misses
            time.sleep(1)
        raise ValueError(f"Inconclusive: {density_dpi} dpi delivery and a new cache lookup were not both observed")

    def pulse(self, owner, boot, identity, misses):
        require(self.owner() == owner and self.boot() == boot, "Managed guest changed before the density pulse")
        try:
            self.shell("wm", "density", "421")
            return self.observe_transition(identity, misses, PULSE_DENSITY, 421)
        finally:
            require(self.owner() == owner and self.boot() == boot,
                    "Cannot restore density: the managed AVD, host or guest boot changed")
            density = self.shell("wm", "density")
            if density == PULSE_DENSITY:
                self.shell("wm", "density", "reset")
            require(self.shell("wm", "density") == ORIGINAL_DENSITY,
                    "The owned guest did not restore physical density 420 without an override")

    def snapshot(self, name):
        start = time.monotonic_ns()
        path = self.output / f"density-restored-{name}.png"
        path.write_bytes(self.adb("exec-out", "screencap", "-p", image=True))
        full, bar = screenshot_hash(path)
        print(f"{path.name} start_ns={start} png_sha256={full} bar_sha256={bar}", flush=True)
        return start, bar


def run(output):
    canary = Canary(output)
    owner = canary.owner()
    boot = (output / "density-original-boot.log").read_bytes().strip()
    require(canary.boot() == boot, "Emulator boot changed since the original samples")
    initial_state = canary.display_state()
    require(initial_state[0] == ORIGINAL_DENSITY, "There is already a display density override")
    originals = []
    for phase in ("first", "repeat"):
        path = output / f"systemui-wifi-hidden-{phase}"
        original_context = path.with_name(path.name + "-context.log").read_bytes()
        identity, left, _ = context(original_context)
        require(len(re.findall(rb"(?m)^(?:@\d+ -> )?50\.0px\r?$", original_context)) == 2
                and re.search(rb"(?m)^20\.0dip\r?$", original_context),
                "Missing original shell overlays' corner and privacy dimensions")
        full, bar = screenshot_hash(path.with_suffix(".png"))
        print(f"{path.name}.png png_sha256={full} bar_sha256={bar} cache_left={left}", flush=True)
        originals.append((identity, left, bar))
    if all(left == 50 and bar == PIN for _, left, bar in originals):
        raise ValueError("Inconclusive: the original display was already approved; no density change needed")
    identity, left, misses = canary.provider()
    require(all(original == (identity, 0, STALE) for original in originals) and left == 0,
            "Inconclusive: original PNGs and live provider did not reproduce the exact stale left inset")
    transient_misses = canary.pulse(owner, boot, identity, misses)
    restored_misses = canary.observe_transition(identity, transient_misses, ORIGINAL_DENSITY, 420)
    observations = []
    for phase in ("first", "repeat"):
        started, bar = canary.snapshot(phase)
        current, left, fresh_misses = canary.provider()
        require(canary.owner() == owner and canary.boot() == boot and canary.display_state() == initial_state
                and current == identity, "Inconclusive: original display condition or SystemUI identity changed")
        observations.append((started, left, fresh_misses, bar))
        if phase == "first":
            time.sleep(10)
    spacing = observations[1][0] - observations[0][0]
    require(spacing >= 10_000_000_000, "Restored original frames were less than 10s apart")
    require(all(left == 50 and misses >= restored_misses and bar == PIN for _, left, misses, bar in observations),
            "Inconclusive: refreshed inset or the original approved full bar did not restore")
    print(f"density_canary_recovered=true spacing_ns={spacing}", flush=True)


def interrupt(signum, _frame):
    raise InterruptedError(f"Interrupted by signal {signum}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("device")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        require(args.device == DEVICE and os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
                and os.environ.get("GITHUB_REF") == REF
                and os.environ.get("GITHUB_WORKFLOW_REF") == f"csdog/nsh-foundation/.github/workflows/ui-baseline.yml@{REF}"
                and os.environ.get("MOTION_CASE") == "drawer-cancel-standalone-probe",
                "The density canary requires its exact managed Android dispatch")
        signal.signal(signal.SIGTERM, interrupt)
        run(args.output)
    except (OSError, ValueError, KeyboardInterrupt, subprocess.SubprocessError) as error:
        raise SystemExit(str(error))
