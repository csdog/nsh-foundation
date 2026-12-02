"""Local transport checks for the manual Android Sheet recorder."""

from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, call, patch

from PIL import Image, ImageDraw

import mobile_sheet_diagnostic as sheet


class SheetRecorder(unittest.TestCase):
    def test_ready_waits_for_the_complete_screenshot(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            path = folder / "ready.png"
            path.write_bytes(b"unfinished")
            with patch.object(sheet.time, "sleep",
                              side_effect=lambda _: Image.new("RGB", (10, 10)).save(path)) as pause:
                sheet.wait_ready(folder, Mock(poll=Mock(return_value=None)), 5)
                pause.assert_called_once()

    def test_pid_requires_a_complete_bounded_line(self):
        read, write = os.pipe()
        with open(read, "rb", buffering=0) as stream, open(write, "wb", buffering=0) as sender:
            sender.write(b"32")
            with patch.object(sheet.select, "select", side_effect=[([stream], [], []), ([], [], [])]):
                with self.assertRaisesRegex(RuntimeError, "complete PID"):
                    sheet.read_pid(stream)
            sender.write(b"321\r\n")
            self.assertEqual(sheet.read_pid(stream), 321)

    def test_guard_refuses_a_reused_pid_for_a_different_guest_path(self):
        command = ["screenrecord", "--time-limit", "40", "/sdcard/owned.mp4"]
        with TemporaryDirectory() as temp:
            entry = Path(temp) / "cmdline"
            script = sheet.stop_command(321, command).replace("/proc/321/cmdline", str(entry))
            script = script.replace("kill -2 321", "echo signaled")
            for tail, status in ((command[-1], 0), ("/sdcard/foreign.mp4", 1)):
                entry.write_bytes(b"\x00".join(arg.encode() for arg in [*command[:-1], tail]) + b"\x00")
                result = subprocess.run(["sh", "-c", script], capture_output=True)
                self.assertEqual(result.returncode, status)
                self.assertEqual(b"signaled" in result.stdout, status == 0)

    def test_handshake_requires_exact_live_recorder_before_acknowledgement(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            status = folder / "status.txt"
            recorder = Mock(poll=Mock(return_value=None))
            child = Mock(poll=Mock(return_value=None))
            owned = ["screenrecord", "--time-limit", "40", "/sdcard/owned.mp4"]
            calls = []

            def check(args, **options):
                self.assertFalse(status.exists())
                self.assertIn("/proc/321/cmdline", args[-1])
                self.assertIn(owned[-1], args[-1])
                self.assertNotIn("kill", args[-1])
                self.assertTrue(0 < options["timeout"] <= 2)
                calls.append(args)
                return Mock(returncode=1 if len(calls) == 1 else 0)

            with (patch.object(sheet, "ios_recorder_status", return_value=status),
                  patch.object(sheet.subprocess, "run", side_effect=check),
                  patch.object(sheet.time, "sleep")):
                sheet.acknowledge_android_recorder(["adb", "-s", "emulator-test"], folder, recorder, child,
                                                   321, owned, BytesIO())
                self.assertEqual(status.read_text(), "transport-ready")
                receipt = json.loads((folder / "recorder-handshake.json").read_text())
                self.assertEqual(receipt["guest_pid"], 321)
                self.assertIn("pending", receipt["first_original_frame"])
                status.unlink()
                child.poll.return_value = 1
                with self.assertRaisesRegex(RuntimeError, "verified live process"):
                    sheet.acknowledge_android_recorder(["adb", "-s", "emulator-test"], folder, recorder, child,
                                                       321, owned, BytesIO())
                self.assertFalse(status.exists())
                self.assertEqual(len(calls), 2)

    def test_marker_free_original_first_frame_must_precede_input(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            raw = folder / "gesture.mp4"
            before = Image.new("RGB", (100, 160), "#eeeeee")
            settled = before.copy()
            ImageDraw.Draw(settled).rectangle((45, 65, 68, 72), fill="#222222")
            before.save(folder / "before.png")
            settled.save(folder / "settled.png")
            # Recorder activity at the left is ignored.
            frame = before.copy()
            ImageDraw.Draw(frame).rectangle((0, 20, 18, 120), fill="#111111")
            for image, expected in ((frame, "observed"), (settled, "unverified")):
                packet = BytesIO()
                image.save(packet, format="PNG")
                with patch.object(sheet.subprocess, "check_output", return_value=packet.getvalue()):
                    self.assertEqual(sheet.closed_before(raw)["status"], expected)
            before.save(folder / "settled.png")
            with patch.object(sheet.subprocess, "check_output", return_value=packet.getvalue()):
                with self.assertRaisesRegex(ValueError, "outside the marker"):
                    sheet.closed_before(raw)

    def test_archive_retains_bytes_on_transport_failure(self):
        for failure in (None, "pid", "stop", "finalize", "pull"):
            with self.subTest(failure=failure), TemporaryDirectory() as temp:
                root = Path(temp)
                ready = root / "ready.png"
                Image.new("RGB", (32, 64), "#eeeeee").save(ready)
                recorder = Mock(stdout=BytesIO(b"321\n"), poll=Mock(return_value=None), wait=Mock(return_value=0))
                if failure == "finalize":
                    recorder.wait.side_effect = (subprocess.TimeoutExpired("recorder", 12), 0)
                commands = []

                def command(args, *, timeout, stdout, stderr, check):
                    if args[3] == "pull":
                        commands.append("pull")
                        self.assertEqual(timeout, 10)
                        Path(args[-1]).write_bytes(b"raw recording")
                        if failure == "pull":
                            raise subprocess.TimeoutExpired(args, timeout)
                    elif args[3:5] == ["shell", "rm"]:
                        commands.append("rm")
                        self.assertEqual(timeout, 2)
                    else:
                        commands.append("guarded stop")
                        self.assertEqual(timeout, 5)
                        if failure == "stop":
                            raise subprocess.TimeoutExpired(args, timeout)

                def settle(proc, capture, marker, timeout):
                    self.assertEqual(timeout, 40)
                    marker.touch()

                with (patch.object(sheet.subprocess, "check_output", return_value=ready.read_bytes()),
                      patch.object(sheet.subprocess, "Popen", return_value=recorder),
                      patch.object(sheet.subprocess, "run", side_effect=command),
                      patch.object(sheet, "read_pid", side_effect=RuntimeError("incomplete PID") if failure == "pid" else None,
                                   return_value=321),
                      patch.object(sheet, "acknowledge_android_recorder"),
                      patch.object(sheet, "wait_for_recording_end", side_effect=settle)):
                    if failure:
                        with self.assertRaises(RuntimeError):
                            sheet.record_android("emulator-test", root, Mock())
                    else:
                        self.assertEqual(sheet.record_android("emulator-test", root, Mock()), root / "gesture.mp4")
                archive = root / ("gesture.mp4.partial" if failure == "pull" else "gesture.mp4")
                self.assertEqual(archive.read_bytes(), b"raw recording")
                self.assertTrue((root / "display.png").is_file())
                self.assertTrue((root / "recorder-adb.log").is_file())
                self.assertTrue(recorder.stdout.closed)
                waits = [call(timeout=12), call(timeout=2)] if failure == "finalize" else [call(timeout=12)]
                self.assertEqual(recorder.wait.call_args_list, waits)
                self.assertEqual(recorder.kill.call_count, int(failure == "finalize"))
                if failure == "pid":
                    recorder.terminate.assert_called_once()
                    self.assertEqual(commands, ["pull"])
                else:
                    self.assertEqual(commands, ["guarded stop", "pull"] + ([] if failure else ["rm"]))

    def test_failed_capture_still_reports_retained_original(self):
        with TemporaryDirectory() as temp:
            output = Path(temp)
            runner = Mock(pid=730, poll=Mock(return_value=None), wait=Mock(return_value=0))

            def fail(_device, folder, _runner):
                (folder / "gesture.mp4").write_bytes(b"original recording")
                raise RuntimeError("recorder failed after original pull")

            with (patch.object(sheet.subprocess, "Popen", return_value=runner),
                  patch.object(sheet, "wait_ready"), patch.object(sheet, "record_android", side_effect=fail),
                  patch.object(sheet, "analyze_timestamps", return_value={"frames": 3}) as analyze,
                  patch.object(sheet, "revision", return_value="source"), patch.object(sheet.os, "killpg") as kill):
                self.assertEqual(sheet.capture("android", "emulator-test", output), 1)
            analyze.assert_called_once()
            kill.assert_called_once_with(730, sheet.signal.SIGTERM)
            report = json.loads((output / "report.json").read_text())
            self.assertEqual(report["video"], {"ordinary": {"frames": 3}})
            self.assertEqual((report["capture_status"], report["motion_status"]), ("failed", "unverified"))

    def test_bad_ordinary_analysis_preserves_later_trials_and_fails_report(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            runner = Mock(poll=Mock(side_effect=(0,)), wait=Mock(return_value=0))
            events = []

            def record(_device, trial, _runner):
                events.append(("record", trial.name))
                raw = trial / "gesture.mp4"
                raw.write_bytes(trial.name.encode())
                return raw

            def analyze(raw):
                events.append(("analyze", raw.parent.name))
                if raw.parent.name.endswith("ordinary"):
                    raise ValueError("duplicate original PTS")
                return {"frames": 3, "first_original_pts_seconds": "0.000000"}

            with (patch.object(sheet.subprocess, "Popen", return_value=runner) as processes,
                  patch.object(sheet, "wait_ready"),
                  patch.object(sheet, "ios_recorder_status", side_effect=lambda trial: trial / "status.txt"),
                  patch.object(sheet, "record_android", side_effect=record),
                  patch.object(sheet, "analyze_timestamps", side_effect=analyze),
                  patch.object(sheet, "closed_before", return_value={"status": "observed"}),
                  patch.object(sheet, "revision", return_value="source")):
                self.assertEqual(sheet.capture("android", "emulator-test", folder), 1)
                processes.assert_called_once()
            ordered = [f"sheet-diagnostic-{mode}" for mode in sheet.MODES]
            self.assertEqual(events, [("record", trial) for trial in ordered]
                             + [("analyze", trial) for trial in ordered])
            report = json.loads((folder / "report.json").read_text())
            self.assertEqual((report["capture_status"], report["motion_status"]), ("failed", "unverified"))
            self.assertEqual(report["video"]["ordinary"]["analysis_error"], "duplicate original PTS")
            self.assertEqual(report["video"]["reverse"]["closed_before"]["status"], "observed")
            self.assertEqual(report["video"]["reduced"]["closed_before"]["status"], "observed")
            for trial in ordered:
                self.assertEqual((folder / trial / "gesture.mp4").read_bytes(), trial.encode())


if __name__ == "__main__":
    unittest.main()
