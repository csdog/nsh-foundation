"""Check original Windows Graphics Capture frames against the native Sheet endpoints."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from dataclasses import replace
import gzip
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

from PIL import Image, ImageChops

from animation import TOLERANCE
from desktop_motion import select_middle
from index import write
from run import ROOT, capture_native, cases, revision


PHASES = ("before", "open", "settled")


def check_frame(folder, phase):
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
                raise RuntimeError(f"WGC stream ended before {phase}. Read sheet/wgc-stream.log.")
            if time.monotonic() >= deadline:
                raise RuntimeError(f"WGC stream timed out at {phase}")
            time.sleep(0.02)
    finally:
        request.unlink(missing_ok=True)


def capture_endpoints(probe, folder, title, motion=False):
    route = next(route for route in cases() if route.name == "sheet")
    fixture = replace(route, state="sheet-desktop-wgc-probe")
    acknowledgements = {phase: ROOT / ".nsh" / f"ui-motion-wgc-{phase}.txt" for phase in PHASES}
    for ack in acknowledgements.values():
        ack.unlink(missing_ok=True)
    rows = []
    boundaries = []
    stream = None
    stream_log = None
    try:
        with ThreadPoolExecutor(max_workers=1) as worker:
            running = worker.submit(
                capture_native, "windows", [(fixture, "desktop", "light", folder / "settled.png")],
                None, motion=True,
            )
            for phase, ack in acknowledgements.items():
                while not (folder / f"{phase}.png").exists():
                    if running.done():
                        running.result()
                        raise RuntimeError(f"Native Sheet did not produce {phase}.png")
                    time.sleep(0.05)
                observed = time.perf_counter_ns()
                try:
                    if motion:
                        if stream is None:
                            stream_log = (folder / "wgc-stream.log").open("w", encoding="utf-8")
                            stream = subprocess.Popen([str(probe), "--stream", title, str(folder)],
                                                      stdout=stream_log, stderr=subprocess.STDOUT)
                        request_stream_frame(stream, folder, phase)
                    else:
                        with (folder / f"{phase}-wgc.log").open("w", encoding="utf-8") as log:
                            subprocess.run([
                                str(probe), "--capture", title, str(folder / f"{phase}-window.bgra"),
                                str(folder / f"{phase}-frame.json"),
                            ], check=True, timeout=15, stdout=log, stderr=subprocess.STDOUT)
                    window, presented, difference = check_frame(folder, phase)
                    if rows and (window != rows[-1][1] or presented <= rows[-1][2]):
                        raise RuntimeError(f"Unexpected compositor window or timestamp at {phase}")
                    rows.append((phase, window, presented, difference))
                except Exception:
                    boundaries.append((phase, observed, time.perf_counter_ns(), "failed"))
                    ack.write_text("failed", encoding="utf-8")
                    raise
                boundaries.append((phase, observed, time.perf_counter_ns(), "captured"))
                ack.write_text("captured", encoding="utf-8")
            running.result()
            if stream is not None and stream.wait(timeout=15):
                raise RuntimeError("WGC stream failed. Read sheet/wgc-stream.log.")
    finally:
        if stream is not None and stream.poll() is None:
            stream.kill()
            stream.wait()
        if stream_log is not None:
            stream_log.close()
        if motion:
            with (folder / "wgc-boundaries.csv").open("w", newline="", encoding="utf-8") as file:
                writer = csv.writer(file)
                writer.writerow(("phase", "marker_observed_qpc_ns", "acknowledgement_qpc_ns", "status"))
                writer.writerows(boundaries)
        for ack in acknowledgements.values():
            ack.unlink(missing_ok=True)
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
    select_middle(frames, times, folder / f"{phase}.png", None, "windows")


def pack_streams(folder):
    for phase in ("opening", "closing"):
        source = folder / f"{phase}-frames.bgra"
        if source.is_file():
            with source.open("rb") as raw, gzip.open(source.with_suffix(".bgra.gz"), "wb", compresslevel=1) as packed:
                shutil.copyfileobj(raw, packed)
            source.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", type=Path, required=True)
    parser.add_argument("--motion", action="store_true", help="Also diagnose the real opening and closing streams")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("This diagnostic requires a Windows desktop session")
    folder = ROOT / "target" / "ui-motion" / "windows" / "sheet"
    folder.mkdir(parents=True, exist_ok=True)
    for phase in PHASES:
        for suffix in (".png", "-window.bgra", "-frame.json", "-captured-client.png", "-wgc.log"):
            (folder / f"{phase}{suffix}").unlink(missing_ok=True)
        (folder / f"{phase}-request").unlink(missing_ok=True)
    for phase in ("opening", "closing"):
        for suffix in (".png", ".gif", "-frames.bgra", "-frames.bgra.gz", "-pts.csv"):
            (folder / f"{phase}{suffix}").unlink(missing_ok=True)
        for sample in (folder / "samples" / phase).glob("*.png"):
            sample.unlink()
    (folder.parent / "report.md").unlink(missing_ok=True)
    probe = args.probe.resolve(strict=True)
    with (folder / "wgc-preflight.log").open("w", encoding="utf-8") as log:
        subprocess.run([str(probe), "--check"], check=True, timeout=15, stdout=log, stderr=subprocess.STDOUT)
    title = json.loads((ROOT / "nsh.json").read_text(encoding="utf-8"))["window"]["title"]
    try:
        rows = capture_endpoints(probe, folder, title, args.motion)
        if args.motion:
            stream_checkpoints(folder, "before", "open", "opening")
            stream_checkpoints(folder, "open", "settled", "closing")
    finally:
        if args.motion:
            pack_streams(folder)
    report = ["# Windows Graphics Capture · Sheet endpoints", "", f"Source: `{revision(ROOT)}`",
              "", "| State | Native endpoint | Captured client | Frame metadata | Pixel difference |",
              "| --- | --- | --- | --- | --- |"]
    report.extend(
        f"| {phase} | [Native](sheet/{phase}.png) | [WGC](sheet/{phase}-captured-client.png) | "
        f"[Frame](sheet/{phase}-frame.json) | {difference:.3%} |"
        for phase, _, _, difference in rows
    )
    if args.motion:
        report.extend(["", "[Native checkpoint observations](sheet/wgc-boundaries.csv)"])
        for phase in ("opening", "closing"):
            report.extend(["", f"- [{phase}](sheet/{phase}.png) · [GIF](sheet/{phase}.gif) · "
                           f"[Original BGRA](sheet/{phase}-frames.bgra.gz) · [PTS](sheet/{phase}-pts.csv)"])
    write(folder.parent / "report.md", report)


if __name__ == "__main__":
    main()
