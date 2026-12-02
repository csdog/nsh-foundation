"""Proof of clean Android Window PNGs taken during independently held touch input."""

from hashlib import sha256
import json
from math import ceil, floor
import os
from pathlib import Path
import re
import subprocess
import time

from PIL import Image, ImageChops

from native_button_hold_capture import (
    NEXT_READY_SECONDS, PIXEL_LAUNCHER, Unverified, android_source, atomic_json, clear_launcher_dialog,
    native_runner, wait_for_native_exit, wait_for_request,
)
from native_button_hold_clean import events_since, verify_pose
from native_button_hold_verify import EXPECTED, THEMES, check_input
from native_visual_fixture import rectangle, scale_for, within

PACKAGE = "com.nshfoundation.baseline.buttonprobe"
ACTIVITY = "com.longbridge.nsh.host/com.longbridge.nsh.DevActivity"
SIZE = (1080, 2400)


def wait_for(predicate, child, seconds=10):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline and child.poll() is None:
        if value := predicate():
            return value
        time.sleep(0.015)
    raise Unverified("Timed out or native agent exited before the Android Button handshake")


def display_focus(text):
    group = re.search(r"(?m)^  FocusedWindows:\s*\n((?:    [^\n]+\n)+)", text)
    if group is None:
        raise Unverified("No focused Android input window")
    return re.findall(r"(?m)^    displayId=0, name='([^']+)'$", group[1])


def fixture_window(text, name_pattern):
    windows = re.findall(
        rf"(?m)^ +\d+: name=({name_pattern}), id=(\d+), displayId=0, [^\n]*?"
        r"frame=\[0,0\]\[1080,2400\], globalScale=1, [^\n]*?"
        r"touchableRegion=\[0,0\]\[1080,2400\], ownerPid=(\d+),", text,
    )
    if len(windows) != 1:
        raise Unverified("NSH window does not match the full native fixture canvas")
    name, window_id, pid = windows[0]
    return dict(name=name, window_id=int(window_id), pid=int(pid))


def focused_window(text):
    names = display_focus(text)
    if len(names) != 1 or not names[0].endswith(" " + ACTIVITY):
        raise Unverified("The target NSH activity does not have Android input focus")
    return fixture_window(text, re.escape(names[0]))


def focus_before_input(device, artifact, execute, *, allow_recovery, pause=time.sleep):
    def read_focus(timeout):
        return execute(["adb", "-s", device, "shell", "dumpsys", "input"], timeout=timeout)

    focus = read_focus(3)
    artifact("focus-before.log").write_bytes(focus)
    text = focus.decode("utf-8")
    names = display_focus(text)
    launcher = rf"[a-f0-9]+ Application Not Responding: {re.escape(PIXEL_LAUNCHER)}"
    if (not allow_recovery or device != "emulator-5554" or len(names) != 1
            or not re.fullmatch(launcher, names[0])):
        return focused_window(text), False

    artifact("obstructed-focus.log").write_bytes(focus)
    original = fixture_window(text, rf"[a-f0-9]+ {re.escape(ACTIVITY)}")
    capture_display, _ = android_source(device, execute=execute)
    display = capture_display()
    artifact("obstructed-display.png").write_bytes(display)
    with Image.open(artifact("obstructed-display.png")) as image:
        if image.format != "PNG" or image.size != SIZE:
            raise Unverified("Could not record the obstructed Android display")
        image.verify()
    if not clear_launcher_dialog(device, artifact("launcher-window.log"), execute=execute):
        raise Unverified("Window Manager did not independently confirm the focused Pixel Launcher ANR")

    # Require two separate InputDispatcher reads of the same app window. The
    # original obstructed focus remains available even if focus never returns.
    confirmations = 0
    for attempt in range(1, 5):
        pause(0.1)
        focus = read_focus(1)
        artifact(f"recovery-focus-{attempt}.log").write_bytes(focus)
        try:
            recovered = focused_window(focus.decode("utf-8"))
        except Unverified:
            confirmations = 0
            continue
        if recovered != original:
            raise Unverified("NSH window identity changed during launcher recovery")
        confirmations += 1
        if confirmations == 2:
            artifact("focus-before.log").write_bytes(focus)
            return recovered, True
    raise Unverified("Could not confirm stable NSH input focus after launcher recovery")


def focus_after_input(artifact, device_command, window, *, pause=time.sleep):
    for attempt in (1, 2):
        try:
            focus = device_command("shell", "dumpsys", "input", timeout=3)
        except subprocess.CalledProcessError as error:
            log = artifact(f"focus-after-error-{attempt}.log")
            log.write_bytes(error.output or b"")
            atomic_json(log.with_suffix(".json"), {"exit_code": error.returncode})
            if error.returncode != 255 or attempt == 2:
                raise
            # Retry only the read after the real down/up and all screenshots.
            pause(0.1)
            continue
        artifact("focus-after.log").write_text(focus)
        if focused_window(focus) != window:
            raise Unverified("The Android Button window changed during capture")
        return attempt == 2


def verify_gate(log, release, input_events):
    records = re.findall(r"(?m)^INSTRUMENTATION_RESULT: (\w+)=([^\r\n]*)", log)
    details = dict(records)
    accepted = re.findall(r"(?m)^INSTRUMENTATION_STATUS: downAccepted=([^\r\n]+)", log)
    if (len(details) != len(records) or "probeFailure" in details
            or details.get("release") != release or accepted != [release]
            or re.findall(r"(?m)^INSTRUMENTATION_CODE: (-?\d+)\r?$", log) != ["-1"]):
        raise Unverified("Touch injector did not acknowledge this complete contact")
    down, returned, ready, up = (int(details[key]) for key in ("downMs", "downReturnedMs", "releaseSeenMs", "upMs"))
    start, end = (event["timestamp"] for event in input_events)
    if (not down <= start <= returned <= up <= end or not start <= ready <= up
            or not 600 <= up - returned <= up - down <= 2400
            or not 600 <= end - start <= 2500 or end - up > 100):
        raise Unverified("Android touch readiness, release or native receipt timing is out of bounds")
    return dict(down_uptime_ms=down, down_ack_uptime_ms=returned, release_seen_uptime_ms=ready, up_uptime_ms=up)


def clean_png(path, viewport, buttons):
    with Image.open(path) as png:
        if png.format != "PNG" or png.size != SIZE:
            raise Unverified(f"Expected original full app canvas PNG in {path.name}")
        sx, sy = scale_for(png, viewport)
        rgb = png.convert("RGB")
    background = rgb.getpixel((0, 0))
    outside = ImageChops.difference(rgb, Image.new("RGB", SIZE, background))
    for x, y, right, bottom in buttons:
        box = (max(0, floor((x - 5) * sx)), max(0, floor((y - 5) * sy)),
               min(SIZE[0], ceil((right + 5) * sx)), min(SIZE[1], ceil((bottom + 5) * sy)))
        outside.paste((0, 0, 0), box)
    if outside.getbbox():
        # PIL RGB getbbox also covers the navigation bar and visual test swatches.
        raise Unverified(f"System chrome, overlays or markers are present in {path.name}")
    return {"path": path.name, "sha256": sha256(path.read_bytes()).hexdigest()}


def validate_pixelcopy(log):
    if "test agent: PixelCopy failed" in log:
        raise Unverified("NSH Android PixelCopy fell back to drawing Views")


def held_files(acknowledgement, screenshots):
    if json.loads(acknowledgement.read_text()) != {"status": "held"}:
        raise Unverified("Malformed held-screenshot acknowledgement")
    if len(set(screenshots)) != 2 or not all(path.is_file() for path in screenshots):
        raise Unverified("Release requires both original app PNGs")


def capture(command, output, device, diagnostics, apk, ready_seconds):
    if device != "emulator-5554" or not apk.is_file():
        raise ValueError("Clean Button capture requires the managed emulator and its locally built probe APK")
    adb = ["adb", "-s", device]

    def device_command(*args, timeout=5):
        return subprocess.check_output([*adb, *args], stderr=subprocess.STDOUT, timeout=timeout).decode("utf-8")

    if device_command("shell", "id", "-u").strip() != "0":
        raise Unverified("Clean Android Button probe needs rooted ADB on the managed emulator")
    (output / "probe-install.log").write_text(device_command("install", "-r", "-t", str(apk), timeout=30))
    app_log = output / "capture.log"
    completed = []
    allow_recovery = os.environ.get("NSH_MANAGED_ANDROID_BUTTON") == "1"
    with native_runner(command, output, diagnostics) as child:
        for theme in THEMES:
            evidence = {"theme": theme, "contacts": {}}
            finished = []
            for kind, index, count in (("enabled", 0, 3), ("disabled", 3, 5)):
                prefix = f"{theme}-clean-android-{kind}"
                def artifact(name):
                    return output / f"{prefix}-{name}"

                def app_progress(wanted):
                    current = events_since(app_log, theme)
                    if current[:len(finished)] != finished or len(current) > wanted:
                        raise Unverified("Unexpected Android Button event before its handshake")
                    if [(e.get("action"), e.get("button")) for e in current] != EXPECTED[:len(current)]:
                        raise ValueError("Android Button reported an unexpected input event")
                    return current if len(current) == wanted else None

                try:
                    timeout = ready_seconds if not completed and not finished else NEXT_READY_SECONDS
                    wait_for_request(artifact("request.json"), child, timeout)
                    original = json.loads(artifact("request.json").read_text())
                    if (original["theme"], original["button"], original["version"]) != (theme, kind, 2):
                        raise ValueError("Android Button capture request does not match this contact")
                    geo = {k: original[k] for k in ("viewport", "enabled", "disabled")}
                    if finished and geo != evidence["geometry"]:
                        raise ValueError("Button geometry changed between the contacts")
                    evidence["geometry"] = geo
                    viewport = rectangle(geo["viewport"])
                    buttons = [rectangle(geo[k]) for k in ("enabled", "disabled")]
                    if (viewport[0:2] != (0, 0) or not all(within(b, viewport, slack=0) for b in buttons)):
                        raise ValueError("Button geometry is not inside the app viewport")
                    before = clean_png(artifact("before.png"), viewport, buttons)
                    window, recovered = focus_before_input(device, artifact, subprocess.check_output,
                                                           allow_recovery=allow_recovery)
                    if recovered:
                        allow_recovery = False
                    x, y, right, bottom = rectangle(geo[kind])
                    width, height = viewport[2:]
                    px, py = round((x + right) * SIZE[0] / (2 * width)), round((y + bottom) * SIZE[1] / (2 * height))
                    app_progress(index)
                    release = f"{output.name}-{theme}-{kind}.release"
                    remote = f"/data/user/0/{PACKAGE}/files/{release}"
                    inject = [*adb, "shell", "am", "instrument", "-w", "-r", "-e", "x", str(px),
                              "-e", "y", str(py), "-e", "release", release, f"{PACKAGE}/.ButtonHoldProbe"]
                    with artifact("input.log").open("wb") as stream:
                        input_child = subprocess.Popen(inject, stdout=stream, stderr=subprocess.STDOUT)
                        try:
                            wait_for(lambda: app_progress(index + 1), input_child, seconds=8)
                            atomic_json(artifact("down.json"), {"status": "down"})
                            # During this wait, only the device watchdog can send up.
                            wait_for(artifact("held.json").is_file, input_child, seconds=3)
                            held_paths = [artifact(f"held-{n}.png") for n in (1, 2)]
                            held_files(artifact("held.json"), held_paths)
                            app_progress(index + 1)
                            device_command("shell", "touch", remote, timeout=2)
                            if input_child.wait(timeout=5):
                                raise Unverified("Android touch injector exited unsuccessfully")
                        finally:
                            # Give the device a chance to send UP before ending the host ADB client.
                            if input_child.poll() is None:
                                try:
                                    input_child.wait(timeout=5)
                                except subprocess.TimeoutExpired:
                                    input_child.kill()
                                    input_child.wait(timeout=2)
                    found = wait_for(lambda: app_progress(count), child, seconds=4)
                    timing = verify_gate(artifact("input.log").read_text(), release, found[index:index + 2])
                    atomic_json(artifact("up.json"), {"status": "up"})
                    wait_for(artifact("released.json").is_file, child)
                    focus_retried = focus_after_input(artifact, device_command, window)
                    guest = device_command("logcat", "-d", "--pid", str(window["pid"]), "-b", "main",
                                           "-v", "threadtime", "-s", "nsh:W")
                    artifact("guest-pixelcopy.log").write_text(guest)
                    validate_pixelcopy(guest)
                    held = [clean_png(path, viewport, buttons) for path in held_paths]
                    released = clean_png(artifact("released.png"), viewport, buttons)
                    scale = verify_pose(output, viewport, rectangle(geo[kind]), before, held, released, kind)
                    if any(abs(event["pageX"] - (x + right) / 2) > 1 or abs(event["pageY"] - (y + bottom) / 2) > 1
                           for event in found[index:index + 2]):
                        raise ValueError("A real touchscreen event missed the Button center")
                    if kind == "disabled":
                        check_input(found, original, "touch")
                    finished = found
                    evidence["contacts"][kind] = dict(window=window, timing=timing, before=before, held=held,
                                                       released=released, scale_y=scale,
                                                       receipts=found[index:count], launcher_recovered=recovered,
                                                       focus_after_retried=focus_retried)
                    atomic_json(artifact("report.json"), {"status": "captured"})
                except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as error:
                    for stage in ("down", "up", "report"):
                        path = artifact(f"{stage}.json")
                        if not path.exists():
                            atomic_json(path, {"status": "unverified", "reason": str(error)})
                    raise
            completed.append(evidence)
        native_status = wait_for_native_exit(child)
        if native_status:
            return native_status
    if any(events_since(app_log, item["theme"]) != [e for contact in item["contacts"].values()
           for e in contact["receipts"]] for item in completed):
        raise ValueError("Unexpected receipt after clean Android Button capture")
    atomic_json(output / "measurements.json", {"status": "captured", "themes": completed})
    return 0
