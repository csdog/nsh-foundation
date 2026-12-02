"""Offline tests for trace_processor's renderer queries and CSV transport."""

from io import StringIO
import csv
import sqlite3
import unittest
from unittest.mock import patch

import android_sheet_close_present as analyzer


LAYER = "TX - com.longbridge.nsh.host/com.longbridge.nsh.DevActivity#153"
APP = "com.longbridge.nsh.host"
START = 1_000_000_000
END = START + 166_944_000


class RendererActivity(unittest.TestCase):
    def setUp(self):
        db = sqlite3.connect(":memory:")
        self.db = db
        self.addCleanup(db.close)
        db.executescript("""
CREATE TABLE metadata (name, str_value);
CREATE TABLE stats (name, idx, value);
CREATE TABLE _trace_import_logs (id, name, arg_set_id);
CREATE TABLE args (arg_set_id, key, display_value);
CREATE TABLE actual_frame_timeline_slice (upid, layer_name, surface_frame_token, ts, dur);
CREATE TABLE process (upid, pid, name);
CREATE TABLE thread (utid, tid, upid, name, is_main_thread);
CREATE TABLE thread_track (id, utid);
CREATE TABLE slice (track_id, name, ts, dur);
INSERT INTO stats VALUES ('ftrace_cpu_overrun_delta', 0, 0);
INSERT INTO thread VALUES (18, 4897, 7, 'NSH', 1), (19, 4945, 7, 'RenderThread', 0), (22, 5001, 8, 'RenderThread', 0);
INSERT INTO thread_track VALUES (1, 18), (2, 19), (3, 22);
INSERT INTO slice VALUES (1, 'Choreographer#doFrame 14802', 1000000000, 147000000),
    (1, 'Choreographer#doFrame - resynced to 14805 in 18.9ms', 1000000000, 144000000),
    (2, 'DrawFrames 14795', 1000000000, 147200000), (3, 'DrawFrames 14802', 1000000000, 160000000);
""")
        self.config = f'''data_sources {{
config {{
name: "linux.ftrace"
target_buffer: 1
ftrace_config {{
  atrace_categories: "gfx"
  atrace_categories: "view"
  atrace_apps: "{APP}"
}}
}}
}}'''
        db.execute("INSERT INTO metadata VALUES ('trace_config_pbtxt', ?)", (self.config,))
        db.execute("INSERT INTO process VALUES (7, 4897, ?)", (APP,))
        db.execute("INSERT INTO actual_frame_timeline_slice VALUES (7, ?, 14805, ?, 50000000)", (LAYER, START))

    def evidence(self):
        def run(command, *, text, timeout):
            self.assertEqual(timeout, 30)
            result = self.db.execute(command[2])
            output = StringIO()
            writer = csv.writer(output)
            writer.writerow(column[0] for column in result.description)
            for row in result:
                self.assertTrue(all(not isinstance(value, str) or "\n" not in value for value in row))
                writer.writerow(row)
            return output.getvalue()

        with patch.object(analyzer.subprocess, "check_output", side_effect=run):
            return analyzer.renderer_activity("pinned-processor", "original-trace", {"pid": 4897, "layer": LAYER},
                                              START, END)

    def test_exact_layer_and_named_thread_with_complete_coverage(self):
        report = self.evidence()
        self.assertEqual(report["status"], "app-renderer-slices-observed")
        self.assertEqual(report["setup"]["status"], "none reported")
        self.assertEqual([event["kind"] for event in report["events"]], ["ui-frame", "renderthread-draw"])

    def test_setup_notices_and_missing_names_keep_separate_positive_events(self):
        message = "Ftrace event unknown: dpu/tracing_mark_write\nadditional context"
        self.db.executescript("""
UPDATE process SET name = NULL;
UPDATE thread SET name = NULL WHERE upid = 7;
INSERT INTO stats VALUES ('ftrace_setup_errors', NULL, 1);
INSERT INTO _trace_import_logs VALUES (0, 'ftrace_setup_errors', 0);
""")
        self.db.execute("INSERT INTO args VALUES (0, 'message', ?)", (message,))
        report = self.evidence()
        self.assertEqual(report["status"], "unavailable")
        self.assertEqual(report["setup"]["messages"], [message])
        self.assertEqual(report["loss"], "none reported")
        self.assertEqual([event["kind"] for event in report["events"]], ["ui-frame", "app-off-main-drawframes"])
        self.db.execute("UPDATE args SET display_value = ?", ("x" * 2049,))
        report = self.evidence()
        self.assertEqual(report["setup"]["details"], "unavailable")
        self.assertEqual(report["signals"]["app-off-main-drawframes"], 1)

    def test_without_names_or_loss_coverage_there_is_no_clean_renderer_result(self):
        self.db.execute("UPDATE thread SET name = 'RenderThreadHelper' WHERE utid = 19")
        report = self.evidence()
        self.assertEqual(report["status"], "unavailable")
        self.assertEqual(report["signals"]["app-off-main-drawframes"], 1)
        self.db.execute("DELETE FROM stats")
        self.db.execute("UPDATE thread SET name = 'RenderThread' WHERE utid = 19")
        report = self.evidence()
        self.assertEqual(report["loss"], "counters unavailable")
        self.assertEqual(report["status"], "unavailable")
        self.assertEqual(report["signals"]["renderthread-draw"], 0)

    def test_recorded_data_loss_and_import_errors_are_distinct(self):
        self.db.execute("UPDATE stats SET value = 2")
        report = self.evidence()
        self.assertEqual(report["loss"], "reported")
        self.assertNotIn("events", report)
        self.db.execute("UPDATE stats SET name = 'ftrace_parse_error_count'")
        report = self.evidence()
        self.assertEqual(report["loss_events"], [])
        self.assertEqual(len(report["import_errors"]), 1)
        self.assertNotIn("events", report)

    def test_ambiguous_owner_or_wrong_config_is_unavailable(self):
        self.db.execute("INSERT INTO process VALUES (8, 4897, ?)", (APP,))
        self.db.execute("INSERT INTO actual_frame_timeline_slice VALUES (8, ?, 14824, ?, 50000000)", (LAYER, START))
        self.assertIn("No unique process", self.evidence()["reason"])
        self.db.execute("UPDATE metadata SET str_value = ?", (self.config.replace('"view"', '"input"'),))
        self.assertIn("Embedded trace config", self.evidence()["reason"])


if __name__ == "__main__":
    unittest.main()
