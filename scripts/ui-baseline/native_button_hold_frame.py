"""Select a Button hold from original same-renderer PNGs and print evidence JSON.

Use PYTHONPATH=<repo>/scripts/ui-baseline python this_script.py manifest.json.
Each sample needs path and an increasing acquisition time in one clock domain.
Paths are relative to the manifest. A crop is an optional integer display-pixel
rectangle (left, top, right, bottom), with no resampling. Colors are RGB triples.
The fixture must encode real delivered input phase and activation count separately.
Colors match exactly unless color_tolerance (0–8 per channel) is supplied.
"""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from math import ceil, floor, isfinite
from pathlib import Path

from PIL import Image

from native_button_held import button_edges
from native_visual_fixture import rectangle, scale_for, within


PHASES = ("before", "held", "released")


class Unverified(ValueError):
    """Insufficient or incoherent sampling evidence."""


def rgb(value):
    if len(value) != 3 or any(type(channel) is not int or not 0 <= channel <= 255 for channel in value):
        raise ValueError("Expected one RGB triple")
    return tuple(value)


def gap(left, right):
    return max(abs(a - b) for a, b in zip(left, right))


def palette(values, tolerance):
    colors = {key: rgb(value) for key, value in values.items()}
    entries = list(colors.values())
    if any(gap(a, b) <= tolerance * 2 for i, a in enumerate(entries) for b in entries[i + 1:]):
        raise ValueError("Marker colors must have disjoint tolerance ranges")
    return colors


def marker_at(image, frame, viewport, scale, colors, tolerance):
    sx, sy = scale
    vx, vy, _, _ = viewport
    x, y, right, bottom = frame
    region = (ceil((x - vx) * sx), ceil((y - vy) * sy), floor((right - vx) * sx), floor((bottom - vy) * sy))
    area = image.crop(region)
    if area.width < 2 or area.height < 2:
        raise ValueError("Marker must span at least 2×2 physical pixels")
    pixels = list(area.getdata())
    return next((key for key, color in colors.items()
                 if all(pixel[3] == 255 and gap(pixel[:3], color) <= tolerance
                        for pixel in pixels)), None)


def overlaps(left, right):
    return min(left[2], right[2]) > max(left[0], right[0]) and min(left[3], right[3]) > max(left[1], right[1])


def select(manifest, load, *, out_base=Path(".")):
    kind = manifest["button_state"]
    if kind not in ("enabled", "disabled"):
        raise ValueError("button_state must be enabled or disabled")
    viewport, button, phase_box, count_box = (rectangle(manifest[key]) for key in (
        "viewport", "button", "phase_region", "activation_region"
    ))
    if not all(within(box, viewport, slack=0) for box in (button, phase_box, count_box)):
        raise ValueError("Button and its markers must lie in the fixture viewport")
    center = (button[0] + button[2]) / 2
    edge_probe = (center - 3, button[1] - 4, center + 3, button[3] + 4)
    if overlaps(phase_box, count_box) or any(overlaps(box, edge_probe) or overlaps(box, button)
                                              for box in (phase_box, count_box)):
        raise ValueError("Evidence swatches must be independent of each other and the Button crop")
    tolerance = manifest.get("color_tolerance", 0)
    if type(tolerance) is not int or not 0 <= tolerance <= 8:
        raise ValueError("color_tolerance must be an integer from 0 to 8")
    phases = palette(manifest["phase_rgb"], tolerance)
    counts = palette(manifest["activation_rgb"], tolerance)
    if set(phases) != set(PHASES) or set(counts) != {"0", "1"}:
        raise ValueError("Expected before/held/released phase colors and 0/1 activation colors")

    raw_crop = manifest.get("viewport_crop_px")
    if raw_crop is not None and (len(raw_crop) != 4 or any(type(edge) is not int for edge in raw_crop)):
        raise ValueError("viewport_crop_px must be an integer rectangle")
    selected = {}
    held = []
    last_phase = -1
    last_time = float("-inf")
    display_size = None
    seen = set()
    for sample in manifest["samples"]:
        path = (out_base / sample["path"]).resolve()
        when = sample["time"]
        if not isfinite(when) or when <= last_time or path in seen:
            raise Unverified("Samples must be distinct files with strictly increasing times")
        last_time = when
        seen.add(path)
        data = load(path)
        with Image.open(BytesIO(data)) as raw:
            if raw.format != "PNG":
                raise Unverified(f"Expected an original PNG: {path}")
            if display_size is None:
                display_size = raw.size
            if raw.size != display_size:
                raise Unverified("Original display dimensions changed within the trial")
            crop = raw_crop if raw_crop is not None else (0, 0, raw.width, raw.height)
            if not (0 <= crop[0] < crop[2] <= raw.width and 0 <= crop[1] < crop[3] <= raw.height):
                raise Unverified("Viewport crop is outside the original display")
            image = raw.crop(crop).convert("RGBA")
        try:
            scale = scale_for(image, viewport)
        except ValueError as error:
            raise Unverified(f"{error}: {path}") from error
        phase = marker_at(image, phase_box, viewport, scale, phases, tolerance)
        if phase is None:
            continue
        index = PHASES.index(phase)
        if index < last_phase:
            raise Unverified("Observed input phases are out of order")
        last_phase = index
        count = marker_at(image, count_box, viewport, scale, counts, tolerance)
        if count is None:
            continue
        expected = "1" if kind == "disabled" or phase == "released" else "0"
        if count != expected:
            raise ValueError(f"{phase} marker shows {count} activations, expected {expected}: {path}")
        # Reuse the native edge measurement on a lossless in-memory viewport crop.
        buffered = BytesIO()
        buffered.name = path.name
        image.save(buffered, format="PNG")
        buffered.seek(0)
        sy, edges = button_edges(buffered, viewport, button)
        evidence = {"path": str(path), "time": when, "sha256": sha256(data).hexdigest(),
                    "activation_count": int(count), "edge_y_px": edges}
        if phase == "held":
            held.append(evidence)
        else:
            selected[phase] = evidence

    if set(selected) != {"before", "released"} or not held:
        raise Unverified("Before, held and released need a visible phase and activation marker in the same PNG")
    before = selected["before"]["edge_y_px"]
    released = selected["released"]
    released["delta_y_px"] = [row - base for row, base in zip(released["edge_y_px"], before)]
    if any(released["delta_y_px"]):
        raise ValueError("Released Button did not return to its exact resting physical rows")
    lower, upper = (max(1, floor(sy)), ceil(sy)) if kind == "enabled" else (0, 0)
    for candidate in held:
        offsets = [row - base for row, base in zip(candidate["edge_y_px"], before)]
        if all(lower <= offset <= upper for offset in offsets):
            selected["held"] = dict(candidate, delta_y_px=offsets)
            return {"state": kind, "display_pixels": display_size, "viewport_crop_px": crop, "scale_y": sy,
                    "color_tolerance": tolerance,
                    "held_sample_count": len(held), "samples": {phase: selected[phase] for phase in PHASES}}
    raise ValueError(f"Held-marked PNGs did not show the expected {lower}–{upper}px edge shift")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    try:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
        result = select(manifest, Path.read_bytes, out_base=args.manifest.resolve().parent)
    except Unverified as error:
        print(json.dumps({"status": "unverified", "reason": str(error)}))
        return 2
    except (KeyError, OSError, TypeError, ValueError) as error:
        print(json.dumps({"status": "failed", "reason": str(error)}))
        return 1
    print(json.dumps({"status": "verified-image-sequence", **result}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
