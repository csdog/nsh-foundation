import json
import unittest
from unittest.mock import patch
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from page_summary import scroll_summary, summarize
from page_regions import region_scores
from page_pixels import reference_position, reference_rgb, same_pixels, same_rounded_size


class PagePixelTests(unittest.TestCase):
    def test_supplemental_signup_match_cannot_pass_original(self):
        original = {"actual": [390, 1875], "reference": [390, 1875],
                    "samePixels": False, "meanRgb": 10.5}
        name = "gallery/signup/phone-light.png"
        derived = dict(original, samePixels=True, meanRgb=0, sources=[{}] * 5)
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "blocks").mkdir()
            (root / "blocks/report.json").write_text(json.dumps({
                "captures": {name: original}, "supplementalSignup": {name: derived},
            }))
            with patch("page_summary.rows", return_value=[("Blocks gallery", [original])]):
                table, complete = summarize(root)
        self.assertFalse(complete)
        self.assertIn("| Blocks gallery | 0 / 1 | 0 | 10.5000 |", table)
        self.assertIn("supplemental with 5 standalone previews 0.0000", table)

    def test_exact_checks_the_entire_image(self):
        rgb = Image.new("RGB", (5, 6), "white")
        actual = rgb.convert("RGBA")
        actual.info["note"] = "metadata is not a pixel"
        self.assertTrue(same_pixels(actual, rgb))
        self.assertFalse(same_pixels(rgb.crop((0, 0, 5, 5)), rgb))
        actual.putpixel((4, 5), (255, 255, 255, 0))
        self.assertFalse(same_pixels(actual, rgb))
        actual.putpixel((4, 5), (255, 255, 254, 255))
        self.assertFalse(same_pixels(actual, rgb))

    def test_scroll_positions_and_travel_are_independent(self):
        def cases(extent, offset):
            return {"desktop": {"top": {
                "vertical": {"extent": extent, "offset": 0},
                "horizontal": {"extent": 20, "offset": offset},
                "customizer": {"extent": 80, "offset": 0},
            }}}
        reference = cases(1468, 0)
        self.assertTrue(scroll_summary(reference, reference)[1])
        with self.assertRaisesRegex(ValueError, "scenarios"):
            scroll_summary(reference, {})
        with self.assertRaisesRegex(ValueError, "states"):
            scroll_summary(reference, {"desktop": {}})
        report, aligned = scroll_summary(cases(1465, 1), reference)
        self.assertFalse(aligned)
        self.assertIn("1 / 3 exact", report)
        self.assertIn("vertical | -3 | +0", report)
        self.assertIn("horizontal | +0 | +1", report)

    def test_page_card_diagnostic_keeps_missing_areas_visible(self):
        page = {
            "actual": [4, 4], "reference": [4, 6], "meanRgb": 0, "samePixels": False,
            "cards": {
                "first": {"referencePositionSamePixels": True, "referencePositionMeanRgb": 0},
                "second": {"referencePositionSamePixels": False, "referencePositionMeanRgb": None},
            },
        }
        with patch("page_summary.rows", return_value=[("Charts pages", [page])]):
            table, complete = summarize(Path("."))
        self.assertFalse(complete)
        self.assertIn("1 / 2 exact, mean RGB error on overlap N/A", table)

    def test_fractional_card_bounds_round_both_directions_at_one_x(self):
        actual = [418.5, 325.5625]
        reference = [419, 326]
        self.assertTrue(same_rounded_size(actual, reference))
        self.assertTrue(same_rounded_size(reference, actual))
        self.assertFalse(same_rounded_size([418.49, 325.5625], reference))
        self.assertFalse(same_rounded_size(actual, [419, 325.49]))

    def test_rounded_card_dimensions_do_not_override_the_page_crop(self):
        card = {
            "actual": [419, 446], "reference": [420, 447],
            "meanRgb": 0, "samePixels": False,
            "cardLayout": {"roundedSizeMatches": True},
        }
        with patch("page_summary.rows", return_value=[("Charts fixtures", [card])]):
            table, complete = summarize(Path("."))
        self.assertFalse(complete)
        self.assertIn("| Charts fixtures | 0 / 1 | 1 |", table)
        self.assertIn("1 / 1 match, including 1 with different crop sizes", table)

    def test_zero_overlap_error_is_not_exact(self):
        cases = [
            {"actual": [5, 5], "reference": [5, 6], "meanRgb": 0.0, "samePixels": False},
            {"dimensionMismatch": [[1, 2], [2, 2]], "meanRgbDifference": 0.0, "samePixels": False},
        ]
        with patch("page_summary.rows", return_value=[("Example", cases)]):
            table, complete = summarize(Path("."))
        self.assertFalse(complete)
        self.assertIn("| Example | 0 / 2 | 2 | 0.0000 |", table)

    def test_header_and_body_meet_without_losing_boundary_pixels(self):
        for width, split in [(1440, 64), (390, 58)]:
            expected = Image.new("RGB", (width, split + 1), "white")
            for row, matches in [(split - 1, [False, True]), (split, [True, False])]:
                actual = expected.copy()
                actual.putpixel((width - 1, row), (254, 255, 255))
                self.assertEqual([exact for exact, _ in region_scores(actual, expected)], matches)

    def test_region_size_mismatches_keep_the_report_available(self):
        expected = Image.new("RGB", (390, 100), "white")
        for height in (99, 101):
            actual = Image.new("RGB", (390, height), "white")
            self.assertEqual(list(region_scores(actual, expected)), [(True, 0), (False, 0)])
        narrow = Image.new("RGB", (389, 100), "white")
        self.assertEqual(list(region_scores(narrow, expected)), [(False, 0), (False, 0)])
        short = Image.new("RGB", (390, 50), "white")
        self.assertEqual(list(region_scores(short, expected)), [(False, 0), (False, None)])

    def test_reference_position_does_not_pad_or_shift_missing_pixels(self):
        scene = Image.new("RGB", (6, 6), "black")
        card = Image.new("RGB", (3, 3), "black")
        self.assertTrue(reference_position(scene, (3, 3, 6, 6), card)["referencePositionSamePixels"])
        partial = reference_position(scene, (4, 4, 7, 7), card)
        self.assertFalse(partial["referencePositionSamePixels"])
        self.assertEqual(partial["referencePositionMeanRgb"], 0)
        self.assertIsNone(reference_position(scene, (6, 6, 9, 9), card)["referencePositionMeanRgb"])
        with self.assertRaisesRegex(ValueError, "region"):
            reference_position(scene, (0, 0, 4, 3), card)

    def test_reference_coordinates_cannot_override_an_independent_mismatch(self):
        case = {
            "actual": [5, 5], "reference": [5, 6], "meanRgb": 0.0,
            "samePixels": False, "referencePositionSamePixels": True,
        }
        with patch("page_summary.rows", return_value=[("Example", [case])]):
            table, complete = summarize(Path("."))
        self.assertFalse(complete)
        self.assertIn("| Example | 0 / 1 | 1 |", table)
        self.assertIn("1 / 1 exact, including 1 with different crop sizes", table)

    def test_reference_checks_the_manifest_before_comparison(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "baseline.png"
            expected = Image.new("RGB", (2, 3), "blue")
            expected.save(path)
            record = {"pixels": [2, 3], "sha256": sha256(path.read_bytes()).hexdigest()}
            self.assertTrue(same_pixels(reference_rgb(path, record), expected))
            with self.assertRaisesRegex(ValueError, "dimensions"):
                reference_rgb(path, dict(record, pixels=[3, 2]))
            Image.new("RGB", (2, 3), "red").save(path)
            with self.assertRaisesRegex(ValueError, "hash"):
                reference_rgb(path, record)


if __name__ == "__main__":
    unittest.main()
