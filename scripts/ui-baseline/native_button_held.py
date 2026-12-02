"""Capture and measure the real held Button in a standalone native window."""

import argparse
import json
from math import ceil, floor
import os
from pathlib import Path
import re
import shutil
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory, mkdtemp

from PIL import Image

from native_visual_fixture import ROOT, rectangle, scale_for


MARKER = "NSH_BUTTON_HELD "
THEMES = ("light", "dark")
DEFAULT_IOS_DEVICE = "iPhone 16 Pro Max"
DEFAULT_IOS_RUNTIME = "com.apple.CoreSimulator.SimRuntime.iOS-26-2"


def default_ios_button_simulator():
    catalog = json.loads(subprocess.check_output(
        ["xcrun", "simctl", "list", "-j", "devices", "available"], cwd=ROOT, text=True, timeout=15,
    ))
    matches = [device for device in catalog["devices"].get(DEFAULT_IOS_RUNTIME, [])
               if device.get("isAvailable") is True and device["name"] == DEFAULT_IOS_DEVICE]
    if len(matches) != 1:
        raise ValueError(f"Expected one available {DEFAULT_IOS_DEVICE} on iOS 26.2, found {len(matches)}")
    udid = matches[0]["udid"]
    if not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", udid, re.IGNORECASE):
        raise ValueError(f"Invalid simulator UDID for {DEFAULT_IOS_DEVICE} on iOS 26.2")
    sdk = subprocess.check_output(["xcrun", "--sdk", "iphonesimulator", "--show-sdk-version"],
                                  cwd=ROOT, text=True, timeout=15).strip()
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", sdk):
        raise ValueError(f"Unexpected iOS simulator SDK version {sdk!r}")
    return {"name": DEFAULT_IOS_DEVICE, "udid": udid, "runtime": DEFAULT_IOS_RUNTIME, "sdk": sdk}


def button_edges(path, viewport, box):
    with Image.open(path) as raw:
        sx, sy = scale_for(raw, viewport)
        image = raw.convert("L")
    x, y, right, bottom = box
    center = (x + right) / 2 - viewport[0]
    left, right = round((center - 3) * sx), round((center + 3) * sx)
    top, bottom = round((y - viewport[1] - 4) * sy), round((bottom - viewport[1] + 4) * sy)
    if not (0 <= left < right <= image.width and 0 <= top < bottom <= image.height):
        raise ValueError(f"Button edge probe outside screenshot in {path.name}")
    profile = [median(image.crop((left, row, right, row + 1)).getdata()) for row in range(top, bottom)]
    background = median(profile[:max(1, round(2 * sy))])
    contrast = [abs(value - background) for value in profile]
    inside = median(contrast[round(7 * sy):round(11 * sy)])
    if inside < 35:
        raise ValueError(f"Button surface cannot be distinguished from its background in {path.name}")
    foreground = [i for i, delta in enumerate(contrast) if delta >= inside * 0.55]
    if not foreground or foreground[0] == 0 or foreground[-1] == len(profile) - 1:
        raise ValueError(f"Missing complete Button silhouette in {path.name}")
    return sy, (top + foreground[0], top + foreground[-1] + 1)


def measure(directory, geometry):
    theme = geometry["theme"]
    viewport = rectangle(geometry["viewport"])
    pose_groups = (("enabled", "", (1, 0)), ("disabled", "disabled-", (0, 0)))
    result = {}
    for button, prefix, expected in pose_groups:
        samples = {}
        for phase in ("before", "held", "released"):
            name = f"{theme}-{prefix}{phase}.png"
            scale, edges = button_edges(directory / name, viewport, rectangle(geometry[button]))
            samples[phase] = {
                "image": name, "edge_y_px": edges, "edge_y_pt": [row / scale for row in edges], "scale": scale,
            }
        before = samples["before"]
        for phase, want in zip(("held", "released"), expected):
            sample = samples[phase]
            scale = before["scale"]
            if sample["scale"] != scale:
                raise ValueError(f"{theme} {button} {phase} screenshot scale changed")
            offsets = [actual - base for actual, base in zip(sample["edge_y_px"], before["edge_y_px"])]
            sample["delta_y_px"] = offsets
            sample["delta_y_pt"] = [offset / scale for offset in offsets]
            # Rasterization can round a 1pt translation on a fractional scale.
            lower, upper = (max(1, floor(scale)), ceil(scale)) if want else (0, 0)
            if any(not lower <= value <= upper for value in offsets):
                raise ValueError(f"{theme} {button} {phase} expected {lower}–{upper}px ({want}pt), measured {offsets}px")
        result[button] = samples
    return result


def capture_windows(command, directory, log, ready_seconds):
    from native_button_hold_capture import (
        NEXT_READY_SECONDS, Unverified, atomic_json, native_runner, wait_for_native_exit, windows_source,
    )
    from native_button_hold_clean import capture_theme, events_since

    log_path = directory / "capture.log"
    seen = {}
    try:
        with native_runner(command, directory, log) as child:
            for theme, timeout in zip(THEMES, (ready_seconds, NEXT_READY_SECONDS)):
                capture_theme(directory, theme, log_path, child, lambda: windows_source(None), seen,
                              ready_seconds=timeout)
            status = wait_for_native_exit(child)
    except Unverified as error:
        print(f"Clean capture unverified: {error}", file=sys.stderr)
        return 2
    except (KeyError, TypeError, ValueError, OSError) as error:
        print(f"Clean capture failed: {error}", file=sys.stderr)
        return 1
    if status:
        return status
    if any(events_since(log_path, theme) != seen[theme] for theme in THEMES):
        print("Unexpected extra input receipt after clean capture", file=sys.stderr)
        return 1
    reports = [json.loads((directory / f"{theme}-sampler-report.json").read_text(
        encoding="utf-8")) for theme in THEMES]
    atomic_json(directory / "measurements.json", reports)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", required=True, choices=("linux", "ios", "windows", "android"))
    parser.add_argument("--device", help="iOS Simulator or Android emulator name or ID")
    parser.add_argument("--output", type=Path, default=ROOT / "target/native-button-held")
    parser.add_argument("--clean-windows", action="store_true",
                        help="Collect original Windows client images without diagnostic overlays")
    parser.add_argument("--clean-android-probe", type=Path,
                        help="Collect Android app-native PNGs with a locally built stationary touch probe")
    parser.add_argument("--attempt", choices=("first", "repeat"),
                        help="Retain one independent clean capture under its own evidence root")
    args = parser.parse_args()
    if args.clean_android_probe and args.platform != "android":
        parser.error("--clean-android-probe requires --platform android")
    if args.clean_windows and args.platform != "windows":
        parser.error("--clean-windows requires --platform windows")
    clean = args.clean_windows or args.clean_android_probe
    if args.attempt and not clean:
        parser.error("--attempt requires a clean Windows or Android capture")
    if args.platform in ("windows", "android") and not clean:
        parser.error("Windows and Android require --clean-windows or --clean-android-probe, respectively")
    desktop = args.platform in ("linux", "windows")
    if desktop == bool(args.device):
        parser.error("An explicit --device is required for mobile platforms only")
    output = args.output.resolve() / args.platform
    if args.attempt:
        output /= args.attempt
    output.mkdir(parents=True, exist_ok=True)
    directory = Path(mkdtemp(prefix="button-held-", dir=output))
    print(f"Fixture evidence directory {directory}", flush=True)
    work = ROOT / ".nsh"
    work.mkdir(exist_ok=True)
    log = directory / "capture.log"
    with TemporaryDirectory(prefix="button-held-", dir=work) as scratch, log.open("wb") as diagnostics:
        device = args.device
        if args.platform == "ios" and device == DEFAULT_IOS_DEVICE:
            try:
                simulator = default_ios_button_simulator()
            except (OSError, KeyError, TypeError, ValueError, subprocess.SubprocessError) as error:
                message = f"Could not resolve the default iOS Button simulator: {error}"
                diagnostics.write((message + "\n").encode())
                print(message, file=sys.stderr)
                return 1
            device = simulator["udid"]
            (directory / "simulator.json").write_text(json.dumps(simulator, indent=2) + "\n", encoding="utf-8")
        folder = Path(scratch)
        rows = [{"theme": theme, "output": directory.as_posix()} for theme in THEMES]
        folder.joinpath("ui-visual-button-held-cases.ts").write_text(
            f"export const captures = {json.dumps(rows)} as const;\n"
            f"export const desktop = {json.dumps(desktop)};\n", encoding="utf-8",
        )
        entry = folder / "button-held.test.ts"
        suffix = "-clean-android" if args.clean_android_probe else "-clean" if args.clean_windows else ""
        fixture = ROOT / f"apps/docs/tests/ui-visual-button-held{suffix}.native.ts"
        shutil.copyfile(fixture, entry)
        command = [os.environ.get("NSH_BASELINE_BASH", "bash"), "scripts/docs-web.sh", "test", entry.as_posix(),
                   "--target", args.platform, "--junit", str(directory / "native-test.xml")]
        if device:
            command += ["--device", device]
        if clean:
            from native_button_hold_capture import COLD_READY_SECONDS, WARM_READY_SECONDS

            # NSH 0.7 bundles the host test through this generated entry, separate
            # from the application. Grant only this attempt's evidence directory.
            generated_test = work / "test" / folder.name
            generated_test.mkdir(parents=True)
            try:
                evidence_root = directory.as_posix()
                permissions = {"capabilities": {"fs": {"read": [evidence_root], "write": [evidence_root]}}}
                generated_test.joinpath("nsh.json").write_text(json.dumps(permissions), encoding="utf-8")
                limits = WARM_READY_SECONDS if args.attempt == "repeat" else COLD_READY_SECONDS
                ready_seconds = limits[args.platform]
                if args.clean_android_probe:
                    from native_button_hold_android import capture

                    status = capture(command, directory, args.device, diagnostics,
                                     args.clean_android_probe.resolve(), ready_seconds)
                else:
                    status = capture_windows(command, directory, diagnostics, ready_seconds)
            finally:
                shutil.rmtree(generated_test)
        else:
            status = subprocess.run(command, cwd=ROOT, stdout=diagnostics, stderr=subprocess.STDOUT).returncode
    if status or clean:
        return status
    records = []
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        if MARKER in line:
            record, _ = json.JSONDecoder().raw_decode(line.split(MARKER, 1)[1])
            records.append(record)
    if sorted(record["theme"] for record in records) != sorted(THEMES):
        raise ValueError("Expected one Button measurement per theme")
    report = [{"geometry": record, "poses": measure(directory, record)} for record in records]
    directory.joinpath("measurements.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
