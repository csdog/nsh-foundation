"""Attribute original Android Sheet recording gaps to actual target-layer presents."""

import argparse
import csv
from dataclasses import asdict, dataclass
from io import StringIO
import json
from pathlib import Path
import re
import subprocess

from android_frame_timeline import CLOCK, RENDER_APP, RENDER_SOURCE, TRACE, read_attempt_manifest


FRAME_PATH_CONTEXT_NS = 500_000_000
RENDERER_ROW_LIMIT = 512


@dataclass(frozen=True)
class DisplayPresent:
    token: int
    pid: int
    layer: str
    end_ns: int


def closest(presents, point, guard):
    eligible = [present for present in presents if abs(present.end_ns - point) <= guard]
    if len(eligible) != 1:
        raise ValueError("Expected one actual target-layer display near the recording checkpoint")
    return eligible[0]


def attribute(presents, start, end, guard):
    if not 0 < guard * 2 < end - start:
        raise ValueError("Recording checkpoints must have a nonempty guarded interval")
    groups = {(item.pid, item.layer) for item in presents}
    if len(groups) != 1:
        raise ValueError("Expected one process and one Native Shell DevActivity layer in the diagnostic interval")
    first = closest(presents, start, guard)
    last = closest(presents, end, guard)
    matching = sorted((item for item in presents if start + guard < item.end_ns < end - guard),
                      key=lambda item: item.end_ns)
    return {"first": asdict(first), "last": asdict(last),
            "first_delta_ms": (first.end_ns - start) / 1e6,
            "last_delta_ms": (last.end_ns - end) / 1e6,
            "interior_presents": [asdict(item) for item in matching]}


def query(processor, trace, start, end, guard):
    sql = f"""
SELECT DISTINCT 'present' AS kind, d.display_frame_token AS token, p.pid AS pid, s.layer_name AS label,
                d.ts + d.dur AS value
FROM actual_frame_timeline_slice AS d
JOIN actual_frame_timeline_slice AS s ON s.display_frame_token = d.display_frame_token
JOIN process AS p ON p.upid = s.upid
WHERE d.surface_frame_token IS NULL AND d.dur > 0
  AND s.layer_name GLOB '*com.longbridge.nsh.host/com.longbridge.nsh.DevActivity#*'
  AND d.ts + d.dur BETWEEN {start - guard} AND {end + guard}
UNION ALL
SELECT 'trace-health', 0, 0, name, value FROM stats
WHERE value > 0 AND (name LIKE '%loss%' OR name LIKE '%overwrite%' OR name LIKE '%discard%')
ORDER BY value;
"""
    result = subprocess.check_output([str(processor), "-Q", sql, str(trace)], text=True, timeout=30)
    rows = list(csv.DictReader(StringIO(result)))
    warnings = [item["label"] for item in rows if item["kind"] == "trace-health"]
    if warnings:
        raise ValueError(f"Trace reports data loss: {', '.join(warnings)}")
    return [DisplayPresent(int(row["token"]), int(row["pid"]), row["label"], int(row["value"])) for row in rows]


def surface_activity(processor, trace, first, start, end):
    layer = first["layer"].replace("'", "''")
    sql = f"""
SELECT DISTINCT s.surface_frame_token, s.display_frame_token, s.ts AS surface_start_ns,
       s.ts + s.dur AS surface_end_ns, e.ts + e.dur AS expected_surface_end_ns,
       d.ts + d.dur AS display_end_ns, s.present_type, s.jank_type
FROM actual_frame_timeline_slice AS s
JOIN process AS p ON p.upid = s.upid
LEFT JOIN expected_frame_timeline_slice AS e ON e.surface_frame_token = s.surface_frame_token AND e.upid = s.upid
LEFT JOIN actual_frame_timeline_slice AS d ON d.display_frame_token = s.display_frame_token
    AND d.surface_frame_token IS NULL AND d.dur > 0
WHERE p.pid = {first['pid']} AND s.layer_name = '{layer}' AND s.dur > 0
    AND s.ts < {end} AND s.ts + s.dur > {start}
ORDER BY surface_start_ns;
"""
    result = subprocess.check_output([str(processor), "-Q", sql, str(trace)], text=True, timeout=30)
    numbers = ("surface_frame_token", "display_frame_token", "surface_start_ns", "surface_end_ns",
               "expected_surface_end_ns", "display_end_ns")
    rows = list(csv.DictReader(StringIO(result)))
    for row in rows:
        for key in numbers:
            row[key] = None if row[key] == "[NULL]" else int(row[key])
    return rows


def graphics_activity(processor, trace, first, start, end):
    # Perfetto's FrameTimeline TX label is prefixed; FrameTracer uses the layer's own name.
    layer = first["layer"].removeprefix("TX - ")
    literal = layer.replace("'", "''")
    lo, hi = start - FRAME_PATH_CONTEXT_NS, end + FRAME_PATH_CONTEXT_NS
    sql = f"""
SELECT g.name AS event, g.ts AS start_ns, g.ts + g.dur AS end_ns, g.frame_number,
       t.name AS buffer_track
FROM frame_slice AS g
JOIN track AS t ON t.id = g.track_id
WHERE g.layer_name = '{literal}' AND g.dur >= 0
  AND g.ts <= {hi} AND g.ts + g.dur >= {lo}
  AND g.name IN ('Dequeue', 'Queue', 'AcquireFenceSignaled', 'Latch', 'PresentFenceSignaled')
  AND t.name GLOB 'Buffer: *'
ORDER BY g.ts, g.id
LIMIT 513;
"""
    output = subprocess.check_output([str(processor), "-Q", sql, str(trace)], text=True, timeout=30)
    track = re.compile(r"Buffer: ([0-9]+) " + re.escape(layer))
    events = []
    for row in csv.DictReader(StringIO(output)):
        match = track.fullmatch(row["buffer_track"])
        number, a, b = (int(row[key]) for key in ("frame_number", "start_ns", "end_ns"))
        if not match or number <= 0 or not 0 < a <= b:
            raise ValueError("Graphics frame event is missing exact layer or buffer provenance")
        events.append({"event": row["event"], "buffer_id": int(match[1]), "frame_number": number,
                       "start_ns": a, "end_ns": b})
    if len(events) > 512:
        raise ValueError("Graphics frame diagnostic exceeds its bounded row limit")
    return {"status": "observed" if events else "unverified", "layer": layer, "window_ns": [lo, hi],
            "events": events, **({} if events else {"reason": "No attributable GraphicsFrameEvent rows"})}


def renderer_activity(processor, trace, first, start, end):
    def read(sql):
        output = subprocess.check_output([str(processor), "-Q", sql, str(trace)], text=True, timeout=30)
        return list(csv.DictReader(StringIO(output)))

    # trace_processor -Q emits embedded newlines from text columns as separate CSV records.
    configs = read("""
SELECT CASE WHEN length(CAST(str_value AS BLOB)) <= 65536
            THEN hex(CAST(str_value AS BLOB)) END AS config_hex
FROM metadata WHERE name = 'trace_config_pbtxt' LIMIT 2;
""")
    config_hex = configs[0]["config_hex"] if len(configs) == 1 else ""
    config = bytes.fromhex(config_hex).decode("utf-8") if config_hex not in ("", "[NULL]") else ""
    ftrace = re.findall(rf'\bname:\s*"{re.escape(RENDER_SOURCE)}"[^{{}}]*\bftrace_config\s*\{{([^{{}}]*)\}}', config)
    source_config = ftrace[0] if len(ftrace) == 1 else ""
    categories = set(re.findall(r'\batrace_categories:\s*"([^"]+)"', source_config))
    apps = set(re.findall(r'\batrace_apps:\s*"([^"]+)"', source_config))
    if not ({"gfx", "view"} <= categories and RENDER_APP in apps):
        return {"status": "unavailable", "reason": "Embedded trace config does not prove the requested app gfx/view source"}

    health = read(f"""
SELECT name, idx, value FROM stats
WHERE name GLOB 'ftrace*' AND (name GLOB '*loss*' OR name GLOB '*lost*'
    OR name GLOB '*overrun_delta*' OR name GLOB '*overwrite*' OR name GLOB '*discard*'
    OR name GLOB '*parse_error*' OR name GLOB '*setup_error*' OR name GLOB '*tokenizer_error*')
ORDER BY name, idx LIMIT {RENDERER_ROW_LIMIT + 1};
""")
    if len(health) > RENDERER_ROW_LIMIT:
        return {"status": "unavailable", "reason": "ftrace health exceeds its bounded row limit"}
    loss_counters = [row for row in health if any(field in row["name"]
                     for field in ("loss", "lost", "overrun_delta", "overwrite", "discard"))]
    loss = [row for row in loss_counters if int(row["value"]) > 0]
    setup = [row for row in health if "setup_error" in row["name"] and int(row["value"]) > 0]
    importer = [row for row in health if ("parse_error" in row["name"] or "tokenizer_error" in row["name"])
                and int(row["value"]) > 0]
    report = {"provider": RENDER_SOURCE, "categories": sorted(categories),
              "loss": "reported" if loss else "none reported" if loss_counters else "counters unavailable",
              "loss_events": loss, "import_errors": importer,
              "setup": {"status": "partial" if setup else "none reported", "counters": setup}}
    if setup:
        details = report["setup"]
        try:
            logs = read(f"""
SELECT l.id, CASE WHEN length(CAST(a.display_value AS BLOB)) BETWEEN 1 AND 2048
                  THEN hex(CAST(a.display_value AS BLOB)) END AS message_hex
FROM _trace_import_logs AS l JOIN args AS a USING(arg_set_id)
WHERE l.name = 'ftrace_setup_errors' AND a.key = 'message'
ORDER BY l.id LIMIT {RENDERER_ROW_LIMIT + 1};
""")
            expected = sum(int(row["value"]) for row in setup if row["name"] == "ftrace_setup_errors")
            if (not expected or len(logs) != expected or len(logs) > RENDERER_ROW_LIMIT
                    or len({int(row["id"]) for row in logs}) != expected
                    or any(row["message_hex"] in ("", "[NULL]") for row in logs)):
                raise ValueError("Setup messages do not match the reported counter")
            details.update(messages=[bytes.fromhex(row["message_hex"]).decode("utf-8") for row in logs],
                           details="observed")
        except (KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError) as error:
            details.update(details="unavailable", reason=str(error))
    if loss or importer:
        return report | {"status": "unavailable", "reason": "ftrace reported data loss or import errors"}

    layer = first["layer"].replace("'", "''")
    pid = int(first["pid"])
    lo, hi = start - FRAME_PATH_CONTEXT_NS, end + FRAME_PATH_CONTEXT_NS
    source = f"""
SELECT DISTINCT p.upid, hex(CAST(p.name AS BLOB)) AS process_hex
FROM actual_frame_timeline_slice AS s JOIN process AS p USING(upid)
WHERE p.pid = {pid} AND s.layer_name = '{layer}' AND s.surface_frame_token IS NOT NULL
  AND s.ts <= {hi} AND s.ts + s.dur >= {lo} LIMIT 2;
"""
    owners = read(source)
    if len(owners) != 1:
        return report | {"status": "unavailable", "reason": "No unique process for the matched Sheet display layer"}
    upid = int(owners[0]["upid"])
    process_name = bytes.fromhex(owners[0]["process_hex"]).decode("utf-8") or None
    coverage_complete = not setup and bool(loss_counters) and process_name is not None
    rows = read(f"""
SELECT kind, tid, hex(CAST(thread AS BLOB)) AS thread_hex, hex(CAST(name AS BLOB)) AS name_hex,
       ts AS start_ns, ts + dur AS end_ns
FROM (
  SELECT t.tid, t.name AS thread, s.name, s.ts, s.dur,
    CASE
      WHEN t.tid = {pid} AND t.is_main_thread = 1 AND lower(s.name) GLOB 'choreographer#doframe [0-9]*'
        AND substr(s.name, length('Choreographer#doFrame ') + 1) NOT GLOB '*[^0-9]*' THEN 'ui-frame'
      WHEN t.tid = {pid} AND t.is_main_thread = 1 AND lower(s.name) GLOB '*syncanddrawframe*' THEN 'ui-render-sync'
      WHEN {int(coverage_complete)} = 1 AND t.tid != {pid} AND lower(t.name) = 'renderthread'
        AND (lower(s.name) GLOB '*drawframe*' OR lower(s.name) GLOB '*draw frame*')
        THEN 'renderthread-draw'
      WHEN t.tid != {pid} AND lower(s.name) GLOB 'drawframes [0-9]*'
        AND substr(s.name, length('DrawFrames ') + 1) NOT GLOB '*[^0-9]*' THEN 'app-off-main-drawframes'
    END AS kind
  FROM slice AS s JOIN thread_track AS tt ON tt.id = s.track_id JOIN thread AS t USING(utid)
  WHERE t.upid = {upid} AND s.dur > 0 AND s.ts <= {hi} AND s.ts + s.dur >= {lo}
)
WHERE kind IS NOT NULL
ORDER BY ts, tid, name LIMIT {RENDERER_ROW_LIMIT + 1};
""")
    if len(rows) > RENDERER_ROW_LIMIT:
        return report | {"status": "unavailable", "reason": "Renderer trace export exceeds its bounded row limit"}
    for row in rows:
        for field in ("thread", "name"):
            row[field] = bytes.fromhex(row.pop(f"{field}_hex")).decode("utf-8") or None
        for field in ("tid", "start_ns", "end_ns"):
            row[field] = int(row[field])
        row["overlaps_gap"] = row["start_ns"] < end and row["end_ns"] > start
    groups = ("ui-frame", "ui-render-sync", "renderthread-draw", "app-off-main-drawframes")
    signals = {kind: sum(row["kind"] == kind for row in rows) for kind in groups}
    report.update(pid=pid, upid=upid, process=process_name, window_ns=[lo, hi],
                  gap_ns=[start, end], signals=signals, events=rows)
    if not coverage_complete:
        return report | {"status": "unavailable", "reason": "Renderer coverage or process metadata is incomplete"}
    missing = [kind for kind in ("ui-frame", "renderthread-draw") if not signals[kind]]
    if missing:
        return report | {"status": "unavailable", "reason": "Missing exact-app sentinel(s): " + ", ".join(missing)}
    return report | {"status": "app-renderer-slices-observed"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, help="A manifest-bound sheet-close capture directory")
    parser.add_argument("--trace-processor", required=True, type=Path)
    parser.add_argument("--after-frame", required=True, type=int)
    parser.add_argument("--before-frame", required=True, type=int)
    parser.add_argument("--association-ms", type=int, default=10)
    parser.add_argument("--frame-path", action="store_true", help="Also read exact-layer graphics buffer events")
    parser.add_argument("--renderer-trace", action="store_true",
                        help="Also read exact-app UI and RenderThread evidence from the opt-in gfx/view trace")
    args = parser.parse_args()
    try:
        manifest = read_attempt_manifest(args.capture)
        if not {CLOCK, TRACE}.issubset(manifest["files"]):
            raise ValueError("Capture manifest is missing a device clock or FrameTimeline")
        clock = []
        with (args.capture / CLOCK).open(newline="", encoding="utf-8") as file:
            for expected, row in enumerate(csv.DictReader(file), 1):
                if int(row["frame"]) != expected:
                    raise ValueError("Screenrecord frame indices are not consecutive")
                clock.append(int(row["boot_time_ns"]))
        if (not 1 <= args.after_frame < args.before_frame <= len(clock)
                or clock[0] < 0 or any(a >= b for a, b in zip(clock, clock[1:]))):
            raise ValueError("Screenrecord boot clock or selected recording frame interval is invalid")
        start, end = clock[args.after_frame - 1], clock[args.before_frame - 1]
        guard = args.association_ms * 1_000_000
        if not 0 < guard * 2 < end - start:
            raise ValueError("Recording checkpoints must have a nonempty guarded interval")
        source = query(args.trace_processor, args.capture / TRACE, start, end, guard)
        verdict = attribute(source, start, end, guard)
        verdict["overlapping_surface_slices"] = surface_activity(args.trace_processor, args.capture / TRACE,
                                                                 verdict["first"], start, end)
        if args.frame_path:
            try:
                verdict["frame_path"] = graphics_activity(args.trace_processor, args.capture / TRACE,
                                                          verdict["first"], start, end)
            except (KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError) as error:
                verdict["frame_path"] = {"status": "unverified", "reason": str(error)}
        if args.renderer_trace:
            try:
                verdict["renderer_trace"] = renderer_activity(args.trace_processor, args.capture / TRACE,
                                                              verdict["first"], start, end)
            except (KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError) as error:
                verdict["renderer_trace"] = {"status": "unavailable", "reason": str(error)}
    except (KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError) as error:
        report = {"status": "unverified", "reason": str(error)}
        if args.renderer_trace:
            report["renderer_trace"] = {"status": "unavailable",
                                        "reason": "Renderer trace lacks a verified same-attempt display owner"}
        print(json.dumps(report))
        return 2
    print(json.dumps({"status": "target-layer-presents-observed", "attempt_id": manifest["attempt_id"],
                      "source_sha": manifest["source_sha"], "after_frame": args.after_frame,
                      "before_frame": args.before_frame, "guard_ms": args.association_ms, **verdict}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
