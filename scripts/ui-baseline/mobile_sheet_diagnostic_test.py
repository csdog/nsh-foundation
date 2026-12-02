"""Local transport checks for the manual Android Sheet recorder."""

from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, call, patch

from PIL import Image

import mobile_sheet_diagnostic as sheet


class SheetRecorder(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
