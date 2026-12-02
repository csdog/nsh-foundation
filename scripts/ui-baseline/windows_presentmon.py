"""Correlate Windows display Present events with original WGC samples."""

import csv
import ctypes
from hashlib import file_digest
import json
import locale
import math
import os
import platform
import re
import subprocess
import time
from uuid import uuid4


VERSION = "2.3.1"
SHA256 = "364e5d98d4d134bd54dd25c22ed2ca2f4883f8bc3ed6502bee0c151e3436d30c"
LOSS = re.compile(r"([1-9]\d*) (?:ETW (?:buffers|events) were lost|overflowed present events)", re.I)
# WGC timestamps in the validation run were quantized to 15.625 ms. Keep a
# larger guard on both sides of a gap and require separate display anchors.
MARGIN_MS = 20


def verified_binary(path):
    with path.open("rb") as binary:
        if file_digest(binary, "sha256").hexdigest() != SHA256:
            raise ValueError(f"PresentMon {VERSION} SHA-256 mismatch")
    return path.resolve()


def output_encoding(path):
    with path.open("rb") as file:
        return "utf-16" if file.read(2) in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"


def read_rows(path, required):
    with path.open(newline="", encoding=output_encoding(path)) as file:
        rows = csv.DictReader(file)
        if not required <= set(rows.fieldnames or ()):
            raise ValueError(f"Unexpected columns in {path.name}")
        return list(rows)


def owner_presents(rows, pid, qpf, start_ms, end_ms, mode):
    presents = []
    apps, chains = set(), set()
    for row in rows:
        if int(row["ProcessID"]) != pid:
            continue
        ticks = int(row["QPCTime"])
        submit = ticks * 1000 / qpf
        # A second window can share the first window's host PID.
        if not start_ms <= submit <= end_ms:
            continue
        off = float(row["msUntilDisplayed"]) if mode == "display" else 0
        if (row["Dropped"] not in ("0", "1") or ticks <= 0 or not math.isfinite(off) or off < 0
                or row["Runtime"] != "DXGI" or int(row["SyncInterval"]) != 1):
            raise ValueError("Inconclusive DXGI SyncInterval or timing in an owner PresentMon row")
        apps.add(row["Application"])
        chains.add(row["SwapChainAddress"])
        dropped = row["Dropped"] == "1"
        display = submit + off if not dropped and off > 0 else None
        presents.append((ticks, submit, display, dropped))
    if not presents:
        raise ValueError("No owner PID events in the measured QPC range")
    if len(apps) != 1 or not all(apps) or len(chains) != 1 or int(next(iter(chains)), 16) == 0:
        raise ValueError(f"Cannot attribute owner PID to one application and swap chain ({sorted(chains)})")
    return next(iter(apps)), next(iter(chains)), presents


def match_control(folder, rows, before, trace_start_ns, mode):
    with (folder / "present-control.jsonl").open(encoding="utf-8") as file:
        metadata, control, *calls, shutdown = (json.loads(line) for line in file)
    pid, hwnd = control["pid"], control["hwnd"]
    target = before["pid"], before["hwnd"]
    qpf = before["qpc_hz"]
    if (min(pid, hwnd, qpf) <= 0 or pid == target[0] or hwnd == target[1]
            or (metadata["target_pid"], metadata["target_hwnd"]) != target
            or metadata["qpc_hz"] != qpf or len(calls) <= 3):
        raise ValueError("Invalid Present control window, clock, or call count")
    if not before.get("geometry") or metadata["target_geometry"] != before["geometry"]:
        raise ValueError("Sheet monitor, foreground, window, or client changed before WGC capture")
    bounds = [(row["before_qpc"], row["after_qpc"]) for row in calls]
    if (any(row["hresult"] != 0 for row in calls) or any(not 0 < a < b for a, b in bounds)
            or any(b >= c for (_, b), (c, _) in zip(bounds, bounds[1:]))):
        raise ValueError("Invalid Present control call timing or HRESULT")

    ack = read_rows(folder / "wgc-boundaries.csv", {"phase", "acknowledgement_qpc_ns", "status"})[0]
    ack_ns = int(ack["acknowledgement_qpc_ns"])
    before_ns = bounds[0][0] * 1_000_000_000 // qpf
    after_ns = bounds[-1][1] * 1_000_000_000 // qpf
    capture_ns = before["receive_qpc"] * 1_000_000_000 // qpf
    destroyed_ns = shutdown["destroyed_qpc"] * 1_000_000_000 // qpf
    if (ack["phase"] != "before" or ack["status"] != "captured"
            or not trace_start_ns <= before_ns < after_ns <= destroyed_ns < capture_ns <= ack_ns):
        raise ValueError("Present control calls and destruction must precede the first WGC receipt")
    app, chain, presents = owner_presents(rows, pid, qpf, before_ns / 1e6, after_ns / 1e6, mode)
    matches = sum(any(left <= ticks <= right and not dropped
                      and (mode == "submit" or (display is not None and display <= capture_ns / 1e6))
                      for ticks, _, display, dropped in presents) for left, right in bounds)
    if matches < 3:
        raise ValueError(f"Present control matched {matches} {mode} event(s), fewer than three")
    return {"status": "verified", "application": app, "swap_chain": chain,
            "native": {**metadata, **control, **shutdown}, "successful_native_calls": len(calls), "matched_calls": matches}


def correlate(folder, rows, trace_start_ns, mode):
    endpoints = {phase: json.loads((folder / f"{phase}-frame.json").read_text(encoding="utf-8"))
                 for phase in ("before", "open", "settled")}
    initial = endpoints["before"]
    pid, hwnd, qpf = (initial[key] for key in ("pid", "hwnd", "qpc_hz"))
    if min(pid, hwnd, qpf) <= 0 or any((row["pid"], row["hwnd"], row["qpc_hz"]) != (pid, hwnd, qpf)
                                      for row in endpoints.values()):
        raise ValueError("WGC window owner or QPC frequency changed")
    launch_ms = trace_start_ns / 1e6
    before_ms = initial["receive_qpc"] * 1000 / qpf
    settled_ms = endpoints["settled"]["receive_qpc"] * 1000 / qpf
    if not 0 < launch_ms < before_ms < settled_ms:
        raise ValueError("Invalid WGC trace launch and settled checkpoint QPC bounds")

    app, chain, presents = owner_presents(rows, pid, qpf, before_ms, settled_ms, mode)
    displays = sorted({display for _, _, display, _ in presents if display is not None})

    phases = {}
    for phase, start, end in (("opening", "before", "open"), ("closing", "open", "settled")):
        rows = read_rows(folder / f"{phase}-pts.csv", {"frame_100ns", "raw_index", "receive_qpc"})
        times = [int(row["frame_100ns"]) for row in rows]
        indices = [int(row["raw_index"]) for row in rows]
        receives = [int(row["receive_qpc"]) for row in rows]
        if (len(rows) < 2 or times[0] != endpoints[start]["frame_100ns"]
                or times[-1] != endpoints[end]["frame_100ns"] or indices[0] != 0
                or receives[0] != endpoints[start]["receive_qpc"] or receives[-1] != endpoints[end]["receive_qpc"]
                or any(b <= a for a, b in zip(times, times[1:]))
                or any(b not in (a, a + 1) for a, b in zip(indices, indices[1:]))
                or any(not -MARGIN_MS <= receive * 1000 / qpf - wgc / 10_000 <= 250
                       for receive, wgc in zip(receives, times))):
            raise ValueError(f"Invalid WGC {phase} boundaries or QPC offsets")

        phase_displays = [stamp for stamp in displays if times[0] / 10_000 <= stamp <= times[-1] / 10_000]
        gaps = []
        last_change = indices.index(indices[-1])
        phase_report = {"status": "unverified", "raw_wgc_samples": len(times),
                        "distinct_wgc_bgra": indices[-1] + 1}
        if mode == "submit":
            first_change = next((i for i, index in enumerate(indices) if index > 0), last_change)
            submit_end = times[last_change] / 10_000 + MARGIN_MS
            submit_start = times[first_change] / 10_000 - MARGIN_MS
            phase_submits = [submit for _, submit, _, dropped in presents
                             if not dropped and last_change and submit_start <= submit <= submit_end]
            phase_report["submission_qpc_ms"] = phase_submits
            if phase_submits:
                phase_report["status"] = "submissions-observed"
            phases[phase] = phase_report
            continue
        for i in range(1, last_change):
            # Bound the check to the visual transition. The immediate sample
            # before the first changed BGRA can anchor the first gap.
            if indices[i + 1] == 0:
                continue
            left, right = times[i] / 10_000, times[i + 1] / 10_000
            inside = [stamp for stamp in phase_displays if left + MARGIN_MS < stamp < right - MARGIN_MS]
            left_stamps = [stamp for stamp in phase_displays if abs(stamp - left) <= MARGIN_MS]
            right_stamps = [stamp for stamp in phase_displays if abs(stamp - right) <= MARGIN_MS]
            if inside and left_stamps and right_stamps and max(left_stamps) < min(right_stamps):
                gaps.append({"left_wgc_ms": left, "right_wgc_ms": right,
                             "left_display_ms": left_stamps, "right_display_ms": right_stamps,
                             "additional_display_ms": inside})
        phase_report.update(status="additional-display-event" if gaps else "unverified", display_event_gaps=gaps)
        phases[phase] = phase_report
    report = {"pid": pid, "hwnd": hwnd, "qpc_hz": qpf, "application": app, "swap_chain": chain,
              "present_rows": len(presents), "dropped_present_rows": sum(row[3] for row in presents),
              "submit_scope_qpc_ms": [before_ms, settled_ms], "margin_ms": MARGIN_MS, "phases": phases}
    if mode == "display":
        report["attributed_display_timestamps"] = len(displays)
    return report


class PresentMonCapture:
    def __init__(self, folder, binary, probe, mode, setup_error=None, *, held_geometry=False):
        self.folder = folder
        self.binary = binary
        self.probe = probe
        self.held_geometry = held_geometry
        self.mode = mode
        self.session = f"nsh-sheet-{uuid4().hex}"
        self.csv = folder / "presentmon.csv"
        self.log = folder / "presentmon.log"
        self.report = folder / "presentmon-correlation.json"
        self.control_log = folder / "present-control.log"
        self.control_data = folder / "present-control.jsonl"
        for path in (self.csv, self.log, self.report, self.control_log, self.control_data):
            path.unlink(missing_ok=True)
        self.process = None
        self.state = {"status": "unverified", "version": VERSION, "expected_sha256": SHA256, "mode": mode,
                      "windows_version": platform.version(), "runner_image": os.environ.get("ImageVersion"),
                      "runner_architecture": os.environ.get("RUNNER_ARCH"),
                      "runner_session": os.environ.get("SESSIONNAME"),
                      "locale": locale.getlocale(), "encoding": locale.getpreferredencoding(False),
                      "session": self.session, "administrator": bool(ctypes.windll.shell32.IsUserAnAdmin()),
                      "control": {"status": "unverified"}}
        if setup_error:
            self.state["reason"] = setup_error

    def start(self, title):
        if self.binary is None:
            return
        command = [str(self.binary), "--session_name", self.session, "--output_stdout",
                   "--no_track_input", "--no_track_gpu", "--qpc_time", "--v1_metrics",
                   "--timed", "12", "--terminate_after_timed"]
        if self.mode == "submit":
            command.append("--no_track_display")
        self.state["launch_qpc_ns"] = time.perf_counter_ns()
        try:
            with self.csv.open("wb") as output, self.log.open("wb") as log:
                self.process = subprocess.Popen(command, stdout=output, stderr=log,
                                                creationflags=subprocess.CREATE_NO_WINDOW)
        except OSError as error:
            self.state["reason"] = str(error)
            return
        try:
            control = [str(self.probe), "--present-control", title, str(self.control_data)]
            if self.held_geometry:
                control.append("--held-geometry")
            with self.control_log.open("wb") as log:
                result = subprocess.run(control, stdout=log, stderr=subprocess.STDOUT,
                                        creationflags=subprocess.CREATE_NO_WINDOW, timeout=4)
            self.state["control_return_code"] = result.returncode
            if result.returncode:
                self.state["control_error"] = "Native Present control failed; see present-control.log"
        except (OSError, subprocess.SubprocessError) as error:
            self.state["control_error"] = str(error)

    def finish(self, capture_passed):
        try:
            if self.process is None:
                self.state.setdefault("reason", "PresentMon did not start at a validated native window")
            else:
                try:
                    result = self.process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    try:
                        self.process.wait(timeout=5)
                    finally:
                        with self.log.open("ab") as log:
                            subprocess.run([str(self.binary), "--session_name", self.session,
                                            "--terminate_existing_session"], timeout=5,
                                           stdout=log, stderr=subprocess.STDOUT,
                                           creationflags=subprocess.CREATE_NO_WINDOW)
                    raise ValueError("PresentMon exceeded its capture deadline")
                self.state["return_code"] = result
                log = self.log.read_text(encoding=output_encoding(self.log), errors="replace")
                self.state["etw_permission"] = ("denied" if "access denied" in log.lower() else
                                                "session started" if result == 0 else "unverified")
                # PresentMon reports ETW loss and buffer overflow after flush.
                # Its CSV can omit failed/lost Presents even with no warnings.
                self.state["etw_reported_loss"] = LOSS.findall(log)
                if result or self.state["etw_reported_loss"]:
                    raise ValueError("PresentMon failed or reported trace loss; see presentmon.log")
                if not capture_passed:
                    raise ValueError("WGC endpoints did not pass validation")
                before = json.loads((self.folder / "before-frame.json").read_text(encoding="utf-8"))
                self.state.update(pid=before["pid"], hwnd=before["hwnd"])
                if "control_error" in self.state:
                    raise ValueError(self.state["control_error"])
                columns = {"Application", "ProcessID", "SwapChainAddress", "Runtime", "SyncInterval", "QPCTime", "Dropped"}
                if self.mode == "display":
                    columns.add("msUntilDisplayed")
                rows = read_rows(self.csv, columns)
                self.state["control"] = match_control(self.folder, rows, before, self.state["launch_qpc_ns"], self.mode)
                correlation = correlate(self.folder, rows, self.state["launch_qpc_ns"], self.mode)
                self.state.update(correlation)
                for phase in correlation["phases"].values():
                    if phase["status"] != "unverified":
                        self.state["status"] = phase["status"]
                        break
                if self.state["status"] == "unverified":
                    self.state["reason"] = "No positively attributed Sheet event in the required WGC motion interval"
        except (OSError, ValueError, TypeError, KeyError, IndexError, csv.Error, subprocess.SubprocessError) as error:
            self.state["reason"] = str(error)
        self.report.write_text(json.dumps(self.state, indent=2) + "\n", encoding="utf-8")
        return self.state["status"]
