"""Exercise the one-key controller offline with source-shaped focus samples."""

from dataclasses import replace
from pathlib import Path
import json
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from android_input_focus import focused_editor
from android_input_focus_test import INPUT_DUMP, activity_dump
from android_input_system_tab import AndroidInputSystemTab, KEY, managed_launch_arguments


class SystemTabTest(unittest.TestCase):
    def test_managed_qemu_argv_binds_unique_avd_and_port(self):
        valid = b"\0".join((b"/sdk/emulator/qemu/linux-x86_64/qemu-system-x86_64",
                            b"-avd", b"nsh-baseline", b"-port", b"5554", b""))
        self.assertTrue(managed_launch_arguments(valid))
        for raw in (valid.replace(b"nsh-baseline", b"other"), valid.replace(b"5554", b"5556"),
                    valid + b"-avd\0nsh-baseline\0", valid + b"-port\0" b"5554\0",
                    valid + b"-ports\0" b"5556,5557\0", valid + b"@other\0", valid.rstrip(b"\0")):
            with self.subTest(raw=raw):
                self.assertFalse(managed_launch_arguments(raw))

    def diagnostic(self, *, before_focused=False, after_focused=True, foreign_editor=False,
                   key_fails=False, status=0, missing_png=False):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / ".nsh").mkdir()
            probe = AndroidInputSystemTab(root, root)
            before = focused_editor(INPUT_DUMP, activity_dump(focused=before_focused))
            after = replace(before, focused=after_focused, in_touch_mode=False)
            if foreign_editor:
                after = replace(after, identity=replace(after.identity, editor="223abcd"))
            runner = Mock()
            running = True
            runner.poll.side_effect = lambda: None if running else status
            presses = []

            def wait(timeout):
                nonlocal running
                running = False
                return status

            runner.wait.side_effect = wait

            def adb(stem, *args, deadline):
                if stem == "tab":
                    presses.append(args)
                    if key_fails:
                        raise subprocess.TimeoutExpired(args, 6)
                else:
                    path = root / stem
                    path.write_text({"launch-sdk": "35", "launch-uid": "2000"}[stem])
                    return path

            def png(path):
                if missing_png and path.name == "input.png":
                    raise FileNotFoundError(path)
                return path.name

            with (patch.object(probe, "adb", side_effect=adb),
                  patch.object(probe, "owner", return_value=("1", "2", "owned-boot")),
                  patch.object(probe, "wait_ready", return_value="neutral"),
                  patch.object(probe, "sample", side_effect=[(before, "before"), (after, "after")]),
                  patch("android_input_system_tab.subprocess.Popen", return_value=runner),
                  patch("android_input_system_tab.verify_original", side_effect=png),
                  patch.object(probe, "acknowledge") as acknowledge):
                if before_focused or not after_focused or foreign_editor or status or key_fails or missing_png:
                    with self.assertRaises((ValueError, subprocess.TimeoutExpired, FileNotFoundError)):
                        probe.run(["mock-host"], {}, None)
                else:
                    probe.run(["mock-host"], {}, None)
            result = json.loads((root / "diagnostic.json").read_text())
            return result, presses, [call.args[0] for call in acknowledge.call_args_list]

    def test_one_system_tab_and_independent_test_success(self):
        result, presses, acknowledgements = self.diagnostic()
        self.assertEqual(presses, [KEY])
        self.assertEqual(acknowledgements, ["sampled"])
        self.assertTrue(result["native_and_selector_focus_observed"])
        self.assertEqual(result["tab_shell_exit"], 0)
        self.assertEqual(result["visual_baseline"], "unverified")
        self.assertFalse(result["baseline_eligible"])

    def test_focused_initial_state_blocks_input(self):
        result, presses, _ = self.diagnostic(before_focused=True)
        self.assertEqual(presses, [])
        self.assertFalse(result["tab_attempted"])

    def test_failure_does_not_retry_the_system_key(self):
        result, presses, _ = self.diagnostic(key_fails=True)
        self.assertEqual(presses, [KEY])
        self.assertFalse(result["native_and_selector_focus_observed"])
        self.assertNotIn("tab_shell_exit", result)

    def test_foreign_editor_receipt_cannot_finish_the_phase(self):
        result, presses, acknowledgements = self.diagnostic(foreign_editor=True)
        self.assertEqual(presses, [KEY])
        self.assertEqual(acknowledgements, ["unverified"])
        self.assertFalse(result["native_and_selector_focus_observed"])

    def test_phase_receipt_cannot_qualify_failed_focus_test_or_png(self):
        for scenario in ({"after_focused": False}, {"status": 1}, {"missing_png": True}):
            with self.subTest(scenario=scenario):
                result, presses, acknowledgements = self.diagnostic(**scenario)
                self.assertEqual(presses, [KEY])
                self.assertIn("sampled", acknowledgements)
                self.assertFalse(result["native_and_selector_focus_observed"])


if __name__ == "__main__":
    unittest.main()
