"""Local contract checks for the Drawer capture archive handshake."""

from pathlib import Path
from runpy import run_path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from PIL import Image

import android_cancel as probe


class DrawerArchive(unittest.TestCase):
    def test_buffered_window_retry_requires_exact_first_trial_and_guest_lease(self):
        classifier = run_path(str(probe.PROBE / "redraw" / "retry.py"))
        match = classifier["failed_buffered_window"]
        lease = classifier["PREFIX"] + "YjJwSmjq"
        target = ("/work/source/target/ui-motion/android/drawer-cancel-probe/"
                  "run-ksr76p0j/drawer-cancel/windows-before.log.partial")

        def pull(path=target, status=1):
            command = ["adb", "-s", "emulator-5554", "pull", lease, path]
            return classifier["INPUT_FAILURE"] + f"{subprocess.CalledProcessError(status, command)})"

        with TemporaryDirectory() as directory:
            root = Path(directory) / "run-ksr76p0j"
            first = root / "drawer-cancel"
            first.mkdir(parents=True)
            cleanup = first / "windows-before-guest-cleanup.log"
            command = ["adb", "-s", "emulator-5554", "shell", "-T", "rm", "-f", "--", lease]
            cleanup.write_text(f"{subprocess.CalledProcessError(1, command)}\n")
            self.assertTrue(match(root, first, [pull()]))
            self.assertFalse(match(root, first, [pull(), pull()]))
            self.assertFalse(match(root, first, [pull(status=255)]))
            for path in (target.replace(root.name, "run-other"), target.replace(".partial", ""),
                         target.replace("/work/", "/work/../"), target.replace("target/", "output/")):
                self.assertFalse(match(root, first, [pull(path)]))
            cleanup.write_text(f"{subprocess.CalledProcessError(1, command[:-1] + [lease + 'x'])}\n")
            self.assertFalse(match(root, first, [pull()]))

    def test_oversized_companion_is_only_logged(self):
        for error in (Image.DecompressionBombError, Image.DecompressionBombWarning):
            with self.subTest(error=error), TemporaryDirectory() as directory:
                folder = Path(directory)
                original = folder / "held-display.png"
                original.write_bytes(b"original held screenshot")
                with patch.object(probe, "collect_held_display", side_effect=error("oversized")):
                    probe.collect_plateau_display([], folder, [], "companion.png", (2, 2))
                self.assertEqual(original.read_bytes(), b"original held screenshot")
                self.assertEqual((folder / "plateau-display-error.log").read_text(), "oversized\n")

    def test_failed_companion_leaves_the_original_primary_and_clock(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            image = folder / "fixture.png"
            Image.new("RGB", (2, 2)).save(image)
            receipt = [f"INSTRUMENTATION_RESULT: {key}={value}" for key, value in {
                "heldFile": "primary.png", "heldCaptureStartBootNs": 100, "heldCaptureEndBootNs": 200,
                "plateauCaptureError": "Display screenshot unavailable",
            }.items()]

            def adb(_adb, *args, timeout):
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

    def run_capture(self, trace_error=None, recorder_error=False, pts_timeout=False, near_limit=False,
                    companion_timeout=False):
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

            def inject(adb, folder, runner, status, traces, failures, component, *, standalone=False):
                self.assertFalse(standalone)
                self.assertFalse(marker(folder.name).exists())
                for name in ("windows-before.log", "windows-after.log", "held-display.png"):
                    (folder / name).write_bytes(b"original input evidence")
                traces[folder.name] = (folder, 0)
                status.write_text("injected")
                if companion_timeout and folder.name == "drawer-cancel":
                    return (["INSTRUMENTATION_RESULT: plateauFile=companion.png",
                             "INSTRUMENTATION_RESULT: plateauCaptureStartBootNs=100",
                             "INSTRUMENTATION_RESULT: plateauCaptureEndBootNs=200"], "companion.png", (2, 2))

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
                    if trial.endswith("/companion.png"):
                        trial = "drawer-cancel"
                        self.assertEqual(marker(trial).read_text(), "archived")
                        self.assertEqual((marker(trial).parent / f"ui-motion-inject-{trial}-light-motion.txt").read_text(),
                                         "injected")
                        self.assertEqual(timeout, 1)
                        now += timeout  # Exhausts the original 26s budget after acknowledgement.
                        events.append(("companion", trial))
                        raise subprocess.TimeoutExpired(args, timeout)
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
            if companion_timeout:
                self.assertIn("timed out", (first / "plateau-display-error.log").read_text())
                self.assertFalse((first / "plateau-display.png").exists())
            self.assertFalse(any(marker(trial).exists() for trial in probe.TRIALS["drawer"]))
            pull_log = first / "trace-pull.log"
            return result, events, pull_log.read_bytes() if pull_log.exists() else b"", (evidence / "report.md").read_text()

    def test_next_native_trial_requires_archived_predecessor(self):
        result, events, trace_log, _ = self.run_capture(near_limit=True)
        self.assertEqual(result, 0)
        self.assertEqual(events, [(step, trial) for trial in probe.TRIALS["drawer"]
                                  for step in ("record", "archive")])
        self.assertEqual(trace_log, b"pulled")

    def test_companion_timeout_occurs_after_core_ack_and_does_not_stop_next_trial(self):
        result, events, trace_log, report = self.run_capture(near_limit=True, companion_timeout=True)
        self.assertEqual(result, 0)
        expected = [(step, trial) for trial in probe.TRIALS["drawer"] for step in ("record", "archive")]
        expected.insert(2, ("companion", "drawer-cancel"))
        self.assertEqual(events, expected)
        self.assertEqual(trace_log, b"pulled")
        self.assertNotIn("evidence archive unavailable", report)

    def test_moving_injection_publishes_only_after_primary_and_window_snapshot(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            for primary_error in (False, True):
                with self.subTest(primary_error=primary_error):
                    folder = root / ("failed" if primary_error else "ok") / "drawer-cancel"
                    folder.mkdir(parents=True)
                    status = folder / "status.txt"
                    for name in ("ready.png", "display.png"):
                        Image.new("RGB", (400, 600)).save(folder / name)
                    (folder / "region_50_50_0_0_100_100.png").touch()
                    (folder / "before.png").touch()

                    def run(command, **options):
                        if "instrument" in command:
                            options["stdout"].write(b"INSTRUMENTATION_RESULT: result=cancel\nINSTRUMENTATION_CODE: -1\n")

                    def primary(*args):
                        self.assertFalse(status.exists())
                        self.assertTrue((folder / "windows-after.log").is_file())
                        if primary_error:
                            raise RuntimeError("cannot read primary")

                    failures = []
                    with (patch.object(probe, "adb_output", return_value="Physical density: 160\n"),
                          patch.object(probe, "drawer_touch_evidence", return_value={"display_center_pixels": (50, 50)}),
                          patch.object(probe.subprocess, "run", side_effect=run),
                          patch.object(probe, "collect_held_display", side_effect=primary) as collect):
                        optional = probe.inject([], folder, Mock(), status, {}, failures, "drawer")
                    self.assertEqual(collect.call_count, 1)
                    self.assertEqual(bool(optional), not primary_error)
                    self.assertEqual(bool(failures), primary_error)
                    self.assertEqual(status.read_text(), "unavailable" if primary_error else "injected")

    def test_standalone_rejects_uncalibrated_extent_or_originals_before_injection(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory) / "drawer-cancel"
            folder.mkdir()
            status = folder / "status.txt"
            ready = folder / "ready.png"
            before = folder / "before.png"
            region = folder / "region_206_452_8_437_395_420.png"
            Image.new("RGB", (1080, 2400)).save(ready)
            region.write_bytes(ready.read_bytes())
            for pixels, density, originals_match, error in (
                ((1080, 2300), 420, True, "Uncalibrated standalone Drawer display or scale"),
                ((1080, 2400), 400, True, "Uncalibrated standalone Drawer display or scale"),
                ((1080, 2400), 420, False, "layout, ready and before images must match"),
                ((1080, 2400), 420, True, "different dimensions"),
            ):
                with self.subTest(pixels=pixels, density=density, originals_match=originals_match):
                    if error == "different dimensions":
                        Image.new("RGB", (1080, 2300)).save(ready)
                        region.write_bytes(ready.read_bytes())
                    Image.new("RGB", pixels).save(folder / "display.png")
                    before.write_bytes(ready.read_bytes() if originals_match else b"different PNG")
                    failures = []
                    with (patch.object(probe, "adb_output", return_value=f"Physical density: {density}\n"),
                          patch.object(probe.subprocess, "run") as command):
                        probe.inject([], folder, Mock(), status, {}, failures, "drawer", standalone=True)
                    command.assert_not_called()
                    self.assertIn(error, failures[0])
                    self.assertEqual(status.read_text(), "unavailable")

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
