"""Offline negative controls for Windows Sheet phase receipts."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from phase_evidence import SEAL, match_time, seal, verify, verify_phase
from windows_sheet_desktop_evidence import verify_polls


SOURCE = "1" * 40


def native_receipt():
    bound = {"pid": 1, "hwnd": 2, "qpc_hz": 6000,
             "close_input": {"down_qpc": [9, 10], "up_qpc": [449, 451], "press_qpc": [450, 451]}}
    phase = {"pid": 1, "hwnd": 2, "qpc_hz": 6000, "root": 3, "node": 4, "press_generation": 2,
             "pointer_id": 0, "press_dispatch_qpc": 450, "period_qpc": 100,
             "wake_columns": ["before_qpc", "after_qpc", "hresult"],
             "wakes": [[100, 300, 0], [301, 400, 0]],
             "plan": {"arm_qpc": 370, "observed_qpc": 406, "wake_qpc": 400,
                      "target_qpc": 450, "first_qpc": 438, "last_qpc": 462}}
    return phase, bound


class PhaseEvidenceTest(unittest.TestCase):
    def test_uses_the_first_fresh_wake_inside_the_semantic_press(self):
        phase, bound = native_receipt()
        self.assertEqual(verify_phase(phase, bound), (450, 100))
        phase["plan"]["observed_qpc"] = 413
        with self.assertRaisesRegex(ValueError, "stale"):
            verify_phase(phase, bound)

    def test_rejects_cross_paired_press_and_intervening_hresults(self):
        phase, bound = native_receipt()
        phase["hwnd"] += 1
        with self.assertRaisesRegex(ValueError, "owner"):
            verify_phase(phase, bound)
        phase, bound = native_receipt()
        phase["wakes"].insert(1, [301, 330, -1])
        phase["wakes"][-1][0] = 331
        with self.assertRaisesRegex(ValueError, "wake ledger"):
            verify_phase(phase, bound)

    def test_preserves_qpc_quarter_period_without_an_offset(self):
        beyond_float_precision = 2 ** 54
        presents = [(beyond_float_precision + 25, b"roi")]
        self.assertEqual(match_time(presents, beyond_float_precision, 10_000_000, 100), presents[0])
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            match_time(presents + [(beyond_float_precision - 25, b"other")],
                       beyond_float_precision, 10_000_000, 100)
        with self.assertRaisesRegex(ValueError, "Missing"):
            match_time([(beyond_float_precision + 26, b"late")],
                       beyond_float_precision, 10_000_000, 100)

    def test_poll_guard_ends_at_accepted_stop_and_keeps_other_thresholds(self):
        def pointer(start, end):
            return {"kind": "pointer-only", "start_qpc": start, "end_qpc": end}

        rows = [pointer(t, t + 5) for t in range(80, 121, 5)]
        self.assertEqual(verify_polls(rows, 100, 125, 1000, None, guard_after=False), ([], 9))
        with self.assertRaisesRegex(ValueError, "cover"):
            verify_polls(rows, 100, 125, 1000, None)
        with self.assertRaisesRegex(ValueError, "cover"):
            verify_polls(rows[:-1], 100, 125, 1000, None, guard_after=False)
        with self.assertRaisesRegex(ValueError, "hole"):
            verify_polls(rows[:2] + rows[4:], 100, 125, 1000, None, guard_after=False)
        rows[5]["roi_rgb"] = "not an image"
        with self.assertRaisesRegex(ValueError, "Non-image"):
            verify_polls(rows, 100, 125, 1000, None, guard_after=False)

    def test_seal_binds_source_paths_and_original_receipt_bytes(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            receipt = root / "phase-native.json"
            receipt.write_text("original receipt", encoding="utf-8")
            with patch("phase_evidence.originals", return_value=[receipt]):
                seal(root, SOURCE)
                content = json.loads((root / SEAL).read_text(encoding="utf-8"))
                self.assertEqual(list(content["files"]), [receipt.name])
                with self.assertRaises(FileExistsError):
                    seal(root, SOURCE)
                with self.assertRaisesRegex(ValueError, "seal"):
                    verify(root, "2" * 40)
                receipt.write_text("replaced receipt", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "seal"):
                    verify(root, SOURCE)


if __name__ == "__main__":
    unittest.main()
