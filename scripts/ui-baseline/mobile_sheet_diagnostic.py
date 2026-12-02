"""Capture a manual, non-publishing mobile Sheet diagnostic in one native build."""

import argparse
from decimal import Decimal
from io import BytesIO
import json
import os
from pathlib import Path
import re
import select
from shlex import join, quote
import signal
import subprocess
import sys
from tempfile import mkdtemp
import time
from uuid import uuid4

from native_motion import (
    comparable, ios_recorder_status, original_video_samples, record, require_visible, wait_for_recording_end,
)
from run import Case, ROOT, capture_native, revision


MODES = ("ordinary", "reverse", "reduced")
CAPTURE_ERRORS = (OSError, RuntimeError, ValueError, ArithmeticError, KeyError, subprocess.SubprocessError)


def native_cases(output):
    return [(Case(f"sheet-diagnostic-{mode}", "/docs/components/sheet", "Sheet",
                  "sheet-diagnostic-trigger", f"sheet-diagnostic-{mode}"), "phone", "light",
             output / f"sheet-diagnostic-{mode}" / "settled.png") for mode in MODES]


def wait_ready(folder, runner, seconds):
    deadline = time.monotonic() + seconds
    while not (folder / "ready.png").is_file():
        if runner.poll() is not None or time.monotonic() >= deadline:
            raise RuntimeError(f"Native fixture did not reach ready for {folder.name}")
        time.sleep(0.05)


def analyze_timestamps(raw):
    samples = original_video_samples(raw, timeout=15, include_pts=True)
    raw.with_name("original-pts.json").write_text(json.dumps(samples, indent=2) + "\n")
    pts = [Decimal(sample["pts_time"]) for sample in samples]
    if (len(pts) < 3 or not all(value.is_finite() for value in pts)
            or any(a >= b for a, b in zip(pts, pts[1:]))
            or pts != [Decimal(sample["best_effort_timestamp_time"]) for sample in samples]):
        raise ValueError("Video lacks matching original, finite, ordered presentation timestamps")
    return {"frames": len(pts), "largest_clip_gap_ms": float(max(b - a for a, b in zip(pts, pts[1:])) * 1000)}


def read_pid(stream, *, clock=time.monotonic):
    # Match the bounded PID handshake from the Drawer diagnostic (e61d66a).
    deadline = clock() + 5
    line = b""
    while b"\n" not in line and len(line) < 12:
        remaining = deadline - clock()
        if remaining <= 0 or not select.select([stream], [], [], remaining)[0]:
            raise RuntimeError("Android Sheet recorder did not report a complete PID within five seconds")
        fragment = os.read(stream.fileno(), 12 - len(line))
        if not fragment:
            break
        line += fragment
    match = re.fullmatch(rb"([0-9]{1,10})\r?\n", line)
    if match is None or not 1 < int(match[1]) < 1 << 31:
        raise RuntimeError("Android Sheet recorder did not report a safe PID")
    return int(match[1])


def stop_command(pid, command):
    if type(pid) is not int or not 1 < pid < 1 << 31:
        raise ValueError("Unsafe Android Sheet recorder PID")
    # Keep the original argv check, including the unique path for this case.
    expected = quote("\n".join(command))
    return (f"expected={expected}; "
            f"actual=$(tr '\\000' '\\n' < /proc/{pid}/cmdline) || exit 1; "
            'if [ "$actual" != "$expected" ] && [ "$actual" != "/system/bin/$expected" ]; then '
            'echo "Sheet recorder PID did not match the original command" >&2; exit 1; fi; '
            f"kill -2 {pid}")


def record_android(device, folder, capture):
    adb = ["adb", "-s", device]
    raw, settled = folder / "gesture.mp4", folder / "settled.png"
    partial = raw.with_suffix(".mp4.partial")
    remote = f"/sdcard/nsh-sheet-diagnostic-{uuid4().hex}.mp4"
    command = ["screenrecord", "--time-limit", "40", remote]
    failures = []
    with (folder / "recorder-adb.log").open("wb") as log:
        display = subprocess.check_output([*adb, "exec-out", "screencap", "-p"], stderr=log, timeout=5)
        (folder / "display.png").write_bytes(display)
        require_visible(comparable(folder / "ready.png"), [comparable(BytesIO(display))], "ready")
        recorder = subprocess.Popen([*adb, "shell", f"echo $$; exec {join(command)} >&2"],
                                    stdout=subprocess.PIPE, stderr=log, bufsize=0)
        pid = None
        try:
            pid = read_pid(recorder.stdout)
            wait_for_recording_end(recorder, capture, settled, 40)
            if not settled.is_file():
                raise RuntimeError("Android Sheet never produced a settled window PNG")
        except CAPTURE_ERRORS as error:
            failures.append(str(error))
        finally:
            try:
                if recorder.poll() is not None:
                    failures.append("Android Sheet recorder ended before the intentional stop")
                elif pid is not None:
                    subprocess.run([*adb, "shell", stop_command(pid, command)], check=True,
                                   stdout=log, stderr=log, timeout=5)
                else:
                    recorder.terminate()
            except CAPTURE_ERRORS as error:
                failures.append(f"Could not stop the owned Sheet recorder ({error})")
            try:
                if recorder.wait(timeout=12) != 0:
                    failures.append("Android Sheet recorder did not exit cleanly")
            except CAPTURE_ERRORS as error:
                failures.append(f"Android Sheet recorder did not finalize ({error})")
                try:
                    recorder.kill()
                    recorder.wait(timeout=2)
                except CAPTURE_ERRORS as cleanup_error:
                    failures.append(f"Could not reap the recorder client ({cleanup_error})")
            finally:
                recorder.stdout.close()

        # A timeout may have left a partial local download. Keep it separately.
        try:
            subprocess.run([*adb, "pull", remote, str(partial)], check=True, stdout=log, stderr=log, timeout=10)
            if not partial.is_file() or not partial.stat().st_size:
                raise RuntimeError("No original Android Sheet MP4 was available")
            partial.replace(raw)
            if not failures:
                subprocess.run([*adb, "shell", "rm", remote], check=True, stdout=log, stderr=log, timeout=2)
        except CAPTURE_ERRORS as error:
            failures.append(f"Could not archive the Sheet recording ({error})")
    if failures:
        raise RuntimeError("; ".join(failures))
    return raw


def capture(platform, device, output):
    folders = [item[3].parent for item in native_cases(output)]
    statuses = [ios_recorder_status(folder) for folder in folders] if platform == "ios" else []
    for folder in folders:
        folder.mkdir()
    for status in statuses:
        status.unlink(missing_ok=True)
    results, failures = {}, []
    runner = None
    try:
        with (output / "native-test.log").open("wb") as log:
            runner = subprocess.Popen([
                sys.executable, str(Path(__file__).resolve()), "--native-child", "--platform", platform,
                "--device", device, "--output", str(output),
            ], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        for index, folder in enumerate(folders):
            wait_ready(folder, runner, 48 * 60 if index == 0 else 45)
            if platform == "android":
                try:
                    raw = record_android(device, folder, runner)
                except CAPTURE_ERRORS:
                    raw = folder / "gesture.mp4"
                    if raw.is_file():
                        try:
                            results[MODES[index]] = analyze_timestamps(raw)
                        except CAPTURE_ERRORS as error:
                            failures.append(f"Could not read retained original PTS ({error})")
                    raise
            else:
                raw, _ = record(platform, device, folder, runner)
            results[MODES[index]] = analyze_timestamps(raw)
        if runner.wait(timeout=30) != 0:
            failures.append("Native assertions failed. See native-test.xml and native-test.log.")
    except CAPTURE_ERRORS as error:
        failures.append(str(error))
    finally:
        try:
            if runner is not None and runner.poll() is None:
                os.killpg(runner.pid, signal.SIGTERM)
                try:
                    runner.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(runner.pid, signal.SIGKILL)
                    runner.wait(timeout=5)
        except (OSError, subprocess.SubprocessError) as error:
            failures.append(f"Native capture cleanup failed ({error})")
        for status in statuses:
            status.unlink(missing_ok=True)
    report = {
        "source": revision(ROOT), "platform": platform, "device": device,
        "capture_status": "failed" if failures else "captured", "motion_status": "unverified",
        "reason": "Requires proof of visible marker, ordinary moving poses and original cadence at both inputs.",
        "video": results, "failures": failures,
    }
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(output / "report.json")
    return int(bool(failures))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", choices=("android", "ios"), required=True)
    parser.add_argument("--device", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--native-child", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    output = args.output.resolve()
    if args.native_child:
        capture_native(args.platform, native_cases(output), args.device, motion=True, junit=output / "native-test.xml")
        return 0
    output.mkdir(exist_ok=True, parents=True)
    return capture(args.platform, args.device, Path(mkdtemp(prefix="sheet-diagnostic-", dir=output)))


if __name__ == "__main__":
    raise SystemExit(main())
