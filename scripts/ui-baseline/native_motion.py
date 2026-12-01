"""Record native touch gestures and animations on Android and iOS."""

import argparse
import csv
from io import BytesIO
import json
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

from PIL import Image, ImageChops, ImageFilter, ImageOps

from android_frame_timeline import FrameTimelineCapture, frame_timeline_support
from animation import component_list, selected_cases
from frame_cadence import diagnose_recording
from motion_samples import thumb_center
from run import Case, ROOT, capture_native, cases, revision


CASES = {
    "drawer": ("drawer", "drawer-swipe-dismissed"),
    "carousel": ("carousel", "carousel-swipe-next"),
    "carousel-last-edge": ("carousel", "carousel-last-edge"),
    "sheet": ("sheet", "sheet-mobile-motion"),
    "sheet-close": ("sheet", "sheet-close-mobile-motion"),
    "switch-normal": ("switch", "switch-mobile-motion"),
    "switch-reduced": ("switch", "switch-mobile-reduced-motion"),
}
PHASES = ("last-edge-setup", "before", "held", "on", "opening", "closing", "released", "settled")
CADENCE_PROBE = "frame-cadence"
SCREEN_MATCH_LIMIT = 12
RETRYABLE_CAPTURE_EXIT = 75
ANDROID_OFFLINE_EXIT = 76
ANDROID_CHECK_DEVICE_EXIT = 77
RECORDING_STOPPED = "Simulator recording ended before the gesture settled"


class UnusableRecording(RuntimeError):
    """The recorder could not see the app, independent of gesture behavior."""


def cadence_only_failure(junit, selected):
    try:
        report = ET.parse(junit).getroot()
    except (OSError, ET.ParseError):
        return None
    tests = report.findall("./testsuite/testcase")
    expected = {f"{case}-light-motion" for case in selected}
    totals = ("tests", "failures", "errors", "skipped")
    if report.tag != "testsuites" or tuple(report.get(key) for key in totals) != (str(len(expected)), "1", "0", "0"):
        return None
    if (report.find(".//error") is not None or len(tests) != len(expected)
            or {test.get("name") for test in tests} != expected):
        return None
    probe = next((test for test in tests if test.get("name") == f"{CADENCE_PROBE}-light-motion"), None)
    if probe is None or [child.tag for child in probe] != ["failure"] or any(len(test) for test in tests if test is not probe):
        return None
    return probe[0].get("message") or "The native cadence fixture failed"


def android_transport_exit(junit, selected, capture_errors):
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
        if re.fullmatch(r'open\("[^"\n]+"\): adb [^\n]+ failed: adb: device offline', message):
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


def sheet_transition(folder, names, decoded, samples, phase):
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
    return distinct_changes(decoded[onset - 1:stable + 1])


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


def record(platform, device, folder, capture, frame_timeline=None):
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
        start = time.time()
        recorder = subprocess.Popen(
            [*adb, "shell", f"echo $$; exec screenrecord --time-limit 40 {remote}"],
            stdout=subprocess.PIPE, text=True,
        )
        pid = None
        try:
            if frame_timeline is not None:
                frame_timeline.start()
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


def frames(raw, start):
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
    timestamps = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "frame=best_effort_timestamp_time", "-of", "json", str(raw),
    ])
    samples = json.loads(timestamps)["frames"]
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

    decoded = [comparable(name) for name in names]
    if folder.name == "carousel-last-edge":
        return len(names), {folder.name: carousel_last_edge(folder, decoded)}
    if folder.name in ("sheet", "sheet-close"):
        phase = "opening" if folder.name == "sheet" else "closing"
        return len(names), {folder.name: sheet_transition(folder, names, decoded, samples, phase)}

    if folder.name.startswith("switch-"):
        for phase in ("before", "on", "settled"):
            require_visible(comparable(folder / f"{phase}.png"), decoded, phase)
        return len(names), {folder.name: switch_frames(folder, names, samples)}
    # The iOS recorder's presentation clock can start after the host launch.
    # Match its actual before/held screenshots to video frames so release
    # motion never counts toward the held interval.
    if "held" in phases:
        before, held = comparable(folder / "before.png"), comparable(folder / "held.png")
        if sum(ImageChops.difference(before, held).histogram()[17:]) < 24:
            selected = [before, held]
        else:
            end = min(range(1, len(decoded)), key=lambda i: distance(held, decoded[i]))
            begin = min(range(end), key=lambda i: distance(before, decoded[i]))
            selected = decoded[begin:end + 1]
    else:
        require_visible(comparable(folder / "before.png"), decoded, "before input")
        require_visible(comparable(folder / "released.png"), decoded, "after release")
        first_pts = float(samples[0]["best_effort_timestamp_time"])
        selected = [frame for frame, sample in zip(decoded, samples)
                    if phases["before"] - 0.25 <= float(sample["best_effort_timestamp_time"]) - first_pts
                    <= phases["released"] + 0.10]

    return len(names), {folder.name: distinct_changes(selected)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", required=True, choices=("android", "ios"))
    parser.add_argument("--device", required=True)
    available = tuple(dict.fromkeys(component for component, _ in CASES.values()))
    parser.add_argument("--case", type=lambda value: component_list(value, (*available, *CASES)))
    parser.add_argument("--cadence-probe", action="store_true", help="Record an Android-only sampling diagnostic")
    parser.add_argument("--frame-timeline", action="store_true", help="Collect optional Android Sheet timing evidence")
    parser.add_argument("--output", type=Path, default=ROOT / "target/ui-motion")
    args = parser.parse_args()
    if args.cadence_probe and args.platform != "android":
        parser.error("--cadence-probe requires Android")
    selected = selected_cases(CASES, args.case)
    timeline_cases = [case for case in selected if case in ("sheet", "sheet-close")]
    if args.frame_timeline and (args.platform != "android" or not timeline_cases):
        parser.error("--frame-timeline requires Android and a Sheet case")
    output = args.output.resolve() / args.platform
    output.mkdir(parents=True, exist_ok=True)
    junit = output / "native-test.xml"
    junit.unlink(missing_ok=True)

    if args.cadence_probe:
        selected.append(CADENCE_PROBE)
        for name in ("cadence-counter.csv", "cadence-input.csv", "gesture.mp4", "display.png"):
            (output / CADENCE_PROBE / name).unlink(missing_ok=True)
    for case in selected:
        folder = output / case
        folder.mkdir(exist_ok=True)
        if args.platform == "ios":
            ios_recorder_status(folder).unlink(missing_ok=True)
        for marker in folder.glob("region_*.png"):
            marker.unlink()
        for phase in (*PHASES, "ready", "toggling-on", "toggling-off"):
            (folder / f"{phase}.png").unlink(missing_ok=True)

    timelines = {}
    if args.frame_timeline:
        unsupported = frame_timeline_support(args.device)
        timelines = {case: FrameTimelineCapture(args.device, output / case, unsupported) for case in timeline_cases}

    # Capture each case independently within the same Native Shell test run.
    runner = subprocess.Popen([
        sys.executable, str(Path(__file__).resolve()), "--capture",
        json.dumps([args.platform, args.device, str(output), selected]),
    ], cwd=ROOT)
    recorded = []
    failures = []
    unusable = []
    cadence_issues = []
    transport_exit = None
    try:
        pending = set(selected)
        while pending:
            ready = sorted(component for component in pending if (output / component / "ready.png").is_file())
            if not ready:
                if runner.poll() is not None:
                    for component in sorted(pending):
                        errors = cadence_issues if component == CADENCE_PROBE else failures
                        errors.append(f"{component} never reached its input checkpoint")
                    break
                time.sleep(0.05)
                continue
            for component in ready:
                pending.remove(component)
                try:
                    raw, start = record(args.platform, args.device, output / component, runner, timelines.get(component))
                    recorded.append((component, raw, start))
                except UnusableRecording as error:
                    errors = cadence_issues if component == CADENCE_PROBE else unusable
                    errors.append(f"{component}: {error}")
                except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as error:
                    errors = cadence_issues if component == CADENCE_PROBE else failures
                    errors.append(f"{component} recording: {error}")
        runner_exit = runner.wait(timeout=30)
        probe_failure = cadence_only_failure(junit, selected) if args.cadence_probe and runner_exit == 1 else None
        if probe_failure is not None:
            cadence_issues.append(f"Native cadence fixture: {probe_failure}")
        elif runner_exit:
            if args.platform == "android":
                transport_exit = android_transport_exit(junit, selected, failures)
            if transport_exit is not None:
                reason = ("ADB was offline during a native test command" if transport_exit == ANDROID_OFFLINE_EXIT
                          else "Native tests stopped without confirming an ADB transport failure")
                unusable.extend([reason, *failures])
                failures.clear()
            else:
                failures.append("Native gesture assertions failed")
    finally:
        try:
            if runner.poll() is None:
                runner.terminate()
                runner.wait(timeout=30)
            if args.platform == "ios":
                for case in selected:
                    ios_recorder_status(output / case).unlink(missing_ok=True)
        finally:
            if timelines:
                originals = {component: raw for component, raw, _ in recorded}
                for component, timeline in timelines.items():
                    timeline.finish(originals.get(component))

    report = [f"# Native motion · {args.platform}", "", f"Device: {args.device}",
              f"Source: `{revision(ROOT)}`", "", "| Case | Video | Frames | Input phases | Distinct changes | Measurements |",
              "| --- | --- | --- | --- | --- | --- |"]
    cadence_status = "Sampling unverified · no usable diagnostic recording"
    for component, raw, start in recorded:
        if component == CADENCE_PROBE:
            try:
                before, marked, count = diagnose_recording(raw)
                cadence_status = f"Passed · {count} samples around the input interval {before:.3f}–{marked:.3f} s"
            except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
                cadence_issues.append(str(error))
            continue
        try:
            total, changes_by_case = frames(raw, start)
        except UnusableRecording as error:
            unusable.append(f"{component}: {error}")
            continue
        except (RuntimeError, OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
            failures.append(f"{component} frame analysis: {error}")
            continue
        for case, changes in sorted(changes_by_case.items()):
            measurements = "—"
            if case.startswith("switch-"):
                measurements = f"[Switch travel]({case}/switch-motion.csv)"
            elif case in ("sheet", "sheet-close"):
                measurements = f"[Sheet timing]({case}/sheet-timing.csv)"
            elif case == "carousel-last-edge":
                measurements = "[Last edge before](carousel-last-edge/before.png) · [After](carousel-last-edge/settled.png)"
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
    if timelines:
        report += ["", "## Android SurfaceFlinger FrameTimeline"]
        for component, timeline in timelines.items():
            report += ["", f"### {component}", "", timeline.status(), ""]
            report.extend(f"- [{name}]({component}/{name})" for name in timeline.evidence)
    if args.cadence_probe:
        if cadence_issues:
            cadence_status = f"Sampling unverified · {'. '.join(cadence_issues)}"
        report += ["", "## Android recording cadence", "", cadence_status,
                   "This diagnostic measures the frame counter in its own recording."]
        region = next((output / CADENCE_PROBE).glob("region_*.png"), None)
        if region:
            report.append(f"- [Probe geometry]({CADENCE_PROBE}/{region.name})")
        for name, label in (("gesture.mp4", "Original video"), ("cadence-input.csv", "Input swatch and source PTS"),
                            ("cadence-counter.csv", "Decoded counter"), ("before.png", "Before"), ("settled.png", "After")):
            if (output / CADENCE_PROBE / name).is_file():
                report.append(f"- [{label}]({CADENCE_PROBE}/{name})")
        print(f"Android recording cadence: {cadence_status}", flush=True)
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


if __name__ == "__main__":
    if sys.argv[1:2] == ["--capture"]:
        platform, device, root, selected = json.loads(sys.argv[2])
        captures = []
        routes = {case.name: case for case in cases()}
        for key in selected:
            if key == CADENCE_PROBE:
                fixture = Case(key, "/frame-cadence", "Frame cadence", "frame-cadence-viewport", key)
                captures.append((fixture, "phone", "light", Path(root) / key / "settled.png"))
                continue
            component, state = CASES[key]
            route = routes[component]
            captures.append((Case(key, route.path, route.label, route.ready, state, True), "phone", "light",
                             Path(root) / key / "settled.png"))
        capture_native(platform, captures, device, motion=True,
                       junit=Path(root) / "native-test.xml" if platform == "android" else None)
    else:
        raise SystemExit(main())
