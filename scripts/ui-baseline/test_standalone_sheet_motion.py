"""Check the standalone native Sheet capture routing without a device."""

from contextlib import redirect_stderr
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
                plan = result / "capture-plan.json"
                if isolated:
                    self.assertEqual(json.loads(plan.read_text(encoding="utf-8")), {
                        "source": source, "fixture": "sheet-motion", "platform": "windows", "theme": "light",
                        "client_size": [1028, 749], "cases": expected,
                    })
                else:
                    self.assertFalse(plan.exists())


if __name__ == "__main__":
    unittest.main()
