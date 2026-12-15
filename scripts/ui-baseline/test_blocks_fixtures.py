"""Check that the entire Blocks screenshot participates in the comparison."""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from PIL import Image

from blocks_fixtures import save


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

    def test_transparent_margin_is_rejected(self):
        image = Image.new("RGBA", (4, 5), "white")
        image.putpixel((0, 4), (255, 255, 255, 0))
        with self.assertRaisesRegex(ValueError, "opaque RGB"):
            save(image, None, {})


if __name__ == "__main__":
    unittest.main()
