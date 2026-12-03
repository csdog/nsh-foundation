"""Replay the bounded Desktop Duplication timing and indexed pixel receipts."""

import csv
import json
from argparse import Namespace
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from windows_vblank_preflight import (
    CLIENT, MODE, MONITOR, compare_one_period, control_cadence, indexed_color_evidence, one_period_census, readback_times,
)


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


def write_rows(path, rows):
    with path.open("w", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def write_originals(folder, *, pace=1000, timeout=0, coalesced=False):
    # Synthetic native receipts. The independent waiter intentionally wakes at 2P.
    desktop = folder / "desktop"
    desktop.mkdir()
    layout = {"pid": 4, "hwnd": 8, "qpc_hz": 64000, "monitor_id": 16, "adapter_luid": [0, 1],
              "monitor": MONITOR, "client": CLIENT, "poll_timeout_ms": timeout, "sheet_stride": 3}
    (desktop / "layout.json").write_text(json.dumps(layout))
    (desktop / "observer.json").write_text(json.dumps(
        layout | {"monitor": 16, "desktop_coordinates": MONITOR, "status": "desktop-stream"}))
    (folder / "wait-layout.json").write_text(json.dumps(layout | {"refresh_hz": 64}))
    (folder / "wait-vblank.csv").write_text(
        "before_qpc,after_qpc,hresult\n" + "".join(f"{t},{t + 2000},0\n" for t in range(1000, 45000, 2000)))
    rect = [100, 10, 116, 26]
    (desktop / "control.rect").write_text(" ".join(map(str, rect)))
    metadata = {"target_pid": 4, "target_hwnd": 8, "qpc_hz": 64000, "target_geometry": layout, "driver": "hardware"}
    control = {"pid": 5, "hwnd": 9, "control_bounds": rect}
    calls, pixels, acquisition, staged = [], bytearray(), [], []
    for index in range(16):
        deadline = 5000 + index * 1000
        calls.append({"deadline_qpc": deadline, "before_qpc": 5000 + pace * index,
                      "after_qpc": 5000 + pace * index + 10, "hresult": 0, "color_index": index})
        color = ((204 if index % 2 else 51) + 4 * (index // 4) - 6,
                 76 + 4 * (index % 4) - 6, 51 if index % 2 else 204)
        pixels.extend(bytes(color) * 256)
    destroyed = calls[-1]["after_qpc"] + 2000
    (folder / "present-control.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in [metadata, control, *calls, {"destroyed_qpc": destroyed}]))
    for begin in range(3000, destroyed + 2000, 100):
        index, at_color = divmod(begin - 5000, pace)
        real = 0 <= index < 16 and at_color == 0
        acquisition.append({"begin_qpc": begin, "acquired_qpc": begin + 20, "released_qpc": begin + 30,
                            "kind": "desktop" if real else "timeout", "present_qpc": begin + 15 if real else 0,
                            "accumulated_frames": 1 + (coalesced and index == 2) if real else 0,
                            "sheet_index": index if real else -1, "control_index": index if real else -1,
                            "hresult": 0 if real else 0x887A0027})
        if real:
            staged.append(timing(begin, begin + 24, begin + 25, begin + 30, begin + 35, index % 4))
    (desktop / "sheet.rgb").write_bytes(bytes(3 * 16))
    (desktop / "control.rgb").write_bytes(pixels)
    write_rows(desktop / "polls.csv", acquisition)
    write_rows(desktop / "readback-timing.csv", staged)
    return desktop, calls


class SinglePeriodCensusTests(unittest.TestCase):
    def test_actual_desktop_colors_can_be_one_period_with_two_period_waiter(self):
        with TemporaryDirectory() as path:
            folder = Path(path)
            desktop, _ = write_originals(folder, timeout=5)
            report = {}
            one_period_census(folder, desktop, 5, report)
            self.assertEqual("loss-free-one-period-output", report["coverage"])
            self.assertEqual([1000] * 15, report["desktop_delta_qpc"])
            self.assertTrue(all(step == 2 for _, step in report["independent_waits"]["end_qpc_and_periods_during_control"]))

    def test_fails_closed_when_cadence_cannot_distinguish_acquisition_profiles(self):
        for options, timeout, error in (
            ({"pace": 2000}, 0, "outside single-refresh cadence"),
            ({"coalesced": True}, 0, "accumulated"),
            ({"timeout": 5}, 0, "requested profile"),
        ):
            with self.subTest(options=options), TemporaryDirectory() as path:
                folder = Path(path)
                desktop, _ = write_originals(folder, **options)
                with self.assertRaisesRegex(ValueError, error):
                    one_period_census(folder, desktop, timeout, {})

    def test_same_held_output_preserves_both_profiles_when_default_coalesces(self):
        def native(options):
            timeout = 0 if options.observer_mode == "--observe-deferred-zero" else 5
            desktop, _ = write_originals(options.output, timeout=timeout, coalesced=timeout == 5)
            return desktop

        with TemporaryDirectory() as path:
            args = Namespace(output=Path(path), wgc_probe=Path("probe.exe"))
            with patch("windows_vblank_preflight.native_preflight", side_effect=native), patch(
                "windows_vblank_preflight.held_desktop", return_value=nullcontext({"monitor": MONITOR, "mode": MODE})
            ) as display:
                report = compare_one_period(args)
            display.assert_called_once_with(args.wgc_probe, args.output)
            self.assertTrue(report["comparable_controls"])
            self.assertEqual("one-period-desktop-observed", report["status"])
            self.assertEqual(["deferred-0ms"], report["one_period_profiles"])
            self.assertEqual("unchanged", report["formal_sheet_gate"])
            for profile in report["profiles"]:
                self.assertTrue((args.output / profile / "present-control.jsonl").is_file())

    def test_deadline_report_rejects_unpaced_and_late_actual_submits(self):
        with TemporaryDirectory() as path:
            _, calls = write_originals(Path(path))
            self.assertTrue(control_cadence(calls, 64000)["stable"])
            calls[-1]["before_qpc"] += 300
            calls[-1]["after_qpc"] += 300
            self.assertFalse(control_cadence(calls, 64000)["stable"])
            calls[-1]["deadline_qpc"] += 1000
            with self.assertRaisesRegex(ValueError, "Missing original paced"):
                control_cadence(calls, 64000)


if __name__ == "__main__":
    unittest.main()
