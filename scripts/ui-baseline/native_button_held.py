"""Capture and measure the real held Button on Linux or iOS."""

import argparse
import json
from math import ceil, floor
import os
from pathlib import Path
import shutil
from statistics import median
import subprocess
from tempfile import TemporaryDirectory, mkdtemp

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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", required=True, choices=("linux", "ios"))
    parser.add_argument("--device", help="iOS Simulator name or UDID")
    parser.add_argument("--output", type=Path, default=ROOT / "target/native-button-held")
    args = parser.parse_args()
    desktop = args.platform == "linux"
    if desktop == bool(args.device):
        parser.error("An explicit --device is required for iOS only")
    output = args.output.resolve() / args.platform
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
        fixture = ROOT / "apps/docs/tests/ui-visual-button-held.native.ts"
        shutil.copyfile(fixture, entry)
        command = [os.environ.get("NSH_BASELINE_BASH", "bash"), "scripts/docs-web.sh", "test", entry.as_posix(),
                   "--target", args.platform, "--junit", str(directory / "native-test.xml")]
        if args.device:
            command += ["--device", args.device]
        status = subprocess.run(command, cwd=ROOT, stdout=diagnostics, stderr=subprocess.STDOUT).returncode
    if status:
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
