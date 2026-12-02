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
import subprocess
import sys
import time

from windows_desktop_output import DesktopOutput, controls_in_capture
from windows_held_desktop import held_desktop
from windows_phase_calibration import CLIENT, IDENTITY, MODE, MONITOR, LiveCalibration, replay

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
    with (args.output / "present-control.log").open("wb") as log, subprocess.Popen(
        [str(args.wgc_probe), "--present-control", TITLE, str(original), "--held-geometry"],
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
    observer = DesktopOutput(folder, args.desktop_probe, original)
    try:
        observer.start(TITLE)
        if "reason" in observer.state or observer.layout["hwnd"] != target or observer.layout["pid"] != os.getpid():
            raise ValueError(observer.state.get("reason", "Output is not bound to the native witness HWND"))
        if observer.layout["qpc_hz"] != frequency or observer.layout["monitor"][:2] != [0, 0]:
            raise ValueError("Desktop Duplication monitor or QPC does not match the primary witness")
        if args.wait_vblank:
            with output_waiter(args.desktop_probe, observer.layout, folder) as layout:
                if calibration is None:
                    result = run_control(args, original)
                else:
                    if layout["monitor"] != MONITOR or layout["client"] != CLIENT or layout["refresh_hz"] != 64:
                        raise ValueError("The Win32 witness does not match the held Sheet output and client")
                    calibration.frequency, calibration.period = frequency, frequency // layout["refresh_hz"]
                    calibration.identity = {key: layout[key] for key in IDENTITY}
                    result = run_control(args, original, calibration.poll, interval=0.00025)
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
    if calibration is not None:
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
        calibration = LiveCalibration(args.output, counter) if args.sheet_calibration else None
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
        if calibration is not None:
            return observed
        monitor, witnesses, result = observed
        return {"status": "phase-correlated-control", "monitor": monitor,
                "qpc_hz": frequency, "witnesses": witnesses, **result}
    finally:
        destroy(hwnd)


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
    args = parser.parse_args()
    args.wait_vblank = args.wait_vblank or args.sheet_calibration
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=False)
    report = {"source": args.source_sha, "clock": "dxgi-wait" if args.wait_vblank else "dwm"}
    try:
        if sys.platform != "win32":
            raise ValueError("An interactive Windows desktop is required")
        if args.sheet_calibration:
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
    return int(report["status"] != expected)


if __name__ == "__main__":
    raise SystemExit(main())
