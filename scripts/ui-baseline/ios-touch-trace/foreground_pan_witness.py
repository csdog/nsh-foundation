"""Capture and verify a foreground UIKit recognizer witness on the pinned iOS host."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from math import isfinite
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time
from uuid import uuid4
from xml.etree import ElementTree

from PIL import Image, ImageChops, ImageStat

import verify_phases as phases
from nsh_ios_home_auto import PendingEvidence, publish_file
from nsh_ios_home_evidence import read_file, scene_prefix
from nsh_ios_home_harness import FIRST_GEOMETRY_LIMIT, Harness, check_junit, complete_png
from nsh_ios_home_xcode import booted_ios, destination
from owned_simulator import prove_live_uuid
from prepare_cli import verified_environment
from prepare_host import FOREGROUND_PATCH_SHA, binary_digest
from presentation_witness import MAX_BYTES as PRESENTATION_MAX_BYTES, verify_presentation
from startup_xcrun import (
    CANCEL_ARM, FOREGROUND_ENV, PAIR_TRIALS, paired_launches, retryable, verify_direct_bootstatus,
)

LIFT, MODE = PAIR_TRIALS
LAUNCH_PERMIT = "cancel-launch-permit"
DIRECT_UUID_ENV = "NSH_FOREGROUND_SIMULATOR_UDID"
STARTUP_RECEIPTS = "simulator-startup.jsonl"
SIZE = (192, 96)
MAX_FRAMES = 360
STARTUP_LIMIT = 360


def require(condition, text):
    if not condition:
        raise ValueError(text)


def verify_events(pan, touch, scene, geometry, pid):
    rows = [json.loads(line) for line in pan.decode().splitlines()]
    require([row["phase"] for row in rows] == ["began", "request", "cancel-delivery", "cancelled", "restored"],
            "Expected a digitizer request, raw UIKit delivery, and one stock pan cancellation")
    begin, request, delivery, cancelled, restored = rows
    keys = ("pid", "window", "scene", "touch", "scroll", "pan", "rect")
    require(all(tuple(row[k] for k in keys) == tuple(begin[k] for k in keys) for row in rows)
            and pid == begin["pid"] and all(type(begin[k]) is int and begin[k] > 0 for k in keys[:-1]),
            "UIKit recognizer, touch, window or scene identity changed")
    clocks = [row["ca_s"] for row in rows]
    require(all(isfinite(t) and t > 0 for t in clocks) and all(a < b for a, b in zip(clocks, clocks[1:])),
            "Native pan observation times are unordered")

    raw = phases.extract(touch, "uikit-cancelled", geometry[:4], geometry[4], 4, "left")
    _, touches = phases.load_trace(touch)
    identity = {key: int(raw["identity"][key], 16) for key in phases.IDENTITY}
    require(raw["pid"] == pid and [row["row"] for row in touches] == raw["rows"]
            and all(identity[key] == begin[key] for key in ("window", "scene", "touch"))
            and identity["observer"] == identity["window"],
            "The original UIWindow touch cancellation has a different contact identity")
    raw_begin, last_move, raw_cancel = raw["ca_observed_s"]
    require(raw_begin <= clocks[0] < last_move < clocks[1] < raw_cancel <= clocks[2] < clocks[3] < clocks[4],
            "Original UIKit input and native pan observations do not bracket digitizer delivery")
    host = {"pid": pid, **{key: raw["identity"][key] for key in ("window", "scene")}}
    scene_prefix(phases, scene, host, "interrupt", last_move)

    packet = request.get("digitizer")
    last = touches[-2]
    terminal = touches[-1]
    require(isinstance(packet, dict) and packet.keys() == {"collection_mask", "finger_mask", "position"}
            and all(type(packet[key]) is int and packet[key] == 1 << 7 for key in ("collection_mask", "finger_mask"))
            and all(row["digitizer"] is None for row in (begin, delivery, cancelled, restored)),
            "Expected one complete native digitizer Cancel mask on both the hand and finger")
    position = packet["position"]
    require(isinstance(position, list) and len(position) == 2 and all(isfinite(point) for point in position)
            and all(abs(point - row[key]) <= 1 for point, key in zip(position, ("x_points", "y_points"))
                    for row in (last, terminal)),
            "The digitizer request and true UIKit cancellation do not share the original held coordinates")

    require(request["dragging"] is True and request["state"] in (1, 2)
            and delivery["dragging"] is True and delivery["state"] in (1, 2)
            and cancelled["state"] == 4 and restored["dragging"] is False,
            "The exact stock pan did not own the drag at UIKit delivery and later report cancellation")
    shift = request["x"] - begin["x"]
    require(all(isfinite(row["x"]) and isfinite(row["y"]) for row in rows)
            and 4 <= shift <= geometry[5] + 2 and shift < geometry[4]
            and abs(delivery["x"] - request["x"]) <= 2 and abs(restored["x"] - begin["x"]) <= 2
            and all(abs(row["y"] - begin["y"]) <= 2 for row in rows),
            "Stock Carousel offset did not return from the measured held pose")
    left, top, width, height = begin["rect"]
    x, y, w, h, _ = geometry[6:]
    a, b, c, d = geometry[:4]
    require(x - 1 <= left <= a < c <= left + width <= x + w + 1
            and y - 1 <= top <= b < d <= top + height <= y + h + 1,
            "The native scroll viewport does not own the known Carousel touch rectangle")
    return begin["rect"], shift, rows


def visible_return(before, held, restored, frames, held_shift):
    """Require a real registered horizontal rail path through original decoded frames."""
    w, h = before.size
    margin = held_shift + 4
    require(margin * 3 < w and held_shift >= 6, "The video crop cannot resolve the held translation")
    template = before.crop((margin, 0, w - margin, h))
    require(ImageStat.Stat(template).stddev[0] > 8, "The rail template has insufficient image contrast")

    def offset(image):
        if image.size != before.size:
            raise ValueError("Carousel image extent changed")
        scores = [(ImageStat.Stat(ImageChops.difference(template, image.crop(
            (margin - shift, 0, w - margin - shift, h)))).mean[0], shift)
                  for shift in range(-2, held_shift + 4)]
        error, best = min(scores)
        return best if error <= 5 else None

    require(offset(before) == 0 and offset(held) is not None and abs(offset(held) - held_shift) <= 2
            and offset(restored) is not None and abs(offset(restored)) <= 2,
            "Original PNGs do not independently match the held and restored rail positions")
    poses = [offset(frame) for frame in frames]
    starts = [i for i, at in enumerate(poses) if at is not None and abs(at) <= 2]
    holds = [i for i, at in enumerate(poses) if at is not None and abs(at - held_shift) <= 2]
    require(starts and holds and starts[0] < holds[0] <= holds[-1] < starts[-1],
            "Original MOV does not show ordered before, held and restored poses")
    start, hold, end = starts[0], holds[-1], starts[-1]
    trajectory = poses[hold:end + 1]
    require(all(offset is not None for offset in poses[start:end + 1])
            and all(a >= b - 2 for a, b in zip(trajectory, trajectory[1:])),
            "Original frames obscure the rail or contradict an ordered return")
    interior = [i for i in range(hold + 1, end) if 2 < poses[i] < held_shift - 2]
    require(interior and max(poses[i] for i in interior) - min(poses[i] for i in interior) >= 2,
            "Original MOV has fewer than two distinct recoil poses")
    return [start, hold, *interior, end]


def verify_movie(folder, rect, shift, viewport):
    originals = []
    extent = None
    for name in ("before", "held", "restored"):
        with Image.open(BytesIO(complete_png(folder / f"{name}.png"))) as image:
            if extent is None:
                extent = image.size
                scale = extent[0] / viewport
                x, y, w, h = rect
                box = tuple(round(value * scale) for value in (x, y, x + w, y + h))
                require(0 <= box[0] < box[2] <= extent[0] and 0 <= box[1] < box[3] <= extent[1],
                        "Native scroll bounds fall outside the original PNG")
            require(image.size == extent, "Original PNG geometry changed")
            originals.append(image.crop(box).convert("L").resize(SIZE, Image.Resampling.BILINEAR))
    movie = str(folder / "gesture.mov")
    source = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-read_intervals", f"%+#{MAX_FRAMES + 1}",
        "-show_entries", "frame=pts_time,best_effort_timestamp_time:stream=width,height",
        "-of", "json", movie,
    ], timeout=15))
    stream, = source["streams"]
    samples = source["frames"]
    pts = [float(row["pts_time"]) for row in samples]
    require(3 <= len(pts) <= MAX_FRAMES and all(isfinite(t) for t in pts) and
            all(a < b for a, b in zip(pts, pts[1:])) and
            samples == json.loads((folder / "original-pts.json").read_bytes())["frames"] and
            (stream["width"], stream["height"]) == extent,
            "Original simulator frames do not match the recorded PTS or native geometry")
    crop = f"{box[2] - box[0]}:{box[3] - box[1]}:{box[0]}:{box[1]}"
    raw = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", movie, "-map", "0:v:0",
        "-vf", f"format=gray,crop={crop}:exact=1,scale={SIZE[0]}:{SIZE[1]}:flags=bilinear",
        "-fps_mode", "passthrough", "-frames:v", str(MAX_FRAMES + 1), "-f", "rawvideo", "-pix_fmt", "gray", "-",
    ], timeout=30)
    frame_size = SIZE[0] * SIZE[1]
    require(len(raw) == len(pts) * frame_size, "Decoding did not retain exactly the original frame samples")
    frames = [Image.frombytes("L", SIZE, raw[i:i + frame_size]) for i in range(0, len(raw), frame_size)]
    return [samples[i]["pts_time"] for i in visible_return(
        *originals, frames, round(shift * SIZE[0] / rect[2]))]


def verify_host(harness, expected=None):
    receipt = json.loads((harness.output / "host-build.json").read_bytes())
    binary = Path(receipt["host_binary"])
    require(receipt["foreground_patch_sha256"] == FOREGROUND_PATCH_SHA
            and receipt["target"] == "aarch64-apple-ios-sim"
            and binary.is_absolute() and binary.name == receipt["host"]
            and binary.parent.name in ("debug", "release")
            and binary.parent.parent.name == receipt["target"]
            and binary_digest(binary) == receipt["host_binary_sha256"],
            "The host receipt does not match the pinned patch and built iOS simulator binary")
    require(expected is None or receipt == expected, "The warm attempt changed the verified host build")
    return receipt


def open_native_pair(harness, shim, *, warm=False, direct_receipt=None):
    driver = harness.config({"run_id": uuid4().hex, "marker_name": ""}, PAIR_TRIALS)
    env = dict(os.environ, PATH=f"{shim}{os.pathsep}{os.environ['PATH']}",
               NSH_IOS_STARTUP_UDID=harness.udid,
               NSH_IOS_STARTUP_BUNDLE=str(harness.project / ".nsh/test/ios/ios/NshDev.app"),
               NSH_IOS_STARTUP_RECEIPTS=str(harness.output / STARTUP_RECEIPTS),
               NSH_IOS_CANCEL_ARM=str(harness.output / LAUNCH_PERMIT))
    env.pop(FOREGROUND_ENV, None)
    env.pop(DIRECT_UUID_ENV, None)
    if direct_receipt is not None:
        cli_bin, runtime = verified_environment(direct_receipt)
        env[DIRECT_UUID_ENV] = prove_live_uuid(direct_receipt.parent, harness.udid)
        env["PATH"] = os.pathsep.join(map(str, (shim, cli_bin, os.environ["PATH"])))
        env["NSH_RUNTIME"] = str(runtime)
    options = {"startup_limit": STARTUP_LIMIT} if warm else {}
    deadline = harness.start_native(driver, env=env, **options)
    return harness.trials[LIFT], deadline


def unchanged_native_capture(trial):
    os.kill(trial.pid, 0)
    touch = read_file(trial.folder / "original-touch.tsv", "original UIKit touch trace", trace=True)
    scene = read_file(trial.folder / "original-scene.tsv", "original scene trace", trace=True)
    require(trial.recorder.returncode == 0
            and touch == read_file(trial.touch, "UIKit touch after recorder stop", trace=True)
            and scene == read_file(trial.scene, "UIKit scene after recorder stop", trace=True),
            "The original UIKit contact and foreground scene receipts changed after the recorder stopped")
    return touch, scene


def live_presentation_trace(trial):
    path = trial.touch.with_name(f"nsh-ios-foreground-frames-{trial.pid}.json")
    if path.is_symlink() or not path.is_file():
        raise ValueError("No original display trace for the selected process")
    with path.open("rb") as stream:
        data = stream.read(PRESENTATION_MAX_BYTES + 1)
    if len(data) > PRESENTATION_MAX_BYTES:
        raise ValueError("The original display trace exceeds its size limit")
    return data


def presentation_diagnostic(trial, rows):
    archive = trial.folder / "original-presentation.json"
    try:
        raw = read_file(archive, "display observer trace", trace=True)
        require(raw == live_presentation_trace(trial),
                "The display observer trace changed during archival")
        return dict(verify_presentation(raw, rows), sha256=sha256(raw).hexdigest())
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, PendingEvidence) as error:
        return {"status": "unverified", "reason": str(error) or type(error).__name__}


def archive_ordinary_lift(harness, lift, original_host):
    publish_file(lift.record_marker, b"recording")
    ordinary = harness.archive(lift, finalize=False)
    require(ordinary["terminal"] == "uikit-ended" and ordinary["pid"] == lift.pid,
            "Expected the original ordinary UIKit Up on the selected host")
    unchanged_native_capture(lift)
    receipts = harness.output / STARTUP_RECEIPTS
    require(paired_launches(receipts, harness.udid) == (LIFT,),
            "The ordinary lift must finish before the foreground launch")
    verify_host(harness, original_host)
    publish_file(harness.output / LAUNCH_PERMIT, CANCEL_ARM)
    publish_file(lift.finalize_marker, b"archived")
    return ordinary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--udid", required=True)
    parser.add_argument("--direct-cli-receipt", type=Path)
    args = parser.parse_args()
    project, output = args.project.resolve(), args.output.resolve()
    output.mkdir()
    report = {"status": "unverified", "udid": args.udid,
              "scope": "ordinary UIKit lift and foreground digitizer cancellation with separate original MOVs"}
    harness = Harness(project, output, args.udid, None)
    private = TemporaryDirectory(prefix="nsh-ios-startup-")
    try:
        destination(args.udid)
        direct_receipt = args.direct_cli_receipt
        require((direct_receipt is not None or booted_ios(args.udid, timeout=20))
                and os.environ.get(FOREGROUND_ENV) == "1"
                and os.environ.get("SIMCTL_CHILD_NSH_IOS_TOUCH_TRACE_DIR") == "temp",
                "Use the verified foreground-pan staging mode and a booted exact simulator UDID")
        (project / ".nsh").mkdir(exist_ok=True)
        shim = Path(private.name)
        (shim / "xcrun").symlink_to(Path(__file__).resolve().with_name("startup_xcrun.py"))
        if direct_receipt is not None:
            require(direct_receipt == output.parent / "direct-cli-build.json",
                    "The private CLI receipt must belong to the same diagnostic")
            report["simulator_selection"] = "owned-direct-uuid"
        lift, deadline = open_native_pair(harness, shim, direct_receipt=direct_receipt)
        original_host = verify_host(harness)
        try:
            harness.ready_recorder(lift, min(STARTUP_LIMIT, deadline - time.monotonic()))
        except ValueError as error:
            if direct_receipt is not None or not retryable(output / STARTUP_RECEIPTS, args.udid, lift):
                raise
            report["first_startup_failure"] = str(error)
            report["first_cleanup_errors"] = harness.cleanup()
            require(not report["first_cleanup_errors"] and harness.nsh.poll() is not None,
                    "The owned first startup attempt could not be stopped")
            require(booted_ios(args.udid, timeout=20), "The selected simulator no longer reports Booted")
            verify_host(harness, original_host)
            retry = output / "warm-retry"
            retry.mkdir()
            harness = Harness(project, retry, args.udid, None)
            lift, deadline = open_native_pair(harness, shim, warm=True)
            harness.ready_recorder(lift, min(STARTUP_LIMIT, deadline - time.monotonic()))
        verify_host(harness, original_host)
        if direct_receipt is not None:
            verify_direct_bootstatus(output / STARTUP_RECEIPTS, args.udid)
        report["host_binary_sha256"] = original_host["host_binary_sha256"]
        report["attempt"] = "first" if harness.output == output else "warm-retry"
        report["ordinary_lift"] = archive_ordinary_lift(harness, lift, original_host)
        trial = harness.trials[MODE]
        harness.ready_recorder(trial, FIRST_GEOMETRY_LIMIT)
        require(lift.geometry == trial.geometry and lift.crop == trial.crop and lift.pid != trial.pid,
                "The two trials require matching fixture geometry and distinct native host PIDs")
        require(paired_launches(harness.output / STARTUP_RECEIPTS, args.udid) == PAIR_TRIALS,
                "The paired native launch receipt is incomplete")
        verify_host(harness, original_host)
        publish_file(trial.record_marker, b"recording")
        try:
            harness.archive(trial, finalize=False)
        finally:
            live = trial.touch.with_name(f"nsh-ios-foreground-pan-{trial.pid}.jsonl")
            if live.is_file() and not live.is_symlink() and live.stat().st_size <= 32_768:
                publish_file(trial.folder / "original-foreground-pan.jsonl", live.read_bytes())
            try:
                publish_file(trial.folder / "original-presentation.json", live_presentation_trace(trial))
            except (OSError, ValueError) as error:
                report["presentation_diagnostic"] = {"status": "unverified", "reason": str(error)}
        pan = read_file(trial.folder / "original-foreground-pan.jsonl", "foreground pan trace", trace=True)
        touch, scene = unchanged_native_capture(trial)
        rect, shift, rows = verify_events(pan, touch, scene, trial.geometry, trial.pid)
        report.update(native_pan=rows, native_pan_sha256=sha256(pan).hexdigest(),
                      touch_sha256=sha256(touch).hexdigest(), scene_sha256=sha256(scene).hexdigest())
        if "presentation_diagnostic" not in report:
            report["presentation_diagnostic"] = presentation_diagnostic(trial, rows)
        publish_file(trial.finalize_marker, b"archived")
        require(harness.nsh.wait(timeout=30) == 0, "The foreground native fixture failed")
        check_junit(harness.junit, PAIR_TRIALS)
        try:
            report["ordinary_lift"]["original_return_pts"] = verify_movie(lift.folder, rect, shift, lift.geometry[-1])
        except (OSError, ValueError, TypeError, KeyError, ArithmeticError, subprocess.SubprocessError,
                PendingEvidence) as error:
            report["ordinary_lift"]["visual_reason"] = str(error) or type(error).__name__
        report["original_recoil_pts"] = verify_movie(trial.folder, rect, shift, trial.geometry[-1])
        require("original_return_pts" in report["ordinary_lift"], "The ordinary lift's original visual return was unverified")
        report["status"] = "foreground-pan-rebound-observed"
    except (OSError, ValueError, TypeError, KeyError, ArithmeticError, ElementTree.ParseError,
            subprocess.SubprocessError, PendingEvidence, KeyboardInterrupt) as error:
        report["reason"] = str(error) or type(error).__name__
    finally:
        errors = []
        try:
            (harness.output / LAUNCH_PERMIT).unlink(missing_ok=True)
        except OSError as error:
            errors.append(str(error))
        errors.extend(harness.cleanup())
        private.cleanup()
        if errors:
            report["cleanup_errors"] = errors
            report["status"] = "unverified"
        publish_file(output / "report.json", json.dumps(report, indent=2).encode())
        print(json.dumps(report, indent=2))
    return 0 if report["status"] == "foreground-pan-rebound-observed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
