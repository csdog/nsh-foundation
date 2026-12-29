"""Guard the durable Android Trace verification path."""

import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import call, patch
from xml.etree import ElementTree as ET

import run
from trace_clip_proof import find_frame


class AndroidTraceVerify(unittest.TestCase):
    def test_only_trusted_main_ancestors_with_distinct_regular_theme_blobs_are_approved(self):
        with TemporaryDirectory() as folder:
            repo = Path(folder)
            run.git(repo, "init", "-q", "-b", "main")
            run.git(repo, "config", "user.name", "Baseline test")
            run.git(repo, "config", "user.email", "baseline@example.invalid")
            images = repo / "android" / "trace"
            images.mkdir(parents=True)
            light = images / "trace-disclosure-open-phone-light.png"
            dark = images / "trace-disclosure-open-phone-dark.png"
            light.write_bytes(b"light")
            dark.write_bytes(b"dark")
            run.git(repo, "add", ".")
            run.git(repo, "commit", "-qm", "Approved originals")
            approved = run.revision(repo)
            run.git(repo, "commit", "--allow-empty", "-qm", "Advance trusted main")
            run.git(repo, "switch", "-qc", "candidate")
            dark.write_bytes(b"candidate")
            run.git(repo, "commit", "-qam", "Unpublished change")
            candidate = run.revision(repo)
            with patch.object(run, "BASELINE_REMOTE", repo.as_uri()):
                self.assertEqual(len(run.require_approved_android_trace(repo, approved)), 2)
                with self.assertRaisesRegex(ValueError, "not published in trusted baseline main"):
                    run.require_approved_android_trace(repo, candidate)
                dark.write_bytes(light.read_bytes())
                run.git(repo, "commit", "-qam", "Duplicate payload")
                duplicate = run.revision(repo)
                with self.assertRaisesRegex(ValueError, "two distinct regular grouped"):
                    run.require_approved_android_trace(repo, duplicate)
                dark.unlink()
                dark.symlink_to(light.name)
                run.git(repo, "add", str(dark))
                run.git(repo, "commit", "-qm", "Symlink payload")
                alias = run.revision(repo)
                run.git(repo, "branch", "-f", "main", alias)
                with self.assertRaisesRegex(ValueError, "two distinct regular grouped"):
                    run.require_approved_android_trace(repo, alias)

    def test_trace_requires_live_owner_exact_image_and_actual_android_guest(self):
        with TemporaryDirectory() as folder, patch.dict(os.environ, {"ANDROID_AVD_HOME": folder}, clear=True):
            avd = Path(folder) / "nsh-baseline.avd"
            avd.mkdir()
            config = avd / "config.ini"
            config.write_text("image.sysdir.1=system-images/android-35/google_apis/x86_64/\n")
            boot = "4b36911e-315f-42a2-ae11-af1350f62597"

            def capture(command, **_options):
                if command[-1] == "--owner":
                    return "847 42331\n"
                if command[-3:] == ["emu", "avd", "name"]:
                    return "nsh-baseline\r\nOK\r\n"
                return f"35\nx86_64\n{boot}\n"

            with (patch.object(subprocess, "check_output", side_effect=capture) as command,
                  patch.object(Path, "read_bytes") as cmdline):
                cmdline.return_value = b"\0".join([b"qemu", b"-avd", b"nsh-baseline", b"-port", b"5554", b""])
                self.assertEqual(run.android_trace_emulator_identity()["boot"], boot)
                cmdline.assert_called_with()
                self.assertEqual(command.call_args.args[0][1:3], ["-s", "emulator-5554"])
                cmdline.return_value = cmdline.return_value.replace(b"5554", b"5556")
                with self.assertRaisesRegex(ValueError, "does not own the Trace AVD and port"):
                    run.android_trace_emulator_identity()
                cmdline.return_value = cmdline.return_value.replace(b"5556", b"5554")
                config.write_text("image.sysdir.1=system-images/android-35/google_apis_playstore/x86_64/\n")
                with self.assertRaisesRegex(ValueError, "pinned Android 35 Google APIs"):
                    run.android_trace_emulator_identity()
                config.write_text("image.sysdir.1=system-images/android-35/google_apis/x86_64/\n")
                command.side_effect = ["847 42331", "nsh-baseline\nOK", f"34\nx86_64\n{boot}"]
                with self.assertRaisesRegex(ValueError, "actual Trace emulator"):
                    run.android_trace_emulator_identity()
                command.side_effect = ["invalid owner"]
                with self.assertRaisesRegex(ValueError, "live managed Android launcher owner"):
                    run.android_trace_emulator_identity()

    def test_verification_receipt_rejects_diagnostics_and_intervening_commits(self):
        frame = Path("/capture/android/actual/trace-disclosure-open-phone-light.png")
        identity = {"case": frame.stem, "phase": "actual", "theme": "light", "output": str(frame)}
        before = identity | {"regions": {}, "trigger": {}}
        log = ["[actual native test]", "Android Trace verify start " + json.dumps(identity),
               "Android Trace verify before frame " + json.dumps(before),
               "Android Trace verify saved frame " + json.dumps(before | {"sha256": "a" * 64})]
        find_frame(log, frame, "light")
        for marker in ("diagnostic", "review"):
            with self.subTest(marker=marker), self.assertRaisesRegex(ValueError, "missing or duplicate"):
                find_frame([line.replace("Trace verify", f"Trace {marker}") for line in log], frame, "light")
        for commit in ("perf commit: 0 ops, 300µs (list js 1µs), 2 mount items, 26 nodes",
                       "perf commit: malformed"):
            with self.subTest(commit=commit), self.assertRaisesRegex(ValueError, "mount or input changed"):
                find_frame([*log[:-1], commit, log[-1]], frame, "light")

    def test_review_phases_are_bound_to_their_own_receipts_and_cannot_certify_verify(self):
        with TemporaryDirectory() as folder:
            root = Path(folder).resolve() / "android"
            log = []
            for phase in ("actual", "repeat"):
                frame = root / phase / "trace-disclosure-open-phone-dark.png"
                identity = {"case": frame.stem, "phase": phase, "theme": "dark", "output": str(frame)}
                before = identity | {"regions": {}, "trigger": {}}
                log += [f"[{phase} native test]", "Android Trace review start " + json.dumps(identity),
                        "Android Trace review before frame " + json.dumps(before),
                        "Android Trace review saved frame " + json.dumps(before | {"sha256": "a" * 64})]
                find_frame(log, frame, "dark", mode="review")
                with self.assertRaises(ValueError):
                    find_frame(log, frame, "dark")
            for broken in (log[:4], log[:-1], log + log[4:],
                           [line.replace("Trace review", "Trace verify") for line in log],
                           [line.replace("/repeat/", "/actual/") for line in log]):
                with self.assertRaises(ValueError):
                    find_frame(broken, frame, "dark", mode="review")

    def test_exact_junit_accepts_mixed_batch_and_rejects_invalid_structure(self):
        with TemporaryDirectory() as folder:
            receipt = Path(folder) / "original.xml"
            names = [f"trace-disclosure-open-phone-{theme}" for theme in ("light", "dark")]
            names += ["message-scroller-opening-start-phone-light"]
            captures = [(None, "phone", None, Path(name + ".png")) for name in names]
            classname = ".nsh/ui-baseline-native.test.ts"
            counters = dict(tests="3", errors="0", failures="0", skipped="0")
            root = ET.Element("testsuites", counters | {"name": "nsh test"})
            suite = ET.SubElement(root, "testsuite", counters | {"name": classname})
            for name in names:
                ET.SubElement(suite, "testcase", name=name, classname=classname)
            ET.ElementTree(root).write(receipt)
            run.require_android_trace_junit(receipt, captures)
            for mutation in ("root sibling", "nested testcase", "duplicate testcase", "failed testcase", "skipped"):
                with self.subTest(mutation=mutation):
                    broken = ET.fromstring(ET.tostring(root))
                    test = broken[0][0]
                    if mutation == "root sibling":
                        broken[0].remove(test)
                        broken.append(test)
                    elif mutation == "nested testcase":
                        broken[0].remove(test)
                        ET.SubElement(broken[0], "wrapper").append(test)
                    elif mutation == "duplicate testcase":
                        test.set("name", names[-1])
                    elif mutation == "skipped":
                        test.set("status", "skipped")
                    else:
                        ET.SubElement(test, "failure")
                    ET.ElementTree(broken).write(receipt)
                    with self.assertRaisesRegex(ValueError, "original passing native JUnit"):
                        run.require_android_trace_junit(receipt, captures)

    def test_verification_does_not_compare_before_original_paint_proof(self):
        with TemporaryDirectory() as folder:
            output = Path(folder)
            (output / "expected").mkdir()
            (output / "actual").mkdir()
            (output / "capture.log").touch()
            case = run.Case(run.ANDROID_TRACE_OPEN, "/docs/components/trace", "Trace", "", run.ANDROID_TRACE_OPEN)
            actual = output / "actual" / f"{case.name}-phone-light.png"
            (output / "expected" / actual.name).touch()
            captures = [(case, "phone", "light", actual)]
            with (patch.object(run, "require_trace_original_frame", side_effect=ValueError("genuine clip")) as proof,
                  patch.object(run, "compare") as compare):
                rows = run.evaluate(output, captures, {}, "verify", "android",
                                    native_interaction_passes={"actual": {actual.stem}})
                proof.assert_called_once_with([], actual, "light", mode="verify")
                compare.assert_not_called()
                self.assertEqual(rows[0]["status"], "failed")
                self.assertIn("genuine clip", rows[0]["detail"])
                self.assertFalse((output / "candidate" / actual.name).exists())

            repeat = output / "repeat" / actual.name
            with (patch.object(run, "require_trace_original_frame", side_effect=[{}, ValueError("repeat clip")]) as proof,
                  patch.object(run, "compare") as compare):
                rows = run.evaluate(output, captures, {}, "review", "android",
                                    native_interaction_passes={"actual": {actual.stem}, "repeat": {actual.stem}})
                self.assertEqual(proof.call_args_list, [
                    call([], actual, "light", mode="review"), call([], repeat, "light", mode="review"),
                ])
                compare.assert_not_called()
                self.assertEqual(rows[0]["status"], "failed")
                self.assertIn("repeat clip", rows[0]["detail"])
                self.assertFalse((output / "candidate" / actual.name).exists())

    def test_review_checks_device_and_junit_for_each_pass(self):
        with TemporaryDirectory() as folder:
            output = Path(folder).resolve() / "android"
            sha = "a" * 40
            argv = ["run.py", "review", "--platform", "android", "--case", run.ANDROID_TRACE_OPEN,
                    "--output", folder, "--baselines", folder, "--baseline-revision", sha]
            with (patch("sys.argv", argv), patch.object(run, "revision", return_value=sha),
                  patch.object(run, "require_approved_android_trace", return_value={}) as approved,
                  patch.object(run, "snapshot_baselines", return_value=(sha, set())),
                  patch.object(run, "snapshot_shadcn", return_value=({}, sha)),
                  patch.object(run, "android_trace_emulator_identity", return_value={"boot": "one"}) as device,
                  patch.object(run, "capture_native") as capture,
                  patch.object(run, "require_android_trace_junit", side_effect=[None, ValueError("bad repeat")]) as junit,
                  patch.object(run, "evaluate", return_value=[]) as evaluate,
                  patch.object(run, "write_report", return_value=True)):
                self.assertEqual(run.main(), 1)
                approved.assert_called_once_with(Path(folder), sha)
                self.assertEqual(device.call_count, 4)
                self.assertEqual([c.kwargs["android_trace_mode"] for c in capture.call_args_list], ["review"] * 2)
                self.assertEqual([c.args[2] for c in capture.call_args_list], ["emulator-5554"] * 2)
                self.assertEqual([c.args[0] for c in junit.call_args_list],
                                 [output / f"native-interactions-{p}.xml" for p in ("actual", "repeat")])
                self.assertEqual(evaluate.call_args.kwargs["trace_verification_error"], "bad repeat")
                capture.reset_mock()
                device.side_effect = [{"boot": "one"}, {"boot": "one"}, {"boot": "two"}]
                self.assertEqual(run.main(), 1)
                self.assertEqual(capture.call_count, 1)
                self.assertIn("changed between captures", (output / "capture.log").read_text())


if __name__ == "__main__":
    unittest.main()
