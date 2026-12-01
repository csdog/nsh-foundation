"""Check original Windows Graphics Capture frames against the native Sheet endpoints."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys
import time

from PIL import Image, ImageChops

from animation import TOLERANCE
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


def capture_endpoints(probe, folder, title):
    route = next(route for route in cases() if route.name == "sheet")
    fixture = replace(route, state="sheet-desktop-wgc-probe")
    acknowledgements = {phase: ROOT / ".nsh" / f"ui-motion-wgc-{phase}.txt" for phase in PHASES}
    for ack in acknowledgements.values():
        ack.unlink(missing_ok=True)
    rows = []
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
                try:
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
                    ack.write_text("failed", encoding="utf-8")
                    raise
                ack.write_text("captured", encoding="utf-8")
            running.result()
    finally:
        for ack in acknowledgements.values():
            ack.unlink(missing_ok=True)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", type=Path, required=True)
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("This diagnostic requires a Windows desktop session")
    folder = ROOT / "target" / "ui-motion" / "windows" / "sheet"
    folder.mkdir(parents=True, exist_ok=True)
    for phase in PHASES:
        for suffix in (".png", "-window.bgra", "-frame.json", "-captured-client.png", "-wgc.log"):
            (folder / f"{phase}{suffix}").unlink(missing_ok=True)
    (folder.parent / "report.md").unlink(missing_ok=True)
    probe = args.probe.resolve(strict=True)
    with (folder / "wgc-preflight.log").open("w", encoding="utf-8") as log:
        subprocess.run([str(probe), "--check"], check=True, timeout=15, stdout=log, stderr=subprocess.STDOUT)
    title = json.loads((ROOT / "nsh.json").read_text(encoding="utf-8"))["window"]["title"]
    rows = capture_endpoints(probe, folder, title)
    report = ["# Windows Graphics Capture · Sheet endpoints", "", f"Source: `{revision(ROOT)}`",
              "", "| State | Native endpoint | Captured client | Frame metadata | Pixel difference |",
              "| --- | --- | --- | --- | --- |"]
    report.extend(
        f"| {phase} | [Native](sheet/{phase}.png) | [WGC](sheet/{phase}-captured-client.png) | "
        f"[Frame](sheet/{phase}-frame.json) | {difference:.3%} |"
        for phase, _, _, difference in rows
    )
    write(folder.parent / "report.md", report)


if __name__ == "__main__":
    main()
