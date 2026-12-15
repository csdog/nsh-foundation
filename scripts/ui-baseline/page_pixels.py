"""Strict image checks shared by the standalone and whole-page reports."""

from hashlib import sha256
from io import BytesIO

from PIL import Image, ImageChops


def reference_rgb(path, record):
    data = path.read_bytes()
    if sha256(data).hexdigest() != record["sha256"]:
        raise ValueError(f"Baseline hash mismatch: {path}")
    with Image.open(BytesIO(data)) as png:
        if png.format != "PNG" or list(png.size) != record["pixels"]:
            raise ValueError(f"Baseline dimensions mismatch: {path}")
        return png.convert("RGB")


def same_pixels(actual, reference):
    # Overlap scores can ignore missing edges, transparent regions or alignment
    # offsets. Exact parity always requires the entire original RGB image.
    if actual.size != reference.size:
        return False
    if "A" in actual.getbands() and actual.getchannel("A").getextrema() != (255, 255):
        return False
    return ImageChops.difference(actual.convert("RGB"), reference).getbbox() is None
