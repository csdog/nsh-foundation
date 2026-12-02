"""Verify a completed Android Drawer cancellation diagnostic ZIP offline."""

import argparse
from dataclasses import asdict
from fractions import Fraction
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

from PIL import Image, ImageChops

from android_drawer_input_trace import injector_events, need, verify_input, window_snapshot
from screenrecord_clock import NANOSECONDS, read_frame_clock, winscope_clock

TRIALS = {"drawer-cancel": "cancel", "drawer-cancel-up": "up", "drawer-cancel-no-move": "no-move"}
FILES = ("trial.json", "before.png", "ready.png", "display.png", "held-display.png", "held-display.json",
         "settled.png", "windows-before.log", "windows-after.log", "instrumentation.log", "input.pftrace",
         "gesture.mp4", "video-pts.json")
INVALID = (OSError, ValueError, KeyError, TypeError, IndexError, SyntaxError, subprocess.SubprocessError)


def png(raw, extent):
    with Image.open(BytesIO(raw)) as image:
        need(image.format == "PNG" and image.size == extent, "Original PNG has the wrong extent or format")
        return image.convert("RGB")


def grip_band(image, trial):
    """Measure the archived light Drawer handle, away from antialiased corners."""
    gray = image.convert("L")
    x, y = trial["touch_pixels"]
    dx = round(trial["scale"] * 34)
    right = trial["handle_display_mapping"]["display_mark_pixels"][2]
    side = round(trial["scale"] * 12)
    radius = round(trial["scale"] * 28)
    top = max(y - radius, 0)
    bottom = min(y + trial["delta_y_pixels"] + radius, image.height)
    rows = []
    for row in range(top, bottom):
        center = gray.crop((x - dx, row, x + dx, row + 1)).tobytes()
        adjacent = gray.crop((right + side, row, right + 2 * side, row + 1)).tobytes()
        if center and adjacent and all(98 <= pixel <= 132 for pixel in center) and min(adjacent) >= 234:
            rows.append(row)
    bands = []
    for row in rows:
        if bands and row == bands[-1][1]:
            bands[-1][1] += 1
        else:
            bands.append([row, row + 1])
    return [band for band in bands if 5 <= band[1] - band[0] <= 21]


def held_aperture(screenshot, events, offsets):
    start, end = (screenshot[key] for key in ("capture_start_ns", "capture_end_ns"))
    last = events[-2]["finished_boot_ns"]
    terminal = events[-1]["dispatch_monotonic_ns"] + offsets[0]
    need(all(type(v) is int for v in (start, end)) and last < start < end < terminal,
         "Held original screenshot is not wholly between the last finished input and terminal dispatch")
    return start, end


def original_poses(files, trial, mode):
    dims = tuple(trial["display_pixels"])
    need(dims == (1080, 2400) and trial["scale"] == 2.625 and trial["delta_x_pixels"] == 0
         and trial["delta_y_pixels"] == round(180 * trial["scale"]), "Unexpected pinned Drawer display or swipe extent")
    x, y = trial["touch_pixels"]
    region = trial["touch_origin_points"] + trial["drawer_bounds_points"]
    need(len(region) == 6 and all(type(value) is int for value in region), "Invalid native Drawer layout record")
    local_x, local_y, left, top, width, height = region
    region_name = "region_" + "_".join(map(str, region)) + ".png"
    need(left < local_x < left + width and top < local_y < top + height
         and files.get(region_name) == files["ready.png"], "Original native Drawer layout screenshot does not match")
    mark = trial["handle_display_mapping"]["display_mark_pixels"]
    need(trial["handle_display_mapping"]["viewport_pixels"] == [0, 0, *dims]
         and trial["handle_display_mapping"]["display_center_pixels"] == [x, y]
         and trial["handle_display_mapping"]["mark_size_points"] == [100, 6]
         and x == (mark[0] + mark[2]) // 2 and y == (mark[1] + mark[3]) // 2,
         "Drawer target is not the center of the recorded physical handle")
    images = {key: png(files[key + ".png"], dims)
              for key in ("ready", "display", "before", "held-display", "settled")}
    bands = {key: grip_band(value, trial) for key, value in images.items()}
    expected = [mark[1], mark[3]]
    need(all(bands[key] == [expected] for key in ("before", "ready", "display"))
         and len(bands["held-display"]) == 1 and files["ready.png"] == files["before.png"],
         "Original Drawer handle cannot be matched to the open window")
    first, held = expected[0], bands["held-display"][0][0]
    displacement = held - first
    inset = round((trial["drawer_bounds_points"][0] + 3) * trial["scale"])
    roi = (inset, first - round(12 * trial["scale"]), dims[0] - inset, dims[1] - round(15 * trial["scale"]))
    if mode == "up":
        need(not bands["settled"], "Normal UP did not dismiss the Drawer handle")
    else:
        need(bands["settled"] == [expected] and files["before.png"] == files["settled.png"],
             "CANCEL did not restore the original open Drawer")
    if mode == "no-move":
        match = ImageChops.difference(images["before"].crop(roi), images["held-display"].crop(roi))
        need(displacement == 0 and match.getbbox() is None, "Stationary CANCEL changed the original panel pixels")
    else:
        need(0 < displacement <= trial["delta_y_pixels"], "Held original does not show a displaced Drawer")
    return images, roi, first, held


def video_frames(path, count, extent):
    width, height = extent
    size = width * height * 3
    with subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(path), "-vf", "settb=1/60,setpts=N",
                           "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE) as decoder:
        for _ in range(count):
            raw = decoder.stdout.read(size)
            need(len(raw) == size, "MP4 does not decode one raw frame for every original PTS")
            yield Image.frombytes("RGB", extent, raw)
        need(not decoder.stdout.read(1) and decoder.wait(timeout=15) == 0, "Unexpected extra MP4 outputs")


def inspect_video(files, trial, mode, images, roi, first, held, aperture, events, offsets):
    with TemporaryDirectory(prefix="nsh-drawer-verify-") as scratch:
        path = Path(scratch) / "gesture.mp4"
        path.write_bytes(files["gesture.mp4"])
        probe = json.loads(subprocess.check_output([
            "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
            "stream=width,height,time_base:frame=pts,best_effort_timestamp_time", "-of", "json", str(path),
        ], timeout=15))
        stream, = probe["streams"]
        dims = tuple(trial["display_pixels"])
        need((stream["width"], stream["height"]) == dims, "Original MP4 dimensions disagree with the native fixture")
        pts = [int(row["pts"]) for row in probe["frames"]]
        stamp = [row["best_effort_timestamp_time"] for row in probe["frames"]]
        scale = Fraction(stream["time_base"])
        need(len(pts) >= 3 and scale > 0 and all(a < b for a, b in zip(pts, pts[1:]))
             and stamp == [row["best_effort_timestamp_time"] for row in json.loads(files["video-pts.json"])["frames"]]
             and all(abs(float(point * scale) - float(t)) < 1e-6 for point, t in zip(pts, stamp)),
             "Archived and original MP4 presentation timestamps do not agree")
        clock = {"status": "verified"}
        try:
            time_base, pairs = read_frame_clock(path)
            need(time_base == scale and [p for p, _ in pairs] == pts, "Strict MP4 clock returned other frames")
            boot = [t for _, t in pairs]
        except ValueError as error:
            boot = None
            clock = {"status": "unverified", "reason": str(error)}
            if str(error) == "Winscope boot-clock times do not match video PTS":
                raw_boot = winscope_clock(files["gesture.mp4"], len(pts))
                tick = scale * NANOSECONDS
                clock["outliers"] = [
                    {"frame": i, "pts": point, "recorded_boot_ns": guest, "residual_ns": float(error)}
                    for i, (point, guest) in enumerate(zip(pts, raw_boot), 1)
                    if abs(error := guest - raw_boot[0] - (point - pts[0]) * tick) > tick + 1000
                ]
        summaries = []
        references = {name: img.crop(roi).resize((128, 142)).convert("L") for name, img in images.items()
                      if name in ("before", "held-display", "settled")}
        for index, frame in enumerate(video_frames(path, len(pts), dims)):
            mini = frame.crop(roi).resize((128, 142)).convert("L")
            distances = {name: sum(level * count for level, count in enumerate(
                ImageChops.difference(ref, mini).histogram())) / (128 * 142) for name, ref in references.items()}
            band = grip_band(frame, trial)
            summaries.append({"frame": index + 1, "pts": pts[index], "pts_seconds": stamp[index],
                              "boot_ns": boot[index] if boot else None,
                              "grip_y": band[0][0] if len(band) == 1 else None, "roi_mean_gray_delta": distances})
    initial = [frame for frame in summaries if frame["grip_y"] == first and frame["roi_mean_gray_delta"]["before"] <= 2]
    matched = [frame for frame in summaries if frame["grip_y"] == held and frame["roi_mean_gray_delta"]["held-display"] <= 2]
    final = [frame for frame in summaries if frame["grip_y"] == (None if mode == "up" else first)
             and frame["roi_mean_gray_delta"]["settled"] <= 2]
    farthest = max((f["grip_y"] for f in summaries if f["grip_y"] is not None), default=None)
    need(initial and final and initial[0]["frame"] < final[-1]["frame"] and final[-1]["frame"] == len(pts),
         "Original MP4 lacks ordered open and settled reference poses")
    if mode != "no-move":
        need(matched and farthest > first and initial[0]["frame"] < matched[0]["frame"] < final[-1]["frame"],
             "Original MP4 does not show the displaced held screenshot pose before settlement")
    else:
        need(farthest == first and all(f["grip_y"] == first for f in summaries),
             "Stationary CANCEL motion is inconsistent with its original MP4")
    report = {"visual_status": "observed", "frames": len(pts), "time_base": str(scale),
              "clock": clock, "farthest_grip_y": farthest,
              "open_frame": initial[0], "matching_held_frames": matched, "settled_frame": final[-1]}
    if boot:
        before_down = events[0]["dispatch_monotonic_ns"] + offsets[0]
        after_terminal = events[-1]["acknowledged_boot_ns"]
        need(initial[0]["boot_ns"] < before_down and final[-1]["boot_ns"] > after_terminal,
             "MP4 initial/settled frames do not bound target input receipts")
        inside = [frame for frame in matched if aperture[0] <= frame["boot_ns"] <= aperture[1]]
        need(mode == "no-move" or inside, "No matching original moving hold frame inside the proven capture aperture")
        report["held_frames_in_aperture"] = inside
    return report


def verify_trial(files, mode, session, report):
    trial = json.loads(files["trial.json"])
    need(trial["mode"] == mode, "Trial identity or mode does not match the archive")
    before, _ = window_snapshot(files["windows-before.log"].decode())
    after, remaining = window_snapshot(files["windows-after.log"].decode(), require_focus=mode != "up")
    if mode == "up":
        need(before not in remaining and any((item.pid, item.uid) == (before.pid, before.uid) for item in remaining),
             "UP did not retire the original Drawer window while keeping its NSH activity")
    else:
        need(before == after, "CANCEL did not keep the same focused Drawer window")
    screenshot = json.loads(files["held-display.json"])
    injections = injector_events(files["instrumentation.log"].decode(), mode, trial["touch_pixels"],
                                  trial["delta_y_pixels"], screenshot, session)
    events, offsets = verify_input(files["input.pftrace"], before, injections)
    aperture = held_aperture(screenshot, events, offsets)
    report.update(window=asdict(before), input={"status": "verified", "events": events,
                  "monotonic_to_boot_offset_ns": offsets, "held_capture_boot_ns": aperture})
    images, roi, first, held = original_poses(files, trial, mode)
    report["pixels"] = {"status": "observed", "before_grip_y": first, "held_grip_y": held,
                        "held_displacement_px": held - first, "roi_px": roi}
    report["video"] = inspect_video(files, trial, mode, images, roi, first, held, aperture, events, offsets)
    report["status"] = report["video"]["clock"]["status"]


def verify_archive(path, source):
    need(re.fullmatch(r"[a-f0-9]{40}", source), "An exact source SHA is required")
    with ZipFile(path) as archive:
        names = archive.namelist()
        need(len(names) == len(set(names)), "Duplicate raw files in the diagnostic archive")
        roots = [name.removesuffix("/report.md") for name in names
                 if re.fullmatch(r"drawer-cancel-probe/run-[A-Za-z0-9_-]+/report\.md", name)]
        need(len(roots) == 1, "Expected one original Drawer diagnostic session")
        root = roots[0]
        header = archive.read(root + "/report.md").decode()
        need(re.findall(r"Source `([a-f0-9]{40})`", header) == [source], "Diagnostic source SHA does not match")
        junit = ElementTree.fromstring(archive.read(root + "/native-test.xml"))
        cases = junit.findall(".//testcase")
        need([junit.get(key) for key in ("tests", "failures", "errors", "skipped")] == ["3", "0", "0", "0"]
             and {item.get("name") for item in cases} == {f"{trial}-light-motion" for trial in TRIALS}
             and len(cases) == 3 and not any(len(item) for item in cases), "Expected three exact passing native trials")
        report = {"source": source, "session": root.split("/")[-1], "native_junit_passes": 3, "trials": {}}
        for trial, mode in TRIALS.items():
            sidecar = {"mode": mode, "status": "unverified"}
            report["trials"][trial] = sidecar
            try:
                prefix = root + f"/{trial}/"
                regions = [name.removeprefix(prefix) for name in names
                           if re.fullmatch(re.escape(prefix) + r"region_(?:-?[0-9]+_){5}-?[0-9]+\.png", name)]
                need(len(regions) == 1, "Expected one original native Drawer layout screenshot")
                files = {name: archive.read(prefix + name) for name in (*FILES, *regions)}
                sidecar["sha256"] = {name: sha256(raw).hexdigest() for name, raw in files.items()}
                verify_trial(files, mode, report["session"], sidecar)
            except INVALID as error:
                sidecar["reason"] = str(error)
    report["status"] = "verified" if all(trial["status"] == "verified" for trial in report["trials"].values()) else "unverified"
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--source", required=True)
    args = parser.parse_args()
    try:
        report = verify_archive(args.archive, args.source)
    except (*INVALID, BadZipFile, ElementTree.ParseError) as error:
        print(json.dumps({"status": "invalid", "reason": str(error)}, indent=2))
        return 1
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "verified" else 2


if __name__ == "__main__":
    raise SystemExit(main())
