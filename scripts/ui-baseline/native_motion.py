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
from typing import NamedTuple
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
STANDALONE_SHEET_CASES = {
    "sheet": ("sheet", "sheet-standalone-mobile-motion"),
    "sheet-close": ("sheet", "sheet-standalone-close-mobile-motion"),
}
PHASES = ("last-edge-setup", "before", "held", "on", "opening", "closing", "released", "inner-settled", "settled")
ANDROID_SHEET_BATCH = {"drawer", "carousel", "carousel-last-edge", "sheet", "switch-normal", "switch-reduced"}
ANDROID_SHEET_BATCH_WITH_NESTED = ANDROID_SHEET_BATCH | {"carousel-nested"}
SHEET_FRAME_FAILURE = "sheet has fewer than two distinct intermediate changes"
SHEET_RETRY_PTS_GAP = 0.100  # Six nominal 60 Hz refresh intervals.
SCREEN_MATCH_LIMIT = 12
IOS_FIRST_READY_TIMEOUT = 48 * 60
IOS_READY_HEARTBEAT = 5 * 60
RETRYABLE_CAPTURE_EXIT = 75
ANDROID_OFFLINE_EXIT = 76
ANDROID_CHECK_DEVICE_EXIT = 77
RECORDING_STOPPED = "Simulator recording ended before the gesture settled"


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


def connected_android_sheet_edge(frame, search_start, rest_edge, shade):
    gray = frame.convert("L")
    width, height = gray.size
    span = max(2, width // 100)
    edges = []
    for percent in (24, 32, 53, 65):
        y = height * percent // 100
        row = gray.crop((0, y, width, y + 1)).tobytes()
        edge = next((x for x in range(search_start, width // 2)
                     if min(row[x:x + span]) >= shade + 2), None)
        # Look behind the edge as well. A bright strip alone is weak evidence
        # when compression leaves the same brightness in the backdrop.
        if (edge is None or edge <= rest_edge or edge < 2 * span
                or max(row[edge - 2 * span:edge - span]) >= shade + 2):
            return False
        # Continue into the panel interior. Text and compression may interrupt
        # the fill briefly, but a detached bright stripe cannot anchor it.
        panel = bytes(value >= shade + 2 for value in row[edge:width * 15 // 16])
        if panel.count(1) * 4 < len(panel) * 3 or bytes(2 * span) in panel:
            return False
        edges.append(edge)
    return max(edges) - min(edges) <= span


def android_sheet_opening_panel(names, begin, end, candidates, onset, stable, *, require_connected=False):
    # The right-hand phone Sheet starts near a quarter of the viewport.
    with Image.open(names[begin]) as closed, Image.open(names[end]) as opened:
        search_start = opened.width // 5
        light, _, closed_edge = sheet_pose(closed, search_start)
        dark, solid_panel, rest_edge = sheet_pose(opened, search_start)
    if closed_edge is not None or rest_edge is None or dark >= light:
        return None
    active = [index for _, index in sorted(candidates) if onset <= index < stable]
    # Prefer distinct edges. A fading panel can be only four luminance levels brighter than its backdrop.
    for contrast in (5, 4):
        for index in active:
            with Image.open(names[index]) as frame:
                shade, panel, edge = sheet_pose(frame, search_start, edge_contrast=contrast)
                if (edge is not None and rest_edge < edge < frame.width // 2
                        and dark < shade < light and shade < panel < solid_panel
                        and (not require_connected or connected_android_sheet_edge(frame, search_start, rest_edge, shade))):
                    return index
    # The weakest panel edges must agree across all four rows. Restrict this
    # fallback to the central backdrop transition, measured from this capture.
    faint = []
    for index in active:
        with Image.open(names[index]) as frame:
            shade, panel, _ = sheet_pose(frame, search_start)
            progress = (light - shade) / (light - dark)
            if (0.25 <= progress <= 0.75 and shade + 2 <= panel < solid_panel
                    and connected_android_sheet_edge(frame, search_start, rest_edge, shade)):
                faint.append((abs(progress - 0.5), index))
    # The existing candidate order breaks ties between equally dim backdrops.
    return min(faint, key=lambda result: result[0])[1] if faint else None


def sheet_checkpoints(folder, decoded, phase):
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
        raise RuntimeError(f"Sheet {phase} is missing an intermediate frame")
    _, middle = min(candidates)
    onset = next(i for i in range(begin + 1, middle + 1) if distance(start, decoded[i]) >= total * 0.10)
    stable = next(i for i in range(middle + 1, end + 1) if distance(finish, decoded[i]) <= total * 0.05)
    return begin, end, candidates, middle, onset, stable


def sheet_transition(folder, names, decoded, samples, phase, prefer_panel=False):
    begin, end, candidates, middle, onset, stable = sheet_checkpoints(folder, decoded, phase)
    changes = distinct_changes(decoded[onset - 1:stable + 1])
    # A retry-eligible lone pose keeps its original selection and timing.
    if prefer_panel and changes >= 2 and len(candidates) > 1:
        panel = android_sheet_opening_panel(names, begin, end, candidates, onset, stable)
        if panel is not None:
            middle = panel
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


def ios_recorder_status(folder):
    return ROOT / ".nsh" / f"ui-motion-recorder-{folder.name}-light-motion.txt"


def wait_for_recording_end(recorder, capture, recording_end, timeout):
    deadline = time.monotonic() + timeout
    while not recording_end.is_file() and capture.poll() is None and time.monotonic() < deadline:
        if recorder.poll() is not None:
            raise RuntimeError(RECORDING_STOPPED)
        time.sleep(0.05)


def record_ios(device, folder, capture, raw, recording_end):
    status = ios_recorder_status(folder)
    log_path = folder / "recorder.log"
    started = False
    try:
        with log_path.open("w") as log:
            recorder = subprocess.Popen(["xcrun", "simctl", "io", device, "recordVideo", "--codec=h264", str(raw)],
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


def record(platform, device, folder, capture, *, timeline=None):
    raw = folder / ("gesture.mov" if platform == "ios" else "gesture.mp4")
    raw.unlink(missing_ok=True)
    remote = f"/sdcard/nsh-baseline-{capture.pid}-{folder.name}.mp4"
    adb = ["adb", "-s", device]
    folder.mkdir(parents=True, exist_ok=True)
    recording_end = folder / "settled.png"
    if platform == "ios":
        start = time.time()
        record_ios(device, folder, capture, raw, recording_end)
    else:
        display = subprocess.check_output([*adb, "exec-out", "screencap", "-p"], timeout=5)
        (folder / "display.png").write_bytes(display)
        require_visible(comparable(folder / "ready.png"), [comparable(BytesIO(display))], "ready")
        if timeline is not None:
            timeline.start()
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


def record_android_drawer_cancel(_platform, device, folder, capture, *, on_started, recover_obscured,
                                 adb_log, drawer_archive):
    from android_drawer_recorder import record_drawer

    raw = folder / "gesture.mp4"
    raw.unlink(missing_ok=True)
    remote = f"/sdcard/nsh-baseline-{capture.pid}-{folder.name}.mp4"
    adb = ["adb", "-s", device]
    with adb_log.open("ab") as errors:
        display = subprocess.check_output([*adb, "exec-out", "screencap", "-p"], timeout=5, stderr=errors)
        (folder / "display.png").write_bytes(display)
        reference = comparable(folder / "ready.png")
        try:
            require_visible(reference, [comparable(BytesIO(display))], "ready")
        except UnusableRecording:
            (folder / "obscured-display.png").write_bytes(display)
            if not recover_obscured(folder):
                raise
            display = subprocess.check_output([*adb, "exec-out", "screencap", "-p"], timeout=5, stderr=errors)
            (folder / "display.png").write_bytes(display)
            require_visible(reference, [comparable(BytesIO(display))], "ready")
        start = time.time()
        record_drawer(adb, raw, remote, capture, on_started, wait_for_recording_end, errors, drawer_archive)
    return raw, start


def original_video_samples(raw, *, timeout=None, include_pts=False):
    fields = "best_effort_timestamp_time,pts_time" if include_pts else "best_effort_timestamp_time"
    timestamps = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", f"frame={fields}", "-of", "json", str(raw),
    ], timeout=timeout)
    return json.loads(timestamps)["frames"]


def frames(raw, start, platform=None):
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
    samples = original_video_samples(raw)
    names = sorted(target.glob("*.png"))
    if len(names) != len(samples) or len(names) < 2:
        raise RuntimeError(f"Invalid video timeline for {folder.name}")
    with (folder / "frame-times.csv").open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(("frame", "presentation_seconds"))
        writer.writerows((name.name, stamp["best_effort_timestamp_time"]) for name, stamp in zip(names, samples))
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
        return len(names), {folder.name: sheet_transition(folder, names, decoded, samples, phase, prefer_panel)}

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


def sheet_original_pts(folder, names):
    samples = original_video_samples(folder / "gesture.mp4", timeout=15, include_pts=True)
    raw_pts = [sample["pts_time"] for sample in samples]
    if any(point != sample["best_effort_timestamp_time"] for point, sample in zip(raw_pts, samples)):
        raise ValueError("Sheet frame timestamps differ from the original PTS")
    pts = [float(point) for point in raw_pts]
    if (len(names) != len(pts) or not all(map(isfinite, pts))
            or any(before >= after for before, after in zip(pts, pts[1:]))):
        raise ValueError("Invalid original Sheet frame timeline")
    return raw_pts, pts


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
        raw_pts, pts = sheet_original_pts(folder, names)
        indices = {(name.name, point): i for i, (name, point) in enumerate(zip(names, raw_pts))}
        closed, middle, stable = (indices[markers[phase]] for phase in ("closed", "opening", "stable"))
        if not (closed < middle and stable == middle + 1):
            return None
        if (folder / "opening.png").read_bytes() != names[middle].read_bytes():
            return None
        require_visible(comparable(folder / "before.png"), [comparable(names[middle - 1])], "before opening")
        require_visible(comparable(folder / "settled.png"), [comparable(names[stable])], "after opening")
        gap = max(pts[middle] - pts[middle - 1], pts[stable] - pts[middle])
        return gap if gap >= SHEET_RETRY_PTS_GAP else None
    except (OSError, RuntimeError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        return None


class RecordedAndroidSheetOpening(NamedTuple):
    connected: int | None
    selected_is_connected: bool
    gap: float


def recorded_android_sheet_opening(folder):
    """Recheck the physical checkpoint and cadence using the existing capture."""
    try:
        names = sorted((folder / "frames").glob("*.png"))
        _, pts = sheet_original_pts(folder, names)
        decoded = [comparable(name) for name in names]
        begin, end, candidates, middle, onset, stable = sheet_checkpoints(folder, decoded, "opening")
        expected = middle
        if distinct_changes(decoded[onset - 1:stable + 1]) >= 2 and len(candidates) > 1:
            panel = android_sheet_opening_panel(names, begin, end, candidates, onset, stable)
            if panel is not None:
                expected = panel
        if (folder / "opening.png").read_bytes() != names[expected].read_bytes():
            return None
        connected = android_sheet_opening_panel(names, begin, end, candidates, onset, stable, require_connected=True)
        selected_is_connected = connected == expected
        if connected is not None and not selected_is_connected:
            chosen = [(score, index) for score, index in candidates if index == expected]
            selected_is_connected = android_sheet_opening_panel(
                names, begin, end, chosen, onset, stable, require_connected=True,
            ) is not None
        # ffprobe reports original PTS to six decimal places.
        gap = max(round(pts[index + 1] - pts[index], 6) for index in range(onset, stable))
        return RecordedAndroidSheetOpening(connected, selected_is_connected, gap)
    except (OSError, RuntimeError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        return None


def sheet_follow_up(folder, changes, failures):
    if changes == 1 and failures == [SHEET_FRAME_FAILURE]:
        gap = sheet_opening_gap(folder)
        if gap is not None:
            return (False, "One opening pose was bracketed by endpoint frames with an adjacent original "
                    f"PTS gap of {gap * 1000:.3f} ms.")
    elif changes < 2 or failures:
        return None
    opening = recorded_android_sheet_opening(folder)
    if opening is not None and opening.connected is None and opening.gap >= SHEET_RETRY_PTS_GAP:
        return (True, "No opening frame showed a verified moving panel, and adjacent original frames in "
                f"the opening interval were {opening.gap * 1000:.3f} ms apart.")
    return None


def recapture_sheet(output, device, evidence, sibling_cases, *, require_panel=False):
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
    if require_panel:
        retry_opening = recorded_android_sheet_opening(retry / "sheet")
        if retry_opening is None or not retry_opening.selected_is_connected:
            raise RuntimeError("Sheet follow-up did not record a verified moving panel in its opening checkpoint")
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


def stop_ios_runner(runner):
    # This session contains only the NSH test runner and its owned children.
    for action in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(runner.pid, action)
        except ProcessLookupError:
            return
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            runner.poll()  # Reap the leader even if a child is still stopping.
            try:
                os.killpg(runner.pid, 0)
            except ProcessLookupError:
                return
            time.sleep(0.1)
    raise RuntimeError("iOS native motion runner did not stop after its cleanup deadline")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", required=True, choices=("android", "ios"))
    parser.add_argument("--device", required=True)
    available = tuple(dict.fromkeys(component for component, _ in CASES.values()))
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--case", type=lambda value: component_list(value, (*available, *CASES)))
    scope.add_argument("--android-drawer-cancel", action="store_true",
                       help="capture the unpublished managed Android Drawer cancellation diagnostic")
    scope.add_argument("--android-drawer-cancel-standalone", action="store_true",
                       help="capture the same physical Drawer trials with only the demo mounted")
    parser.add_argument("--android-sheet-close-timeline", action="store_true",
                        help="retain original Android Sheet close clock and FrameTimeline receipts")
    parser.add_argument("--standalone-sheet", action="store_true",
                        help="capture only the independent Sheet fixture for --case sheet and/or sheet-close")
    parser.add_argument("--output", type=Path, default=ROOT / "target/ui-motion")
    args = parser.parse_args()
    if args.android_sheet_close_timeline and (
        args.platform != "android" or args.case != ["sheet-close"] or args.device != "emulator-5554"
    ):
        parser.error("--android-sheet-close-timeline requires the managed Android sheet-close case")
    if args.standalone_sheet and (not args.case or set(args.case) - STANDALONE_SHEET_CASES.keys()):
        parser.error("--standalone-sheet requires --case sheet, sheet-close, or sheet,sheet-close")
    output_root = args.output.resolve()
    if args.standalone_sheet:
        output_root /= "standalone-sheet"
    output = output_root / args.platform
    if args.android_drawer_cancel or args.android_drawer_cancel_standalone:
        if args.platform != "android" or args.device != "emulator-5554":
            flag = "--android-drawer-cancel-standalone" if args.android_drawer_cancel_standalone else "--android-drawer-cancel"
            parser.error(f"{flag} requires the managed Android emulator-5554")
        from android_cancel import capture_probe

        return capture_probe(args.device, output / "drawer-cancel-probe", record_android_drawer_cancel,
                             revision(ROOT), "drawer", standalone=args.android_drawer_cancel_standalone)
    output.mkdir(parents=True, exist_ok=True)
    junit = output / "native-test.xml"
    junit.unlink(missing_ok=True)

    selected = selected_cases(CASES, args.case)
    for case in selected:
        folder = output / case
        folder.mkdir(exist_ok=True)
        if args.platform == "ios":
            ios_recorder_status(folder).unlink(missing_ok=True)
        for marker in folder.glob("region_*.png"):
            marker.unlink()
        for phase in (*PHASES, "ready", "toggling-on", "toggling-off"):
            (folder / f"{phase}.png").unlink(missing_ok=True)
        if case == "carousel-nested":
            (folder / "nested-outer-motion.csv").unlink(missing_ok=True)
            (folder / "nested-ios-release.csv").unlink(missing_ok=True)

    timeline = None
    if args.android_sheet_close_timeline:
        from android_sheet_close_timeline import FrameTimelineCapture, frame_timeline_support

        timeline = FrameTimelineCapture(args.device, output / "sheet-close", frame_timeline_support(args.device))

    # Capture each case independently within the same Native Shell test run.
    ios = args.platform == "ios"
    worker = "--capture-sheet-standalone" if args.standalone_sheet else "--capture"
    runner = subprocess.Popen([
        sys.executable, str(Path(__file__).resolve()), worker,
        json.dumps([args.platform, args.device, str(output), selected]),
    ], cwd=ROOT, **({"start_new_session": True} if ios else {}))
    started = time.monotonic() if ios else None
    first_ready_deadline = started + IOS_FIRST_READY_TIMEOUT if started is not None else None
    next_heartbeat = started + IOS_READY_HEARTBEAT if started is not None else None
    first_ready_timed_out = False
    recorded = []
    failures = []
    unusable = []
    transport_exit = None
    try:
        pending = set(selected)
        while pending:
            ready = sorted(component for component in pending if (output / component / "ready.png").is_file())
            if not ready:
                if runner.poll() is not None:
                    failures.extend(f"{component} never reached its input checkpoint" for component in sorted(pending))
                    break
                if first_ready_deadline is not None:
                    now = time.monotonic()
                    if now >= first_ready_deadline:
                        failures.append("iOS native runner did not reach its first ready checkpoint within "
                                        f"{IOS_FIRST_READY_TIMEOUT // 60} minutes: {', '.join(sorted(pending))}")
                        first_ready_timed_out = True
                        break
                    if now >= next_heartbeat:
                        print(f"Waiting for the first iOS motion checkpoint ({int(now - started) // 60} minutes)",
                              flush=True)
                        next_heartbeat = now + IOS_READY_HEARTBEAT
                time.sleep(0.05)
                continue
            first_ready_deadline = None
            for component in ready:
                pending.remove(component)
                try:
                    raw, start = record(args.platform, args.device, output / component, runner, timeline=timeline)
                    recorded.append((component, raw, start))
                except UnusableRecording as error:
                    unusable.append(f"{component}: {error}")
                except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as error:
                    failures.append(f"{component} recording: {error}")
        if not first_ready_timed_out:
            try:
                status = runner.wait(timeout=30)
            except subprocess.TimeoutExpired:
                if not ios:
                    raise
                failures.append("iOS native runner did not exit within 30 seconds after capture")
            else:
                if status:
                    if args.platform == "android":
                        transport_exit = android_transport_exit(junit, selected, failures, args.device)
                    if transport_exit is not None:
                        reason = ("ADB lost the device during a native test command"
                                  if transport_exit == ANDROID_OFFLINE_EXIT
                                  else "Native tests stopped without confirming an ADB transport failure")
                        unusable.extend([reason, *failures])
                        failures.clear()
                    else:
                        failures.append("Native gesture assertions failed")
    finally:
        if ios:
            try:
                stop_ios_runner(runner)
            except (RuntimeError, OSError) as error:
                failures.append(f"iOS native runner cleanup failed: {error}")
            for case in selected:
                ios_recorder_status(output / case).unlink(missing_ok=True)
        elif runner.poll() is None:
            runner.terminate()
            runner.wait(timeout=30)
        if timeline is not None:
            timeline.finish(recorded[0][1] if recorded else None)
            failures.extend(f"Android Sheet close diagnostics: {error}" for error in timeline.issues)

    report = [f"# Native motion · {args.platform}", "", f"Device: {args.device}",
              f"Source: `{revision(ROOT)}`"]
    if args.standalone_sheet:
        report.append("Fixture: [Standalone Sheet capture plan](capture-plan.json)")
    report.extend(["", "| Case | Video | Frames | Input phases | Distinct changes | Measurements |",
                   "| --- | --- | --- | --- | --- | --- |"])
    motion_counts = {}
    for component, raw, start in recorded:
        try:
            total, changes_by_case = frames(raw, start, args.platform)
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
                measurements = f"[Sheet timing]({case}/sheet-timing.csv)"
            elif case == "carousel-last-edge":
                measurements = "[Last edge before](carousel-last-edge/before.png) · [After](carousel-last-edge/settled.png)"
            elif case == "carousel-nested":
                region = next((output / case).glob("region_*.png"))
                measurements = (f"[Track bounds]({case}/{region.name}) · [Inner swipe]({case}/inner-settled.png)"
                                f" · [Outer swipe]({case}/settled.png) · [Outer motion]({case}/nested-outer-motion.csv)")
                if args.platform == "ios":
                    measurements += f" · [Release timing]({case}/nested-ios-release.csv)"
            report.append(f"| {case} | [Video]({component}/{raw.name}) | "
                          f"[{total} timestamped frames]({component}/frame-times.csv) | "
                          f"[Host phase timestamps]({component}/gesture-events.csv) | {changes} | {measurements} |")
            if case not in ("switch-reduced", "carousel-last-edge") and changes < 2:
                failures.append(f"{case} has fewer than two distinct intermediate changes")
    report += ["", "Review the recording from the before checkpoint through release and settlement.",
               "Frame CSV times are video presentation timestamps. Phase CSV times are host observations.",
               "Android exposes the continuous input in the recording. iOS also records a held screenshot.",
               "Sheet opening and closing use independent videos and ordered endpoint references. "
               "The closing recorder starts with the panel fully open."]
    selected_batch = set(selected)
    if (args.platform == "android" and sys.platform == "linux"
            and selected_batch in (ANDROID_SHEET_BATCH, ANDROID_SHEET_BATCH_WITH_NESTED)
            and set(motion_counts) == selected_batch and not unusable and transport_exit is None
            and passing_motion_junit(junit, selected)):
        follow_up = sheet_follow_up(output / "sheet", motion_counts["sheet"], failures)
        if follow_up is not None:
            require_panel, reason = follow_up
            report += ["", "## Android Sheet follow-up", "", reason]
            first_report = [*report, "", "## Failures", "", f"- {SHEET_FRAME_FAILURE}"] if failures else report
            (output / "report.md").write_text("\n".join(first_report) + "\n")
            print(f"Recording Android Sheet once more. {reason}", file=sys.stderr)
            evidence = None
            try:
                evidence = Path(mkdtemp(prefix="sheet-follow-up-", dir=output))
                recapture_sheet(output, args.device, evidence, selected_batch - {"sheet"}, require_panel=require_panel)
            except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
                failures.append(f"Sheet follow-up failed: {error}")
            else:
                failures.clear()
                report = [line for line in report if not line.startswith("| sheet |")]
                report.append("The second capture passed the original native motion checks and supplies the Sheet comparison frames.")
                if require_panel:
                    report.append("Its original opening frame shows a verified moving panel.")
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
    if failures:
        return 1
    if transport_exit is not None:
        return transport_exit
    return RETRYABLE_CAPTURE_EXIT if unusable else 0


def capture_worker(command, platform, device, root, selected):
    specs = CASES
    isolated = command == "--capture-sheet-standalone"
    root = Path(root)
    if isolated:
        if (platform not in ("android", "ios") or not selected or len(selected) != len(set(selected))
                or set(selected) - STANDALONE_SHEET_CASES.keys() or root.name != platform
                or root.parent.name != "standalone-sheet"):
            raise SystemExit("Expected an isolated Android or iOS Sheet motion capture plan")
        specs = STANDALONE_SHEET_CASES
        plan = {"source": revision(ROOT), "fixture": "sheet-motion", "platform": platform, "device": device,
                "theme": "light", "cases": {key: specs[key][1] for key in selected}}
        (root / "capture-plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    elif command != "--capture":
        from android_cancel import TRIALS

        if platform != "android" or device != "emulator-5554" or selected != list(TRIALS["drawer"]):
            raise SystemExit("Expected the managed Android Drawer cancellation trials")
        specs = dict.fromkeys(selected, ("drawer", command.removeprefix("--capture-")))
    captures = []
    routes = {case.name: case for case in cases()}
    for key in selected:
        component, state = specs[key]
        route = routes[component]
        captures.append((Case(key, route.path, route.label, route.ready, state, True), "phone", "light",
                         root / key / "settled.png"))
    capture_native(platform, captures, device, motion=True,
                   junit=root / "native-test.xml" if platform == "android" or isolated else None)


if __name__ == "__main__":
    capture_command = sys.argv[1] if len(sys.argv) > 1 else ""
    if capture_command in ("--capture", "--capture-drawer-cancel", "--capture-drawer-cancel-standalone",
                           "--capture-sheet-standalone"):
        capture_worker(capture_command, *json.loads(sys.argv[2]))
    else:
        raise SystemExit(main())
