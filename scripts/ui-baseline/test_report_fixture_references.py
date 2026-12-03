from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image, PngImagePlugin

from report import attach_fixture_references


class FixtureReferenceTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.fixture = self.root / "fixture"
        self.fixture.mkdir()
        self.output = self.root / "output"
        self.output.mkdir()
        self.original = self.fixture / "slider-disabled-light.png"
        self.repeat = self.fixture / "slider-disabled-light-repeat.png"
        self.canvas = (384, 480)
        self.write_pair(self.png())
        self.row = {
            "platform": "linux", "profile": "desktop", "theme": "light",
            "name": "slider-disabled-desktop-light", "case": "slider/disabled/initial",
            "files": {"actual": "actual.png"},
        }

    def png(self, marker=None):
        buffer = BytesIO()
        metadata = PngImagePlugin.PngInfo()
        if marker is not None:
            metadata.add_text("marker", marker)
        Image.new("RGB", self.canvas, "white").save(buffer, format="PNG", pnginfo=metadata)
        return buffer.getvalue()

    def write_pair(self, data):
        self.original.write_bytes(data)
        self.repeat.write_bytes(data)
        (self.output / "actual.png").write_bytes(self.png())

    def attach(self, group="native-p5", **receipt):
        digest = sha256(self.original.read_bytes()).hexdigest()
        metadata = {
            "fixtureGroup": group, "sourceRevision": "a" * 40, "deviceScaleFactor": 1,
            "viewport": dict(zip(("width", "height"), self.canvas)),
            "captures": [{
                "case": "slider-disabled", "theme": "light", "variant": "disabled",
                "state": "initial", "image": self.original.name, "repeatImage": self.repeat.name,
                "repeatMatches": True, "sha256": digest, "repeatSha256": digest, **receipt,
            }],
        }
        (self.fixture / "provenance.json").write_text(json.dumps(metadata), encoding="utf-8")
        return attach_fixture_references(self.output, [self.row], self.fixture)

    def test_native_p5_copies_both_originals(self):
        self.assertEqual(self.attach(), "a" * 40)
        for path in (self.original, self.repeat):
            self.assertEqual((self.output / "shadcn-fixtures" / path.name).read_bytes(), path.read_bytes())

    def test_native_p5_rejects_missing_repeat(self):
        self.repeat.unlink()
        with self.assertRaisesRegex(ValueError, "two separate"):
            self.attach()

    def test_native_p5_rejects_same_pixels_with_different_raw_bytes(self):
        self.repeat.write_bytes(self.png(marker="changed bytes"))
        with self.assertRaisesRegex(ValueError, "repeat bytes"):
            self.attach()

    def test_native_p5_rejects_bad_receipt(self):
        for receipt in (
            {"repeatImage": self.original.name}, {"repeatImage": "../outside.png"},
            {"repeatImage": str(self.root / "outside.png")}, {"repeatImage": None},
            {"repeatSha256": "b" * 64}, {"repeatMatches": "true"},
        ):
            with self.subTest(receipt=receipt), self.assertRaises(ValueError):
                self.attach(**receipt)

    def test_native_p5_rejects_link_to_other_file(self):
        outside = self.root / self.repeat.name
        self.repeat.rename(outside)
        try:
            self.repeat.symlink_to(outside)
        except OSError as error:
            self.skipTest(str(error))
        with self.assertRaisesRegex(ValueError, "two separate"):
            self.attach()

    def test_native_p5_rejects_identical_hardlinks(self):
        self.repeat.unlink()
        self.repeat.hardlink_to(self.original)
        with self.assertRaisesRegex(ValueError, "two separate"):
            self.attach()

    def test_native_p5_rejects_wrong_canvas(self):
        self.canvas = (192, 240)
        self.write_pair(self.png())
        with self.assertRaisesRegex(ValueError, "384×480"):
            self.attach()

    def test_native_p5_rejects_identical_non_pngs(self):
        data = BytesIO()
        Image.new("RGB", self.canvas, "white").save(data, format="JPEG")
        self.write_pair(data.getvalue())
        with self.assertRaisesRegex(ValueError, "canvas differs"):
            self.attach()

    def test_legacy_accepts_reference_without_separate_repeat(self):
        self.repeat.unlink()
        self.assertEqual(self.attach("forms", repeatImage=self.original.name), "a" * 40)
        self.assertFalse((self.output / "shadcn-fixtures" / self.repeat.name).exists())


if __name__ == "__main__":
    unittest.main()
