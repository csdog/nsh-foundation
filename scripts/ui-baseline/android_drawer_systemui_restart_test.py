"""Fail-closed scope checks for the no-app owned SystemUI diagnostic."""

from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

PATH = Path(__file__).with_name("android-cancel") / "redraw" / "systemui-restart.py"
SPEC = spec_from_file_location("systemui_restart", PATH)
CANARY = module_from_spec(SPEC)
SPEC.loader.exec_module(CANARY)

ORIGINAL = (b"901", b"1261")
REPLACEMENT = (b"928", b"5504")
BOOT = b"a2b9758c-8f4e-4c4d-a91f-4a10390726c7"
LIVE_CACHE = (b"SERVICE com.android.systemui/.SystemUIService 649a19 pid=901 user=0\n"
              b"    CacheKey(rotation=0, displaySize=Rect(0, 0 - 1080, 2400), "
              b"displayCutout=DisplayCutout{Rect(492, 0 - 610, 128)}) -> Rect(0, 0 - 1027, 128)\n"
              b"    Bottom margin overrides: {}\n"
              b"    Updating carrier text. shouldActuallyShow=false connectionState=Unknown\n")


class DispatchTest(unittest.TestCase):
    def test_only_pinned_raw_hosted_dispatch(self):
        with tempfile.TemporaryDirectory() as work:
            event = Path(work) / "event.json"
            inputs = {"platform": "android", "mode": "motion", "case": CANARY.CASE, "device": CANARY.DEVICE,
                      "baseline_revision": CANARY.BASELINE}
            environment = {
                "GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "github-hosted",
                "GITHUB_REPOSITORY": "csdog/nsh-foundation", "GITHUB_EVENT_NAME": "workflow_dispatch",
                "GITHUB_REF": CANARY.REF, "MOTION_CASE": CANARY.CASE,
                "GITHUB_WORKFLOW_REF": f"csdog/nsh-foundation/.github/workflows/ui-baseline.yml@{CANARY.REF}",
                "GITHUB_SHA": "a" * 40, "GITHUB_EVENT_PATH": str(event),
            }
            event.write_text(json.dumps({"inputs": inputs}))
            with patch.object(CANARY.subprocess, "check_output", return_value="a" * 40):
                CANARY.authorize(CANARY.DEVICE, environment)
                for name, value in (("GITHUB_REF", "refs/heads/main"), ("RUNNER_ENVIRONMENT", "self-hosted"),
                                    ("GITHUB_EVENT_NAME", "pull_request"), ("GITHUB_SHA", "b" * 40)):
                    with self.subTest(name=name), self.assertRaises(ValueError):
                        CANARY.authorize(CANARY.DEVICE, {**environment, name: value})
                for name, value in (("component", "drawer"), ("case", " " + CANARY.CASE),
                                    ("device", "unknown"), ("baseline_revision", "b" * 40)):
                    event.write_text(json.dumps({"inputs": {**inputs, name: value}}))
                    with self.subTest(input=name), self.assertRaises(ValueError):
                        CANARY.authorize(CANARY.DEVICE, environment)


class AvdMetadataTest(unittest.TestCase):
    DEVICE = b"hw.device.name=pixel_6"
    IMAGE = b"image.sysdir.1=system-images/android-35/google_apis/x86_64/"

    def test_sdk_and_emulator_written_ini(self):
        for separator in (b"=", b" = "):
            fields = (self.DEVICE, self.IMAGE, b"abi.type=x86_64", b"tag.id=google_apis")
            config = b"\n".join(line.replace(b"=", separator) for line in fields)
            records = []
            CANARY.avd_provenance(config, records.append)
            self.assertIn(repr(config.splitlines()[0]), records[0])
            self.assertIn(repr(config.splitlines()[1]), records[1])

    def test_action_log_escapes_workflow_delimiters(self):
        records = []
        with self.assertRaises(ValueError):
            CANARY.avd_provenance(self.DEVICE + b"\nimage.sysdir.1 = ::warning::##[error]", records.append)
        self.assertIn(r"\x3a\x3awarning\x3a\x3a\x23\x23[error]", records[1])
        self.assertNotIn(":", records[1])
        self.assertNotIn("#", records[1])

    def test_no_relaxed_profile_path_or_duplicates(self):
        for config in (self.DEVICE + b"\n" + self.DEVICE + b"\n" + self.IMAGE,
                       self.DEVICE + b"\n" + self.IMAGE + b"\n" + self.IMAGE,
                       self.DEVICE + b"a\n" + self.IMAGE,
                       self.DEVICE + b"\n" + self.IMAGE.replace(b"android-35", b"android-36"),
                       self.DEVICE + b"\n" + self.IMAGE.replace(b"google_apis", b"google_apis_playstore"),
                       self.DEVICE + b"\n" + self.IMAGE.replace(b"x86_64", b"arm64-v8a"),
                       self.DEVICE + b"\n" + self.IMAGE.replace(b"=system", b"=/system"),
                       self.DEVICE + b"\n" + self.IMAGE.replace(b"=system", b"=../system"),
                       self.DEVICE + b"\n" + self.IMAGE.replace(b"=", b"\t=\t"),
                       self.DEVICE + b"\n" + self.IMAGE + b" ",
                       self.DEVICE + b"\n" + self.IMAGE + b"\nimage.sysdir.2 = /unexpected",
                       self.DEVICE + b"\n" + self.IMAGE + b"\nabi.type = arm64-v8a",
                       self.DEVICE + b"\n" + self.IMAGE + b"\ntag.id = google_apis_playstore",
                       self.DEVICE):
            records = []
            with self.subTest(config=config), self.assertRaises(ValueError):
                CANARY.avd_provenance(config, records.append)
            # The selected fields, including any missing or conflicting rows, are retained.
            self.assertEqual(len(records), len(CANARY.AVD_PROPERTIES))


class RestartTest(unittest.TestCase):
    def diagnostic(self):
        diagnostic = Mock(spec=CANARY.Diagnostic)
        diagnostic.output = Path("/test-only-artifacts")
        diagnostic.owner.return_value = b"101 202"
        diagnostic.guest.return_value = BOOT
        diagnostic.calibrate.side_effect = (1, 0)
        diagnostic.process.side_effect = (ORIGINAL, ORIGINAL, REPLACEMENT)
        diagnostic.wait_for_replacement.return_value = REPLACEMENT
        diagnostic.shell.return_value = LIVE_CACHE
        diagnostic.network_slots.return_value = "rotate,headset,wifi"
        return diagnostic

    def test_only_authenticated_bad_path_signals_once(self):
        diagnostic = self.diagnostic()
        with patch.object(CANARY, "verify_samples", return_value="rotate,headset,wifi") as verify:
            ready = CANARY.run(diagnostic)
        self.assertEqual(ready["calibration"], "recovered")
        self.assertEqual(ready["systemui_pid"], REPLACEMENT[0].decode())
        diagnostic.signal_once.assert_called_once_with(b"101 202", BOOT, ORIGINAL)
        self.assertEqual([call.args[3:] for call in verify.call_args_list],
                         [(CANARY.STALE, 0), (CANARY.APPROVED, 50)])
        diagnostic.record.assert_called_once_with("systemui_restart_recovered=true")

    def test_healthy_device_arms_capture_without_a_signal(self):
        diagnostic = self.diagnostic()
        diagnostic.calibrate.side_effect = (0,)
        with patch.object(CANARY, "verify_samples", return_value="rotate,headset,wifi") as verify:
            ready = CANARY.run(diagnostic)
        self.assertEqual(ready["calibration"], "stock")
        self.assertEqual(ready["systemui_pid"], ORIGINAL[0].decode())
        self.assertEqual(verify.call_args.args[3:], (CANARY.APPROVED, 50))
        diagnostic.signal_once.assert_not_called()

    def test_other_failures_do_not_arm_capture_or_signal(self):
        diagnostic = self.diagnostic()
        diagnostic.calibrate.side_effect = (2,)
        with patch.object(CANARY, "verify_samples", return_value="rotate,headset,wifi"), self.assertRaises(ValueError):
            CANARY.run(diagnostic)
        diagnostic.signal_once.assert_not_called()

    def test_unapproved_raw_and_live_cache_never_signal(self):
        diagnostic = self.diagnostic()
        with patch.object(CANARY, "verify_samples", side_effect=ValueError("invalid pair")), self.assertRaises(ValueError):
            CANARY.run(diagnostic)
        diagnostic.signal_once.assert_not_called()

        diagnostic = self.diagnostic()
        diagnostic.shell.return_value = LIVE_CACHE.replace(b"-> Rect(0", b"-> Rect(50")
        with patch.object(CANARY, "verify_samples", return_value="rotate,headset,wifi"), self.assertRaises(ValueError):
            CANARY.run(diagnostic)
        diagnostic.signal_once.assert_not_called()

    def test_missing_replacement_never_signals_a_second_time(self):
        diagnostic = self.diagnostic()
        diagnostic.wait_for_replacement.side_effect = ValueError("no replacement")
        with patch.object(CANARY, "verify_samples", return_value="rotate,headset,wifi"), self.assertRaises(ValueError):
            CANARY.run(diagnostic)
        diagnostic.signal_once.assert_called_once()
        diagnostic.record.assert_not_called()

    def test_changed_pid_never_reaches_guest_signal(self):
        diagnostic = CANARY.Diagnostic.__new__(CANARY.Diagnostic)
        diagnostic.same_guest = Mock()
        diagnostic.process = Mock(return_value=REPLACEMENT)
        diagnostic.shell = Mock()
        with self.assertRaises(ValueError):
            diagnostic.signal_once(b"101 202", BOOT, ORIGINAL)
        diagnostic.shell.assert_not_called()


class CaptureHandoffTest(unittest.TestCase):
    SCOPE = CANARY.run_scope({"GITHUB_SHA": "a" * 40, "GITHUB_RUN_ID": "11", "GITHUB_RUN_ATTEMPT": "1"})

    def diagnostic(self, output, ready):
        diagnostic = Mock(spec=CANARY.Diagnostic)
        diagnostic.output = output
        diagnostic.process.return_value = (ready["systemui_pid"].encode(), ready["systemui_start"].encode())
        diagnostic.network_slots.return_value = ready["slots"]
        diagnostic.shell.return_value = LIVE_CACHE.replace(b"pid=901", b"pid=" + diagnostic.process.return_value[0]).replace(
            b"-> Rect(0", b"-> Rect(50")
        return diagnostic

    def witness(self, output, ident=ORIGINAL, calibration="stock"):
        ready = {**CANARY.approved_state(b"101 202", BOOT, ident, "rotate,headset,wifi", calibration), "run": self.SCOPE}
        CANARY.write_receipt(output / "systemui-approved.json", ready)
        return ready

    def test_both_phases_authenticate_original_pair_and_same_systemui(self):
        for process, calibration, parent in (
            (ORIGINAL, "stock", "systemui-before-restart"), (REPLACEMENT, "recovered", "systemui-after-restart"),
        ):
            with self.subTest(calibration=calibration), tempfile.TemporaryDirectory() as directory:
                output = Path(directory)
                ready = self.witness(output, process, calibration)
                diagnostic = self.diagnostic(output, ready)
                with patch.object(CANARY, "verify_samples", return_value=ready["slots"]) as verify:
                    CANARY.check_capture(diagnostic, "before-test", self.SCOPE)
                    CANARY.check_capture(diagnostic, "after-test", self.SCOPE)
                self.assertEqual(diagnostic.same_guest.call_count, 2)
                self.assertEqual(diagnostic.process.call_count, 2)
                self.assertEqual([call.args for call in verify.call_args_list],
                                 [(output / parent, BOOT, process[0], CANARY.APPROVED, 50)] * 2)
                end = json.loads((output / "systemui-after-test.json").read_text())
                self.assertEqual(end, {**ready, "phase": "after-test"})

    def test_no_capture_after_changed_run_or_process(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            ready = self.witness(output)
            diagnostic = self.diagnostic(output, ready)
            with self.assertRaisesRegex(ValueError, "different source"):
                CANARY.check_capture(diagnostic, "before-test", {**self.SCOPE, "GITHUB_RUN_ATTEMPT": "2"})
            diagnostic.same_guest.assert_not_called()
            diagnostic.process.return_value = REPLACEMENT
            with self.assertRaisesRegex(ValueError, "changed since"):
                CANARY.check_capture(diagnostic, "before-test", self.SCOPE)
            self.assertFalse((output / "systemui-before-test.json").exists())

    def test_after_test_requires_matching_before_test_witness(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            ready = self.witness(output)
            diagnostic = self.diagnostic(output, ready)
            CANARY.write_receipt(output / "systemui-before-test.json", {**ready, "guest_boot": "different", "phase": "before-test"})
            with patch.object(CANARY, "verify_samples", return_value=ready["slots"]), self.assertRaisesRegex(
                ValueError, "pre-test witness"
            ):
                CANARY.check_capture(diagnostic, "after-test", self.SCOPE)
            self.assertFalse((output / "systemui-after-test.json").exists())


if __name__ == "__main__":
    unittest.main()
