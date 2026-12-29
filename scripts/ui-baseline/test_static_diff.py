"""Pixel and geometry contracts for static screenshot diagnostics."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from run import compare


class StaticDiff(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.output = self.directory / "diff.png"

    def compare(self, left, right, **kw):
        a, b = self.directory / "before.png", self.directory / "after.png"
        left.save(a)
        right.save(b)
        return compare(a, b, self.output, **kw)

    def test_growing_and_shrinking_axes_keep_origin_and_real_pixels(self):
        before = Image.new("RGB", (300, 100), "white")
        after = Image.new("RGB", (260, 170), "white")
        after.putpixel((7, 8), (32, 45, 67))
        self.assertEqual(self.compare(before, after), "size (260, 170) differs from (300, 100)")
        with Image.open(self.output) as report:
            self.assertEqual(report.size, (948, 244))
            self.assertEqual(report.getpixel((12+312+7, 62+8)), (32, 45, 67))
            diff = report.crop((636, 62, 936, 232))
            self.assertEqual(diff.getpixel((7, 8)), (255, 0, 189))
            self.assertEqual(diff.getpixel((8, 8)), (255, 255, 255))
            self.assertEqual(diff.getpixel((270, 8)), (220, 86, 0))
            self.assertEqual(diff.getpixel((8, 120)), (0, 135, 101))
            self.assertEqual(diff.getpixel((270, 120)), (230, 233, 239))

    def test_verify_retains_channel_and_area_limits(self):
        before = Image.new("RGB", (10, 10))
        after = Image.new("RGB", (10, 10), (8, 8, 8))
        after.putpixel((0, 0), (9, 0, 0))
        self.assertIsNone(self.compare(before, after))
        self.assertFalse(self.output.exists())
        after.putpixel((1, 1), (0, 0, 9))
        self.assertEqual(self.compare(before, after), "2.00% changed pixels")
        with Image.open(self.output) as report:
            self.assertEqual(report.getpixel((532, 62)), (255, 0, 189))

    def test_repeat_requires_identical_pixels(self):
        before = Image.new("RGB", (10, 10))
        self.assertIsNone(self.compare(before, before, exact=True))
        after = before.copy()
        after.putpixel((1, 1), (0, 1, 0))
        self.assertEqual(self.compare(before, after, exact=True), "1.00% changed pixels")

    def test_single_changed_pixel_is_not_reported_as_zero(self):
        before = Image.new("RGB", (384, 480))
        after = before.copy()
        after.putpixel((62, 78), (15, 15, 15))
        self.assertIsNone(self.compare(before, after))
        self.assertEqual(self.compare(before, after, exact=True), "<0.01% changed pixels (1 / 184,320)")
