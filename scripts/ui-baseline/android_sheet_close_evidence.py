"""Replay an Android Sheet close recording without changing its baseline checkpoints."""

import argparse
import csv
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory, mkdtemp

from PIL import Image

from android_frame_timeline import (
    ATTEMPT_PREFIX, CLOCK, DIAGNOSTIC_ERRORS, MANIFEST, TRACE, read_attempt_manifest, write_screenrecord_clock,
)
from animation import sheet_pose
from native_motion import UnusableRecording, frames


SHEET_CLOSING_POSES = "sheet-closing-poses.csv"


def android_sheet_closing_frame(folder, names, samples, begin, end, candidates):
    with Image.open(names[begin]) as opened, Image.open(names[end]) as closed:
        width = opened.width
        dark, solid_panel, rest_edge = sheet_pose(opened, width // 5)
        light, _, closed_edge = sheet_pose(closed, width // 5)
    if rest_edge is None or closed_edge is not None or light <= dark:
        raise RuntimeError("Android Sheet closing requires measurable open and closed endpoints")

    poses = []
    with (folder / SHEET_CLOSING_POSES).open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(("video_frame", "presentation_seconds", "backdrop_progress", "panel_edge", "eligible"))
        for index in candidates:
            with Image.open(names[index]) as frame:
                shade, panel, edge = sheet_pose(frame, width // 5)
            progress = (shade - dark) / (light - dark)
            eligible = (0.05 <= progress <= 0.25 and edge is not None
                        and rest_edge + 2 <= edge < width // 2 and shade + 5 <= panel < solid_panel)
            writer.writerow((names[index].name, samples[index]["best_effort_timestamp_time"],
                             f"{progress:.6f}", edge, int(eligible)))
            if eligible:
                # This early pose remains visible in two independent captures under the existing pixel gate.
                poses.append((abs(progress - 0.15), edge - rest_edge, index))
    if not poses:
        raise RuntimeError("Android Sheet closing did not record an early moving and fading panel")
    return min(poses)[-1]


def replay_pose(capture, output):
    required = ("gesture.mp4", "before.png", "settled.png")
    missing = [name for name in required if not (capture / name).is_file()]
    if missing:
        return {"status": "unavailable", "reason": "Missing original input: " + ", ".join(missing)}
    with TemporaryDirectory(prefix="nsh-sheet-close-") as staging:
        folder = Path(staging) / "sheet-close"
        folder.mkdir()
        for name in required:
            source = capture / name
            (folder / name).symlink_to(source)
        try:
            count, changes = frames(folder / "gesture.mp4", 0, "android",
                                    closing_selector=android_sheet_closing_frame)
        except (UnusableRecording, RuntimeError, OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
            pose = {"status": "unavailable", "reason": str(error)}
        else:
            with (folder / "sheet-timing.csv").open(newline="") as file:
                chosen = next(row for row in csv.DictReader(file) if row["phase"] == "closing")
            shutil.copyfile(folder / "closing.png", output / "early-frame.png")
            shutil.copyfile(folder / "sheet-timing.csv", output / "pose-timing.csv")
            pose = {"status": "observed", "frame": chosen["video_frame"],
                    "presentation_seconds": chosen["presentation_seconds"],
                    "video_frames": count, "changes": changes["sheet-close"]}
        for name in ("frame-times.csv", SHEET_CLOSING_POSES):
            if (folder / name).is_file():
                shutil.copyfile(folder / name, output / name)
    return pose


def capture_provenance(capture, timeline):
    if not (capture / MANIFEST).is_file():
        if capture.parent.name.startswith(ATTEMPT_PREFIX):
            raise ValueError("No manifest for this opt-in Sheet close capture")
        return {"status": "legacy-unverified", "reason": "No capture manifest binds the supplied files"}, timeline
    manifest = read_attempt_manifest(capture)
    bound_trace = (capture / TRACE).resolve() if TRACE in manifest["files"] else None
    if timeline is not None and timeline != bound_trace:
        raise ValueError("The supplied trace is outside this capture manifest")
    return {key: manifest[key] for key in ("attempt_id", "source_sha")} | {"status": "manifest-verified"}, bound_trace


def inspect_capture(capture, timeline, output):
    try:
        provenance, timeline = capture_provenance(capture, timeline)
    except (OSError, ValueError) as error:
        unavailable = {"status": "unavailable", "reason": str(error)}
        return dict.fromkeys(("provenance", "early_pose", "screenrecord_clock", "frame_timeline"), unavailable)

    raw = capture / "gesture.mp4"
    clock = {"status": "unavailable", "reason": "No original screenrecord MP4"}
    if raw.is_file():
        try:
            write_screenrecord_clock(raw, output / CLOCK)
        except DIAGNOSTIC_ERRORS as error:
            clock = {"status": "unavailable", "reason": str(error)}
        else:
            clock = {"status": "matched", "file": CLOCK}

    if timeline is not None and timeline.is_file() and timeline.stat().st_size:
        trace = {"status": "retained-unverified", "file": str(timeline),
                 "reason": "Match actual presents from the Native Shell layer to the device clock before attribution"}
    else:
        trace = {"status": "unavailable", "reason": "No nonempty same-capture FrameTimeline supplied"}
    return {"provenance": provenance, "early_pose": replay_pose(capture, output),
            "screenrecord_clock": clock, "frame_timeline": trace}


def replay(capture, timeline, output):
    report = {"capture": str(capture), **inspect_capture(capture, timeline, output)}
    path = output / "evidence.json"
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, help="Android sheet-close artifact folder")
    parser.add_argument("--timeline", type=Path, help="Trace supplied manually for a legacy archive")
    parser.add_argument("--output", type=Path, required=True, help="Parent folder for a fresh replay report")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    output = Path(mkdtemp(prefix="sheet-close-replay-", dir=args.output))
    timeline = args.timeline.resolve() if args.timeline is not None else None
    replay(args.capture.resolve(), timeline, output)


if __name__ == "__main__":
    main()
