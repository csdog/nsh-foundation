"""Correlate original Android Sheet video anchors with stock render trace events."""
import argparse
from collections import defaultdict
import csv
from io import StringIO
import json
from pathlib import Path
import re
import subprocess

from android_frame_timeline import ATRACE_CATEGORIES, PROVIDERS, RENDER_CONFIG, RENDER_SOURCES, TRACE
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


def render_slices(processor, trace, surface, first_ns, last_ns, pid, token):
    aliases = sql_rows(processor, trace, f"""
SELECT DISTINCT a.layer_name
FROM actual_frame_timeline_slice a JOIN process p USING (upid)
WHERE p.pid = {pid} AND a.surface_frame_token = {token} AND a.surface_frame_token > 0
""")
    if [row["layer_name"] for row in aliases] != [surface]:
        raise ValueError("The app vsync token belongs to more than one surface")
    slices = sql_rows(processor, trace, f"""
SELECT s.name, s.ts, s.dur, t.tid, t.name AS thread
FROM slice s JOIN thread_track tr ON tr.id = s.track_id
JOIN thread t USING (utid) JOIN process p USING (upid)
WHERE p.pid = {pid} AND s.dur > 0
  AND s.name IN ('Choreographer#doFrame {token}', 'DrawFrames {token}')
  AND s.ts BETWEEN {first_ns} AND {last_ns}
ORDER BY s.ts
""")
    expected = {f"Choreographer#doFrame {token}", f"DrawFrames {token}"}
    if len(slices) != 2 or {row["name"] for row in slices} != expected:
        raise ValueError("Expected one Choreographer and one HWUI event for the same app vsync token")
    choreo, hwui = slices
    if (not choreo["name"].startswith("Choreographer#") or int(choreo["tid"]) != pid
            or hwui["thread"] != "RenderThread" or int(hwui["tid"]) == pid):
        raise ValueError("App or RenderThread scheduling cannot be attributed to the same process")
    return slices


def diagnose(folder, processor, source, first_frame, last_frame, layer):
    manifest, pid, clock = checked_window(folder, expected_config=RENDER_CONFIG)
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
    try:
        slices = render_slices(processor, trace, right.layer, 0, queue, pid, vsync_token)
    except ValueError as error:
        return {"status": "unverified", "reason": str(error), **result}
    return {"status": "original-render-stages-observed", "app_vsync_slices": slices, **result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--trace-processor", required=True, type=Path)
    parser.add_argument("--source", required=True)
    parser.add_argument("--after-frame", required=True, type=int)
    parser.add_argument("--before-frame", required=True, type=int)
    parser.add_argument("--layer", required=True, help="Exact inspected window layer, omitting the TX prefix")
    args = parser.parse_args()
    try:
        result = diagnose(args.capture, args.trace_processor, args.source, args.after_frame, args.before_frame, args.layer)
    except (KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError) as error:
        print(json.dumps({"status": "unverified", "reason": str(error)}))
        return 2
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "original-render-stages-observed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
