"""Capture a standalone native Dropdown Menu fixture for visual review."""

import argparse
import json
import math
import os
from pathlib import Path
import platform as host_platform
import shutil
import subprocess
from tempfile import TemporaryDirectory, mkdtemp

from PIL import Image


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CASE = "dropdown-menu-default-open"
FIXTURE = json.loads(HERE.joinpath("visual-fixtures.json").read_text(encoding="utf-8"))[CASE]
CANVAS = FIXTURE["canvas"]
THEMES = FIXTURE["themes"]
MOBILE = ("android", "ios")
BOUNDS_MARKER = "NSH_VISUAL_FIXTURE "


def rectangle(box):
    if not box or box.get("hidden", True) or box.get("clipped", True):
        raise ValueError("A required fixture region is missing, hidden or clipped")
    x, y, width, height = (box[k] for k in ("x", "y", "width", "height"))
    if not all(map(math.isfinite, (x, y, width, height))) or width <= 0 or height <= 0:
        raise ValueError("A fixture region has invalid bounds")
    return x, y, x + width, y + height


def within(inner, outer, slack=0.01):
    return all(inner[i] >= outer[i] - slack for i in (0, 1)) and all(
        inner[i] <= outer[i] + slack for i in (2, 3)
    )


def dimensions(box):
    return box[2] - box[0], box[3] - box[1]


def scale_for(image, viewport):
    width, height = dimensions(viewport)
    x_scale, y_scale = image.width / width, image.height / height
    if abs(x_scale - y_scale) > max(x_scale, y_scale) * 0.005:
        raise ValueError("Raw screenshot does not match the viewport and uniform device scale")
    return x_scale, y_scale


def desktop_canvas(raw_name, geometry, viewport):
    canvas = rectangle(geometry.get("canvas"))
    expected = CANVAS["width"], CANVAS["height"]
    if not within(canvas, viewport) or any(abs(a - b) > 0.51 for a, b in zip(dimensions(canvas), expected)):
        raise ValueError(f"The fixed {expected[0]}×{expected[1]} canvas is outside the viewport or has the wrong size")
    if any(abs(a - b) > 0.51 for a, b in zip(canvas, viewport)):
        raise ValueError("The desktop client area is not the requested fixture canvas")
    trigger = rectangle(geometry.get("trigger"))
    popup = rectangle(geometry.get("popup"))
    if not within(trigger, canvas) or not within(popup, canvas):
        raise ValueError("The complete trigger and menu are outside the fixed fixture canvas")
    for key in ("first", "last"):
        if not within(rectangle(geometry.get(key)), popup):
            raise ValueError("A menu endpoint is outside the popup")
    if popup[1] < trigger[3] - 1 or abs(popup[0] - trigger[0]) > 1:
        raise ValueError("The desktop menu did not open below and aligned with its trigger")

    return raw_name


def read_geometry(log):
    results = {}
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        if BOUNDS_MARKER not in line:
            continue
        value, _ = json.JSONDecoder().raw_decode(line.split(BOUNDS_MARKER, 1)[1])
        theme = value["theme"]
        if theme not in THEMES or theme in results:
            raise ValueError("Unexpected or duplicate native fixture theme metadata")
        results[theme] = value
    return results


def capture(platform, device, directory):
    mobile = platform in MOBILE
    rows = [{"theme": theme, "output": (directory / f"{theme}-window.png").as_posix()} for theme in THEMES]
    work = ROOT / ".nsh"
    work.mkdir(exist_ok=True)
    log = directory / "capture.log"
    with TemporaryDirectory(prefix="ui-visual-fixture-", dir=work) as temporary, log.open("wb") as diagnostics:
        folder = Path(temporary)
        config = folder / "ui-visual-fixture-cases.ts"
        config.write_text(
            f"export const canvas = {json.dumps(CANVAS)};\n"
            f"export const captures = {json.dumps(rows)} as const;\n"
            f"export const mobile = {json.dumps(mobile)};\n"
            f"export const settleMs = {3000 if platform == 'android' else 1200};\n", encoding="utf-8"
        )
        entry = folder / "ui-visual-fixture.test.ts"
        shutil.copyfile(ROOT / "apps/docs/tests/ui-visual-fixture.native.ts", entry)
        command = [os.environ.get("NSH_BASELINE_BASH", "bash"), "scripts/docs-web.sh", "test", entry.as_posix(),
                   "--target", platform, "--junit", (directory / "native-test.xml").as_posix()]
        if device:
            command += ["--device", device]
        environment = os.environ.copy()
        if platform == "linux":
            environment.update(GSK_RENDERER="cairo", GDK_SCALE="1", GDK_DPI_SCALE="1",
                               FONTCONFIG_FILE=str(HERE / "fonts.conf"), XDG_CONFIG_HOME=str(HERE / "linux-config"))
        return subprocess.run(command, cwd=ROOT, env=environment, stdout=diagnostics, stderr=subprocess.STDOUT).returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", required=True, choices=("linux", "windows", *MOBILE))
    parser.add_argument("--case", choices=(CASE,), default=CASE)
    parser.add_argument("--device")
    parser.add_argument("--output", type=Path, default=ROOT / "target/ui-visual-fixture")
    args = parser.parse_args()
    mobile = args.platform in MOBILE
    if mobile != bool(args.device):
        parser.error("An explicit --device is required for Android or iOS only")
    output = args.output.resolve() / args.platform
    output.mkdir(parents=True, exist_ok=True)
    directory = Path(mkdtemp(prefix=f"{args.case}-", dir=output))
    print(f"Fixture evidence directory {directory}", flush=True)
    version = subprocess.check_output(["nsh", "--version"], cwd=ROOT, text=True).strip()
    source = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    status = capture(args.platform, args.device, directory)
    log = directory / "capture.log"
    rows = []
    try:
        geometry = read_geometry(log)
    except (KeyError, TypeError, ValueError) as error:
        print(f"Invalid fixture capture log ({error})")
        status = status or 1
        geometry = {}
    expected_presentations = {
        "android": ("touch-sheet",),
        "ios": ("anchored", "touch-sheet"),
    }.get(args.platform, ("anchored",))
    for theme in THEMES:
        raw = directory / f"{theme}-window.png"
        row = {"theme": theme, "presentation": None,
               "reference": "unavailable", "raw": raw.name if raw.is_file() else None, "geometry": geometry.get(theme)}
        try:
            if not raw.is_file() or theme not in geometry:
                raise ValueError("Capture or native geometry is missing")
            presentation = geometry[theme].get("presentation")
            if presentation not in expected_presentations:
                raise ValueError("Unexpected or missing native menu presentation")
            row["presentation"] = presentation
            with Image.open(raw) as image:
                if image.format != "PNG":
                    raise ValueError("The raw native capture is not a PNG")
                image.load()
                viewport = rectangle(geometry[theme].get("viewport"))
                scale = scale_for(image, viewport)
                row["scale"] = dict(zip(("x", "y"), scale))
                if mobile:
                    popup = rectangle(geometry[theme].get("popup"))
                    if not within(popup, viewport):
                        raise ValueError("The native menu extends outside the device viewport")
                    for key in ("first", "last"):
                        if not within(rectangle(geometry[theme].get(key)), popup):
                            raise ValueError("A menu endpoint is outside the native menu")
                    row["image"] = raw.name
                else:
                    row["image"] = desktop_canvas(raw.name, geometry[theme], viewport)
                    row["presentation"] = "anchored-below"
                    row["reference"] = "anchored-reference-candidate"
        except (KeyError, OSError, TypeError, ValueError) as error:
            row["reason"] = str(error)
            status = status or 1
        if mobile and row["presentation"]:
            note = ("This device uses a touch sheet. The pinned shadcn open state is an anchored menu."
                    if row["presentation"] == "touch-sheet"
                    else "The anchored native menu is captured in the full device viewport.")
            row["reason"] = " ".join(filter(None, (row.get("reason"), note)))
        rows.append(row)
    report = {"schema_version": 1, "case": CASE, "canvas": CANVAS, "source": source,
              "platform": args.platform, "device": args.device, "renderer": version,
              "runner": host_platform.platform(), "locale": "en-US", "reduced_motion": True,
              "shadcn": FIXTURE["shadcn"], "captures": rows}
    (directory / "result.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return int(bool(status))


if __name__ == "__main__":
    raise SystemExit(main())
