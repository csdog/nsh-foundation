"""Scope and negative controls for offline Windows phase calibration."""

from unittest import TestCase, main

from windows_phase_calibration import POLICIES, associations, first_candidate, verify_attempt


P = 1000
WAKES = [(100, 1000, 0), (1010, 2000, 0), (2010, 4000, 0),
         (4010, 6000, 0), (6010, 7000, 0)]


class CalibrationTest(TestCase):
    def test_only_the_first_qualifying_wake_and_one_isolated_double(self):
        self.assertEqual(first_candidate(WAKES, P, 1900, POLICIES[1]), (2000, 1))
        self.assertEqual(first_candidate(WAKES, P, 2750, POLICIES[0]), (None, None))
        self.assertEqual(first_candidate(WAKES, P, 2750, POLICIES[1]), (4000, 2))
        self.assertEqual(first_candidate(WAKES, P, 4200, POLICIES[1]), (7000, 1))
        failed = WAKES[:2] + [(2010, 4000, -1)] + WAKES[3:]
        self.assertEqual(first_candidate(failed, P, 2750, POLICIES[1]), (None, None))

    def test_color_join_uses_original_wake_without_offset(self):
        witness = [{"present_qpc": 4250}, {"present_qpc": 6251}]
        self.assertEqual(associations(WAKES, witness, P), [
            {"wake_qpc": 4000, "present_qpc": 4250, "periods": 2,
             "previous_periods": 1, "residual_qpc": 250},
        ])

    def test_fresh_native_receipt_alone_never_passes_without_desktop_coverage(self):
        item = {"reason": "dry-callback-observed", "arm_qpc": 2750, "wake_qpc": 4000, "periods": 2,
                "observed_qpc": 4050, "latest_qpc": 4000, "callback_latest_qpc": 4000,
                "post_qpc": 4400, "first_qpc": 4375, "last_qpc": 4625, "callback_qpc": 4500}
        with self.assertRaisesRegex(ValueError, "cover the guarded interval"):
            verify_attempt(item, POLICIES[1], WAKES, P, [], [], None, 64000)
        too_slow = [{"start_qpc": 3100, "end_qpc": 4500, "kind": "timeout"}]
        with self.assertRaisesRegex(ValueError, "coverage has a hole"):
            verify_attempt(item, POLICIES[1], WAKES, P, [], too_slow, None, 64000)
        acceptable = [{"start_qpc": 3220, "end_qpc": 4500, "kind": "timeout"}]
        with self.assertRaisesRegex(ValueError, "No unique independent"):
            verify_attempt(item, POLICIES[1], WAKES, P, [], acceptable, None, 64000)
        accumulated = [{**acceptable[0], "kind": "desktop", "present_qpc": 4000, "accumulated_frames": 2}]
        with self.assertRaisesRegex(ValueError, "image accumulated"):
            verify_attempt(item, POLICIES[1], WAKES, P, [], accumulated, None, 64000)
        with self.assertRaisesRegex(ValueError, "stale"):
            verify_attempt({**item, "observed_qpc": 4126}, POLICIES[1], WAKES, P, [], [], None, 64000)


if __name__ == "__main__":
    main()
