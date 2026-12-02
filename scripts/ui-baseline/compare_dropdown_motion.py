"""Review two full-frame captures of the same standalone Web Dropdown Menu motion."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from math import isfinite
from pathlib import Path
import re

from PIL import Image, ImageChops

from animation import TOLERANCE
from visual_fixture_dropdown_motion import CANVAS, CHECKPOINTS, FIXTURE, MOTION_CASE, STATIC_CASE, frame_name


def require(prerequisite, message):
    if not prerequisite:
        raise ValueError(message)


def measured_bounds(bounds):
    x, y, width, height = (bounds[key] for key in ("x", "y", "width", "height"))
    return (all(type(value) in (int, float) and isfinite(value) for value in (x, y, width, height))
            and width > 0 and height > 0 and 0 <= x <= CANVAS["width"] - width
            and 0 <= y <= CANVAS["height"] - height)


def read_capture(folder, checkout):
    data = json.loads((folder / "motion-result.json").read_text(encoding="utf-8"))
    require(data["case"] == MOTION_CASE and data["fixture"] == STATIC_CASE and data["mode"] == "opacity-motion",
            "Unexpected motion fixture")
    require(data["checkout_revision"] == checkout, "Unexpected source checkout")
    require(data["canvas"] == CANVAS and type(data["scale"]) is int and data["scale"] == 1,
            "Expected full 384 × 480 captures at scale 1")
    require(data["reduced_motion"] is False, "Expected ordinary motion")
    require(isinstance(data["renderer"], str) and data["renderer"].startswith("Chromium "), "Missing Chromium renderer")
    package = data["package"]
    require(data["package_stable"] is True and package["format"] == "nsh-web-package-v1"
            and type(package["files"]) is int and package["files"] > 0 and re.fullmatch(r"[a-f0-9]{64}", package["sha256"]),
            "Missing, unstable or invalid served package")
    themes = {entry["theme"]: entry for entry in data["captures"]}
    require(themes.keys() == set(FIXTURE["themes"]) and len(themes) == len(data["captures"]), "Expected both distinct themes")
    for theme, entry in themes.items():
        require(entry["status"] == "passed" and entry["focused_menu_before_escape"] is True
                and entry["focus_restored_after_escape"] is True, f"{theme} native browser interaction did not pass")
        require(all(measured_bounds(entry[role]) for role in ("trigger", "menu")), f"{theme} bounds are outside the canvas")
        checkpoints = tuple((frame["phase"], frame["transition_ms"]) for frame in entry["frames"])
        require(checkpoints == CHECKPOINTS and all(ms is None or type(ms) is int for _, ms in checkpoints),
                f"{theme} has missing, duplicate or reordered animation checkpoints")
        for phase in ("before", "closed"):
            frame = next(frame for frame in entry["frames"] if frame["phase"] == phase)
            require(frame["opacity"] is None, f"{theme} {phase} must show the unmounted endpoint")
        for phase in ("opening", "closing"):
            values = [frame["opacity"] for frame in entry["frames"] if frame["phase"] == phase]
            if phase == "closing":
                values.reverse()
            require(all(type(value) in (int, float) and 0 <= value <= 1 for value in values)
                    and values[0] <= 0.001 and values[-1] >= 0.999
                    and all(a < b for a, b in zip(values, values[1:])), f"{theme} {phase} opacity curve is invalid")
    return data, themes


def read_frame(folder, name, proof):
    require(proof["image"] == name, f"Unexpected screenshot path for {name}")
    png = (folder / name).read_bytes()
    digest = sha256(png).hexdigest()
    require(digest == proof["sha256"], f"PNG provenance mismatch: {name}")
    with Image.open(BytesIO(png)) as image:
        require(image.format == "PNG" and image.size == (CANVAS["width"], CANVAS["height"]), f"Invalid original PNG: {name}")
        return digest, image.convert("RGB")


def review(first, repeat, checkout):
    threshold, tolerance = TOLERANCE["web"]
    report = {"case": MOTION_CASE, "mode": "repeat-review", "checkout_revision": checkout,
              "published_baseline_verified": False, "threshold": threshold,
              "motion_tolerance": tolerance, "frames": [], "errors": []}
    errors = report["errors"]
    try:
        require(first.resolve() != repeat.resolve(), "Supply separate browser capture directories")
        require(re.fullmatch(r"[a-f0-9]{40}", checkout), "Supply a full source checkout SHA")
        (one, left), (two, right) = (read_capture(folder, checkout) for folder in (first, repeat))
        require(one["package"] == two["package"] and one["renderer"] == two["renderer"], "Package or renderer changed")
        report.update(package=one["package"], renderer=one["renderer"], canvas=CANVAS, scale=1)
        for theme in FIXTURE["themes"]:
            before, after = left[theme], right[theme]
            if any(before[role] != after[role] for role in ("trigger", "menu")):
                errors.append(f"{theme} trigger or menu geometry changed")
                continue
            for old, new in zip(before["frames"], after["frames"]):
                phase, ms = old["phase"], old["transition_ms"]
                name = frame_name(theme, phase, ms)
                try:
                    require(old["opacity"] == new["opacity"], f"{name} opacity changed")
                    one_hash, one_image = read_frame(first, name, old)
                    two_hash, two_image = read_frame(repeat, name, new)
                    r, g, b = ImageChops.difference(one_image, two_image).split()
                    histogram = ImageChops.lighter(ImageChops.lighter(r, g), b).histogram()
                    different = sum(histogram[1:])
                    ratio = sum(histogram[threshold + 1:]) / (one_image.width * one_image.height)
                    report["frames"].append({"theme": theme, "phase": phase, "transition_ms": ms,
                                             "image": name, "opacity": old["opacity"], "sha256": [one_hash, two_hash],
                                             "same_png_bytes": one_hash == two_hash, "same_rgb_pixels": different == 0,
                                             "rgb_pixels_different": different, "over_threshold_ratio": ratio})
                    if ratio > tolerance:
                        errors.append(f"{name} differs by {ratio:.6%} above the channel threshold")
                except (OSError, KeyError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
                    errors.append(f"{name}: {error}")
    except (OSError, KeyError, TypeError, ValueError, OverflowError) as error:
        errors.append(str(error))
    report["status"] = "failed" if errors else "review"
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first", type=Path, required=True)
    parser.add_argument("--repeat", type=Path, required=True)
    parser.add_argument("--checkout", required=True, help="Full source commit SHA recorded in both captures")
    parser.add_argument("--output", type=Path, required=True, help="Destination JSON report")
    args = parser.parse_args()
    report = review(args.first, args.repeat, args.checkout)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(args.output)
    return int(report["status"] == "failed")


if __name__ == "__main__":
    raise SystemExit(main())
