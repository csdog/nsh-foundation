"""Capture original full-client Windows Sheet closing checkpoints."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
import csv
from dataclasses import replace
from functools import partial
import gzip
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
from xml.etree import ElementTree

from PIL import Image, ImageChops

from animation import TOLERANCE
from desktop_motion import select_middle
from index import write
from run import ROOT, capture_native, cases, revision
from windows_held_desktop import CLIENT_SIZE, held_desktop, verify_held_frame
from windows_owned_desktop import DesktopOnly, OwnedDesktop, difference as client_difference
from windows_owned_test import run_owned_native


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


def owned_foreground_sheet(job):
    """Find the single active client through the already-owned native test Job."""
    import ctypes
    from ctypes import wintypes

    user = ctypes.WinDLL("user32", use_last_error=True)

    def bind(name, result, *arguments):
        function = getattr(user, name)
        function.argtypes, function.restype = arguments, result
        return function

    hwnd_type = wintypes.HWND
    foreground = bind("GetForegroundWindow", hwnd_type)
    class_name = bind("GetClassNameW", ctypes.c_int, hwnd_type, wintypes.LPWSTR, ctypes.c_int)
    title = bind("GetWindowTextW", ctypes.c_int, hwnd_type, wintypes.LPWSTR, ctypes.c_int)
    visible = bind("IsWindowVisible", wintypes.BOOL, hwnd_type)
    minimized = bind("IsIconic", wintypes.BOOL, hwnd_type)
    dpi = bind("GetDpiForWindow", wintypes.UINT, hwnd_type)
    client = bind("GetClientRect", wintypes.BOOL, hwnd_type, ctypes.POINTER(wintypes.RECT))
    deadline = time.monotonic() + 5
    last = "no foreground window"
    while time.monotonic() < deadline:
        hwnd = foreground()
        pid = wintypes.DWORD()
        if hwnd and job.window_pid(hwnd, ctypes.byref(pid)) and job.owns_window(pid.value, hwnd):
            kind = ctypes.create_unicode_buffer(64)
            bounds = wintypes.RECT()
            class_name(hwnd, kind, len(kind))
            size = None
            if client(hwnd, ctypes.byref(bounds)):
                size = (bounds.right - bounds.left, bounds.bottom - bounds.top)
            scale = dpi(hwnd)
            last = f"owned foreground class={kind.value!r}, client={size}, dpi={scale}"
            if (kind.value == "NshWindow" and size == CLIENT_SIZE and scale == 96
                    and visible(hwnd) and not minimized(hwnd) and foreground() == hwnd
                    and job.owns_window(pid.value, hwnd)):
                caption = ctypes.create_unicode_buffer(256)
                title(hwnd, caption, len(caption))
                return {"pid": pid.value, "hwnd": hwnd, "class": kind.value, "title": caption.value,
                        "client_size": size, "dpi": scale, "selected_qpc_ns": time.perf_counter_ns()}
        elif hwnd:
            last = "foreground window is outside the owned native test Job"
        time.sleep(0.05)
    raise RuntimeError(f"No live, owned foreground Sheet client after the native before checkpoint: {last}")


def capture_trial(probe, folder, title, running, close_wait, following, display, owned_jobs, *, standalone=False,
                  previous_windows=(), desktop_probe=None, desktop_only=False):
    acknowledgements = acknowledgements_for(close_wait)
    rows, boundaries = [], []
    geometry = stream = handoff = desktop = None
    complete = False
    stream_log = nullcontext() if desktop_only else (folder / "wgc-stream.log").open("wb")
    with stream_log as log:
        try:
            for phase, ack in acknowledgements.items():
                native_frame = folder / f"{phase}.png"
                while True:
                    if native_frame.is_file():
                        if not desktop_only:
                            break
                        try:
                            with Image.open(native_frame) as image:
                                if image.format != "PNG" or image.size != CLIENT_SIZE:
                                    raise RuntimeError("Unexpected native Sheet endpoint PNG geometry")
                                image.verify()
                        except (OSError, SyntaxError):
                            pass
                        else:
                            break
                    if running.done() or any((other / "before.png").is_file() for other in following):
                        raise RuntimeError(f"Native Sheet did not produce a complete {phase}.png")
                    time.sleep(0.05)
                observed = time.perf_counter_ns()
                try:
                    if stream is None and desktop is None:
                        if standalone:
                            if len(owned_jobs) != 1:
                                raise RuntimeError("Standalone Sheet requires one live owned native test Job")
                            handoff = owned_foreground_sheet(owned_jobs[0])
                            owner = (handoff["pid"], handoff["hwnd"])
                            if owner in previous_windows or (desktop_only and any(pid == owner[0]
                                                                                 for pid, _ in previous_windows)):
                                raise RuntimeError("Standalone Sheet handoff reused an earlier trial's window or launch")
                            handoff["native_before_sha256"] = sha256((folder / "before.png").read_bytes()).hexdigest()
                            (folder / "window-handoff.json").write_text(json.dumps(handoff, indent=2) + "\n", encoding="utf-8")
                            if desktop_probe:
                                collector = DesktopOnly if desktop_only else OwnedDesktop
                                desktop = collector(folder, probe, desktop_probe, owner)
                                desktop.start()
                        if not desktop_only:
                            if handoff:
                                command = [str(probe), "--stream-owned-window",
                                           str(handoff["hwnd"]), str(handoff["pid"]), str(folder)]
                            else:
                                command = [str(probe), "--stream", title, str(folder),
                                           "--record-geometry", "--held-geometry"]
                            stream = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
                    if desktop_only:
                        window, presented, difference = desktop.checkpoint(phase, observed)
                    else:
                        request_stream_frame(stream, folder, phase)
                        window, presented, difference = check_frame(folder, phase)
                        info = json.loads((folder / f"{phase}-frame.json").read_text(encoding="utf-8"))
                        geometry = verify_held_frame(info, display, geometry)
                    if len(owned_jobs) != 1 or not owned_jobs[0].owns_window(*window):
                        raise RuntimeError(f"{phase} capture window is outside the owned native test Job")
                    if handoff and (window != (handoff["pid"], handoff["hwnd"])
                                    or (phase == "before" and sha256((folder / "before.png").read_bytes()).hexdigest()
                                        != handoff["native_before_sha256"])):
                        raise RuntimeError(f"{phase} capture does not match the exact standalone window handoff")
                    if rows and (window != rows[-1][1] or presented <= rows[-1][2]):
                        raise RuntimeError(f"Unexpected compositor window or timestamp at {phase}")
                    rows.append((phase, window, presented, difference))
                    if desktop is not None and phase == "settled":
                        desktop.stop()
                except Exception:
                    boundaries.append((phase, observed, time.perf_counter_ns(), "failed", "", ""))
                    ack.write_text("failed", encoding="utf-8")
                    raise
                boundaries.append((phase, observed, time.perf_counter_ns(), "captured", *window))
                ack.write_text("captured", encoding="utf-8")
            if stream is not None and stream.wait(timeout=15):
                raise RuntimeError("WGC stream failed. Read wgc-stream.log.")
            complete = True
        finally:
            if stream is not None and stream.poll() is None:
                stream.kill()
                stream.wait(timeout=5)
            boundary_file = "dd-boundaries.csv" if desktop_only else "wgc-boundaries.csv"
            with (folder / boundary_file).open("w", newline="", encoding="utf-8") as file:
                writer = csv.writer(file)
                writer.writerow(("phase", "marker_observed_qpc_ns", "acknowledgement_qpc_ns", "status",
                                 "owned_pid", "owned_hwnd"))
                writer.writerows(boundaries)
            if desktop is not None:
                desktop.finish(complete)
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


def require_junit(path, expected_names):
    junit = ElementTree.parse(path).getroot()
    expected_suite = ".nsh/ui-baseline-native.test.ts"
    counts = {"tests": str(len(expected_names)), "failures": "0", "errors": "0", "skipped": "0"}
    if (junit.tag != "testsuites" or junit.get("name") != "nsh test" or len(junit) != 1
            or junit[0].tag != "testsuite" or junit[0].get("name", "").replace("\\", "/") != expected_suite
            or any(node.get(key) != value for node in (junit, junit[0]) for key, value in counts.items())
            or len(junit[0]) != len(expected_names) or {test.get("name") for test in junit[0]} != expected_names
            or any(test.tag != "testcase" or test.get("classname") != junit[0].get("name")
                   or len(test) or (test.text or "").strip() for test in junit[0])):
        raise RuntimeError("DD-only Sheet requires the exact passing native test receipts")


def capture_closing_checkpoint(probe, output, title, native_deadline, *, repeat=False, standalone_sheet=False,
                               desktop_probe=None, desktop_only=False, review_slot=None):
    """Capture the raw close, with two fresh windows in one build when requested."""
    if standalone_sheet:
        output /= "standalone-sheet"
    output.mkdir(parents=True, exist_ok=True)
    trials = [("first", 800, output / "first" / "sheet-close"),
              ("repeat", "800-repeat", output / "repeat" / "sheet-close")] if repeat else [
                  ("first", 800, output / "sheet-close")]
    if review_slot is not None:
        trials = [(review_slot, 800 if review_slot == "first" else "800-repeat", output / "sheet-close")]
    if not desktop_only:
        with (output / "wgc-preflight.log").open("w", encoding="utf-8") as log:
            subprocess.run([str(probe), "--check"], check=True, timeout=15, stdout=log, stderr=subprocess.STDOUT)
    route = next(route for route in cases() if route.name == "sheet")
    captures = []
    fixture_prefix = "sheet-standalone" if standalone_sheet else "sheet"
    for label, close_wait, folder in trials:
        folder.mkdir(parents=True)
        clear_acknowledgements(close_wait)
        fixture = replace(route, name=f"sheet-close-{label}", state=f"{fixture_prefix}-desktop-wgc-probe-{close_wait}")
        captures.append((fixture, "desktop", "light", folder / "settled.png"))
    if standalone_sheet:
        plan = {"source": revision(ROOT), "fixture": "sheet-motion", "platform": "windows", "theme": "light",
                "client_size": CLIENT_SIZE, "cases": {fixture.name: fixture.state for fixture, *_ in captures}}
        if desktop_probe:
            plan["independent_desktop"] = "owned-client-dxgi-output-duplication"
        if desktop_only:
            plan["recorder"] = "desktop-duplication-only"
        (output / "capture-plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")

    results, errors = [], []
    windows = set()
    expected_geometry = None
    try:
        with (
            held_desktop(probe, output) as display,
            (output / "native.log").open("wb") as diagnostics,
            ThreadPoolExecutor(max_workers=1) as worker,
        ):
            if (display["dpi"], display["monitor"], display["mode"][:4]) != (96, [0, 0, 1440, 900], [1440, 900, 32, 64]):
                raise RuntimeError("Windows Sheet close requires the verified 1440×900, 64 Hz, 96 DPI display")
            owned_jobs = []
            runner = partial(run_owned_native, timeout=native_deadline, evidence=output / "native-deadline.json",
                             on_owned_job=owned_jobs.append)

            def foreground_runner(command, **options):
                runner([*command, "--foreground"], **options)

            running = worker.submit(
                capture_native, "windows", captures, None, motion=True, diagnostics=diagnostics,
                window_size=dict(zip(("width", "height"), CLIENT_SIZE)),
                command_runner=foreground_runner if standalone_sheet else runner,
                junit=(output / "native-test.xml") if desktop_only else None,
            )
            for i, (label, close_wait, folder) in enumerate(trials):
                following = [item[2] for item in trials[i + 1:]]
                rows = capture_trial(
                    probe, folder, title, running, close_wait, following, display, owned_jobs,
                    standalone=standalone_sheet, previous_windows=windows, desktop_probe=desktop_probe,
                    desktop_only=desktop_only)
                if desktop_probe:
                    desktop_status = json.loads((folder / "desktop-duplication" / "report.json").read_text(
                        encoding="utf-8"))["status"]
                    if desktop_status != "verified-independent-originals":
                        errors.append(f"{label}: independent Desktop Duplication observations are unverified")
                window = rows[0][1]
                if window in windows:
                    raise RuntimeError("Windows Sheet closing captures reused the same compositor window")
                windows.add(window)
                if desktop_only:
                    layout = json.loads((folder / "desktop-duplication" / "layout.json").read_text(encoding="utf-8"))
                    geometry = tuple(layout[k] for k in ("client", "monitor", "monitor_id", "qpc_hz", "adapter_luid"))
                else:
                    info = json.loads((folder / "open-frame.json").read_text(encoding="utf-8"))
                    geometry = tuple(info[k] for k in ("width", "height", "crop", "dpi", "qpc_hz", "driver")) + tuple(
                        info["geometry"][k] for k in ("client", "monitor", "work_area", "monitor_id")
                    )
                if expected_geometry is not None and geometry != expected_geometry:
                    raise RuntimeError("Held Windows Sheet closing client geometry changed across captures")
                expected_geometry = geometry
                results.append((label, folder, rows))
            running.result()
        if desktop_only:
            expected_names = {f"{case.name}-{theme}-motion" for case, _, theme, _ in captures}
            require_junit(output / "native-test.xml", expected_names)
            if review_slot is not None:
                report = json.loads((results[0][1] / "desktop-duplication" / "report.json").read_text(encoding="utf-8"))
                if errors or report["phases"]["closing"].get("status") != "qualified-physical-original":
                    raise RuntimeError("Standalone Sheet close has no qualified original from this slot")
                return
            qualified = compare_desktop_pair(output, results)
            if errors or not qualified:
                raise RuntimeError("DD-only Sheet pair is unverified. Read desktop-pair.json and native receipts.")
            return
        for _, folder, _ in results:
            try:
                stream_checkpoints(folder, "open", "settled", "closing")
            except RuntimeError as error:
                errors.append(str(error))
        if errors:
            raise RuntimeError("\n".join(errors))
    finally:
        for _, close_wait, folder in trials:
            clear_acknowledgements(close_wait)
            pack_streams(folder)
    lines = [
        "# Windows Sheet close · original WGC checkpoints", "", f"Source: `{revision(ROOT)}`", "",
        "The opening action establishes the expanded starting state. This report assesses the closing animation.", "",
    ]
    if standalone_sheet:
        lines.extend(["[Standalone Sheet capture plan](capture-plan.json)", ""])
    for label, folder, rows in results:
        rel = folder.relative_to(output).as_posix()
        lines.extend([f"## {label}", "", "| Stage | Native endpoint | Original WGC client | Frame metadata | Pixel difference |",
                      "| --- | --- | --- | --- | --- |"])
        lines.extend(f"| {phase} | [Native]({rel}/{phase}.png) | [WGC]({rel}/{phase}-captured-client.png) | "
                     f"[Frame]({rel}/{phase}-frame.json) | {difference:.3%} |"
                     for phase, _, _, difference in rows)
        lines.extend(["", f"- [Closing checkpoint]({rel}/closing.png)",
                      f"- [Original BGRA]({rel}/closing-frames.bgra.gz) · [Original PTS]({rel}/closing-pts.csv)",
                      f"- [Native checkpoint observations]({rel}/wgc-boundaries.csv)", ""])
        if standalone_sheet:
            lines.extend([f"- [Original opening BGRA]({rel}/opening-frames.bgra.gz) · "
                          f"[Original opening PTS]({rel}/opening-pts.csv)",
                          f"- [Owned foreground window handoff]({rel}/window-handoff.json)", ""])
        if desktop_probe:
            lines.extend([f"- [Independent full-client DXGI observations]({rel}/desktop-duplication/report.json)", ""])
    write(output / "report.md", lines)


def compare_desktop_pair(output, results):
    cases = {}
    folders = [folder for _, folder, _ in results]
    reports = [json.loads((folder / "desktop-duplication" / "report.json").read_text(encoding="utf-8"))
               for folder in folders]
    record_ok = all(report.get("status") == "verified-independent-originals" for report in reports)
    limit = TOLERANCE["windows"][1]
    for phase in ("before", "opening", "open", "closing", "settled"):
        motion = phase in ("opening", "closing")
        picked = [report.get("phases", {}).get(phase, {}) if motion
                  else report.get("endpoints", {}).get(phase, {}) for report in reports]
        key = "selected_raw_index" if motion else "raw_index"
        if not record_ok or len(picked) != 2 or any(key not in receipt for receipt in picked):
            cases[phase] = {"status": "unverified", "receipts": picked}
            continue
        filename = f"{phase}.png" if motion else f"dd-{phase}.png"
        first, repeat = [folder / filename for folder in folders]
        with Image.open(first) as a, Image.open(repeat) as b:
            changed = client_difference(a.convert("RGB"), b.convert("RGB"))
        cases[phase] = {"status": "passed" if changed <= limit else "failed", "fraction_changed": changed,
                        "raw_indices": [receipt[key] for receipt in picked]}
    qualified = all(stage["status"] == "passed" for stage in cases.values())
    data = {"status": "qualified-pair" if qualified else "unverified", "threshold": limit, "cases": cases}
    (output / "desktop-pair.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return qualified


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "target/ui-motion/windows")
    parser.add_argument("--repeat", action="store_true")
    parser.add_argument("--standalone-sheet", action="store_true",
                        help="record the independent Sheet fixture in an isolated Windows report folder")
    parser.add_argument("--owned-desktop-probe", type=Path,
                        help="also collect the independent, calibrated full-client DXGI output")
    parser.add_argument("--owned-desktop-only", action="store_true",
                        help="use only full-client Desktop Duplication for standalone capture")
    parser.add_argument("--review-slot", choices=("first", "repeat"),
                        help="capture exactly one standalone close on this review runner")
    args = parser.parse_args()
    if args.owned_desktop_only and not args.owned_desktop_probe:
        parser.error("DD-only capture requires the checked-out owned desktop observer")
    if args.review_slot and (args.repeat or not (args.standalone_sheet and args.owned_desktop_only)):
        parser.error("Close review requires one standalone DD-only slot")
    if args.owned_desktop_probe and not (args.standalone_sheet and (args.repeat or args.review_slot)):
        parser.error("Owned desktop evidence requires the standalone two-window pair")
    if sys.platform != "win32":
        parser.error("This verifier requires a Windows desktop session")
    title = None
    if not args.standalone_sheet:
        title = json.loads((ROOT / "nsh.json").read_text(encoding="utf-8"))["window"]["title"]
    capture_closing_checkpoint(args.probe.resolve(strict=True), args.output.resolve(), title, 3120,
                               repeat=args.repeat, standalone_sheet=args.standalone_sheet,
                               desktop_probe=(args.owned_desktop_probe.resolve(strict=True)
                                              if args.owned_desktop_probe else None),
                               desktop_only=args.owned_desktop_only, review_slot=args.review_slot)


if __name__ == "__main__":
    main()
