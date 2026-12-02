"""Component crops for side-by-side shadcn review."""

import json
import math
from collections import Counter

from PIL import Image, ImageChops

MARKER = "NSH_COMPONENT_BOUNDS "
PADDING = 6


def rectangle(bounds):
    x, y, width, height = (float(bounds[key]) for key in ("x", "y", "width", "height"))
    if not all(math.isfinite(value) for value in (x, y, width, height)) or width <= 0 or height <= 0:
        raise ValueError("Invalid component bounds")
    return x, y, x + width, y + height


def envelope(bounds):
    boxes = [rectangle(box) for box in bounds]
    return (min(box[0] for box in boxes), min(box[1] for box in boxes),
            max(box[2] for box in boxes), max(box[3] for box in boxes))


def read_native_bounds(log):
    if not log.is_file():
        return {}
    captures = {}
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        if MARKER not in line:
            continue
        try:
            row, _ = json.JSONDecoder().raw_decode(line.split(MARKER, 1)[1])
            captures[row["name"]] = (row["viewport"], row["boxes"])
        except (KeyError, TypeError, ValueError):
            continue
    return captures


def native_crop(source, destination, viewport, boxes):
    left, top, right, bottom = rectangle(viewport)
    x1, y1, x2, y2 = envelope(boxes)
    if x1 < left - 1 or y1 < top - 1 or x2 > right + 1 or y2 > bottom + 1:
        raise ValueError("Component extends outside the capture viewport")
    with Image.open(source) as original:
        sx, sy = original.width / (right - left), original.height / (bottom - top)
        if abs(sx - sy) > max(sx, sy) * 0.015:
            raise ValueError("Component layout does not match the screenshot viewport")
        crop = original.crop((
            max(0, math.floor((x1 - left - PADDING) * sx)),
            max(0, math.floor((y1 - top - PADDING) * sy)),
            min(original.width, math.ceil((x2 - left + PADDING) * sx)),
            min(original.height, math.ceil((y2 - top + PADDING) * sy)),
        )).convert("RGB")
        crop = trim_background(crop, round(PADDING * sx), bounded=True)
        logical_size = (max(1, round(crop.width / sx)), max(1, round(crop.height / sy)))
        if logical_size != crop.size:
            crop = crop.resize(logical_size, Image.Resampling.LANCZOS)
        crop.save(destination)


def trim_background(image, padding=PADDING, *, bounded=False):
    """Trim a flat empty surround. A bounded crop already has verified geometry."""
    width, height = image.size
    edges = [image.crop(box) for box in ((0, 0, width, 1), (0, height - 1, width, height),
                                        (0, 0, 1, height), (width - 1, 0, width, height))]
    perimeter = Counter(pixel for edge in edges for pixel in edge.get_flattened_data())
    background, _ = perimeter.most_common(1)[0]
    uniform = sum(count for pixel, count in perimeter.items()
                  if max(abs(a - b) for a, b in zip(pixel, background)) <= 4)
    if uniform >= 0.95 * sum(perimeter.values()):
        red, green, blue = ImageChops.difference(image, Image.new("RGB", image.size, background)).split()
        mask = ImageChops.lighter(red, ImageChops.lighter(green, blue))
        box = mask.point(lambda value: 255 if value > 4 else 0).getbbox()
        if box is not None:
            x1, y1, x2, y2 = box
            region = (max(0, x1 - padding), max(0, y1 - padding),
                      min(width, x2 + padding), min(height, y2 + padding))
            if bounded or region != (0, 0, width, height):
                return image.crop(region)
    if bounded:
        return image
    raise ValueError("Cannot isolate a component from the shadcn reference")
