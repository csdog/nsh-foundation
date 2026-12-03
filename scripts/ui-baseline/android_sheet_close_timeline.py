"""Collect optional Android Sheet timing evidence alongside screenrecord."""

import csv
import subprocess
from uuid import uuid4

from screenrecord_clock import read_frame_clock


SOURCE = "android.surfaceflinger.frametimeline"
TRACE = "frame-timeline.pftrace"
LOG = "frame-timeline.log"
CLOCK = "screenrecord-clock.csv"
CONFIG = f"""buffers {{ size_kb: 4096 fill_policy: RING_BUFFER }}
duration_ms: 12000
data_sources {{ config {{ name: "{SOURCE}" }} }}
""".encode()
DIAGNOSTIC_ERRORS = (OSError, ValueError, KeyError, TypeError, ZeroDivisionError, subprocess.SubprocessError)


def frame_timeline_support(device):
    try:
        providers = subprocess.check_output(
            ["adb", "-s", device, "shell", "perfetto", "--query"],
            text=True, stderr=subprocess.STDOUT, timeout=5,
        )
    except DIAGNOSTIC_ERRORS as error:
        return f"could not query Perfetto providers ({error})"
    return None if SOURCE in providers else f"Perfetto provider {SOURCE} is unavailable"


def write_screenrecord_clock(video, output):
    time_base, pairs = read_frame_clock(video)
    with output.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(("frame", "video_pts", "presentation_seconds", "boot_time_ns"))
        for frame, (pts, boot) in enumerate(pairs, 1):
            writer.writerow((frame, pts, f"{float(pts * time_base):.9f}", boot))
    return time_base, pairs


class FrameTimelineCapture:
    def __init__(self, device, folder, unsupported):
        self.adb = ["adb", "-s", device]
        self.folder = folder
        self.remote = f"/data/misc/perfetto-traces/nsh-sheet-{uuid4().hex}.pftrace"
        self.process = None
        self.issues = [unsupported] if unsupported else []
        self.host_pid = None
        try:
            for name in (TRACE, LOG, CLOCK):
                (folder / name).unlink(missing_ok=True)
        except OSError as error:
            self.issues.append(f"could not clear previous diagnostic files ({error})")

    def start(self):
        if self.issues:
            return
        try:
            host = subprocess.check_output(
                [*self.adb, "shell", "pidof", "com.longbridge.nsh.host"], text=True, timeout=5,
            ).split()
            if len(host) != 1 or not host[0].isdigit() or int(host[0]) <= 0:
                raise ValueError("Expected one guest Native Shell host process before recording")
            self.host_pid = int(host[0])
            (self.folder / "host-pid.txt").write_text(f"{self.host_pid}\n", encoding="ascii")
            with (self.folder / LOG).open("wb") as log:
                self.process = subprocess.Popen([
                    *self.adb, "shell", "-T", "perfetto", "--txt", "-c", "-", "-o", self.remote,
                ], stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT)
            with self.process.stdin as config:
                config.write(CONFIG)
        except DIAGNOSTIC_ERRORS as error:
            self.issues.append(f"could not start FrameTimeline ({error})")

    def finish(self, video):
        if self.process is not None:
            try:
                if self.process.wait(timeout=15) != 0:
                    raise ValueError("guest Perfetto exited unsuccessfully")
                path = self.folder / TRACE
                subprocess.run([*self.adb, "pull", self.remote, str(path)],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=8)
                if path.stat().st_size == 0:
                    raise ValueError("guest trace was empty")
            except DIAGNOSTIC_ERRORS as error:
                self.issues.append(f"no usable FrameTimeline trace ({error})")
            finally:
                try:
                    if self.process.poll() is None:
                        self.process.kill()
                        self.process.wait(timeout=2)
                    subprocess.run([*self.adb, "shell", "rm", "-f", self.remote],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=5)
                except DIAGNOSTIC_ERRORS as error:
                    self.issues.append(f"could not clean up the tracing session ({error})")
        elif not self.issues:
            self.issues.append("FrameTimeline capture did not start")
        if video is None:
            self.issues.append("no original Sheet recording for this attempt")
            return
        try:
            write_screenrecord_clock(video, self.folder / CLOCK)
        except DIAGNOSTIC_ERRORS as error:
            self.issues.append(f"no matched screenrecord clock ({error})")
