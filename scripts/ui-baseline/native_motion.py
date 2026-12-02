"""Record native touch gestures and animations on Android and iOS."""

import argparse
import csv
from io import BytesIO
import json
from math import isfinite
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
from tempfile import mkdtemp
import time
import xml.etree.ElementTree as ET

from PIL import Image, ImageChops, ImageFilter, ImageOps, ImageStat

from animation import component_list, selected_cases, sheet_pose
from motion_samples import thumb_center
from run import Case, ROOT, capture_native, cases, revision


CASES = {
    "drawer": ("drawer", "drawer-swipe-dismissed"),
    "carousel": ("carousel", "carousel-swipe-next"),
    "carousel-last-edge": ("carousel", "carousel-last-edge"),
    "carousel-nested": ("carousel", "carousel-nested"),
    "sheet": ("sheet", "sheet-mobile-motion"),
    "sheet-close": ("sheet", "sheet-close-mobile-motion"),
    "switch-normal": ("switch", "switch-mobile-motion"),
    "switch-reduced": ("switch", "switch-mobile-reduced-motion"),
}
PHASES = ("last-edge-setup", "before", "held", "on", "opening", "closing", "released", "inner-settled", "settled")
ANDROID_SHEET_BATCH = {"drawer", "carousel", "carousel-last-edge", "sheet", "switch-normal", "switch-reduced"}
ANDROID_SHEET_BATCH_WITH_NESTED = ANDROID_SHEET_BATCH | {"carousel-nested"}
SHEET_FRAME_FAILURE = "sheet has fewer than two distinct intermediate changes"
SCREEN_MATCH_LIMIT = 12
RETRYABLE_CAPTURE_EXIT = 75
ANDROID_OFFLINE_EXIT = 76
ANDROID_CHECK_DEVICE_EXIT = 77
RECORDING_STOPPED = "Simulator recording ended before the gesture settled"
IOS_SHEET_CODECS = ("h264", "hevc")


class UnusableRecording(RuntimeError):
    """The recorder could not see the app, independent of gesture behavior."""


def android_transport_exit(junit, selected, capture_errors, device):
    try:
        report = ET.parse(junit)
    except FileNotFoundError:
        return ANDROID_CHECK_DEVICE_EXIT
    except (OSError, ET.ParseError):
        return None
    tests = report.findall(".//testcase")
    expected = {f"{case}-light-motion": case for case in selected}
    if report.find(".//error") is not None or len(tests) != len(expected):
        return None
    if {test.get("name") for test in tests} != set(expected):
        return None
    allowed_capture_errors = set()
    offline = False
    for test in tests:
        if test.find("skipped") is not None:
            return None
        failure = test.find("failure")
        if failure is None:
            continue
        message = failure.get("message", "")
        adb_failure = re.fullmatch(r'open\("[^"\n]+"\): adb [^\n]+ failed: adb: (.+)', message)
        if adb_failure and adb_failure[1] in ("device offline", f"device '{device}' not found"):
            offline = True
        elif message != "the host left":
            return None
        case = expected[test.get("name")]
        allowed_capture_errors.update((
            f"{case} never reached its input checkpoint",
            f"{case} recording: {RECORDING_STOPPED}",
            f"{case} recording: Missing settled frame for {case}",
        ))
    if not allowed_capture_errors or not set(capture_errors) <= allowed_capture_errors:
        return None
    return ANDROID_OFFLINE_EXIT if offline else ANDROID_CHECK_DEVICE_EXIT


def passing_motion_junit(path, selected):
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return False
    expected = {f"{case}-light-motion" for case in selected}
    if root.tag != "testsuites" or len(root) != 1:
        return False
    suite = root[0]
    name = ".nsh/ui-baseline-native.test.ts"
    counters = {"tests": str(len(expected)), "failures": "0", "errors": "0", "skipped": "0"}
    return (suite.tag == "testsuite" and suite.get("name") == name
            and all(root.get(key) == suite.get(key) == value for key, value in counters.items())
            and len(suite) == len(expected) and {test.get("name") for test in suite} == expected
            and all(test.tag == "testcase" and test.get("classname") == name and not len(test) for test in suite))


def comparable(source):
    with Image.open(source) as image:
        crop = image.crop((0, image.height // 12, image.width, image.height * 11 // 12))
        return crop.resize((96, 160)).convert("L")


def distance(a, b):
    return sum(level * count for level, count in enumerate(ImageChops.difference(a, b).histogram()))


def require_visible(reference, decoded, phase):
    mismatch = min(distance(reference, frame) for frame in decoded) / (reference.width * reference.height)
    if mismatch > SCREEN_MATCH_LIMIT:
        raise UnusableRecording(f"App {phase} frame is obscured or missing in the emulator display "
                                f"(mean pixel difference {mismatch:.1f})")


def distinct_changes(decoded):
    previous = None
    changes = 0
    for frame in decoded:
        if previous is None:
            previous = frame
        elif sum(ImageChops.difference(previous, frame).histogram()[17:]) >= 24:
            changes += 1
            previous = frame
    return changes


def carousel_pose_changed(before, after):
    red, green, blue = ImageChops.difference(before, after).split()
    difference = ImageChops.lighter(red, ImageChops.lighter(green, blue))
    changed = difference.point(lambda value: int(value > 8))
    # Require three changed pixels in one 3-by-3 neighborhood, even at the crop edge.
    neighbors = ImageOps.expand(changed, border=1).filter(ImageFilter.Kernel((3, 3), (1,) * 9, scale=1))
    return neighbors.getextrema()[1] >= 3


def carousel_last_edge(folder, decoded):
    views = []
    for phase in ("last-edge-setup", "before", "settled"):
        path = folder / f"{phase}.png"
        require_visible(comparable(path), decoded, phase)
        with Image.open(path) as image:
            # The standalone example is centered. Leave the system bars outside the check.
            band = image.crop((0, image.height // 4, image.width, image.height * 3 // 4))
            views.append(band.convert("RGB"))
    setup, before, settled = views
    if setup.size != before.size or settled.size != before.size:
        raise RuntimeError("Carousel last-edge capture dimensions changed")
    if not carousel_pose_changed(setup, before):
        raise RuntimeError("Moving to the last Carousel slide did not change the visible example")
    if carousel_pose_changed(before, settled):
        raise RuntimeError("The visible Carousel position changed after an outward swipe from the last slide")
    return distinct_changes(decoded)


def nested_track_readers(folder):
    marker = next(folder.glob("region_*.png"), None)
    if marker is None:
        raise RuntimeError("Missing nested Carousel track bounds")
    x, y, width, height, viewport = map(int, marker.stem.removeprefix("region_").split("_"))
    if min(width, height, viewport) <= 0:
        raise RuntimeError("Invalid nested Carousel track bounds")

    def track(path):
        with Image.open(path) as image:
            scale = image.width / viewport
            # Sample the slide backgrounds left of the labels and inside the viewport.
            left, top, right, bottom = (round(value * scale) for value in (
                x + width * 0.13, y + height * 0.05, x + width * 0.28, y + height * 0.95
            ))
            if not (0 <= left < right <= image.width and 0 <= top < bottom <= image.height):
                raise RuntimeError("Nested Carousel track is outside the recorded image")
            return image.crop((left, top, right, bottom)).resize((96, 160)).convert("L")

    def forest_anchor(path):
        with Image.open(path) as image:
            scale = image.width / viewport
            left, right = (round(value * scale) for value in (x + width / 2, x + width))
            red, green, blue = image.crop((left, 0, right, image.height)).convert("RGB").split()
        magenta = ImageChops.multiply(red.point(lambda value: 255 if value >= 170 else 0),
                                     blue.point(lambda value: 255 if value >= 150 else 0))
        magenta = ImageChops.multiply(magenta, green.point(lambda value: 255 if value <= 95 else 0))
        bounds = magenta.getbbox()
        if bounds is None:
            return None
        x0, y0, x1, y1 = bounds
        if (not 20 <= (x1 - x0) / scale <= 28 or not 6 <= (y1 - y0) / scale <= 14
                or magenta.histogram()[255] < (x1 - x0) * (y1 - y0) * 0.75):
            return None
        return (left + (x0 + x1) / 2) / scale, (y0 + y1) / 2 / scale

    return track, forest_anchor


def nested_outer_motion(folder, names, samples, anchor):
    inner = anchor(folder / "inner-settled.png")
    outer = anchor(folder / "settled.png")
    if inner is None or outer is None:
        raise RuntimeError("Nested Carousel outer motion unverified: a Forest screenshot anchor is missing or clipped")
    if abs(inner[0] - outer[0]) > 2 or inner[1] - outer[1] < 24:
        raise RuntimeError("Nested Carousel outer motion unverified: the Forest screenshot did not move up 24 points")

    def matches(observed, expected):
        return observed is not None and max(abs(a - b) for a, b in zip(observed, expected)) <= 2

    final = anchor(names[-1])
    if not matches(final, outer):
        raise UnusableRecording("Nested Carousel outer motion unverified: final video frame does not match the Forest anchor")
    candidates = ((index, anchor(name)) for index, name in enumerate(names[:-1]))
    start = next(((index, pose) for index, pose in candidates
                  if matches(pose, inner) and pose[1] - final[1] >= 24), None)
    if start is None:
        raise UnusableRecording("Nested Carousel outer motion unverified: no inner-settled Forest pose before the outer one")
    index, initial = start
    if float(samples[index]["best_effort_timestamp_time"]) >= float(samples[-1]["best_effort_timestamp_time"]):
        raise UnusableRecording("Nested Carousel outer motion unverified: the two poses lack ordered video timestamps")
    with (folder / "nested-outer-motion.csv").open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(("phase", "video_frame", "presentation_seconds", "anchor_x_points", "anchor_y_points"))
        for phase, i, pose in (("inner-settled", index, initial), ("settled", len(names) - 1, final)):
            x, y = pose
            writer.writerow((phase, names[i].name, samples[i]["best_effort_timestamp_time"], f"{x:.2f}", f"{y:.2f}"))
    return index


def nested_ios_release(folder, names, samples, decoded, read_frame, inner_index):
    for phase in ("held", "released"):
        if not (folder / f"{phase}.png").is_file():
            raise RuntimeError(f"Missing nested Carousel {phase} checkpoint on iOS")
    before, held, released, inner = (
        read_frame(folder / f"{phase}.png") for phase in ("before", "held", "released", "inner-settled")
    )
    pixels = held.width * held.height
    limit = SCREEN_MATCH_LIMIT * pixels
    if inner_index < 2:
        raise UnusableRecording("iOS nested Carousel release unverified: no held interval before inner settlement")
    if sum(ImageChops.difference(before, held).histogram()[17:]) < 24:
        raise UnusableRecording("iOS nested Carousel release unverified: before and held screenshots are indistinguishable")
    held_index = min(range(1, inner_index), key=lambda i: distance(held, decoded[i]))
    require_visible(held, [decoded[held_index]], "while holding the inner Carousel swipe")
    require_visible(inner, [decoded[inner_index]], "at inner Carousel settlement")
    if distance(released, held) <= limit:
        raise UnusableRecording("iOS nested Carousel release unverified: released and held screenshots are indistinguishable")

    pts = [float(sample["best_effort_timestamp_time"]) for sample in samples]
    # An already-settled release may share one source frame with inner settlement.
    candidates = [i for i in range(held_index + 1, inner_index + 1)
                  if pts[held_index] < pts[i] <= pts[inner_index]
                  and distance(released, decoded[i]) <= limit
                  and distance(held, decoded[i]) > limit
                  and distance(decoded[held_index], decoded[i]) > limit]
    if not candidates:
        gap = max(b - a for a, b in zip(pts[held_index:inner_index], pts[held_index + 1:inner_index + 1]))
        raise UnusableRecording(
            f"iOS nested Carousel release unverified: no distinct release pose between held and inner settlement "
            f"(largest adjacent video gap {gap * 1000:.0f} ms)"
        )
    release_index = min(candidates, key=lambda i: distance(released, decoded[i]))
    begin = min(range(held_index), key=lambda i: distance(before, decoded[i]))
    require_visible(before, [decoded[begin]], "before the held inner Carousel swipe")
    with (folder / "nested-ios-release.csv").open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(("phase", "video_frame", "presentation_seconds", "mean_checkpoint_difference"))
        for phase, index, reference in (("held", held_index, held), ("released", release_index, released),
                                        ("inner-settled", inner_index, inner)):
            writer.writerow((phase, names[index].name, samples[index]["best_effort_timestamp_time"],
                             f"{distance(reference, decoded[index]) / pixels:.3f}"))
    return distinct_changes(decoded[begin:held_index + 1])


def preferred_android_sheet_opening(names, begin, end, candidates, onset, stable, middle):
    # The right-hand phone Sheet starts near a quarter of the viewport.
    with Image.open(names[begin]) as closed, Image.open(names[end]) as opened:
        search_start = opened.width // 5
        light, _, closed_edge = sheet_pose(closed, search_start)
        dark, solid_panel, rest_edge = sheet_pose(opened, search_start)
    if closed_edge is not None or rest_edge is None:
        return middle
    active = [index for _, index in sorted(candidates) if onset <= index < stable]
    # Prefer distinct edges. A fading panel can be only four luminance levels brighter than its backdrop.
    for contrast in (5, 4):
        for index in active:
            with Image.open(names[index]) as frame:
                shade, panel, edge = sheet_pose(frame, search_start, edge_contrast=contrast)
                if (edge is not None and rest_edge < edge < frame.width // 2
                        and dark < shade < light and shade < panel < solid_panel):
                    return index
    return middle


def select_ios_sheet_closing_pose(folder, names, samples, begin, end, candidates, onset, stable):
    def read_pose(index):
        with Image.open(names[index]) as frame:
            return sheet_pose(frame, frame.width // 5)

    dark, solid_panel, rest_edge = read_pose(begin)
    light, _, settled_edge = read_pose(end)
    valid_endpoints = rest_edge is not None and settled_edge is None and dark < solid_panel and dark < light
    with Image.open(names[begin]) as frame:
        panel_sample_start = frame.width * 7 // 8
    ordinary = {index for _, index in candidates}
    selected = None
    with (folder / "sheet-closing-poses.csv").open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(("phase", "video_frame", "original_pts_seconds", "backdrop_luma", "panel_luma",
                         "panel_edge_px", "ordinary_middle", "physical_middle"))
        for index in range(begin, end + 1):
            shade, panel, edge = read_pose(index)
            # Keep the ordinary motion threshold and timing window. The original
            # frame must also show both backdrop release and a displaced, fading panel.
            eligible = (valid_endpoints and index in ordinary and onset <= index < stable
                        and edge is not None and rest_edge < edge < panel_sample_start
                        and dark < shade < light and shade < panel < solid_panel)
            if eligible and selected is None:
                selected = index
            phase = {begin: "open", end: "settled", selected: "selected"}.get(index, "recorded")
            writer.writerow((phase, names[index].name, samples[index]["pts_time"], shade, panel, edge,
                             int(index in ordinary), int(eligible)))
    if not valid_endpoints:
        raise RuntimeError("iOS Sheet diagnostic cannot establish physical open and settled endpoints")
    if selected is None:
        raise RuntimeError("iOS Sheet diagnostic has no eligible original frame with a displaced and fading panel")
    return selected


def sheet_transition(folder, names, decoded, samples, phase, prefer_panel=False, *, check_closing_pose=False):
    if len(decoded) < 3:
        raise RuntimeError(f"Sheet {phase} requires at least three recorded frames")
    before = comparable(folder / "before.png")
    settled = comparable(folder / "settled.png")
    require_visible(before, decoded[:-2], f"before {phase} the sheet")
    begin = min(range(len(decoded) - 2), key=lambda i: distance(before, decoded[i]))
    require_visible(settled, decoded[begin + 2:], f"after {phase} the sheet")
    end = min(range(begin + 2, len(decoded)), key=lambda i: distance(settled, decoded[i]))
    start, finish = decoded[begin], decoded[end]
    total = distance(start, finish)
    if total < start.width * start.height:
        raise RuntimeError(f"Sheet {phase} did not change enough of the recorded screen")
    candidates = []
    for i in range(begin + 1, end):
        earlier, later = distance(start, decoded[i]), distance(finish, decoded[i])
        if min(earlier, later) >= total * 0.10:
            candidates.append((abs(earlier - later) + abs(earlier + later - total), i))
    if not candidates:
        if check_closing_pose:
            select_ios_sheet_closing_pose(folder, names, samples, begin, end, candidates, begin, end)
        raise RuntimeError(f"Sheet {phase} is missing an intermediate frame")
    _, middle = min(candidates)
    onset = next(i for i in range(begin + 1, middle + 1) if distance(start, decoded[i]) >= total * 0.10)
    stable = next(i for i in range(middle + 1, end + 1) if distance(finish, decoded[i]) <= total * 0.05)
    changes = distinct_changes(decoded[onset - 1:stable + 1])
    # A retry-eligible lone pose keeps its original selection and timing.
    if prefer_panel and changes >= 2 and len(candidates) > 1:
        middle = preferred_android_sheet_opening(names, begin, end, candidates, onset, stable, middle)
    if check_closing_pose:
        middle = select_ios_sheet_closing_pose(folder, names, samples, begin, end, candidates, onset, stable)
    shutil.copyfile(names[middle], folder / f"{phase}.png")
    with (folder / "sheet-timing.csv").open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(("phase", "video_frame", "presentation_seconds"))
        initial = "closed" if phase == "opening" else "open"
        for checkpoint, i in ((initial, begin), ("onset", onset), (phase, middle), ("stable", stable)):
            writer.writerow((checkpoint, names[i].name, samples[i]["best_effort_timestamp_time"]))
    duration = float(samples[stable]["best_effort_timestamp_time"]) - float(samples[onset]["best_effort_timestamp_time"])
    if duration > 0.75:
        raise RuntimeError(f"Sheet {phase} took {duration * 1000:.0f} ms to settle after motion began")
    return changes


def switch_frames(folder, names, samples):
    marker = next(folder.glob("region_*.png"), None)
    if marker is None:
        raise RuntimeError("Missing Switch track bounds")
    x, y, width, height, viewport = map(int, marker.stem.removeprefix("region_").split("_"))

    def position(path):
        with Image.open(path) as image:
            scale = image.width / viewport
            box = tuple(round(coord * scale) for coord in (x, y, x + width, y + height))
            track = image.crop(box).convert("L")
        center = thumb_center(track, inset=max(1, round(2 * scale)))
        return center / scale if center is not None else None

    before, on, settled = (position(folder / f"{phase}.png") for phase in ("before", "on", "settled"))
    if (None in (before, on, settled) or on - before < width / 4
            or abs(settled - before) > 2):
        raise RuntimeError("Switch track does not show the expected endpoint positions")
    positions = [position(path) for path in names]
    reduced = folder.name == "switch-reduced"
    report = []
    start_index = 0
    for start, end, phase in ((before, on, "toggling-on"), (on, settled, "toggling-off")):
        finish = next((i for i in range(start_index + 1, len(positions))
                       if positions[i] is not None and abs(positions[i] - end) <= 1.5), None)
        if finish is None:
            raise RuntimeError(f"Recording never shows the Switch endpoint for {phase}")
        begin = next((i for i in range(finish - 1, start_index - 1, -1)
                      if positions[i] is not None and abs(positions[i] - start) <= 1.5), None)
        if begin is None:
            raise RuntimeError(f"Recording never shows the Switch start for {phase}")
        low, high = sorted((start, end))
        middle = (low + high) / 2
        between = [(abs(value - middle), i) for i, value in enumerate(positions[begin + 1:finish], begin + 1)
                   if value is not None and low + 2 < value < high - 2]
        seconds = float(samples[finish]["best_effort_timestamp_time"]) - float(samples[begin]["best_effort_timestamp_time"])
        if reduced:
            if between:
                raise RuntimeError(f"Reduced motion still animates the Switch thumb during {phase}")
        elif between:
            shutil.copyfile(names[min(between)[1]], folder / f"{phase}.png")
        else:
            raise RuntimeError(f"No intermediate Switch thumb position during {phase}")
        report.append((phase, start, end, len(between), seconds))
        start_index = finish
    with (folder / "switch-motion.csv").open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(("transition", "start_points", "end_points", "intermediate_samples", "sample_gap_seconds"))
        writer.writerows((phase, f"{start:.2f}", f"{end:.2f}", count, f"{elapsed:.3f}")
                         for phase, start, end, count, elapsed in report)
    return sum(count for _, _, _, count, _ in report)


def ios_recorder_status(folder, fixture=None):
    return ROOT / ".nsh" / f"ui-motion-recorder-{fixture or folder.name}-light-motion.txt"


def wait_for_recording_end(recorder, capture, recording_end, timeout):
    deadline = time.monotonic() + timeout
    while not recording_end.is_file() and capture.poll() is None and time.monotonic() < deadline:
        if recorder.poll() is not None:
            raise RuntimeError(RECORDING_STOPPED)
        time.sleep(0.05)


def record_ios(device, folder, capture, raw, recording_end, codec, fixture):
    status = ios_recorder_status(folder, fixture)
    log_path = folder / "recorder.log"
    started = False
    try:
        with log_path.open("w") as log:
            recorder = subprocess.Popen(["xcrun", "simctl", "io", device, "recordVideo", f"--codec={codec}", str(raw)],
                                        stdout=log, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 35
            while recorder.poll() is None and capture.poll() is None and time.monotonic() < deadline:
                if "Recording started" in log_path.read_text(errors="replace"):
                    status.write_text("started")
                    started = True
                    break
                time.sleep(0.05)
            if not started:
                raise UnusableRecording("iOS recorder did not start within 35 seconds")
            try:
                wait_for_recording_end(recorder, capture, recording_end, 60)
            except RuntimeError as error:
                raise UnusableRecording("iOS recorder stopped before the gesture settled") from error
        finally:
            if recorder.poll() is None:
                if started:
                    recorder.send_signal(signal.SIGINT)
                else:
                    recorder.kill()
            try:
                recorder.wait(timeout=15)
            except subprocess.TimeoutExpired as error:
                recorder.kill()
                recorder.wait()
                raise UnusableRecording("iOS recorder did not finalize within 15 seconds") from error
    finally:
        if not started:
            status.write_text("unavailable")
    if not raw.is_file() or raw.stat().st_size == 0:
        raise UnusableRecording("iOS recorder did not produce a usable video")


def record(platform, device, folder, capture, *, ios_codec="h264", ios_fixture=None):
    raw = folder / ("gesture.mov" if platform == "ios" else "gesture.mp4")
    raw.unlink(missing_ok=True)
    remote = f"/sdcard/nsh-baseline-{capture.pid}-{folder.name}.mp4"
    adb = ["adb", "-s", device]
    folder.mkdir(parents=True, exist_ok=True)
    recording_end = folder / "settled.png"
    if platform == "ios":
        start = time.time()
        record_ios(device, folder, capture, raw, recording_end, ios_codec, ios_fixture)
    else:
        display = subprocess.check_output([*adb, "exec-out", "screencap", "-p"], timeout=5)
        (folder / "display.png").write_bytes(display)
        require_visible(comparable(folder / "ready.png"), [comparable(BytesIO(display))], "ready")
        start = time.time()
        recorder = subprocess.Popen(
            [*adb, "shell", f"echo $$; exec screenrecord --time-limit 40 {remote}"],
            stdout=subprocess.PIPE, text=True,
        )
        pid = None
        try:
            pid = int(recorder.stdout.readline())
            wait_for_recording_end(recorder, capture, recording_end, 40)
        finally:
            if recorder.poll() is None:
                if pid is not None:
                    subprocess.run([*adb, "shell", "kill", "-2", str(pid)], check=False)
                else:
                    recorder.terminate()
            try:
                recorder.wait(timeout=15)
            except subprocess.TimeoutExpired:
                recorder.kill()
                recorder.wait()
                raise
        subprocess.run([*adb, "pull", remote, str(raw)], check=True)
        subprocess.run([*adb, "shell", "rm", remote], check=True)
    if not recording_end.is_file():
        raise RuntimeError(f"Missing settled frame for {folder.name}")
    if not raw.is_file() or raw.stat().st_size == 0:
        raise RuntimeError(f"Simulator did not write a recording for {folder.name}")
    return raw, start


def original_video_samples(raw, *, timeout=None, include_pts=False):
    fields = "best_effort_timestamp_time,pts_time" if include_pts else "best_effort_timestamp_time"
    timestamps = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", f"frame={fields}", "-of", "json", str(raw),
    ], timeout=timeout)
    return json.loads(timestamps)["frames"]


def frames(raw, start, platform=None, *, require_original_pts=False):
    folder = raw.parent
    target = folder / "frames"
    if target.exists():
        shutil.rmtree(target)
    target.mkdir()
    subprocess.run([
        "ffmpeg", "-v", "error", "-y", "-i", str(raw),
        "-vf", "scale='min(660,iw)':-2,settb=1/60,setpts=N", "-enc_time_base", "1:60",
        "-fps_mode", "passthrough", str(target / "%05d.png"),
    ], check=True)
    samples = original_video_samples(raw, include_pts=require_original_pts, timeout=15 if require_original_pts else None)
    names = sorted(target.glob("*.png"))
    if len(names) != len(samples) or len(names) < 2:
        raise RuntimeError(f"Invalid video timeline for {folder.name}")
    with (folder / "frame-times.csv").open("w", newline="") as file:
        writer = csv.writer(file)
        columns = ("frame", "presentation_seconds")
        if require_original_pts:
            writer.writerow((*columns, "original_pts_seconds"))
            writer.writerows((name.name, stamp.get("best_effort_timestamp_time"), stamp.get("pts_time"))
                             for name, stamp in zip(names, samples))
        else:
            writer.writerow(columns)
            writer.writerows((name.name, stamp["best_effort_timestamp_time"]) for name, stamp in zip(names, samples))
    if require_original_pts:
        try:
            original = [float(stamp["pts_time"]) for stamp in samples]
            best = [float(stamp["best_effort_timestamp_time"]) for stamp in samples]
        except (KeyError, TypeError, ValueError) as error:
            raise RuntimeError("The original recording has missing presentation timestamps") from error
        if original != best or not all(map(isfinite, original)) or any(b <= a for a, b in zip(original, original[1:])):
            raise RuntimeError("The original recording has inconsistent presentation timestamps")
    phases = {}
    with (folder / "gesture-events.csv").open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(("observed_phase", "host_seconds_after_recorder_start"))
        for phase in PHASES:
            marker = folder / f"{phase}.png"
            if marker.is_file():
                phases[phase] = marker.stat().st_mtime - start
                writer.writerow((phase, f"{phases[phase]:.3f}"))

    nested = folder.name == "carousel-nested"
    read_frame = comparable
    if nested:
        read_frame, forest_anchor = nested_track_readers(folder)
    decoded = [read_frame(name) for name in names]
    if nested:
        before, inner = (read_frame(folder / f"{phase}.png") for phase in ("before", "inner-settled"))
        if ImageStat.Stat(before).mean[0] < 180 or ImageStat.Stat(inner).mean[0] > 75:
            raise RuntimeError("Nested Carousel track crop does not show the light Coast and dark Forest endpoints")
        require_visible(before, decoded, "before the inner Carousel swipe")
        require_visible(inner, decoded, "after the inner Carousel swipe")
        if raw.suffix == ".mov":
            inner_index = nested_outer_motion(folder, names, samples, forest_anchor)
            changes = nested_ios_release(folder, names, samples, decoded, read_frame, inner_index)
            return len(names), {folder.name: changes}
    if folder.name == "carousel-last-edge":
        return len(names), {folder.name: carousel_last_edge(folder, decoded)}
    if folder.name in ("sheet", "sheet-close"):
        phase = "opening" if folder.name == "sheet" else "closing"
        prefer_panel = platform == "android" and phase == "opening"
        check_closing_pose = require_original_pts and platform == "ios" and phase == "closing"
        changes = sheet_transition(folder, names, decoded, samples, phase, prefer_panel,
                                   check_closing_pose=check_closing_pose)
        return len(names), {folder.name: changes}

    if folder.name.startswith("switch-"):
        for phase in ("before", "on", "settled"):
            require_visible(comparable(folder / f"{phase}.png"), decoded, phase)
        return len(names), {folder.name: switch_frames(folder, names, samples)}
    # The iOS recorder's presentation clock can start after the host launch.
    # Match its actual before/held screenshots to video frames so release
    # motion never counts toward the held interval.
    if "held" in phases:
        before, held = read_frame(folder / "before.png"), read_frame(folder / "held.png")
        if nested:
            require_visible(held, decoded, "while holding the inner Carousel swipe")
        if sum(ImageChops.difference(before, held).histogram()[17:]) < 24:
            selected = [before, held]
        else:
            end = min(range(1, len(decoded)), key=lambda i: distance(held, decoded[i]))
            begin = min(range(end), key=lambda i: distance(before, decoded[i]))
            selected = decoded[begin:end + 1]
    else:
        require_visible(read_frame(folder / "before.png"), decoded, "before input")
        require_visible(read_frame(folder / "released.png"), decoded, "after release")
        first_pts = float(samples[0]["best_effort_timestamp_time"])
        selected = [frame for frame, sample in zip(decoded, samples)
                    if phases["before"] - 0.25 <= float(sample["best_effort_timestamp_time"]) - first_pts
                    <= phases["released"] + 0.10]

    if nested:
        nested_outer_motion(folder, names, samples, forest_anchor)
    return len(names), {folder.name: distinct_changes(selected)}


def sheet_opening_gap(folder):
    """Check the original PTS surrounding a lone opening pose after normal analysis passed."""
    try:
        with (folder / "sheet-timing.csv").open(newline="") as file:
            rows = list(csv.DictReader(file))
        markers = {row["phase"]: (row["video_frame"], row["presentation_seconds"]) for row in rows}
        if len(rows) != 4 or set(markers) != {"closed", "onset", "opening", "stable"}:
            return None
        if markers["onset"] != markers["opening"]:
            return None
        names = sorted((folder / "frames").glob("*.png"))
        samples = original_video_samples(folder / "gesture.mp4", timeout=15, include_pts=True)
        raw_pts = [sample["pts_time"] for sample in samples]
        if any(point != sample["best_effort_timestamp_time"] for point, sample in zip(raw_pts, samples)):
            return None
        pts = [float(point) for point in raw_pts]
        if (len(names) != len(pts) or not all(map(isfinite, pts))
                or any(before >= after for before, after in zip(pts, pts[1:]))):
            return None
        indices = {(name.name, point): i for i, (name, point) in enumerate(zip(names, raw_pts))}
        closed, middle, stable = (indices[markers[phase]] for phase in ("closed", "opening", "stable"))
        if not (closed < middle and stable == middle + 1):
            return None
        if (folder / "opening.png").read_bytes() != names[middle].read_bytes():
            return None
        require_visible(comparable(folder / "before.png"), [comparable(names[middle - 1])], "before opening")
        require_visible(comparable(folder / "settled.png"), [comparable(names[stable])], "after opening")
        gap = max(pts[middle] - pts[middle - 1], pts[stable] - pts[middle])
        # Six nominal 60 Hz refresh intervals warrant a second observation.
        return gap if gap >= 0.100 else None
    except (OSError, RuntimeError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        return None


def recapture_sheet(output, device, evidence, sibling_cases):
    """Repeat the normal Sheet fixture once using the existing Android host build."""
    initial = evidence / "first-attempt"
    followup = evidence / "repeat"
    initial.mkdir()
    followup.mkdir()
    current_sheet = output / "sheet"
    shutil.copy2(output / "native-test.xml", initial / "native-test.xml")
    shutil.copytree(current_sheet, initial / "sheet")
    first_report = (output / "report.md").read_text()
    for case in sibling_cases:
        path = Path(os.path.relpath(output / case, initial)).as_posix()
        first_report = first_report.replace(f"]({case}/", f"]({path}/")
    (initial / "report.md").write_text(first_report)
    runner = subprocess.Popen([
        sys.executable, str(Path(__file__).resolve()), "--platform", "android", "--device", device,
        "--case", "sheet", "--output", str(followup),
    ], cwd=ROOT, start_new_session=True)
    try:
        status = runner.wait(timeout=240)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(runner.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        runner.wait(timeout=5)
        raise
    retry = followup / "android"
    if status:
        raise RuntimeError(f"Sheet follow-up exited with status {status}")
    if not passing_motion_junit(retry / "native-test.xml", ["sheet"]):
        raise RuntimeError("Sheet follow-up did not record a passing native test")
    for phase in ("before", "settled"):
        with Image.open(initial / "sheet" / f"{phase}.png") as first, Image.open(retry / "sheet" / f"{phase}.png") as second:
            if first.size != second.size or ImageChops.difference(first.convert("RGB"), second.convert("RGB")).getbbox():
                raise RuntimeError(f"Sheet follow-up changed the {phase} endpoint")
    selected = followup / "checkpoints"
    selected.mkdir()
    for phase in ("before", "opening", "settled"):
        shutil.copy2(retry / "sheet" / f"{phase}.png", selected / f"{phase}.png")
    backup = followup / "original-sheet"
    current_sheet.rename(backup)
    try:
        selected.rename(current_sheet)
    except OSError:
        backup.replace(current_sheet)
        raise
    shutil.rmtree(backup, ignore_errors=True)


def ios_codec_folder(output, fixture):
    return output / fixture.removeprefix("sheet-close-") / "sheet-close"


def write_ios_press_bounds(folder, fixture, log):
    pattern = rf"NSH_SHEET_CLOSE_PRESS {re.escape(fixture)}-light-motion (\d+) (\d+)\b"
    events = re.findall(pattern, log)
    if len(events) != 1:
        raise ValueError(f"Expected one host press bracket for {fixture}")
    requested, returned = map(int, events[0])
    before = (folder / "before.png").stat().st_mtime_ns // 1_000_000
    settled = (folder / "settled.png").stat().st_mtime_ns // 1_000_000
    if not before <= requested < returned <= settled:
        raise ValueError(f"Host press bracket is outside the native checkpoints for {fixture}")
    with (folder / "press-bounds.csv").open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(("event", "host_unix_milliseconds"))
        writer.writerows((("before-screenshot-file", before), ("press-requested", requested),
                          ("press-returned", returned), ("settled-screenshot-file", settled)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", required=True, choices=("android", "ios"))
    parser.add_argument("--device", required=True)
    available = tuple(dict.fromkeys(component for component, _ in CASES.values()))
    parser.add_argument("--case", type=lambda value: component_list(value, (*available, *CASES)))
    parser.add_argument("--output", type=Path, default=ROOT / "target/ui-motion")
    parser.add_argument("--ios-sheet-trace", action="store_true",
                        help="Archive the opt-in presentation sidecar from the verified iOS diagnostic host")
    parser.add_argument("--ios-sheet-codecs", action="store_true", help="Record fixed iOS Sheet closing with H.264 and HEVC in one build")
    args = parser.parse_args()
    selected = selected_cases(CASES, args.case)
    trace_archive = None
    trace_reports = set()
    startup = None
    if args.ios_sheet_trace:
        nonce = os.environ.get("SIMCTL_CHILD_NSH_IOS_SHEET_TRACE", "")
        if not args.ios_sheet_codecs or not re.fullmatch(r"[0-9a-f]{32}", nonce):
            parser.error("--ios-sheet-trace requires --ios-sheet-codecs and the verified host launcher")
        from ios_sheet_archive import ERRORS as trace_errors, REPORT as trace_report, SheetArchive
        trace_archive = SheetArchive(args.device, nonce, time.time_ns())
    output = args.output.resolve() / args.platform
    codecs = {}
    if args.ios_sheet_codecs:
        if args.platform != "ios" or selected != ["sheet-close"]:
            parser.error("--ios-sheet-codecs requires --platform ios --case sheet-close")
        output /= "sheet-close-codecs"
        codecs = {f"sheet-close-{codec}": codec for codec in IOS_SHEET_CODECS}
        selected = list(codecs)
    output.mkdir(parents=True, exist_ok=not codecs)
    junit = output / "native-test.xml"
    junit.unlink(missing_ok=True)

    folders = {case: ios_codec_folder(output, case) if codecs else output / case for case in selected}
    for case in selected:
        folder = folders[case]
        folder.mkdir(parents=True, exist_ok=True)
        if args.platform == "ios":
            ios_recorder_status(folder, case).unlink(missing_ok=True)
        for marker in folder.glob("region_*.png"):
            marker.unlink()
        for phase in (*PHASES, "ready", "toggling-on", "toggling-off"):
            (folder / f"{phase}.png").unlink(missing_ok=True)
        if case == "carousel-nested":
            (folder / "nested-outer-motion.csv").unlink(missing_ok=True)
            (folder / "nested-ios-release.csv").unlink(missing_ok=True)

    # Capture each case independently within the same Native Shell test run.
    params = [args.platform, args.device, str(output), selected]
    if codecs:
        params.append(True)
    command = [
        sys.executable, str(Path(__file__).resolve()), "--capture",
        json.dumps(params),
    ]
    if codecs:
        native_log = output / "native-test.log"
        options = {}
        if trace_archive is not None:
            from ios_sheet_startup import SheetStartup, stop_capture_group
            startup = SheetStartup(native_log)
            options = {"start_new_session": True, "env": {**os.environ, "NSH_VERBOSE": "1"}}
        with native_log.open("w") as log:
            runner = subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, **options)
    else:
        runner = subprocess.Popen(command, cwd=ROOT)
    recorded = []
    failures = []
    unusable = []
    transport_exit = None
    pending = set(selected)
    try:
        while pending:
            if startup is not None and startup.expired(pending):
                failures.append(startup.reason)
                break
            ready = sorted(component for component in pending if (folders[component] / "ready.png").is_file())
            if not ready:
                if runner.poll() is not None:
                    failures.extend(f"{component} never reached its input checkpoint" for component in sorted(pending))
                    if startup is not None:
                        startup.reason = f"Native test exited with status {runner.returncode} before ready"
                        startup.note(startup.reason, with_tail=True)
                        failures.append(startup.reason)
                    break
                time.sleep(0.05)
                continue
            for component in ready:
                pending.remove(component)
                folder = folders[component]
                lock = None
                if startup is not None:
                    startup.note(f"{component} reached its native ready checkpoint")
                if trace_archive is not None:
                    state = trace_archive.attempt(component)
                    try:
                        lock = trace_archive.bind(folder, state)
                    except trace_errors as error:
                        state["reason"] = f"Unbound before recording: {error}"
                try:
                    raw, start = record(args.platform, args.device, folders[component], runner,
                                        ios_codec=codecs.get(component, "h264"), ios_fixture=component)
                    recorded.append((component, raw, start))
                except UnusableRecording as error:
                    unusable.append(f"{component}: {error}")
                except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as error:
                    failures.append(f"{component} recording: {error}")
                finally:
                    if trace_archive is not None:
                        if lock is not None:
                            try:
                                trace_archive.archive(folder, state, lock)
                            except trace_errors as error:
                                state["reason"] = f"Bound native trace unavailable or unverified: {error}"
                        try:
                            trace_archive.write(folder, state)
                            trace_reports.add(component)
                        except OSError as error:
                            print(f"{component} presentation report could not be saved: {error}", file=sys.stderr)
                    if startup is not None:
                        startup.recorded(component)
        native_status = None
        if startup is None or startup.reason is None:
            try:
                native_status = runner.wait(timeout=30)
            except subprocess.TimeoutExpired:
                if startup is None:
                    raise
                startup.reason = "Native test did not exit within 30s after capture"
                startup.note(startup.reason, with_tail=True)
                failures.append(startup.reason)
        if native_status:
            if args.platform == "android":
                transport_exit = android_transport_exit(junit, selected, failures, args.device)
            if transport_exit is not None:
                reason = ("ADB lost the device during a native test command" if transport_exit == ANDROID_OFFLINE_EXIT
                          else "Native tests stopped without confirming an ADB transport failure")
                unusable.extend([reason, *failures])
                failures.clear()
            else:
                failures.append("Native gesture assertions failed")
    finally:
        if trace_archive is not None:
            for case in pending:
                state = trace_archive.attempt(case)
                state["reason"] = startup.reason or "Fixture never reached the native ready checkpoint"
                try:
                    trace_archive.write(folders[case], state)
                    trace_reports.add(case)
                except OSError as error:
                    print(f"{case} presentation report could not be saved: {error}", file=sys.stderr)
        if startup is not None and (startup.reason is not None or runner.poll() is None):
            try:
                stop_capture_group(runner)
            except (OSError, subprocess.TimeoutExpired) as error:
                startup.note(f"Native test group cleanup failed: {error}")
                failures.append("Native test group cleanup failed; see startup.log")
            else:
                startup.note("Native capture group cleanup completed", with_tail=True)
        elif runner.poll() is None:
            runner.terminate()
            runner.wait(timeout=30)
        if args.platform == "ios":
            for case in selected:
                ios_recorder_status(folders[case], case).unlink(missing_ok=True)

    if codecs:
        if not passing_motion_junit(junit, selected):
            failures.append("Expected both iOS Sheet codec fixtures to pass native assertions")
        log = native_log.read_text(errors="replace")
        for fixture in selected:
            try:
                write_ios_press_bounds(folders[fixture], fixture, log)
            except (OSError, ValueError) as error:
                failures.append(f"{fixture}: {error}")

    report = [f"# Native motion · {args.platform}", "", f"Device: {args.device}",
              f"Source: `{revision(ROOT)}`", "", "| Case | Video | Frames | Input phases | Distinct changes | Measurements |",
              "| --- | --- | --- | --- | --- | --- |"]
    motion_counts = {}
    for component, raw, start in recorded:
        fixture_path = folders[component].relative_to(output).as_posix()
        try:
            total, changes_by_case = frames(raw, start, args.platform, require_original_pts=bool(codecs))
            if codecs:
                observed_codec = subprocess.check_output([
                    "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name",
                    "-of", "default=noprint_wrappers=1:nokey=1", str(raw),
                ], text=True, timeout=15).strip()
                if observed_codec != codecs[component]:
                    raise RuntimeError(f"Expected {codecs[component]}, recorded {observed_codec}")
        except UnusableRecording as error:
            unusable.append(f"{component}: {error}")
            continue
        except (RuntimeError, OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
            failures.append(f"{component} frame analysis: {error}")
            continue
        for case, changes in sorted(changes_by_case.items()):
            motion_counts[case] = changes
            measurements = "—"
            if case.startswith("switch-"):
                measurements = f"[Switch travel]({case}/switch-motion.csv)"
            elif case in ("sheet", "sheet-close"):
                measurements = f"[Sheet timing]({fixture_path}/sheet-timing.csv)"
            elif case == "carousel-last-edge":
                measurements = "[Last edge before](carousel-last-edge/before.png) · [After](carousel-last-edge/settled.png)"
            elif case == "carousel-nested":
                region = next((output / case).glob("region_*.png"))
                measurements = (f"[Track bounds]({case}/{region.name}) · [Inner swipe]({case}/inner-settled.png)"
                                f" · [Outer swipe]({case}/settled.png) · [Outer motion]({case}/nested-outer-motion.csv)")
                if args.platform == "ios":
                    measurements += f" · [Release timing]({case}/nested-ios-release.csv)"
            label = component if codecs else case
            report.append(f"| {label} | [Video]({fixture_path}/{raw.name}) | "
                          f"[{total} timestamped frames]({fixture_path}/frame-times.csv) | "
                          f"[Host phase timestamps]({fixture_path}/gesture-events.csv) | {changes} | {measurements} |")
            if case not in ("switch-reduced", "carousel-last-edge") and changes < 2:
                failures.append(f"{label} has fewer than two distinct intermediate changes")
    report += ["", "Review the recording from the before checkpoint through release and settlement.",
               "Frame CSV times are video presentation timestamps. Phase CSV times are host observations.",
               "Android exposes the continuous input in the recording. iOS also records a held screenshot.",
               "Sheet opening and closing use independent videos and ordered endpoint references. "
               "The closing recorder starts with the panel fully open."]
    if codecs:
        report += ["", "## iOS Sheet closing codec diagnostic", "",
                   "Both recordings use the same native build and unchanged input and motion checks.",
                   "The first eligible original frame with a displaced and fading panel supplies the closing checkpoint.",
                   "Press request and completion are host bounds. They do not share the video clock.",
                   "[Native test log](native-test.log) · [Native results](native-test.xml)"]
        if startup is not None:
            report.append("[Startup and timeout log](startup.log)")
        for fixture, folder in folders.items():
            for file, label in (("recorder.log", "recorder log"), ("gesture.mov", "original video"),
                                ("frame-times.csv", "frame times"), ("press-bounds.csv", "press bounds"),
                                ("sheet-timing.csv", "selected checkpoints"), ("sheet-closing-poses.csv", "panel poses")):
                path = folder / file
                if path.is_file():
                    report.append(f"- [{fixture} {label}]({path.relative_to(output).as_posix()})")
    if trace_reports:
        report.extend(["", "## iOS Sheet presentation sidecars", ""])
        for case in sorted(trace_reports):
            path = (folders[case] / trace_report).relative_to(output).as_posix()
            report.append(f"- [{case} diagnostic archive]({path})")
    selected_batch = set(selected)
    if (args.platform == "android" and sys.platform == "linux"
            and selected_batch in (ANDROID_SHEET_BATCH, ANDROID_SHEET_BATCH_WITH_NESTED)
            and set(motion_counts) == selected_batch and motion_counts["sheet"] == 1
            and failures == [SHEET_FRAME_FAILURE] and not unusable and transport_exit is None
            and passing_motion_junit(junit, selected)):
        gap = sheet_opening_gap(output / "sheet")
        if gap is not None:
            (output / "report.md").write_text("\n".join([*report, "", "## Failures", "", f"- {SHEET_FRAME_FAILURE}"]) + "\n")
            report += ["", "## Android Sheet follow-up", "",
                       f"One opening pose was bracketed by endpoint frames with an adjacent original PTS gap of {gap * 1000:.3f} ms."]
            print(f"Recording Android Sheet once more after a {gap * 1000:.3f} ms gap beside its only opening pose.",
                  file=sys.stderr)
            evidence = None
            try:
                evidence = Path(mkdtemp(prefix="sheet-follow-up-", dir=output))
                recapture_sheet(output, args.device, evidence, set(selected) - {"sheet"})
            except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
                failures.append(f"Sheet follow-up failed: {error}")
            else:
                failures.clear()
                report = [line for line in report if not line.startswith("| sheet |")]
                report.append("The second capture passed the original native motion checks and supplies the Sheet comparison frames.")
            if evidence is not None:
                for path, label in (("first-attempt/report.md", "First capture report"),
                                    ("repeat/android/report.md", "Sheet follow-up report")):
                    if (evidence / path).is_file():
                        link = (evidence / path).relative_to(output).as_posix()
                        report.append(f"- [{label}]({link})")
    if failures:
        report += ["", "## Failures", "", *[f"- {failure}" for failure in failures]]
        print("\n".join(failures), file=sys.stderr)
    if unusable:
        report += ["", "## Capture infrastructure failures", "", *[f"- {failure}" for failure in unusable]]
        print("\n".join(unusable), file=sys.stderr)
    (output / "report.md").write_text("\n".join(report) + "\n")
    if failures or (codecs and unusable):
        return 1
    if transport_exit is not None:
        return transport_exit
    return RETRYABLE_CAPTURE_EXIT if unusable else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--capture"]:
        platform, device, root, selected, *options = json.loads(sys.argv[2])
        ios_sheet_codecs = options == [True]
        captures = []
        routes = {case.name: case for case in cases()}
        for key in selected:
            component, state = CASES["sheet-close" if ios_sheet_codecs else key]
            route = routes[component]
            folder = ios_codec_folder(Path(root), key) if ios_sheet_codecs else Path(root) / key
            captures.append((Case(key, route.path, route.label, route.ready, state, True), "phone", "light",
                             folder / "settled.png"))
        capture_native(platform, captures, device, motion=True,
                       junit=Path(root) / "native-test.xml" if platform == "android" or ios_sheet_codecs else None)
    else:
        raise SystemExit(main())
