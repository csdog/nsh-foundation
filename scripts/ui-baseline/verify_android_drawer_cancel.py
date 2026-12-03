"""Verify a completed Android Drawer cancellation diagnostic ZIP offline."""

import argparse
from contextlib import ExitStack, closing, nullcontext
from dataclasses import asdict
from fractions import Fraction
from hashlib import sha256
from io import BytesIO
import json
from math import isfinite
from pathlib import Path
from queue import Empty, Full, Queue
import re
import subprocess
from tempfile import TemporaryDirectory
from threading import Event, Thread
import time
from xml.etree import ElementTree
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile
from zlib import error as DeflateError

from PIL import Image, ImageChops

from android_drawer_input_trace import (current_dispatcher_state, display0_window_identities, injector_events, need,
                                       verify_input, window_snapshot)
from screenrecord_clock import NANOSECONDS, read_frame_clock, winscope_clock

TRIALS = {"drawer-cancel": "cancel", "drawer-cancel-up": "up", "drawer-cancel-no-move": "no-move"}
FILES = ("trial.json", "before.png", "ready.png", "display.png", "held-display.png", "held-display.json",
         "settled.png", "windows-before.log", "windows-after.log", "instrumentation.log", "input.pftrace",
         "gesture.mp4", "video-pts.json")
INVALID = (OSError, ValueError, KeyError, TypeError, IndexError, SyntaxError, subprocess.SubprocessError)
MIB = 1024 * 1024
MAX_ARCHIVE_BYTES = 16 * MIB
MAX_UNCOMPRESSED_BYTES = 32 * MIB
MAX_MEMBERS = 128
MEMBER_LIMITS = {".mp4": 12 * MIB, ".png": 4 * MIB, ".pftrace": 4 * MIB}
MAX_FRAMES = 900
DECODE_SECONDS = 30
GEOMETRY = ("touch_origin_points", "drawer_bounds_points", "display_pixels", "scale", "touch_pixels",
            "delta_x_pixels", "delta_y_pixels", "handle_display_mapping")
PLATEAU_FILES = ("plateau-display.png", "plateau-display.json")
STANDALONE_FIXTURE = "Fixture `variant_drawer_swipe_handle` · standalone app window"
SETTLED_WINDOW_FILES = ("windows-settled.log", "windows-settled.json", "recorder-process.json")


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


def video_frames(path, count, extent, seconds=DECODE_SECONDS):
    width, height = extent
    size = width * height * 3
    need(0 < count <= MAX_FRAMES, "Original MP4 exceeds the supported frame count")
    decoder = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(path), "-vf", "settb=1/60,setpts=N",
                                "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
    deadline = time.monotonic() + seconds
    frames = Queue(maxsize=1)
    stop = Event()

    def read():
        try:
            for index in range(count + 1):
                if stop.is_set():
                    return
                length = size if index < count else 1
                data = decoder.stdout.read(length)
                while not stop.is_set():
                    try:
                        frames.put(data, timeout=0.1)
                        break
                    except Full:
                        continue
                if len(data) != length:
                    return
        except OSError:
            return  # The parent deadline reports a failed or interrupted pipe.

    def next_frame():
        remaining = deadline - time.monotonic()
        need(remaining > 0, f"Original MP4 decoder exceeded {seconds:g}s")
        try:
            return frames.get(timeout=remaining)
        except Empty as error:
            raise ValueError(f"Original MP4 decoder exceeded {seconds:g}s") from error

    worker = Thread(target=read, daemon=True)
    worker.start()
    try:
        for _ in range(count):
            raw = next_frame()
            need(len(raw) == size, "MP4 does not decode one raw frame for every original PTS")
            yield Image.frombytes("RGB", extent, raw)
        need(not next_frame() and decoder.wait(timeout=max(0, deadline - time.monotonic())) == 0,
             "Unexpected extra MP4 outputs or decoder failure")
    except subprocess.TimeoutExpired as error:
        raise ValueError(f"Original MP4 decoder exceeded {seconds:g}s") from error
    finally:
        stop.set()
        try:
            if decoder.poll() is None:
                decoder.kill()
            decoder.wait(timeout=3)
        finally:
            worker.join(timeout=2)
            need(not worker.is_alive(), "Original MP4 decoder pipe did not close")
            decoder.stdout.close()


def encoded_hold_advisory(path, frames, scale, plateau, events, offsets):
    """An original MP4 sample covers two independent PNGs in playback only."""
    if plateau.get("status") != "observed":
        return None
    primary = plateau["primary_capture_boot_ns"]
    supplemental = plateau["supplemental_capture_boot_ns"]
    last_move = events[-2]["finished_boot_ns"]
    terminal = tuple(events[-1]["dispatch_monotonic_ns"] + offset for offset in offsets)
    candidate = next(((frame, successor) for frame, successor in zip(frames, frames[1:])
                      if last_move < frame["boot_ns"] < primary[0] < primary[1] < supplemental[0]
                      < supplemental[1] < terminal[0] <= terminal[1] < successor["boot_ns"]
                      and frame["grip_y"] == plateau["grip_y"]
                      and frame["roi_mean_gray_delta"]["held-display"] <= 2), None)
    if candidate is None:
        return None
    frame, successor = candidate
    packets = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-read_intervals", f"%+#{MAX_FRAMES + 1}",
        "-show_entries", "packet=pts,duration", "-of", "json", str(path),
    ], timeout=15))["packets"]
    durations = {int(packet["pts"]): packet.get("duration") for packet in packets}
    need(len(packets) == len(durations) == len(frames) and durations.keys() == {item["pts"] for item in frames},
         "Advisory packet PTS do not match the original decoded frames")
    duration = int(durations[frame["pts"]])
    need(duration > 0 and frame["pts"] + duration == successor["pts"],
         "Advisory packet duration does not reach exactly the next original PTS")
    tick = scale * NANOSECONDS
    # The original clock check bounds each sample relative to the first. Use
    # twice that margin when comparing two samples' presentation bounds.
    guard = 2 * (tick + 1000)
    need(frame["boot_ns"] + guard < primary[0]
         and terminal[1] + guard < min(successor["boot_ns"], frame["boot_ns"] + duration * tick),
         "Advisory packet does not safely cover both shutters and the terminal boundary")
    return {
        "status": "witnessed", "scope": "encoded-mp4-playback-only",
        "sample": frame, "next_sample": successor, "packet_duration_pts": duration, "time_base": str(scale),
        "primary_capture_boot_ns": primary, "supplemental_capture_boot_ns": supplemental,
        "last_move_finished_boot_ns": last_move, "terminal_dispatch_boot_ns_bounds": terminal,
    }


def inspect_video(files, trial, mode, images, roi, first, held, aperture, events, offsets, *, trial_report=None):
    with TemporaryDirectory(prefix="nsh-drawer-verify-") as scratch:
        path = Path(scratch) / "gesture.mp4"
        path.write_bytes(files["gesture.mp4"])
        probe = json.loads(subprocess.check_output([
            "ffprobe", "-v", "error", "-select_streams", "v:0", "-read_intervals", f"%+#{MAX_FRAMES + 1}", "-show_entries",
            "stream=width,height,time_base:frame=pts,best_effort_timestamp_time", "-of", "json", str(path),
        ], timeout=15))
        stream, = probe["streams"]
        dims = tuple(trial["display_pixels"])
        need((stream["width"], stream["height"]) == dims, "Original MP4 dimensions disagree with the native fixture")
        pts = [int(row["pts"]) for row in probe["frames"]]
        stamp = [row["best_effort_timestamp_time"] for row in probe["frames"]]
        scale = Fraction(stream["time_base"])
        need(3 <= len(pts) <= MAX_FRAMES and scale > 0 and all(a < b for a, b in zip(pts, pts[1:]))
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
        with closing(video_frames(path, len(pts), dims)) as decoded:
            for index, frame in enumerate(decoded):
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
            if mode != "no-move" and trial_report is not None:
                try:
                    advisory = encoded_hold_advisory(path, summaries, scale, trial_report.get("hold_plateau", {}), events, offsets)
                except (*INVALID, OverflowError):
                    advisory = None
                if advisory is not None:
                    trial_report["encoded_hold_advisory"] = advisory
            inside = [frame for frame in matched if aperture[0] <= frame["boot_ns"] <= aperture[1]]
            need(mode == "no-move" or inside, "No matching original moving hold frame inside the proven capture aperture")
            report["held_frames_in_aperture"] = inside
        return report


def inspect_hold_plateau(files, trial, mode, session, events, offsets, primary, images, roi, held):
    need(mode in ("cancel", "up") and trial["hold_plateau"] == {"quiet_dwell_ms": 600, "capture_gap_ms": 120},
         "Unexpected moving Drawer plateau diagnostic plan")
    result = dict(re.findall(r"(?m)^INSTRUMENTATION_RESULT: (\w+)=([^\r\n]+)$", files["instrumentation.log"].decode()))
    need("plateauCaptureError" not in result and result.get("plateauFile") == f"{session}-{mode}-plateau.png",
         "Supplemental hold screenshot missing or has the wrong receipt")
    need(all(name in files for name in PLATEAU_FILES), "Missing original supplemental hold screenshot or bracket")
    raw, receipt = (files[name] for name in PLATEAU_FILES)
    second = json.loads(receipt)
    need(second["clock"] == "CLOCK_BOOTTIME" and second["image"] == PLATEAU_FILES[0]
         and second["capture_start_ns"] == int(result["plateauCaptureStartBootNs"])
         and second["capture_end_ns"] == int(result["plateauCaptureEndBootNs"]),
         "Supplemental hold bracket differs from the injector receipt")
    start, end = held_aperture(second, events, offsets)
    quiet_ns = primary[0] - events[-2]["finished_boot_ns"]
    gap_ns = start - primary[1]
    need(quiet_ns >= 600_000_000 and gap_ns >= 120_000_000,
         "Actual input and screenshot brackets do not meet the declared dwell and gap")
    second_image = png(raw, tuple(trial["display_pixels"]))
    band = grip_band(second_image, trial)
    full_displacement = trial["handle_display_mapping"]["display_mark_pixels"][1] + trial["delta_y_pixels"]
    need(held == full_displacement and len(band) == 1 and band[0][0] == held
         and ImageChops.difference(images["held-display"].crop(roi), second_image.crop(roi)).getbbox() is None,
         "The two original screenshots do not show the same fully displaced Drawer pose")
    return {"status": "observed", "grip_y": held, "quiet_after_last_move_ns": quiet_ns,
            "gap_ns": gap_ns, "primary_capture_boot_ns": primary, "supplemental_capture_boot_ns": [start, end]}


def verify_settled_window(files, late, source, session, case, mode, before, initial, terminal):
    snapshot = late["windows-settled.log"]
    recorder_raw = late["recorder-process.json"]
    recorder = json.loads(recorder_raw)
    receipt = json.loads(late["windows-settled.json"])
    pid = receipt["runner_pid"]
    need(type(pid) is int and pid > 1 and (receipt["source"], receipt["session"], receipt["case"]) == (source, session, case)
         and receipt["settled_png_sha256"] == sha256(files["settled.png"]).hexdigest()
         and receipt["snapshot_sha256"] == sha256(snapshot).hexdigest()
         and receipt["recorder_sha256"] == sha256(recorder_raw).hexdigest()
         and recorder["remote_path"] == f"/sdcard/nsh-baseline-{pid}-{case}.mp4"
         and type(recorder["recorder_exit_status"]) is int and recorder["recorder_exit_status"] == 0
         and recorder["failures"] == []
         and recorder["original_mp4_bytes"] == len(files["gesture.mp4"]),
         "Settled window does not belong to the original Drawer recording")
    start, end = receipt["host_capture_monotonic_ns"]
    deadline = recorder["host_archive_deadline_monotonic_s"]
    need(type(start) is int and type(end) is int and isfinite(deadline)
         and (0 < recorder["host_settled_observed_monotonic_ns"] < recorder["host_sigint_requested_monotonic_ns"]
              < start < end < deadline * NANOSECONDS),
         "Settled window was not captured within the owned host archive interval")
    text = snapshot.decode()
    lines = text.splitlines()

    def uptime(index, label):
        match = re.fullmatch(r"NSH_DRAWER_WINDOW_" + label + r" ([0-9]{1,10}\.[0-9]{2}) [0-9]+\.[0-9]{2}", lines[index])
        need(match is not None, "Missing settled window device uptime bracket")
        return int(match[1].replace(".", "")) * 10_000_000

    lower = uptime(0, "BEGIN")
    upper = uptime(-1, "END") + 10_000_000  # /proc/uptime truncates to centiseconds.
    need(terminal["acknowledged_boot_ns"] < lower < upper and upper - lower <= 3 * NANOSECONDS,
         "Settled window did not follow the original target terminal receipt")
    current = current_dispatcher_state(text)
    focused, _ = window_snapshot(current)
    if mode == "up":
        remaining = display0_window_identities(current)
        original_activity = [item for item in initial if item != before
                             and (item.pid, item.uid) == (before.pid, before.uid)]
        need(original_activity == [focused] and (focused.name, focused.window_id) in remaining
             and not any(name == before.name or window_id == before.window_id for name, window_id in remaining),
             "UP did not retire the original Drawer window and focus the same NSH activity")
    else:
        need(focused == before, "CANCEL did not keep the same focused Drawer window after settlement")
    return {"window": asdict(focused), "host_monotonic_ns": [start, end], "device_boottime_bounds_ns": [lower, upper]}


def verify_trial(files, trial, mode, session, report, *, plateau=None, late=None, source=None, case=None):
    before, initial = window_snapshot(current_dispatcher_state(files["windows-before.log"].decode()))
    after_dump = current_dispatcher_state(files["windows-after.log"].decode())
    after, remaining = window_snapshot(after_dump, require_focus=mode != "up")
    if mode == "up":
        if late is None:
            need(before not in remaining and any((item.pid, item.uid) == (before.pid, before.uid) for item in remaining),
                 "UP did not retire the original Drawer window while keeping its NSH activity")
    else:
        need(before == after, "CANCEL did not keep the same focused Drawer window")
    screenshot = json.loads(files["held-display.json"])
    injections = injector_events(files["instrumentation.log"].decode(), mode, trial["touch_pixels"],
                                  trial["delta_y_pixels"], screenshot, session)
    events, offsets = verify_input(files["input.pftrace"], before, injections)
    aperture = held_aperture(screenshot, events, offsets)
    if late is not None:
        report["settled_window"] = verify_settled_window(files, late, source, session, case, mode, before, initial, events[-1])
    report.update(window=asdict(before), input={"status": "verified", "events": events,
                  "monotonic_to_boot_offset_ns": offsets, "held_capture_boot_ns": aperture})
    images, roi, first, held = original_poses(files, trial, mode)
    report["pixels"] = {"status": "observed", "before_grip_y": first, "held_grip_y": held,
                        "held_displacement_px": held - first, "roi_px": roi}
    if plateau is not None:
        hashes = {name: sha256(raw).hexdigest() for name, raw in plateau.items()}
        try:
            report["hold_plateau"] = inspect_hold_plateau(files | plateau, trial, mode, session, events, offsets,
                                                          aperture, images, roi, held)
        except (*INVALID, Image.DecompressionBombError, Image.DecompressionBombWarning) as error:
            report["hold_plateau"] = {"status": "unverified", "reason": str(error)}
        report["hold_plateau"]["sha256"] = hashes
    report["video"] = inspect_video(files, trial, mode, images, roi, first, held, aperture, events, offsets, trial_report=report)
    report["status"] = report["video"]["clock"]["status"]


def archive_members(archive):
    entries = archive.infolist()
    need(0 < len(entries) <= MAX_MEMBERS, "Unexpected number of Drawer archive members")
    members = {item.filename: item for item in entries}
    need(len(entries) == len(members), "Duplicate raw files in the diagnostic archive")
    need(sum(item.file_size for item in entries) <= MAX_UNCOMPRESSED_BYTES,
         "Drawer archive exceeds the total uncompressed byte limit")
    for name, info in members.items():
        need(len(name) <= 255 and 0 <= info.file_size <= MEMBER_LIMITS.get(Path(name).suffix, MIB // 2),
             f"Drawer archive member exceeds its byte limit: {name[:255]}")
        need(info.compress_type in (ZIP_STORED, ZIP_DEFLATED) and not info.flag_bits & 1,
             f"Unsupported Drawer archive encoding: {name}")
    return members


def read_member(archive, members, name):
    info = members.get(name)
    need(info is not None and not info.is_dir() and info.file_size > 0, f"Missing original Drawer archive file: {name}")
    with archive.open(info) as raw:
        content = raw.read(info.file_size + 1)
    need(len(content) == info.file_size, f"Drawer archive file does not match its declared length: {name}")
    return content


def verify_junit(raw):
    junit = ElementTree.fromstring(raw)
    suites = list(junit)
    keys = ("tests", "failures", "errors", "skipped")
    need(junit.tag == "testsuites" and len(suites) == 1 and suites[0].tag == "testsuite"
         and all([element.get(key) for key in keys] == ["3", "0", "0", "0"] for element in (junit, suites[0])),
         "Expected one direct native JUnit suite with three passing trials")
    cases = list(suites[0])
    need(len(cases) == 3 and all(item.tag == "testcase" and not len(item) for item in cases)
         and {item.get("name") for item in cases} == {f"{trial}-light-motion" for trial in TRIALS},
         "Expected three exact passing native trials")


def verify_archive(path, source, *, standalone=False):
    need(re.fullmatch(r"[a-f0-9]{40}", source), "An exact source SHA is required")
    with (nullcontext(path) if hasattr(path, "read") else Path(path).open("rb")) as stream:
        need(0 < stream.seek(0, 2) <= MAX_ARCHIVE_BYTES, "Drawer archive exceeds its compressed byte limit")
        with ZipFile(stream) as archive:
            return verify_contents(archive, source, standalone=standalone)


def verify_contents(archive, source, *, standalone=False):
    members = archive_members(archive)
    roots = [name.removesuffix("/report.md") for name in members
             if re.fullmatch(r"drawer-cancel-probe/run-[A-Za-z0-9_-]+/report\.md", name)]
    need(len(roots) == 1, "Expected one original Drawer diagnostic session")
    root = roots[0]
    header = read_member(archive, members, root + "/report.md").decode()
    need(re.findall(r"Source `([a-f0-9]{40})`", header) == [source], "Diagnostic source SHA does not match")
    if standalone:
        fixture_lines = [line for line in header.splitlines() if line.startswith("Fixture ")]
        need(fixture_lines == [STANDALONE_FIXTURE], "Expected the exact standalone Drawer fixture")
    verify_junit(read_member(archive, members, root + "/native-test.xml"))
    evidence = {}
    geometry = None
    for name, mode in TRIALS.items():
        prefix = root + f"/{name}/"
        regions = [path.removeprefix(prefix) for path in members
                   if re.fullmatch(re.escape(prefix) + r"region_(?:-?[0-9]+_){5}-?[0-9]+\.png", path)]
        need(len(regions) == 1, "Expected one original native Drawer layout screenshot")
        files = {name: read_member(archive, members, prefix + name) for name in (*FILES, *regions)}
        trial = json.loads(files["trial.json"])
        need(trial["mode"] == mode, "Trial identity or mode does not match the archive")
        controlled = {key: trial[key] for key in GEOMETRY}
        need(geometry is None or controlled == geometry, "Drawer controls do not share the same geometry and mapped touch path")
        geometry = controlled
        evidence[name] = (files, trial, mode)
    report = {"source": source, "session": root.split("/")[-1], "native_junit_passes": 3,
              "controlled_geometry": geometry, "trials": {}}
    for name, (files, trial, mode) in evidence.items():
        sidecar = {"mode": mode, "status": "unverified"}
        report["trials"][name] = sidecar
        plateau = None
        if "hold_plateau" in trial:
            try:
                plateau = {filename: read_member(archive, members, f"{root}/{name}/{filename}")
                           for filename in PLATEAU_FILES}
            except (*INVALID, BadZipFile, DeflateError, EOFError) as error:
                sidecar["hold_plateau"] = {"status": "unverified", "reason": str(error)}
        try:
            sidecar["sha256"] = {name: sha256(raw).hexdigest() for name, raw in files.items()}
            late = None
            has_settled_window = any(f"{root}/{name}/{filename}" in members for filename in SETTLED_WINDOW_FILES[:2])
            if standalone or has_settled_window:
                late = {filename: read_member(archive, members, f"{root}/{name}/{filename}")
                        for filename in SETTLED_WINDOW_FILES}
                sidecar["sha256"].update({filename: sha256(raw).hexdigest() for filename, raw in late.items()})
            verify_trial(files, trial, mode, report["session"], sidecar, plateau=plateau, late=late,
                         source=source, case=name)
        except (*INVALID, BadZipFile, DeflateError, EOFError) as error:
            sidecar["reason"] = str(error)
    report["status"] = "verified" if all(trial["status"] == "verified" for trial in report["trials"].values()) else "unverified"
    return report


def verify_repeat(first, repeat, source):
    need(re.fullmatch(r"[a-f0-9]{40}", source), "An exact source SHA is required")
    runs = []
    with ExitStack() as opened:
        for path in (first, repeat):
            with Path(path).open("rb") as stream:
                size = stream.seek(0, 2)
                need(0 < size <= MAX_ARCHIVE_BYTES, "Drawer archive exceeds its compressed byte limit")
                stream.seek(0)
                original = stream.read(size + 1)
            need(len(original) == size, "Drawer archive length changed while reading")
            digest = sha256(original).hexdigest()
            need(not runs or runs[0]["archive_sha256"] != digest, "Repeat must be a distinct capture archive")
            archive = opened.enter_context(ZipFile(BytesIO(original)))
            receipt = verify_contents(archive, source, standalone=True)
            need(receipt["status"] == "verified", f"Strict standalone verification failed: {receipt['session']}")
            runs.append({"archive": Path(path).name, "archive_sha256": digest, "receipt": receipt,
                         "zip": archive, "members": archive_members(archive)})
        a, b = (run["receipt"] for run in runs)
        need(a["session"] != b["session"], "Repeat must be a distinct native Drawer session")
        need(a["controlled_geometry"] == b["controlled_geometry"], "Drawer repeat changed the original geometry")

        comparisons = {}
        identical = True
        for trial in TRIALS:
            comparisons[trial] = images = {}
            for name in ("before.png", "held-display.png", "settled.png"):
                originals, hashes = [], []
                for run in runs:
                    receipt = run["receipt"]
                    path = f"drawer-cancel-probe/{receipt['session']}/{trial}/{name}"
                    raw = read_member(run["zip"], run["members"], path)
                    digest = sha256(raw).hexdigest()
                    need(digest == receipt["trials"][trial]["sha256"][name], "Repeat original changed after verification")
                    originals.append(raw)
                    hashes.append(digest)
                match = originals[0] == originals[1]
                images[name] = {"byte_identical": match, "sha256": hashes}
                identical &= match

    return {"status": "verified" if identical else "unverified", "source": source,
            "runs": [{"archive": run["archive"], "archive_sha256": run["archive_sha256"],
                      "session": run["receipt"]["session"]} for run in runs],
            "controlled_geometry": a["controlled_geometry"], "trials": comparisons}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--source", required=True)
    parser.add_argument("--standalone", action="store_true",
                        help="Require the standalone fixture and original settled-window receipts for all trials")
    parser.add_argument("--repeat", type=Path, help="Compare the nine full original PNGs with a second strict archive")
    args = parser.parse_args()
    if args.repeat and not args.standalone:
        parser.error("--repeat requires --standalone")
    try:
        if args.repeat:
            report = verify_repeat(args.archive, args.repeat, args.source)
        else:
            report = verify_archive(args.archive, args.source, standalone=args.standalone)
    except (*INVALID, BadZipFile, DeflateError, EOFError, ElementTree.ParseError) as error:
        print(json.dumps({"status": "invalid", "reason": str(error)}, indent=2))
        return 1
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "verified" else 2


if __name__ == "__main__":
    raise SystemExit(main())
