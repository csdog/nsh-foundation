"""Regression checks for exact Android Sheet trace associations."""
import unittest
from pathlib import Path
from unittest.mock import patch

from android_frame_timeline import CONFIG, RENDER_CONFIG
from android_sheet_render_stages import binding, render_slices, verify_clock


LAYER = "com.longbridge.nsh.host/com.longbridge.nsh.DevActivity#150"
DISPLAY_NS = 1_000_000_000


def graphics_row(name, timestamp, *, frame=8, buffer=144):
    return {"ts": str(timestamp), "name": name, "frame_number": str(frame), "layer_name": LAYER,
            "buffer_track": f"Buffer: {buffer} {LAYER}"}


class RenderStageTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            graphics_row("Queue", 900_000_000),
            graphics_row("AcquireFenceSignaled", 930_000_000),
            graphics_row("Latch", 950_000_000),
            graphics_row("PresentFenceSignaled", DISPLAY_NS),
        ]

    def test_one_exact_buffer_and_frame(self):
        result = binding(self.rows + [graphics_row("Latch", 920_000_000, frame=9)], DISPLAY_NS)
        self.assertEqual((result["buffer_id"], result["frame_number"]), (144, 8))
        self.assertEqual(result["events_ns"]["Latch"], 950_000_000)

    def test_rejects_partial_and_ambiguous_trace(self):
        cases = (
            self.rows[:-1],
            self.rows[:-2] + [graphics_row("Latch", 950_000_000, frame=9), self.rows[-1]],
            self.rows + [graphics_row("PresentFenceSignaled", DISPLAY_NS + 1, buffer=145)],
            self.rows + [self.rows[1]],
        )
        for rows in cases:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                binding(rows, DISPLAY_NS)

    @patch("android_sheet_render_stages.sql_rows")
    def test_app_vsync_alias_is_not_a_modal_receipt(self, sql_rows):
        sql_rows.return_value = [{"layer_name": LAYER}, {"layer_name": LAYER[:-2] + "37"}]
        with self.assertRaisesRegex(ValueError, "more than one surface"):
            render_slices(Path("trace_processor"), Path("raw"), LAYER, 0, DISPLAY_NS, 4837, 13079)

    @patch("android_sheet_render_stages.sql_rows")
    def test_requires_screenrecord_boottime_as_trace_time(self, sql_rows):
        for snapshots in ([], [{"boottime_is_trace_time": "0"}]):
            sql_rows.return_value = snapshots
            with self.assertRaisesRegex(ValueError, "BOOTTIME"):
                verify_clock(Path("trace_processor"), Path("raw"))

    def test_profiles_keep_ordinary_trace_config_byte_exact(self):
        self.assertEqual(CONFIG, b'buffers { size_kb: 4096 fill_policy: RING_BUFFER }\n'
                                 b'duration_ms: 12000\n'
                                 b'data_sources { config { name: "android.surfaceflinger.frametimeline" } }\n')
        self.assertIn(b'atrace_apps: "com.longbridge.nsh.host"', RENDER_CONFIG)
        self.assertEqual(RENDER_CONFIG.count(b"target_buffer:"), 3)


if __name__ == "__main__":
    unittest.main()
