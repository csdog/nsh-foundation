"""Correlate original Android Sheet video anchors with stock render trace events."""
import argparse
from collections import defaultdict
import csv
from io import StringIO
import json
from pathlib import Path
import re
import subprocess

from android_frame_timeline import (ATRACE_CATEGORIES, PROVIDERS, RENDER_CONFIG, RENDER_SOURCES,
                                    SCHEDULER_CONFIG, SCHEDULER_EVENTS, TRACE)
from android_sheet_close_present import checked_window, closest, query, surface_activity


GUARD_NS = 10_000_000
LAYER = r"com\.longbridge\.nsh\.host/com\.longbridge\.nsh\.DevActivity#[1-9][0-9]{0,9}"
GRAPHICS_EVENTS = ("Queue", "AcquireFenceSignaled", "Latch", "PresentFenceSignaled")


def sql_rows(processor, trace, statement):
    output = subprocess.check_output([str(processor), "-Q", statement, str(trace)], text=True, timeout=30)
    return list(csv.DictReader(StringIO(output)))


def verify_clock(processor, trace):
    snapshots = sql_rows(processor, trace, """
SELECT b.ts = b.clock_value AS boottime_is_trace_time
FROM clock_snapshot AS b
JOIN clock_snapshot AS m ON b.snapshot_id = m.snapshot_id AND b.ts = m.ts
WHERE b.clock_id = 6 AND m.clock_id = 3
""")
    if not snapshots or any(row["boottime_is_trace_time"] != "1" for row in snapshots):
        raise ValueError("Trace lacks a shared monotonic snapshot in the screenrecord BOOTTIME domain")


def graphics_activity(processor, trace, layer, start, end):
    return sql_rows(processor, trace, f"""
SELECT g.ts, g.name, g.frame_number, g.layer_name, t.name AS buffer_track
FROM frame_slice AS g JOIN gpu_track AS t ON t.id = g.track_id
WHERE g.layer_name IN ('{layer}', 'TX - {layer}')
  AND g.name IN ('Queue', 'AcquireFenceSignaled', 'Latch', 'PresentFenceSignaled')
  AND g.ts BETWEEN {start} AND {end}
ORDER BY g.ts
""")


def binding(rows, display_end_ns):
    buffers = defaultdict(lambda: defaultdict(list))
    for row in rows:
        track = re.fullmatch(r"Buffer: ([0-9]+) " + re.escape(row["layer_name"]), row["buffer_track"])
        frame = int(row["frame_number"])
        if track is None or frame <= 0:
            continue
        buffers[(row["layer_name"], int(track[1]), frame)][row["name"]].append(int(row["ts"]))
    eligible = [
        (identity, stages) for identity, stages in buffers.items()
        if any(abs(stamp - display_end_ns) <= GUARD_NS for stamp in stages["PresentFenceSignaled"])
    ]
    if len(eligible) != 1:
        raise ValueError("Expected one same-layer buffer/frame present fence for the original display anchor")
    (layer, buffer, frame), stages = eligible[0]
    if not all(len(stages[stage]) == 1 for stage in GRAPHICS_EVENTS):
        raise ValueError("The buffer/frame lacks a unique original queue, acquire fence, latch or present receipt")
    stamps = dict(zip(GRAPHICS_EVENTS, (stages[stage][0] for stage in GRAPHICS_EVENTS)))
    present = stamps["PresentFenceSignaled"]
    if not 0 < stamps["Queue"] <= stamps["Latch"] <= present or not 0 < stamps["AcquireFenceSignaled"] <= present:
        raise ValueError("Graphics buffer timestamps are inconsistent")
    # Acquire can signal before queueing or after an unsignaled buffer was latched.
    return {"layer": layer, "buffer_id": buffer, "frame_number": frame, "events_ns": stamps}


def window_render_receipts(rows, pid, token, frame_number, queue_ns):
    main = [row for row in rows if row["kind"] == "choreographer"]
    if len(main) != 1 or int(main[0]["tid"]) != pid:
        raise ValueError("Expected one app Choreographer slice on its main thread")
    groups = defaultdict(dict)
    for row in rows:
        if row["kind"] == "draw":
            groups[row["root_id"]][row["id"]] = row
    window_tag = re.compile(r"setFrameTimelineInfo\(VRI\[DevActivity\]#[0-9]+\)"
                            rf" frameNumber: {frame_number} vsyncId: {token}")
    transaction_tag = f"Transaction::setFrameTimelineInfo frameNumber: {frame_number} vsyncId: {token}"
    candidates = []
    for root_id, slices in groups.items():
        draw = slices[root_id]
        draw_ns = int(draw["ts"])
        if (int(draw["tid"]) == pid or draw["thread"] not in ("RenderThread", "[NULL]")
                or not 0 < int(main[0]["ts"]) <= draw_ns <= queue_ns < draw_ns + int(draw["dur"])):
            continue
        window = [row for row in slices.values() if window_tag.fullmatch(row["name"])]
        transactions = [row for row in slices.values() if row["name"] == transaction_tag]
        queues = [row for row in slices.values() if row["name"] == "queueBuffer"
                  and int(row["ts"]) <= queue_ns < int(row["ts"]) + int(row["dur"])]
        if len(window) != 1 or len(transactions) != 1 or not queues:
            continue
        transaction = transactions[0]
        ancestors = set()
        parent_id = transaction["parent_id"]
        while parent_id in slices and parent_id not in ancestors:
            ancestors.add(parent_id)
            parent_id = slices[parent_id]["parent_id"]
        queue_ids = {row["id"] for row in queues}
        transaction_queues = {parent for parent in ancestors if slices[parent]["name"] == "queueBuffer"}
        transaction_ns = int(transaction["ts"])
        if (root_id not in ancestors or queue_ids != transaction_queues
                or not int(window[0]["ts"]) < transaction_ns <= queue_ns
                or any(int(row["ts"]) > transaction_ns for row in queues)):
            continue
        driver = [
            row for row in slices.values()
            if row["name"] in ("glBufferDataSyncAEMU encode", "rcCreateSyncKHR encode")
            and int(row["dur"]) > 0 and int(row["ts"]) + int(row["dur"]) <= queue_ns
        ]
        candidates.append({"draw": draw, "window_frame": window[0], "transaction_frame": transaction,
                           "queue_ancestors": queues, "driver_wall_slices": driver})
    if len(candidates) != 1:
        raise ValueError("Expected one HWUI window/frame subtree containing the exact graphics queue")
    return {"choreographer": main[0], **candidates[0]}


def render_slices(processor, trace, pid, token, frame_number, queue_ns):
    rows = sql_rows(processor, trace, f"""
WITH RECURSIVE render(root_id, id, parent_id, name, ts, dur, track_id, tid, thread) AS (
    SELECT s.id, s.id, s.parent_id, s.name, s.ts, s.dur, s.track_id, t.tid, t.name
    FROM slice s JOIN thread_track tr ON tr.id = s.track_id
    JOIN thread t USING (utid) JOIN process p USING (upid)
    WHERE p.pid = {pid} AND s.name = 'DrawFrames {token}' AND s.dur > 0 AND s.ts <= {queue_ns}
    UNION ALL
    SELECT r.root_id, s.id, s.parent_id, s.name, s.ts, s.dur, s.track_id, r.tid, r.thread
    FROM slice s JOIN render r ON r.id = s.parent_id AND r.track_id = s.track_id
)
SELECT 'draw' AS kind, root_id, id, parent_id, name, ts, dur, track_id, tid, thread FROM render
UNION ALL
SELECT 'choreographer', s.id, s.id, s.parent_id, s.name, s.ts, s.dur, s.track_id, t.tid, t.name
FROM slice s JOIN thread_track tr ON tr.id = s.track_id
JOIN thread t USING (utid) JOIN process p USING (upid)
WHERE p.pid = {pid} AND s.name = 'Choreographer#doFrame {token}' AND s.dur > 0 AND s.ts <= {queue_ns}
ORDER BY ts
""")
    return window_render_receipts(rows, pid, token, frame_number, queue_ns)


def verify_scheduling_trace(processor, trace):
    # Older TraceProcessor CSV output leaves quotes in multiline protobuf text unescaped.
    rows = sql_rows(processor, trace, """
SELECT 'config' AS kind, hex(CAST(str_value AS BLOB)) AS name, 0 AS cpu, 0 AS value
FROM metadata WHERE name = 'trace_config_pbtxt'
UNION ALL
SELECT 'health', name, idx, value FROM stats
WHERE name IN ('ftrace_cpu_overrun_delta', 'ftrace_cpu_commit_overrun_delta',
               'ftrace_cpu_dropped_events_delta')
UNION ALL
SELECT 'buffer', name, idx, value FROM stats
WHERE name = 'traced_buf_write_wrap_count' AND idx = 2
UNION ALL
SELECT 'switch', '', 0, COUNT(*) FROM sched_slice WHERE dur > 0
UNION ALL
SELECT 'wake', '', 0, COUNT(*) FROM thread_state WHERE waker_utid IS NOT NULL AND dur > 0
""")
    configs = [bytes.fromhex(row["name"]).decode() for row in rows if row["kind"] == "config"]
    if len(configs) != 1 or tuple(re.findall(r'\bftrace_events:\s*"([^"]+)"', configs[0])) != SCHEDULER_EVENTS:
        raise ValueError("Trace does not declare the exact guest scheduling events")
    cpu_health = defaultdict(list)
    for row in rows:
        if row["kind"] == "health":
            cpu_health[int(row["cpu"])].append((row["name"], int(row["value"])))
    expected_health = [("ftrace_cpu_commit_overrun_delta", 0), ("ftrace_cpu_dropped_events_delta", 0),
                       ("ftrace_cpu_overrun_delta", 0)]
    if (not cpu_health or any(sorted(stats) != expected_health for stats in cpu_health.values())
            or [row["value"] for row in rows if row["kind"] == "buffer"] != ["0"]):
        raise ValueError("Guest scheduling trace has missing or dropped ftrace data")
    for kind in ("switch", "wake"):
        counts = [int(row["value"]) for row in rows if row["kind"] == kind]
        if len(counts) != 1 or counts[0] <= 0:
            raise ValueError(f"Guest scheduling trace lacks {kind} records")


def thread_state_span(states, span):
    start = int(span["ts"])
    duration = int(span["dur"])
    end = start + duration
    cursor = start
    counts = defaultdict(int)
    for row in states:
        ts, width = int(row["ts"]), int(row["dur"])
        if width <= 0 or ts >= end or ts + width <= start:
            continue
        left, right = max(ts, start), min(ts + width, end)
        state = row["state"]
        if left != cursor or state in ("", "[NULL]", "Unknown", "?"):
            raise ValueError("Guest thread states have a gap, overlap or missing label")
        counts[state] += right - left
        cursor = right
    if duration <= 0 or cursor != end:
        raise ValueError("Guest thread states do not cover the full verified slice")
    return {"slice": span["name"], "id": int(span["id"]), "start_ns": start, "duration_ns": duration,
            "states_ns": dict(counts)}


def scheduling_spans(processor, trace, window, pid):
    verify_scheduling_trace(processor, trace)
    main = window["choreographer"]
    render = window["draw"]
    main_id, render_track = int(main["id"]), int(render["track_id"])
    waits_and_draws = sql_rows(processor, trace, f"""
WITH RECURSIVE main_slices(id, name, ts, dur, track_id) AS (
    SELECT id, name, ts, dur, track_id FROM slice WHERE id = {main_id}
    UNION ALL
    SELECT s.id, s.name, s.ts, s.dur, s.track_id
    FROM slice s JOIN main_slices p ON s.parent_id = p.id AND s.track_id = p.track_id
)
SELECT 'main' AS kind, id, name, ts, dur FROM main_slices
WHERE name = 'postAndWait' AND dur > 0 AND ts >= {int(main["ts"])}
  AND ts + dur <= {int(main["ts"]) + int(main["dur"])}
UNION ALL
SELECT 'render', id, name, ts, dur FROM slice
WHERE track_id = {render_track} AND name GLOB 'DrawFrames *' AND dur > 0
  AND parent_id IS NULL AND ts + dur > {int(main["ts"])} AND ts < {int(render["ts"])}
ORDER BY ts
""")
    main_spans = [main, *(row for row in waits_and_draws if row["kind"] == "main")]
    render_spans = [*(row for row in waits_and_draws if row["kind"] == "render"),
                    render, *window["driver_wall_slices"]]
    start = min(int(span["ts"]) for span in main_spans + render_spans)
    end = max(int(span["ts"]) + int(span["dur"]) for span in main_spans + render_spans)
    scopes = sql_rows(processor, trace, f"""
SELECT tr.id AS track_id, t.tid, st.ts, st.dur, st.state
FROM thread_track tr JOIN thread t USING(utid) JOIN process p USING(upid)
JOIN thread_state st USING(utid)
WHERE p.pid = {pid}
  AND ((tr.id = {int(main["track_id"])} AND t.tid = {int(main["tid"])})
       OR (tr.id = {render_track} AND t.tid = {int(render["tid"])}))
  AND st.dur > 0 AND st.ts < {end} AND st.ts + st.dur > {start}
ORDER BY st.ts
""")
    states_by_track = defaultdict(list)
    for row in scopes:
        states_by_track[row["track_id"]].append(row)
    return {
        name: {"tid": int(owner["tid"]), "track_id": int(owner["track_id"]),
               "intervals": [thread_state_span(states_by_track[owner["track_id"]], span) for span in spans]}
        for name, owner, spans in (("main", main, main_spans), ("render", render, render_spans))
    }


def diagnose(folder, processor, source, first_frame, last_frame, layer, *, scheduling=False):
    config = SCHEDULER_CONFIG if scheduling else RENDER_CONFIG
    manifest, pid, clock = checked_window(folder, expected_config=config)
    if manifest["source_sha"] != source or not 1 <= first_frame < last_frame <= len(clock):
        raise ValueError("Wrong source or invalid original frame indices")
    if re.fullmatch(LAYER, layer) is None:
        raise ValueError("An exact inspected Native Shell window layer is required")
    if not {PROVIDERS, ATRACE_CATEGORIES}.issubset(manifest["files"]):
        raise ValueError("Capture manifest does not include renderer provider and atrace receipts")
    providers = (folder / PROVIDERS).read_text(encoding="utf-8")
    categories = (folder / ATRACE_CATEGORIES).read_text(encoding="utf-8")
    if not all(re.search(rf"(?m)^{re.escape(name)}\s", providers) for name in RENDER_SOURCES) or not {
        "gfx", "view"
    }.issubset(re.findall(r"(?m)^\s*(\w+)\s+-\s", categories)):
        raise ValueError("Missing stock renderer provider or atrace category")
    trace = folder / TRACE
    start, end = clock[first_frame - 1], clock[last_frame - 1]
    if end - start <= 2 * GUARD_NS:
        raise ValueError("Original recording anchors overlap")
    verify_clock(processor, trace)
    actual = query(processor, trace, start, end, GUARD_NS, providers=RENDER_SOURCES)
    inspected = [row for row in actual if row.pid == pid and row.layer in (layer, "TX - " + layer)]
    left, right = (closest(inspected, point, GUARD_NS) for point in (start, end))
    if left.layer != right.layer or left.token == right.token or left.end_ns >= right.end_ns:
        raise ValueError("Expected distinct original displays from the same inspected layer")

    # Queueing can precede its display by hundreds of milliseconds. Search the
    # retained trace, then require each selected fence and buffer identity to be unique.
    graphics = graphics_activity(processor, trace, layer, 0, right.end_ns + GUARD_NS)
    activities = surface_activity(processor, trace, {"layer": right.layer, "pid": pid},
                                  0, right.end_ns + GUARD_NS, render_stages=True)
    surface, = [row for row in activities if row["display_frame_token"] == right.token
                and row["display_end_ns"] == right.end_ns and row["surface_frame_token"] > 0]
    vsync_token = surface["surface_frame_token"]
    first_buffer, last_buffer = (binding(graphics, frame.end_ns) for frame in (left, right))
    if (first_buffer["layer"] != last_buffer["layer"]
            or first_buffer["frame_number"] >= last_buffer["frame_number"]):
        raise ValueError("Graphics receipts do not advance on one exact layer")
    result = {"source_sha": source, "pid": pid, "layer": right.layer, "original_frames": [first_frame, last_frame],
              "original_frame_boottime_ns": [start, end], "display_present_ns": [left.end_ns, right.end_ns],
              "surface": surface, "first_buffer": first_buffer, "last_buffer": last_buffer,
              "formal_gate": "unchanged"}
    queue = last_buffer["events_ns"]["Queue"]
    attribution = "undetermined; observed wall intervals do not identify CPU or GPU scheduling"
    try:
        window = render_slices(processor, trace, pid, vsync_token, last_buffer["frame_number"], queue)
        if scheduling:
            result["guest_scheduling"] = scheduling_spans(processor, trace, window, pid)
            attribution = "guest thread states observed; host CPU and GPU causes remain undetermined"
    except ValueError as error:
        return {"status": "unverified", "reason": str(error), **result}
    choreographer_ns = int(window["choreographer"]["ts"])
    draw_ns = int(window["draw"]["ts"])
    return {
        "status": "original-render-stages-observed",
        "render_window": window,
        "elapsed_ns": {"choreographer_to_window_draw": draw_ns - choreographer_ns,
                       "window_draw_to_queue": queue - draw_ns,
                       "queue_to_present": last_buffer["events_ns"]["PresentFenceSignaled"] - queue},
        "scheduling_attribution": attribution,
        **result,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--trace-processor", required=True, type=Path)
    parser.add_argument("--source", required=True)
    parser.add_argument("--after-frame", required=True, type=int)
    parser.add_argument("--before-frame", required=True, type=int)
    parser.add_argument("--layer", required=True, help="Exact inspected window layer, omitting the TX prefix")
    parser.add_argument("--scheduling", action="store_true", help="Require full guest scheduler evidence")
    args = parser.parse_args()
    try:
        result = diagnose(args.capture, args.trace_processor, args.source, args.after_frame, args.before_frame,
                          args.layer, scheduling=args.scheduling)
    except (KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError) as error:
        print(json.dumps({"status": "unverified", "reason": str(error)}))
        return 2
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "original-render-stages-observed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
