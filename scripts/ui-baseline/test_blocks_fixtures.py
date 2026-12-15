"""Check that the entire Blocks screenshot participates in the comparison."""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from PIL import Image, ImageDraw

from blocks_fixtures import save, signup_reference, signup_diagnostics


class BlocksCoverageTests(unittest.TestCase):
    def test_fixed_rail_background_counts(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            args = SimpleNamespace(reference=root, output=root / "out")
            baseline = root / "fixture.png"
            image = Image.new("RGB", (4, 5), "white")
            image.save(baseline)
            record = {
                "file": baseline.name,
                "width": 4, "height": 5,
                "sha256": sha256(baseline.read_bytes()).hexdigest(),
            }
            self.assertTrue(save(image, args, record)["samePixels"])
            image.putpixel((0, 4), (0, 0, 0))
            result = save(image, args, record)
            self.assertEqual(result["comparedPixels"], 20)
            self.assertEqual(result["referenceCoverage"], 1)
            self.assertEqual(result["meanRgb"], 12.75)
            self.assertFalse(result["samePixels"])
            shorter = save(image.crop((0, 0, 4, 4)), args, record)
            self.assertEqual(shorter["referenceCoverage"], 0.8)
            self.assertFalse(shorter["samePixels"])

    def test_signup_replaces_only_interiors_and_preserves_source(self):
        page = Image.new("RGB", (390, 1300), "white")
        for index in range(5):
            y = 20 + 250 * index
            ImageDraw.Draw(page).rectangle((24, y, 365, y + 214), outline="grey")
        original = page.copy()
        sources = [Image.new("RGB", (1440, 1000), (i, 0, 0)) for i in range(5)]
        derived, boxes = signup_reference(page, sources)
        self.assertEqual(page, original)
        self.assertEqual(len(boxes), 5)
        for index, (left, top, right, bottom) in enumerate(boxes):
            self.assertEqual(derived.getpixel((100, top + 10)), (index, 0, 0))
            self.assertEqual(derived.getpixel((left, top)), (255, 255, 255))
            derived.paste(page.crop((left, top, right, bottom)), (left, top))
        self.assertEqual(derived, original)
        with self.assertRaisesRegex(ValueError, "five Signup"):
            signup_reference(Image.new("RGB", page.size), sources)

    def test_signup_diagnostics_require_recorded_failures(self):
        records = {f"gallery/signup/phone-{shade}.png": {} for shade in ("light", "dark")}
        self.assertEqual(signup_diagnostics(None, records), {})
        records["gallery/signup/phone-light.png"]["upstreamMissingImages"] = [{"status": 404}]
        with self.assertRaisesRegex(ValueError, "Unexpected missing"):
            signup_diagnostics(None, records)

    def test_transparent_margin_is_rejected(self):
        image = Image.new("RGBA", (4, 5), "white")
        image.putpixel((0, 4), (255, 255, 255, 0))
        with self.assertRaisesRegex(ValueError, "opaque RGB"):
            save(image, None, {})


if __name__ == "__main__":
    unittest.main()
