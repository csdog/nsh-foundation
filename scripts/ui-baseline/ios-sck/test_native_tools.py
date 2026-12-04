"""Exercise private stock tool receipts without executing macOS tools."""

import errno
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import sleep
import unittest
from unittest.mock import patch

from native_tools import run_cli, run_tool, stage_for, verify_timeline


UUID = "FD02B600-5405-4EAA-A0CC-D4380BE71419"
BUNDLE = Path("/private/tmp/project/.nsh/test/ios/ios/NshDev.app")
DEVELOPER = Path("/Applications/Xcode_16.4.app/Contents/Developer")
CHILD = (
    "import pathlib, subprocess, sys, time\n"
    "subprocess.Popen([sys.executable, '-c', sys.argv[1], sys.argv[2], sys.argv[3]])\n"
    "while not pathlib.Path(sys.argv[2]).exists(): time.sleep(.005)\n"
    "if sys.argv[4] == 'wait': time.sleep(30)\n"
)
DESCENDANT = (
    "import pathlib, signal, sys, time;"
    "signal.signal(signal.SIGTERM, lambda *_: pathlib.Path(sys.argv[1] + '.term').touch());"
    "pathlib.Path(sys.argv[1]).touch(); time.sleep(1.6); pathlib.Path(sys.argv[2]).touch()"
)


class NativeToolsTest(unittest.TestCase):
    def test_exact_stock_tool_scope(self):
        temporary = Path(self.enterContext(TemporaryDirectory())).resolve()
        data = temporary / "nsh-test-92-0"
        data.mkdir()
        launch = ["simctl", "launch", "--terminate-running-process", UUID, "com.longbridge.nsh.host",
                  "--dev-server", "ws://127.0.0.1:9135/ws", "--data-dir", str(data)]

        def stage(tool, arguments):
            return stage_for(tool, arguments, UUID, BUNDLE, DEVELOPER, temporary, 92)

        commands = (
            ("open", ["-g", "-b", "com.apple.iphonesimulator"], "simulator-open"),
            ("open", ["-g", str(DEVELOPER / "../Applications/DeviceHub.app")], "simulator-open"),
            ("codesign", ["--force", "--sign", "-", "--timestamp=none", str(BUNDLE)], "host-sign"),
            ("xcrun", ["simctl", "list", "devices", "available", "--json"], "device-list"),
            ("xcrun", ["simctl", "boot", UUID], "device-boot"),
            ("xcrun", ["simctl", "bootstatus", UUID, "-b"], "device-bootstatus"),
            ("xcrun", ["simctl", "install", UUID, str(BUNDLE)], "host-install"),
            ("xcrun", launch, "host-launch"),
            ("xcrun", ["simctl", "terminate", UUID, "com.longbridge.nsh.host"], "host-terminate"),
        )
        for tool, arguments, expected in commands:
            with self.subTest(stage=expected):
                self.assertEqual(stage(tool, arguments), expected)
        for arguments in (["simctl", "install", "booted", str(BUNDLE)],
                          ["simctl", "install", UUID, "/tmp/unrelated.app"],
                          ["simctl", "terminate", UUID, "unrelated.host"],
                          ["simctl", "shutdown", UUID]):
            self.assertIsNone(stage("xcrun", arguments))
        self.assertIsNone(stage("open", ["-g", "/tmp/Developer/../Applications/DeviceHub.app"]))
        for server in ("ws://127.0.0.2:9135/ws", "ws://127.0.0.1:65536/ws", "ws://127.0.0.1:9135/other",
                       "ws://localhost:9135/ws", "ws://127.0.0.1:9135/ws?hidden=1"):
            self.assertIsNone(stage("xcrun", [*launch[:6], server, *launch[7:]]))
        self.assertIsNone(stage("xcrun", [*launch[:-1], "/tmp/nsh-test-92-0"]))
        self.assertIsNone(stage("xcrun", [*launch[:-1], str(temporary / "nsh-test-91-0")]))
        data.rmdir()
        data.symlink_to(temporary, target_is_directory=True)
        self.assertIsNone(stage("xcrun", launch))

    def test_tool_receipts_exclude_args_and_distinguish_actual_exit_and_timeout(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        timeline = folder / "timeline"
        timeline.touch()
        self.assertEqual(run_tool(sys.executable, "xcrun", ["-c", "raise SystemExit(23)", "never archive me"],
                                  "host-install", timeline, 2), 23)
        self.assertEqual(run_tool(sys.executable, "xcrun", ["-c", "import time; time.sleep(2)"],
                                  "host-launch", timeline, .05), 124)
        raw = timeline.read_bytes()
        self.assertNotIn(b"never archive me", raw)
        rows = [json.loads(line) for line in raw.splitlines()]
        self.assertEqual([row["status"] for row in rows], ["started", "finished", "started", "timed-out"])
        self.assertEqual(rows[1]["exit"], 23)
        self.assertNotIn("exit", rows[-1])
        with self.assertRaisesRegex(ValueError, "native tool timeline"):
            verify_timeline(raw)

    def test_supervision_reaps_owned_group_with_exit_or_timeout(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        for mode, timeout, expected in (("finish", 2, (0, "finished")), ("wait", .6, (None, "timed-out"))):
            ready, escaped = folder / (mode + "-ready"), folder / (mode + "-escaped")
            self.assertEqual(run_cli([sys.executable, "-c", CHILD, DESCENDANT, str(ready), str(escaped), mode],
                                     folder, os.environ, timeout), expected)
            self.assertTrue(ready.is_file())
        sleep(1.6)
        self.assertFalse(any(folder.glob("*-escaped")))

    def test_parent_defers_term_during_spawn_and_int_during_escalation(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        ready, escaped = folder / "ready", folder / "escaped"
        real_spawn, real_killpg = subprocess.Popen, os.killpg
        signals = []

        def spawn_and_interrupt(*args, **kwargs):
            process = real_spawn(*args, **kwargs)
            for _ in range(100):
                if ready.is_file():
                    break
                sleep(.01)
            signal.raise_signal(signal.SIGTERM)
            return process

        def send_to_group(pid, sig):
            signals.append((pid, sig))
            real_killpg(pid, sig)

        def interrupt_in_grace(seconds):
            signal.raise_signal(signal.SIGINT)
            sleep(seconds)

        original_handlers = {sig: signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM)}
        with patch("native_tools.subprocess.Popen", side_effect=spawn_and_interrupt), \
             patch("native_tools.os.killpg", side_effect=send_to_group), \
             patch("native_tools.sleep", side_effect=interrupt_in_grace):
            with self.assertRaisesRegex(InterruptedError, "Native stock test interrupted"):
                run_cli([sys.executable, "-c", CHILD, DESCENDANT, str(ready), str(escaped), "wait"],
                        folder, os.environ, 2)
        self.assertTrue(ready.is_file())
        self.assertTrue((folder / "ready.term").is_file())
        self.assertEqual([sig for _, sig in signals], [signal.SIGTERM, signal.SIGKILL])
        self.assertEqual(len({pid for pid, _ in signals}), 1)
        self.assertEqual({sig: signal.getsignal(sig) for sig in original_handlers}, original_handlers)
        sleep(1.6)
        self.assertFalse(escaped.exists())

    def test_group_denial_does_not_mask_primary_timeout(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        receipts = []

        def deny(_pid, _sig):
            self.assertEqual(receipts, [("outcome", None, "timed-out")])
            raise PermissionError(errno.EPERM, "denied")

        with patch("native_tools.os.killpg", side_effect=deny):
            result = run_cli([sys.executable, "-c", "import time; time.sleep(.25)"], folder, os.environ, .05,
                             record_outcome=lambda code, status: receipts.append(("outcome", code, status)),
                             record_cleanup=lambda receipt: receipts.append(("cleanup", receipt)))
        self.assertEqual(result, (None, "timed-out"))
        cleanup = receipts[1][1]
        self.assertEqual(cleanup["status"], "unverified")
        self.assertEqual(cleanup["supervisor_exit"], -signal.SIGTERM)
        self.assertEqual(cleanup["signals"], [
            {"target": "group", "signal": "SIGTERM", "status": "denied", "errno": errno.EPERM},
            {"target": "supervisor", "signal": "SIGTERM", "status": "sent"},
        ])


if __name__ == "__main__":
    unittest.main()
