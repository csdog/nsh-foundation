"""Capture and measure the real held Button in a standalone native window."""

import argparse
import json
from math import ceil, floor
import os
from pathlib import Path
import shutil
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory, mkdtemp
import time

from PIL import Image

from native_visual_fixture import ROOT, rectangle, scale_for


MARKER = "NSH_BUTTON_HELD "
THEMES = ("light", "dark")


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


def capture_external(command, directory, platform, device, log, *, clean_windows=False):
    from native_button_hold_capture import android_source, clear_launcher_dialog, sample, windows_source

    factory = (lambda: android_source(device)) if platform == "android" else (lambda: windows_source(None))
    with subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT) as child:
        if clean_windows:
            from native_button_hold_clean import capture_theme, events_since
            from native_button_hold_frame import Unverified

            log_path = directory / "capture.log"
            seen = {}
            try:
                for theme in THEMES:
                    capture_theme(directory, theme, log_path, child, factory, seen)
            except Unverified as error:
                print(f"Clean capture unverified: {error}", file=sys.stderr)
                return 2
            except (KeyError, TypeError, ValueError, OSError) as error:
                print(f"Clean capture failed: {error}", file=sys.stderr)
                return 1
            status = child.wait()
            if status:
                return status
            if any(events_since(log_path, theme) != seen[theme] for theme in THEMES):
                print("Unexpected extra input receipt after clean capture", file=sys.stderr)
                return 1
            reports = [json.loads((directory / f"{theme}-sampler-report.json").read_text(
                encoding="utf-8")) for theme in THEMES]
            directory.joinpath("measurements.json").write_text(
                json.dumps(reports, indent=2) + "\n", encoding="utf-8")
            return 0
        for theme in THEMES:
            request = directory / f"{theme}-sampler-request.json"
            # Cold builds can take longer than a test case. Wait for the real window
            # or the exit of its owning test process, then start timed sampling.
            while not request.exists():
                if child.poll() is not None:
                    return child.returncode or 1
                time.sleep(0.04)
            recover_launcher = None
            if platform == "android" and os.environ.get("NSH_MANAGED_ANDROID_BUTTON") == "1":
                recover_launcher = lambda path: clear_launcher_dialog(device, path)
            sample(directory, theme, platform, factory, wait_seconds=0, recover_launcher=recover_launcher)
        return child.wait()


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
                        help="Retain one independent Android clean capture under its own evidence root")
    args = parser.parse_args()
    if args.clean_android_probe and args.platform != "android":
        parser.error("--clean-android-probe requires --platform android")
    if args.clean_windows and args.platform != "windows":
        parser.error("--clean-windows requires --platform windows")
    if args.attempt and not args.clean_android_probe:
        parser.error("--attempt requires --clean-android-probe")
    desktop = args.platform in ("linux", "windows")
    external = args.platform in ("android", "windows")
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
        folder = Path(scratch)
        rows = [{"theme": theme, "output": directory.as_posix()} for theme in THEMES]
        folder.joinpath("ui-visual-button-held-cases.ts").write_text(
            f"export const captures = {json.dumps(rows)} as const;\n"
            f"export const desktop = {json.dumps(desktop)};\n", encoding="utf-8",
        )
        entry = folder / "button-held.test.ts"
        if args.clean_android_probe:
            suffix = "-clean-android"
        else:
            suffix = "-clean" if args.clean_windows else "-external" if external else ""
        fixture = ROOT / f"apps/docs/tests/ui-visual-button-held{suffix}.native.ts"
        shutil.copyfile(fixture, entry)
        command = [os.environ.get("NSH_BASELINE_BASH", "bash"), "scripts/docs-web.sh", "test", entry.as_posix(),
                   "--target", args.platform, "--junit", str(directory / "native-test.xml")]
        if args.device:
            command += ["--device", args.device]
        if external:
            # NSH 0.7 bundles the host test through this generated entry, separate
            # from the application. Grant only this attempt's evidence directory.
            generated_test = work / "test" / folder.name
            generated_test.mkdir(parents=True)
            try:
                evidence_root = directory.as_posix()
                permissions = {"capabilities": {"fs": {"read": [evidence_root], "write": [evidence_root]}}}
                generated_test.joinpath("nsh.json").write_text(json.dumps(permissions), encoding="utf-8")
                if args.clean_android_probe:
                    from native_button_hold_android import capture

                    status = capture(command, directory, args.device, diagnostics, args.clean_android_probe.resolve())
                else:
                    status = capture_external(command, directory, args.platform, args.device, diagnostics,
                                              clean_windows=args.clean_windows)
            finally:
                shutil.rmtree(generated_test)
        else:
            status = subprocess.run(command, cwd=ROOT, stdout=diagnostics, stderr=subprocess.STDOUT).returncode
    if status or args.clean_windows or args.clean_android_probe:
        return status
    if external:
        with directory.joinpath("measurements.json").open("wb") as report:
            return subprocess.run([
                sys.executable, str(Path(__file__).with_name("native_button_hold_verify.py")),
                "--platform", args.platform, "--output", str(directory), "--log", str(log),
            ], cwd=ROOT, stdout=report).returncode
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
