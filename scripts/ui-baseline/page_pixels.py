"""Strict image checks shared by the standalone and whole-page reports."""

from hashlib import sha256
from io import BytesIO
from math import floor
from statistics import mean

from PIL import Image, ImageChops, ImageStat


def reference_rgb(path, record):
    data = path.read_bytes()
    if sha256(data).hexdigest() != record["sha256"]:
        raise ValueError(f"Baseline hash mismatch: {path}")
    with Image.open(BytesIO(data)) as png:
        if png.format != "PNG" or list(png.size) != record["pixels"]:
            raise ValueError(f"Baseline dimensions mismatch: {path}")
        return png.convert("RGB")


def same_rounded_size(actual, reference):
    """Compare logical dimensions at 1×, rounding ties toward the next pixel."""
    return [floor(n + 0.5) for n in actual] == [floor(n + 0.5) for n in reference]


def same_pixels(actual, reference):
    # Overlap scores can ignore missing edges, transparent regions or alignment
    # offsets. Exact parity always requires the entire original RGB image.
    if actual.size != reference.size:
        return False
    if "A" in actual.getbands() and actual.getchannel("A").getextrema() != (255, 255):
        return False
    return ImageChops.difference(actual.convert("RGB"), reference).getbbox() is None


def reference_position(scene, bounds, expected):
    """Compare at the original page coordinates without padding missing pixels."""
    x, y, right, bottom = bounds
    if x < 0 or y < 0 or (right - x, bottom - y) != expected.size:
        raise ValueError(f"Invalid reference region: {bounds}")
    width, height = min(scene.width, right) - x, min(scene.height, bottom) - y
    if width <= 0 or height <= 0:
        return {"referencePositionSamePixels": False, "referencePositionMeanRgb": None}
    actual = scene.crop((x, y, x + width, y + height))
    diff = ImageChops.difference(actual, expected.crop((0, 0, width, height)))
    return {
        "referencePositionSamePixels": same_pixels(actual, expected),
        "referencePositionMeanRgb": round(mean(ImageStat.Stat(diff).mean), 4),
    }
