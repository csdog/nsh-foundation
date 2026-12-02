"""Keep flat colors and system chrome out of Settings recorder evidence."""

import unittest

import ios_simvideo_preflight as preflight


def paint(frame, x, y, width, height, color):
    for row in range(y, y + height):
        start = row * preflight.SAMPLE_WIDTH + x
        frame[start:start + width] = bytes([color]) * width


def settings(background, foreground, *, top=36):
    frame = bytearray([background]) * preflight.SAMPLE_SIZE
    for offset in (0, 25, 50, 75):
        y = top + offset
        paint(frame, 14, y, 16, 3, foreground)
        paint(frame, 39, y, 12, 3, foreground)
        paint(frame, 78, y, 3, 3, foreground)
    return bytes(frame)


class SettingsRecorderControl(unittest.TestCase):
    timestamps = [{"pts_time": "0.000000"}, {"pts_time": "0.200000"}]

    def test_static_gray_frames_do_not_match_real_content(self):
        light, dark = settings(243, 32), settings(20, 205)
        flat_light, flat_dark = (bytes([value]) * preflight.SAMPLE_SIZE for value in (243, 20))
        self.assertLess(preflight.mean_difference(flat_light, light), preflight.CONTROL_ERROR)
        self.assertLess(preflight.mean_difference(flat_dark, dark), preflight.CONTROL_ERROR)
        with self.assertRaisesRegex(ValueError, "does not contain"):
            preflight.matching_controls(flat_light + flat_dark, self.timestamps, light, dark)

    def test_native_references_need_shared_content_below_the_status_bar(self):
        light, dark = settings(243, 32), settings(20, 205, top=44)
        with self.assertRaisesRegex(ValueError, "lack shared foreground"):
            preflight.matching_controls(light + dark, self.timestamps, light, dark)
        overlays = []
        for bg, fg in ((243, 32), (20, 205)):
            frame = bytearray([bg]) * preflight.SAMPLE_SIZE
            paint(frame, 10, 4, 76, 18, fg)
            overlays.append(bytes(frame))
        with self.assertRaisesRegex(ValueError, "lack shared foreground"):
            preflight.matching_controls(b"".join(overlays), self.timestamps, *overlays)

    def test_native_list_edges_match_in_order_with_original_pts(self):
        light, dark = settings(243, 32), settings(20, 205)
        observed_light, observed_dark = settings(241, 38), settings(22, 198)
        proof = preflight.matching_controls(observed_light + observed_dark, self.timestamps, light, dark)
        self.assertEqual(proof["light"]["original_pts_seconds"], "0.000000")
        self.assertEqual(proof["dark"]["original_pts_seconds"], "0.200000")
        self.assertEqual(proof["light"]["settings_content_edge_fraction"], 1)
        self.assertEqual(proof["dark"]["settings_content_edge_fraction"], 1)
        with self.assertRaisesRegex(ValueError, "does not contain"):
            preflight.matching_controls(observed_dark + observed_light, self.timestamps, light, dark)


if __name__ == "__main__":
    unittest.main()
