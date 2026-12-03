"""Give a single held Windows Sheet diagnostic exclusive ownership of its CLI tree."""

import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import secrets
import subprocess
import sys
from threading import Lock
import time


class _BasicLimits(ctypes.Structure):
    _fields_ = [
        ("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64), ("flags", ctypes.c_uint32),
        ("min_memory", ctypes.c_size_t), ("max_memory", ctypes.c_size_t),
        ("active_limit", ctypes.c_uint32), ("affinity", ctypes.c_size_t),
        ("priority", ctypes.c_uint32), ("scheduling", ctypes.c_uint32),
    ]


class _Limits(ctypes.Structure):
    _fields_ = [
        ("basic", _BasicLimits), ("io", ctypes.c_uint64 * 6),
        ("process_memory", ctypes.c_size_t), ("job_memory", ctypes.c_size_t),
        ("peak_process_memory", ctypes.c_size_t), ("peak_job_memory", ctypes.c_size_t),
    ]


class _Accounting(ctypes.Structure):
    _fields_ = [
        ("times", ctypes.c_int64 * 4), ("page_faults", ctypes.c_uint32),
        ("total", ctypes.c_uint32), ("active", ctypes.c_uint32), ("terminated", ctypes.c_uint32),
    ]


class _OwnedJob:
    def __init__(self):
        self.api = ctypes.WinDLL("kernel32", use_last_error=True)
        self.window_pid = ctypes.WinDLL("user32", use_last_error=True).GetWindowThreadProcessId
        self.window_pid.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
        self.window_pid.restype = wintypes.DWORD
        self.lock = Lock()
        ptr, dword, handle = ctypes.c_void_p, wintypes.DWORD, wintypes.HANDLE
        for name, arguments, result in (
            ("CreateJobObjectW", (ptr, wintypes.LPCWSTR), handle),
            ("SetInformationJobObject", (handle, ctypes.c_int, ptr, dword), wintypes.BOOL),
            ("QueryInformationJobObject", (handle, ctypes.c_int, ptr, dword, ptr), wintypes.BOOL),
            ("OpenProcess", (dword, wintypes.BOOL, dword), handle),
            ("AssignProcessToJobObject", (handle, handle), wintypes.BOOL),
            ("IsProcessInJob", (handle, handle, ctypes.POINTER(wintypes.BOOL)), wintypes.BOOL),
            ("TerminateJobObject", (handle, wintypes.UINT), wintypes.BOOL),
            ("CloseHandle", (handle,), wintypes.BOOL),
        ):
            function = getattr(self.api, name)
            function.argtypes, function.restype = arguments, result
        self.handle = self._checked("CreateJobObjectW", None, None)
        try:
            limits = _Limits()
            limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            self._checked("SetInformationJobObject", self.handle, 9, ctypes.byref(limits), ctypes.sizeof(limits))
        except BaseException:
            self.close()
            raise

    def _checked(self, name, *arguments):
        value = getattr(self.api, name)(*arguments)
        if not value:
            raise ctypes.WinError(ctypes.get_last_error())
        return value

    def attach(self, process):
        # Popen retains the original process handle. The trampoline cannot
        # spawn descendants until after successful assignment.
        child = self._checked("OpenProcess", 0x0101, False, process.pid)  # SET_QUOTA | TERMINATE
        try:
            self._checked("AssignProcessToJobObject", self.handle, child)
        finally:
            self.api.CloseHandle(child)

    def owns_window(self, pid, hwnd):
        with self.lock:
            owner = wintypes.DWORD()
            if self.handle is None or not self.window_pid(hwnd, ctypes.byref(owner)) or owner.value != pid:
                return False
            process = self._checked("OpenProcess", 0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
            try:
                member = wintypes.BOOL()
                self._checked("IsProcessInJob", process, self.handle, ctypes.byref(member))
                return bool(member.value and self.window_pid(hwnd, ctypes.byref(owner)) and owner.value == pid)
            finally:
                self.api.CloseHandle(process)

    def reap(self, deadline):
        info = _Accounting()
        terminated = False
        while True:
            self._checked("QueryInformationJobObject", self.handle, 1, ctypes.byref(info), ctypes.sizeof(info), None)
            if not info.active:
                return terminated
            if not terminated:
                self._checked("TerminateJobObject", self.handle, 1)
                terminated = True
            if time.monotonic() >= deadline:
                raise TimeoutError("The owned native test Job did not become empty")
            time.sleep(0.02)

    def close(self):
        with self.lock:
            handle, self.handle = self.handle, None
            self._checked("CloseHandle", handle)


def run_owned_native(command, *, timeout, evidence, cwd, env, stdout, stderr, on_owned_job=None):
    """On return no owned process is left, or cleanup is explicitly unconfirmed."""
    started = time.monotonic()
    report = {"deadline_seconds": timeout, "status": "not-started", "cleanup": "no-child"}
    job = process = None
    attached = False
    try:
        job = _OwnedJob()
        nonce = secrets.token_hex(16)
        # Startup must reach the gate without running Python startup hooks.
        # The native command still inherits its normal environment after assignment.
        process = subprocess.Popen(
            [sys.executable, "-I", "-S", str(Path(__file__).resolve()), nonce, *command],
            cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=stdout, stderr=stderr,
        )
        report["trampoline_pid"] = process.pid
        job.attach(process)
        attached = True
        if on_owned_job is not None:
            on_owned_job(job)
        try:
            remaining = started + timeout - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(command, timeout)
            with process.stdin:
                process.stdin.write(nonce.encode("ascii") + b"\n")
            code = process.wait(timeout=max(0, started + timeout - time.monotonic()))
        except subprocess.TimeoutExpired:
            report["status"] = "timed-out"
            raise subprocess.TimeoutExpired(command, timeout) from None
        report.update(status="exited", returncode=code)
        if code:
            raise subprocess.CalledProcessError(code, command)
    except OSError as error:
        report["launch_error"] = str(error)
        raise
    finally:
        try:
            try:
                if process is not None:
                    process.stdin.close()
                    if attached:
                        report["job_terminated"] = job.reap(time.monotonic() + 5)
                    elif process.poll() is None:
                        process.kill()  # The unopened gate prevented any descendant.
                    process.wait(timeout=1)
                    report["cleanup"] = "confirmed"
            finally:
                if job is not None:
                    job.close()
        except (OSError, subprocess.SubprocessError) as error:
            report.update(cleanup="unconfirmed", cleanup_error=str(error))
            raise
        finally:
            report["elapsed_seconds"] = round(time.monotonic() - started, 3)
            evidence.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def _trampoline(nonce, command):
    if not command or len(nonce) != 32 or sys.stdin.buffer.readline(34) != nonce.encode("ascii") + b"\n":
        return 125
    return subprocess.call(command, stdin=subprocess.DEVNULL)


if __name__ == "__main__":
    raise SystemExit(_trampoline(sys.argv[1], sys.argv[2:]))
