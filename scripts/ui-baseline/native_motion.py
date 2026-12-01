"""Record native animations on Android and iOS."""

import argparse
import csv
from io import BytesIO
import json
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time

from PIL import Image, ImageChops

from animation import component_list
from run import Case, ROOT, capture_native, cases, revision


GESTURES = {
    "drawer": "drawer-swipe-dismissed",
    "carousel": "carousel-swipe-next",
    "sheet": "sheet-mobile-motion",
}
PHASES = ("before", "held", "opening", "released", "settled")
SCREEN_MATCH_LIMIT = 12
RETRYABLE_CAPTURE_EXIT = 75


class UnusableRecording(RuntimeError):
    """The recorder could not see the app, independent of gesture behavior."""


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


def sheet_opening(folder, names, decoded, samples):
    if len(decoded) < 3:
        raise RuntimeError("Sheet opening requires at least three recorded frames")
    before = comparable(folder / "before.png")
    settled = comparable(folder / "settled.png")
    require_visible(before, decoded[:-2], "before opening the sheet")
    begin = min(range(len(decoded) - 2), key=lambda i: distance(before, decoded[i]))
    require_visible(settled, decoded[begin + 2:], "after opening the sheet")
    end = min(range(begin + 2, len(decoded)), key=lambda i: distance(settled, decoded[i]))
    start, finish = decoded[begin], decoded[end]
    total = distance(start, finish)
    if total < start.width * start.height:
        raise RuntimeError("Sheet opening did not change enough of the recorded screen")
    candidates = []
    for i in range(begin + 1, end):
        earlier, later = distance(start, decoded[i]), distance(finish, decoded[i])
        if min(earlier, later) >= total * 0.10:
            candidates.append((abs(earlier - later) + abs(earlier + later - total), i))
    if not candidates:
        raise RuntimeError("Sheet opening is missing an intermediate frame")
    _, middle = min(candidates)
    onset = next(i for i in range(begin + 1, middle + 1) if distance(start, decoded[i]) >= total * 0.10)
    stable = next(i for i in range(middle + 1, end + 1) if distance(finish, decoded[i]) <= total * 0.05)
    shutil.copyfile(names[middle], folder / "opening.png")
    with (folder / "sheet-timing.csv").open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(("phase", "video_frame", "presentation_seconds"))
        for phase, i in (("closed", begin), ("onset", onset), ("opening", middle), ("stable", stable)):
            writer.writerow((phase, names[i].name, samples[i]["best_effort_timestamp_time"]))
    duration = float(samples[stable]["best_effort_timestamp_time"]) - float(samples[onset]["best_effort_timestamp_time"])
    if duration > 0.75:
        raise RuntimeError(f"Sheet took {duration * 1000:.0f} ms to settle after motion began")
    return distinct_changes(decoded[onset - 1:stable + 1])


def record(platform, device, folder, capture):
    raw = folder / ("gesture.mov" if platform == "ios" else "gesture.mp4")
    raw.unlink(missing_ok=True)
    remote = f"/sdcard/nsh-baseline-{capture.pid}-{folder.name}.mp4"
    adb = ["adb", "-s", device]
    folder.mkdir(parents=True, exist_ok=True)
    if platform == "android":
        display = subprocess.check_output([*adb, "exec-out", "screencap", "-p"], timeout=5)
        (folder / "display.png").write_bytes(display)
        require_visible(comparable(folder / "ready.png"), [comparable(BytesIO(display))], "ready")
    start = time.time()
    if platform == "ios":
        recorder = subprocess.Popen(["xcrun", "simctl", "io", device, "recordVideo", "--codec=h264", str(raw)])
    else:
        recorder = subprocess.Popen(
            [*adb, "shell", f"echo $$; exec screenrecord --time-limit 40 {remote}"],
            stdout=subprocess.PIPE, text=True,
        )
    pid = None
    try:
        pid = int(recorder.stdout.readline()) if platform == "android" else None
        settled = folder / "settled.png"
        deadline = time.monotonic() + (60 if platform == "ios" else 40)
        while not settled.is_file() and capture.poll() is None and time.monotonic() < deadline:
            if recorder.poll() is not None:
                raise RuntimeError("Simulator recording ended before the gesture settled")
            time.sleep(0.05)
    finally:
        if recorder.poll() is None:
            if platform == "ios":
                recorder.send_signal(signal.SIGINT)
            elif pid is not None:
                subprocess.run([*adb, "shell", "kill", "-2", str(pid)], check=False)
            else:
                recorder.terminate()
        try:
            recorder.wait(timeout=15)
        except subprocess.TimeoutExpired:
            recorder.kill()
            recorder.wait()
            raise
    if platform == "android":
        subprocess.run([*adb, "pull", remote, str(raw)], check=True)
        subprocess.run([*adb, "shell", "rm", remote], check=True)
    if not settled.is_file():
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
    if folder.name == "sheet":
        return len(names), sheet_opening(folder, names, decoded, samples)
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

    return len(names), distinct_changes(selected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", required=True, choices=("android", "ios"))
    parser.add_argument("--device", required=True)
    parser.add_argument("--case", type=lambda value: component_list(value, GESTURES))
    parser.add_argument("--output", type=Path, default=ROOT / "target/ui-motion")
    args = parser.parse_args()
    output = args.output.resolve() / args.platform
    output.mkdir(parents=True, exist_ok=True)

    components = args.case or GESTURES.keys()
    for component in components:
        folder = output / component
        folder.mkdir(exist_ok=True)
        for phase in (*PHASES, "ready"):
            (folder / f"{phase}.png").unlink(missing_ok=True)

    # Run separately so a simulator recording can start after the native test app is ready
    # without recording a cold build or the previous test.
    runner = subprocess.Popen([
        sys.executable, str(Path(__file__).resolve()), "--capture",
        json.dumps([args.platform, args.device, str(output), list(components)]),
    ], cwd=ROOT)
    recorded = []
    failures = []
    unusable = []
    try:
        pending = set(components)
        while pending:
            ready = sorted(component for component in pending if (output / component / "ready.png").is_file())
            if not ready:
                if runner.poll() is not None:
                    failures.extend(f"{component} never reached its input checkpoint" for component in sorted(pending))
                    break
                time.sleep(0.05)
                continue
            for component in ready:
                pending.remove(component)
                try:
                    raw, start = record(args.platform, args.device, output / component, runner)
                    recorded.append((component, raw, start))
                except UnusableRecording as error:
                    unusable.append(f"{component}: {error}")
                except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as error:
                    failures.append(f"{component} recording: {error}")
        if runner.wait(timeout=30):
            failures.append("Native gesture assertions failed")
    finally:
        if runner.poll() is None:
            runner.terminate()
            runner.wait(timeout=30)

    report = [f"# Native gesture motion · {args.platform}", "", f"Device: {args.device}",
              f"Source: `{revision(ROOT)}`", "", "| Gesture | Video | Frames | Input phases | Distinct changes |",
              "| --- | --- | --- | --- | --- |"]
    for component, raw, start in recorded:
        try:
            total, changes = frames(raw, start)
        except UnusableRecording as error:
            unusable.append(f"{component}: {error}")
            continue
        except (RuntimeError, OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
            failures.append(f"{component} frame analysis: {error}")
            continue
        report.append(f"| {component} | [Video]({component}/{raw.name}) | "
                      f"[{total} timestamped frames]({component}/frame-times.csv) | "
                      f"[Host phase timestamps]({component}/gesture-events.csv) | {changes} |")
        if changes < 2:
            failures.append(f"{component} has fewer than two distinct intermediate changes")
    report += ["", "Review the recording from the before checkpoint through release and settlement.",
               "Frame CSV times are video presentation timestamps. Phase CSV times are host observations.",
               "Android exposes the continuous input in the recording. iOS also records a held screenshot.",
               "Sheet opening is selected from the recorded frames between the closed and open references. "
               "See `sheet/sheet-timing.csv` for the selected presentation times when that case is recorded."]
    if failures:
        report += ["", "## Failures", "", *[f"- {failure}" for failure in failures]]
        print("\n".join(failures), file=sys.stderr)
    if unusable:
        report += ["", "## Recording infrastructure failures", "", *[f"- {failure}" for failure in unusable]]
        print("\n".join(unusable), file=sys.stderr)
    (output / "report.md").write_text("\n".join(report) + "\n")
    return 1 if failures else RETRYABLE_CAPTURE_EXIT if unusable else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--capture"]:
        platform, device, root, components = json.loads(sys.argv[2])
        captures = []
        for component in components:
            route = next(case for case in cases() if case.component == component)
            state = GESTURES[component]
            captures.append((Case(state, route.path, route.label, route.ready, state, True), "phone", "light",
                             Path(root) / component / "settled.png"))
        capture_native(platform, captures, device, motion=True)
    else:
        raise SystemExit(main())
