"""Optional WPR scheduling evidence around one unchanged Windows Sheet cycle."""

import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time
from uuid import uuid4


PROFILE = Path(__file__).with_name("windows-sheet-timing") / "scheduler.wprp"
REPORT = "scheduler.json"
MAX_NS = 20_000_000_000


def owner(hwnd):
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    user.GetWindowThreadProcessId.restype = wintypes.DWORD
    pid = wintypes.DWORD()
    tid = user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not tid or not pid.value:
        raise OSError("The WGC HWND no longer has a live Windows owner")
    return pid.value, tid


class Scheduler:
    def __init__(self, folder):
        self.folder = folder
        system_root = Path(os.environ.get("SystemRoot", "C:/Windows"))
        self.wpr = system_root / "System32" / "wpr.exe"
        self.instance = "NshSheet-" + uuid4().hex
        self.started = False
        self.begin = None
        self.end = None
        self.state = {"status": "unverified", "instance": self.instance, "commands": []}

    def wpr_command(self, *args, timeout=8, instance=False):
        command = [str(self.wpr), *args]
        if instance:
            command.extend(("-instancename", self.instance))
        label = args[0]
        with (self.folder / ("scheduler" + label + ".log")).open("wb") as log:
            result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, timeout=timeout)
        self.state["commands"].append({"command": label, "exit": result.returncode})
        return result.returncode == 0

    def start_named(self, profile):
        try:
            self.started = self.wpr_command("-start", profile, instance=True)
        finally:
            if not self.started:
                # The child may have created this instance before failing or being interrupted.
                self.cancel()
        return self.started

    def check(self):
        try:
            if not self.wpr.is_file():
                raise OSError("System WPR is unavailable")
            if not ctypes.WinDLL("shell32").IsUserAnAdmin():
                raise OSError("WPR kernel tracing requires an elevated Windows process")
            profile = f"{PROFILE.resolve()}!NshSheet"
            if not self.wpr_command("-profiledetails", profile):
                raise OSError("WPR rejected the explicit CSwitch/ReadyThread profile")
            with TemporaryDirectory(prefix="nsh-sheet-wpr-smoke-") as directory:
                etl = Path(directory) / "scheduler-smoke.etl"
                try:
                    if not self.start_named(profile):
                        raise OSError("WPR could not start the named preflight trace")
                    time.sleep(2)
                    if not self.wpr_command("-stop", str(etl.resolve()), timeout=20, instance=True):
                        raise OSError("WPR could not save the named preflight trace")
                    self.started = False
                    size = etl.stat().st_size if etl.is_file() else 0
                    if not size:
                        raise OSError("WPR produced no ETL during preflight")
                    self.state["smoke_etl_bytes"] = size
                finally:
                    if self.started:
                        self.started = False
                        self.cancel()
            self.state["status"] = "named-smoke-accepted"
        except (OSError, subprocess.SubprocessError) as error:
            self.state["reason"] = str(error)
        self.finish()
        return self.state["status"] == "named-smoke-accepted"

    def start(self, frame):
        try:
            pid, tid = owner(frame["hwnd"])
            if pid != frame["pid"]:
                raise ValueError("The live WGC HWND owner disagrees with the saved frame")
            self.state.update(pid=pid, hwnd=frame["hwnd"], tid=tid, qpc_hz=frame["qpc_hz"])
            if not self.start_named(f"{PROFILE.resolve()}!NshSheet"):
                raise OSError("WPR could not start an independent named trace")
            self.begin = time.perf_counter_ns()
            self.state["start_ack_qpc_ns"] = self.begin
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            self.state["reason"] = str(error)

    def observe(self, frame):
        if not self.started:
            return
        try:
            pid, tid = owner(frame["hwnd"])
            if ((pid, tid) != (self.state["pid"], self.state["tid"])
                    or (frame["hwnd"], frame["qpc_hz"]) != (self.state["hwnd"], self.state["qpc_hz"])):
                raise ValueError("WGC window, owner, or QPC frequency changed")
            self.end = time.perf_counter_ns()
            self.state["settled_seen_qpc_ns"] = self.end
        except (OSError, ValueError) as error:
            self.state["reason"] = str(error)

    def overdue(self):
        return self.started and time.perf_counter_ns() - self.begin > MAX_NS

    def cancel(self):
        try:
            if not self.wpr_command("-cancel", instance=True):
                self.state["cleanup_error"] = "WPR could not confirm cancellation of the named instance"
        except (OSError, subprocess.SubprocessError) as error:
            self.state["cleanup_error"] = str(error)

    def finish(self):
        if self.started:
            etl = self.folder / "scheduler.etl"
            try:
                self.state["collector_status_retained"] = self.wpr_command(
                    "-status", "collectors", "-details", timeout=3, instance=True)
            except (OSError, subprocess.SubprocessError) as error:
                self.state["collector_status_error"] = str(error)
            try:
                if not self.wpr_command("-stop", str(etl.resolve()), timeout=20, instance=True):
                    raise OSError("WPR did not save the named trace")
                self.started = False
                if not etl.is_file() or etl.stat().st_size == 0:
                    raise OSError("WPR produced no ETL")
                if self.end is None or not 0 < self.end - self.begin <= MAX_NS:
                    raise ValueError("The ETL did not bracket one complete WGC cycle within 20 seconds")
                self.state["status"] = "etl-retained-pending-offline-verification"
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                self.state.setdefault("reason", str(error))
            finally:
                if self.started:
                    self.started = False
                    self.cancel()
        (self.folder / REPORT).write_text(json.dumps(self.state, indent=2) + "\n", encoding="utf-8")
