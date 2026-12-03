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
from android_input_system_tab import (AndroidInputSystemTab, KEY, focused_launcher_anr,
                                      managed_launch_arguments, ready_launcher_window)


# Window token/title/IDs and structure from 47056071411, with unrelated rows omitted.
LAUNCHER_ANR = """INPUT MANAGER (dumpsys input)
Input Dispatcher State:
  FocusedDisplayId: 0
  FocusedWindows:
    displayId=0, name='d49fc5b Application Not Responding: com.google.android.apps.nexuslauncher'
  Display: 0
    Windows:
      7: name=d49fc5b Application Not Responding: com.google.android.apps.nexuslauncher, id=121, displayId=0, inputConfig=0x0, alpha=1, ownerPid=565, ownerUid=1000, dispatchingTimeout=5000ms
"""


# Focused application and full-window row from 15672103381, unrelated rows omitted.
READY_LAUNCHER = """INPUT MANAGER (dumpsys input)
Input Dispatcher State:
  FocusedDisplayId: 0
  FocusedApplications:
    displayId=0, name='ActivityRecord{91be7c1 u0 com.google.android.apps.nexuslauncher/.NexusLauncherActivity t7}', dispatchingTimeout=5000ms
  FocusedWindows:
    displayId=0, name='4ad7a4b com.google.android.apps.nexuslauncher/com.google.android.apps.nexuslauncher.NexusLauncherActivity'
  Display: 0
    Windows:
      8: name=4ad7a4b com.google.android.apps.nexuslauncher/com.google.android.apps.nexuslauncher.NexusLauncherActivity, id=100, displayId=0, inputConfig=DUPLICATE_TOUCH_TO_WALLPAPER, alpha=1, frame=[0,0][1080,2400], globalScale=1, applicationInfo.name=ActivityRecord{91be7c1 u0 com.google.android.apps.nexuslauncher/.NexusLauncherActivity t7}, applicationInfo.token=0x7ec6163201b0, touchableRegion=[0,0][1080,2400], ownerPid=1350, ownerUid=10179, dispatchingTimeout=5000ms
"""


class SystemTabTest(unittest.TestCase):
    def test_restarted_guest_requires_the_focused_fullscreen_launcher(self):
        self.assertEqual(ready_launcher_window(READY_LAUNCHER)[2:], ("100", "1350", "10179"))
        for unrelated in (
            LAUNCHER_ANR,
            READY_LAUNCHER.replace("ownerUid=10179", "ownerUid=1000"),
            READY_LAUNCHER.replace("DUPLICATE_TOUCH_TO_WALLPAPER", "NOT_VISIBLE"),
            READY_LAUNCHER.replace("frame=[0,0][1080,2400]", "frame=[0,0][1080,1920]"),
            READY_LAUNCHER.replace("applicationInfo.name=ActivityRecord{91be7c1", "applicationInfo.name=ActivityRecord{deadbeef"),
        ):
            with self.subTest(unrelated=unrelated):
                self.assertIsNone(ready_launcher_window(unrelated))

    def test_prebuild_requires_exact_live_system_owned_launcher_alert(self):
        match = ("d49fc5b Application Not Responding: com.google.android.apps.nexuslauncher", "121", "565")
        self.assertEqual(focused_launcher_anr(LAUNCHER_ANR), match)
        for unrelated in (
            LAUNCHER_ANR.replace("ownerUid=1000", "ownerUid=10209"),
            LAUNCHER_ANR.replace("apps.nexuslauncher", "apps.other"),
            LAUNCHER_ANR.replace("FocusedDisplayId: 0", "FocusedDisplayId: 1"),
            LAUNCHER_ANR + LAUNCHER_ANR.splitlines(keepends=True)[-1],
            INPUT_DUMP + "\nInput Dispatcher State at time of last ANR:\n" + LAUNCHER_ANR,
        ):
            with self.subTest(unrelated=unrelated):
                self.assertIsNone(focused_launcher_anr(unrelated))

    def test_prebuild_confirmed_launcher_alert_stops_without_build_or_tab_when_restart_fails(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            probe = AndroidInputSystemTab(root, root)
            def adb(stem, *args, **kwargs):
                path = root / stem
                path.write_text({"launch-sdk": "35", "launch-uid": "2000", "prebuild-display": "image fixture"}[stem])
                return path

            with (patch.object(probe, "owner", return_value=("1", "2", "boot")),
                  patch.object(probe, "input_dump", side_effect=[LAUNCHER_ANR, LAUNCHER_ANR]),
                  patch.object(probe, "adb", side_effect=adb) as commands,
                  patch("android_input_system_tab.verify_original", return_value="original-png-hash"),
                  patch.object(probe, "restart_before_build", side_effect=ValueError("restart failed")) as restart,
                  patch("android_input_system_tab.subprocess.Popen") as popen):
                with self.assertRaisesRegex(ValueError, "restart failed"):
                    probe.run(["mock-host"], {}, None)
            restart.assert_called_once()
            popen.assert_not_called()
            self.assertEqual([call.args[0] for call in commands.call_args_list],
                             ["launch-sdk", "launch-uid", "prebuild-display"])
            receipt = json.loads((root / "diagnostic.json").read_text())
            self.assertFalse(receipt["tab_attempted"])
            self.assertEqual(receipt["prebuild_launcher_anr"]["status"], "seen")
            self.assertEqual(receipt["prebuild_launcher_anr"]["display_sha256"], "original-png-hash")

    def test_prebuild_does_not_reject_a_single_unconfirmed_launcher_alert(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            probe = AndroidInputSystemTab(root, root)
            outcome = {}
            owner = ("1", "2", "boot")
            with (patch.object(probe, "owner", return_value=owner),
                  patch.object(probe, "input_dump", side_effect=[LAUNCHER_ANR, INPUT_DUMP]),
                  patch.object(probe, "adb", return_value=root / "raw"),
                  patch("android_input_system_tab.verify_original", return_value="original-png-hash")):
                probe.launcher_preflight(owner, outcome)
            self.assertEqual(outcome["prebuild_launcher_anr"]["status"], "changed")

    def test_managed_qemu_argv_binds_unique_avd_and_port(self):
        valid = b"\0".join((b"/sdk/emulator/qemu/linux-x86_64/qemu-system-x86_64",
                            b"-avd", b"nsh-baseline", b"-port", b"5554", b""))
        self.assertTrue(managed_launch_arguments(valid))
        for raw in (valid.replace(b"nsh-baseline", b"other"), valid.replace(b"5554", b"5556"),
                    valid + b"-avd\0nsh-baseline\0", valid + b"-port\0" b"5554\0",
                    valid + b"-ports\0" b"5556,5557\0", valid + b"@other\0", valid.rstrip(b"\0")):
            with self.subTest(raw=raw):
                self.assertFalse(managed_launch_arguments(raw))

    def test_restart_preserves_original_and_accepts_only_one_healthy_new_boot(self):
        old = ("1", "2", "old-boot")
        fresh = ("3", "4", "new-boot")
        for identity, snapshots, error in (
            (fresh, [READY_LAUNCHER, READY_LAUNCHER], None),
            (("3", "4", "old-boot"), [], "fresh emulator"),
            (fresh, [LAUNCHER_ANR], "also has a focused"),
        ):
            with self.subTest(identity=identity, error=error), TemporaryDirectory() as folder:
                root = Path(folder)
                output = root / "output"
                output.mkdir()
                log = root / "nsh-emulator.log"
                log.write_text("original")
                probe = AndroidInputSystemTab(root, output)
                observation = {}
                def boot(args, **kwargs):
                    self.assertEqual((output / "prebuild-original-emulator.log").read_text(), "original")
                    if args[-1] == "--no-input":
                        log.write_text("new")

                with (patch.dict("os.environ", RUNNER_TEMP=folder, ANDROID_AVD_HOME=str(root / "nsh-avd")),
                      patch.object(probe, "require_owner") as owners,
                      patch.object(probe, "owner", return_value=identity),
                      patch.object(probe, "require_shell_guest"),
                      patch.object(probe, "input_dump", side_effect=snapshots),
                      patch("android_input_system_tab.time.sleep"),
                      patch("android_input_system_tab.subprocess.run", side_effect=boot) as commands):
                    if error:
                        with self.assertRaisesRegex(ValueError, error):
                            probe.restart_before_build(old, observation)
                    else:
                        self.assertEqual(probe.restart_before_build(old, observation), fresh)
                        self.assertEqual(observation["status"], "restarted")
                self.assertEqual((output / "prebuild-original-emulator.log").read_text(), "original")
                self.assertEqual(log.read_text(), "new")
                self.assertEqual([call.args[0][2:] for call in commands.call_args_list], [["--stop"], ["--no-input"]])
                self.assertEqual(owners.call_args_list[0].args[:2], (old, "prebuild-before-stop"))

    def test_failed_stop_leaves_pre_stop_log_and_does_not_start_another_guest(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            log = root / "nsh-emulator.log"
            log.write_text("original")
            probe = AndroidInputSystemTab(root, root)
            observation = {}

            def stop(args, **kwargs):
                log.write_text("changed during failed stop")
                raise subprocess.CalledProcessError(1, args)

            with (patch.dict("os.environ", RUNNER_TEMP=folder, ANDROID_AVD_HOME=str(root / "nsh-avd")),
                  patch.object(probe, "require_owner"),
                  patch("android_input_system_tab.subprocess.run", side_effect=stop) as commands):
                with self.assertRaises(subprocess.CalledProcessError):
                    probe.restart_before_build(("1", "2", "old-boot"), observation)
            commands.assert_called_once()
            self.assertEqual(commands.call_args.args[0][-1], "--stop")
            self.assertEqual((root / "prebuild-original-emulator.log").read_text(), "original")
            self.assertIn("original_emulator_log_sha256", observation)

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
                  patch.object(probe, "input_dump", return_value=INPUT_DUMP),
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
