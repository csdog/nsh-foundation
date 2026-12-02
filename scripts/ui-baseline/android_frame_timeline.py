"""Collect optional Android Sheet timing evidence alongside screenrecord."""

import csv
from hashlib import file_digest
import json
import re
import subprocess
from uuid import uuid4

from screenrecord_clock import read_frame_clock


SOURCE = "android.surfaceflinger.frametimeline"
FRAME_SOURCE = "android.surfaceflinger.frame"
RENDER_SOURCE = "linux.ftrace"
RENDER_APP = "com.longbridge.nsh.host"
TRACE_CONFIG = "frame-timeline-config.pbtxt"
PROVIDERS = "frame-timeline-providers.log"
TRACE = "frame-timeline.pftrace"
LOG = "frame-timeline.log"
CLOCK = "screenrecord-clock.csv"
MANIFEST = "capture-manifest.json"
ATTEMPT_PREFIX = "sheet-close-attempt-"
ATTEMPT_FILES = ("gesture.mp4", "before.png", "settled.png", TRACE, CLOCK, LOG, TRACE_CONFIG, PROVIDERS)
CONFIG = f"""buffers {{ size_kb: 4096 fill_policy: RING_BUFFER }}
duration_ms: 12000
data_sources {{ config {{ name: "{SOURCE}" }} }}
""".encode()
RENDER_CONFIG = f"""buffers {{ size_kb: 8192 fill_policy: RING_BUFFER }}
data_sources {{
  config {{
    name: "{RENDER_SOURCE}"
    target_buffer: 1
    ftrace_config {{
      atrace_categories: "gfx"
      atrace_categories: "view"
      atrace_apps: "{RENDER_APP}"
    }}
  }}
}}
""".encode()
DIAGNOSTIC_ERRORS = (OSError, ValueError, KeyError, TypeError, ZeroDivisionError, subprocess.SubprocessError)


def attempt_hashes(folder):
    files = {}
    for name in ATTEMPT_FILES:
        path = folder / name
        if path.is_file():
            with path.open("rb") as file:
                files[name] = file_digest(file, "sha256").hexdigest()
    return files


def write_attempt_manifest(folder, attempt_id, source_sha):
    manifest = {"version": 1, "attempt_id": attempt_id, "source_sha": source_sha,
                "files": attempt_hashes(folder)}
    (folder / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def read_attempt_manifest(folder):
    manifest = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
    if (not isinstance(manifest, dict) or manifest.get("version") != 1
            or not isinstance(manifest.get("attempt_id"), str) or not manifest["attempt_id"]
            or not isinstance(manifest.get("source_sha"), str)
            or not re.fullmatch(r"[0-9a-f]{40}", manifest["source_sha"])):
        raise ValueError("Invalid Sheet close capture manifest")
    if manifest.get("files") != attempt_hashes(folder):
        raise ValueError("Sheet close capture files do not match the attempt manifest")
    return manifest


def frame_timeline_support(device, source=SOURCE, *, provider_log=None):
    try:
        providers = subprocess.check_output(
            ["adb", "-s", device, "shell", "perfetto", "--query"],
            text=True, stderr=subprocess.STDOUT, timeout=5,
        )
        if provider_log is not None:
            provider_log.write_text(providers, encoding="utf-8")
    except DIAGNOSTIC_ERRORS as error:
        return f"could not query Perfetto providers ({error})"
    names = {line.split(maxsplit=1)[0] for line in providers.splitlines() if line.strip()}
    return None if source in names else f"Perfetto provider {source} is unavailable"


def write_screenrecord_clock(video, output):
    time_base, pairs = read_frame_clock(video)
    with output.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(("frame", "video_pts", "presentation_seconds", "boot_time_ns"))
        for frame, (pts, boot) in enumerate(pairs, 1):
            writer.writerow((frame, pts, f"{float(pts * time_base):.9f}", boot))


class FrameTimelineCapture:
    def __init__(self, device, folder, unsupported, *, frame_path=False, renderer_trace=False):
        self.adb = ["adb", "-s", device]
        self.folder = folder
        self.remote = f"/data/misc/perfetto-traces/nsh-sheet-{uuid4().hex}.pftrace"
        self.process = None
        self.issues = [unsupported] if unsupported else []
        self.evidence = []
        self.config = CONFIG
        self.frame_path_report = None
        self.renderer_trace_report = None
        frame_path_unavailable = None
        if frame_path:
            frame_path_unavailable = unsupported or frame_timeline_support(device, FRAME_SOURCE)
            self.frame_path_report = frame_path_unavailable
            if frame_path_unavailable is None:
                self.config += f'data_sources {{ config {{ name: "{FRAME_SOURCE}" }} }}\n'.encode()
                self.frame_path_report = f"{FRAME_SOURCE} enabled for diagnostic extraction"
        if renderer_trace:
            provider_log = folder / PROVIDERS
            reason = frame_timeline_support(device, RENDER_SOURCE, provider_log=provider_log)
            if provider_log.is_file():
                self.evidence.append(PROVIDERS)
            reason = unsupported or frame_path_unavailable or reason
            candidate = self.config if reason else self.config + RENDER_CONFIG
            try:
                (folder / TRACE_CONFIG).write_bytes(candidate)
            except OSError as error:
                reason = f"could not archive requested trace config ({error})"
            else:
                self.evidence.append(TRACE_CONFIG)
                self.config = candidate
            self.renderer_trace_report = (
                f"Renderer evidence unavailable: {reason}" if reason else
                "Renderer trace requested (gfx/view); confirm app thread slices and loss offline"
            )
        try:
            for name in (TRACE, LOG, CLOCK):
                (folder / name).unlink(missing_ok=True)
        except OSError as error:
            self.issues.append(f"could not clear previous diagnostic files ({error})")

    def start(self):
        if self.issues:
            return
        try:
            with (self.folder / LOG).open("wb") as log:
                self.evidence.append(LOG)
                self.process = subprocess.Popen([
                    *self.adb, "shell", "-T", "perfetto", "--txt", "-c", "-", "-o", self.remote,
                ], stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT)
            with self.process.stdin as config:
                config.write(self.config)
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
                self.evidence.append(TRACE)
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
        self.evidence.append(video.name)
        try:
            write_screenrecord_clock(video, self.folder / CLOCK)
            self.evidence.append(CLOCK)
        except DIAGNOSTIC_ERRORS as error:
            self.issues.append(f"no matched screenrecord clock ({error})")

    def status(self):
        details = ". ".join(self.issues) or (
            "trace and screenrecord clock retained. Inspect the NSH layer and its actual display presents offline"
        )
        if self.frame_path_report:
            details += ". " + self.frame_path_report
        if self.renderer_trace_report:
            details += ". " + self.renderer_trace_report
        return f"Unverified · {details}"
