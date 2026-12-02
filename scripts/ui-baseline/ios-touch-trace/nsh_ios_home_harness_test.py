"""Linux contract checks for the paired iOS launcher. No UI test is executed."""
import json
import os
from pathlib import Path
import signal
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from PIL import Image, ImageDraw

import nsh_ios_home_harness as harness

UDID = "C3049F9E-A545-446F-B749-7DAE34F61FDB"
TOKEN = "f" * 32


class HarnessContract(unittest.TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)
        self.project = self.root / "checkout"
        self.project.mkdir()
        self.dot = self.project / ".nsh"
        self.dot.mkdir()
        self.output = self.root / "artifacts"
        self.output.mkdir()
        self.info = {"run_id": TOKEN, "port": 50222, "run_dir": self.output / "coordinator",
                     "marker_name": f"ios-carousel-resume-{TOKEN}.txt"}
        self.target = harness.Harness(self.project, self.output, UDID, self.root / "pilot.xctestrun")

    def test_only_one_native_build_and_an_armed_interruption(self):
        calls = []
        def child(args, log, **options):
            proc = Mock()
            proc.poll.return_value = None
            calls.append((args, log, options))
            return proc

        order = []
        def ready(trial, timeout):
            order.append(("ready", trial.mode))
            trial.geometry, trial.crop = (1, 2, 3, 4, 40, 12), (1, 2, 3, 4)
            trial.pid = 11 if trial.mode == "lift" else 12
            trial.recorder = Mock(poll=Mock(return_value=None))

        def archive(trial):
            order.append(("archive", trial.mode))
            return {"pid": trial.pid}

        with patch.object(harness, "capture_command", side_effect=child), patch.object(
            self.target, "ready_recorder", side_effect=ready
        ), patch.object(self.target, "archive", side_effect=archive), patch.dict(
            os.environ, TEST_RUNNER_NSH_HOME_PILOT_REACHABILITY="1"
        ):
            self.target.announce(self.info)

        expected = [("ready", "lift"), ("archive", "lift"), ("ready", "interruption")]
        self.assertEqual(order, expected)
        self.assertEqual(len(calls), 2)
        native, xcode = calls
        self.assertEqual(native[0][:3], ["bash", "scripts/docs-web.sh", "test"])
        self.assertTrue(native[0][3].endswith(".test.ts"))
        self.assertEqual(native[0][native[0].index("--device")+1], UDID)
        self.assertEqual(xcode[0][:3], ["xcrun", "xcodebuild", "test-without-building"])
        self.assertIn(f"platform=iOS Simulator,id={UDID}", xcode[0])
        self.assertIn("testHomeInterruption", " ".join(xcode[0]))
        self.assertEqual(xcode[2]["env"]["TEST_RUNNER_NSH_HOME_PILOT_RUN_ID"], TOKEN)
        self.assertNotIn("TEST_RUNNER_NSH_HOME_PILOT_REACHABILITY", xcode[2]["env"])
        self.assertTrue(self.target.trials["lift"].record_marker.exists())
        marker = self.target.trials["interruption"].record_marker
        with patch.object(harness.os, "kill") as probe:
            self.target.observe("start")
            self.assertFalse(marker.exists())
            self.target.observe("armed")
            self.assertEqual(marker.read_bytes(), b"recording")
            self.assertEqual(probe.call_args.args, (12, 0))

    def test_reject_duplicate_screenshot_and_non_native_scale(self):
        fields = (34, 14, 38, 18, 30, 20, 10, 5, 40, 30, 60)
        name = "before_" + "_".join(str(v*1000) for v in fields) + ".png"
        photo = self.output / name
        Image.new("RGB", (120, 160), "#ffffff").save(photo)
        geometry, crop = harness.observation(self.output)
        self.assertEqual(geometry, fields)
        self.assertEqual(crop, (20, 10, 100, 70))
        self.assertEqual(photo.read_bytes(), (self.output / "before.png").read_bytes())
        Image.new("RGB", (119, 160), "#ffffff").save(photo)
        with self.assertRaisesRegex(ValueError, "portrait PNG"):
            harness.observation(self.output)
        (self.output / "before_extra.png").touch()
        with self.assertRaisesRegex(ValueError, "exactly one"):
            harness.observation(self.output)

    def test_junit_and_original_pts_are_fail_closed(self):
        junit = self.output / "native.junit.xml"
        counts = 'tests="2" failures="0" errors="0" skipped="0"'
        cases = "".join(f'<testcase name="ios-carousel-touch-{mode}"/>' for mode in harness.MODES)
        value = f'<testsuites {counts}><testsuite {counts}>{cases}</testsuite></testsuites>'
        junit.write_text(value)
        harness.check_junit(junit)
        junit.write_text(value.replace(counts, counts.replace('tests="2"', 'tests="1"'), 1))
        with self.assertRaisesRegex(ValueError, "both cases"):
            harness.check_junit(junit)
        frames = [{"pts_time": str(i), "best_effort_timestamp_time": str(i)} for i in range(4)]
        raw = json.dumps({"frames": frames}).encode()
        with patch.object(harness.subprocess, "check_output", return_value=raw):
            self.assertEqual(harness.original_timestamps(self.output / "movie.mov", self.output / "pts.json"), 4)
        frames[2]["best_effort_timestamp_time"] = "1.9"
        with patch.object(harness.subprocess, "check_output", return_value=json.dumps({"frames": frames}).encode()):
            with self.assertRaisesRegex(ValueError, "original, ordered"):
                harness.original_timestamps(self.output / "movie.mov", self.output / "wrong-pts.json")

    def test_cleanup_signal_only_owned_child_sessions(self):
        owned = Mock(pid=101, poll=Mock(return_value=None))
        completed = Mock(pid=102, poll=Mock(return_value=0))
        self.target.nsh, self.target.sidecar = owned, completed
        with patch.object(harness.os, "killpg") as kill:
            self.assertEqual(self.target.cleanup(), [])
            kill.assert_called_once_with(101, signal.SIGTERM)
            owned.wait.assert_called_once_with(timeout=3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
