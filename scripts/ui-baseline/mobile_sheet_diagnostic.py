"""Capture a manual, non-publishing mobile Sheet diagnostic in one native build."""

import argparse
from decimal import Decimal
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
from tempfile import mkdtemp
import time

from native_motion import ios_recorder_status, record, original_video_samples
from run import Case, ROOT, capture_native, revision


MODES = ("ordinary", "reverse", "reduced")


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
            raw, _ = record(platform, device, folder, runner)
            results[MODES[index]] = analyze_timestamps(raw)
        if runner.wait(timeout=30) != 0:
            failures.append("Native assertions failed. See native-test.xml and native-test.log.")
    except (OSError, RuntimeError, ValueError, ArithmeticError, KeyError, subprocess.SubprocessError) as error:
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
