"""Check original Windows Graphics Capture frames against the native Sheet endpoints."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from dataclasses import replace
from functools import partial
import gzip
import json
import os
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
from windows_desktop_output import DesktopOutput, REPORT as DESKTOP_STREAM_REPORT
from windows_held_desktop import CLIENT_SIZE, held_desktop, verify_held_frame
from windows_presentmon import PresentMonCapture, verified_binary
from windows_owned_test import run_owned_native
from windows_sheet_scheduler import Scheduler


PHASES = ("before", "open", "settled")
CLOSE_WAITS = (800, 808, 816, 824)
DESKTOP_SMOKE_REPORT = "desktop-duplication-smoke.json"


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


def acknowledgements_for(close_wait):
    prefix = "" if close_wait is None else f"{close_wait}-"
    return {phase: ROOT / ".nsh" / f"ui-motion-wgc-{prefix}{phase}.txt" for phase in PHASES}


def clear_acknowledgements(close_wait):
    for ack in acknowledgements_for(close_wait).values():
        ack.unlink(missing_ok=True)


def run_desktop_smoke(probe, window):
    """Run while the validated open acknowledgement is still withheld."""
    result = {"status": "unverified", "window": {"pid": window[0], "hwnd": window[1]}}
    try:
        result["start_qpc_ns"] = time.perf_counter_ns()
        child = subprocess.run([str(probe), str(window[1]), str(window[0]), "250"],
                               stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=1.5)
        result["end_qpc_ns"] = time.perf_counter_ns()
        result["return_code"] = child.returncode
        if child.stderr:
            result["stderr"] = child.stderr[-2048:]
        payload = json.loads(child.stdout)
        if not isinstance(payload, dict):
            raise ValueError("The smoke did not return a JSON object")
        result["probe"] = payload
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        result["end_qpc_ns"] = time.perf_counter_ns()
        result["reason"] = str(error)
    return result


def classify_desktop_smoke(folder, result, rows, boundaries):
    if "probe" not in result:
        return
    if len(rows) != len(PHASES) or any(row[1] != rows[0][1] for row in rows):
        raise ValueError("The smoke is not bracketed by accepted WGC endpoints on the same window")
    pid, hwnd = rows[0][1]
    before, opened, settled = [json.loads((folder / f"{phase}-frame.json").read_text(encoding="utf-8"))
                               for phase in PHASES]
    hz = opened["qpc_hz"]
    if type(hz) is not int or hz <= 0 or any((d["pid"], d["hwnd"], d["qpc_hz"]) != (pid, hwnd, hz)
                                            for d in (before, opened, settled)):
        raise ValueError("The WGC window owner or QPC frequency changed")
    open_ack = next(ack for phase, _, ack, status in boundaries if phase == "open" and status == "captured")
    launched = result["start_qpc_ns"] * hz
    returned = result["end_qpc_ns"] * hz
    if not (before["receive_qpc"] < opened["receive_qpc"] <= opened["copied_qpc"]
            and opened["copied_qpc"] * 1_000_000_000 <= launched <= returned <= open_ack * hz
            and open_ack * hz < settled["receive_qpc"] * 1_000_000_000):
        raise ValueError("The smoke launch or return was outside the validated pre-close window")

    payload = result["probe"]
    status, exit_code = payload["status"], result["return_code"]
    if (payload["pid"], payload["hwnd"]) != (pid, hwnd):
        raise ValueError("The smoke reported a different process or window")
    if status != "desktop-frame":
        if payload.get("image_observed") is not False or "sample_rgb" in payload:
            raise ValueError("The smoke returned pixels for a non-image outcome")
        if status == "unsupported" and exit_code == 1 and payload["hresult"] == "0x887a0004":
            result["status"] = "unsupported"
        elif (status == "timeout" and exit_code == 2 and payload["hresult"] == "0x887a0027"
              and payload["release_hresult"] is None):
            result["status"] = status
        elif (status == "pointer-only" and exit_code == 2 and payload["hresult"] == "0x00000000"
              and payload["release_hresult"] == "0x00000000"):
            result["status"] = status
        else:
            result["reason"] = "Desktop Duplication capability unavailable for this window"
        return

    geom = before["geometry"]
    if (exit_code != 0 or payload["image_observed"] is not True or payload["qpc_hz"] != hz
            or payload["monitor"] != geom["monitor_id"] or not payload["monitor"]
            or payload["desktop_coordinates"] != geom["monitor"]
            or payload["hresult"] != "0x00000000"
            or payload["release_hresult"] != "0x00000000"):
        raise ValueError("Desktop Duplication success is inconsistent with the WGC monitor or release")
    a, b, present, count = [payload[k] for k in ("acquire_start_qpc", "acquire_end_qpc", "last_present_qpc",
                                                "accumulated_frames")]
    earliest_present = max(before["frame_100ns"], opened["frame_100ns"] - 20 * 10_000)
    if (any(type(x) is not int or x <= 0 for x in (a, b, present, count))
            or not launched <= a * 1_000_000_000 <= b * 1_000_000_000 <= returned
            or not earliest_present * hz <= present * 10_000_000 <= b * 10_000_000):
        raise ValueError("Desktop Duplication returned stale or out-of-window timing")
    x, y = payload["sample_screen"]
    if (type(x) is not int or type(y) is not int
            or not all(l <= x < r and t <= y < b for l, t, r, b in (geom["client"], geom["monitor"]))):
        raise ValueError("The smoke pixel is outside the visible client")
    rgb = payload["sample_rgb"]
    if len(rgb) != 3 or any(type(v) is not int or not 0 <= v <= 255 for v in rgb):
        raise ValueError("The smoke did not return an RGB pixel")
    result["status"] = "desktop-frame-observed"


def write_desktop_smoke(folder, result, rows, boundaries):
    try:
        classify_desktop_smoke(folder, result, rows, boundaries)
    except (OSError, TypeError, ValueError, KeyError, StopIteration) as error:
        result["status"] = "unverified"
        result["reason"] = str(error)
    try:
        (folder / DESKTOP_SMOKE_REPORT).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    except OSError as error:
        print(f"Desktop Duplication smoke report unavailable: {error}", file=sys.stderr)


def finish_scheduler(scheduler):
    try:
        scheduler.finish()
    except OSError as error:
        print(f"Windows scheduling evidence could not be written: {error}", file=sys.stderr)


def write_phase_input(path, desktop, frame):
    fields = ("pid", "hwnd", "qpc_hz")
    geometry = ("monitor_id", "monitor", "client")
    if not desktop or any(desktop[key] != frame[key] for key in fields) or any(
            desktop[key] != frame["geometry"][key] for key in geometry):
        raise ValueError("Sheet phase input requires the same held WGC and Desktop Duplication output")
    layout = {key: desktop[key] for key in (*fields, *geometry, "adapter_luid")}
    layout["source"] = revision(ROOT)
    with path.open("x", encoding="utf-8") as file:
        json.dump(layout, file, indent=2)


def capture_trial(probe, folder, title, motion, running, close_wait=None, following=(), presentmon=None, *,
                  desktop_smoke=None, desktop_stream=None, held_display=None, scheduler=None, phase_input=None):
    acknowledgements = acknowledgements_for(close_wait)
    rows = []
    boundaries = []
    stream = None
    stream_log = None
    smoke = None
    desktop = None
    first_geometry = None
    try:
        for phase, ack in acknowledgements.items():
            while not (folder / f"{phase}.png").exists():
                if running.done() or any((other / "before.png").exists() for other in following):
                    raise RuntimeError(f"Native Sheet did not produce {phase}.png")
                if scheduler is not None and scheduler.overdue():
                    finish_scheduler(scheduler)
                time.sleep(0.05)
            observed = time.perf_counter_ns()
            try:
                if motion:
                    if stream is None:
                        command = [str(probe), "--stream", title, str(folder)]
                        if presentmon is not None:
                            if desktop_stream is not None:
                                try:
                                    desktop = DesktopOutput(folder, desktop_stream, presentmon.control_data)
                                    desktop.start(title)
                                except (OSError, ValueError) as error:
                                    print(f"Desktop Duplication was not started: {error}", file=sys.stderr)
                            presentmon.start(title)
                        if presentmon is not None or held_display is not None:
                            command.append("--record-geometry")
                        if held_display is not None:
                            command.append("--held-geometry")
                        stream_log = (folder / "wgc-stream.log").open("w", encoding="utf-8")
                        stream = subprocess.Popen(command, stdout=stream_log, stderr=subprocess.STDOUT)
                    request_stream_frame(stream, folder, phase)
                else:
                    with (folder / f"{phase}-wgc.log").open("w", encoding="utf-8") as log:
                        subprocess.run([
                            str(probe), "--capture", title, str(folder / f"{phase}-window.bgra"),
                            str(folder / f"{phase}-frame.json"),
                        ], check=True, timeout=15, stdout=log, stderr=subprocess.STDOUT)
                window, presented, difference = check_frame(folder, phase)
                if held_display is not None:
                    info = json.loads((folder / f"{phase}-frame.json").read_text(encoding="utf-8"))
                    first_geometry = verify_held_frame(info, held_display, first_geometry)
                if rows and (window != rows[-1][1] or presented <= rows[-1][2]):
                    raise RuntimeError(f"Unexpected compositor window or timestamp at {phase}")
                if phase_input is not None and phase == "open":
                    info = json.loads((folder / "open-frame.json").read_text(encoding="utf-8"))
                    write_phase_input(phase_input, getattr(desktop, "layout", None), info)
                rows.append((phase, window, presented, difference))
            except Exception:
                boundaries.append((phase, observed, time.perf_counter_ns(), "failed"))
                ack.write_text("failed", encoding="utf-8")
                raise
            if desktop_smoke is not None and phase == "open":
                smoke = run_desktop_smoke(desktop_smoke, window)
            if desktop is not None and phase == "settled":
                desktop.stop()
            if scheduler is not None:
                info = json.loads((folder / f"{phase}-frame.json").read_text(encoding="utf-8"))
                if phase == "before":
                    scheduler.start(info)
                elif phase == "settled":
                    scheduler.observe(info)
            boundaries.append((phase, observed, time.perf_counter_ns(), "captured"))
            ack.write_text("captured", encoding="utf-8")
            if scheduler is not None and phase == "settled":
                finish_scheduler(scheduler)
        if stream is not None and stream.wait(timeout=15):
            raise RuntimeError("WGC stream failed. Read sheet/wgc-stream.log.")
    finally:
        if scheduler is not None:
            finish_scheduler(scheduler)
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
        if desktop_smoke is not None:
            write_desktop_smoke(folder, smoke or {
                "status": "unverified", "reason": "No validated open checkpoint before close",
            }, rows, boundaries)
        if desktop is not None:
            try:
                desktop.finish(rows, boundaries)
            except OSError as error:
                print(f"Desktop Duplication report unavailable: {error}", file=sys.stderr)
    return rows


def capture_endpoints(probe, folder, title, motion=False):
    route = next(route for route in cases() if route.name == "sheet")
    fixture = replace(route, state="sheet-desktop-wgc-probe")
    clear_acknowledgements(None)
    try:
        with ThreadPoolExecutor(max_workers=1) as worker:
            running = worker.submit(capture_native, "windows", [(fixture, "desktop", "light", folder / "settled.png")],
                                    None, motion=True)
            rows = capture_trial(probe, folder, title, motion, running)
            running.result()
    finally:
        clear_acknowledgements(None)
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


def prepare_output(folder):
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
    for item in ("trial-status.json", "wgc-boundaries.csv", "wgc-stream.log", DESKTOP_SMOKE_REPORT, DESKTOP_STREAM_REPORT):
        (folder / item).unlink(missing_ok=True)


def capture_close_trials(probe, folder, title, presentmon=None, *, desktop_smoke=None, desktop_stream=None, held_display=None,
                         scheduler=False, native_deadline=None, phase_input=None):
    route = next(route for route in cases() if route.name == "sheet")
    delays = (800,) if scheduler or phase_input else (CLOSE_WAITS if presentmon is None else (800, "800-repeat"))
    batch = folder / ("close-trials" if presentmon is None else "presentmon-trials")
    trials = [batch / (f"{delay}ms" if isinstance(delay, int) else delay) / "sheet"
              for delay in delays]
    collectors = {}
    if presentmon is not None:
        try:
            binary, error = verified_binary(presentmon), None
        except (OSError, ValueError) as exc:
            binary, error = None, str(exc)
    captures = []
    for delay, output in zip(delays, trials):
        prepare_output(output)
        clear_acknowledgements(delay)
        if presentmon is not None:
            collectors[output] = PresentMonCapture(output, binary, probe, "submit", error,
                                                  held_geometry=held_display is not None)
        fixture = replace(route, name=f"sheet-wgc-close-{delay}", state=f"sheet-desktop-wgc-probe-{delay}")
        captures.append((fixture, "desktop", "light", output / "settled.png"))

    results = []
    windows = set()
    native_error = None
    capture_errors = (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError)
    try:
        with ThreadPoolExecutor(max_workers=1) as worker:
            options = {"window_size": dict(zip(("width", "height"), CLIENT_SIZE))} if held_display is not None else {}
            if native_deadline is not None:
                options["command_runner"] = partial(
                    run_owned_native, timeout=native_deadline, evidence=folder / "native-deadline.json",
                )
            running = worker.submit(capture_native, "windows", captures, None, motion=True, **options)
            for i, (delay, output) in enumerate(zip(delays, trials)):
                status = {"close_hold_ms": 800 if delay == "800-repeat" else delay,
                          "capture": "passed", "opening": "not checked", "closing": "not checked"}
                results.append(status)
                try:
                    rows = capture_trial(probe, output, title, True, running, delay, trials[i + 1:],
                                         collectors.get(output), desktop_smoke=desktop_smoke if i == 0 else None,
                                         desktop_stream=desktop_stream if i == 0 else None,
                                         held_display=held_display, scheduler=Scheduler(output) if scheduler else None,
                                         phase_input=phase_input)
                    window = rows[0][1]
                    if window in windows:
                        raise RuntimeError("Native Sheet trials reused the same compositor window")
                    windows.add(window)
                    status.update(window=window, endpoints={phase: difference for phase, _, _, difference in rows})
                except capture_errors as error:
                    status["capture"] = f"failed: {error}"
            try:
                running.result()
            except (OSError, subprocess.SubprocessError) as error:
                if native_deadline is None and not isinstance(error, subprocess.CalledProcessError):
                    raise
                native_error = str(error)
    finally:
        for delay in delays:
            clear_acknowledgements(delay)
        for status, output in zip(results, trials):
            if output in collectors:
                status["presentmon"] = collectors[output].finish(status["capture"] == "passed" and native_error is None)

    report = ["# Windows Graphics Capture · Sheet close trials", "", f"Source: `{revision(ROOT)}`", "",
              "Every scheduled trial is diagnostic evidence.", "",
              "| Close hold | Capture | Opening | Closing | Evidence |", "| --- | --- | --- | --- | --- |"]
    if native_error:
        report.append("| — | Native test runner failed | — | — | See job log |")
    for status, output in zip(results, trials):
        try:
            if status["capture"] == "passed":
                for start, end, phase in (("before", "open", "opening"), ("open", "settled", "closing")):
                    try:
                        stream_checkpoints(output, start, end, phase)
                        status[phase] = "passed"
                    except capture_errors as error:
                        status[phase] = f"failed: {error}"
        finally:
            pack_streams(output)
            (output / "trial-status.json").write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")
        status_path = (output / "trial-status.json").relative_to(folder.parent).as_posix()
        categories = (status[key].split(": ", 1)[0] for key in ("capture", "opening", "closing"))
        sidecar = ""
        if output in collectors:
            collector = collectors[output]
            correlation = collector.report.relative_to(folder.parent).as_posix()
            sidecar = f" · [PresentMon {collector.mode} ({status['presentmon']})]({correlation})"
        smoke_report = output / DESKTOP_SMOKE_REPORT
        if desktop_smoke is not None and smoke_report.is_file():
            path = smoke_report.relative_to(folder.parent).as_posix()
            sidecar += f" · [Desktop Duplication smoke]({path})"
        stream_report = output / DESKTOP_STREAM_REPORT
        if desktop_stream is not None and stream_report.is_file():
            path = stream_report.relative_to(folder.parent).as_posix()
            sidecar += f" · [Desktop Duplication raw ROI]({path})"
        if scheduler and (output / "scheduler.json").is_file():
            path = (output / "scheduler.json").relative_to(folder.parent).as_posix()
            sidecar += f" · [Windows scheduling evidence]({path})"
        report.append(f"| {status['close_hold_ms']} ms | {' | '.join(categories)} | [Trial]({status_path}){sidecar} |")
    if native_deadline is not None:
        report.extend(["", f"[Owned native test deadline]({folder.name}/native-deadline.json)"])
    if collectors:
        report.extend(["", "Each ETW session requires a successful DXGI control before WGC begins capturing the Sheet.",
                       "The fixed 800 ms trial must observe attributed submissions. Display cadence remains unverified."
                       if scheduler or phase_input else "Both 800 ms trials use the same DXGI submit tracing. Each must observe attributed"
                       "\nsubmissions. Display cadence remains unverified.",
                       "Windows can share a host PID. Attributed submissions are limited to each window's measured",
                       "QPC range. Multiple swap chains within that range leave the result unverified."])
    write(folder.parent / "report.md", report)
    if native_error or any(s[key] != "passed" for s in results for key in ("capture", "opening", "closing")):
        raise RuntimeError("One or more scheduled Windows Sheet trials failed. See the full trial report.")
    if collectors and any(s["presentmon"] != "submissions-observed" for s in results):
        raise RuntimeError("Windows Sheet submit evidence is incomplete. See the full trial report.")



def capture_closing_checkpoint(probe, output, title, native_deadline, *, repeat=False):
    """Capture the raw close, with two fresh windows in one build when requested."""
    output.mkdir()
    trials = [("first", 800, output / "first" / "sheet-close"),
              ("repeat", "800-repeat", output / "repeat" / "sheet-close")] if repeat else [
                  ("first", 800, output / "sheet-close")]
    with (output / "wgc-preflight.log").open("w", encoding="utf-8") as log:
        subprocess.run([str(probe), "--check"], check=True, timeout=15, stdout=log, stderr=subprocess.STDOUT)
    route = next(route for route in cases() if route.name == "sheet")
    captures = []
    for label, close_wait, folder in trials:
        prepare_output(folder)
        clear_acknowledgements(close_wait)
        fixture = replace(route, name=f"sheet-close-{label}", state=f"sheet-desktop-wgc-probe-{close_wait}")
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
            if repeat and (display["dpi"] != 96 or display["monitor"] != [0, 0, 1440, 900]
                           or display["mode"][:4] != [1440, 900, 32, 64]):
                raise RuntimeError("Windows Sheet close WGC repeat requires the verified 1440×900, 64 Hz, 96 DPI display")
            runner = partial(run_owned_native, timeout=native_deadline, evidence=output / "native-deadline.json")
            running = worker.submit(
                capture_native, "windows", captures, None, motion=True, diagnostics=diagnostics,
                window_size=dict(zip(("width", "height"), CLIENT_SIZE)), command_runner=runner,
            )
            for i, (label, close_wait, folder) in enumerate(trials):
                following = [item[2] for item in trials[i + 1:]]
                rows = capture_trial(probe, folder, title, True, running, close_wait, following, held_display=display)
                window = rows[0][1]
                if window in windows:
                    raise RuntimeError("Windows Sheet closing captures reused the same compositor window")
                windows.add(window)
                info = json.loads((folder / "open-frame.json").read_text(encoding="utf-8"))
                geometry = tuple(info[k] for k in ("width", "height", "crop", "dpi", "qpc_hz")) + tuple(
                    info["geometry"][k] for k in ("client", "monitor", "work_area", "monitor_id")
                )
                if expected_geometry is not None and geometry != expected_geometry:
                    raise RuntimeError("Held Windows Sheet closing client geometry changed across captures")
                expected_geometry = geometry
                results.append((label, folder, rows))
            running.result()
        errors = []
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
    write(output / "report.md", lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", type=Path, required=True)
    parser.add_argument("--motion", action="store_true", help="Also diagnose the real opening and closing streams")
    parser.add_argument("--close-trials", action="store_true", help="Run all four fixed Windows Sheet close waits")
    parser.add_argument("--closing-checkpoints", type=Path, metavar="NEW_OUTPUT",
                        help="Capture original Windows Sheet closing checkpoints in a new directory")
    parser.add_argument("--closing-repeat", action="store_true",
                        help="Capture two fresh closing windows in one native test invocation")
    parser.add_argument("--presentmon", type=Path,
                        help="Use a checksum-pinned PresentMon binary in two unchanged 800 ms trials")
    desktop = parser.add_mutually_exclusive_group()
    desktop.add_argument("--desktop-duplication-smoke", type=Path,
                        help="Run a bounded one-frame smoke before the first fixed Windows Sheet close")
    desktop.add_argument("--desktop-duplication-stream", type=Path,
                         help="Collect bounded desktop-output ROI in the first fixed Windows Sheet trial")
    parser.add_argument("--held-desktop", action="store_true",
                        help="Temporarily hold a 96 DPI desktop large enough for the existing Sheet client")
    parser.add_argument("--sheet-scheduler", action="store_true",
                        help="Collect named WPR scheduling evidence over one 800 ms held-desktop cycle")
    parser.add_argument("--owned-native-deadline", type=int, metavar="SECONDS",
                        help="Own and bound the native test CLI process tree on the held Windows desktop")
    parser.add_argument("--sheet-phase-close", action="store_true",
                        help="Observe one held close with the opt-in native phase probe")
    args = parser.parse_args()
    if args.closing_repeat and args.closing_checkpoints is None:
        parser.error("--closing-repeat requires --closing-checkpoints")
    if args.closing_checkpoints is not None:
        if (args.motion or args.close_trials or args.presentmon is not None or args.held_desktop
                or args.desktop_duplication_smoke is not None or args.desktop_duplication_stream is not None
                or args.sheet_scheduler or args.sheet_phase_close or not args.owned_native_deadline
                or args.owned_native_deadline < 0):
            parser.error("--closing-checkpoints is standalone and requires a positive --owned-native-deadline")
        if sys.platform != "win32":
            parser.error("This diagnostic requires a Windows desktop session")
        title = json.loads((ROOT / "nsh.json").read_text(encoding="utf-8"))["window"]["title"]
        capture_closing_checkpoint(args.probe.resolve(strict=True), args.closing_checkpoints.resolve(),
                                   title, args.owned_native_deadline, repeat=args.closing_repeat)
        return
    phase_dir = os.environ.get("NSH_WINDOWS_SHEET_PHASE_DIR")
    if args.sheet_phase_close and (not phase_dir or not args.held_desktop
                                   or args.owned_native_deadline is None or args.sheet_scheduler):
        parser.error("--sheet-phase-close requires the patched held-host runner and its owned native deadline")
    if args.owned_native_deadline is not None and (not args.held_desktop or args.owned_native_deadline <= 0):
        parser.error("--owned-native-deadline requires --held-desktop and a positive deadline")
    if args.sheet_scheduler and not args.held_desktop:
        parser.error("--sheet-scheduler requires --held-desktop")
    if args.held_desktop and args.desktop_duplication_stream is None:
        parser.error("--held-desktop requires the fixed --desktop-duplication-stream diagnostic")
    if args.desktop_duplication_smoke is not None and args.presentmon is None:
        parser.error("--desktop-duplication-smoke requires the fixed --presentmon trials")
    if args.desktop_duplication_stream is not None and args.presentmon is None:
        parser.error("--desktop-duplication-stream requires the fixed --presentmon trials")
    if args.close_trials and not args.motion:
        parser.error("--close-trials requires --motion")
    if args.presentmon is not None and (not args.motion or args.close_trials):
        parser.error("--presentmon requires --motion and uses its own fixed trials")
    if sys.platform != "win32":
        parser.error("This diagnostic requires a Windows desktop session")
    folder = ROOT / "target" / "ui-motion" / "windows" / "sheet"
    prepare_output(folder)
    if args.owned_native_deadline is not None:
        (folder / "native-deadline.json").unlink(missing_ok=True)
    (folder.parent / "report.md").unlink(missing_ok=True)
    probe = args.probe.resolve(strict=True)
    with (folder / "wgc-preflight.log").open("w", encoding="utf-8") as log:
        subprocess.run([str(probe), "--check"], check=True, timeout=15, stdout=log, stderr=subprocess.STDOUT)
    title = json.loads((ROOT / "nsh.json").read_text(encoding="utf-8"))["window"]["title"]
    if args.sheet_scheduler:
        preflight = folder / "scheduler-preflight"
        preflight.mkdir()
        if not Scheduler(preflight).check():
            raise RuntimeError("Windows scheduling prerequisites are unverified. See scheduler-preflight/scheduler.json.")
    if args.held_desktop:
        with held_desktop(probe, folder) as display:
            capture_close_trials(probe, folder, title, args.presentmon,
                                 desktop_stream=args.desktop_duplication_stream, held_display=display,
                                 scheduler=args.sheet_scheduler, native_deadline=args.owned_native_deadline,
                                 phase_input=Path(phase_dir) / "phase-input.json" if args.sheet_phase_close else None)
        return
    if args.close_trials or args.presentmon is not None:
        capture_close_trials(probe, folder, title, args.presentmon,
                             desktop_smoke=args.desktop_duplication_smoke,
                             desktop_stream=args.desktop_duplication_stream)
        return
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
