"""Exercise byte identity and stable frame receipts for Android Trace review."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from PIL import Image, PngImagePlugin

import run
from trace_clip_proof import find_frame


class AndroidTraceReview(unittest.TestCase):
    def review_inputs(self, output):
        for phase in ("actual", "repeat", "diff"):
            (output / phase).mkdir(parents=True)
        (output / "capture.log").touch()
        case = run.Case("trace-disclosure-open", "/docs/components/trace", "Trace", "", "trace-disclosure-open")
        captures = [(case, "phone", theme, output / "actual" / f"trace-disclosure-open-phone-{theme}.png")
                    for theme in ("light", "dark")]
        names = {path.stem for _, _, _, path in captures}
        counters = dict(tests="2", errors="0", failures="0", skipped="0")
        summary = ET.Element("testsuites", counters | {"name": "nsh test"})
        suite = ET.SubElement(summary, "testsuite", counters | {"name": ".nsh/ui-baseline-native.test.ts"})
        for name in names:
            ET.SubElement(suite, "testcase", name=name, classname=".nsh/ui-baseline-native.test.ts")
        for phase in ("actual", "repeat"):
            ET.ElementTree(summary).write(output / f"native-interactions-{phase}.xml")
        return captures, dict.fromkeys(("actual", "repeat"), names)

    def test_equal_rgb_does_not_admit_different_original_png_bytes(self):
        with TemporaryDirectory() as folder:
            output = Path(folder) / "android"
            captures, native_passes = self.review_inputs(output)
            for _, _, _, path in captures:
                Image.new("RGBA", (2, 2), (12, 34, 56, 255)).save(path)
                (output / "repeat" / path.name).write_bytes(path.read_bytes())
            last = captures[-1][3]
            repeat = output / "repeat" / last.name
            with patch.object(run, "require_trace_original_frame"):
                run.require_android_trace_review(output, captures, native_passes, [])
                for change in ("alpha", "PNG chunk"):
                    with self.subTest(change=change), Image.open(last) as actual:
                        if change == "alpha":
                            different = actual.copy()
                            different.putalpha(120)
                            different.save(repeat)
                        else:
                            extra = PngImagePlugin.PngInfo()
                            extra.add_text("Fixture", "same pixels")
                            actual.save(repeat, pnginfo=extra)
                        with Image.open(repeat) as image:
                            self.assertEqual(actual.convert("RGB").tobytes(), image.convert("RGB").tobytes())
                        self.assertNotEqual(last.read_bytes(), repeat.read_bytes())
                        with self.assertRaisesRegex(ValueError, "original frames differ byte-for-byte"):
                            run.require_android_trace_review(output, captures, native_passes, [])

    def test_stray_or_embedded_testcases_are_rejected(self):
        with TemporaryDirectory() as folder, patch.object(run, "require_trace_original_frame") as proof:
            output = Path(folder) / "android"
            captures, native_passes = self.review_inputs(output)
            receipt = output / "native-interactions-repeat.xml"
            original = receipt.read_bytes()
            for structure in ("root sibling", "nested testcase", "case with text"):
                with self.subTest(structure=structure):
                    tree = ET.fromstring(original)
                    suite = tree[0]
                    if structure == "case with text":
                        suite[0].text = "unexpected payload"
                    else:
                        container = tree if structure == "root sibling" else ET.SubElement(suite, "wrapper")
                        for case in list(suite.findall("testcase")):
                            suite.remove(case)
                            container.append(case)
                    ET.ElementTree(tree).write(receipt)
                    with self.assertRaisesRegex(ValueError, "original passing JUnit for repeat"):
                        run.require_android_trace_review(output, captures, native_passes, [])
                    self.assertTrue(all(call.args[1].parent.name == "actual" for call in proof.call_args_list))
                    proof.reset_mock()

    def test_any_native_commit_inside_frame_bracket_is_rejected(self):
        frame = Path("/capture/android/actual/trace-disclosure-open-phone-light.png")
        identity = {"case": frame.stem, "phase": "actual", "theme": "light", "output": str(frame)}
        before = identity | {"regions": {}, "trigger": {}}
        for kind in ("diagnostic", "review"):
            with self.subTest(kind=kind):
                diagnostic = frame.parents[1] / "trace-diagnostics" / "actual" / f"{frame.stem}-visibility-unverified.png"
                target = diagnostic if kind == "diagnostic" else frame
                prefix = f"Android Trace {kind} "
                identity_at_capture = identity | {"output": str(target)}
                snapshot = before | identity_at_capture
                saved = snapshot | ({"sha256": "a" * 64} if kind == "review" else {})
                log = ["[actual native test]", prefix + "start " + json.dumps(identity_at_capture),
                       prefix + "before frame " + json.dumps(snapshot), prefix + "saved frame " + json.dumps(saved)]
                find_frame(log, target, "light", review=kind == "review")
                for commit in ("perf commit: 0 ops, 300µs (list js 1µs), 2 mount items, 26 nodes",
                               "perf commit: malformed"):
                    with self.assertRaisesRegex(ValueError, "mount or input changed"):
                        find_frame([*log[:-1], commit, log[-1]], target, "light", review=kind == "review")


if __name__ == "__main__":
    unittest.main()
