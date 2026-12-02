"""Exercise the offline clock join without a Windows runner."""

import unittest

from correlate import phase_timing


class CorrelationTests(unittest.TestCase):
    def test_slow_submit_and_wgc_repeat(self):
        stages = [("draw", 238, 245), ("present", 245, 270),
                  ("ticker", 271, 272), ("present", 300, 315)]
        result = phase_timing(
            stages, [(246, 246, 24.9), (301, 301, 14.9)],
            1000, 200, 400, [(200, 0), (250, 1), (275, 1), (300, 2), (400, 2)],
            [(247, 1, 1), (298, 2, 1)],
        )
        self.assertEqual(result["stage_distributions"]["present"]["max_ms"], 25)
        self.assertEqual(result["matched_submissions"][0]["submit_qpc"], 246)
        gap = result["largest_active_wgc_sample_gap"]
        self.assertEqual((gap["left_wgc"], gap["right_wgc"]), ((250, 1), (275, 1)))
        self.assertEqual(gap["overlapping_native_present_qpc"], [[245, 270]])
        self.assertEqual(gap["desktop_poses_near_gap"], [(247, 1, 1)])

    def test_missing_capture_is_distinct_from_mismatched_etw(self):
        native = [("present", 245, 270)]
        result = phase_timing(native, [(246, 246, 25)], 1000, 200, 400, [], [])
        self.assertIsNone(result["wgc_samples"])
        self.assertIsNone(result["desktop_poses"])
        self.assertIsNone(result["largest_active_wgc_sample_gap"])
        for raw in ([(246, 246, 9)], [(244, 244, 25)]):
            with self.assertRaisesRegex(ValueError, "lacks a matching native Present"):
                phase_timing(native, raw, 1000, 200, 400, [], [])
