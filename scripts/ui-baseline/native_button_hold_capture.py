"""Collect original PNGs for a native Button fixture while the NSH test is running.

Run alongside the test process. A theme request names the original SDK
before PNG and the viewport/button/marker layout boxes. The ready JSON
identifies exactly one original display-to-viewport crop. The test keeps its
window open until the sampler writes its report after the finished marker.
"""

import argparse
from io import BytesIO
import json
from math import ceil, floor
from pathlib import Path
import re
import subprocess
import time

from PIL import Image

from native_visual_fixture import rectangle, scale_for, within
from native_button_hold_frame import marker_at


NSH_CLASS = "NshWindow"
PIXEL_LAUNCHER = "com.google.android.apps.nexuslauncher"
REST = (0x3F, 0x48, 0xCC)
ACTIVATIONS_ZERO = (0x33, 0x33, 0x33)


def png_image(data):
    with Image.open(BytesIO(data)) as raw:
        if raw.format != "PNG":
            raise ValueError("Sampler did not receive an original PNG")
        return raw.convert("RGBA")


def png_bytes(image):
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def identify_display(platform, native_before, display, request):
    viewport = rectangle(request["viewport"])
    boxes = {key: rectangle(request[key]) for key in (
        "phase_region", "activation_region", "enabled", "disabled",
    )}
    if not all(within(value, viewport, slack=0) for value in boxes.values()):
        raise ValueError("Required regions are outside the fixture viewport")
    scale = scale_for(native_before, viewport)
    if marker_at(native_before, boxes["phase_region"], viewport, scale, {"rest": REST}, 0) != "rest":
        raise ValueError("The native before screenshot lacks the Button rest phase")
    if marker_at(native_before, boxes["activation_region"], viewport, scale, {"zero": ACTIVATIONS_ZERO}, 0) != "zero":
        raise ValueError("The native before screenshot lacks the Button zero-activation marker")

    sx, sy = scale
    width, height = native_before.size
    if display.width != width or display.height < height or (platform == "windows" and display.height != height):
        raise ValueError("The native screenshot and original display cannot share a client-sized integer crop")

    # Compare the complete swatches and their border so their solid interiors
    # cannot admit several neighboring crop offsets. Also verify both buttons.
    fingerprints = []
    for x, y, right, bottom in boxes.values():
        region = (
            max(0, floor((x - viewport[0] - 2) * sx)),
            max(0, floor((y - viewport[1] - 2) * sy)),
            min(width, ceil((right - viewport[0] + 2) * sx)),
            min(height, ceil((bottom - viewport[1] + 2) * sy)),
        )
        fingerprints.append((region, native_before.crop(region).convert("RGB").tobytes()))

    offsets = []
    for offset in range(display.height - height + 1):
        if all(display.crop((x, y + offset, right, bottom + offset)).convert("RGB").tobytes() == expected
               for (x, y, right, bottom), expected in fingerprints):
            offsets.append(offset)
    if len(offsets) != 1:
        raise ValueError(f"Expected one client crop matching the native before PNG, found {len(offsets)}")
    top = offsets[0]
    return (0, top, width, top + height)


def android_source(device, *, execute=subprocess.check_output):
    command = ["adb", "-s", device, "exec-out", "screencap", "-p"]
    return lambda: execute(command, timeout=5), {"backend": "adb-screencap", "device": device}


def clear_launcher_dialog(device, diagnostics, *, execute=subprocess.check_output):
    if device != "emulator-5554":
        raise ValueError("Launcher recovery requires the managed Android emulator")
    adb = ["adb", "-s", device, "shell"]
    windows = execute([*adb, "dumpsys", "window", "windows"], timeout=3, stderr=subprocess.STDOUT)
    diagnostics.write_bytes(windows)
    focused = re.findall(
        rb"^\s*mCurrentFocus=Window\{[^\r\n]*\bu\d+ +Application Not Responding: ([a-zA-Z0-9_.]+)\}",
        windows, flags=re.MULTILINE,
    )
    if focused != [PIXEL_LAUNCHER.encode("ascii")]:
        return False
    response = execute([*adb, "am", "force-stop", PIXEL_LAUNCHER], timeout=3, stderr=subprocess.STDOUT)
    diagnostics.with_suffix(".force-stop.log").write_bytes(response)
    return True


def select_window(candidates, title):
    eligible = [candidate for candidate in candidates if title is None or candidate["title"] == title]
    if len(eligible) != 1:
        raise ValueError(f"Expected one visible {NSH_CLASS} client (title={title!r}), found {len(eligible)}")
    return eligible[0]


def windows_source(title):
    import ctypes
    from ctypes import wintypes as win

    from desktop_motion import window_capture

    user = ctypes.WinDLL("user32", use_last_error=True)
    user.SetProcessDPIAware()
    callback = ctypes.WINFUNCTYPE(win.BOOL, win.HWND, win.LPARAM)

    def bind(name, result, *args):
        method = getattr(user, name)
        method.argtypes, method.restype = args, result
        return method

    enum = bind("EnumWindows", win.BOOL, callback, win.LPARAM)
    visible = bind("IsWindowVisible", win.BOOL, win.HWND)
    name_of = bind("GetClassNameW", ctypes.c_int, win.HWND, win.LPWSTR, ctypes.c_int)
    title_of = bind("GetWindowTextW", ctypes.c_int, win.HWND, win.LPWSTR, ctypes.c_int)
    owner_of = bind("GetWindowThreadProcessId", win.DWORD, win.HWND, ctypes.POINTER(win.DWORD))

    def owner(hwnd):
        pid = win.DWORD()
        owner_of(hwnd, ctypes.byref(pid))
        return pid.value

    candidates = []

    @callback
    def collect(hwnd, _):
        kind = ctypes.create_unicode_buffer(128)
        name_of(hwnd, kind, len(kind))
        if visible(hwnd) and kind.value == NSH_CLASS:
            heading = ctypes.create_unicode_buffer(1024)
            title_of(hwnd, heading, len(heading))
            candidates.append({"hwnd": hwnd, "pid": owner(hwnd), "title": heading.value})
        return True

    if not enum(collect, 0):
        raise ctypes.WinError(ctypes.get_last_error())
    target = select_window(candidates, title)
    hwnd = target["hwnd"]
    if not target["pid"]:
        raise ValueError("The unique NSH client has no process identity")
    grab_client = window_capture("windows", target["title"], window=hwnd)

    def capture():
        if not visible(hwnd) or owner(hwnd) != target["pid"]:
            raise ValueError("The matched NSH window changed during capture")
        return png_bytes(grab_client())

    return capture, {"backend": "client-printwindow", **target}


def atomic_json(path, data):
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def sample(output, theme, platform, open_source, *, clock=time.perf_counter_ns, pause=time.sleep,
           wait_seconds=1200, capture_seconds=20, recover_launcher=None):
    prefix = output / f"{theme}-sampler"
    request_path = Path(f"{prefix}-request.json")
    ready_path = Path(f"{prefix}-ready.json")
    finish_path = Path(f"{prefix}-finished.json")
    report_path = Path(f"{prefix}-report.json")
    raw_dir = output / f"{theme}-samples"
    report = {"platform": platform, "theme": theme, "clock": "host monotonic ns", "samples": []}

    def grab():
        # perf_counter uses QPC on Windows, including for rapid terminal samples.
        started = clock()
        data = capture()
        finished = clock()
        image = png_image(data)
        if image.size != tuple(report.get("display_pixels", image.size)):
            raise ValueError("Original capture dimensions changed")
        previous = report["samples"][-1]["time"] if report["samples"] else -1
        if finished < started or started < previous or finished <= previous:
            raise ValueError("Capture times are not strictly increasing")
        path = raw_dir / f"{len(report['samples']):06}.png"
        path.write_bytes(data)
        report["samples"].append({"path": path.relative_to(output).as_posix(),
                                  "capture_started_ns": started, "time": finished})
        return image

    if ready_path.exists() or report_path.exists() or raw_dir.exists():
        raise ValueError(f"Sampler paths already exist for {theme}. Use a fresh output directory.")
    try:
        deadline = clock() + int(wait_seconds * 1e9)
        while not request_path.exists() and clock() < deadline:
            pause(0.04)
        if not request_path.exists():
            raise ValueError("The fixture did not request sampling before the startup deadline")
        if finish_path.exists():
            raise ValueError("The fixture finished before the sampler was ready")
        request = json.loads(request_path.read_text(encoding="utf-8"))
        if request.get("version") not in (1, 2) or request.get("theme") != theme:
            raise ValueError("Unexpected sampler request schema or theme")
        before_path = (output / request["before"]).resolve()
        if not before_path.is_relative_to(output.resolve()):
            raise ValueError("The original native before PNG must be in this capture output")
        native_before = png_image(before_path.read_bytes())
        capture, identity = open_source()
        report.update(identity)
        raw_dir.mkdir()
        display = grab()
        report["display_pixels"] = display.size
        try:
            report["viewport_crop_px"] = identify_display(platform, native_before, display, request)
        except ValueError:
            diagnostics = Path(f"{prefix}-obstructed-focus.log")
            if not recover_launcher or not recover_launcher(diagnostics):
                raise
            rejected = report["samples"].pop()
            rejected_path = output / rejected["path"]
            rejected_path.rename(Path(f"{prefix}-obstructed-display.png"))
            rejected["path"] = f"{prefix.name}-obstructed-display.png"
            report["readiness_recovery"] = {"reason": "focused Pixel Launcher ANR", "obstructed": rejected,
                                            "windows": diagnostics.name,
                                            "force_stop": diagnostics.with_suffix(".force-stop.log").name}
            pause(0.25)
            display = grab()
            report["viewport_crop_px"] = identify_display(platform, native_before, display, request)
        atomic_json(ready_path, {"status": "ready", **report})
        deadline = clock() + int(capture_seconds * 1e9)
        while not finish_path.exists() and clock() < deadline:
            pause(0.012)
            grab()
        if not finish_path.exists():
            raise ValueError("The fixture did not signal completion before the capture deadline")
        grab()
        report["status"] = "captured"
    except (KeyError, OSError, TypeError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        report.update(status="unverified", reason=str(error))
        if not ready_path.exists():
            atomic_json(ready_path, {"status": "unverified", "reason": str(error)})
    atomic_json(report_path, report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", required=True, choices=("android", "windows"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--device", help="ADB device serial, required for Android")
    parser.add_argument("--title", help="Optional exact Windows client title")
    parser.add_argument("--theme", choices=("light", "dark"), action="append")
    args = parser.parse_args()
    if (args.platform == "android") != bool(args.device) or (args.platform == "android" and args.title):
        parser.error("Use --device for Android and optionally --title for Windows")
    output = args.output.resolve()
    output.mkdir(exist_ok=True, parents=True)
    factory = (lambda: android_source(args.device)) if args.platform == "android" else (lambda: windows_source(args.title))
    reports = [sample(output, theme, args.platform, factory) for theme in (args.theme or ["light", "dark"])]
    return 0 if all(report["status"] == "captured" for report in reports) else 2


if __name__ == "__main__":
    raise SystemExit(main())
