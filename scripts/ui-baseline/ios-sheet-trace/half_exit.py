"""Measure a predeclared iOS Sheet close stage from original diagnostic archives."""

import argparse
import csv
from hashlib import file_digest, sha256
from io import BytesIO
import json
from pathlib import Path
import re
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

from PIL import Image, ImageChops

sys.path.append(str(Path(__file__).resolve().parents[1]))
from animation import TOLERANCE
from native_motion import frames

PREFIX = "sheet-close-codecs"
CODECS = ("h264", "hevc")
# Right-hand phone Sheet in crates/components/src/sheet.rs. The panel is
# 75% wide, translates 40 points, and fades over a symmetric 200ms curve.
VIEWPORT_POINTS = 440
NATIVE_SIZE = (1320, 2868)
VIDEO_SIZE = (660, 1434)
TRAVEL_POINTS = 40
PANEL_MS = 200
OVERLAY_MS = 150
OVERLAY_BEZIER = (0.4, 0.0, 0.2, 1.0)
TRAVEL_BAND = (0.45, 0.55)
OVERLAY_MARGIN = 0.025


def overlay_at_half_exit():
    def cubic(a, b, t):
        return 3 * (1 - t) ** 2 * t * a + 3 * (1 - t) * t * t * b + t ** 3

    x1, y1, x2, y2 = OVERLAY_BEZIER
    lo, hi = 0.0, 1.0
    for _ in range(40):
        t = (lo + hi) / 2
        if cubic(x1, x2, t) < PANEL_MS / 2 / OVERLAY_MS:
            lo = t
        else:
            hi = t
    return 1 - cubic(y1, y2, (lo + hi) / 2)


def border(image, lo, hi):
    gray = image.convert("L")
    width, height = gray.size
    span = max(2, width // 160)
    rows = [gray.crop((0, height * p // 100, width, height * p // 100 + 1)).tobytes()
            for p in (24, 32, 53, 65)]
    edges = []
    for x in range(lo, hi + 1):
        contrast = [median(row[x:x + span]) - median(row[x - span:x]) for row in rows]
        if sum(value >= 4 for value in contrast) >= 3:
            edges.append((median(contrast), x))
    # max() with only the score key keeps the first edge when tied.
    return max(edges, key=lambda edge: edge[0])[1] if edges else None


def stage_measurements(image, opened_edge, travel, dark, light, shade):
    if image.size != VIDEO_SIZE:
        raise ValueError("The decoded image does not match the controlled iOS viewport")
    edge = border(image, opened_edge - 3, opened_edge + travel + 3)
    overlay = (light - shade) / (light - dark)
    translation = (edge - opened_edge) / travel if edge is not None else None
    matched = (translation is not None and TRAVEL_BAND[0] <= translation <= TRAVEL_BAND[1]
               and abs(overlay - overlay_at_half_exit()) <= OVERLAY_MARGIN)
    return {"edge_x_px": edge, "translation_fraction": translation, "backdrop_residual": overlay,
            "half_exit": matched}


def original(archive, name, limit=8 * 1024 * 1024):
    info = archive.getinfo(name)
    if not 0 < info.file_size <= limit:
        raise ValueError(f"Unexpected size for {name}")
    return archive.read(info)


def timing_rows(data, column):
    return [(row["frame"], float(row[column])) for row in csv.DictReader(data.splitlines())]


def trial(archive, codec, scratch):
    prefix = f"{PREFIX}/{codec}/sheet-close/"
    folder = scratch / codec / "sheet-close"
    folder.mkdir(parents=True)
    for name in ("before.png", "settled.png", "gesture.mov"):
        (folder / name).write_bytes(original(archive, prefix + name))
    for name in ("before.png", "settled.png"):
        with Image.open(folder / name) as image:
            if image.size != NATIVE_SIZE:
                raise ValueError("Native endpoint geometry differs from the controlled iOS viewport")
    raw = folder / "gesture.mov"
    streams = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=codec_name,width,height", "-of", "json", str(raw),
    ], timeout=15))["streams"]
    if streams != [{"codec_name": codec, "width": NATIVE_SIZE[0], "height": NATIVE_SIZE[1]}]:
        raise ValueError("Original video codec or geometry disagrees with its trial")
    recorded_timing = original(archive, prefix + "sheet-timing.csv", 4096).decode()
    summary = {"recording_sha256": sha256(raw.read_bytes()).hexdigest(),
               "recorded_checkpoints": list(csv.DictReader(recorded_timing.splitlines())), "candidates": []}
    try:
        count, changes = frames(raw, 0, "ios", require_original_pts=True)
    except RuntimeError as error:
        return {**summary, "status": "unavailable", "reason": str(error)}, None
    retained = original(archive, prefix + "frame-times.csv", 32768).decode()
    replay = (folder / "frame-times.csv").read_text()
    if timing_rows(retained, "presentation_seconds") != timing_rows(replay, "original_pts_seconds"):
        raise ValueError("Retained frame timeline disagrees with the original video PTS")
    poses = list(csv.DictReader((folder / "sheet-closing-poses.csv").read_text().splitlines()))
    summary.update(frame_count=count, distinct_changes=changes["sheet-close"],
                   replayed_first_physical=next(row for row in poses if row["phase"] == "selected"))
    if changes["sheet-close"] < 2:
        return {**summary, "status": "unavailable", "reason": "Existing motion evidence has fewer than two changes"}, None
    with Image.open(folder / "frames" / poses[0]["video_frame"]) as opened:
        if opened.size != VIDEO_SIZE:
            raise ValueError("The open frame does not have the controlled iOS viewport")
        expected = opened.width // 4
        anchor = border(opened, expected - 12, expected + 12)
    dark, light = [float(row["backdrop_luma"]) for row in (poses[0], poses[-1])]
    if anchor is None or not dark < light:
        raise ValueError("Open border or backdrop endpoints could not be measured")
    summary["open_edge_x_px"] = anchor
    travel = round(VIDEO_SIZE[0] * TRAVEL_POINTS / VIEWPORT_POINTS)
    selected = None
    for row in poses:
        if row["physical_middle"] != "1":
            continue
        frame = row["video_frame"]
        with Image.open(folder / "frames" / frame) as decoded:
            measures = stage_measurements(decoded, anchor, travel, dark, light, float(row["backdrop_luma"]))
            candidate = {"frame": frame, "original_pts_seconds": row["original_pts_seconds"], **measures}
            summary["candidates"].append(candidate)
            if selected is None and measures["half_exit"]:
                # Verify archived raw-frame pixels before reporting this pose.
                retained_frame = original(archive, prefix + "frames/" + frame)
                with Image.open(BytesIO(retained_frame)) as archived:
                    if ImageChops.difference(decoded.convert("RGB"), archived.convert("RGB")).getbbox():
                        raise ValueError("Recorded frame pixels and original MOV replay disagree")
                selected = decoded.convert("RGB")
                summary["half_exit"] = {**candidate, "archived_png_sha256": sha256(retained_frame).hexdigest()}
    summary["status"] = "observed" if selected is not None else "unavailable"
    if selected is None:
        summary["reason"] = "No eligible original frame met both half-exit bands"
    return summary, selected


def analyze(archive, scratch):
    report = {"stage": "half panel exit", "continuous_cadence": "unverified", "publication": "unverified",
              "stage_bands": {"panel_duration_ms": PANEL_MS, "overlay_duration_ms": OVERLAY_MS,
                              "translation_points": TRAVEL_POINTS, "translation_fraction": TRAVEL_BAND,
                              "overlay_bezier": OVERLAY_BEZIER, "overlay_center": overlay_at_half_exit(),
                              "overlay_margin": OVERLAY_MARGIN},
              "trials": {}, "stage_comparison": {"status": "unavailable"}}
    pair = []
    for codec in CODECS:
        try:
            report["trials"][codec], image = trial(archive, codec, scratch)
            pair.append(image)
        except (OSError, ValueError, KeyError, BadZipFile, subprocess.SubprocessError) as error:
            report["trials"][codec] = {"status": "unavailable", "reason": str(error)}
    if len(pair) == 2 and all(image is not None for image in pair):
        threshold, limit = TOLERANCE["ios"]
        red, green, blue = ImageChops.difference(*pair).split()
        changed = sum(ImageChops.lighter(red, ImageChops.lighter(green, blue)).histogram()[threshold + 1:])
        pixel_count = pair[0].width * pair[0].height
        report["stage_comparison"] = {"status": "within-tolerance" if changed / pixel_count <= limit else
                                      "outside-tolerance", "changed_pixels": changed, "pixels": pixel_count,
                                      "fraction": changed / pixel_count, "limit": limit, "rgb_cutoff": threshold}
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--sha256", required=True, help="Expected checksum from the trusted artifact")
    parser.add_argument("--source", required=True, help="Expected exact capture source SHA")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-f0-9]{40}", args.source):
        parser.error("--source requires the full Git SHA")
    try:
        with args.archive.open("rb") as raw:
            if file_digest(raw, "sha256").hexdigest() != args.sha256:
                raise ValueError("Archive SHA-256 mismatch")
            with ZipFile(raw) as archive, TemporaryDirectory(prefix="nsh-ios-half-exit-") as scratch:
                if len(set(archive.namelist())) != len(archive.namelist()):
                    raise ValueError("Archive includes duplicate original paths")
                capture = original(archive, f"{PREFIX}/report.md", 32768).decode()
                if re.findall(r"^Source: `([a-f0-9]{40})`$", capture, flags=re.M) != [args.source]:
                    raise ValueError("Capture source SHA does not match the expected revision")
                result = analyze(archive, Path(scratch))
    except (OSError, ValueError, KeyError, BadZipFile) as error:
        parser.exit(1, f"Unverified original iOS Sheet archive: {error}\n")
    print(json.dumps({"capture_source": args.source, "archive_sha256": args.sha256, **result}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
