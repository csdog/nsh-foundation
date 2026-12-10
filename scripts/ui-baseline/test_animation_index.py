from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from PIL import Image

from animation import compare, index, latest_motion_report, selection


class AnimationIndexTest(TestCase):
    def test_published_standalone_checkpoints_keep_their_index_entries(self):
        standalone = {
            "windows": {"sheet-close": ("open", "closing", "settled")},
            "android": {
                "drawer-cancel": ("before", "held-display", "settled"),
                "drawer-cancel-up": ("before", "held-display", "settled"),
                "drawer-cancel-no-move": ("before", "held-display", "settled"),
            },
        }
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            for platform, cases in standalone.items():
                for case, phases in cases.items():
                    folder = root / "animations" / platform / case
                    folder.mkdir(parents=True)
                    for phase in phases:
                        (folder / f"{phase}.png").touch()
                    self.assertNotIn(case, selection(platform, ""))

            index(root)
            first_index = (root / "animations" / "Index.md").read_text()
            index(root)
            self.assertEqual(first_index, (root / "animations" / "Index.md").read_text())

            for platform, cases in standalone.items():
                for case, phases in cases.items():
                    link = f"[{case}](./{platform}/{case}/Index.md)"
                    self.assertIn(f"{link} | {len(phases)} |", first_index)
                    case_index = (root / "animations" / platform / case / "Index.md").read_text()
                    for phase in phases:
                        self.assertIn(f"![{phase}](./{phase}.png)", case_index)


class AnimationComparisonTest(TestCase):
    def test_different_checkpoints_link_to_their_pngs_in_the_report(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            reference, candidate, output = (root / folder for folder in ("reference", "candidate", "output"))
            for folder in (reference, candidate):
                (folder / "sheet").mkdir(parents=True)
                for phase in selection("android", "sheet")["sheet"]:
                    color = "white" if folder == candidate and phase == "opening" else "black"
                    Image.new("RGB", (10, 10), color).save(folder / "sheet" / f"{phase}.png")

            self.assertEqual(compare("android", "sheet", reference, candidate, output), 1)
            report = output / "report.md"
            contents = report.read_text()
            self.assertIn("[100.000%](sheet/opening.png)", contents)
            self.assertIn("| sheet | settled | 0.000% |", contents)
            self.assertNotIn("差异帧预览", contents)
            self.assertTrue((output / "sheet/opening.png").is_file())
            self.assertFalse((output / "comparison.gif").exists())


class MotionReportTest(TestCase):
    def test_prefers_the_newest_attempt_for_the_requested_slot(self):
        with TemporaryDirectory() as temporary:
            reports = Path(temporary)
            first = "android-sheet-motion-report-first"
            repeat = "android-sheet-motion-report-repeat"
            for name in (f"{first}-attempt-2", f"{first}-attempt-10", f"{repeat}-attempt-12"):
                (reports / name).mkdir()
            self.assertEqual(latest_motion_report(reports, first), reports / f"{first}-attempt-10")
            self.assertEqual(latest_motion_report(reports, repeat), reports / f"{repeat}-attempt-12")

    def test_accepts_existing_unversioned_report_directories(self):
        with TemporaryDirectory() as temporary:
            reports = Path(temporary)
            name = "web-motion-report-first"
            (reports / name).mkdir()
            self.assertEqual(latest_motion_report(reports, name), reports / name)
