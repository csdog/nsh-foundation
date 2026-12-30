from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from PIL import Image

from run import require_input_caret
from windows_input_caret import SAMPLE_DELAYS_MS


class WindowsInputFocusTest(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.raw = Path(folder.name) / "input-focused-desktop-light.png"

    def frame(self, suffix):
        return self.raw.with_name(f"{self.raw.stem}-{suffix}.png")

    def capture(self, theme="light", *, selection=False):
        background, text = ((242, 10) if theme == "light" else (28, 250))
        neutral = Image.new("RGB", (384, 480), (background,) * 3)
        neutral.save(self.frame("neutral_32_224_320_32"))
        self.focused = neutral.copy()
        self.focused.paste((text,) * 3, (31, 223, 353, 257))
        self.focused.paste((background,) * 3, (32, 224, 352, 256))
        self.visible = self.focused.copy()
        self.visible.paste((text,) * 3, (43, 229, 44, 250))
        tabbed = self.visible.copy()
        if selection:
            tabbed.paste((155, 202, 238), (43, 229, 48, 250))
        tabbed.save(self.frame("tab-selection"))
        typed = self.focused.copy()
        typed.paste((text,) * 3, (43, 236, 49, 238))
        typed.paste((text,) * 3, (52, 229, 53, 250))
        typed.save(self.frame("typed"))
        for phase in ("focus", "held"):
            for index in range(len(SAMPLE_DELAYS_MS)):
                sample = self.visible if (phase == "focus") == (index % 2 == 0) else self.focused
                sample.save(self.frame(f"{phase}-{index}"))

    def test_opposite_blink_phases_keep_originals_with_or_without_tab_selection(self):
        for theme in ("light", "dark"):
            for selection in (True, False):
                with self.subTest(theme=theme, selection=selection):
                    self.capture(theme, selection=selection)
                    proof = require_input_caret(self.raw, theme, {}, platform="windows")
                    self.assertEqual(proof["tab_selection_removed"], selection)
                    self.assertEqual(proof["typed_insertion_caret_x"], 52)
                    for suffix, target in (("focus-1", self.raw), ("held-0", self.frame("held"))):
                        self.assertEqual(target.read_bytes(), self.frame(suffix).read_bytes())

    def test_refuses_drift_even_in_an_unselected_sample(self):
        self.capture()
        self.visible.putpixel((320, 320), (0, 0, 0))
        self.visible.save(self.frame("focus-2"))
        with self.assertRaisesRegex(ValueError, "outside the empty insertion caret"):
            require_input_caret(self.raw, "light", {}, platform="windows")

    def test_rejects_one_visible_caret_with_different_bounds_or_color(self):
        for box, gray in (
            ((44, 229, 45, 250), 10),  # right by one pixel
            ((43, 230, 44, 251), 10),  # down by one pixel
            ((43, 229, 44, 249), 10),  # shorter by one pixel
            ((43, 229, 44, 250), 11),  # one shade lighter
        ):
            with self.subTest(box=box, gray=gray):
                self.capture()
                changed = self.focused.copy()
                changed.paste((gray,) * 3, box)
                changed.save(self.frame("held-3"))
                with self.assertRaisesRegex(ValueError, "caret bounds or color changed.*held-3"):
                    require_input_caret(self.raw, "light", {}, platform="windows")

    def test_rejects_caret_movement_between_internally_stable_bursts(self):
        self.capture()
        shifted = self.focused.copy()
        shifted.paste((10,) * 3, (44, 229, 45, 250))
        for index in range(1, len(SAMPLE_DELAYS_MS), 2):
            shifted.save(self.frame(f"held-{index}"))
        with self.assertRaisesRegex(ValueError, "caret bounds or color changed.*held-1"):
            require_input_caret(self.raw, "light", {}, platform="windows")

    def test_keeps_the_exact_focus_hold_check(self):
        self.capture()
        for index in range(len(SAMPLE_DELAYS_MS)):
            frame = self.visible if index % 2 else self.focused
            frame.putpixel((320, 320), (0, 0, 0))
            frame.save(self.frame(f"held-{index}"))
        with self.assertRaisesRegex(ValueError, "changed while held"):
            require_input_caret(self.raw, "light", {}, platform="windows")

    def test_missing_caret_off_phase_fails(self):
        self.capture()
        for index in range(len(SAMPLE_DELAYS_MS)):
            self.visible.save(self.frame(f"held-{index}"))
        with self.assertRaisesRegex(ValueError, "No caret-off"):
            require_input_caret(self.raw, "light", {}, platform="windows")

    def test_rejects_invalid_tab_selection(self):
        self.capture()
        self.visible.paste((80, 80, 80), (43, 229, 48, 250))
        self.visible.save(self.frame("tab-selection"))
        with self.assertRaisesRegex(ValueError, "Missing visible Windows Tab selection"):
            require_input_caret(self.raw, "light", {}, platform="windows")

    def test_typed_caret_still_required(self):
        self.capture()
        self.focused.save(self.frame("typed"))
        with self.assertRaisesRegex(ValueError, "No isolated Windows insertion caret"):
            require_input_caret(self.raw, "light", {}, platform="windows")
