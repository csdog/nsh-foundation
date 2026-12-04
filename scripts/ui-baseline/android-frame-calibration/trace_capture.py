"""Collect the calibration's original Perfetto trace through a caller-owned ADB lease."""
from collections import Counter
from hashlib import sha256
import json
import re
import subprocess
import time


DURATION_MS = 6000
RAW_WINDOW_NS = 1_200_000_000
MAX_TRACE_BYTES = 32 * 1024 * 1024
APP = "com.longbridge.nsh.host"
SOURCES = ("linux.ftrace", "android.surfaceflinger.frame", "android.surfaceflinger.frametimeline",
           "android.surfaceflinger.transactions")
PACKETS = {1: "ftrace", 57: "graphics_frame_event", 76: "frame_timeline", 94: "transactions"}
CONFIG = f"""buffers {{ size_kb: 8192 fill_policy: DISCARD }}
buffers {{ size_kb: 8192 fill_policy: DISCARD }}
duration_ms: {DURATION_MS}
data_sources {{
  config {{
    name: "linux.ftrace"
    target_buffer: 1
    ftrace_config {{
      atrace_categories: "gfx"
      atrace_categories: "view"
      atrace_apps: "{APP}"
    }}
  }}
}}
data_sources {{ config {{ name: "android.surfaceflinger.frame" }} }}
data_sources {{ config {{ name: "android.surfaceflinger.frametimeline" }} }}
data_sources {{
  config {{
    name: "android.surfaceflinger.transactions"
    surfaceflinger_transactions_config {{ mode: MODE_ACTIVE }}
  }}
}}
""".encode()


def varint(data, start):
    value = 0
    for shift in range(0, 70, 7):
        if start >= len(data):
            break
        byte = data[start]
        start += 1
        value |= (byte & 127) << shift
        if byte < 128 and value < 1 << 64:
            return value, start
    raise ValueError("Truncated or invalid Perfetto varint")


def proto_fields(data):
    offset = 0
    while offset < len(data):
        key, offset = varint(data, offset)
        field, wire = divmod(key, 8)
        if not field:
            raise ValueError("Invalid Perfetto packet field")
        if wire == 0:
            _, offset = varint(data, offset)
            continue
        if wire == 2:
            size, offset = varint(data, offset)
        elif wire in (1, 5):
            size = 8 if wire == 1 else 4
        else:
            raise ValueError("Unsupported Perfetto packet wire type")
        end = offset + size
        if end > len(data):
            raise ValueError("Truncated Perfetto packet")
        if wire == 2:
            yield field, data[offset:end]
        offset = end


def packet_inventory(raw):
    counts = Counter({name: 0 for name in PACKETS.values()})
    for item, packet in proto_fields(memoryview(raw)):
        if item != 1:
            continue
        for field, payload in proto_fields(packet):
            if field == 50:
                raise ValueError("Unexpected compressed Perfetto packet")
            if payload and field in PACKETS:
                counts[PACKETS[field]] += 1
    return dict(counts)


class TraceCapture:
    """A lease supplies verify(owner) and run(argv, timeout, input), without a serial fallback."""

    def __init__(self, output, lease, owner, nonce):
        if getattr(lease, "serial", None) != "emulator-5554":
            raise ValueError("An existing managed emulator ADB lease is required")
        if not re.fullmatch(r"[0-9a-f]{16}", nonce) or int(nonce, 16) == 0:
            raise ValueError("Missing calibration nonce for Perfetto")
        self.output, self.lease, self.owner, self.nonce = output, lease, owner, nonce
        output.mkdir(mode=0o700, exist_ok=False)
        self.attempt = None
        self.remote = None
        self.pid = None
        self.earliest_start = None
        self.background_return = None
        self.raw_start = None
        self.ready = False
        self.finished = False
        self.ok = False

    def command(self, *argv, input=None, timeout=4):
        result = self.lease.run(argv, timeout=timeout, input=input)
        result.check_returncode()
        return result.stdout

    def save(self, name, data):
        with (self.output / name).open("xb") as file:
            file.write(data)
        return sha256(data).hexdigest()

    def write_json(self, name, data):
        return self.save(name, (json.dumps(data, indent=2) + "\n").encode())

    def check_boot(self):
        self.lease.verify(self.owner)
        actual = {
            "shell_uid": self.command("shell", "-T", "id", "-u").decode().strip(),
            "boot": self.command("shell", "-T", "cat", "/proc/sys/kernel/random/boot_id").decode().strip(),
            "api": self.command("shell", "-T", "getprop", "ro.build.version.sdk").decode().strip(),
            "build_type": self.command("shell", "-T", "getprop", "ro.build.type").decode().strip(),
        }
        if actual != {"shell_uid": "2000", "boot": self.owner["boot"], "api": "35", "build_type": "userdebug"}:
            raise ValueError("Perfetto requires the same non-root stock API 35 userdebug boot")
        return actual

    def start(self, attempt):
        if self.attempt is not None or not re.fullmatch(r"[0-9a-f]{32}", attempt or ""):
            raise ValueError("Perfetto requires one exact ready attempt")
        self.attempt = attempt
        guest = self.check_boot()
        probe = self.command(
            "exec-out", "/system/bin/toybox", "head", "-c", "1", "/proc/sys/kernel/random/boot_id",
        )
        if probe != guest["boot"][:1].encode():
            raise ValueError("The owned guest did not verify the exact bounded byte reader")
        provider_log = self.command("shell", "-T", "perfetto", "--query", "--long")
        provider_sha = self.save("perfetto-providers.log", provider_log)
        digest = self.save("perfetto-config.pbtxt", CONFIG)
        lines = [line.split() for line in provider_log.decode().splitlines() if line.strip()]
        providers = {line[0] for line in lines}
        ftrace = [line for line in lines if line[0] == "linux.ftrace"]
        categories = len(ftrace) == 1 and bool(re.search(
            r"\bgfx\b.*\bview\b|\bview\b.*\bgfx\b", " ".join(ftrace[0])
        ))
        missing = sorted(set(SOURCES) - providers)
        capability_sha = self.write_json("capability.json", {
            "guest": guest, "owner": self.owner, "nonce": self.nonce, "attempt": attempt,
            "providers_sha256": provider_sha, "config_sha256": digest,
            "missing_providers": missing, "gfx_and_view_advertised": categories,
            "bounded_byte_reader": "/system/bin/toybox head -c",
        })
        if missing or not categories:
            raise ValueError("Guest did not register the required Perfetto providers and gfx/view")

        self.remote = f"/data/misc/perfetto-traces/nsh-calibration-{self.nonce}-{attempt}.pftrace"
        self.earliest_start = time.monotonic_ns()
        result = self.lease.run(
            ("shell", "-T", "perfetto", "--background-wait", "--txt", "-c", "-", "-o", self.remote),
            timeout=5, input=CONFIG,
        )
        self.background_return = time.monotonic_ns()
        stdout_sha = self.save("perfetto-start.stdout", result.stdout)
        stderr_sha = self.save("perfetto-start.stderr", result.stderr)
        result.check_returncode()
        pid = result.stdout.decode().strip()
        if not re.fullmatch(r"[1-9][0-9]*", pid):
            raise ValueError("Perfetto did not acknowledge an exact background PID")
        self.pid = pid
        if self.check_boot() != guest:
            raise ValueError("Guest changed while acknowledging the trace")
        self.write_json("ready.json", {
            "nonce": self.nonce, "attempt": attempt, "background_pid": int(pid),
            "start_command_monotonic_ns": self.earliest_start,
            "background_return_monotonic_ns": self.background_return,
            "capability_sha256": capability_sha, "stdout_sha256": stdout_sha, "stderr_sha256": stderr_sha,
        })
        self.ready = True

    def bind_stream(self, started):
        if not self.ready or self.raw_start is not None or started < self.background_return or (
            started + RAW_WINDOW_NS > self.earliest_start + DURATION_MS * 1_000_000
        ):
            raise ValueError("The acknowledged trace does not cover the raw stream deadline")
        self.raw_start = started

    def collect(self):
        if self.pid is None:
            raise ValueError("No uniquely acknowledged Perfetto capture to collect")
        self.lease.verify(self.owner)
        # The duration limits capture on the guest. Give the stock file finalizer bounded time.
        stop_by = self.background_return + (DURATION_MS + 3000) * 1_000_000
        while time.monotonic_ns() < stop_by:
            status = self.lease.run(("shell", "-T", "test", "-d", f"/proc/{self.pid}"), timeout=2, input=None)
            if status.returncode == 1 and not status.stderr:
                break
            status.check_returncode()
            time.sleep(0.1)
        else:
            raise ValueError("Perfetto did not finish within its bounded file-finalization interval")
        self.check_boot()
        length = self.command("shell", "-T", "stat", "-c", "%s", self.remote).decode().strip()
        if not re.fullmatch(r"[1-9][0-9]{0,8}", length) or int(length) > MAX_TRACE_BYTES:
            raise ValueError("Perfetto trace size is missing or unbounded")
        size = int(length)
        # A trace can grow after stat. Bound guest stdout even in that case.
        raw = self.command("exec-out", "/system/bin/toybox", "head", "-c", str(size + 1), self.remote, timeout=8)
        self.check_boot()
        if len(raw) != size:
            raise ValueError("Perfetto raw trace length changed during collection")
        return raw

    def finish(self):
        if self.finished:
            return self.ok
        self.finished = True
        receipt = {
            "nonce": self.nonce, "attempt": self.attempt, "raw_stream_started_monotonic_ns": self.raw_start,
            "physical_presentation_verified": False,
        }
        try:
            raw = self.collect()
            receipt["trace_sha256"] = self.save("calibration.pftrace", raw)
            receipt["trace_bytes"] = len(raw)
            counts = packet_inventory(raw)
            receipt["packet_counts"] = counts
            missing = [name for name, count in counts.items() if count == 0]
            if missing:
                raise ValueError("Missing trace payloads: " + ", ".join(missing))
            if self.raw_start is None:
                raise ValueError("Trace was never bound to the raw capture window")
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            receipt.update(status="incomplete", issue=str(error))
        else:
            receipt["status"] = "trace observed"
            self.ok = True
        self.write_json("trace-receipt.json", receipt)
        return self.ok
