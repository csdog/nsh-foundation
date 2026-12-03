"""Normalize the attended launcher on an owned stock Drawer emulator."""

import argparse
from io import BytesIO
import os
from pathlib import Path
import re
import subprocess
import time
from xml.etree import ElementTree

from PIL import Image

DEVICE = "emulator-5554"
LAUNCHER = "com.google.android.apps.nexuslauncher"
MENU_ITEMS = {"Wallpaper & style", "Widgets", "Home settings"}
WORKFLOW = "csdog/nsh-foundation/.github/workflows/ui-baseline.yml"
BOOT_ID = re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
FOCUS = re.compile(r"mCurrentFocus=Window\{([a-f0-9]+) u0 ([^\s}]+)\}")
SIZE = (1080, 2400)
BOUNDS = re.compile(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def component(name):
    package, separator, activity = name.partition("/")
    if separator and package == LAUNCHER and activity:
        return package, package + activity if activity.startswith(".") else activity
    return None


def launcher_has_popup(xml):
    hierarchy = ElementTree.fromstring(xml)
    nodes = []
    for node in hierarchy.iter("node"):
        if node.get("package") == LAUNCHER and (rect := BOUNDS.fullmatch(node.get("bounds", ""))):
            x, y, right, bottom = map(int, rect.groups())
            if 0 <= x < right <= SIZE[0] and 0 <= y < bottom <= SIZE[1]:
                nodes.append(node)
    require(hierarchy.tag == "hierarchy" and nodes, "Active hierarchy has no visible Pixel Launcher")
    names = {node.get(key) for node in nodes for key in ("text", "content-desc")}
    items = MENU_ITEMS & names
    require(not items or items == MENU_ITEMS, "Launcher options popup is only partially identified")
    return items == MENU_ITEMS


class Launcher:
    def __init__(self, output):
        self.output = output
        self.output.mkdir()
        self.receipt = output / "launcher.log"
        self.started = self.boot()

    def adb(self, *command, timeout=5, record=True):
        started = time.monotonic_ns()
        try:
            result = subprocess.run(["adb", "-s", DEVICE, *command], capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired as error:
            self.record(started, command, "timeout", error.stdout or b"", error.stderr or b"", record)
            raise
        self.record(started, command, result.returncode, result.stdout, result.stderr, record)
        result.check_returncode()
        return result.stdout

    def record(self, started, command, status, stdout, stderr, raw):
        with self.receipt.open("ab") as log:
            log.write(f"{started} {command!r} exit={status}\n".encode())
            if raw:
                log.write(stdout)
            log.write(stderr)
            log.write(b"\n")

    def boot(self):
        boot = self.adb("shell", "cat", "/proc/sys/kernel/random/boot_id").decode().strip()
        require(BOOT_ID.fullmatch(boot), "Missing original emulator boot identity")
        return boot

    def focus(self):
        dump = self.adb(
            "shell", "dumpsys -T 1200 window displays | grep -E 'mCurrentFocus=|mFocusedApp=|mObscuringWindow=' || true",
        ).decode()
        lines = [line.strip() for line in dump.splitlines() if line.lstrip().startswith("mCurrentFocus=")]
        match = FOCUS.fullmatch(lines[0]) if len(lines) == 1 else None
        if match:
            return match[1], component(match[2])
        return None, None

    def ready(self):
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            user = self.adb("shell", "am", "get-started-user-state", "0").decode().strip()
            resolver = self.adb("shell", "cmd", "package", "resolve-activity", "--brief", "--user", "0",
                                "-a", "android.intent.action.MAIN", "-c", "android.intent.category.HOME").decode()
            resolved = component(resolver.strip().splitlines()[-1]) if resolver.strip() else None
            focused = self.focus()
            if user == "RUNNING_UNLOCKED" and resolved is not None and focused[1] == resolved:
                require(self.boot() == self.started, "Emulator boot changed while waiting for Launcher")
                return focused
            time.sleep(1)
        raise ValueError("User 0 and the resolved Pixel Launcher never gained actual window focus")

    def observe(self, name):
        focused = self.ready()
        raw = self.adb("exec-out", "screencap", "-p", record=False)
        (self.output / f"{name}.png").write_bytes(raw)
        with Image.open(BytesIO(raw)) as image:
            require(image.format == "PNG" and image.size == SIZE, "Launcher screenshot is not an original native-size PNG")
            image.verify()
        hierarchy = self.adb(
            "shell", "-T", "set -e; f=$(mktemp /data/local/tmp/nsh-drawer-launcher.XXXXXXXX); "
            "trap 'rm -f -- \"$f\"' EXIT; uiautomator dump \"$f\" >&2; cat \"$f\"", timeout=14,
        )
        popup = launcher_has_popup(hierarchy)
        require(self.focus() == focused and self.boot() == self.started,
                "Launcher focus or emulator boot changed during the original observation")
        with self.receipt.open("a") as log:
            print(f"{name} launcher_popup={str(popup).lower()}", file=log)
        return popup

    def normalize(self):
        if self.observe("launcher-before"):
            self.dismiss_popup()

    def dismiss_popup(self):
        self.adb("shell", "input", "keyevent", "KEYCODE_HOME")
        if self.observe("launcher-after-home"):
            # Back is safe only after this boot's focused Launcher positively reports the popup.
            self.adb("shell", "input", "keyevent", "KEYCODE_BACK")
            require(not self.observe("launcher-after-back"), "Pixel Launcher options remained open after Home and Back")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("device")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    ref = "refs/heads/main"
    require(args.device == DEVICE and os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
            and os.environ.get("MOTION_CASE") == "drawer-cancel-standalone-probe"
            and os.environ.get("GITHUB_REF") == ref and os.environ.get("GITHUB_WORKFLOW_REF") == f"{WORKFLOW}@{ref}",
            "Launcher normalization requires the owned stock Drawer dispatch")
    Launcher(args.output).normalize()


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, ElementTree.ParseError, subprocess.SubprocessError) as error:
        raise SystemExit(str(error))
