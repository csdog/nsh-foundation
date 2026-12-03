"""Capture and verify paired isolated Android Sheet closes on managed runners."""

import argparse
import csv
from hashlib import file_digest
from io import StringIO
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from PIL import Image

from android_sheet_close_timeline import CLOCK, LOG, TRACE, write_screenrecord_clock
from animation import SHA, compare, sheet_pose
from native_motion import STANDALONE_SHEET_CASES, comparable, frames, passing_motion_junit, sheet_checkpoints
from run import ROOT, revision


DEVICE = "emulator-5554"
RECEIPT = "sheet-close-proof.json"
SHEET = "sheet-close"
GROUP = Path("standalone-sheet/android")
FILES = (
    "capture-plan.json", "native-test.xml", "report.md",
    *(f"{SHEET}/{name}" for name in (
        "gesture.mp4", "ready.png", "display.png", "before.png", "closing.png", "settled.png",
        "frame-times.csv", "gesture-events.csv", "sheet-timing.csv", "host-pid.txt", TRACE, CLOCK, LOG,
    )),
)
BOOT_ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
LAYER = re.compile(r"(?:TX - )?com\.longbridge\.nsh\.host/com\.longbridge\.nsh\.DevActivity#[0-9]+")


def capture_files(folder):
    result = {}
    for name in FILES:
        path = folder / name
        if path.is_file():
            with path.open("rb") as file:
                result[name] = file_digest(file, "sha256").hexdigest()
    return result


def guest_command(*args):
    return subprocess.check_output(["adb", "-s", DEVICE, *args], timeout=8, text=True).strip()


def device_identity():
    launcher = subprocess.check_output(
        ["bash", "scripts/ui-baseline/boot-android.sh", "--owner"], cwd=ROOT, timeout=8, text=True,
    ).strip()
    name = guest_command("emu", "avd", "name").splitlines()
    boot_id = guest_command("shell", "cat", "/proc/sys/kernel/random/boot_id")
    sdk = guest_command("shell", "getprop", "ro.build.version.sdk")
    booted = guest_command("shell", "getprop", "sys.boot_completed")
    fingerprint = guest_command("shell", "getprop", "ro.build.fingerprint")
    if (not re.fullmatch(r"[1-9][0-9]* [0-9]+", launcher) or name != ["nsh-baseline", "OK"]
            or BOOT_ID.fullmatch(boot_id) is None or sdk != "35" or booted != "1" or not fingerprint):
        raise ValueError("Expected the managed, booted Android API 35 emulator and an owned launcher")
    return {"launcher": launcher, "boot_id": boot_id, "sdk": sdk, "fingerprint": fingerprint}


def capture(output, source, baseline, trial, run):
    if revision(ROOT) != source or revision(ROOT.parent / "baselines") != baseline:
        raise ValueError("Source checkout or approved baseline differs from the dispatch pin")
    folder = output / GROUP
    folder.mkdir(parents=True, exist_ok=False)
    before = device_identity()
    result = subprocess.run([
        sys.executable, "-B", str(Path(__file__).with_name("native_motion.py")),
        "--platform", "android", "--device", DEVICE, "--case", SHEET,
        "--standalone-sheet", "--android-sheet-close-timeline", "--output", str(output),
    ], cwd=ROOT, check=False)
    receipt = {"source": source, "baseline": baseline, "trial": trial, "run": run, "before": before,
               "exit_code": result.returncode, "files": capture_files(folder)}
    try:
        receipt["after"] = device_identity()
    finally:
        (folder / RECEIPT).write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    if receipt["after"] != before:
        raise ValueError("Android boot or launcher owner changed during capture")
    return result.returncode


def recorded_pose(folder, output):
    streams = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
        "stream=codec_name,width,height", "-of", "json", str(folder / "gesture.mp4"),
    ], timeout=15))["streams"]
    if streams != [{"codec_name": "h264", "width": 1080, "height": 2400}]:
        raise ValueError("Expected a full 1080×2400 H.264 screenrecord stream")
    for phase in ("before", "settled"):
        with Image.open(folder / f"{phase}.png") as image:
            if image.size != (1080, 2400):
                raise ValueError("Expected original 1080×2400 Sheet endpoints")
    count, changes = frames(folder / "gesture.mp4", 0, "android")
    timing = (folder / "sheet-timing.csv").read_bytes()
    rows = {row["phase"]: row for row in csv.DictReader(StringIO(timing.decode()))}
    selected = int(Path(rows["closing"]["video_frame"]).stem)
    stable = int(Path(rows["stable"]["video_frame"]).stem)
    paths = sorted((folder / "frames").glob("*.png"))
    begin, end, _, _, _, _ = sheet_checkpoints(folder, [comparable(path) for path in paths], "closing")
    with Image.open(paths[begin]) as opened, Image.open(paths[end]) as closed, Image.open(paths[selected - 1]) as moving:
        width = opened.width
        dark, solid, rest = sheet_pose(opened, width // 5)
        light, _, closed_edge = sheet_pose(closed, width // 5)
        shade, panel, edge = sheet_pose(moving, width // 5)
    if light <= dark:
        raise ValueError("Sheet backdrop did not fade during close")
    progress = (shade - dark) / (light - dark)
    if (changes[SHEET] < 2 or rest is None or closed_edge is not None or edge is None
            or not 0.05 <= progress <= 0.25 or not rest + 2 <= edge < width // 2
            or not shade + 5 <= panel < solid):
        raise ValueError("The checkpoint lacks the expected early moving and fading panel")
    output.write_bytes(timing)
    return selected, stable, rows["closing"]["presentation_seconds"], count, progress


def target_presents(processor, trace, start, end, guard, host_pid):
    sql = f"""
SELECT DISTINCT 'present' AS kind, display.display_frame_token AS token,
       process.pid AS pid, surface.layer_name AS label, display.ts + display.dur AS value
FROM actual_frame_timeline_slice AS display
JOIN actual_frame_timeline_slice AS surface ON surface.display_frame_token = display.display_frame_token
JOIN process ON process.upid = surface.upid
WHERE display.surface_frame_token IS NULL AND display.dur > 0
  AND surface.surface_frame_token IS NOT NULL
  AND display.present_type IN ('On-time Present', 'Early Present', 'Late Present')
  AND surface.present_type IN ('On-time Present', 'Early Present', 'Late Present')
  AND surface.layer_name GLOB '*com.longbridge.nsh.host/com.longbridge.nsh.DevActivity#*'
  AND display.ts + display.dur BETWEEN {start - guard} AND {end + guard}
UNION ALL
SELECT 'trace-health', 0, 0, name, value FROM stats WHERE value > 0
AND (severity IN ('error', 'data_loss') OR name LIKE '%loss%' OR name LIKE '%overwrite%' OR name LIKE '%discard%')
ORDER BY value;
"""
    rows = list(csv.DictReader(StringIO(subprocess.check_output(
        [str(processor), "-Q", sql, str(trace)], text=True, timeout=30,
    ))))
    if any(row["kind"] != "present" for row in rows):
        raise ValueError("FrameTimeline reports errors or dropped trace data")
    owners = {(int(row["pid"]), row["label"]) for row in rows}
    if len(owners) != 1 or any(pid != host_pid or not LAYER.fullmatch(layer) for pid, layer in owners):
        raise ValueError("Expected one FrameTimeline DevActivity layer for the live guest PID")
    matched = []
    for point in (start, end):
        near = [row for row in rows if abs(int(row["value"]) - point) <= guard]
        if len(near) != 1:
            raise ValueError("Expected a unique actual target-layer present for each original checkpoint")
        row, = near
        matched.append({"pid": int(row["pid"]), "layer": row["label"], "token": int(row["token"]),
                        "present_ns": int(row["value"]), "delta_ns": int(row["value"]) - point})
    if matched[0]["token"] == matched[1]["token"]:
        raise ValueError("The checkpoints share one actual display token")
    return matched


def verify_trial(artifact, trial, source, baseline, run, processor, report):
    root = artifact / GROUP
    receipt = json.loads((root / RECEIPT).read_text())
    if tuple(receipt[k] for k in ("trial", "source", "baseline", "run", "exit_code")) != (
        trial, source, baseline, run, 0
    ):
        raise ValueError(f"{trial}: capture identity or native status does not match")
    before = receipt["before"]
    if (receipt["after"] != before or before["sdk"] != "35" or not before["fingerprint"]
            or not BOOT_ID.fullmatch(before["boot_id"])
            or not re.fullmatch(r"[1-9][0-9]* [0-9]+", before["launcher"])):
        raise ValueError(f"{trial}: guest boot or emulator launcher provenance is incomplete")
    if set(receipt["files"]) != set(FILES) or receipt["files"] != capture_files(root):
        raise ValueError(f"{trial}: original files are missing or fail their capture hash")
    plan = {"source": source, "fixture": "sheet-motion", "platform": "android", "device": DEVICE,
            "theme": "light", "cases": {SHEET: STANDALONE_SHEET_CASES[SHEET][1]}}
    if json.loads((root / "capture-plan.json").read_text()) != plan:
        raise ValueError(f"{trial}: original capture did not use the isolated Android Sheet fixture")
    if not passing_motion_junit(root / "native-test.xml", [SHEET]):
        raise ValueError(f"{trial}: expected exactly one passing native Android Sheet close")
    capture_folder = root / SHEET
    with TemporaryDirectory() as workspace:
        staged = Path(workspace) / SHEET
        staged.mkdir()
        for name in ("gesture.mp4", "before.png", "settled.png"):
            (staged / name).symlink_to(capture_folder.resolve() / name)
        selected, stable, pts, count, progress = recorded_pose(staged, report / f"{trial}-timing.csv")
        for name in ("frame-times.csv", "sheet-timing.csv"):
            if (staged / name).read_bytes() != (capture_folder / name).read_bytes():
                raise ValueError(f"{trial}: {name} differs from the raw replay")
        with Image.open(staged / "closing.png") as replay, Image.open(capture_folder / "closing.png") as checkpoint:
            if replay.size != checkpoint.size or replay.convert("RGB").tobytes() != checkpoint.convert("RGB").tobytes():
                raise ValueError(f"{trial}: closing checkpoint pixels differ from the raw replay")
        clock_file = report / f"{trial}-clock.csv"
        time_base, clock = write_screenrecord_clock(staged / "gesture.mp4", clock_file)
        if clock_file.read_bytes() != (capture_folder / CLOCK).read_bytes():
            raise ValueError(f"{trial}: embedded screenrecord clock differs from the receipt")
    if not 1 <= selected < stable <= len(clock) == count:
        raise ValueError(f"{trial}: invalid original video interval")
    if f"{float(time_base * clock[selected - 1][0]):.6f}" != pts:
        raise ValueError(f"{trial}: selected checkpoint lacks an exact original MP4 PTS")
    start, end = clock[selected - 1][1], clock[stable - 1][1]
    guard = 10_000_000
    if end - start <= 2 * guard:
        raise ValueError(f"{trial}: original interval is too short to identify two distinct presents")
    host_pid = int((capture_folder / "host-pid.txt").read_text())
    presents = target_presents(processor, capture_folder / TRACE, start, end, guard, host_pid)
    proof = {"trial": trial, "source": source, "baseline": baseline, "device": before,
             "fixture": plan["fixture"],
             "selected": selected, "stable": stable, "original_pts": pts, "decoded_frames": count,
             "backdrop_progress": progress, "clock_interval_ns": [start, end], "presents": presents}
    (report / f"{trial}-proof.json").write_text(json.dumps(proof, indent=2) + "\n")
    return proof


def verify_pair(first, repeat, output, source, baseline, run, processor):
    output.mkdir(parents=True, exist_ok=True)
    a = verify_trial(first, "first", source, baseline, run, processor, output)
    b = verify_trial(repeat, "repeat", source, baseline, run, processor, output)
    if (a["device"]["boot_id"] == b["device"]["boot_id"]
            or a["device"]["fingerprint"] != b["device"]["fingerprint"]):
        raise ValueError("Pair requires separate guest boots and the same Android image")
    first, repeat = first / GROUP, repeat / GROUP
    for phase in ("before", "settled"):
        if (first / SHEET / f"{phase}.png").read_bytes() != (repeat / SHEET / f"{phase}.png").read_bytes():
            raise ValueError(f"The original {phase} endpoints differ between these captures")
    return compare("android", SHEET, first, repeat, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("capture", "verify"))
    parser.add_argument("--source", required=True)
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--run", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--trial", choices=("first", "repeat"))
    for path in ("first", "repeat", "trace-processor"):
        parser.add_argument(f"--{path}", type=Path)
    args = parser.parse_args()
    if (not all(SHA.fullmatch(value) for value in (args.source, args.baseline))
            or not re.fullmatch(r"[0-9]+:[0-9]+", args.run)):
        parser.error("Expected pinned source and baseline revisions and a workflow run and attempt")
    try:
        if args.mode == "capture" and args.trial:
            return capture(args.output.resolve(), args.source, args.baseline, args.trial, args.run)
        if args.mode == "verify" and all((args.first, args.repeat, args.trace_processor)):
            if revision(ROOT) != args.source:
                raise ValueError("Comparison checkout differs from the dispatch source")
            return verify_pair(args.first, args.repeat, args.output, args.source,
                               args.baseline, args.run, args.trace_processor.resolve())
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError) as error:
        parser.exit(2, f"{error}\n")
    parser.error("Capture requires a trial; verification requires both capture paths and Trace Processor")


if __name__ == "__main__":
    raise SystemExit(main())
