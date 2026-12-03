"""Check whether Launcher MENU and HOME change the approved SystemUI bar."""

import argparse
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import time
from xml.etree import ElementTree

from PIL import Image, ImageChops

from launcher_home import BOUNDS, DEVICE, LAUNCHER, MENU_ITEMS, Launcher, SIZE, WORKFLOW, launcher_has_popup, require


REF = "refs/heads/baseline-android-drawer-launcher-home-preflight"
PIN = "a933aaaefcc510b9ee745490034602bd27aee368312d50b3f9b7ee0f6de30b9c"
FAILED_MAIN = "8987ec4e0dce28f4e7e123007bd2dc8664d2a519579c4bcc1759c476ecd8c96b"


def original_bar(path):
    with Image.open(path) as image:
        require(image.format == "PNG" and image.size == SIZE, "Wrong original launcher diagnostic PNG")
        rows = image.convert("RGB").tobytes()[:128 * SIZE[0] * 3]
    return sha256(rows).hexdigest()


class PairedLauncher(Launcher):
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

    def capture(self, name, phase):
        path = self.output / f"{name}-{phase}.png"
        raw = self.adb("exec-out", "screencap", "-p", record=False)
        path.write_bytes(raw)
        with self.receipt.open("a") as log:
            print(f"{path.name} sha256={sha256(raw).hexdigest()} bar_sha256={original_bar(path)}", file=log)
        return raw

    def observe(self, name, *, expected_popup):
        focused = self.ready()
        expected = self.hierarchy()
        require(bool(expected) == expected_popup, f"Unexpected Launcher popup state before {name}")
        require(self.focus() == focused and self.boot() == self.started,
                "Launcher focus or boot changed before the paired screenshots")
        first_time = time.monotonic_ns()
        first = self.capture(name, "first")
        time.sleep(1)
        repeat_time = time.monotonic_ns()
        second = self.capture(name, "repeat")
        readback = self.hierarchy()
        with self.receipt.open("a") as log:
            print(f"{name} first_start_ns={first_time} repeat_start_ns={repeat_time} "
                  f"capture_spacing_ns={repeat_time - first_time} "
                  f"menu_before={expected!r} menu_after={readback!r}", file=log)
        require(self.focus() == focused and self.boot() == self.started and readback == expected,
                "Launcher hierarchy, focus or boot changed across the paired screenshots")
        require(first == second, "Paired original Launcher PNGs did not stabilize")
        self.menu_bounds = expected


def popup_painted(control, popup, bounds):
    with Image.open(control) as bare_image, Image.open(popup) as menu_image:
        delta = ImageChops.difference(bare_image.convert("RGB"), menu_image.convert("RGB"))
    return bounds.keys() == MENU_ITEMS and all(delta.crop(rect).getbbox() for rect in bounds.values())


def verify_systemui(launcher):
    service = ("shell", "dumpsys", "-T", "1600", "activity", "service", "com.android.systemui/.SystemUIService")
    launcher.adb(*service, "DemoModeController")
    launcher.adb(*service, "StatusBarIconControllerImpl")
    hidden = launcher.adb("shell", "settings", "--user", "0", "get", "secure", "icon_blacklist").strip()
    radio = launcher.adb("shell", "settings", "get", "global", "wifi_on").strip()
    inset = launcher.adb("shell", "dumpsys -T 1500 window displays | grep -m1 'InsetsSource.*type=statusBars'")
    require(radio == b"1" and b"wifi" in hidden.split(b",")
            and b"type=statusBars frame=[0,0][1080,128] visible=true" in inset,
            "Launcher diagnostic lost the enabled Wi-Fi radio, hidden Wi-Fi slot or original 128px status bar")
    return hidden


def run(output):
    initial = Launcher(output / "launcher-initial")
    initial.normalize()
    subprocess.run(["bash", str(Path(__file__).with_name("systemui-preflight.sh")), DEVICE, str(output)],
                   check=True, timeout=45)
    compare = PairedLauncher(output / "launcher-control")
    require(compare.started == initial.started, "Emulator rebooted during the no-app preflight")
    compare.observe("launcher-control", expected_popup=False)
    control = compare.output / "launcher-control-first.png"
    control_hash = original_bar(control)
    hidden = verify_systemui(compare)
    print(f"calibrated_home_bar_sha256={control_hash}", flush=True)
    require(control_hash == PIN, "The bare Launcher control does not match the approved bar")
    compare.adb("shell", "input", "keyevent", "KEYCODE_MENU")
    compare.observe("launcher-menu", expected_popup=True)
    popup = compare.output / "launcher-menu-first.png"
    shown = original_bar(popup)
    painted = popup_painted(control, popup, compare.menu_bounds)
    require(verify_systemui(compare) == hidden, "MENU changed secure icon slots")
    print(f"popup_bar_sha256={shown} popup_painted_in_all_three_bounds={str(painted).lower()}", flush=True)
    compare.adb("shell", "input", "keyevent", "KEYCODE_HOME")
    compare.observe("launcher-after-home", expected_popup=False)
    restored = original_bar(compare.output / "launcher-after-home-first.png")
    require(verify_systemui(compare) == hidden, "HOME changed secure icon slots")
    require(compare.boot() == initial.started, "Emulator boot changed between the Launcher controls")
    print(f"restored_home_bar_sha256={restored}", flush=True)
    require(restored == PIN, "HOME did not restore the original approved bar after the popup")
    require(painted, "MENU hierarchy was present without matching visible popup pixels")
    require(shown == FAILED_MAIN, "MENU opened the exact popup but did not reproduce Main's original bar")
    print("launcher_menu_home_causal_preflight_passed=true", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("device")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    require(args.device == DEVICE and os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
            and os.environ.get("MOTION_CASE") == "drawer-cancel-stock-display-preflight"
            and os.environ.get("GITHUB_REF") == REF and os.environ.get("GITHUB_WORKFLOW_REF") == f"{WORKFLOW}@{REF}",
            "Launcher causality probe requires its exact owned no-app workflow dispatch")
    run(args.output)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, ElementTree.ParseError, subprocess.SubprocessError) as error:
        raise SystemExit(str(error))
