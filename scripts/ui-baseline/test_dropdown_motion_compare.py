"""Check the opt-in Dropdown Menu motion report without a browser or runner."""

from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image, ImageDraw, PngImagePlugin

from compare_dropdown_motion import review
from visual_fixture_dropdown_motion import CANVAS, CHECKPOINTS, FIXTURE, MOTION_CASE, STATIC_CASE, frame_name


CHECKOUT = "a" * 40
SIZE = CANVAS["width"], CANVAS["height"]


class DropdownMotionReview(unittest.TestCase):
    def setUp(self):
        temporary = self.enterContext(TemporaryDirectory())
        self.first, self.repeat = (Path(temporary) / name for name in ("first", "repeat"))
        self.manifest = {"case": MOTION_CASE, "fixture": STATIC_CASE, "mode": "opacity-motion",
                         "checkout_revision": CHECKOUT, "canvas": CANVAS, "scale": 1, "reduced_motion": False,
                         "renderer": "Chromium 151.0.7922.34", "package_stable": True,
                         "package": {"format": "nsh-web-package-v1", "sha256": "b" * 64, "files": 4}, "captures": []}
        buffer = BytesIO()
        Image.new("RGB", SIZE).save(buffer, format="PNG")
        self.png = buffer.getvalue()
        digest = sha256(self.png).hexdigest()
        for theme in FIXTURE["themes"]:
            bounds = {"x": 24, "y": 24, "width": 70, "height": 32}
            frames = [{"phase": phase, "transition_ms": ms, "image": frame_name(theme, phase, ms),
                       "sha256": digest, "opacity": None if ms is None else (ms if phase == "opening" else 100 - ms) / 100}
                      for phase, ms in CHECKPOINTS]
            self.manifest["captures"].append({"theme": theme, "status": "passed", "trigger": bounds,
                                              "menu": {**bounds, "y": 60, "height": 300}, "frames": frames,
                                              "focused_menu_before_escape": True, "focus_restored_after_escape": True})
        for directory in (self.first, self.repeat):
            directory.mkdir()
            self.write_manifest(directory, self.manifest)
            for capture in self.manifest["captures"]:
                for frame in capture["frames"]:
                    (directory / frame["image"]).write_bytes(self.png)

    @staticmethod
    def write_manifest(directory, manifest):
        (directory / "motion-result.json").write_text(json.dumps(manifest))

    def replace_frame(self, pixels, difference, *, keep_digest=False, size=SIZE):
        image = Image.new("RGB", size)
        draw = ImageDraw.Draw(image)
        for i in range(pixels):
            draw.point((i % size[0], i // size[0]), fill=(difference, 0, 0))
        manifest = deepcopy(self.manifest)
        frame = manifest["captures"][0]["frames"][2]
        output = self.repeat / frame["image"]
        metadata = PngImagePlugin.PngInfo()
        metadata.add_text("capture", "repeat")
        image.save(output, pnginfo=metadata)
        if not keep_digest:
            frame["sha256"] = sha256(output.read_bytes()).hexdigest()
        self.write_manifest(self.repeat, manifest)
        return frame["image"]

    def test_review_reports_all_24_frames_and_separates_png_encoding(self):
        name = self.replace_frame(0, 0)
        result = review(self.first, self.repeat, CHECKOUT)
        self.assertEqual((result["status"], result["published_baseline_verified"]), ("review", False))
        self.assertEqual(len(result["frames"]), 24)
        changed = next(frame for frame in result["frames"] if frame["image"] == name)
        self.assertFalse(changed["same_png_bytes"])
        self.assertTrue(changed["same_rgb_pixels"])

    def test_uses_web_threshold_without_touching_originals(self):
        for pixels, difference, expected in ((1000, 8, "review"), (921, 9, "review"), (922, 9, "failed")):
            with self.subTest(pixels=pixels, difference=difference):
                name = self.replace_frame(pixels, difference)
                original = (self.repeat / name).read_bytes()
                self.assertEqual(review(self.first, self.repeat, CHECKOUT)["status"], expected)
                self.assertEqual((self.repeat / name).read_bytes(), original)

    def test_rejects_incomplete_or_unmatched_metadata(self):
        for key in ("package", "source", "geometry", "checkpoints", "focus"):
            with self.subTest(key=key):
                manifest = deepcopy(self.manifest)
                capture = manifest["captures"][0]
                if key == "package":
                    manifest["package"]["sha256"] = "c" * 64
                elif key == "source":
                    manifest["checkout_revision"] = "d" * 40
                elif key == "geometry":
                    capture["menu"]["y"] += 1
                elif key == "checkpoints":
                    capture["frames"][1] = capture["frames"][2]
                else:
                    capture["focus_restored_after_escape"] = False
                self.write_manifest(self.repeat, manifest)
                result = review(self.first, self.repeat, CHECKOUT)
                self.assertTrue(result["errors"])
                self.assertEqual(result["status"], "failed")

    def test_rejects_bad_originals_without_dropping_siblings(self):
        self.replace_frame(0, 0, keep_digest=True)
        result = review(self.first, self.repeat, CHECKOUT)
        self.assertIn("PNG provenance mismatch", result["errors"][0])
        self.assertEqual(len(result["frames"]), 23)
        self.replace_frame(0, 0, size=(383, 480))
        self.assertIn("Invalid original PNG", review(self.first, self.repeat, CHECKOUT)["errors"][0])


if __name__ == "__main__":
    unittest.main()
