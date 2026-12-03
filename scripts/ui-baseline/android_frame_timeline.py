"""Collect optional Android Sheet timing evidence alongside screenrecord."""

import csv
from hashlib import file_digest
import json
import re
from shlex import quote
import subprocess
from uuid import uuid4

from screenrecord_clock import read_frame_clock


SOURCE = "android.surfaceflinger.frametimeline"
GRAPHICS_SOURCE = "android.surfaceflinger.frame"
FTRACE_SOURCE = "linux.ftrace"
RENDER_SOURCES = (SOURCE, GRAPHICS_SOURCE, FTRACE_SOURCE)
HOST_PACKAGE = "com.longbridge.nsh.host"
HOST = "frame-timeline-host.json"
PROVIDERS = "frame-timeline-providers.log"
ATRACE_CATEGORIES = "frame-timeline-atrace-categories.log"
TRACE_CONFIG = "frame-timeline-config.pbtxt"
TRACE = "frame-timeline.pftrace"
LOG = "frame-timeline.log"
TRANSFER_LOG = "frame-timeline-transfer.log"
CLOCK = "screenrecord-clock.csv"
MANIFEST = "capture-manifest.json"
ATTEMPT_PREFIX = "sheet-close-attempt-"
ATTEMPT_FILES = ("gesture.mp4", "before.png", "settled.png", "recorder-handshake.json",
                 "launcher-recovery-before.png", "launcher-recovery-after.png", "launcher-recovery-audit.json",
                 TRACE, CLOCK, LOG, TRANSFER_LOG, HOST, PROVIDERS, TRACE_CONFIG, ATRACE_CATEGORIES)
CONFIG = f"""buffers {{ size_kb: 4096 fill_policy: RING_BUFFER }}
duration_ms: 12000
data_sources {{ config {{ name: "{SOURCE}" }} }}
""".encode()
RENDER_CONFIG = f"""buffers {{ size_kb: 4096 fill_policy: RING_BUFFER }}
buffers {{ size_kb: 4096 fill_policy: RING_BUFFER }}
buffers {{ size_kb: 8192 fill_policy: RING_BUFFER }}
duration_ms: 12000
data_sources {{ config {{ name: "{SOURCE}" target_buffer: 0 }} }}
data_sources {{ config {{ name: "{GRAPHICS_SOURCE}" target_buffer: 1 }} }}
data_sources {{
  config {{
    name: "{FTRACE_SOURCE}"
    target_buffer: 2
    ftrace_config {{
      atrace_categories: "gfx"
      atrace_categories: "view"
      atrace_apps: "{HOST_PACKAGE}"
    }}
  }}
}}
""".encode()
SCHEDULER_EVENTS = ("sched/sched_switch", "sched/sched_waking")
SCHEDULER_CONFIG = RENDER_CONFIG.replace(
    b'      atrace_categories: "gfx"',
    b"".join(f'      ftrace_events: "{event}"\n'.encode() for event in SCHEDULER_EVENTS)
    + b'      atrace_categories: "gfx"',
)
DIAGNOSTIC_ERRORS = (OSError, ValueError, KeyError, TypeError, ZeroDivisionError, subprocess.SubprocessError)


def attempt_hashes(folder):
    files = {}
    for name in (*ATTEMPT_FILES, *(path.name for path in sorted(folder.glob("before_*.png")))):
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


def frame_timeline_support(device, provider_log, *, render_stages=False):
    try:
        providers = subprocess.check_output(
            ["adb", "-s", device, "shell", "perfetto", "--query"],
            text=True, stderr=subprocess.STDOUT, timeout=5,
        )
        provider_log.write_text(providers, encoding="utf-8")
    except DIAGNOSTIC_ERRORS as error:
        return f"could not query Perfetto providers ({error})"
    names = {line.split(maxsplit=1)[0] for line in providers.splitlines() if line.strip()}
    required = RENDER_SOURCES if render_stages else (SOURCE,)
    missing = [name for name in required if name not in names]
    if missing:
        return f"Perfetto provider {', '.join(missing)} is unavailable"
    if render_stages:
        try:
            categories = subprocess.check_output(
                ["adb", "-s", device, "shell", "atrace", "--list_categories"],
                text=True, stderr=subprocess.STDOUT, timeout=5,
            )
            provider_log.with_name(ATRACE_CATEGORIES).write_text(categories, encoding="utf-8")
        except DIAGNOSTIC_ERRORS as error:
            return f"could not query stock atrace categories ({error})"
        if not {"gfx", "view"}.issubset(re.findall(r"(?m)^\s*(\w+)\s+-\s", categories)):
            return "stock atrace gfx/view categories are unavailable"
    return None


def host_identity(adb, *, timeout=3):
    text = subprocess.check_output([
        *adb, "shell", f"cat /proc/sys/kernel/random/boot_id && pidof {HOST_PACKAGE}",
    ], text=True, stderr=subprocess.STDOUT, timeout=timeout)
    lines = text.splitlines()
    if (len(lines) != 2 or re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", lines[0]) is None
            or re.fullmatch(r"[0-9]{1,10}", lines[1]) is None or not 1 < int(lines[1]) < 1 << 31):
        raise ValueError("Expected one live Native Shell host PID and emulator boot ID")
    return {"boot_id": lines[0], "pid": int(lines[1])}


def write_screenrecord_clock(video, output):
    time_base, pairs = read_frame_clock(video)
    with output.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(("frame", "video_pts", "presentation_seconds", "boot_time_ns"))
        for frame, (pts, boot) in enumerate(pairs, 1):
            writer.writerow((frame, pts, f"{float(pts * time_base):.9f}", boot))


class FrameTimelineCapture:
    def __init__(self, device, folder, *, render_stages=False, scheduling=False):
        self.adb = ["adb", "-s", device]
        self.folder = folder
        self.remote = f"/data/misc/perfetto-traces/nsh-sheet-{uuid4().hex}.pftrace"
        self.process = None
        self.config = RENDER_CONFIG if render_stages else CONFIG
        if scheduling:
            self.config = SCHEDULER_CONFIG
        unsupported = frame_timeline_support(device, folder / PROVIDERS, render_stages=render_stages)
        self.issues = [unsupported] if unsupported else []
        self.evidence = []
        self.host = None
        try:
            for name in (TRACE, LOG, TRANSFER_LOG, CLOCK):
                (folder / name).unlink(missing_ok=True)
        except OSError as error:
            self.issues.append(f"could not clear previous diagnostic files ({error})")

    def start(self):
        if self.issues:
            return
        try:
            self.host = host_identity(self.adb)
            (self.folder / TRACE_CONFIG).write_bytes(self.config)
            with (self.folder / LOG).open("wb") as log:
                self.evidence.append(LOG)
                self.process = subprocess.Popen([
                    *self.adb, "shell", "-T", "perfetto", "--txt", "-c", "-", "-o", self.remote,
                ], stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT)
            with self.process.stdin as config:
                config.write(self.config)
        except DIAGNOSTIC_ERRORS as error:
            self.issues.append(f"could not start FrameTimeline ({error})")

    def confirm_host(self):
        if self.process is None or self.host is None:
            return
        try:
            final = host_identity(self.adb)
            if final != self.host:
                raise ValueError("Native Shell host identity changed during the original recording")
            (self.folder / HOST).write_text(json.dumps({
                "serial": self.adb[2], "before": self.host, "after": final,
            }, indent=2) + "\n", encoding="utf-8")
        except DIAGNOSTIC_ERRORS as error:
            self.issues.append(f"could not confirm the same host window owner ({error})")

    def trace_command(self, log, *args, timeout=8):
        command = [*self.adb, *args]
        print(f"command={command!r}", file=log, flush=True)
        try:
            result = subprocess.run(command, capture_output=True, text=True, errors="replace", timeout=timeout)
        except subprocess.TimeoutExpired as error:
            print(f"timeout={timeout}\nstdout={error.stdout!r}\nstderr={error.stderr!r}", file=log, flush=True)
            raise
        print(f"returncode={result.returncode}\nstdout={result.stdout!r}\nstderr={result.stderr!r}", file=log, flush=True)
        result.check_returncode()
        return result.stdout

    def archive_trace(self):
        log_text = (self.folder / LOG).read_text(encoding="utf-8")
        sizes = re.findall(r"(?m)^.* Wrote ([0-9]{1,9}) bytes into " + re.escape(self.remote) + r"$", log_text)
        if len(sizes) != 1 or not 0 < (size := int(sizes[0])) <= 32 * 1024 * 1024:
            raise ValueError("Perfetto lacks one bounded completion length for the original guest trace")
        if self.host is None:
            raise ValueError("Original FrameTimeline has no guest boot receipt")
        remote = quote(self.remote)
        boot = self.host["boot_id"]
        same_boot = (
            "set -eu\n"
            "boot=$(cat /proc/sys/kernel/random/boot_id)\n"
            'printf "%s\\n" "$boot"\n'
            f'[ "$boot" = {quote(boot)} ] || {{ echo "Android boot changed" >&2; exit 1; }}\n'
        )
        inspect = (same_boot
                   + f'[ -f {remote} ] && [ ! -L {remote} ] || '
                     '{ echo "Original Perfetto trace is missing or not a regular file" >&2; exit 1; }\n'
                   + f'stat -c %s {remote}\nsha256sum {remote}')
        path = self.folder / TRACE
        original_digest = None
        with (self.folder / TRANSFER_LOG).open("w", encoding="utf-8") as log:
            for attempt, suffix in enumerate((".partial", ".retry.partial")):
                partial = path.with_suffix(path.suffix + suffix)
                try:
                    receipt = self.trace_command(log, "shell", "-T", inspect).splitlines()
                    if len(receipt) != 3 or receipt[:2] != [boot, str(size)]:
                        raise ValueError("Guest trace boot or file size differs from the original Perfetto receipt")
                    sha = re.fullmatch(r"([0-9a-f]{64})  " + re.escape(self.remote), receipt[2])
                    if sha is None or (original_digest is not None and sha[1] != original_digest):
                        raise ValueError("Guest trace does not have the same SHA-256 at the original path")
                    original_digest = sha[1]
                    self.trace_command(log, "pull", self.remote, str(partial))
                    if partial.stat().st_size != size:
                        raise ValueError("Pulled FrameTimeline size differs from the completed guest trace")
                    with partial.open("rb") as raw:
                        if file_digest(raw, "sha256").hexdigest() != original_digest:
                            raise ValueError("Pulled FrameTimeline SHA-256 differs from the completed guest trace")
                    if self.trace_command(log, "shell", "-T", same_boot).splitlines() != [boot]:
                        raise ValueError("Android boot changed after the FrameTimeline pull")
                    partial.replace(path)
                    self.evidence.append(TRACE)
                    break
                except subprocess.CalledProcessError as error:
                    reason = error.stderr.strip().removeprefix("adb: ").removeprefix("error: ")
                    reason = reason.removeprefix("failed to get feature set: ")
                    if attempt or reason not in ("device offline", f"device '{self.adb[2]}' not found"):
                        raise
                    self.trace_command(log, "wait-for-device", timeout=8)
            try:
                # The unique remote file stays available for recovery until local promotion succeeds.
                self.trace_command(log, "shell", "-T", same_boot + f"rm -f {remote}", timeout=5)
            except DIAGNOSTIC_ERRORS as error:
                self.issues.append(f"could not clean up the tracing session ({error})")

    def finish(self, video):
        if self.process is not None:
            try:
                if self.process.wait(timeout=15) != 0:
                    raise ValueError("guest Perfetto exited unsuccessfully")
                self.archive_trace()
            except DIAGNOSTIC_ERRORS as error:
                self.issues.append(f"no usable FrameTimeline trace ({error})")
            finally:
                try:
                    if self.process.poll() is None:
                        self.process.kill()
                        self.process.wait(timeout=2)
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
        return f"Unverified · {details}"
