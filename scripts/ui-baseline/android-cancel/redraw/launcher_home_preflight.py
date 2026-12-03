"""Check whether Launcher MENU and HOME change the approved SystemUI bar."""

import argparse
from hashlib import sha256
import os
from pathlib import Path
import subprocess
from xml.etree import ElementTree

from PIL import Image

from launcher_home import DEVICE, Launcher, SIZE, WORKFLOW, require


REF = "refs/heads/baseline-android-drawer-launcher-home-preflight"
PIN = "a933aaaefcc510b9ee745490034602bd27aee368312d50b3f9b7ee0f6de30b9c"
FAILED_MAIN = "8987ec4e0dce28f4e7e123007bd2dc8664d2a519579c4bcc1759c476ecd8c96b"


def original_bar(path):
    with Image.open(path) as image:
        require(image.format == "PNG" and image.size == SIZE, "Wrong original launcher diagnostic PNG")
        rows = image.convert("RGB").tobytes()[:128 * SIZE[0] * 3]
    return sha256(rows).hexdigest()


def verify_systemui(launcher):
    radio = launcher.adb("shell", "settings", "get", "global", "wifi_on").strip()
    inset = launcher.adb("shell", "dumpsys -T 1500 window displays | grep -m1 'InsetsSource.*type=statusBars'")
    require(radio == b"1" and b"type=statusBars frame=[0,0][1080,128] visible=true" in inset,
            "Launcher diagnostic lost the enabled Wi-Fi radio or the original 128px status bar")


def run(output):
    initial = Launcher(output / "launcher-initial")
    initial.normalize()
    subprocess.run(["bash", str(Path(__file__).with_name("systemui-preflight.sh")), DEVICE, str(output)],
                   check=True, timeout=45)
    compare = Launcher(output / "launcher-control")
    require(compare.started == initial.started, "Emulator rebooted during the no-app preflight")
    require(not compare.observe("launcher-control"), "The calibrated Launcher control had a popup")
    control = original_bar(compare.output / "launcher-control.png")
    verify_systemui(compare)
    print(f"calibrated_home_bar_sha256={control}", flush=True)
    require(control == PIN, "The bare Launcher control does not match the approved bar")
    compare.adb("shell", "input", "keyevent", "KEYCODE_MENU")
    require(compare.observe("launcher-menu"), "MENU did not produce the exact options popup")
    shown = original_bar(compare.output / "launcher-menu.png")
    verify_systemui(compare)
    print(f"popup_bar_sha256={shown}", flush=True)
    compare.dismiss_popup()
    after = compare.output / "launcher-after-back.png"
    if not after.is_file():
        after = compare.output / "launcher-after-home.png"
    restored = original_bar(after)
    verify_systemui(compare)
    require(compare.boot() == initial.started, "Emulator boot changed between the Launcher controls")
    print(f"restored_home_bar_sha256={restored}", flush=True)
    require(shown == FAILED_MAIN, "MENU opened the exact popup but did not reproduce Main's original bar")
    require(restored == PIN, "Home did not restore the original approved bar after the popup")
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
