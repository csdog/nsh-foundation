"""Check the standalone native Sheet capture routing without a device."""

from contextlib import redirect_stderr
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import android_sheet_close_proof
import native_motion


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

    def test_owned_android_capture_passes_standalone_and_timeline_together(self):
        proof = android_sheet_close_proof
        source, baseline = "a" * 40, "b" * 40
        identity = {"launcher": "12 34", "boot_id": "12345678-1234-1234-1234-123456789012",
                    "sdk": "35", "fingerprint": "same-android-image"}
        with (TemporaryDirectory() as folder, patch.object(proof, "revision", side_effect=[source, baseline]),
              patch.object(proof, "device_identity", return_value=identity),
              patch.object(proof.subprocess, "run") as child):
            output = Path(folder)
            child.return_value.returncode = 0
            self.assertEqual(proof.capture(output, source, baseline, "first", "123:1"), 0)
            command = child.call_args.args[0]
            self.assertEqual(command[3:], ["--platform", "android", "--device", proof.DEVICE, "--case", "sheet-close",
                                          "--standalone-sheet", "--android-sheet-close-timeline", "--output", folder])
            grouped = output / "standalone-sheet/android"
            receipt = json.loads((grouped / proof.RECEIPT).read_text())
            self.assertEqual(receipt["before"], receipt["after"])
            self.assertFalse((output / "android").exists())
            with self.assertRaisesRegex(ValueError, "original files are missing"):
                proof.verify_trial(output, "first", source, baseline, "123:1", None, output)

    def test_owned_android_verify_rejects_a_rehashed_legacy_fixture(self):
        proof = android_sheet_close_proof
        source, baseline = "a" * 40, "b" * 40
        identity = {"launcher": "12 34", "boot_id": "12345678-1234-1234-1234-123456789012",
                    "sdk": "35", "fingerprint": "same-android-image"}
        with TemporaryDirectory() as folder, patch.object(proof, "recorded_pose") as replay:
            output = Path(folder)
            grouped = output / "standalone-sheet/android"
            (grouped / "sheet-close").mkdir(parents=True)
            for name in proof.FILES:
                (grouped / name).write_text("stub original")
            (grouped / "capture-plan.json").write_text(json.dumps({
                "source": source, "fixture": "sheet-motion", "platform": "android", "device": proof.DEVICE,
                "theme": "light", "cases": {"sheet-close": "sheet-close-mobile-motion"},
            }))
            (grouped / proof.RECEIPT).write_text(json.dumps({
                "source": source, "baseline": baseline, "trial": "first", "run": "123:1", "exit_code": 0,
                "before": identity, "after": identity, "files": proof.capture_files(grouped),
            }))
            with self.assertRaisesRegex(ValueError, "did not use the isolated Android Sheet fixture"):
                proof.verify_trial(output, "first", source, baseline, "123:1", None, output)
            replay.assert_not_called()

    def test_legacy_worker_keeps_its_fixture_and_ios_receipt_behavior(self):
        with TemporaryDirectory() as folder, patch.object(native_motion, "capture_native") as capture:
            output = Path(folder) / "ios"
            native_motion.capture_worker("--capture", "ios", "phone", output, ["sheet", "sheet-close"])
            self.assertEqual([case.state for case, *_ in capture.call_args.args[1]],
                             ["sheet-mobile-motion", "sheet-close-mobile-motion"])
            self.assertIsNone(capture.call_args.kwargs["junit"])
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
