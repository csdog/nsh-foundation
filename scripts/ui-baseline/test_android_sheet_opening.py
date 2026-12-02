"""Check Android Sheet opening pose selection without a simulator."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image, ImageDraw

from native_motion import preferred_android_sheet_opening


WIDTH, HEIGHT = 400, 600


def pose(shade, panel=None, edge=None):
    image = Image.new("L", (WIDTH, HEIGHT), shade)
    if panel is not None:
        ImageDraw.Draw(image).rectangle((edge, 0, WIDTH - 1, HEIGHT - 1), fill=panel)
    return image


class SheetOpeningPose(unittest.TestCase):
    def select(self, first, second, *, order=((1, 1), (2, 2)), stable=3):
        with TemporaryDirectory() as folder:
            names = []
            for index, image in enumerate((pose(254), first, second, pose(174, 254, 100))):
                path = Path(folder) / f"{index}.png"
                image.save(path)
                names.append(path)
            return preferred_android_sheet_opening(names, 0, 3, order, 1, stable, 1)

    def test_weak_motion_uses_capture_fade_to_choose_midpoint(self):
        self.assertEqual(self.select(pose(238, 240, 142), pose(222, 224, 139)), 2)
        self.assertEqual(self.select(pose(223, 225, 142), pose(214, 216, 139)), 2)
        self.assertEqual(self.select(pose(214, 216, 142), pose(214, 216, 139),
                                     order=((1, 2), (2, 1))), 2)

    def test_stronger_existing_pose_and_phase_gate_win(self):
        self.assertEqual(self.select(pose(237, 241, 142), pose(214, 216, 139)), 1)
        self.assertEqual(self.select(pose(238, 240, 142), pose(214, 216, 139), stable=2), 1)

    def test_weak_pose_without_clear_translated_edge_keeps_previous_choice(self):
        early = pose(238, 240, 142)
        weak = pose(214, 216, 139)
        row = HEIGHT * 53 // 100
        ImageDraw.Draw(weak).rectangle((0, row, WIDTH - 1, row), fill=214)
        for inconsistent in (weak, pose(214), pose(214, 216, 100), pose(214, 216, 201)):
            with self.subTest(pose=inconsistent):
                self.assertEqual(self.select(early, inconsistent), 1)

    def test_bright_stripe_with_detached_fill_is_not_a_panel(self):
        early = pose(238, 240, 142)
        detached = pose(214, 216, 350)
        draw = ImageDraw.Draw(detached)
        for percent in (24, 32, 53, 65):
            y = HEIGHT * percent // 100
            draw.rectangle((139, y, 142, y), fill=216)
        self.assertEqual(self.select(early, detached), 1)

        # Global fill can still look sufficient with a large gap after the
        # initial stripe. The panel needs to be connected to the edge.
        interrupted = pose(214, 216, 139)
        ImageDraw.Draw(interrupted).rectangle((145, 0, 165, HEIGHT - 1), fill=214)
        self.assertEqual(self.select(early, interrupted), 1)


if __name__ == "__main__":
    unittest.main()
