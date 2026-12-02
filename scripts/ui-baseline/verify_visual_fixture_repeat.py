"""Verify two downloaded Dropdown Menu fixture runs without modifying their artifacts."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path
import re

from PIL import Image, ImageChops

from native_visual_fixture import CANVAS, CASE, FIXTURE, HERE, MOBILE, THEMES, desktop_canvas, rectangle, scale_for, within


PLATFORMS = ("web", "linux", "windows", *MOBILE)
DEMO = "apps/v4/examples/base/dropdown-menu-demo.tsx"
SIZE = CANVAS["width"], CANVAS["height"]
ANDROID_HOST = re.compile(r"Linux-(\d+\.\d+\.\d+)-\d+-[a-z0-9-]+-x86_64-with-glibc(\d+\.\d+)")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def artifact(root, platform):
    directory = root / f"{platform}-visual-fixture-report-{CASE}"
    if platform == "web":
        return directory, read_json(directory / "web-result.json")
    reports = sorted(directory.glob(f"{CASE}-*/result.json"))
    require(len(reports) == 1, "Expected exactly one native fixture result")
    return reports[0].parent, read_json(reports[0])


def open_png(path):
    with Image.open(path) as image:
        require(image.format == "PNG", f"{path.name} must be a PNG")
        return image.convert("RGBA")


def web_bounds(box):
    return rectangle({"hidden": False, "clipped": False, **box})


def validate_anchored(anchor, popup):
    canvas = (0, 0, *SIZE)
    require(within(anchor, canvas) and within(popup, canvas), "Trigger or menu is outside the fixed canvas")
    require(popup[1] >= anchor[3] - 0.5 and abs(popup[0] - anchor[0]) <= 1,
            "Menu does not open below and aligned with its trigger")


def capture_row(platform, directory, row):
    theme = row["theme"]
    name = f"nsh-{CASE}-{theme}.png" if platform == "web" else f"{theme}-window.png"
    require(row["image"] == name, f"Unexpected capture filename for {theme}")
    path = directory / name
    if platform != "web":
        require(row["raw"] == name, "Expected the original native window PNG")
    validate_capture_geometry(platform, row, path)
    return path


def validate_capture_geometry(platform, row, path):
    with open_png(path) as image:
        if platform == "web":
            require(image.size == SIZE, "Web screenshot does not match the canvas")
            validate_anchored(web_bounds(row["trigger"]), web_bounds(row["menu"]))
            return
        geometry = row["geometry"]
        require(geometry["theme"] == row["theme"], "Native geometry theme differs from the capture")
        viewport = rectangle(geometry["viewport"])
        x, y = scale_for(image, viewport)
        require(row["scale"] == {"x": x, "y": y}, "Reported native scale differs from the PNG")
        if platform in MOBILE:
            allowed = ("touch-sheet",) if platform == "android" else ("touch-sheet", "anchored")
            require(row["presentation"] in allowed and row["presentation"] == geometry["presentation"]
                    and row["reference"] == "unavailable", "Invalid mobile menu presentation or reference")
            popup = rectangle(geometry["popup"])
            require(within(popup, viewport), "Menu extends outside the device viewport")
            require(all(within(rectangle(geometry[key]), popup) for key in ("first", "last")),
                    "A menu endpoint is outside the popup")
        else:
            require(row["presentation"] == "anchored-below" and geometry["presentation"] == "anchored"
                    and row["reference"] == "anchored-reference-candidate", "Invalid desktop menu presentation")
            desktop_canvas(path.name, geometry, viewport)


def validate_capture_report(report, platform, source):
    require(isinstance(report, dict) and report.get("source") == source
            and report.get("case") == CASE and report.get("platform") == platform
            and report.get("canvas") == CANVAS and report.get("shadcn") == FIXTURE["shadcn"],
            "Unexpected source, fixture case, platform, canvas, or shadcn pin")
    require(isinstance(report.get("renderer"), str) and report["renderer"], "Missing renderer")
    if platform == "web":
        require(report.get("scale") == 1, "Unexpected Web device scale")
    else:
        require(report.get("schema_version") == 1 and report.get("runner") and report.get("locale") == "en-US"
                and report.get("reduced_motion") is True and bool(report.get("device")) == (platform in MOBILE),
                "Unexpected native capture environment or missing device")
    captures = report["captures"]
    require(sorted(row["theme"] for row in captures) == sorted(THEMES), "Expected exactly one screenshot per theme")
    return {**report, "captures": sorted(captures, key=lambda row: row["theme"])}


def capture_run(root, platform, source):
    directory, report = artifact(root, platform)
    report = validate_capture_report(report, platform, source)
    return report, {row["theme"]: capture_row(platform, directory, row) for row in report["captures"]}


def validate_shadcn_provenance(directory, provenance, web):
    revision = FIXTURE["shadcn"]["revision"]
    require(provenance["fixture"] == CASE and provenance["sourceRevision"] == revision
            and provenance["fixtureSha256"] == digest(HERE / "visual-fixtures.json")
            and provenance["example"] == f"https://github.com/shadcn-ui/ui/blob/{revision}/{DEMO}",
            "Unexpected pinned shadcn source or fixture inputs")
    require(provenance["viewport"] == CANVAS and provenance["deviceScaleFactor"] == web["scale"]
            and f"Chromium {provenance['browser']}" == web["renderer"]
            and provenance["locale"] == "en-US" and provenance["reducedMotion"] == "reduce"
            and provenance["iconLibrary"] == "lucide", "The shadcn and NSH browser environments differ")
    require(provenance["packageLockSha256"] == digest(directory / "package-lock.json"),
            "The shadcn lockfile does not match its provenance")
    source_hashes = provenance["sourceSha256"]
    hashes = [source_hashes[DEMO], *source_hashes.values(), provenance["fontSha256"], provenance["runnerSha256"]]
    require(all(re.fullmatch(r"[0-9a-f]{64}", value) for value in hashes), "Incomplete shadcn source provenance")
    for theme in THEMES:
        layout = provenance["measurements"][theme]
        validate_anchored(web_bounds(layout["trigger"]), web_bounds(layout["openPanel"]))


def shadcn_run(root, web):
    directory = root / f"web-visual-fixture-report-{CASE}" / "shadcn" / "dropdown-menu"
    provenance = read_json(directory / "provenance.json")
    validate_shadcn_provenance(directory, provenance, web)
    images = {}
    for theme in THEMES:
        name = f"{CASE}-{theme}.png"
        path = directory / name
        require(provenance["images"][name] == digest(path), f"The shadcn {theme} PNG does not match its provenance")
        with open_png(path) as image:
            require(image.size == SIZE, f"The shadcn {theme} PNG does not match the canvas")
        images[theme] = path
    return {key: value for key, value in provenance.items() if key != "images"}, images


def same_android_host_environment(first, second):
    if not isinstance(first, str) or not isinstance(second, str):
        return False
    a, b = ANDROID_HOST.fullmatch(first), ANDROID_HOST.fullmatch(second)
    return a is not None and b is not None and a.groups() == b.groups()


def compare_metadata(scope, metadata, repeat_metadata, report):
    for key in sorted(metadata.keys() | repeat_metadata.keys()):
        before, after = metadata.get(key), repeat_metadata.get(key)
        if before == after:
            continue
        if scope == "android" and key == "runner" and same_android_host_environment(before, after):
            report["environment_variations"].append({
                "platform": scope, "field": key, "first": before, "second": after,
            })
        else:
            report["mismatches"].append(f"{scope}: {key} differs")


def compare(scope, first, second, report):
    metadata, images = first
    repeat_metadata, repeat_images = second
    compare_metadata(scope, metadata, repeat_metadata, report)
    for theme in THEMES:
        left, right = images[theme], repeat_images[theme]
        with open_png(left) as a, open_png(right) as b:
            match = a.size == b.size and a.tobytes() == b.tobytes()
            if not match and scope == "shadcn":
                red, green, blue, alpha = ImageChops.difference(a, b).split()
                delta = ImageChops.lighter(ImageChops.lighter(red, green), ImageChops.lighter(blue, alpha))
                report["reference_variations"].append({
                    "theme": theme, "different_pixels": a.width * a.height - delta.histogram()[0],
                    "max_channel_delta": delta.getextrema()[1],
                })
        report["images"].append({"platform": scope, "theme": theme, "first_sha256": digest(left),
                                 "second_sha256": digest(right), "pixels_equal": match})
        if not match and scope != "shadcn":
            report["mismatches"].append(f"{scope}/{theme}: PNG pixels differ")


def verify(roots, source, runs):
    report = {"case": CASE, "source": source, "first": {"run": runs[0], "path": str(roots[0])},
              "second": {"run": runs[1], "path": str(roots[1])}, "images": [], "mismatches": [],
              "reference_variations": [], "environment_variations": []}
    for platform in PLATFORMS:
        try:
            first, second = (capture_run(root, platform, source) for root in roots)
            compare(platform, first, second, report)
            if platform == "web":
                compare("shadcn", shadcn_run(roots[0], first[0]), shadcn_run(roots[1], second[0]), report)
        except (KeyError, OSError, TypeError, ValueError) as error:
            report["mismatches"].append(f"{platform}: {error}")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path, help="First directory from gh run download")
    parser.add_argument("second", type=Path, help="Second directory from gh run download")
    parser.add_argument("--source", required=True, help="Full, frozen source commit SHA")
    parser.add_argument("--first-run", required=True, type=int)
    parser.add_argument("--second-run", required=True, type=int)
    args = parser.parse_args()
    roots = args.first.resolve(), args.second.resolve()
    runs = args.first_run, args.second_run
    if roots[0] == roots[1] or runs[0] == runs[1] or min(runs) < 1:
        parser.error("Choose separate artifact directories and distinct positive run IDs")
    if not re.fullmatch(r"[0-9a-f]{40}", args.source):
        parser.error("--source must be a full commit SHA")
    report = verify(roots, args.source, runs)
    print(json.dumps(report, separators=(",", ":")))
    return int(bool(report["mismatches"]))


if __name__ == "__main__":
    raise SystemExit(main())
