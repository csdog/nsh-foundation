"""Select an unmodified original at the visible phase of UIKit's blinking caret."""

from hashlib import sha256
import json
from math import ceil, floor, isfinite
from shutil import copyfile

from PIL import Image

TAP_RECEIPT = "iOS Combobox option text tap "
SAMPLE_DELAYS_MS = (0, 83, 107, 131, 157, 181, 211, 233)
# Stock iPhone 16 Pro Max simulator, Native Shell 0.7.0.
SIZE = (1320, 2868)
SCALE = 3
OPAQUE_CARET = (75, 106, 234)


def sample_paths(frame):
    return tuple(frame.with_name(f"{frame.stem}-caret-{index}.png") for index in range(len(SAMPLE_DELAYS_MS)))


def input_region(log, frame):
    identity = f"{frame.parent.name}/{frame.name}"
    before = []
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        if TAP_RECEIPT not in line:
            continue
        record = json.loads(line.split(TAP_RECEIPT, 1)[1])
        if record.get("frame") == identity and record.get("stage") == "before":
            before.append(record)
    if len(before) != 1:
        raise ValueError(f"Missing unique iOS Combobox input geometry for {identity}")
    receipt = before[0]
    coordinates = ("x", "y", "width", "height")
    viewport, field = receipt.get("viewport"), receipt.get("input")
    if (not isinstance(viewport, dict) or not isinstance(field, dict)
            or tuple(viewport.get(key) for key in coordinates) != (0, 0, SIZE[0] / SCALE, SIZE[1] / SCALE)
            or any(box.get(flag) is not False for box in (viewport, field) for flag in ("hidden", "clipped"))
            or not all(isinstance(field.get(key), (int, float)) and isfinite(field[key]) for key in coordinates)
            or field["width"] < 32 or field["height"] < 24
            or field["x"] < 0 or field["y"] < 0
            or field["x"] + field["width"] > viewport["width"]
            or field["y"] + field["height"] > viewport["height"]
            or receipt.get("rawValue") != "Nu" or receipt.get("expanded") is not True):
        raise ValueError(f"Invalid iOS Combobox input geometry for {identity}")
    # Inspect the leading interior of the genuine input, beside the typed "Nu".
    return (ceil((field["x"] + 6) * SCALE), ceil((field["y"] + 3) * SCALE),
            floor((field["x"] + 30) * SCALE), floor((field["y"] + field["height"] - 3) * SCALE))


def shows_opaque_caret(path, region):
    with Image.open(path) as image:
        if image.format != "PNG" or image.size != SIZE:
            raise ValueError(f"Expected a full native iOS Combobox PNG: {path.name}")
        view = image.convert("RGB")
    left, top, right, bottom = region
    ink = [(x, y) for x in range(left, right) for y in range(top, bottom)
           if view.getpixel((x, y)) == OPAQUE_CARET]
    if not ink:
        return False
    xs, ys = zip(*ink)
    x, y = min(xs), min(ys)
    return (max(xs) - x + 1 == 5 and max(ys) - y + 1 == 58
            and all(view.getpixel((column, row)) == OPAQUE_CARET
                    for column in range(x, x + 5) for row in range(y + 1, y + 57)))


def select_original_sample(log, frame):
    region = input_region(log, frame)
    samples = sample_paths(frame)
    fully_visible = [sample for sample in samples if shows_opaque_caret(sample, region)]
    if not fully_visible:
        raise ValueError(f"No fully visible UIKit caret in the {len(samples)} native captures of {frame.name}")
    sample = fully_visible[0]
    copyfile(sample, frame)
    return {"original_sample": sample.name, "sha256": sha256(sample.read_bytes()).hexdigest()}
