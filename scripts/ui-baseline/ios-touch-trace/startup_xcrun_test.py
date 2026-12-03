"""Tests for the private simulator startup shim and warm retry gate."""
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import startup_xcrun as startup

UDID = "F7E420E5-2CC4-4149-854F-516391A7BDF6"
FOREIGN = "49E55FB5-54BA-4A10-B5F5-22141B2B048D"
HOST = "com.longbridge.nsh.host"


class SimulatorStartupShim(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.bundle = self.root / "NshDev.app"
        self.trace = self.root / "startup.jsonl"
        folder = self.root / "fixture"
        folder.mkdir()
        self.trial = SimpleNamespace(
            pid=None, recorder=None, geometry=(),
            record_marker=self.root / "permit", finalize_marker=self.root / "done", folder=folder,
        )

    def test_routes_only_exact_simulator_startup_commands(self):
        normal = {
            "list": ["list", "devices", "available", "--json"],
            "boot": ["boot", UDID],
            "bootstatus": ["bootstatus", UDID, "-b"],
            "install": ["install", UDID, str(self.bundle)],
            "launch": ["launch", "--terminate-running-process", UDID, HOST, "--dev-server",
                       "ws://127.0.0.1:123/ns", "--data-dir", "/tmp/private"],
            "appearance": ["ui", UDID, "appearance", "light"],
        }
        for expected, args in normal.items():
            self.assertEqual(startup.operation(["simctl", *args], UDID, self.bundle), expected)
        unrelated = [
            ["swiftc", "-v"], ["simctl", "list", "devices", "booted", "--json"],
            ["simctl", "bootstatus", FOREIGN, "-b"], ["simctl", "install", UDID, "/tmp/Other.app"],
            ["simctl", *[value.replace(HOST, "different.app") for value in normal["launch"]]],
            ["simctl", "ui", UDID, "appearance", "dark"],
            ["simctl", "delete", UDID], ["simctl", "io", UDID, "recordVideo", "/tmp/original.mov"],
        ]
        for args in unrelated:
            self.assertIsNone(startup.operation(args, UDID, self.bundle))

    def test_direct_bootstatus_precedes_install_without_inventory(self):
        boot = ("bootstatus", "finished", 0)
        install = ("install", "finished", 0)
        self.receipts([boot, install])
        startup.verify_direct_bootstatus(self.trace, UDID)
        with self.assertRaisesRegex(ValueError, "one exact bootstatus"):
            startup.verify_direct_bootstatus(self.trace, FOREIGN)
        for events in ([("list", "finished", 0), boot, install], [install, boot],
                       [("bootstatus", "timed-out", 124), install], [boot, boot, install]):
            self.receipts(events)
            with self.subTest(events=events), self.assertRaisesRegex(ValueError, "one exact bootstatus"):
                startup.verify_direct_bootstatus(self.trace, UDID)

    def test_unrelated_xcrun_execs_original_unmodified(self):
        args = ["--sdk", "iphonesimulator", "--find", "swiftc"]
        with (patch.object(sys, "argv", ["xcrun", *args]),
              patch.dict(startup.os.environ, NSH_IOS_STARTUP_UDID=UDID, NSH_IOS_STARTUP_BUNDLE=str(self.bundle),
                         NSH_IOS_STARTUP_RECEIPTS=str(self.trace)),
              patch.object(startup.os, "execv", side_effect=SystemExit) as execute):
            with self.assertRaises(SystemExit):
                startup.main()
        execute.assert_called_once_with("/usr/bin/xcrun", ["/usr/bin/xcrun", *args])
        self.assertFalse(self.trace.exists())

    def test_timeout_kills_only_the_new_child_process_group(self):
        child = Mock(pid=208, poll=Mock(return_value=None))
        child.wait.side_effect = (subprocess.TimeoutExpired(["xcrun"], 1), -signal.SIGKILL)
        command = ["/usr/bin/xcrun", "simctl", "bootstatus", UDID, "-b"]
        with patch.object(startup.subprocess, "Popen", return_value=child) as launch, patch.object(
            startup.os, "killpg"
        ) as kill:
            self.assertEqual(startup.run_owned(command, 1), (124, True))
        launch.assert_called_once_with(command, start_new_session=True)
        kill.assert_called_once_with(208, signal.SIGKILL)
        self.assertEqual(child.wait.call_count, 2)
        self.assertEqual(startup.run_owned([sys.executable, "-c", "raise SystemExit(124)"], 5), (124, False))

    def test_timeout_kills_owned_group_even_if_its_leader_already_exited(self):
        child = Mock(pid=208, poll=Mock(return_value=0))
        child.wait.side_effect = (subprocess.TimeoutExpired(["xcrun"], 1), 0)
        command = ["/usr/bin/xcrun", "simctl", "getenv", UDID, "HOME"]
        with patch.object(startup.subprocess, "Popen", return_value=child), patch.object(startup.os, "killpg") as kill:
            self.assertEqual(startup.run_owned(command, 1), (124, True))
        kill.assert_called_once_with(208, signal.SIGKILL)
        self.assertEqual(child.wait.call_count, 2)

    def receipts(self, attempts, *, udid=UDID, short=False):
        self.trace.unlink(missing_ok=True)
        clock = 20
        for name, outcome, status in attempts:
            limit = startup.LIMITS[name]
            with patch.object(startup.time, "monotonic", return_value=clock):
                startup.record(self.trace, udid, name, "started", timeout_s=limit)
            clock += 1 if short or outcome == "finished" else limit + 1
            with patch.object(startup.time, "monotonic", return_value=clock):
                startup.record(self.trace, udid, name, outcome, exit=status)
            clock += 1

    def test_requires_a_complete_selected_prelaunch_timeout(self):
        list_ok = ("list", "finished", 0)
        ready = ("bootstatus", "finished", 0)
        for attempts in (
            [("list", "timed-out", 124)],
            [list_ok, ("bootstatus", "timed-out", 124)],
            [list_ok, ready, ("install", "timed-out", 124)],
            [list_ok, ("boot", "finished", 0), ready, ("install", "timed-out", 124)],
        ):
            self.receipts(attempts)
            self.assertTrue(startup.retryable(self.trace, UDID, self.trial))
        for attempts in (
            [list_ok, ("install", "timed-out", 124)],
            [list_ok, ready, ("install", "finished", 124)],
            [("list", "finished", 2), ("bootstatus", "timed-out", 124)],
            [list_ok, ready, ("install", "finished", 0)],
            [list_ok, ready, ("install", "finished", 0), ("launch", "timed-out", 124)],
        ):
            self.receipts(attempts)
            self.assertFalse(startup.retryable(self.trace, UDID, self.trial))
        self.receipts([("list", "timed-out", 124)], udid=FOREIGN)
        self.assertFalse(startup.retryable(self.trace, UDID, self.trial))
        self.receipts([("list", "timed-out", 124)], short=True)
        self.assertFalse(startup.retryable(self.trace, UDID, self.trial))
        self.trace.write_bytes(self.trace.read_bytes()[:-5])
        self.assertFalse(startup.retryable(self.trace, UDID, self.trial))

    def test_paired_launch_arms_only_the_exact_second_launch(self):
        self.receipts([("install", "finished", 0)])
        permit = self.root / "cancel-launch-permit"
        args = ["simctl", "launch", "--terminate-running-process", UDID, HOST, "--dev-server",
                "ws://127.0.0.1:123/ns", "--data-dir", "/tmp/owned"]
        observed = []
        env = dict(NSH_IOS_STARTUP_UDID=UDID, NSH_IOS_STARTUP_BUNDLE=str(self.bundle),
                   NSH_IOS_STARTUP_RECEIPTS=str(self.trace), NSH_IOS_CANCEL_ARM=str(permit))

        def run(_command, _timeout):
            observed.append(startup.os.environ.get(startup.FOREGROUND_ENV))
            return 0, False

        with (patch.dict(startup.os.environ, env, clear=True),
              patch.object(sys, "argv", ["xcrun", *args]),
              patch.object(startup, "run_owned", side_effect=run) as call):
            startup.os.environ[startup.FOREGROUND_ENV] = "1"
            self.assertEqual(startup.main(), 0)
            self.assertEqual(observed, [None])
            self.assertEqual(startup.paired_launches(self.trace, UDID), ("lift",))
            with self.assertRaisesRegex(ValueError, "permit"):
                startup.main()
            permit.write_bytes(b"stale")
            with self.assertRaisesRegex(ValueError, "permit"):
                startup.main()
            permit.write_bytes(startup.CANCEL_ARM)
            self.assertEqual(startup.main(), 0)
            self.assertEqual(observed, [None, "1"])
            self.assertEqual(startup.paired_launches(self.trace, UDID), startup.PAIR_TRIALS)
            self.assertFalse(permit.exists())
            with self.assertRaisesRegex(ValueError, "permit"):
                startup.main()
            self.assertEqual(call.call_count, 2)

    def test_paired_launch_rejects_foreign_and_duplicate_install_receipts(self):
        permit = self.root / "cancel-launch-permit"
        self.receipts([("install", "finished", 0)], udid=FOREIGN)
        with self.assertRaisesRegex(ValueError, "owned command"):
            startup.authorize_paired_launch(self.trace, UDID, permit)
        self.receipts([("install", "finished", 0), ("install", "finished", 0)])
        with self.assertRaisesRegex(ValueError, "owned command"):
            startup.authorize_paired_launch(self.trace, UDID, permit)
        self.receipts([("install", "finished", 0)])
        permit.write_bytes(startup.CANCEL_ARM)
        with self.assertRaisesRegex(ValueError, "permit"):
            startup.authorize_paired_launch(self.trace, UDID, permit)

    def test_no_retry_after_a_fixture_file_geometry_permit_or_native_process(self):
        self.receipts([("list", "timed-out", 124)])
        self.assertTrue(startup.retryable(self.trace, UDID, self.trial))
        for key, value in (("pid", 13), ("recorder", True), ("geometry", (1, 2, 3, 4))):
            original = getattr(self.trial, key)
            setattr(self.trial, key, value)
            self.assertFalse(startup.retryable(self.trace, UDID, self.trial), key)
            setattr(self.trial, key, original)
        for path in (self.trial.folder / "before_geometry.png", self.trial.record_marker, self.trial.finalize_marker):
            path.touch()
            self.assertFalse(startup.retryable(self.trace, UDID, self.trial), path.name)
            path.unlink()
