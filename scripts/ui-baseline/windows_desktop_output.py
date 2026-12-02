"""Optional, bounded Desktop Duplication evidence from a single Windows Sheet trial."""

import csv
import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import subprocess
from tempfile import mkdtemp
import threading
import time

from PIL import Image

from animation import TOLERANCE


REPORT = "desktop-duplication-stream.json"
CONTROL_COLORS = ((51, 76, 204), (204, 76, 51))


def find_window(title):
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.FindWindowW.argtypes = (wintypes.LPCWSTR, wintypes.LPCWSTR)
    user32.FindWindowW.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    hwnd = user32.FindWindowW(None, title)
    pid = wintypes.DWORD()
    if not hwnd or not user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)) or not pid.value:
        raise ValueError("The Sheet HWND and its owner are unavailable")
    return pid.value, hwnd


def control_identity(layout, metadata, control):
    geom = metadata["target_geometry"]
    if ((metadata["target_pid"], metadata["target_hwnd"], metadata["qpc_hz"])
            != (layout["pid"], layout["hwnd"], layout["qpc_hz"])
            or any(layout[key] != geom[key] for key in ("monitor_id", "monitor", "client"))
            or min(control["hwnd"], control["pid"]) <= 0
            or control["hwnd"] == layout["hwnd"] or control["pid"] == layout["pid"]):
        raise ValueError("Present control target does not match Desktop Duplication geometry or ownership")
    rect = control["control_bounds"]
    x, y, r, b = rect
    l, t, right, bottom = layout["monitor"]
    cl, ct, cr, cb = layout["client"]
    if (any(type(item) is not int for item in rect) or r - x != 16 or b - y != 16
            or not (l <= x < r <= right and t <= y < b <= bottom)
            or max(x, cl) < min(r, cr) and max(y, ct) < min(b, cb)):
        raise ValueError("Present control overlaps the client or leaves the target monitor")
    return rect


def controls_in_capture(folder, layout, control_log, polls):
    metadata, control, *calls, shutdown = [json.loads(line) for line in control_log.read_text(encoding="utf-8").splitlines()]
    rect = control_identity(layout, metadata, control)
    handed_off = [int(value) for value in (folder / "control.rect").read_text(encoding="utf-8").split()]
    if handed_off != rect:
        raise ValueError("Raw control geometry does not match the original Present control")
    limits = [(item["before_qpc"], item["after_qpc"]) for item in calls]
    destroyed = shutdown["destroyed_qpc"]
    if (len(limits) != 16 or any(item["hresult"] != 0 for item in calls)
            or any(not 0 < start < end < destroyed for start, end in limits)
            or any(end >= start for (_, end), (start, _) in zip(limits, limits[1:]))):
        raise ValueError("Invalid original Present control QPC intervals")
    raw = (folder / "control.rgb").read_bytes()
    stride = 16 * 16 * 3
    if len(raw) % stride or len(raw) > 96 * stride:
        raise ValueError("Invalid raw control size")
    found = []
    for poll in polls:
        if poll["kind"] != "desktop" or not limits[0][0] <= poll["present_qpc"] < destroyed:
            continue
        index = poll["control_index"]
        if index < 0:
            continue
        if (index + 1) * stride > len(raw):
            raise ValueError("Control sample refers to absent raw bytes")
        image = raw[index * stride:(index + 1) * stride]
        for color in CONTROL_COLORS:
            if all(abs(value - color[i % 3]) <= 8 for i, value in enumerate(image)):
                if not found or color != found[-1]["rgb"]:
                    found.append({"present_qpc": poll["present_qpc"], "rgb": color, "raw_index": index})
                break
    if len(found) < 4:
        raise ValueError("Desktop Duplication did not observe three real title-control color changes")
    return found


def poll_report(folder, layout, wgc_folder, rows, boundaries):
    phases = ("before", "open", "settled")
    hwnd_pid_hz = (layout["hwnd"], layout["pid"], layout["qpc_hz"])
    if (len(rows) != len(phases) or [row[0] for row in rows] != list(phases)
            or any(row[1] != (layout["pid"], layout["hwnd"]) for row in rows)
            or any(type(value) is not int or value <= 0 for value in hwnd_pid_hz)):
        raise ValueError("Desktop Duplication is not bracketed by accepted WGC endpoints")
    endpoints = [json.loads((wgc_folder / f"{phase}-frame.json").read_text(encoding="utf-8")) for phase in phases]
    frequency = layout["qpc_hz"]
    geom = endpoints[0]["geometry"]
    if (any(tuple(info[key] for key in ("hwnd", "pid", "qpc_hz")) != hwnd_pid_hz for info in endpoints)
            or any(layout[key] != geom[key] for key in ("monitor_id", "monitor", "client"))
            or layout["poll_timeout_ms"] != 5):
        raise ValueError("Desktop Duplication and WGC identities, monitor geometry or timebases differ")

    stride = layout["sheet_stride"]
    l, t, r, b = layout["monitor"]
    cl, ct, cr, cb = layout["client"]
    rects = layout["sheet_rects"]
    if (len(rects) != 6
            or any(not max(l, cl) <= x < X <= min(r, cr) or not max(t, ct) <= y < Y <= min(b, cb)
                   for x, y, X, Y in rects)
            or not 0 < stride <= 65536
            or stride != sum((X - x) * (Y - y) * 3 for x, y, X, Y in rects)):
        raise ValueError("Raw Sheet layout extends beyond the visible client")
    raw = folder / "sheet.rgb"
    size = raw.stat().st_size
    control_size = (folder / "control.rgb").stat().st_size
    if size == 0 or size % stride or size > stride * 96:
        raise ValueError("Incomplete or oversized raw Sheet ROI")
    with (folder / "polls.csv").open(newline="", encoding="utf-8") as file:
        polls = [{key: (value if key == "kind" else int(value)) for key, value in row.items()}
                 for row in csv.DictReader(file)]
    if not 0 < len(polls) <= 3500:
        raise ValueError("No complete bounded Desktop Duplication poll trace")
    previous_release = previous_present = 0
    sheet_index = control_index = -1
    for poll in polls:
        begin, acquired, released = (poll[key] for key in ("begin_qpc", "acquired_qpc", "released_qpc"))
        ready, count, index, control = (poll[key] for key in
                                        ("present_qpc", "accumulated_frames", "sheet_index", "control_index"))
        kind = poll["kind"]
        if not 0 < begin <= acquired <= released or begin < previous_release:
            raise ValueError("Invalid poll ordering")
        if kind == "desktop":
            if (not previous_present < ready <= acquired or count < 1 or poll["hresult"] != 0
                    or index < 0 or index not in (sheet_index, sheet_index + 1)
                    or not -1 <= control <= 95 or control < control_index or control > control_index + 1):
                raise ValueError("Invalid Desktop Duplication frame provenance")
            previous_present, sheet_index, control_index = ready, index, control
        elif (kind not in ("pointer", "timeout") or (ready, count, index, control) != (0, 0, -1, -1)
              or poll["hresult"] != (0 if kind == "pointer" else 0x887A0027)):
            raise ValueError("Invalid Desktop Duplication non-frame row")
        previous_release = released
    if (sheet_index + 1) * stride != size or (control_index + 1) * 16 * 16 * 3 != control_size:
        raise ValueError("Raw Sheet ROI sample count differs from the poll trace")
    desktop_polls = [poll for poll in polls if poll["kind"] == "desktop"]
    endpoint_checks = []
    limit, tolerance = TOLERANCE["windows"]
    with raw.open("rb") as frames:
        for phase, info in zip(phases, endpoints):
            # Use the last Desktop Duplication present known by the WGC receipt,
            # chosen solely by QPC before inspecting either image.
            nearest = next((poll for poll in reversed(desktop_polls)
                            if poll["present_qpc"] <= info["receive_qpc"]), None)
            if nearest is None:
                raise ValueError(f"No preceding Desktop Duplication present for {phase}")
            index = nearest["sheet_index"]
            frames.seek(index * stride)
            observed = frames.read(stride)
            with Image.open(wgc_folder / f"{phase}-captured-client.png") as endpoint:
                if endpoint.size != (cr - cl, cb - ct):
                    raise ValueError(f"Unexpected WGC client size at {phase}")
                reference = b"".join(endpoint.crop((x - cl, y - ct, X - cl, Y - ct)).tobytes()
                                     for x, y, X, Y in rects)
            changed = sum(any(abs(observed[i + channel] - reference[i + channel]) > limit for channel in range(3))
                          for i in range(0, stride, 3)) / (stride // 3)
            endpoint_checks.append({"phase": phase, "raw_index": index, "fraction_changed": changed,
                                    "present_qpc": nearest["present_qpc"]})
    opened_ack = next(ack for phase, _, ack, status in boundaries if phase == "open" and status == "captured")
    close_start = opened_ack * frequency // 1_000_000_000
    close_end = endpoints[2]["receive_qpc"]
    intervals = [{"previous_present_qpc": left["present_qpc"], "present_qpc": right["present_qpc"],
                  "accumulated_frames": right["accumulated_frames"]}
                 for left, right in zip(desktop_polls, desktop_polls[1:]) if right["accumulated_frames"] > 1]
    if not polls[0]["begin_qpc"] <= endpoints[0]["receive_qpc"] < close_start < close_end:
        raise ValueError("Probe did not begin before the accepted WGC checkpoints")
    close_polls = [poll for poll in polls if poll["released_qpc"] >= close_start]
    idle = [right["begin_qpc"] - left["released_qpc"] for left, right in zip(close_polls, close_polls[1:])]
    return polls, {
        "status": "endpoint-matched-raw-roi" if all(row["fraction_changed"] <= tolerance
                                                       for row in endpoint_checks) else "endpoint-mismatch",
        "endpoint_roi": endpoint_checks,
        "close_bracket_qpc": [close_start, close_end],
        "last_poll_qpc": polls[-1]["released_qpc"],
        "brackets_wgc_settle_receipt": polls[-1]["released_qpc"] >= close_end,
        "close_max_poll_idle_qpc": max(idle, default=None),
        "close_max_acquire_release_qpc": max((p["released_qpc"] - p["begin_qpc"] for p in close_polls),
                                             default=None),
        "first_desktop_present_qpc": desktop_polls[0]["present_qpc"],
        "first_desktop_accumulated_frames": desktop_polls[0]["accumulated_frames"],
        "multiframe_intervals": intervals,
    }


class DesktopOutput:
    def __init__(self, folder, executable, control_log, *, observer_mode="--observe"):
        self.folder = Path(mkdtemp(prefix="desktop-output-", dir=folder))
        self.parent = folder
        self.executable = executable
        self.observer_mode = observer_mode
        self.control_log = control_log
        self.state = {"status": "unverified", "evidence": self.folder.name}
        self.process = self.thread = None
        self.done = threading.Event()

    def start(self, title):
        try:
            pid, hwnd = find_window(title)
            with (self.folder / "observer.json").open("wb") as stdout, (self.folder / "observer.log").open("wb") as log:
                self.process = subprocess.Popen([str(self.executable), self.observer_mode, str(hwnd), str(pid), str(self.folder)],
                                                stdin=subprocess.DEVNULL, stdout=stdout, stderr=log)
            ready = self.folder / "layout.json"
            deadline = time.monotonic() + 2
            while not ready.is_file():
                if self.process.poll() is not None or time.monotonic() >= deadline:
                    raise ValueError("Desktop Duplication never published a ready layout")
                time.sleep(0.005)
            self.layout = json.loads(ready.read_text(encoding="utf-8"))
            if (self.layout["pid"], self.layout["hwnd"]) != (pid, hwnd):
                raise ValueError("The observer attached to a different Sheet window")
            self.thread = threading.Thread(target=self.watch_control, daemon=True)
            self.thread.start()
        except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as error:
            self.state["reason"] = str(error)

    def watch_control(self):
        while not self.done.wait(0.005):
            try:
                if not self.control_log.is_file():
                    continue
                content = self.control_log.read_text(encoding="utf-8")
                lines = content.split("\n")
                if len(lines) < 3:
                    continue
                metadata, control = (json.loads(line) for line in lines[:2])
                rect = control_identity(self.layout, metadata, control)
                path = self.folder / "control.partial"
                path.write_text(" ".join(map(str, rect)) + "\n", encoding="utf-8")
                path.replace(self.folder / "control.rect")
                return
            except PermissionError:
                continue
            except (OSError, ValueError, TypeError, KeyError) as error:
                self.state["control_error"] = str(error)
                return

    def stop(self):
        try:
            (self.folder / "stop").touch()
        except OSError as error:
            self.state["stop_error"] = str(error)

    def finish(self, rows, boundaries):
        self.stop()
        self.done.set()
        try:
            if self.thread is not None:
                self.thread.join(0.1)
            if self.process is not None:
                try:
                    exit_code = self.process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=1)
                    raise ValueError("Desktop Duplication did not stop after the WGC settled endpoint")
                probe = json.loads((self.folder / "observer.json").read_text(encoding="utf-8"))
                self.state["observer"] = probe
                if probe["status"] == "unsupported" and exit_code == 1:
                    self.state["status"] = "unsupported"
                elif exit_code or probe["status"] != "desktop-stream" or "reason" in self.state:
                    raise ValueError(self.state.get("reason", "Desktop Duplication observer was incomplete"))
                else:
                    polls, report = poll_report(self.folder, self.layout, self.parent, rows, boundaries)
                    self.state.update(report)
                    if self.state["status"] == "endpoint-matched-raw-roi" and not report["brackets_wgc_settle_receipt"]:
                        self.state["status"] = "settle-coverage-unverified"
                    try:
                        self.state["control_samples"] = controls_in_capture(self.folder, self.layout, self.control_log,
                                                                           polls)
                    except (OSError, ValueError, TypeError, KeyError) as error:
                        if self.state["status"] == "endpoint-matched-raw-roi":
                            self.state["status"] = "control-unverified"
                        self.state["control_error"] = str(error)
        except (OSError, ValueError, TypeError, KeyError, IndexError, StopIteration, csv.Error,
                subprocess.SubprocessError) as error:
            self.state["status"] = "unverified"
            self.state["reason"] = str(error)
        (self.parent / REPORT).write_text(json.dumps(self.state, indent=2) + "\n", encoding="utf-8")
