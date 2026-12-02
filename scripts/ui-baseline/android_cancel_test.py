"""Local contract checks for the Drawer capture archive handshake."""

from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from PIL import Image

import android_cancel as probe


class DrawerArchive(unittest.TestCase):
    def test_failed_companion_leaves_the_original_primary_and_clock(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            image = folder / "fixture.png"
            Image.new("RGB", (2, 2)).save(image)
            receipt = [f"INSTRUMENTATION_RESULT: {key}={value}" for key, value in {
                "heldFile": "primary.png", "heldCaptureStartBootNs": 100, "heldCaptureEndBootNs": 200,
                "plateauCaptureError": "Display screenshot unavailable",
            }.items()]

            def adb(_adb, *args):
                if args[0] == "pull":
                    self.assertTrue(args[1].endswith("/primary.png"))
                    Path(args[2]).write_bytes(image.read_bytes())

            with patch.object(probe, "adb_output", side_effect=adb) as calls:
                probe.collect_held_display([], folder, receipt, "primary.png", (2, 2))
                with self.assertRaisesRegex(RuntimeError, "Display screenshot unavailable"):
                    probe.collect_held_display([], folder, receipt, "companion.png", (2, 2), capture="plateau")
                self.assertEqual(calls.call_count, 2)
                self.assertEqual((folder / "held-display.png").read_bytes(), image.read_bytes())
                self.assertTrue((folder / "held-display.json").is_file())
                self.assertFalse((folder / "plateau-display.png").exists())

    def run_capture(self, trace_error=None, recorder_error=False, pts_timeout=False, near_limit=False):
        with TemporaryDirectory() as directory:
            checkout = Path(directory)
            events = []
            now = 100

            def marker(trial):
                return checkout / ".nsh" / f"ui-motion-archive-{trial}-light-motion.txt"

            def record(platform, device, folder, runner, *, on_started, recover_obscured, adb_log, drawer_archive):
                nonlocal now
                self.assertIsInstance(drawer_archive, probe.DrawerArchiveDeadline)
                drawer_archive.start()
                if events:
                    predecessor = events[-1][1]
                    self.assertEqual(marker(predecessor).read_text(), "archived")
                events.append(("record", folder.name))
                on_started()
                raw = folder / "gesture.mp4"
                raw.write_bytes(b"original movie")
                if pts_timeout:
                    now += 25
                elif near_limit:
                    now += 21
                if recorder_error:
                    raise RuntimeError("recorder exited before the settled tail finished")
                return raw, 0

            def inject(adb, folder, runner, status, traces, failures, component):
                self.assertFalse(marker(folder.name).exists())
                for name in ("windows-before.log", "windows-after.log", "held-display.png"):
                    (folder / name).write_bytes(b"original input evidence")
                traces[folder.name] = (folder, 0)
                status.write_text("injected")

            def adb(adb, *args, timeout=5):
                nonlocal now
                if args == ("shell", "getprop", "ro.build.type"):
                    return "userdebug"
                if args == ("shell", "id", "-u"):
                    return "0"
                if args[:1] == ("install",) or args[:2] == ("shell", "rm"):
                    if near_limit and args[:2] == ("shell", "rm"):
                        self.assertEqual(timeout, 2)
                        now += 1
                    return "OK"
                if args[:1] == ("pull",):
                    _, trial, output = args
                    self.assertFalse(marker(trial).exists())
                    if trace_error is not None:
                        raise subprocess.CalledProcessError(1, args, output=trace_error)
                    if near_limit:
                        self.assertEqual(timeout, 3)
                        now += 1
                    Path(output).write_bytes(b"original trace")
                    events.append(("archive", trial))
                    return "pulled"
                raise AssertionError(args)

            runner = Mock()
            runner.poll.return_value = 0

            def wait(*, timeout):
                failed = bool(trace_error or recorder_error or pts_timeout)
                final = "drawer-cancel" if failed else "drawer-cancel-no-move"
                self.assertEqual(marker(final).read_text(), "unavailable" if failed else "archived")
                return int(failed)

            def run(args, **kwargs):
                nonlocal now
                if args[0] == "ffprobe":
                    if pts_timeout:
                        self.assertEqual(kwargs["timeout"], 1)
                        kwargs["stdout"].write(b'{"frames": [')
                        now += kwargs["timeout"]
                        raise subprocess.TimeoutExpired(args, kwargs["timeout"])
                    if near_limit:
                        self.assertEqual(kwargs["timeout"], 5)
                        now += 2
                    kwargs["stdout"].write(b'{"frames": []}')

            runner.wait.side_effect = wait
            output = checkout / "output"
            new_archive = probe.DrawerArchiveDeadline
            initialize = new_archive.__init__
            with (patch.object(probe, "ROOT", checkout), patch.object(probe, "inject", side_effect=inject),
                  patch.object(new_archive, "__init__", lambda self: initialize(self, clock=lambda: now)),
                  patch.object(probe, "wait_for_file"), patch.object(probe, "adb_output", side_effect=adb),
                  patch.object(probe.subprocess, "run", side_effect=run),
                  patch.object(probe.subprocess, "Popen", return_value=runner)):
                result = probe.capture_probe("emulator-5554", output, record, "test-source", "drawer")

            evidence, = output.iterdir()
            first = evidence / "drawer-cancel"
            self.assertEqual((first / "gesture.mp4").read_bytes(), b"original movie")
            if pts_timeout:
                self.assertFalse((first / "video-pts.json").exists())
                self.assertEqual((first / "video-pts.json.partial").read_bytes(), b'{"frames": [')
                self.assertFalse((first / "input.pftrace").exists())
            else:
                self.assertEqual((first / "video-pts.json").read_bytes(), b'{"frames": []}')
            self.assertTrue((first / "windows-after.log").is_file())
            self.assertTrue((first / "held-display.png").is_file())
            self.assertFalse(any(marker(trial).exists() for trial in probe.TRIALS["drawer"]))
            pull_log = first / "trace-pull.log"
            return result, events, pull_log.read_bytes() if pull_log.exists() else b"", (evidence / "report.md").read_text()

    def test_next_native_trial_requires_archived_predecessor(self):
        result, events, trace_log, _ = self.run_capture(near_limit=True)
        self.assertEqual(result, 0)
        self.assertEqual(events, [(step, trial) for trial in probe.TRIALS["drawer"]
                                  for step in ("record", "archive")])
        self.assertEqual(trace_log, b"pulled")

    def test_trace_failures_preserve_originals_and_block_further_input(self):
        for reason in (b"adb: device offline\n", b"adb: remote object does not exist\n"):
            with self.subTest(reason=reason):
                result, events, trace_log, report = self.run_capture(trace_error=reason)
                self.assertEqual(result, 1)
                self.assertEqual(events, [("record", "drawer-cancel")])
                self.assertEqual(trace_log, reason)
                self.assertIn("evidence archive unavailable", report)

    def test_recorder_failure_archives_original_pts_and_trace_but_stops_further_input(self):
        result, events, trace_log, report = self.run_capture(recorder_error=True)
        self.assertEqual(result, 1)
        self.assertEqual(events, [("record", "drawer-cancel"), ("archive", "drawer-cancel")])
        self.assertEqual(trace_log, b"pulled")
        self.assertIn("recorder exited before the settled tail finished", report)
        self.assertIn("evidence archive unavailable", report)

    def test_truncated_pts_deadline_preserves_raw_and_skips_further_io(self):
        result, events, trace_log, report = self.run_capture(pts_timeout=True)
        self.assertEqual(result, 1)
        self.assertEqual(events, [("record", "drawer-cancel")])
        self.assertEqual(trace_log, b"")
        self.assertIn("deadline reached before Perfetto trace pull", report)
        self.assertIn("evidence archive unavailable", report)


if __name__ == "__main__":
    unittest.main()
