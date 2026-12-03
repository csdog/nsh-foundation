"""Capture an opening or closing checkpoint from the owned full-client Windows Sheet stream."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from dataclasses import replace
from functools import partial
import gzip
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

from PIL import Image, ImageChops

from animation import TOLERANCE, WINDOWS_SHEET_CHECKPOINTS
from desktop_motion import select_middle
from index import write
from run import ROOT, capture_native, cases, revision
from windows_held_desktop import CLIENT_SIZE, held_desktop, verify_held_frame
from windows_owned_test import run_owned_native


PHASES = ("before", "open", "settled")


def check_frame(folder, phase, *, exact=False):
    info = json.loads((folder / f"{phase}-frame.json").read_text(encoding="utf-8"))
    width, height = info["width"], info["height"]
    x, y, client_width, client_height = info["crop"]
    if (min(width, height, client_width, client_height, info["qpc_hz"],
            info["frame_100ns"], info["receive_qpc"], info["pid"], info["hwnd"]) <= 0
            or min(x, y) < 0 or x + client_width > width or y + client_height > height):
        raise RuntimeError(f"Invalid compositor bounds or timestamp for {phase}")
    raw = (folder / f"{phase}-window.bgra").read_bytes()
    if len(raw) != width * height * 4:
        raise RuntimeError(f"Incomplete compositor frame for {phase}")
    window = Image.frombytes("RGB", (width, height), raw, "raw", "BGRX")
    client = window.crop((x, y, x + client_width, y + client_height))
    client.save(folder / f"{phase}-captured-client.png")
    with Image.open(folder / f"{phase}.png") as native:
        if client.size != native.size:
            raise RuntimeError(f"WGC client {client.size} differs from native {phase} {native.size}")
        red, green, blue = ImageChops.difference(client, native.convert("RGB")).split()
    maximum = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    if exact and maximum.getbbox() is not None:
        raise RuntimeError(f"WGC {phase} does not exactly match the original native endpoint")
    threshold, tolerance = TOLERANCE["windows"]
    changed = sum(maximum.histogram()[threshold + 1:]) / (client_width * client_height)
    if changed > tolerance:
        raise RuntimeError(f"WGC {phase} differs from native by {changed:.3%} (limit {tolerance:.1%})")
    return (info["pid"], info["hwnd"]), info["frame_100ns"], changed


def request_stream_frame(process, folder, phase):
    request = folder / f"{phase}-request"
    request.touch()
    deadline = time.monotonic() + 15
    try:
        while not (folder / f"{phase}-frame.json").is_file():
            if process.poll() is not None:
                raise RuntimeError(f"WGC stream ended before {phase}. Read wgc-stream.log.")
            if time.monotonic() >= deadline:
                raise RuntimeError(f"WGC stream timed out at {phase}")
            time.sleep(0.02)
    finally:
        request.unlink(missing_ok=True)


def acknowledgements_for(close_wait):
    prefix = "" if close_wait is None else f"{close_wait}-"
    return {phase: ROOT / ".nsh" / f"ui-motion-wgc-{prefix}{phase}.txt" for phase in PHASES}


def clear_acknowledgements(close_wait):
    for ack in acknowledgements_for(close_wait).values():
        ack.unlink(missing_ok=True)


def capture_trial(probe, folder, title, running, close_wait, following, display, owned_jobs, *, exact_endpoints=()):
    acknowledgements = acknowledgements_for(close_wait)
    rows, boundaries = [], []
    geometry = stream = None
    with (folder / "wgc-stream.log").open("wb") as log:
        try:
            for phase, ack in acknowledgements.items():
                while not (folder / f"{phase}.png").is_file():
                    if running.done() or any((other / "before.png").is_file() for other in following):
                        raise RuntimeError(f"Native Sheet did not produce {phase}.png")
                    time.sleep(0.05)
                observed = time.perf_counter_ns()
                try:
                    if stream is None:
                        stream = subprocess.Popen(
                            [str(probe), "--stream", title, str(folder), "--record-geometry", "--held-geometry"],
                            stdout=log, stderr=subprocess.STDOUT,
                        )
                    request_stream_frame(stream, folder, phase)
                    window, presented, difference = check_frame(folder, phase, exact=phase in exact_endpoints)
                    info = json.loads((folder / f"{phase}-frame.json").read_text(encoding="utf-8"))
                    geometry = verify_held_frame(info, display, geometry)
                    if len(owned_jobs) != 1 or not owned_jobs[0].owns_window(*window):
                        raise RuntimeError(f"WGC {phase} window is outside the owned native test Job")
                    if rows and (window != rows[-1][1] or presented <= rows[-1][2]):
                        raise RuntimeError(f"Unexpected compositor window or timestamp at {phase}")
                    rows.append((phase, window, presented, difference))
                except Exception:
                    boundaries.append((phase, observed, time.perf_counter_ns(), "failed", "", ""))
                    ack.write_text("failed", encoding="utf-8")
                    raise
                boundaries.append((phase, observed, time.perf_counter_ns(), "captured", *window))
                ack.write_text("captured", encoding="utf-8")
            if stream.wait(timeout=15):
                raise RuntimeError("WGC stream failed. Read wgc-stream.log.")
        finally:
            if stream is not None and stream.poll() is None:
                stream.kill()
                stream.wait(timeout=5)
            with (folder / "wgc-boundaries.csv").open("w", newline="", encoding="utf-8") as file:
                writer = csv.writer(file)
                writer.writerow(("phase", "marker_observed_qpc_ns", "acknowledgement_qpc_ns", "status",
                                 "owned_pid", "owned_hwnd"))
                writer.writerows(boundaries)
    return rows


def stream_checkpoints(folder, start, end, phase):
    info = json.loads((folder / f"{start}-frame.json").read_text(encoding="utf-8"))
    final = json.loads((folder / f"{end}-frame.json").read_text(encoding="utf-8"))
    width, height = info["width"], info["height"]
    x, y, w, h = info["crop"]
    with (folder / f"{phase}-pts.csv").open(newline="", encoding="utf-8") as file:
        rows = [(int(row["frame_100ns"]), int(row["raw_index"])) for row in csv.DictReader(file)]
    if (not rows or rows[0] != (info["frame_100ns"], 0) or rows[-1][0] != final["frame_100ns"]
            or any(t2 <= t1 or i2 not in (i1, i1 + 1) for (t1, i1), (t2, i2) in zip(rows, rows[1:]))):
        raise RuntimeError(f"Invalid WGC phase boundaries or frame order in {phase}")
    source = folder / f"{phase}-frames.bgra"
    stride = width * height * 4
    count = rows[-1][1] + 1
    if count > 32 or count * stride > 128 * 1024 * 1024 or source.stat().st_size != count * stride:
        raise RuntimeError(f"Missing or oversized WGC frame stream in {phase}")
    frames, times = [], []
    with source.open("rb") as file:
        for presented, index in rows:
            if index < len(frames):
                continue
            raw = file.read(stride)
            for boundary, reference in ((0, start), (count - 1, end)):
                if index == boundary and raw != (folder / f"{reference}-window.bgra").read_bytes():
                    raise RuntimeError(f"WGC raw boundary differs from validated {reference}")
            frame = Image.frombytes("RGB", (width, height), raw, "raw", "BGRX")
            frames.append(frame.crop((x, y, x + w, y + h)))
            times.append((presented - rows[0][0]) / 10_000_000)
    destination = folder / f"{phase}.png"
    index = select_middle(frames, times, destination, None, "windows")
    if phase == "opening":
        selected = next(presented for presented, raw_index in rows if raw_index == index)
        try:
            record_opening_selection(folder, index, selected)
        except (OSError, ValueError, KeyError, RuntimeError):
            destination.unlink(missing_ok=True)
            raise


def record_opening_selection(folder, index, presented):
    with (folder / "wgc-boundaries.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    if (tuple(row["phase"] for row in rows) != PHASES
            or any(row["status"] != "captured" for row in rows)
            or len({(row["owned_pid"], row["owned_hwnd"]) for row in rows}) != 1
            or not all(int(rows[0][key]) > 0 for key in ("owned_pid", "owned_hwnd"))):
        raise RuntimeError("Missing same-window native phase receipts for the selected opening frame")
    # The native test waits 800 ms after the before acknowledgment, then presses
    # the real trigger. The full open screenshot bounds the other side of the capture.
    before = int(rows[0]["acknowledgement_qpc_ns"])
    opened = int(rows[1]["marker_observed_qpc_ns"])
    if not before + 800_000_000 < presented * 100 < opened:
        raise RuntimeError("Selected raw opening frame is outside the owned native phase bounds")
    receipt = {"raw_index": index, "frame_100ns": presented, "before_ack_qpc_ns": before,
               "open_observed_qpc_ns": opened, "owned_pid": int(rows[0]["owned_pid"]),
               "owned_hwnd": int(rows[0]["owned_hwnd"])}
    with (folder / "opening-selection.json").open("w", encoding="utf-8") as file:
        json.dump(receipt, file, indent=2)
        file.write("\n")


def pack_streams(folder):
    for phase in ("opening", "closing"):
        source = folder / f"{phase}-frames.bgra"
        if source.is_file():
            with source.open("rb") as raw, gzip.open(source.with_suffix(".bgra.gz"), "wb", compresslevel=1) as packed:
                shutil.copyfileobj(raw, packed)
            source.unlink()


def capture_sheet_checkpoint(probe, output, title, native_deadline, *, case="sheet-close", repeat=False):
    """Capture the chosen phase, with two fresh windows in one build when requested."""
    first, phase, last = WINDOWS_SHEET_CHECKPOINTS[case]
    opening = phase == "opening"
    phase_label = "open" if opening else "close"
    output.mkdir(parents=True, exist_ok=True)
    trials = [("first", 800, output / "first" / case),
              ("repeat", "800-repeat", output / "repeat" / case)] if repeat else [("first", 800, output / case)]
    with (output / "wgc-preflight.log").open("w", encoding="utf-8") as log:
        subprocess.run([str(probe), "--check"], check=True, timeout=15, stdout=log, stderr=subprocess.STDOUT)
    route = next(route for route in cases() if route.name == "sheet")
    captures = []
    for label, close_wait, folder in trials:
        folder.mkdir(parents=True)
        clear_acknowledgements(close_wait)
        fixture = replace(route, name=f"{case}-{label}", state=f"sheet-desktop-wgc-probe-{close_wait}")
        captures.append((fixture, "desktop", "light", folder / "settled.png"))

    results = []
    windows = set()
    expected_geometry = None
    try:
        with (
            held_desktop(probe, output) as display,
            (output / "native.log").open("wb") as diagnostics,
            ThreadPoolExecutor(max_workers=1) as worker,
        ):
            if (display["dpi"], display["monitor"], display["mode"][:4]) != (96, [0, 0, 1440, 900], [1440, 900, 32, 64]):
                raise RuntimeError(f"Windows Sheet {phase_label} requires the verified 1440×900, 64 Hz, 96 DPI display")
            owned_jobs = []
            runner = partial(run_owned_native, timeout=native_deadline, evidence=output / "native-deadline.json",
                             on_owned_job=owned_jobs.append)
            capture_evidence = {"junit": output / "native-test.xml"} if opening else {}
            running = worker.submit(
                capture_native, "windows", captures, None, motion=True, diagnostics=diagnostics,
                window_size=dict(zip(("width", "height"), CLIENT_SIZE)), command_runner=runner,
                **capture_evidence,
            )
            for i, (label, close_wait, folder) in enumerate(trials):
                following = [item[2] for item in trials[i + 1:]]
                rows = capture_trial(probe, folder, title, running, close_wait, following, display, owned_jobs,
                                     exact_endpoints=(first, last) if opening else ())
                window = rows[0][1]
                if window in windows:
                    raise RuntimeError(f"Windows Sheet {phase} captures reused the same compositor window")
                windows.add(window)
                info = json.loads((folder / "open-frame.json").read_text(encoding="utf-8"))
                geometry = tuple(info[k] for k in ("width", "height", "crop", "dpi", "qpc_hz", "driver")) + tuple(
                    info["geometry"][k] for k in ("client", "monitor", "work_area", "monitor_id")
                )
                if expected_geometry is not None and geometry != expected_geometry:
                    raise RuntimeError(f"Held Windows Sheet {phase} client geometry changed across captures")
                expected_geometry = geometry
                results.append((label, folder, rows))
            running.result()
        errors = []
        for _, folder, _ in results:
            try:
                stream_checkpoints(folder, first, last, phase)
            except RuntimeError as error:
                errors.append(str(error))
        if errors:
            raise RuntimeError("\n".join(errors))
    finally:
        for _, close_wait, folder in trials:
            clear_acknowledgements(close_wait)
            pack_streams(folder)
    lines = [f"# Windows Sheet {phase_label} · original WGC checkpoints", "", f"Source: `{revision(ROOT)}`", ""]
    if opening:
        lines.extend(["The full-client opening endpoints match the original native screenshots exactly.",
                      "The closing stream is retained for diagnosis.", "", "[Native JUnit](native-test.xml)", ""])
    else:
        lines.extend(["The opening action establishes the expanded starting state. This report assesses the closing animation.", ""])
    for label, folder, rows in results:
        rel = folder.relative_to(output).as_posix()
        lines.extend([f"## {label}", "", "| Stage | Native endpoint | Original WGC client | Frame metadata | Pixel difference |",
                      "| --- | --- | --- | --- | --- |"])
        lines.extend(f"| {anchor} | [Native]({rel}/{anchor}.png) | [WGC]({rel}/{anchor}-captured-client.png) | "
                     f"[Frame]({rel}/{anchor}-frame.json) | {difference:.3%} |"
                     for anchor, _, _, difference in rows)
        lines.extend(["", f"- [{phase.capitalize()} checkpoint]({rel}/{phase}.png)",
                      f"- [Original BGRA]({rel}/{phase}-frames.bgra.gz) · [Original PTS]({rel}/{phase}-pts.csv)",
                      f"- [Native checkpoint observations]({rel}/wgc-boundaries.csv)"])
        if opening:
            lines.append(f"- [Selected raw frame]({rel}/opening-selection.json)")
        lines.append("")
    write(output / "report.md", lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "target/ui-motion/windows")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--opening", action="store_true", help="Verify only the before, opening and open checkpoints")
    mode.add_argument("--repeat", action="store_true")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("This verifier requires a Windows desktop session")
    title = json.loads((ROOT / "nsh.json").read_text(encoding="utf-8"))["window"]["title"]
    capture_sheet_checkpoint(args.probe.resolve(strict=True), args.output.resolve(), title, 3120,
                             case="sheet-open" if args.opening else "sheet-close", repeat=args.repeat)


if __name__ == "__main__":
    main()
