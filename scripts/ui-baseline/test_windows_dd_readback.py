"""Replay the bounded Desktop Duplication timing and indexed pixel receipts."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from windows_vblank_preflight import indexed_color_evidence, readback_times


def poll(begin, acquired, released):
    return {"begin_qpc": begin, "acquired_qpc": acquired, "released_qpc": released, "kind": "desktop"}


def timing(begin, copy, submit, map_begin, map_end, slot):
    return {"begin_qpc": begin, "copied_qpc": copy, "submitted_qpc": submit, "map_begin_qpc": map_begin,
            "map_end_qpc": map_end, "slot": slot}


class DesktopReadbackTests(unittest.TestCase):
    def test_measured_blocking_keeps_map_inside_lease(self):
        rows = [poll(100, 101, 140)]
        sample = timing(100, 102, 102, 103, 139, -1)
        result, = readback_times(rows, [sample], "blocking")
        self.assertEqual((result["lease_qpc"], result["map_qpc"]), (39, 36))
        with self.assertRaises(ValueError):
            readback_times(rows, [sample | {"map_end_qpc": 141}], "blocking")

    def test_deferred_keeps_acquisition_order_and_exclusive_slots(self):
        rows = [poll(100, 101, 105), poll(110, 111, 115)]
        samples = [timing(100, 102, 103, 116, 118, 0), timing(110, 112, 113, 118, 120, 1)]
        result = readback_times(rows, samples, "deferred")
        self.assertEqual([item["lease_qpc"] for item in result], [4, 4])
        for bad in (
            samples[:1],
            samples[::-1],
            [samples[0], samples[1] | {"slot": 0}],
            [samples[0], samples[1] | {"slot": 4}],
            [samples[0], samples[1] | {"map_begin_qpc": 114}],
            [samples[0], samples[1] | {"map_begin_qpc": 117}],
        ):
            with self.subTest(rows=bad), self.assertRaises(ValueError):
                readback_times(rows, bad, "deferred")

    def test_indexed_colors_reject_missing_ambiguous_or_reordered_frames(self):
        with TemporaryDirectory() as path:
            folder = Path(path)
            raw = bytearray()
            calls, witnesses = [], []
            for index in range(16):
                color = ((204 if index % 2 else 51) + 4 * (index // 4) - 6,
                         76 + 4 * (index % 4) - 6, 51 if index % 2 else 204)
                raw.extend(bytes(color) * 256)
                calls.append({"before_qpc": 100 + 4 * index})
                witnesses.append({"present_qpc": 102 + 4 * index, "raw_index": index})
            file = folder / "control.rgb"
            file.write_bytes(raw)
            indexed_color_evidence(folder, calls, witnesses)
            for bad in (
                witnesses[1:],
                witnesses[:2] + witnesses[3:4] + witnesses[2:3] + witnesses[4:],
                [witnesses[0] | {"present_qpc": 99}, *witnesses[1:]],
                [witnesses[0] | {"raw_index": 16}, *witnesses[1:]],
            ):
                with self.subTest(witnesses=bad), self.assertRaises(ValueError):
                    indexed_color_evidence(folder, calls, bad)
            raw[0] += 2
            file.write_bytes(raw)
            with self.assertRaises(ValueError):
                indexed_color_evidence(folder, calls, witnesses)


if __name__ == "__main__":
    unittest.main()
