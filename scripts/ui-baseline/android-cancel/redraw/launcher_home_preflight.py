"""Compare the right-hand SystemUI icons with demo Wi-Fi hidden and active."""

import argparse
from hashlib import sha256
import os
from pathlib import Path
import re
import subprocess
import time
from xml.etree import ElementTree

from PIL import Image

from launcher_home import DEVICE, Launcher, SIZE, WORKFLOW, launcher_has_popup, require


REF = "refs/heads/baseline-android-drawer-launcher-home-preflight"
PIN = "a933aaaefcc510b9ee745490034602bd27aee368312d50b3f9b7ee0f6de30b9c"
# Right half of the unmodified bar from workflow 47035047632, artifact 15685434216, a197fd93….
RIGHT_WITH_SATELLITE = "43458d9845e10ccfd889055c19fea34459d6ad5df378d8ff02cf0e186966ba6e"
INSET = b"type=statusBars frame=[0,0][1080,128] visible=true"
SERVICE = ("shell", "dumpsys", "-T", "2500", "activity", "service", "com.android.systemui/.SystemUIService")
SATELLITE_TABLE = "DeviceBasedSatelliteTableLog"


def bar_fingerprints(path):
    with Image.open(path) as image:
        require(image.format == "PNG" and image.size == SIZE, "Wrong original launcher diagnostic PNG")
        stride = SIZE[0] * 3
        rows = image.convert("RGB").tobytes()[:128 * stride]
    right = b"".join(rows[start + stride // 2:start + stride] for start in range(0, len(rows), stride))
    return sha256(rows).hexdigest(), sha256(right).hexdigest()


def satellite_visibility(dump):
    start = b"SystemUI StateChangeTableSection START: " + SATELLITE_TABLE.encode()
    end = b"SystemUI StateChangeTableSection END: " + SATELLITE_TABLE.encode()
    require(dump.count(start) == dump.count(end) == 1, "Missing or ambiguous satellite model table")
    _, _, section = dump.partition(start)
    table, found_end, _ = section.partition(end)
    require(found_end, "Satellite model table did not close after its start marker")
    # An initial default alone does not attest a real visibility transition.
    values = re.findall(rb"^[^|\r\n]+\|vm\.visible\|(true|false)\r?$", table, re.MULTILINE)
    require(values, "Satellite model table did not record a visibility transition")
    return values[-1] == b"true"


class WifiProbe(Launcher):
    def bare(self, focused):
        hierarchy = self.adb(
            "shell", "-T", "set -e; f=$(mktemp /data/local/tmp/nsh-drawer-launcher.XXXXXXXX); "
            "trap 'rm -f -- \"$f\"' EXIT; uiautomator dump \"$f\" >&2; cat \"$f\"", timeout=14,
        )
        require(not launcher_has_popup(hierarchy) and self.focus() == focused and self.boot() == self.started,
                "The original bare Launcher focus or boot changed")

    def settings_receipt(self):
        demo = self.adb(*SERVICE, "DemoModeController")
        controller = self.adb(*SERVICE, "StatusBarIconControllerImpl")
        hidden = self.adb("shell", "settings", "--user", "0", "get", "secure", "icon_blacklist").strip()
        radio = self.adb("shell", "settings", "get", "global", "wifi_on").strip()
        inset = self.adb("shell", "dumpsys -T 1500 window displays | grep -m1 'InsetsSource.*type=statusBars'")
        power = self.adb("shell", "dumpsys -T 1500 power | grep -m1 'mWakefulness='").strip()
        wifi_views = re.findall(rb"ModernStatusBarWifiView\(slot='wifi',.*?\{[0-9a-f]+ ([VIG])\.", controller)
        require(b"isInDemoMode=true" in demo and wifi_views == [b"G"] and b"wifi" in hidden.split(b",")
                and radio == b"1" and INSET in inset and power == b"mWakefulness=Awake",
                "Expected awake guest, active demo, hidden Wi-Fi slot, real radio enabled and 128px inset")
        return hidden

    def record_status_bar_resources(self):
        # These reads are adjacent evidence. The overlays use a separate resource context,
        # and the inset dump is the current cache rather than the PNG's presented view.
        resources = (
            ("android", "android:dimen/rounded_corner_content_padding"),
            ("com.android.systemui", "com.android.systemui:dimen/rounded_corner_content_padding"),
            ("com.android.systemui", "com.android.systemui:dimen/ongoing_appops_dot_min_padding"),
        )
        for package, resource in resources:
            try:
                self.adb("shell", "-T", "cmd", "overlay", "lookup", "--user", "0", "--verbose",
                         package, resource)
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
                # Launcher.adb retains unsuccessful commands and partial output in the receipt.
                continue

    def observe(self, name, focused):
        self.bare(focused)
        started = time.monotonic_ns()
        path = self.output / f"{name}.png"
        raw = self.adb("exec-out", "screencap", "-p", record=False)
        path.write_bytes(raw)
        bar, right = bar_fingerprints(path)
        with self.receipt.open("a") as log:
            print(f"{name} start_ns={started} png_sha256={sha256(raw).hexdigest()} "
                  f"bar_sha256={bar} right_sha256={right}", file=log)
        try:
            self.adb(*SERVICE, "StatusBarInsetsProvider")
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            pass
        dump = self.adb(*SERVICE, SATELLITE_TABLE, "DeviceBasedSatelliteInputLog", "WifiTableLog")
        if name == "demo-wifi-hide":
            self.record_status_bar_resources()
        self.bare(focused)
        return started, bar, right, dump


def run(output):
    initial = Launcher(output / "launcher-initial")
    initial.normalize()
    focus = initial.ready()
    # Reuse the existing no-app visible Wi-Fi positive control and subsequent demo hide.
    subprocess.run(["bash", str(Path(__file__).with_name("systemui-preflight.sh")), DEVICE, str(output)],
                   check=True, timeout=45)
    probe = WifiProbe(output / "wifi-state-control")
    require(probe.started == initial.started, "Emulator rebooted during the no-app preflight")
    hidden_slots = probe.settings_receipt()
    # Allow Android 15's 10-second out-of-service hysteresis in the first condition.
    time.sleep(11)
    _, _, hidden_right, hidden_model = probe.observe("demo-wifi-hide", focus)
    require(probe.settings_receipt() == hidden_slots, "Demo hide changed secure icon slots")

    probe.adb("shell", "am", "broadcast", "-a", "com.android.systemui.demo",
              "-e", "command", "network", "-e", "airplane", "hide",
              "-e", "wifi", "show", "-e", "level", "4", "-e", "mobile", "hide")
    time.sleep(2)
    first, first_bar, _, first_model = probe.observe("demo-wifi-show-first", focus)
    require(probe.settings_receipt() == hidden_slots, "Demo show changed secure icon slots")
    time.sleep(10)
    second, second_bar, _, second_model = probe.observe("demo-wifi-show-repeat", focus)
    require(probe.settings_receipt() == hidden_slots, "Repeated demo show changed secure icon slots")
    require(probe.focus() == focus and probe.boot() == initial.started,
            "The original Launcher focus or boot changed after the right-side controls")
    with probe.receipt.open("a") as log:
        print(f"show_capture_spacing_ns={second - first}", file=log)
    require(second - first >= 10_000_000_000, "Active demo captures were taken less than 10s apart")
    require(hidden_right == RIGHT_WITH_SATELLITE, "Demo hide did not reproduce the original right-hand icons")
    require(first_bar == second_bar == PIN, "Demo show did not reproduce both full approved system bars")
    require(satellite_visibility(hidden_model)
            and not satellite_visibility(first_model)
            and not satellite_visibility(second_model),
            "Satellite visibility did not follow the hide/show contrast")
    print("launcher_demo_wifi_right_side_preflight_passed=true", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("device")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    require(args.device == DEVICE and os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
            and os.environ.get("MOTION_CASE") == "drawer-cancel-stock-display-preflight"
            and os.environ.get("GITHUB_REF") == REF and os.environ.get("GITHUB_WORKFLOW_REF") == f"{WORKFLOW}@{REF}",
            "Launcher demo Wi-Fi probe requires its exact owned no-app workflow dispatch")
    run(args.output)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, ElementTree.ParseError, subprocess.SubprocessError) as error:
        raise SystemExit(str(error))
