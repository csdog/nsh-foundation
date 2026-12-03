"""Verify read-only admission without an emulator or archived screenshots."""

import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PIL import Image

from android_launcher_prebuild import LAUNCHER_ALERT, PrebuildAdmission, focused_launcher_anr, managed_launch_arguments


def dispatcher(title, *, uid=1000):
    return (
        "Input Dispatcher State:\n"
        "  FocusedDisplayId: 0\n"
        f"  FocusedWindows:\n    displayId=0, name='a3 {title}'\n"
        "  Display: 0\n"
        f"      7: name=a3 {title}, id=117, displayId=0, inputConfig=0x0, ownerPid=559, ownerUid={uid},\n"
    )


class LauncherPrebuildTest(TestCase):
    def test_only_current_system_owned_alert_is_recognized(self):
        current = dispatcher(LAUNCHER_ALERT)
        healthy = dispatcher("com.google.android.apps.nexuslauncher/.NexusLauncherActivity", uid=10179)
        self.assertEqual(focused_launcher_anr(current), (f"a3 {LAUNCHER_ALERT}", "117", "559"))
        self.assertIsNone(focused_launcher_anr(healthy + "Input Dispatcher State at time of last ANR:\n" + current))
        for bad in (dispatcher(LAUNCHER_ALERT, uid=10179), current + current.splitlines(keepends=True)[-1],
                    current.replace("FocusedDisplayId: 0", "FocusedDisplayId: 1"),
                    current.replace("FocusedWindows:\n    displayId=0", "FocusedWindows:\n    displayId=1")):
            with self.subTest(receipt=bad), self.assertRaises(ValueError):
                focused_launcher_anr(bad)

    def test_launcher_flags_bind_one_expected_avd_and_port(self):
        exact = b"qemu-system-x86_64\0-avd\0nsh-baseline\0-port\0" b"5554\0"
        self.assertTrue(managed_launch_arguments(exact))
        for wrong in (exact.replace(b"5554", b"5556"), exact + b"-avd\0nsh-baseline\0", exact + b"-ports=5554,5555\0",
                      exact + b"@other\0", exact[:-1]):
            with self.subTest(cmdline=wrong):
                self.assertFalse(managed_launch_arguments(wrong))

    def test_only_two_matching_confirmations_with_same_owner_block(self):
        alert = (f"a3 {LAUNCHER_ALERT}", "117", "559")
        for first, final, owner_error, want in (
            (alert, alert, None, "blocked"),
            (alert, (alert[0], "118", "559"), None, "unknown"),
            (alert, None, None, "unknown"),
            (alert, alert, ValueError("ownership changed"), "unknown"),
            (None, None, None, "not_observed"),
        ):
            with self.subTest(expected=want), TemporaryDirectory() as folder:
                output = Path(folder)
                original = output / "display.png"
                Image.new("RGB", (1080, 2400)).save(original)
                preflight = PrebuildAdmission(output, "1 2", "boot")
                with (patch.object(preflight, "require_owner", side_effect=[None, owner_error]) as owner,
                      patch.object(preflight, "snapshot", side_effect=[first, final]) as read,
                      patch.object(preflight, "adb", return_value=original) as adb):
                    outcome = preflight.check()
                self.assertEqual(outcome["status"], want)
                self.assertEqual([call.args[0] for call in owner.call_args_list], ["begin", "end"])
                self.assertEqual(read.call_count, 2 if first else 1)
                self.assertEqual(adb.call_count, 1 if first else 0)

    def test_incomplete_adb_keeps_both_raw_streams_and_does_not_block(self):
        with TemporaryDirectory() as folder:
            output = Path(folder)
            preflight = PrebuildAdmission(output, "1 2", "boot")

            def incomplete(command, *, stdout, stderr, timeout):
                stdout.write(b"original partial\x00")
                stderr.write(b"transport unavailable\x00")
                return subprocess.CompletedProcess(command, 255)

            with (patch.object(preflight, "require_owner"),
                  patch("android_launcher_prebuild.subprocess.run", side_effect=incomplete) as calls):
                outcome = preflight.check()
            self.assertEqual(outcome["status"], "unknown")
            calls.assert_called_once()
            self.assertEqual((output / "first-input.log").read_bytes(), b"original partial\x00")
            self.assertEqual((output / "first-input.stderr").read_bytes(), b"transport unavailable\x00")
            self.assertEqual(json.loads((output / "first-input.status.json").read_text())["returncode"], 255)
