"""Check that the diagnostic requires the backdrop and a coherent displaced edge."""

import unittest

from PIL import Image, ImageDraw

from half_exit import VIDEO_SIZE, border, overlay_at_half_exit, stage_measurements


class HalfExit(unittest.TestCase):
    def measure(self, edge, shade=240, *, rows=None):
        image = Image.new("L", VIDEO_SIZE, shade)
        draw = ImageDraw.Draw(image)
        if rows is None:
            draw.rectangle((edge, 0, image.width - 1, image.height - 1), fill=shade + 6)
        else:
            for percent in rows:
                y = image.height * percent // 100
                draw.rectangle((edge, y, image.width - 1, y), fill=shade + 6)
        opened = Image.new("L", VIDEO_SIZE, 103)
        ImageDraw.Draw(opened).rectangle((166, 0, image.width - 1, image.height - 1), fill=252)
        return stage_measurements(image, border(opened, 150, 180), 60, 103, 252, shade)

    def test_source_midpoint_and_translation(self):
        self.assertAlmostEqual(overlay_at_half_exit(), 0.07922421657, places=10)
        result = self.measure(196)
        self.assertEqual(result["translation_fraction"], 0.5)
        self.assertTrue(result["half_exit"])

    def test_translation_or_backdrop_alone_does_not_supply_a_stage(self):
        self.assertFalse(self.measure(188, 240)["half_exit"])
        self.assertFalse(self.measure(196, 228)["half_exit"])
        self.assertFalse(self.measure(196, 240, rows=(24,))["half_exit"])
        self.assertFalse(self.measure(196, 240, rows=())["half_exit"])


if __name__ == "__main__":
    unittest.main()
