"""Exercise the Drawer recorder without a device."""

from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import unittest
from unittest.mock import Mock, patch

import android_drawer_recorder as drawer


class DrawerRecorderTest(unittest.TestCase):
    def test_tail_waits_full_three_seconds_and_rejects_early_exit(self):
        time = 50.0
        recorder = Mock()
        capture = Mock()
        capture.poll.return_value = None

        def pause(seconds):
            nonlocal time
            self.assertGreater(seconds, 0)
            time += seconds

        recorder.poll.return_value = None
        drawer.wait_tail(recorder, capture, clock=lambda: time, pause=pause)
        self.assertEqual(time, 53)
        recorder.poll.return_value = 0
        with self.assertRaisesRegex(RuntimeError, "recorder exited"):
            drawer.wait_tail(recorder, capture, clock=lambda: time, pause=pause)

    def test_stop_requires_exact_screenrecord_command_and_safe_pid(self):
        with TemporaryDirectory() as directory:
            cmdline = Path(directory) / "cmdline"
            command = ["screenrecord", "--verbose", "--time-limit", "40", "/sdcard/our-trial.mp4"]
            script = drawer.stop_command(345, command).replace("/proc/345/cmdline", str(cmdline))
            script = script.replace("kill -2 345", "echo owned-recorder-signaled")
            for args, owned in ((command, True), (["/system/bin/screenrecord", *command[1:]], True),
                                ([*command[:-1], "/sdcard/other.mp4"], False)):
                cmdline.write_bytes(b"\0".join(arg.encode() for arg in args) + b"\0")
                result = subprocess.run(["sh", "-c", script], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0 if owned else 1)
                self.assertEqual("owned-recorder-signaled" in result.stdout, owned)
        for pid in (0, 1, -7):
            with self.assertRaisesRegex(ValueError, "Unsafe"):
                drawer.stop_command(pid, command)

    def test_clean_and_early_exit_both_pull_original_mp4(self):
        for early in (False, True):
            with self.subTest(early=early), TemporaryDirectory() as directory:
                folder = Path(directory)
                raw = folder / "gesture.mp4"
                recorder = Mock()
                recorder.stdout = StringIO("345\n")
                recorder.poll.return_value = None
                recorder.wait.return_value = 0
                capture = Mock()
                operations = []

                def run(args, **options):
                    if args[1] == "pull":
                        operations.append("pull")
                        raw.write_bytes(b"untouched original")
                    elif args[-1].startswith("expected="):
                        operations.append("stop")
                    elif args[1:3] == ["shell", "rm"]:
                        operations.append("rm")
                    else:
                        self.fail(repr(args))

                def settle(active, wrapper, png, timeout):
                    self.assertIs(active, recorder)
                    self.assertIs(wrapper, capture)
                    self.assertEqual(timeout, 40)
                    operations.append("settled")
                    png.write_bytes(b"original settled image")

                def tail(*_):
                    operations.append("tail")
                    self.assertTrue((folder / "settled.png").is_file())
                    if early:
                        recorder.poll.return_value = 0
                        raise RuntimeError("Recorder exited early")

                def record():
                    drawer.record_drawer(["adb"], raw, "/sdcard/our-trial.mp4", capture,
                                         lambda: operations.append("input"), settle, None)

                with (patch.object(drawer.subprocess, "Popen", return_value=recorder),
                      patch.object(drawer.subprocess, "run", side_effect=run),
                      patch.object(drawer.select, "select", return_value=([recorder.stdout], [], [])),
                      patch.object(drawer, "wait_tail", side_effect=tail)):
                    if early:
                        with self.assertRaisesRegex(RuntimeError, "exited early"):
                            record()
                    else:
                        record()
                evidence = json.loads((folder / "recorder-process.json").read_text())
                self.assertEqual(raw.read_bytes(), b"untouched original")
                self.assertEqual(evidence["original_mp4_bytes"], len(raw.read_bytes()))
                self.assertEqual(evidence["recorder_status_before_stop"], 0 if early else None)
                self.assertEqual(evidence["recorder_exit_status"], 0)
                self.assertEqual("host_tail_complete_monotonic_ns" in evidence, not early)
                self.assertEqual(operations, ["input", "settled", "tail", "pull"] if early
                                 else ["input", "settled", "tail", "stop", "pull", "rm"])


if __name__ == "__main__":
    unittest.main()
