"""Verify a test-only frame counter in a native recording.

The rectangle is in decoded video pixels. The input interval uses timestamps
from actual video frames, not the host clock. The counter must change on app
display ticks. This checks recording cadence only.
"""

import argparse
from bisect import bisect_left, bisect_right
import csv
import json
from math import isfinite
from pathlib import Path
from statistics import mean
import subprocess
import sys

from PIL import Image, ImageStat


CELLS = 11  # Black guard, eight counter bits (MSB first), even parity, white guard.
CONTEXT = 0.100
MAX_GAP = 0.050


def counter(pixels, width, height):
    image = Image.frombytes("L", (width, height), pixels)
    cell_width = width // CELLS
    margin = cell_width // 4
    top, bottom = height // 4, height - height // 4
    levels = [
        mean(image.crop((x + margin, top, x + cell_width - margin, bottom)).get_flattened_data())
        for x in range(0, width, cell_width)
    ]
    black, white = levels[0], levels[-1]
    if black > 64 or white < 192:
        raise ValueError("Frame marker guards are missing or obscured")
    normalized = [(level - black) / (white - black) for level in levels[1:-1]]
    if any(0.25 < level < 0.75 for level in normalized):
        raise ValueError("Frame marker contains an unreadable cell")
    bits = [int(level >= 0.75) for level in normalized]
    value = sum(bit << (7 - i) for i, bit in enumerate(bits[:-1]))
    if value.bit_count() % 2 != bits[-1]:
        raise ValueError("Frame marker parity does not match")
    return value


def video_timeline(video):
    metadata = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
        "stream=width,height:frame=pts_time", "-of", "json", str(video),
    ])
    data = json.loads(metadata)
    pts = [float(frame.get("pts_time", "nan")) for frame in data["frames"]]
    if any(not isfinite(time) for time in pts) or any(a >= b for a, b in zip(pts, pts[1:])):
        raise ValueError("Recording has missing or non-increasing frame timestamps")
    stream = data["streams"][0]
    return pts, stream["width"], stream["height"]


def raw_crop(video, box, pixel_format):
    x, y, width, height = box
    # Keep original decoded frames. Retiming to a fixed rate can insert copies.
    return subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", str(video), "-map", "0:v:0",
        "-vf", f"crop={width}:{height}:{x}:{y}:exact=1", "-pix_fmt", pixel_format,
        "-fps_mode", "passthrough", "-f", "rawvideo", "-",
    ])


def verify_video(video, marker, start, end, pts=None):
    """Return the counter samples around an interval measured on the video timeline."""
    x, y, width, height = marker
    if min(x, y) < 0 or width % CELLS or width // CELLS < 4 or height < 4:
        raise ValueError("Frame marker needs 11 equal cells, each at least 4 × 4 pixels")
    if not isfinite(start) or not isfinite(end) or start >= end:
        raise ValueError("Expected a finite increasing input interval in video seconds")

    if pts is None:
        pts, _, _ = video_timeline(video)
    first = bisect_right(pts, start - CONTEXT) - 1
    last = bisect_left(pts, end + CONTEXT)
    if first < 0 or last >= len(pts):
        raise ValueError("Recording lacks 100 ms of measured context on both sides of the input")

    markers = raw_crop(video, marker, "gray")
    frame_size = width * height
    if len(markers) != len(pts) * frame_size:
        raise ValueError("Decoded frame count differs from the source video timeline")

    samples = []
    for i in range(first, last + 1):
        time = pts[i]
        try:
            value = counter(markers[i * frame_size:(i + 1) * frame_size], width, height)
        except ValueError as error:
            raise ValueError(f"Recording at {time:.6f}s: {error}") from error
        if samples:
            previous, old_value = samples[-1]
            if time - previous > MAX_GAP + 0.000001:
                raise ValueError(f"Capture gap of {(time - previous) * 1000:.1f} ms at {time:.6f}s")
            if not 0 < (value - old_value) % 256 < 128:
                raise ValueError(f"Frame counter repeats or reverses at {time:.6f}s")
        samples.append((time, value))
    return samples


def diagnose_recording(video):
    folder = video.parent
    geometry = next(folder.glob("region_*.png"), None)
    if geometry is None:
        raise ValueError("Missing frame cadence geometry")
    x, y, width, height, sx, sy, sw, sh, viewport = map(float, geometry.stem.removeprefix("region_").split("_"))
    if min(width, height, sw, sh, viewport) <= 0:
        raise ValueError("Invalid frame cadence geometry")
    pts, video_width, video_height = video_timeline(video)
    scale = video_width / viewport
    marker = (round(x * scale), round(y * scale), CELLS * round(width * scale / CELLS), round(height * scale))
    # Sample inside the color swatch to avoid its composited edges.
    swatch = tuple(round(value * scale) for value in (sx + sw / 4, sy + sh / 4, sw / 2, sh / 2))
    for left, top, w, h in (marker, swatch):
        if not (0 <= left < left + w <= video_width and 0 <= top < top + h <= video_height):
            raise ValueError("Cadence crop is outside the original video")

    _, _, swatch_width, swatch_height = swatch
    swatches = raw_crop(video, swatch, "rgb24")
    frame_size = swatch_width * swatch_height * 3
    if len(swatches) != len(pts) * frame_size:
        raise ValueError("Input swatch frame count differs from the source video timeline")
    states = []
    for offset in range(0, len(swatches), frame_size):
        image = Image.frombytes("RGB", (swatch_width, swatch_height), swatches[offset:offset + frame_size])
        red, green, blue = ImageStat.Stat(image).mean
        state = "unknown"
        if min(red, green, blue) >= 200:
            state = "white"
        elif red >= 210 and green >= 155 and blue <= 110:
            state = "yellow"
        states.append(state)
    with (folder / "cadence-input.csv").open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(("presentation_seconds", "input_swatch"))
        writer.writerows((f"{time:.6f}", state) for time, state in zip(pts, states))
    if "yellow" not in states:
        raise ValueError("Original video never shows the yellow input swatch")
    first = states.index("yellow")
    if first == 0 or states[first - 1] != "white":
        raise ValueError("Original video does not bracket input with white and yellow frames")
    start, end = pts[first - 1], pts[first]
    samples = verify_video(video, marker, start, end, pts)
    with (folder / "cadence-counter.csv").open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(("presentation_seconds", "frame_counter"))
        writer.writerows((f"{time:.6f}", value) for time, value in samples)
    return start, end, len(samples)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("--marker", nargs=4, type=int, metavar=("X", "Y", "WIDTH", "HEIGHT"), required=True)
    parser.add_argument("--interval", nargs=2, type=float, metavar=("START", "END"), required=True)
    args = parser.parse_args()
    try:
        samples = verify_video(args.video, args.marker, *args.interval)
    except (KeyError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Inconclusive cadence: {error}\n")
    writer = csv.writer(sys.stdout)
    writer.writerow(("presentation_seconds", "frame_counter"))
    writer.writerows((f"{time:.6f}", value) for time, value in samples)


if __name__ == "__main__":
    main()
