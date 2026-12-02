"""Scope and negative controls for offline Windows phase calibration."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main

from windows_phase_calibration import (POLICIES, PREARM_POLICIES, LiveCalibration, associations, first_candidate,
                                       verify_attempt, verify_readiness)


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

    def test_live_prearm_reads_first_fresh_1p_and_does_not_rearm(self):
        # 1P before original warmup, first readiness at 1074, then healthy
        # independent first 1P and isolated 2P inside four periods.
        rows = [(1005, 1010, 0), (1012, 1042, 0), (1043, 1058, 0),
                (1059, 1074, 0), (1075, 1090, 0), (1091, 1122, 0)]
        now = 1000
        with TemporaryDirectory() as folder:
            trial = LiveCalibration(Path(folder), lambda: now, prearm=True)
            trial.frequency, trial.period = 1000, 16

            def feed(qpc, count):
                nonlocal now
                now = qpc
                trial.file.write_text("before_qpc,after_qpc,hresult\n"
                                      + "".join(f"{a},{b},{hr}\n" for a, b, hr in rows[:count]))
                trial.poll()
                trial.pump()

            feed(1000, 0)
            feed(1060, 3)
            self.assertIsNone(trial.arm)
            feed(1075, 4)
            self.assertEqual((trial.readiness["wake_qpc"], trial.arm), (1074, 1075))
            feed(1091, 5)
            feed(1097, 5)
            feed(1123, 6)
            feed(1129, 6)
            receipt = trial.receipt()
        verify_readiness(receipt, rows, 16, 1000)
        one, isolated = (receipt["policies"][policy] for policy in PREARM_POLICIES)
        self.assertEqual((one["reason"], isolated["reason"]), ("dry-callback-observed",) * 2)
        self.assertEqual((one["wake_qpc"], isolated["wake_qpc"]), (1090, 1122))
        for key, value in (("wake_qpc", 1090), ("observed_qpc", 1077), ("arm_qpc", 1074), ("last_qpc", 1189)):
            with self.subTest(field=key), self.assertRaisesRegex(ValueError, "Pre-arm wake"):
                changed = deepcopy(receipt)
                changed["readiness"][key] = value
                verify_readiness(changed, rows, 16, 1000)
        changed = deepcopy(receipt)
        changed["policies"][PREARM_POLICIES[1]]["arm_qpc"] += 1
        with self.assertRaisesRegex(ValueError, "share the original"):
            verify_readiness(changed, rows, 16, 1000)

    def test_prearm_expiry_or_supersession_is_terminal(self):
        now = 1000
        with TemporaryDirectory() as folder:
            for expiry, expected in ((True, "no-healthy-wake-before-arm"), (False, "pre-arm-wake-stale-or-replaced")):
                now = 1000
                trial = LiveCalibration(Path(folder), lambda: now, prearm=True)
                trial.frequency, trial.period = 1000, 16
                trial.poll()
                evidence = [(1005, 1010, 0), (1012, 1042, 0), (1043, 1058, 0)]
                if not expiry:
                    evidence.extend([(1059, 1074, 0), (1075, 1090, 0)])
                trial.file.write_text("before_qpc,after_qpc,hresult\n"
                                      + "".join(f"{a},{b},{hr}\n" for a, b, hr in evidence))
                now = 1189 if expiry else 1091
                trial.poll()
                self.assertEqual(trial.readiness["status"], expected)
                self.assertIsNone(trial.arm)
                now += 10
                trial.poll()
                self.assertEqual(trial.readiness["status"], expected)
                self.assertIsNone(trial.arm)


if __name__ == "__main__":
    main()
