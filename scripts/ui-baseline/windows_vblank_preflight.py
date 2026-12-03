"""Check the DWM QPC phase against a physical Desktop Duplication color control."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import csv
import ctypes as c
from ctypes import wintypes as w
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
import time

from windows_desktop_output import DesktopOutput, control_identity, controls_in_capture
from windows_held_desktop import held_desktop
from windows_phase_calibration import (
    CLIENT, IDENTITY, MODE, MONITOR, LiveCalibration, SheetROI, cadence, poll_rows, read_waits, replay,
)
from windows_present_statistics import correlate_present_statistics
from windows_sheet_desktop_evidence import ALIGNMENT_MS, verify_polls

TITLE = "NSH vblank preflight witness"
MIN_WITNESS_STATES = 8


class DwmTiming(c.Structure):
    # DWM_TIMING_INFO is packed. The fields through cRefresh are read here.
    # The rest of the declared structure is required for the SDK cbSize check.
    _pack_ = 1
    _fields_ = [(name, c.c_uint32 if width == 32 else c.c_uint64) for name, width in (
        ("cbSize", 32), ("refreshNumerator", 32), ("refreshDenominator", 32),
        ("qpcRefreshPeriod", 64), ("composeNumerator", 32), ("composeDenominator", 32),
        ("qpcVBlank", 64), ("cRefresh", 64), ("cDXRefresh", 32), ("qpcCompose", 64),
        ("cFrame", 64), ("cDXPresent", 32), ("cRefreshFrame", 64), ("cFrameSubmitted", 64),
        ("cDXPresentSubmitted", 32), ("cFrameConfirmed", 64), ("cDXPresentConfirmed", 32),
        ("cRefreshConfirmed", 64), ("cDXRefreshConfirmed", 32), ("cFramesLate", 64),
        ("cFramesOutstanding", 32),
    )] + [(name, c.c_uint64) for name in (
        "cFrameDisplayed", "qpcFrameDisplayed", "cRefreshFrameDisplayed", "cFrameComplete",
        "qpcFrameComplete", "cFramePending", "qpcFramePending", "cFramesDisplayed",
        "cFramesComplete", "cFramesPending", "cFramesAvailable", "cFramesDropped", "cFramesMissed",
        "cRefreshNextDisplayed", "cRefreshNextPresented", "cRefreshesDisplayed",
        "cRefreshesPresented", "cRefreshStarted", "cPixelsReceived", "cPixelsDrawn", "cBuffersEmpty",
    )]


def phase_quality(rows, witnesses, frequency):
    if frequency <= 0 or len(witnesses) < MIN_WITNESS_STATES or len(rows) < 2:
        raise ValueError("Not enough observed DWM and Desktop Duplication samples")
    stamps = [item["present_qpc"] for item in witnesses]
    if any(a >= b for a, b in zip(stamps, stamps[1:])):
        raise ValueError("Nonmonotonic desktop witness QPC")
    period = rows[0]["period_qpc"]
    if period <= 0 or any(row["hresult"] or row["period_qpc"] != period
                          or not 0 < row["before_qpc"] - period <= row["vblank_qpc"] <= row["after_qpc"] + period
                          or row["refresh_counter"] <= 0
                          or not 0 < row["before_qpc"] <= row["after_qpc"]
                          or 4 * (row["after_qpc"] - row["before_qpc"]) > period for row in rows):
        raise ValueError("DWM clock unavailable, unstable, or queried too slowly")
    if rows[0]["refresh_counter"] >= rows[-1]["refresh_counter"]:
        raise ValueError("DWM did not advance its refresh counter")
    for left, right in zip(rows, rows[1:]):
        ticks = right["vblank_qpc"] - left["vblank_qpc"]
        count = right["refresh_counter"] - left["refresh_counter"]
        if (not left["after_qpc"] <= right["before_qpc"] <= left["after_qpc"] + period
                or not 0 <= count <= 2 or ticks < 0 or abs(ticks - count * period) * 4 > period):
            raise ValueError("DWM polling hole or discontinuous vblank phase")
    if not rows[0]["before_qpc"] <= stamps[0] < stamps[-1] <= rows[-1]["after_qpc"]:
        raise ValueError("DWM samples do not bracket the actual color changes")
    residuals = []
    for stamp in stamps:
        anchor = min(rows, key=lambda row: abs(row["before_qpc"] - stamp))
        if abs(anchor["before_qpc"] - stamp) > period:
            raise ValueError("Desktop witness lacks nearby DWM timing")
        delta = (stamp - anchor["vblank_qpc"]) % period
        residuals.append(min(delta, period - delta))
    if 4 * max(residuals) > period:
        raise ValueError("Actual desktop color changes exceed a quarter-refresh phase residual")
    return {"period_qpc": period, "period_ms": 1000 * period / frequency,
            "absolute_residual_qpc": residuals, "planned_phase_fractions": ["1/4", "3/4"]}


def bind(lib, name, result, *args):
    fn = getattr(lib, name)
    fn.restype, fn.argtypes = result, args
    return fn


def wait_quality(rows, witnesses, frequency, refresh_hz):
    if frequency <= 0 or not 1 < refresh_hz <= 1000 or len(witnesses) < MIN_WITNESS_STATES or len(rows) < 3:
        raise ValueError("Not enough usable output waits and real color changes")
    period = (frequency + refresh_hz // 2) // refresh_hz
    stamps = [sample["present_qpc"] for sample in witnesses]
    ends = [row["after_qpc"] for row in rows]
    if (period <= 0 or any(a >= b for a, b in zip(stamps, stamps[1:]))
            or any(not 0 < row["before_qpc"] < row["after_qpc"] or row["hresult"] for row in rows)
            or not ends[0] <= stamps[0] < stamps[-1] <= ends[-1]):
        raise ValueError("DXGI waits do not bracket the color changes with valid QPC")
    for previous, row in zip(rows, rows[1:]):
        if (not previous["after_qpc"] <= row["before_qpc"] <= previous["after_qpc"] + period // 4
                or 4 * abs(row["after_qpc"] - previous["after_qpc"] - period) > period
                or 2 * (row["after_qpc"] - row["before_qpc"]) < period):
            raise ValueError("Output wait cadence contains an immediate return, jitter, or a missed refresh")
    residuals = [min(abs(wake - stamp) for wake in ends) for stamp in stamps]
    if 4 * max(residuals) > period:
        raise ValueError("Actual desktop color changes exceed a quarter-refresh wake residual")
    return {"period_qpc": period, "period_ms": 1000 * period / frequency, "observed_waits": len(rows),
            "absolute_residual_qpc": residuals, "planned_phase_fractions": ["1/4", "3/4"]}


def run_control(args, original, poll=None, *, interval=0.002):
    command = [str(args.wgc_probe), "--present-control", TITLE, str(original), "--held-geometry"]
    if args.indexed_colors:
        command.append("--indexed-colors")
    if args.compare_one_period_dd:
        command.append("--paced-1p")
        if getattr(args, "present_statistics", False):
            command.append("--present-statistics")
    with (args.output / "present-control.log").open("wb") as log, subprocess.Popen(
        command,
        stdout=log, stderr=subprocess.STDOUT,
    ) as process:
        deadline = time.monotonic() + 5
        while process.poll() is None and time.monotonic() < deadline:
            if poll is not None:
                poll()
            time.sleep(interval)
        if process.poll() is None:
            process.kill()
        result = process.wait(timeout=1)
    return result


@contextmanager
def output_waiter(executable, observer_layout, folder):
    with (folder / "wait-vblank.json").open("wb") as stdout, (folder / "wait-vblank.log").open("wb") as log:
        child = subprocess.Popen(
            [str(executable), "--wait-vblank", str(observer_layout["hwnd"]), str(observer_layout["pid"]), str(folder)],
            stdin=subprocess.DEVNULL, stdout=stdout, stderr=log,
        )
    try:
        deadline = time.monotonic() + 2
        while not (folder / "wait-ready").is_file():
            if child.poll() is not None or time.monotonic() >= deadline:
                raise ValueError("DXGI waiter never completed two real calls; see wait-vblank.json")
            time.sleep(0.005)
        layout = json.loads((folder / "wait-layout.json").read_text(encoding="utf-8"))
        identity = ("hwnd", "pid", "monitor_id", "adapter_luid", "qpc_hz", "monitor", "client")
        if any(layout[key] != observer_layout[key] for key in identity):
            raise ValueError("DXGI waiter attached to a different output, window, or clock")
        yield layout
    finally:
        try:
            (folder / "wait-stop").touch()
            child.wait(timeout=1)
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=1)
    receipt = json.loads((folder / "wait-vblank.json").read_text(encoding="utf-8"))
    if child.returncode or receipt["status"] != "vblank-wait":
        raise ValueError("DXGI waiter did not finish cleanly; see wait-vblank.json")


def observe_control(args, target, frequency, counter, calibration=None):
    folder = args.output
    original = folder / "present-control.jsonl"
    observer = DesktopOutput(folder, args.desktop_probe, original, observer_mode=args.observer_mode)
    try:
        observer.start(TITLE)
        if "reason" in observer.state or observer.layout["hwnd"] != target or observer.layout["pid"] != os.getpid():
            raise ValueError(observer.state.get("reason", "Output is not bound to the native witness HWND"))
        if observer.layout["qpc_hz"] != frequency or observer.layout["monitor"][:2] != [0, 0]:
            raise ValueError("Desktop Duplication monitor or QPC does not match the primary witness")
        if args.wait_vblank:
            with output_waiter(args.desktop_probe, observer.layout, folder) as layout:
                if calibration is not None or args.compare_one_period_dd:
                    if layout["monitor"] != MONITOR or layout["client"] != CLIENT or layout["refresh_hz"] != 64:
                        raise ValueError("The Win32 witness does not match the held Sheet output and client")
                if calibration is None:
                    result = run_control(args, original)
                else:
                    calibration.frequency, calibration.period = frequency, frequency // layout["refresh_hz"]
                    calibration.identity = {key: layout[key] for key in IDENTITY}
                    result = run_control(args, original, calibration.poll, interval=0.00025)
                if args.indexed_colors:
                    # Retain the existing guard after the last real color.
                    time.sleep(0.025)
        else:
            timing = bind(c.WinDLL("dwmapi"), "DwmGetCompositionTimingInfo", c.c_int32, w.HWND, c.POINTER(DwmTiming))
            raw_timing = DwmTiming()
            raw_timing.cbSize = c.sizeof(raw_timing)
            rows = []

            def poll():
                before = counter()
                hr = timing(None, c.byref(raw_timing))
                rows.append({"before_qpc": before, "after_qpc": counter(), "hresult": hr,
                             "period_qpc": raw_timing.qpcRefreshPeriod, "vblank_qpc": raw_timing.qpcVBlank,
                             "refresh_counter": raw_timing.cRefresh})

            poll()
            result = run_control(args, original, poll)
            poll()
            with (folder / "dwm-timing.csv").open("w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(file, rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
        if result:
            raise ValueError(f"Original DXGI color control failed with exit {result}")
    finally:
        observer.stop()
        observer.done.set()
        if observer.thread is not None:
            observer.thread.join(1)
        if observer.process is not None:
            try:
                observer.process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                observer.process.kill()
                observer.process.wait(timeout=1)
    receipt = json.loads((observer.folder / "observer.json").read_text(encoding="utf-8"))
    if observer.process.returncode or receipt["status"] != "desktop-stream":
        raise ValueError("Desktop Duplication did not complete; see observer.json")
    if calibration is not None or args.compare_one_period_dd:
        return observer.folder
    with (observer.folder / "polls.csv").open(newline="", encoding="utf-8") as file:
        polls = [{k: v if k == "kind" else int(v) for k, v in row.items()} for row in csv.DictReader(file)]
    witnesses = controls_in_capture(observer.folder, observer.layout, original, polls)
    if any(poll["kind"] == "error" for poll in polls) or any(
        poll["accumulated_frames"] != 1 for poll in polls if
        witnesses[0]["present_qpc"] <= poll["present_qpc"] <= witnesses[-1]["present_qpc"]
    ):
        raise ValueError("Desktop output lost acquisition coverage during the color control")
    if args.wait_vblank:
        with (folder / "wait-vblank.csv").open(newline="", encoding="utf-8") as file:
            rows = [{key: int(value) for key, value in row.items()} for row in csv.DictReader(file)]
        quality = wait_quality(rows, witnesses, frequency, layout["refresh_hz"])
    else:
        quality = phase_quality(rows, witnesses, frequency)
    return observer.layout, witnesses, quality


def native_preflight(args):
    user = c.WinDLL("user32", use_last_error=True)
    kernel = c.WinDLL("kernel32")
    query = bind(kernel, "QueryPerformanceCounter", w.BOOL, c.POINTER(c.c_int64))
    qpf = bind(kernel, "QueryPerformanceFrequency", w.BOOL, c.POINTER(c.c_int64))

    def clock(fn):
        ticks = c.c_int64()
        if not fn(c.byref(ticks)):
            raise OSError("QueryPerformance clock unavailable")
        return ticks.value

    awareness = bind(user, "SetThreadDpiAwarenessContext", c.c_void_p, c.c_void_p)
    metrics = bind(user, "GetSystemMetrics", c.c_int, c.c_int)
    if not awareness(c.c_void_p(-4)) or metrics(80) != 1:
        raise ValueError("Expected one per-monitor-DPI-aware interactive Windows output")
    create = bind(user, "CreateWindowExW", w.HWND, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD,
                  c.c_int, c.c_int, c.c_int, c.c_int, w.HWND, w.HMENU, w.HINSTANCE, c.c_void_p)
    destroy = bind(user, "DestroyWindow", w.BOOL, w.HWND)
    instance = bind(kernel, "GetModuleHandleW", w.HINSTANCE, w.LPCWSTR)
    # The held client in the Sheet receipt starts at (8, 31) within a 1044 × 788 frame.
    x, y, width, height = (0, 0, 1044, 788) if args.sheet_calibration else (32, 32, 640, 480)
    hwnd = create(0, "STATIC", TITLE, 0x10CF0000, x, y, width, height, None, None, instance(None), None)
    if not hwnd:
        raise c.WinError(c.get_last_error())
    try:
        peek = bind(user, "PeekMessageW", w.BOOL, c.POINTER(w.MSG), w.HWND, w.UINT, w.UINT, w.UINT)
        dispatch = bind(user, "DispatchMessageW", c.c_ssize_t, c.POINTER(w.MSG))
        message = w.MSG()
        frequency = clock(qpf)
        counter = lambda: clock(query)
        calibration = (LiveCalibration(args.output, counter, prearm=args.prearm_dd_readback)
                       if args.sheet_calibration and not args.compare_one_period_dd else None)
        with ThreadPoolExecutor(max_workers=1) as worker:
            work = worker.submit(observe_control, args, hwnd, frequency, counter, calibration)
            try:
                while not work.done():
                    while peek(c.byref(message), None, 0, 0, 1):
                        dispatch(c.byref(message))
                    if calibration is not None:
                        calibration.pump()
                    time.sleep(0.00025 if calibration is not None else 0.003)
                observed = work.result()
            finally:
                if calibration is not None:
                    try:
                        calibration.pump()
                    finally:
                        (args.output / "phase-calibration-native.json").write_text(
                            json.dumps(calibration.receipt(), indent=2) + "\n", encoding="utf-8")
        if calibration is not None or args.compare_one_period_dd:
            return observed
        monitor, witnesses, result = observed
        return {"status": "phase-correlated-control", "monitor": monitor,
                "qpc_hz": frequency, "witnesses": witnesses, **result}
    finally:
        destroy(hwnd)


def readback_times(rows, timing, profile):
    desktop = [row for row in rows if row["kind"] == "desktop"]
    if [sample["begin_qpc"] for sample in timing] != [row["begin_qpc"] for row in desktop] or not desktop:
        raise ValueError("Readback timing must identify each original acquired desktop frame")
    active_maps = {}
    history = []
    for poll, sample in zip(desktop, timing):
        begin, acquired, released = (poll[key] for key in ("begin_qpc", "acquired_qpc", "released_qpc"))
        copied, submitted, map_begin, map_end, slot = (
            sample[key] for key in ("copied_qpc", "submitted_qpc", "map_begin_qpc", "map_end_qpc", "slot"))
        common = 0 < begin <= acquired <= copied <= submitted and map_begin <= map_end
        if profile == "blocking":
            valid = slot == -1 and copied == submitted <= map_begin <= map_end <= released
        else:
            valid = (0 <= slot < 4 and submitted <= released <= map_begin
                     and active_maps.get(slot, 0) <= acquired
                     and (not history or history[-1]["map_end_qpc"] <= map_begin))
            active_maps[slot] = map_end
        if not common or not valid:
            raise ValueError("Readback timing violates duplication lease or staging ownership")
        history.append({**sample, "released_qpc": released, "lease_qpc": released - acquired,
                        "copy_qpc": copied - acquired, "submit_qpc": submitted - copied,
                        "map_qpc": map_end - map_begin})
    return history


def observed_color_indices(desktop, calls, witnesses):
    raw = (desktop / "control.rgb").read_bytes()
    sequences = []
    for witness in witnesses:
        index = witness["raw_index"]
        image = raw[index * 768:(index + 1) * 768]
        if len(image) != 768:
            raise ValueError("Indexed witness references missing original pixels")
        indices = []
        for candidate in range(16):
            color = ((204 if candidate % 2 else 51) + 4 * (candidate // 4) - 6,
                     76 + 4 * (candidate % 4) - 6, 51 if candidate % 2 else 204)
            if all(abs(value - color[component % 3]) <= 1 for component, value in enumerate(image)):
                indices.append(candidate)
        if len(indices) != 1 or witness["present_qpc"] < calls[indices[0]]["before_qpc"]:
            raise ValueError("An indexed original color is ambiguous or predates its own present")
        sequences.append(indices[0])
    return sequences


def indexed_color_evidence(desktop, calls, witnesses):
    if observed_color_indices(desktop, calls, witnesses) != list(range(16)):
        raise ValueError("Desktop duplication did not retain every indexed color in original order")


def readback_report(profile, folder, desktop, *, prearm=False):
    # Keep the arm, color, mode and phase replay as an independent result.
    try:
        phase = replay(folder, desktop, prearm=prearm)
    except (ValueError, KeyError, TypeError, OSError, IndexError, csv.Error) as error:
        phase = {"status": "unverified", "reason": str(error)}
    layout = json.loads((desktop / "layout.json").read_text(encoding="utf-8"))
    rows = poll_rows(desktop)
    with (desktop / "readback-timing.csv").open(newline="", encoding="utf-8") as file:
        timing = [{key: int(value) for key, value in row.items()} for row in csv.DictReader(file)]
    history = readback_times(rows, timing, profile)
    control = folder / "present-control.jsonl"
    _, _, *calls, _ = [json.loads(line) for line in control.read_text().splitlines()]
    if [item["color_index"] for item in calls] != list(range(16)):
        raise ValueError("No complete original indexed DXGI Present control")
    witnessed = controls_in_capture(desktop, layout, control, rows)
    summary = {"phase": phase, "layout": layout, "desktop_polls": len(history), "indexed_colors_verified": False}
    for key in ("lease_qpc", "copy_qpc", "submit_qpc", "map_qpc"):
        values = [entry[key] for entry in history]
        summary[key] = {"median": median(values), "max": max(values)}
    try:
        indexed_color_evidence(desktop, calls, witnessed)
        summary["indexed_colors_verified"] = True
        normalized = [
            {**row, "start_qpc": row["begin_qpc"], "end_qpc": row["released_qpc"],
             "kind": "pointer-only" if row["kind"] == "pointer" else row["kind"]}
            for row in rows
        ]
        stamps = [row["present_qpc"] for row in witnessed]
        verify_polls(normalized, stamps[0], stamps[-1], layout["qpc_hz"], SheetROI(desktop, layout))
    except (ValueError, KeyError, TypeError, OSError, IndexError) as error:
        summary.update(coverage="unverified", coverage_reason=str(error))
    else:
        summary.update(coverage="loss-free-indexed-output")
    return summary


def measured_readback(args, profile, folder):
    options = argparse.Namespace(**(vars(args) | {"output": folder, "observer_mode": f"--observe-{profile}"}))
    with held_desktop(args.wgc_probe, folder) as display:
        if display["monitor"] != MONITOR or display["mode"] != MODE:
            raise ValueError("Expected the original 1440 × 900, 64 Hz held Sheet display")
        desktop = native_preflight(options)
    return readback_report(profile, folder, desktop, prearm=args.prearm_dd_readback)


def compare_readback(args):
    profiles = {}
    for profile in ("blocking", "deferred"):
        folder = args.output / profile
        folder.mkdir()
        try:
            profiles[profile] = measured_readback(args, profile, folder)
        except (OSError, ValueError, KeyError, TypeError, IndexError, csv.Error, subprocess.SubprocessError) as error:
            profiles[profile] = {"coverage": "unverified", "reason": str(error)}
    blocking, deferred = profiles["blocking"], profiles["deferred"]
    stable_output = "layout" in blocking and "layout" in deferred and all(
        blocking["layout"][key] == deferred["layout"][key] for key in IDENTITY if key not in ("pid", "hwnd"))
    observed = (stable_output and blocking["indexed_colors_verified"]
                and deferred["coverage"] == "loss-free-indexed-output"
                and deferred["lease_qpc"]["median"] < blocking["lease_qpc"]["median"])
    return {"status": "deferred-output-observed" if observed else "unverified",
            "profiles": profiles, "same_output": stable_output, "formal_sheet_gate": "unchanged"}


def control_cadence(calls, frequency):
    period = (frequency + 32) // 64
    if (period < 8 or [row["color_index"] for row in calls] != list(range(16))
            or any(row["hresult"] or not 0 < row.get("deadline_qpc", 0) <= row["before_qpc"] < row["after_qpc"]
                   for row in calls)
            or any(a["after_qpc"] >= b["before_qpc"] for a, b in zip(calls, calls[1:]))):
        raise ValueError("Missing original paced indexed Presents")
    deadlines = [row["deadline_qpc"] for row in calls]
    submits = [row["before_qpc"] for row in calls]
    if any(abs(64 * (deadline - deadlines[0]) - frequency * index) >= 64
           for index, deadline in enumerate(deadlines)):
        raise ValueError("Indexed Present deadlines do not follow the held refresh rate")
    lag = [stamp - deadline for stamp, deadline in zip(submits, deadlines)]
    deltas = [b - a for a, b in zip(submits, submits[1:])]
    stable = max(lag) * 8 <= period and all(abs(delta - period) * 4 <= period for delta in deltas)
    return {"stable": stable, "period_qpc": period, "submit_delta_qpc": deltas, "deadline_lag_qpc": lag}


def one_period_census(folder, desktop, timeout, report, *, present_statistics=False):
    layout = json.loads((desktop / "layout.json").read_text(encoding="utf-8"))
    receipt = json.loads((desktop / "observer.json").read_text(encoding="utf-8"))
    if (receipt["status"] != "desktop-stream"
            or any(receipt[k] != layout[k] for k in ("pid", "hwnd", "qpc_hz", "adapter_luid"))
            or receipt["monitor"] != layout["monitor_id"] or receipt["desktop_coordinates"] != MONITOR
            or layout["monitor"] != MONITOR or layout["client"] != CLIENT or layout["poll_timeout_ms"] != timeout):
        raise ValueError("Original duplication receipt does not match the held output or requested profile")
    report["layout"] = layout
    frequency = layout["qpc_hz"]
    control = folder / "present-control.jsonl"
    metadata, native_control, *calls, shutdown = [
        json.loads(line) for line in control.read_text(encoding="utf-8").splitlines()
    ]
    control_identity(layout, metadata, native_control)
    if metadata["driver"] not in ("hardware", "warp"):
        raise ValueError("Unknown native DXGI Present control driver")
    report["control"] = {"driver": metadata["driver"], **control_cadence(calls, frequency)}
    period = report["control"]["period_qpc"]
    waiter = json.loads((folder / "wait-layout.json").read_text(encoding="utf-8"))
    if any(waiter[key] != layout[key] for key in IDENTITY) or waiter["refresh_hz"] != 64:
        raise ValueError("Independent DXGI WaitForVBlank measured a different output")
    waits = read_waits(folder / "wait-vblank.csv")
    steps = cadence(waits, period)
    start, end = calls[0]["before_qpc"], calls[-1]["after_qpc"]
    if (any(row[2] for row in waits) or not waits[0][1] <= start < end < shutdown["destroyed_qpc"] <= waits[-1][1]):
        raise ValueError("Independent DXGI WaitForVBlank did not bracket the native color control")
    report["independent_waits"] = {
        "end_qpc_and_periods_during_control": [[row[1], step] for row, step in zip(waits, steps)
                                               if row[1] >= start and row[0] <= end]
    }
    rows = poll_rows(desktop)
    with (desktop / "readback-timing.csv").open(newline="", encoding="utf-8") as file:
        timing = [{key: int(value) for key, value in row.items()} for row in csv.DictReader(file)]
    history = readback_times(rows, timing, "deferred")
    leases = [entry["lease_qpc"] for entry in history]
    report["deferred_lease_qpc"] = {"median": median(leases), "max": max(leases)}
    if any(row["hresult"] != (0x887A0027 if row["kind"] == "timeout" else 0) for row in rows):
        raise ValueError("Original Desktop Duplication HRESULT contradicts the recorded poll")
    witnessed = controls_in_capture(desktop, layout, control, rows)
    stamps = [row["present_qpc"] for row in witnessed]
    colors = observed_color_indices(desktop, calls, witnessed)
    indices = {row["raw_index"]: color for row, color in zip(witnessed, colors)}
    report["desktop_colors"] = [
        {"last_present_qpc": row["present_qpc"], "raw_index": row["control_index"],
         "accumulated_frames": row["accumulated_frames"], "color_index": indices[row["control_index"]]}
        for row in rows if row["control_index"] in indices
    ]
    if present_statistics:
        try:
            path = control.with_suffix(".frame-statistics.csv")
            report["present_statistics"] = correlate_present_statistics(
                path, calls, report["desktop_colors"], period, shutdown["destroyed_qpc"], native_control, frequency)
        except (OSError, ValueError, KeyError, TypeError, csv.Error) as error:
            report["present_statistics"] = {"status": "inconclusive", "reason": str(error)}
    if colors != list(range(16)):
        raise ValueError("Desktop duplication did not retain every indexed color in original order")
    report["indexed_colors_verified"] = True
    deltas = [b - a for a, b in zip(stamps, stamps[1:])]
    report["desktop_delta_qpc"] = deltas
    report["submit_to_desktop_qpc"] = [stamp - call["before_qpc"] for stamp, call in zip(stamps, calls)]
    normalized = [
        {**row, "start_qpc": row["begin_qpc"], "end_qpc": row["released_qpc"],
         "kind": "pointer-only" if row["kind"] == "pointer" else row["kind"]}
        for row in rows
    ]
    margin = frequency * ALIGNMENT_MS // 1000
    first = max((row["start_qpc"] for row in normalized if row["start_qpc"] <= stamps[0] - margin), default=0)
    last = min((row["end_qpc"] for row in normalized if row["end_qpc"] >= stamps[-1] + margin), default=0)
    if not first or not last:
        raise ValueError("Desktop polls do not cover the guarded interval")
    # Validate whole original polls bracketing both edges, including the
    # measured gap when an edge falls between nonblocking calls.
    verify_polls(normalized, first + margin, last - margin, frequency, SheetROI(desktop, layout))
    report["guarded_poll_qpc"] = [first, last]
    if not report["control"]["stable"] or any(abs(delta - period) * 4 > period for delta in deltas):
        raise ValueError("Original DXGI submits or desktop color changes are outside single-refresh cadence")
    report["coverage"] = "loss-free-one-period-output"


def compare_one_period(args):
    profiles = {}
    with held_desktop(args.wgc_probe, args.output) as display:
        if display["monitor"] != MONITOR or display["mode"] != MODE:
            raise ValueError("Expected the original 1440 × 900, 64 Hz held Sheet display")
        for profile, timeout in (("deferred-5ms", 5), ("deferred-0ms", 0)):
            folder = args.output / profile
            folder.mkdir()
            report = profiles[profile] = {"coverage": "unverified"}
            mode = "--observe-deferred-zero" if timeout == 0 else "--observe-deferred"
            options = argparse.Namespace(**(vars(args) | {"output": folder, "observer_mode": mode}))
            try:
                desktop = native_preflight(options)
                report["desktop_evidence"] = desktop.name
                one_period_census(folder, desktop, timeout, report,
                                  present_statistics=getattr(args, "present_statistics", False))
            except (OSError, ValueError, KeyError, TypeError, IndexError, csv.Error, subprocess.SubprocessError) as error:
                report["reason"] = str(error)
    default, nonblocking = profiles.values()
    stable_output = all("layout" in profile for profile in profiles.values()) and all(
        default["layout"][key] == nonblocking["layout"][key] for key in IDENTITY if key not in ("pid", "hwnd"))
    comparable = (stable_output and all(
        profile.get("control", {}).get("stable") and profile.get("independent_waits") for profile in profiles.values())
        and default["control"]["driver"] == nonblocking["control"]["driver"])
    usable = [name for name, profile in profiles.items() if profile["coverage"] == "loss-free-one-period-output"]
    return {"status": "one-period-desktop-observed" if comparable and usable else "unverified",
            "profiles": profiles, "same_output": stable_output, "comparable_controls": comparable,
            "one_period_profiles": usable, "formal_sheet_gate": "unchanged"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-sha", required=True)
    parser.add_argument("--wgc-probe", type=Path, required=True)
    parser.add_argument("--desktop-probe", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--wait-vblank", action="store_true",
                      help="Use output-specific DXGI waits in place of DWM timing queries")
    mode.add_argument("--sheet-calibration", action="store_true",
                      help="Compare one-period and isolated two-period waits on the held Sheet display without an app")
    mode.add_argument("--compare-dd-readback", action="store_true",
                      help="Compare measured blocking and deferred Desktop Duplication without a native app")
    mode.add_argument("--prearm-dd-readback", action="store_true",
                      help="Test a live pre-arm cadence check with the deferred Desktop Duplication observer")
    mode.add_argument("--compare-one-period-dd", action="store_true",
                      help="Compare bounded nonblocking and 5 ms deferred acquisition of native 64 Hz colors")
    parser.add_argument("--present-statistics", action="store_true",
                        help="Record an independent DXGI present ID/QPC census during the no-app 64 Hz control")
    args = parser.parse_args()
    if args.present_statistics and not args.compare_one_period_dd:
        parser.error("--present-statistics requires --compare-one-period-dd")
    args.observer_mode = "--observe"
    args.indexed_colors = args.compare_dd_readback or args.prearm_dd_readback or args.compare_one_period_dd
    args.sheet_calibration = args.sheet_calibration or args.indexed_colors
    args.wait_vblank = args.wait_vblank or args.sheet_calibration
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=False)
    report = {"source": args.source_sha, "clock": "dxgi-wait" if args.wait_vblank else "dwm"}
    try:
        if sys.platform != "win32":
            raise ValueError("An interactive Windows desktop is required")
        if args.compare_one_period_dd:
            report.update(compare_one_period(args))
        elif args.prearm_dd_readback:
            deferred = measured_readback(args, "deferred", args.output)
            good = (deferred["coverage"] == "loss-free-indexed-output"
                    and deferred["phase"]["status"] == "1p-prearm-calibration")
            report.update(status="prearm-deferred-observed" if good else "unverified",
                          deferred=deferred, formal_sheet_gate="unchanged")
        elif args.compare_dd_readback:
            report.update(compare_readback(args))
        elif args.sheet_calibration:
            with held_desktop(args.wgc_probe, args.output) as display:
                if display["monitor"] != MONITOR or display["mode"] != MODE:
                    raise ValueError("Expected the original 1440 × 900, 64 Hz held Sheet display")
                desktop = native_preflight(args)
            report.update(replay(args.output, desktop))
        else:
            report.update(native_preflight(args))
    except (OSError, ValueError, KeyError, TypeError, IndexError, csv.Error, subprocess.SubprocessError) as error:
        report.update(status="unverified", reason=str(error))
    result = json.dumps(report, indent=2)
    (args.output / "report.json").write_text(result + "\n", encoding="utf-8")
    print(result, flush=True)
    expected = "2p-dry-calibration" if args.sheet_calibration else "phase-correlated-control"
    if args.compare_dd_readback:
        expected = "deferred-output-observed"
    if args.prearm_dd_readback:
        expected = "prearm-deferred-observed"
    if args.compare_one_period_dd:
        expected = "one-period-desktop-observed"
    return int(report["status"] != expected)


if __name__ == "__main__":
    raise SystemExit(main())
