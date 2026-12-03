"""Check for a Launcher MENU effect on the status bar with the right edge held stable."""

import argparse
from hashlib import sha256
import os
from pathlib import Path
import re
import subprocess
import time
from xml.etree import ElementTree

from PIL import Image, ImageChops

from launcher_home import BOUNDS, DEVICE, LAUNCHER, MENU_ITEMS, Launcher, SIZE, WORKFLOW, launcher_has_popup, require


REF = "refs/heads/baseline-android-drawer-launcher-home-preflight"
PIN = "a933aaaefcc510b9ee745490034602bd27aee368312d50b3f9b7ee0f6de30b9c"
MAIN_LEFT_SHIFT = "8987ec4e0dce28f4e7e123007bd2dc8664d2a519579c4bcc1759c476ecd8c96b"
APPROVED_RIGHT = "7444a22ec54dacb7a867cc30a7abc424987d5176027e46a258a868f17f3c9fa2"
INSET = b"type=statusBars frame=[0,0][1080,128] visible=true"
SERVICE = ("shell", "dumpsys", "-T", "2500", "activity", "service", "com.android.systemui/.SystemUIService")
SYSTEMUI_ID = re.compile(rb"(?m)^SERVICE com\.android\.systemui/\.SystemUIService (\w+) pid=(\d+) user=0\r?$")
SATELLITE_BUFFER = "DeviceBasedSatelliteInputLog"
SATELLITE_EVENT = re.compile(
    rb"(?m)^[ \t]*\d\d-\d\d \d\d:\d\d:\d\d\.\d{3} I DeviceBasedSatelliteViewModel: "
    rb"Updating carrier text\. shouldActuallyShow=(true|false) connectionState=\w+\r?$"
)


def bar_fingerprints(path):
    with Image.open(path) as image:
        require(image.format == "PNG" and image.size == SIZE, "Wrong original launcher diagnostic PNG")
        stride = SIZE[0] * 3
        rows = image.convert("RGB").tobytes()[:128 * stride]
    right = b"".join(rows[start + stride // 2:start + stride] for start in range(0, len(rows), stride))
    return sha256(rows).hexdigest(), sha256(right).hexdigest()


def satellite_hidden(dump):
    header = b"BUFFER " + SATELLITE_BUFFER.encode() + b":"
    require(dump.count(header) == 1, "Missing or ambiguous Google satellite buffer")
    satellite, boundary, _ = dump.partition(header)[2].partition(b"\n    WifiTableLog:")
    require(boundary, "Missing Wi-Fi table after the Google satellite buffer")
    states = SATELLITE_EVENT.findall(satellite)
    return bool(states and states[-1] == b"false")


class PopupProbe(Launcher):
    def hierarchy(self):
        xml = self.adb(
            "shell", "-T", "set -e; f=$(mktemp /data/local/tmp/nsh-drawer-launcher.XXXXXXXX); "
            "trap 'rm -f -- \"$f\"' EXIT; uiautomator dump \"$f\" >&2; cat \"$f\"", timeout=14,
        )
        if not launcher_has_popup(xml):
            return {}
        bounds = {}
        for node in ElementTree.fromstring(xml).iter("node"):
            if node.get("package") != LAUNCHER or not (rect := BOUNDS.fullmatch(node.get("bounds", ""))):
                continue
            x, y, right, bottom = map(int, rect.groups())
            if not (0 <= x < right <= SIZE[0] and 0 <= y < bottom <= SIZE[1]):
                continue
            for item in MENU_ITEMS & {node.get("text"), node.get("content-desc")}:
                require(item not in bounds, f"Menu item has ambiguous live bounds: {item}")
                bounds[item] = (x, y, right, bottom)
        require(bounds.keys() == MENU_ITEMS, "Menu item bounds did not cover all three named options")
        return bounds

    def check_state(self, focused, *, popup):
        bounds = self.hierarchy()
        require(bool(bounds) == popup and self.focus() == focused and self.boot() == self.started,
                "The expected Launcher hierarchy, window focus or emulator boot changed")
        return bounds

    def hide_demo_wifi_icon(self):
        key = ("shell", "settings", "--user", "0")
        hidden = self.adb(*key, "get", "secure", "icon_blacklist").strip()
        if hidden == b"null":
            defaults = self.adb("shell", "cmd", "overlay", "lookup", "--user", "0", "com.android.systemui",
                                "com.android.systemui:array/config_statusBarIconsToExclude")
            hidden = b",".join(defaults.splitlines())
        require(re.fullmatch(rb"(?:[a-z0-9_]+(?:,[a-z0-9_]+)*)?", hidden), "Invalid SystemUI hidden icon slots")
        if b"wifi" not in hidden.split(b","):
            hidden = b",".join(filter(None, (hidden, b"wifi")))
            self.adb(*key, "put", "secure", "icon_blacklist", hidden.decode("ascii"))
        return hidden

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

    def capture(self, name):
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
        dump = self.adb(*SERVICE, SATELLITE_BUFFER, "WifiTableLog")
        identity = SYSTEMUI_ID.findall(dump)
        require(len(identity) == 1, "Missing or ambiguous SystemUI process identity")
        return started, path, bar, right, satellite_hidden(dump), identity[0]

    def observe(self, name, focused, hidden, *, popup, spacing):
        bounds = self.check_state(focused, popup=popup)
        first = self.capture(f"{name}-first")
        require(self.check_state(focused, popup=popup) == bounds, "Launcher changed after the first screenshot")
        time.sleep(spacing)
        repeat = self.capture(f"{name}-repeat")
        require(self.check_state(focused, popup=popup) == bounds, "Launcher changed after the repeated screenshot")
        require(self.settings_receipt() == hidden, "Secure icon slots changed during this phase")
        with self.receipt.open("a") as log:
            print(f"{name} capture_spacing_ns={repeat[0] - first[0]} menu_bounds={bounds!r}", file=log)
        require(repeat[0] - first[0] >= spacing * 1_000_000_000, "Original sample spacing is too short")
        return bounds, (first, repeat)


def popup_painted(control, popup, bounds):
    with Image.open(control) as bare_image, Image.open(popup) as menu_image:
        delta = ImageChops.difference(bare_image.convert("RGB"), menu_image.convert("RGB"))
    return bounds.keys() == MENU_ITEMS and all(delta.crop(rect).getbbox() for rect in bounds.values())


def stable_bars(samples):
    require(all(sample[3] == APPROVED_RIGHT and sample[4] for sample in samples),
            "The approved right side or hidden satellite state did not stay stable")
    bar = samples[0][2]
    require(samples[1][2] == bar, "The original status-bar pair did not stabilize")
    return bar


def run(output):
    initial = Launcher(output / "launcher-initial")
    initial.normalize()
    focus = initial.ready()
    probe = PopupProbe(output / "launcher-popup-control")
    require(probe.started == initial.started, "Emulator rebooted after Launcher normalization")
    probe.check_state(focus, popup=False)
    # stock-display.sh already entered demo mode with wifi show. Hide just the icon
    # through Tuner, keeping the demo Wi-Fi model Active for the entire A–B–A.
    hidden = probe.hide_demo_wifi_icon()
    probe.record_status_bar_resources()
    time.sleep(2)
    _, control = probe.observe("bare-before-menu", focus, hidden, popup=False, spacing=10)
    require(stable_bars(control) == PIN, "The initial bare Launcher missed the full approved status bar")

    probe.adb("shell", "input", "keyevent", "KEYCODE_MENU")
    bounds, menu = probe.observe("menu-open", focus, hidden, popup=True, spacing=1)
    probe.adb("shell", "input", "keyevent", "KEYCODE_HOME")
    _, restored = probe.observe("bare-after-home", focus, hidden, popup=False, spacing=1)

    require(all(sample[5] == control[0][5] for sample in control + menu + restored),
            "SystemUI restarted before the final Launcher control")
    require(stable_bars(restored) == PIN, "HOME did not restore the full approved status bar")
    require(all(popup_painted(bare[1], shown[1], bounds) for bare, shown in zip(control, menu)),
            "The options hierarchy did not paint all three menu regions in both originals")
    menu_hash = stable_bars(menu)
    require(menu_hash in (MAIN_LEFT_SHIFT, PIN), "The menu produced an unrecognized full status bar")
    result = "reproduced_main_left_shift" if menu_hash == MAIN_LEFT_SHIFT else "no_left_shift_in_this_runtime"
    print(f"launcher_menu_left_side_result={result}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("device")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    require(args.device == DEVICE and os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
            and os.environ.get("MOTION_CASE") == "drawer-cancel-stock-display-preflight"
            and os.environ.get("GITHUB_REF") == REF and os.environ.get("GITHUB_WORKFLOW_REF") == f"{WORKFLOW}@{REF}",
            "Launcher popup probe requires its exact owned no-app workflow dispatch")
    run(args.output)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, ElementTree.ParseError, subprocess.SubprocessError) as error:
        raise SystemExit(str(error))
