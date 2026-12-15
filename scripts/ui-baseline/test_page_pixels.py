import unittest
from unittest.mock import patch
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from page_summary import summarize
from page_pixels import reference_rgb, same_pixels


class PagePixelTests(unittest.TestCase):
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

    def test_zero_overlap_error_is_not_exact(self):
        cases = [
            {"actual": [5, 5], "reference": [5, 6], "meanRgb": 0.0, "samePixels": False},
            {"dimensionMismatch": [[1, 2], [2, 2]], "meanRgbDifference": 0.0, "samePixels": False},
        ]
        with patch("page_summary.rows", return_value=[("Example", cases)]):
            table, complete = summarize(Path("."))
        self.assertFalse(complete)
        self.assertIn("| Example | 0 / 2 | 2 | 0.0000 |", table)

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
