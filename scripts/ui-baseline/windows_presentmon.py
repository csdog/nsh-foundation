"""Correlate Windows display Present events with original WGC samples."""

import csv
import ctypes
from hashlib import file_digest
import json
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


def read_rows(path, required):
    with path.open(newline="", encoding="utf-8-sig") as file:
        rows = csv.DictReader(file)
        if not required <= set(rows.fieldnames or ()):
            raise ValueError(f"Unexpected columns in {path.name}")
        return list(rows)


def correlate(folder, present_csv, trace_start_ns):
    endpoints = {phase: json.loads((folder / f"{phase}-frame.json").read_text(encoding="utf-8"))
                 for phase in ("before", "open", "settled")}
    initial = endpoints["before"]
    pid, hwnd, qpf = (initial[key] for key in ("pid", "hwnd", "qpc_hz"))
    if min(pid, hwnd, qpf) <= 0 or any((row["pid"], row["hwnd"], row["qpc_hz"]) != (pid, hwnd, qpf)
                                      for row in endpoints.values()):
        raise ValueError("WGC window owner or QPC frequency changed")
    start_ms = trace_start_ns / 1e6
    before_ms = initial["receive_qpc"] * 1000 / qpf
    settled_ms = endpoints["settled"]["receive_qpc"] * 1000 / qpf
    if not 0 < before_ms <= start_ms < settled_ms:
        raise ValueError("Invalid WGC trace launch and settled checkpoint QPC bounds")

    presents = []
    dropped = 0
    for row in read_rows(present_csv, {"Application", "ProcessID", "SwapChainAddress", "SyncInterval",
                                       "QPCTime", "Dropped", "msUntilDisplayed"}):
        if int(row["ProcessID"]) != pid:
            continue
        ticks = int(row["QPCTime"])
        submit = ticks * 1000 / qpf
        # A test host may create another HWND under the same PID while this
        # timed trace is still active. Attribute only this window's time span.
        if not start_ms <= submit <= settled_ms:
            continue
        interval = int(row["SyncInterval"])
        off = float(row["msUntilDisplayed"])
        if row["Dropped"] not in ("0", "1") or ticks <= 0 or not math.isfinite(off) or off < 0:
            raise ValueError("Invalid PresentMon timing row")
        display = submit + off if row["Dropped"] == "0" and off > 0 else None
        presents.append((submit, display, row["Application"], row["SwapChainAddress"], interval))
        dropped += row["Dropped"] == "1"

    if not presents:
        raise ValueError("No owner PID events between trace launch and the settled WGC checkpoint")
    apps = {row[2] for row in presents}
    chains = {row[3] for row in presents}
    if len(apps) != 1 or not all(apps) or len(chains) != 1 or int(next(iter(chains)), 16) == 0:
        raise ValueError(f"Cannot attribute target PID to one application and swap chain ({sorted(chains)})")
    if {row[4] for row in presents} != {1}:
        raise ValueError("Target swap chain does not consistently use the NSH base SyncInterval=1")
    displays = sorted({row[1] for row in presents if row[1] is not None})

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
        phases[phase] = {"status": "additional-display-event" if gaps else "unverified",
                         "raw_wgc_samples": len(times), "distinct_wgc_bgra": indices[-1] + 1,
                         "display_event_gaps": gaps}
    return {"pid": pid, "hwnd": hwnd, "qpc_hz": qpf, "application": next(iter(apps)),
            "swap_chain": next(iter(chains)), "present_rows": len(presents), "dropped_present_rows": dropped,
            "submit_scope_qpc_ms": [start_ms, settled_ms],
            "attributed_display_timestamps": len(displays), "margin_ms": MARGIN_MS, "phases": phases}


class PresentMonCapture:
    def __init__(self, folder, binary, setup_error=None):
        self.folder = folder
        self.binary = binary
        self.session = f"nsh-sheet-{uuid4().hex}"
        self.csv = folder / "presentmon.csv"
        self.log = folder / "presentmon.log"
        self.report = folder / "presentmon-correlation.json"
        for path in (self.csv, self.log, self.report):
            path.unlink(missing_ok=True)
        self.process = None
        self.state = {"status": "unverified", "version": VERSION, "expected_sha256": SHA256,
                      "windows_version": platform.version(), "runner_image": os.environ.get("ImageVersion"),
                      "runner_architecture": os.environ.get("RUNNER_ARCH"),
                      "runner_session": os.environ.get("SESSIONNAME"),
                      "session": self.session, "administrator": bool(ctypes.windll.shell32.IsUserAnAdmin())}
        if setup_error:
            self.state["reason"] = setup_error

    def start(self, window):
        pid, hwnd = window
        self.state.update(pid=pid, hwnd=hwnd)
        if self.binary is None:
            return
        command = [str(self.binary), "--process_id", str(pid), "--session_name", self.session,
                   "--output_file", str(self.csv), "--no_console_stats", "--no_track_input", "--no_track_gpu",
                   "--qpc_time", "--v1_metrics", "--timed", "12", "--terminate_after_timed",
                   "--terminate_on_proc_exit"]
        self.state["launch_qpc_ns"] = time.perf_counter_ns()
        try:
            with self.log.open("wb") as log:
                self.process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT,
                                                creationflags=subprocess.CREATE_NO_WINDOW)
        except OSError as error:
            self.state["reason"] = str(error)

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
                log = self.log.read_text(encoding="utf-8-sig", errors="replace").replace("\0", "")
                self.state["etw_permission"] = ("denied" if "access denied" in log.lower() else
                                                "session started" if result == 0 else "unverified")
                # PresentMon reports ETW loss and buffer overflow after flush.
                # Its CSV can omit failed/lost Presents even with no warnings.
                self.state["etw_reported_loss"] = LOSS.findall(log)
                if result or self.state["etw_reported_loss"]:
                    raise ValueError("PresentMon failed or reported trace loss; see presentmon.log")
                if not capture_passed:
                    raise ValueError("WGC endpoints did not pass validation")
                correlation = correlate(self.folder, self.csv, self.state["launch_qpc_ns"])
                self.state.update(correlation)
                if any(phase["display_event_gaps"] for phase in correlation["phases"].values()):
                    self.state["status"] = "additional-display-event"
                else:
                    self.state["reason"] = "No positively attributed display event in a guarded WGC gap"
        except (OSError, ValueError, TypeError, KeyError, csv.Error, subprocess.SubprocessError) as error:
            self.state["reason"] = str(error)
        self.report.write_text(json.dumps(self.state, indent=2) + "\n", encoding="utf-8")
        return self.state["status"]
