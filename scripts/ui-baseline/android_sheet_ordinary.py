"""Capture one ordinary Android Sheet cycle and inspect its original sampling."""

import argparse
from bisect import bisect_left, bisect_right
import csv
from decimal import Decimal, InvalidOperation
from hashlib import file_digest
from io import BytesIO
import json
import os
from pathlib import Path
import re
from shlex import join
from signal import SIGKILL, SIGTERM
import subprocess
import sys
import time
from uuid import uuid4

from PIL import Image, ImageChops, ImageStat

from android_drawer_recorder import read_pid, stop_command
from android_sheet_close_proof import DEVICE, device_identity, guest_command, target_presents
from android_sheet_close_timeline import TRACE, FrameTimelineCapture, frame_timeline_support
from animation import SHA, TOLERANCE, sheet_pose
from native_motion import comparable, ios_recorder_status, original_video_samples, passing_motion_junit, require_visible
from run import Case, ROOT, capture_native, revision
from screenrecord_clock import read_frame_clock


CASE = "sheet-diagnostic-ordinary"
REPOSITORY = "csdog/nsh-foundation"
REF = "refs/heads/baseline-android-sheet-ordinary-proof"
WORKFLOW = f"{REPOSITORY}/.github/workflows/ui-baseline.yml@{REF}"
SIZE = (1080, 2400)
TAIL = b"\x00\x00\x00\x00IEND\xaeB\x60\x82"
CONTEXT = Decimal("0.100")
MAX_GAP = Decimal("0.050")
CAPTURE_ERRORS = (OSError, ValueError, RuntimeError, KeyError, InvalidOperation, subprocess.SubprocessError)


def complete_png(path):
    try:
        with path.open("rb") as f:
            f.seek(-len(TAIL), os.SEEK_END)
            return f.read() == TAIL
    except OSError:
        return False


def wait_png(path, runner, timeout, recorder=None):
    deadline = time.monotonic() + timeout
    while runner.poll() is None and (recorder is None or recorder.poll() is None):
        if complete_png(path):
            return
        if time.monotonic() >= deadline:
            break
        time.sleep(0.05)
    raise RuntimeError(f"Native test or recorder did not retain {path.name}")


def set_status(path, value):
    staged = path.with_suffix(".tmp")
    staged.write_text(value)
    staged.replace(path)


def stop_owned_recorder(recorder, adb, pid, command, log):
    try:
        if recorder.poll() is not None:
            raise RuntimeError("Recorder exited before the deliberate stop")
        if pid is None:
            raise RuntimeError("Recorder ownership was never established")
        subprocess.run([*adb, "shell", stop_command(pid, command)], check=True,
                       stdout=log, stderr=log, timeout=5)
        if recorder.wait(timeout=12) != 0:
            raise RuntimeError("Owned recorder exited unsuccessfully")
    finally:
        if recorder.poll() is None:
            recorder.kill()
            recorder.wait(timeout=2)
        recorder.stdout.close()


def start_receipt(adb, pid, command, recorder, runner, log):
    # Use the same argv check as SIGINT, without sending the signal.
    verify, _, _ = stop_command(pid, command).rpartition("; kill -2 ")
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and recorder.poll() is None and runner.poll() is None:
        try:
            result = subprocess.run([*adb, "shell", verify], check=False,
                                    stdout=log, stderr=log, timeout=2)
        except subprocess.TimeoutExpired:
            continue
        if result.returncode == 0 and recorder.poll() is None and runner.poll() is None:
            return
        time.sleep(0.05)
    raise RuntimeError("Could not verify the live recorder's exact Android argv")


def capture_video(folder, runner, status, timeline):
    adb = ["adb", "-s", DEVICE]
    raw = folder / "gesture.mp4"
    partial = raw.with_suffix(".mp4.partial")
    remote = f"/sdcard/nsh-sheet-ordinary-{uuid4().hex}.mp4"
    command = ["screenrecord", "--time-limit", "40", remote]
    failures = []
    with (folder / "recorder-adb.log").open("wb") as log:
        display = subprocess.check_output([*adb, "exec-out", "screencap", "-p"], timeout=5, stderr=log)
        (folder / "display.png").write_bytes(display)
        require_visible(comparable(folder / "ready.png"), [comparable(BytesIO(display))], "ready")
        timeline.start()
        if timeline.issues:
            raise RuntimeError("; ".join(timeline.issues))
        recorder = subprocess.Popen(
            [*adb, "shell", f"echo $$; exec {join(command)} >&2"],
            stdout=subprocess.PIPE, stderr=log, bufsize=0,
        )
        pid = None
        try:
            pid = read_pid(recorder.stdout)
            start_receipt(adb, pid, command, recorder, runner, log)
            (folder / "recorder.json").write_text(json.dumps({"pid": pid, "argv": command}) + "\n")
            set_status(status, "transport-ready")
            wait_png(folder / "settled.png", runner, 40, recorder)
            time.sleep(1.5)
            if recorder.poll() is not None or runner.poll() is not None:
                raise RuntimeError("Native window or recorder ended during the settled tail")
            if guest_command("shell", "pidof", "com.longbridge.nsh.host") != str(timeline.host_pid):
                raise RuntimeError("Guest Native Shell window process changed during the cycle")
        except CAPTURE_ERRORS as error:
            failures.append(str(error))
        finally:
            try:
                stop_owned_recorder(recorder, adb, pid, command, log)
            except CAPTURE_ERRORS as error:
                failures.append(str(error))
        try:
            subprocess.run([*adb, "pull", remote, str(partial)], check=True,
                           stdout=log, stderr=log, timeout=10)
            if not partial.is_file() or not partial.stat().st_size:
                raise RuntimeError("Recorder did not archive the original MP4")
            partial.replace(raw)
            if not failures:
                subprocess.run([*adb, "shell", "rm", remote], check=True, timeout=2,
                               stdout=log, stderr=log)
        except CAPTURE_ERRORS as error:
            failures.append(str(error))
    if failures or runner.poll() is not None:
        raise RuntimeError("; ".join(failures) or "Native window ended before the video was archived")
    set_status(status, "recording-archived")


def bounds(folder, label, image_size):
    path, = folder.glob(f"{label}_*.png")
    x, y, w, h, viewport_w, viewport_h = map(int, path.stem.split("_")[1:])
    if min(w, h, viewport_w, viewport_h) <= 0:
        raise ValueError(f"Invalid native {label} geometry")
    sx, sy = image_size[0] / viewport_w, image_size[1] / viewport_h
    region = round(x * sx), round(y * sy), round((x + w) * sx), round((y + h) * sy)
    a, b, c, d = region
    if not 0 <= a < c <= image_size[0] or not 0 <= b < d <= image_size[1]:
        raise ValueError(f"Native {label} falls outside the full original frame")
    return region


def center(image):
    w, h = image.size
    return image.crop((w // 4, h // 4, w - w // 4, h - h // 4))


def phase(image):
    red, green, blue = ImageStat.Stat(center(image)).median
    if max(red, green, blue) - min(red, green, blue) <= 18 and 70 <= red <= 160:
        return 0
    if red > blue + 55 and green > blue + 45:
        return 1
    if blue > red + 50 and blue > green + 15:
        return 2
    if green > red + 25 and green > blue + 15:
        return 3
    return None


def vertical_counter(image, state):
    gray = image.convert("L")
    w, h = gray.size
    if w < 8 or h < 88:
        return None
    levels = [
        ImageStat.Stat(center(gray.crop((0, row * h // 11, w, (row + 1) * h // 11)))).median[0]
        for row in range(11)
    ]
    black, white = levels[0], levels[-1]
    # The known 30% Sheet scrim dims the white guard to about 176–179.
    if black > 64 or white < (165 if state in (1, 2) else 192) or white - black < 125:
        return None
    ratios = [(level - black) / (white - black) for level in levels[1:-1]]
    if any(0.25 < ratio < 0.75 for ratio in ratios):
        return None
    bits = [int(ratio >= 0.75) for ratio in ratios]
    value = sum(bit << (7 - index) for index, bit in enumerate(bits[:-1]))
    return value if value.bit_count() % 2 == bits[-1] else None


def coverage(times, counters, start, end):
    first = bisect_right(times, start - CONTEXT) - 1
    last = bisect_left(times, end + CONTEXT)
    if first < 0 or last >= len(times):
        raise ValueError("Missing 100 ms of original context on both sides")
    # Analyze gaps before counter quality so a missing frame is reported as such.
    gaps = [times[i] - times[i - 1] for i in range(first + 1, last + 1)]
    maximum = max(gaps)
    if maximum > MAX_GAP:
        raise ValueError(f"Original adjacent PTS gap {maximum * 1000} ms exceeds 50 ms")
    for i in range(first + 1, last + 1):
        before, after = counters[i - 1:i + 1]
        if before is None or after is None or not 0 < (after - before) % 256 < 128:
            raise ValueError(f"Counter is unreadable, repeats or reverses at original PTS {times[i]} s")
    return {"first_frame": first + 1, "last_frame": last + 1, "largest_gap_ms": float(maximum * 1000)}


def verify_endpoints(first, last, before, settled):
    if any(frame.size != SIZE for frame in (first, last, before, settled)):
        raise ValueError("Expected complete native endpoints at the recording's original viewport")
    first, last, before, settled = (
        frame.crop((216, 200, 1080, 2200)).resize((96, 160)).convert("L")
        for frame in (first, last, before, settled)
    )
    witness = ImageChops.difference(before, settled).point(lambda value: 255 if value > 24 else 0)
    if witness.histogram()[255] < 8:
        raise ValueError("Native beginning and completed closed states have no marker-free visual witness")
    for original, expected, other in ((first, before, settled), (last, settled, before)):
        matched = ImageChops.difference(original, expected)
        rejected = ImageChops.difference(original, other)
        if (ImageStat.Stat(matched).mean[0] > 6
                or ImageStat.Stat(matched, witness).mean[0] + 6 >= ImageStat.Stat(rejected, witness).mean[0]):
            raise ValueError("Original pre-input or completed closed frame does not match its native endpoint")


def marker_free_content(image):
    # Omit the left diagnostic cells and the system bars from the visual anchor.
    w, h = image.size
    return image.crop((w // 5, h // 12, w, h * 11 // 12)).convert("RGB")


def matching_content(a, b):
    red, green, blue = ImageChops.difference(a, b).split()
    largest = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    threshold, limit = TOLERANCE["android"]
    return sum(largest.histogram()[threshold + 1:]) <= a.width * a.height * limit


def close_to_open_pose(pose, reference):
    shade, panel, edge = pose
    expected_shade, expected_panel, expected_edge = reference
    return (edge is not None and abs(edge - expected_edge) <= 2
            and abs(shade - expected_shade) <= 3 and abs(panel - expected_panel) <= 3)


def open_reference(folder, bright):
    captures = list(folder.glob("open_*.png"))
    held = folder / "open-held.png"
    if len(captures) != 1 or not held.is_file():
        raise ValueError("Missing both native open screenshots or their measured right-panel geometry")
    original, = captures
    x, width, viewport = map(int, original.stem.split("_")[1:])
    if (viewport <= 0 or x <= 0 or width <= 0 or abs(x + width - viewport) > 2000
            or abs(width - viewport * 0.75) > 2000):
        raise ValueError("Invalid native geometry for a flush-right 75% mobile Sheet panel")
    expected_edge = 660 * x / viewport

    poses, content = [], []
    for path in (original, held):
        with Image.open(path) as frame:
            if frame.size != SIZE:
                raise ValueError("Native open screenshot does not span the original 1080×2400 viewport")
            scaled = frame.resize((660, 1466))
            shade, panel, edge = sheet_pose(scaled, scaled.width // 5)
            if edge is None or abs(edge - expected_edge) > 2 or shade > bright - 55 or panel < 245:
                raise ValueError("Native open screenshot does not show the painted, fully open right Sheet")
            poses.append((shade, panel, edge))
            content.append(marker_free_content(scaled))
    if not close_to_open_pose(poses[0], poses[1]) or not matching_content(*content):
        raise ValueError("Native open screenshots disagree during the hold")
    return poses[0], content[0], expected_edge


def original_frames(raw, target):
    target.mkdir()
    subprocess.run([
        "ffmpeg", "-v", "error", "-threads", "1", "-i", str(raw),
        "-vf", "settb=1/1000,setpts=N", "-enc_time_base", "1:1000",
        "-fps_mode", "passthrough", "-threads", "1", str(target / "%05d.png"),
    ], check=True, timeout=60)
    return sorted(target.glob("*.png"))


def measure(folder):
    raw = folder / "gesture.mp4"
    samples = original_video_samples(raw, timeout=15, include_pts=True)
    times = [Decimal(row["pts_time"]) for row in samples]
    if (len(times) < 3 or not all(value.is_finite() for value in times)
            or any(a >= b for a, b in zip(times, times[1:]))
            or times != [Decimal(row["best_effort_timestamp_time"]) for row in samples]):
        raise ValueError("Missing, repeated or synthetic original video PTS")
    (folder / "original-pts.json").write_text(json.dumps(samples, indent=2) + "\n")
    _, clock = read_frame_clock(raw)
    paths = original_frames(raw, folder / "frames")
    if len(paths) != len(times) or len(clock) != len(times):
        raise ValueError("Decoded frame or Winscope sample count differs from MP4 PTS")
    marker = bounds(folder, "marker", SIZE)
    cadence = bounds(folder, "cadence", SIZE)
    phases, counters, poses = [], [], []
    for path in paths:
        with Image.open(path) as frame:
            if frame.size != SIZE:
                raise ValueError("Expected a full 1080×2400 original video frame")
            value = phase(frame.crop(marker))
            phases.append(value)
            counters.append(vertical_counter(frame.crop(cadence), value))
            scaled = frame.resize((660, 1466))
            poses.append(sheet_pose(scaled, scaled.width // 5))
    with (folder / "original-poses.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(("frame", "pts_seconds", "boot_ns", "phase", "counter", "backdrop", "panel", "edge"))
        writer.writerows((i, t, boot, state, counter, *pose) for i, (t, (_, boot), state, counter, pose)
                         in enumerate(zip(times, clock, phases, counters, poses), 1))
    if set(phases) != {0, 1, 2, 3} or phases != sorted(phases):
        raise ValueError("Original frames lack ordered, unambiguous pre-input, open, close and settled markers")
    with (Image.open(paths[0]) as first, Image.open(paths[-1]) as last,
          Image.open(folder / "before.png") as before, Image.open(folder / "settled.png") as settled):
        verify_endpoints(first, last, before, settled)
        settled_content = marker_free_content(settled.resize((660, 1466)))
    open_request, close_request = phases.index(1), phases.index(2)
    bright, _, before_edge = poses[0]
    after_light, final_panel, final_edge = poses[-1]
    if before_edge is not None or final_edge is not None or abs(bright - after_light) > 4:
        raise ValueError("Original beginning or settled frame still contains the Sheet panel")
    open_pose, open_pixels, expected_edge = open_reference(folder, bright)
    dark, opened_panel, open_edge = open_pose
    stable_open = None
    for index in range(open_request, close_request):
        if not close_to_open_pose(poses[index], open_pose) or abs(poses[index][2] - expected_edge) > 2:
            continue
        with Image.open(paths[index]) as frame:
            content = marker_free_content(frame.resize((660, 1466)))
        if matching_content(content, open_pixels):
            stable_open = index
            break
    stable_closed = None
    for index in range(close_request, len(poses)):
        shade, panel, edge = poses[index]
        if edge is not None or abs(shade - bright) > 4 or abs(panel - final_panel) > 4:
            continue
        with Image.open(paths[index]) as frame:
            content = marker_free_content(frame.resize((660, 1466)))
        if matching_content(content, settled_content):
            stable_closed = index
            break
    if stable_open is None:
        raise ValueError("No original phase-open frame matches the native fully open Sheet endpoint")
    if stable_closed is None:
        raise ValueError("No original phase-close frame matches the native closed surfaces")
    spans = {"open": (open_request, stable_open), "close": (close_request, stable_closed)}
    results, failures = {}, []
    for motion, (request, stable) in spans.items():
        try:
            results[motion] = coverage(times, counters, times[request - 1], times[stable])
            moving = [i + 1 for i in range(request, stable) if poses[i][2] is not None
                      and poses[i][2] >= open_edge + 2 and dark + 4 < poses[i][0] < bright - 4
                      and poses[i][0] + 5 <= poses[i][1] < opened_panel]
            if not moving:
                raise ValueError("No original frame shows both a displaced and fading panel")
            results[motion]["moving_frames"] = moving
            results[motion]["stable_frame"] = stable + 1
        except ValueError as error:
            failures.append(f"{motion}: {error}")
    return {"motion_status": "unverified" if failures else "observed", "coverage": results, "failures": failures,
            "open_endpoint": {"original_frame": stable_open + 1, "original_pts": str(times[stable_open]),
                              "native_edge_px": open_edge, "expected_edge_px": expected_edge}}


def attribute_motion_anchors(folder, processor, host_pid, observations):
    _, clock = read_frame_clock(folder / "gesture.mp4")
    result = {}
    for name, motion in observations.items():
        if "moving_frames" not in motion:
            continue
        moving, stable = motion["moving_frames"][0], motion["stable_frame"]
        start, end = clock[moving - 1][1], clock[stable - 1][1]
        guard = min(10_000_000, (end - start) // 3)
        if guard <= 0:
            result[name] = {"status": "unverified", "reason": "The source frames do not leave a guarded interval"}
            continue
        try:
            presents = target_presents(processor, folder / TRACE, start, end, guard, host_pid)
        except CAPTURE_ERRORS as error:
            result[name] = {"status": "unverified", "reason": str(error)}
        else:
            result[name] = {"status": "anchor-presents-observed", "video_frames": [moving, stable],
                            "association_guard_ns": guard, "presents": presents}
    return result


def verify_hosted_dispatch(source, baseline):
    expected = {
        "GITHUB_REPOSITORY": REPOSITORY, "GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_REF": REF,
        "GITHUB_WORKFLOW_REF": WORKFLOW, "SHEET_RUNNER": "github-hosted", "GITHUB_SHA": source, "BASELINE_SHA": baseline,
    }
    if (not SHA.fullmatch(source) or not SHA.fullmatch(baseline)
            or any(os.environ.get(key) != value for key, value in expected.items())):
        raise ValueError("Expected the exact designated GitHub-hosted ordinary Android Sheet dispatch")
    dispatch = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    inputs = dispatch["inputs"]
    required = {"case": CASE, "platform": "android", "mode": "motion", "baseline_revision": baseline}
    if (not isinstance(inputs, dict) or set(inputs) - set(required) - {"device", "component"}
            or any(inputs.get(key) != value for key, value in required.items())
            or inputs.get("device", "") != "" or inputs.get("component", "") != ""):
        raise ValueError("Android Sheet diagnostic dispatch includes an unauthorized input")
    baseline_repo = ROOT.parent / "baselines"
    if revision(ROOT) != source or revision(baseline_repo) != baseline:
        raise ValueError("Source or approved baseline differs from the dispatch pin")
    ancestry = subprocess.run(
        ["git", "-C", str(baseline_repo), "merge-base", "--is-ancestor", baseline, "refs/remotes/origin/main"],
        check=False, capture_output=True, timeout=10,
    )
    if ancestry.returncode != 0:
        raise ValueError("The checked-out baseline is not on the approved baselines main history")


def managed_device_identity():
    if guest_command("get-state") != "device":
        raise ValueError("The managed Android API 35 emulator is not connected")
    return device_identity()


def capture(output, source, baseline, processor=None):
    verify_hosted_dispatch(source, baseline)
    output.mkdir(parents=True, exist_ok=False)
    folder = output / CASE
    folder.mkdir()
    (ROOT / ".nsh").mkdir(exist_ok=True)
    status = ios_recorder_status(folder)
    status.unlink(missing_ok=True)
    report = {"source": source, "baseline": baseline, "case": CASE,
              "capture_status": "failed", "motion_status": "unverified",
              "scope": "Ordinary motion with diagnostic markers. This receipt covers only the instrumented fixture.",
              "frame_timeline": "Unavailable"}
    timeline, runner = None, None
    try:
        report["boot_before"] = managed_device_identity()
        timeline = FrameTimelineCapture(DEVICE, folder, frame_timeline_support(DEVICE))
        with (output / "native-test.log").open("wb") as log:
            runner = subprocess.Popen([
                sys.executable, "-B", str(Path(__file__).resolve()), "--native-child", str(output),
            ], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        wait_png(folder / "ready.png", runner, 48 * 60)
        capture_video(folder, runner, status, timeline)
        if runner.wait(timeout=30) != 0 or not passing_motion_junit(output / "native-test.xml", [CASE]):
            raise RuntimeError("Expected exactly one passing ordinary Android Sheet test in native JUnit")
        report["boot_after"] = managed_device_identity()
        if report["boot_before"] != report["boot_after"]:
            raise ValueError("Android boot or launcher ownership changed during the ordinary cycle")
        report["capture_status"] = "captured"
    except CAPTURE_ERRORS as error:
        report["capture_error"] = str(error)
    finally:
        if runner is not None and runner.poll() is None:
            try:
                os.killpg(runner.pid, SIGTERM)
                try:
                    runner.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(runner.pid, SIGKILL)
                    runner.wait(timeout=5)
            except CAPTURE_ERRORS as error:
                report["cleanup_error"] = str(error)
        status.unlink(missing_ok=True)
        status.with_suffix(".tmp").unlink(missing_ok=True)
        if timeline is not None:
            raw = folder / "gesture.mp4"
            timeline.finish(raw if raw.is_file() else None)
            report["timeline_issues"] = timeline.issues
            if not timeline.issues:
                report["frame_timeline"] = "Original trace retained. Actual target-layer attribution is unverified."
    if report["capture_status"] == "captured" and not report["timeline_issues"]:
        try:
            report.update(measure(folder))
        except CAPTURE_ERRORS as error:
            report["analysis_error"] = str(error)
        if processor is not None and report.get("coverage"):
            try:
                report["frame_timeline_anchors"] = attribute_motion_anchors(
                    folder, processor, timeline.host_pid, report["coverage"],
                )
                report["frame_timeline"] = "Original trace retained. See the separate original anchor attributions."
            except CAPTURE_ERRORS as error:
                report["frame_timeline_anchors"] = {"status": "unverified", "reason": str(error)}
    # Bind the untouched local recordings, native screenshots, trace and
    # native test receipt, including useful partial originals on failure.
    report["files"] = {}
    for path in sorted([*output.glob("native-test.*"), *folder.iterdir()]):
        if path.is_file():
            with path.open("rb") as file:
                report["files"][path.relative_to(output).as_posix()] = file_digest(file, "sha256").hexdigest()
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    return 0 if report["motion_status"] == "observed" else 1


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--native-child":
        verify_hosted_dispatch(os.environ.get("GITHUB_SHA", ""), os.environ.get("BASELINE_SHA", ""))
        output = Path(sys.argv[2])
        fixture = Case(CASE, "/docs/components/sheet", "Sheet", "sheet-diagnostic-trigger", CASE)
        capture_native("android",
                       [(fixture, "phone", "light", output / CASE / "settled.png")],
                       DEVICE, motion=True, junit=output / "native-test.xml")
        return 0
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--source", required=True)
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--trace-processor", type=Path,
                        help="Optional pinned Perfetto binary for independent actual-present attribution")
    args = parser.parse_args()
    if not all(SHA.fullmatch(value) for value in (args.source, args.baseline)):
        parser.error("Expected exact source and baseline SHAs")
    processor = args.trace_processor.resolve() if args.trace_processor else None
    return capture(args.output.resolve(), args.source, args.baseline, processor)


if __name__ == "__main__":
    raise SystemExit(main())
