from pathlib import Path
import json
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from trace_capture import CONFIG, TraceCapture, packet_inventory


OWNER = {"boot": "38cbc08c-dcbb-4427-a8a3-649ece29eebc", "pid": 42}
NONCE = "00000000000000ab"
ATTEMPT = "1" * 32
PROVIDER_LOG = b"""
android.surfaceflinger.frame             /system/bin/surfaceflinger
android.surfaceflinger.frametimeline     /system/bin/surfaceflinger
android.surfaceflinger.transactions      /system/bin/surfaceflinger
linux.ftrace                             perfetto.traced_probes   gfx,input,view,webview
"""


def packet(kind, message=b"x"):
    key = kind * 8 + 2
    prefix = bytes([key]) if key < 128 else bytes([128 | (key & 127), key >> 7])
    body = prefix + bytes([len(message)]) + message
    return b"\x0a" + bytes([len(body)]) + body


class FakeLease:
    serial = "emulator-5554"

    def __init__(self, raw, *, providers=PROVIDER_LOG, uid=b"2000", start_code=0, reported_size=None):
        self.raw, self.providers, self.uid, self.start_code = raw, providers, uid, start_code
        self.reported_size = len(raw) if reported_size is None else reported_size
        self.events = []

    def verify(self, owner):
        self.events.append(("verify", owner))
        if owner != OWNER:
            raise ValueError("wrong lease owner")

    def run(self, argv, *, timeout, input):
        self.events.append((argv, timeout, input))
        code = 0
        if argv == ("shell", "-T", "id", "-u"):
            output = self.uid
        elif argv == ("shell", "-T", "cat", "/proc/sys/kernel/random/boot_id"):
            output = OWNER["boot"].encode()
        elif argv == ("shell", "-T", "getprop", "ro.build.version.sdk"):
            output = b"35"
        elif argv == ("shell", "-T", "getprop", "ro.build.type"):
            output = b"userdebug"
        elif argv == ("shell", "-T", "perfetto", "--query", "--long"):
            output = self.providers
        elif argv[:7] == ("shell", "-T", "perfetto", "--background-wait", "--txt", "-c", "-"):
            output, code = b"4321\n", self.start_code
        elif argv == ("shell", "-T", "test", "-d", "/proc/4321"):
            output, code = b"", 1
        elif argv[:5] == ("shell", "-T", "stat", "-c", "%s"):
            output = str(self.reported_size).encode()
        elif argv[:4] == ("exec-out", "/system/bin/toybox", "head", "-c"):
            content = OWNER["boot"].encode() if argv[5] == "/proc/sys/kernel/random/boot_id" else self.raw
            output = content[:int(argv[4])]
        else:
            raise AssertionError(f"Unexpected device command: {argv}")
        return subprocess.CompletedProcess(argv, code, output, b"")


class TraceCaptureTest(unittest.TestCase):
    def test_config_and_nonce_trace_ready_before_capture(self):
        raw = b"".join(packet(field) for field in (1, 57, 76, 94))
        with tempfile.TemporaryDirectory() as scratch:
            output = Path(scratch) / "trace"
            lease = FakeLease(raw)
            trace = TraceCapture(output, lease, OWNER, NONCE)
            with self.assertRaisesRegex(ValueError, "acknowledged trace"):
                trace.bind_stream(10)
            with patch("trace_capture.time.monotonic_ns", side_effect=[10_000, 20_000]):
                trace.start(ATTEMPT)
            self.assertTrue(trace.ready)
            with self.assertRaisesRegex(ValueError, "acknowledged trace"):
                trace.bind_stream(6_000_000_000)
            trace.bind_stream(30_000)
            with patch("trace_capture.time.monotonic_ns", return_value=40_000):
                self.assertTrue(trace.finish())
            self.assertEqual((output / "calibration.pftrace").read_bytes(), raw)
            receipt = json.loads((output / "trace-receipt.json").read_text())
            self.assertEqual(receipt["raw_stream_started_monotonic_ns"], 30_000)
            self.assertFalse(receipt["physical_presentation_verified"])
            self.assertEqual(receipt["packet_counts"]["transactions"], 1)
            ready = json.loads((output / "ready.json").read_text())
            self.assertEqual((ready["nonce"], ready["attempt"]), (NONCE, ATTEMPT))
            config = (output / "perfetto-config.pbtxt").read_bytes()
            self.assertEqual(config, CONFIG)
            self.assertIn(b'mode: MODE_ACTIVE', config)
            self.assertIn(b'duration_ms: 6000', config)
            self.assertNotIn(b"atrace_apps: \"*\"", config)
            self.assertEqual(config.count(b'name: '), 4)
            commands = [entry[0] for entry in lease.events if isinstance(entry[0], tuple)]
            query = commands.index(("shell", "-T", "perfetto", "--query", "--long"))
            start = next(index for index, cmd in enumerate(commands) if "--background-wait" in cmd)
            self.assertLess(query, start)
            self.assertFalse(any("root" in cmd or "setprop" in cmd for cmd in commands))

    def test_missing_packets_keeps_byte_exact_raw_trace_and_failed_status(self):
        raw = packet(1) + packet(57) + packet(76)
        with tempfile.TemporaryDirectory() as scratch:
            output = Path(scratch) / "trace"
            trace = TraceCapture(output, FakeLease(raw), OWNER, NONCE)
            trace.start(ATTEMPT)
            trace.bind_stream(trace.background_return)
            self.assertFalse(trace.finish())
            self.assertEqual((output / "calibration.pftrace").read_bytes(), raw)
            receipt = json.loads((output / "trace-receipt.json").read_text())
            self.assertIn("transactions", receipt["issue"])
            self.assertEqual(receipt["status"], "incomplete")

    def test_root_missing_provider_or_start_failure_never_acknowledges(self):
        for lease in (
            FakeLease(b"x", uid=b"0"),
            FakeLease(b"x", providers=PROVIDER_LOG.replace(b"android.surfaceflinger.transactions", b"missing")),
            FakeLease(b"x", start_code=2),
        ):
            with self.subTest(events=lease.events), tempfile.TemporaryDirectory() as scratch:
                output = Path(scratch) / "trace"
                trace = TraceCapture(output, lease, OWNER, NONCE)
                with self.assertRaises((ValueError, subprocess.CalledProcessError)):
                    trace.start(ATTEMPT)
                self.assertFalse((output / "ready.json").exists())
                self.assertFalse(trace.finish())
                self.assertTrue((output / "trace-receipt.json").is_file())

    def test_inventory_rejects_truncation_and_unexpected_compression(self):
        with self.assertRaisesRegex(ValueError, "Truncated"):
            packet_inventory(packet(94)[:-1])
        with self.assertRaisesRegex(ValueError, "compressed"):
            packet_inventory(packet(50))

    def test_oversized_or_growing_trace_never_reads_unbounded_stdout(self):
        for reported in (110, 64):
            with self.subTest(reported=reported), tempfile.TemporaryDirectory() as scratch, patch(
                "trace_capture.MAX_TRACE_BYTES", 100,
            ):
                output = Path(scratch) / "trace"
                lease = FakeLease(b"x" * 110, reported_size=reported)
                trace = TraceCapture(output, lease, OWNER, NONCE)
                trace.start(ATTEMPT)
                trace.bind_stream(trace.background_return)
                self.assertFalse(trace.finish())
                self.assertFalse((output / "calibration.pftrace").exists())
                receipt = json.loads((output / "trace-receipt.json").read_text())
                execs = [entry[0] for entry in lease.events if isinstance(entry[0], tuple)
                         and entry[0][0] == "exec-out" and entry[0][-1] == trace.remote]
                if reported > 100:
                    self.assertEqual(execs, [])
                    self.assertIn("unbounded", receipt["issue"])
                else:
                    self.assertEqual(execs, [("exec-out", "/system/bin/toybox", "head", "-c", "65", trace.remote)])
                    self.assertIn("length changed", receipt["issue"])
