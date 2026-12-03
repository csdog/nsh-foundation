"""Check the standalone native Sheet capture routing without a device."""

from contextlib import redirect_stderr
import ctypes
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, patch

import native_motion
import wgc_sheet_close


class StopBeforeCapture(Exception):
    pass


class StandaloneSheetMotion(unittest.TestCase):
    def test_only_explicit_sheet_cases_use_the_isolated_worker_and_output(self):
        with TemporaryDirectory() as folder:
            for selected in ([], ["--case", "carousel"], ["--case", "sheet,carousel"]):
                argv = ["native_motion.py", "--platform", "ios", "--device", "phone",
                        "--standalone-sheet", "--output", folder, *selected]
                with self.subTest(selected=selected), patch.object(sys, "argv", argv), redirect_stderr(io.StringIO()):
                    with self.assertRaisesRegex(SystemExit, "2"):
                        native_motion.main()
            self.assertFalse(list(Path(folder).iterdir()))
            for isolated in (False, True):
                argv = ["native_motion.py", "--platform", "ios", "--device", "phone",
                        "--case", "sheet-close,sheet", "--output", folder]
                if isolated:
                    argv.append("--standalone-sheet")
                with patch.object(sys, "argv", argv), patch.object(
                    native_motion.subprocess, "Popen", side_effect=StopBeforeCapture
                ) as launch, self.assertRaises(StopBeforeCapture):
                    native_motion.main()
                command = launch.call_args.args[0]
                output = Path(folder) / ("standalone-sheet/ios" if isolated else "ios")
                self.assertEqual(command[2], "--capture-sheet-standalone" if isolated else "--capture")
                self.assertEqual(json.loads(command[3]), ["ios", "phone", str(output), ["sheet", "sheet-close"]])

    def test_selected_fixture_and_native_checkpoint_contract_are_written_together(self):
        source = "a" * 40
        with TemporaryDirectory() as folder, patch.object(native_motion, "revision", return_value=source):
            for platform in ("android", "ios"):
                plans = []
                for attempt in ("first", "repeat"):
                    output = Path(folder) / attempt / "standalone-sheet" / platform
                    output.mkdir(parents=True)
                    with patch.object(native_motion, "capture_native") as capture:
                        native_motion.capture_worker(
                            "--capture-sheet-standalone", platform, "phone", output, ["sheet", "sheet-close"],
                        )
                    actual_platform, cases, device = capture.call_args.args
                    self.assertEqual((actual_platform, device), (platform, "phone"))
                    self.assertEqual(capture.call_args.kwargs, {"motion": True, "junit": output / "native-test.xml"})
                    self.assertEqual([(case.name, profile, theme, frame) for case, profile, theme, frame in cases],
                                     [(name, "phone", "light", output / name / "settled.png")
                                      for name in ("sheet", "sheet-close")])
                    self.assertEqual([case.state for case, *_ in cases],
                                     ["sheet-standalone-mobile-motion", "sheet-standalone-close-mobile-motion"])
                    plans.append(json.loads((output / "capture-plan.json").read_text(encoding="utf-8")))
                    self.assertEqual(plans[-1], {
                        "source": source, "fixture": "sheet-motion", "platform": platform, "device": "phone",
                        "theme": "light",
                        "cases": {"sheet": "sheet-standalone-mobile-motion",
                                  "sheet-close": "sheet-standalone-close-mobile-motion"},
                    })
                self.assertEqual(plans[0], plans[1])

    def test_isolated_worker_rejects_unrelated_cases_and_legacy_output(self):
        with TemporaryDirectory() as folder, patch.object(native_motion, "capture_native") as capture:
            output = Path(folder) / "standalone-sheet" / "ios"
            for platform, root, cases in (
                ("ios", output, []), ("ios", output, ["carousel"]),
                ("ios", output, ["sheet", "sheet"]), ("windows", output, ["sheet"]),
                ("ios", Path(folder) / "ios", ["sheet"]),
            ):
                with self.subTest(platform=platform, root=root, cases=cases):
                    with self.assertRaisesRegex(SystemExit, "isolated Android or iOS Sheet motion capture plan"):
                        native_motion.capture_worker("--capture-sheet-standalone", platform, "phone", root, cases)
            capture.assert_not_called()

    def test_legacy_worker_keeps_its_fixture_and_ios_receipt_behavior(self):
        with TemporaryDirectory() as folder, patch.object(native_motion, "capture_native") as capture:
            output = Path(folder) / "ios"
            native_motion.capture_worker("--capture", "ios", "phone", output, ["sheet", "sheet-close"])
            self.assertEqual([case.state for case, *_ in capture.call_args.args[1]],
                             ["sheet-mobile-motion", "sheet-close-mobile-motion"])
            self.assertIsNone(capture.call_args.kwargs["junit"])
            self.assertFalse(output.exists())

    def test_windows_adapter_keeps_owned_client_and_repeat_protocol(self):
        source = "a" * 40
        with TemporaryDirectory() as folder:
            for isolated in (False, True):
                output = Path(folder) / str(isolated)
                display = MagicMock()
                display.__enter__.return_value = {"dpi": 96, "monitor": [0, 0, 1440, 900],
                                                  "mode": [1440, 900, 32, 64]}
                with (
                    patch.object(wgc_sheet_close, "held_desktop", return_value=display),
                    patch.object(wgc_sheet_close, "clear_acknowledgements"),
                    patch.object(wgc_sheet_close, "pack_streams"),
                    patch.object(wgc_sheet_close.subprocess, "run"),
                    patch.object(wgc_sheet_close, "capture_trial", side_effect=StopBeforeCapture) as trial,
                    patch.object(wgc_sheet_close, "capture_native") as capture,
                    patch.object(wgc_sheet_close, "run_owned_native") as owned,
                    patch.object(wgc_sheet_close, "revision", return_value=source),
                    self.assertRaises(StopBeforeCapture),
                ):
                    wgc_sheet_close.capture_closing_checkpoint(
                        "probe", output, "test window", 25, repeat=True, standalone_sheet=isolated,
                    )
                result = output / "standalone-sheet" if isolated else output
                captures = capture.call_args.args[1]
                prefix = "sheet-standalone" if isolated else "sheet"
                expected = {"sheet-close-first": f"{prefix}-desktop-wgc-probe-800",
                            "sheet-close-repeat": f"{prefix}-desktop-wgc-probe-800-repeat"}
                self.assertEqual({case.name: case.state for case, *_ in captures}, expected)
                self.assertEqual([frame for *_, frame in captures],
                                 [result / attempt / "sheet-close/settled.png" for attempt in ("first", "repeat")])
                self.assertEqual(capture.call_args.kwargs["window_size"], {"width": 1028, "height": 749})
                self.assertTrue(capture.call_args.kwargs["motion"])
                self.assertEqual(trial.call_args.args[4], 800)
                self.assertEqual(trial.call_args.kwargs["standalone"], isolated)
                capture.call_args.kwargs["command_runner"](["nsh", "test", "--target", "windows"])
                self.assertEqual(owned.call_args.args[0], ["nsh", "test", "--target", "windows"]
                                 + (["--foreground"] if isolated else []))
                plan = result / "capture-plan.json"
                if isolated:
                    self.assertEqual(json.loads(plan.read_text(encoding="utf-8")), {
                        "source": source, "fixture": "sheet-motion", "platform": "windows", "theme": "light",
                        "client_size": [1028, 749], "cases": expected,
                    })
                else:
                    self.assertFalse(plan.exists())

    def test_standalone_wgc_handoff_binds_all_three_samples_to_the_selected_job_window(self):
        for outcome in ("matching", "changed", "reused"):
            with self.subTest(outcome=outcome), TemporaryDirectory() as folder:
                root = Path(folder)
                for phase in wgc_sheet_close.PHASES:
                    (root / f"{phase}.png").write_bytes(f"test-only {phase}".encode())
                    (root / f"{phase}-frame.json").write_text("{}")
                acknowledgements = {phase: root / f"{phase}-ack" for phase in wgc_sheet_close.PHASES}
                owned = MagicMock()
                owned.owns_window.return_value = True
                runner = MagicMock()
                runner.wait.return_value = 0
                open_window = (41, 204) if outcome == "changed" else (41, 203)
                snapshots = [((41, 203), 1, 0), (open_window, 2, 0), ((41, 203), 3, 0)]
                selected = {"pid": 41, "hwnd": 203, "title": "actual fixture caption"}
                with (
                    patch.object(wgc_sheet_close, "acknowledgements_for", return_value=acknowledgements),
                    patch.object(wgc_sheet_close, "owned_foreground_sheet", return_value=selected),
                    patch.object(wgc_sheet_close, "request_stream_frame"),
                    patch.object(wgc_sheet_close, "check_frame", side_effect=snapshots),
                    patch.object(wgc_sheet_close, "verify_held_frame", return_value={}),
                    patch.object(wgc_sheet_close.subprocess, "Popen", return_value=runner) as launch,
                ):
                    args = ("probe", root, "ignored docs caption", MagicMock(), 800, [], {}, [owned])
                    if outcome == "reused":
                        with self.assertRaisesRegex(RuntimeError, "reused an earlier trial's window"):
                            wgc_sheet_close.capture_trial(*args, standalone=True, previous_windows={(41, 203)})
                        self.assertEqual(acknowledgements["before"].read_text(), "failed")
                        launch.assert_not_called()
                        continue
                    if outcome == "matching":
                        result = wgc_sheet_close.capture_trial(*args, standalone=True)
                        self.assertEqual([row[0] for row in result], list(wgc_sheet_close.PHASES))
                        self.assertEqual([p.read_text() for p in acknowledgements.values()], ["captured"] * 3)
                    else:
                        with self.assertRaisesRegex(RuntimeError, "does not match the exact standalone window handoff"):
                            wgc_sheet_close.capture_trial(*args, standalone=True)
                        self.assertEqual(acknowledgements["open"].read_text(), "failed")
                        self.assertFalse(acknowledgements["settled"].exists())
                    self.assertEqual(launch.call_args.args[0], ["probe", "--stream-owned-window", "203", "41", folder])
                    recorded = json.loads((root / "window-handoff.json").read_text())
                    self.assertEqual((recorded["pid"], recorded["hwnd"]), (41, 203))
                    self.assertRegex(recorded["native_before_sha256"], r"^[0-9a-f]{64}$")

    def test_foreground_discovery_never_selects_an_unowned_or_unverified_client(self):
        def pid_at(_hwnd, output):
            output._obj.value = 41
            return 1

        def client_rect(_hwnd, output):
            output._obj.right, output._obj.bottom = 1028, 749
            return 1

        def text(result):
            def get(_hwnd, buffer, _size):
                buffer.value = result
                return len(result)
            return get

        for issue in (None, "foreign", "wrong-class", "minimized", "wrong-dpi", "handoff"):
            with self.subTest(issue=issue):
                api = MagicMock()
                job = MagicMock()
                job.window_pid.side_effect = pid_at
                job.owns_window.return_value = issue != "foreign"
                api.GetForegroundWindow.side_effect = [203, 204 if issue == "handoff" else 203]
                api.GetClassNameW.side_effect = text("Other" if issue == "wrong-class" else "NshWindow")
                api.GetWindowTextW.side_effect = text("actual fixture caption")
                api.GetClientRect.side_effect = client_rect
                api.GetDpiForWindow.return_value = 120 if issue == "wrong-dpi" else 96
                api.IsWindowVisible.return_value = 1
                api.IsIconic.return_value = issue == "minimized"
                with (
                    patch.object(ctypes, "WinDLL", return_value=api, create=True),
                    patch.object(wgc_sheet_close.time, "monotonic", side_effect=[0, 0, 6]),
                    patch.object(wgc_sheet_close.time, "sleep"),
                ):
                    if issue:
                        with self.assertRaisesRegex(RuntimeError, "No live, owned foreground Sheet client"):
                            wgc_sheet_close.owned_foreground_sheet(job)
                        api.GetWindowTextW.assert_not_called()
                    else:
                        result = wgc_sheet_close.owned_foreground_sheet(job)
                        self.assertEqual((result["pid"], result["hwnd"], result["title"]),
                                         (41, 203, "actual fixture caption"))


if __name__ == "__main__":
    unittest.main()
