"""Bound and report the opt-in iOS Sheet native test startup."""

import os
import re
import signal
import subprocess
import time


FIRST_READY_SECONDS = 55 * 60
NEXT_READY_SECONDS = 120
PROGRESS_SECONDS = 180
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")


class SheetStartup:
    def __init__(self, native_log):
        self.native_log = native_log
        self.log = native_log.with_name("startup.log")
        self.started = time.monotonic()
        self.wait_started = self.started
        self.deadline = self.started + FIRST_READY_SECONDS
        self.next_progress = self.started + PROGRESS_SECONDS
        self.reason = None
        self.note(f"Starting one native build and both fixtures; first ready deadline {FIRST_READY_SECONDS}s")

    def note(self, message, with_tail=False):
        line = f"[iOS Sheet +{time.monotonic() - self.started:.1f}s] {message}"
        lines = [line]
        if with_tail and self.native_log.is_file():
            with self.native_log.open("rb") as file:
                file.seek(max(self.native_log.stat().st_size - 8192, 0))
                tail = ANSI.sub("", file.read(8192).decode(errors="replace")).splitlines()
            lines.extend(f"[native] {''.join(c for c in row.strip() if c.isprintable())[:300]}"
                         for row in [line for line in tail if line.strip()][-3:])
        output = "\n".join(lines)
        with self.log.open("a", encoding="utf-8") as file:
            file.write(output + "\n")
        print(output, flush=True)

    def expired(self, pending):
        now = time.monotonic()
        names = ", ".join(sorted(pending))
        if now >= self.deadline:
            self.reason = (f"Ready checkpoint timed out for {names} after {now - self.wait_started:.1f}s "
                           f"({now - self.started:.1f}s into the native test)")
            self.note(self.reason, with_tail=True)
            return True
        if now >= self.next_progress:
            self.note(f"Waiting for {names}; {self.deadline - now:.0f}s until the deadline", with_tail=True)
            self.next_progress = now + PROGRESS_SECONDS
        return False

    def recorded(self, component):
        self.note(f"{component} recorder ended")
        now = time.monotonic()
        self.wait_started = now
        self.deadline = now + NEXT_READY_SECONDS
        self.next_progress = now + PROGRESS_SECONDS


def stop_capture_group(runner):
    """Terminate only the session created for this native capture."""
    def send(sig):
        try:
            os.killpg(runner.pid, sig)
        except ProcessLookupError:
            pass

    send(signal.SIGTERM)
    try:
        runner.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass
    # Cargo or rustc may outlive the Python group leader.
    send(signal.SIGKILL)
    runner.wait(timeout=5)
