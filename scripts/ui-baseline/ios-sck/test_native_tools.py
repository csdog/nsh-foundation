"""Exercise private stock tool receipts without executing macOS tools."""

import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import sleep
import unittest

from native_tools import run_cli, run_tool, stage_for, verify_timeline


UUID = "FD02B600-5405-4EAA-A0CC-D4380BE71419"
BUNDLE = Path("/private/tmp/project/.nsh/test/ios/ios/NshDev.app")


class NativeToolsTest(unittest.TestCase):
    def test_exact_stock_tool_scope(self):
        commands = (
            ("open", ["-g", "-b", "com.apple.iphonesimulator"], "simulator-open"),
            ("codesign", ["--force", "--sign", "-", "--timestamp=none", str(BUNDLE)], "host-sign"),
            ("xcrun", ["simctl", "list", "devices", "available", "--json"], "device-list"),
            ("xcrun", ["simctl", "boot", UUID], "device-boot"),
            ("xcrun", ["simctl", "bootstatus", UUID, "-b"], "device-bootstatus"),
            ("xcrun", ["simctl", "install", UUID, str(BUNDLE)], "host-install"),
            ("xcrun", ["simctl", "launch", "--terminate-running-process", UUID, "com.longbridge.nsh.host",
                       "--dev-server", "localhost", "--data-dir", "/private/tmp/guest"], "host-launch"),
            ("xcrun", ["simctl", "terminate", UUID, "com.longbridge.nsh.host"], "host-terminate"),
        )
        for tool, arguments, stage in commands:
            with self.subTest(stage=stage):
                self.assertEqual(stage_for(tool, arguments, UUID, BUNDLE), stage)
        for arguments in (["simctl", "install", "booted", str(BUNDLE)],
                          ["simctl", "install", UUID, "/tmp/unrelated.app"],
                          ["simctl", "terminate", UUID, "unrelated.host"],
                          ["simctl", "shutdown", UUID]):
            self.assertIsNone(stage_for("xcrun", arguments, UUID, BUNDLE))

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
        descendant = (
            "import pathlib, signal, sys, time;"
            "signal.signal(signal.SIGTERM, signal.SIG_IGN);"
            "pathlib.Path(sys.argv[1]).touch(); time.sleep(1.6); pathlib.Path(sys.argv[2]).touch()"
        )
        # The direct command only needs to keep the opted-in group alive for the timeout branch.
        child = (
            "import pathlib, subprocess, sys, time\n"
            "subprocess.Popen([sys.executable, '-c', sys.argv[1], sys.argv[2], sys.argv[3]])\n"
            "while not pathlib.Path(sys.argv[2]).exists(): time.sleep(.005)\n"
            "if sys.argv[4] == 'wait': time.sleep(30)\n"
        )
        for mode, timeout, expected in (("finish", 2, (0, "finished")), ("wait", .6, (None, "timed-out"))):
            ready, escaped = folder / (mode + "-ready"), folder / (mode + "-escaped")
            self.assertEqual(run_cli([sys.executable, "-c", child, descendant, str(ready), str(escaped), mode],
                                     folder, os.environ, timeout), expected)
            self.assertTrue(ready.is_file())
        sleep(1.6)
        self.assertFalse(any(folder.glob("*-escaped")))


if __name__ == "__main__":
    unittest.main()
