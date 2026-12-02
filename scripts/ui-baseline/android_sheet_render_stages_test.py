"""Regression checks for exact Android Sheet trace associations."""
import unittest
from pathlib import Path
from unittest.mock import patch

from android_frame_timeline import CONFIG, RENDER_CONFIG, SCHEDULER_CONFIG
from android_sheet_render_stages import (binding, thread_state_span, verify_clock, verify_scheduling_trace,
                                         window_render_receipts)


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

    def window_trace(self):
        def row(kind, root, identity, parent, name, timestamp, duration, *, tid=4820):
            return {"kind": kind, "root_id": root, "id": identity, "parent_id": parent, "name": name,
                    "ts": str(timestamp), "dur": str(duration), "tid": str(tid), "thread": "[NULL]"}

        return [
            row("choreographer", "1", "1", "[NULL]", "Choreographer#doFrame 10131", 100, 30, tid=4780),
            row("draw", "2", "2", "[NULL]", "DrawFrames 10131", 115, 15),
            row("draw", "2", "3", "2", "setFrameTimelineInfo(VRI[DevActivity]#0) frameNumber: 13 vsyncId: 10131", 120, 1),
            row("draw", "4", "4", "[NULL]", "DrawFrames 10131", 131, 40),
            row("draw", "4", "5", "4", "setFrameTimelineInfo(VRI[DevActivity]#1) frameNumber: 6 vsyncId: 10131", 140, 1),
            row("draw", "4", "6", "4", "queueBuffer", 150, 10),
            row("draw", "4", "7", "6", "queueBuffer", 151, 8),
            row("draw", "4", "8", "7", "Transaction::setFrameTimelineInfo frameNumber: 6 vsyncId: 10131", 153, 0),
        ]

    def test_disambiguates_a_shared_vsync_by_window_frame_and_queue(self):
        receipts = window_render_receipts(self.window_trace(), 4780, 10131, 6, 155)
        self.assertEqual(receipts["draw"]["id"], "4")
        self.assertEqual(receipts["window_frame"]["id"], "5")
        self.assertEqual([row["id"] for row in receipts["queue_ancestors"]], ["6", "7"])

    def test_rejects_missing_or_mismatched_window_trace_receipts(self):
        cases = (
            ("missing-window", 4, {"name": "unrelated"}),
            ("wrong-window-frame", 4, {"name": "setFrameTimelineInfo(VRI[DevActivity]#1) frameNumber: 7 vsyncId: 10131"}),
            ("queue-outside-transaction", 7, {"parent_id": "4"}),
            ("queue-does-not-contain-graphics-event", 5, {"ts": "156"}),
            ("wrong-main-owner", 0, {"tid": "4820"}),
        )
        for name, index, change in cases:
            rows = self.window_trace()
            rows[index].update(change)
            with self.subTest(name=name), self.assertRaises(ValueError):
                window_render_receipts(rows, 4780, 10131, 6, 155)

    @patch("android_sheet_render_stages.sql_rows")
    def test_requires_screenrecord_boottime_as_trace_time(self, sql_rows):
        for snapshots in ([], [{"boottime_is_trace_time": "0"}]):
            sql_rows.return_value = snapshots
            with self.assertRaisesRegex(ValueError, "BOOTTIME"):
                verify_clock(Path("trace_processor"), Path("raw"))

    def test_guest_states_clip_exact_slice_and_require_coverage(self):
        span = {"id": "10", "name": "DrawFrames 10131", "ts": "100", "dur": "45"}
        states = [
            {"ts": "96", "dur": "10", "state": "Running"},
            {"ts": "106", "dur": "11", "state": "R+"},
            {"ts": "117", "dur": "45", "state": "S"},
            {"ts": "162", "dur": "-1", "state": "R"},
        ]
        self.assertEqual(thread_state_span(states, span)["states_ns"], {"Running": 6, "R+": 11, "S": 28})
        for broken in ([], states[:-2], states[:1] + states[2:], states[:1] + states[:3],
                       states[:2] + [states[2] | {"state": "Unknown"}]):
            with self.subTest(states=broken), self.assertRaises(ValueError):
                thread_state_span(broken, span)

    @patch("android_sheet_render_stages.sql_rows")
    def test_scheduler_requires_exact_config_and_loss_free_switch_and_wake_records(self, sql_rows):
        rows = [
            {"kind": "config", "name": SCHEDULER_CONFIG.decode()},
            {"kind": "switch", "value": "40"},
            {"kind": "wake", "value": "21"},
            {"kind": "buffer", "value": "0"},
        ] + [
            {"kind": "health", "name": f"ftrace_cpu_{reason}_delta", "cpu": str(cpu), "value": "0"}
            for cpu in (0, 1) for reason in ("overrun", "commit_overrun", "dropped_events")
        ]
        inputs = (Path("trace_processor"), Path("raw"))
        sql_rows.return_value = rows
        verify_scheduling_trace(*inputs)
        for index in (0, 1, 2, 3, 5):
            with self.subTest(missing=index), self.assertRaises(ValueError):
                sql_rows.return_value = rows[:index] + rows[index + 1:]
                verify_scheduling_trace(*inputs)
        for index in (3, 6):
            with self.subTest(loss=index), self.assertRaisesRegex(ValueError, "dropped"):
                sql_rows.return_value = rows[:index] + [rows[index] | {"value": "1"}] + rows[index + 1:]
                verify_scheduling_trace(*inputs)
        sql_rows.return_value = [rows[0] | {"name": RENDER_CONFIG.decode()}, *rows[1:]]
        with self.assertRaisesRegex(ValueError, "exact guest scheduling events"):
            verify_scheduling_trace(*inputs)

    def test_profiles_keep_ordinary_trace_config_byte_exact(self):
        self.assertEqual(CONFIG, b'buffers { size_kb: 4096 fill_policy: RING_BUFFER }\n'
                                 b'duration_ms: 12000\n'
                                 b'data_sources { config { name: "android.surfaceflinger.frametimeline" } }\n')
        self.assertIn(b'atrace_apps: "com.longbridge.nsh.host"', RENDER_CONFIG)
        self.assertEqual(RENDER_CONFIG.count(b"target_buffer:"), 3)
        extra = (b'      ftrace_events: "sched/sched_switch"\n'
                 b'      ftrace_events: "sched/sched_waking"\n')
        self.assertEqual(SCHEDULER_CONFIG.count(extra), 1)
        self.assertEqual(SCHEDULER_CONFIG.replace(extra, b""), RENDER_CONFIG)


if __name__ == "__main__":
    unittest.main()
