"""Attribute original Android Sheet recording gaps to actual target-layer presents."""

import argparse
import csv
from dataclasses import asdict, dataclass
from io import StringIO
import json
from pathlib import Path
import re
import subprocess

from android_frame_timeline import CLOCK, CONFIG, HOST, SOURCE, TRACE, TRACE_CONFIG, read_attempt_manifest
from screenrecord_clock import read_frame_clock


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


def query(processor, trace, start, end, guard, *, providers=(SOURCE,)):
    display = "d.surface_frame_token IS NULL"
    surface = "s.surface_frame_token IS NOT NULL"
    if providers != (SOURCE,):
        # Older Trace Processor builds represent a display-only row with token 0.
        display = f"({display} OR (d.surface_frame_token = 0 AND d.layer_name IS NULL))"
        surface = "s.surface_frame_token > 0"
    sql = f"""
SELECT DISTINCT 'present' AS kind, d.display_frame_token AS token, p.pid AS pid, s.layer_name AS label,
                d.ts + d.dur AS value
FROM actual_frame_timeline_slice AS d
JOIN actual_frame_timeline_slice AS s ON s.display_frame_token = d.display_frame_token
JOIN process AS p ON p.upid = s.upid
WHERE {display} AND d.dur > 0
  AND d.present_type IN ('On-time Present', 'Early Present', 'Late Present')
  AND {surface}
  AND s.present_type IN ('On-time Present', 'Early Present', 'Late Present')
  AND s.layer_name GLOB '*com.longbridge.nsh.host/com.longbridge.nsh.DevActivity#*'
  AND d.ts + d.dur BETWEEN {start - guard} AND {end + guard}
UNION ALL
SELECT 'trace-health', 0, 0, name, value FROM stats
WHERE value > 0 AND (severity IN ('data_loss', 'error') OR name LIKE '%loss%'
                     OR name LIKE '%overwrit%' OR name LIKE '%overrun%' OR name LIKE '%discard%')
UNION ALL
SELECT 'trace-bounds', start_ts, 0, '', end_ts FROM trace_bounds
UNION ALL
SELECT 'trace-config', 0, 0, hex(CAST(str_value AS BLOB)), 0 FROM metadata WHERE name = 'trace_config_pbtxt'
ORDER BY value;
"""
    result = subprocess.check_output([str(processor), "-Q", sql, str(trace)], text=True, timeout=30)
    rows = list(csv.DictReader(StringIO(result)))
    warnings = [item["label"] for item in rows if item["kind"] == "trace-health"]
    if warnings:
        raise ValueError(f"Trace reports data loss: {', '.join(warnings)}")
    bounds = [(int(row["token"]), int(row["value"])) for row in rows if row["kind"] == "trace-bounds"]
    if len(bounds) != 1 or not 0 < bounds[0][0] <= start - guard < end + guard <= bounds[0][1]:
        raise ValueError("Trace does not cover the original guarded video interval")
    configs = [bytes.fromhex(row["label"]).decode() for row in rows if row["kind"] == "trace-config"]
    if len(configs) != 1 or re.findall(r'\bname:\s*"([^"]+)"', configs[0]) != list(providers):
        if providers == (SOURCE,):
            raise ValueError("Trace does not declare the single requested FrameTimeline provider")
        raise ValueError("Trace provider declaration does not match the requested capture profile")
    return [DisplayPresent(int(row["token"]), int(row["pid"]), row["label"], int(row["value"]))
            for row in rows if row["kind"] == "present"]


def checked_window(folder, *, expected_config=CONFIG):
    manifest = read_attempt_manifest(folder)
    required = {"gesture.mp4", "settled.png", CLOCK, HOST, TRACE, TRACE_CONFIG}
    files = manifest["files"]
    if not required.issubset(files) or sum(name.startswith("before_") for name in files) != 1:
        raise ValueError("Capture manifest is missing the original video, host identity, endpoints or FrameTimeline")
    if (folder / TRACE_CONFIG).read_bytes() != expected_config:
        raise ValueError("Capture used an unexpected FrameTimeline configuration")
    identity = json.loads((folder / HOST).read_text(encoding="utf-8"))
    before = identity["before"]
    if (before != identity["after"] or not identity["serial"] or type(before["pid"]) is not int
            or not 1 < before["pid"] < 1 << 31
            or re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", before["boot_id"]) is None):
        raise ValueError("Capture lacks a single live device boot and Native Shell PID")
    _, pairs = read_frame_clock(folder / "gesture.mp4")
    with (folder / CLOCK).open(newline="", encoding="utf-8") as file:
        clock = [(int(row["frame"]), int(row["video_pts"]), int(row["boot_time_ns"]))
                 for row in csv.DictReader(file)]
    if clock != [(index, pts, ns) for index, (pts, ns) in enumerate(pairs, 1)]:
        raise ValueError("Clock CSV does not match this original MP4")
    return manifest, before["pid"], [ns for _, ns in pairs]


def check_window_owner(presents, pid):
    if any(row.pid != pid or re.fullmatch(
        r"(?:TX - )?com\.longbridge\.nsh\.host/com\.longbridge\.nsh\.DevActivity#[0-9]+", row.layer
    ) is None for row in presents):
        raise ValueError("Timeline contains a different host PID or DevActivity window")


def surface_activity(processor, trace, first, start, end, *, render_stages=False):
    display = "d.surface_frame_token IS NULL"
    if render_stages:
        display = f"({display} OR (d.surface_frame_token = 0 AND d.layer_name IS NULL))"
    layer = first["layer"].replace("'", "''")
    sql = f"""
SELECT DISTINCT s.surface_frame_token, s.display_frame_token, s.ts AS surface_start_ns,
       s.ts + s.dur AS surface_end_ns, e.ts + e.dur AS expected_surface_end_ns,
       d.ts + d.dur AS display_end_ns, s.present_type, s.jank_type
FROM actual_frame_timeline_slice AS s
JOIN process AS p ON p.upid = s.upid
LEFT JOIN expected_frame_timeline_slice AS e ON e.surface_frame_token = s.surface_frame_token AND e.upid = s.upid
LEFT JOIN actual_frame_timeline_slice AS d ON d.display_frame_token = s.display_frame_token
    AND {display} AND d.dur > 0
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, help="A manifest-bound ordinary Sheet capture directory")
    parser.add_argument("--trace-processor", required=True, type=Path)
    parser.add_argument("--after-frame", required=True, type=int)
    parser.add_argument("--before-frame", required=True, type=int)
    parser.add_argument("--association-ms", type=int, default=10)
    args = parser.parse_args()
    try:
        manifest, pid, clock = checked_window(args.capture)
        if not 1 <= args.after_frame < args.before_frame <= len(clock) or args.before_frame != args.after_frame + 1:
            raise ValueError("Select two consecutive original video frames around the gap")
        start, end = clock[args.after_frame - 1], clock[args.before_frame - 1]
        guard = args.association_ms * 1_000_000
        if not 0 < args.association_ms <= 10 or not 0 < guard * 2 < end - start:
            raise ValueError("Recording checkpoints must have a nonempty guarded interval")
        source = query(args.trace_processor, args.capture / TRACE, start, end, guard)
        check_window_owner(source, pid)
        verdict = attribute(source, start, end, guard)
        verdict["overlapping_surface_slices"] = surface_activity(args.trace_processor, args.capture / TRACE,
                                                                 verdict["first"], start, end)
    except (KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError) as error:
        print(json.dumps({"status": "unverified", "reason": str(error)}))
        return 2
    print(json.dumps({"status": "target-layer-presents-observed", "attempt_id": manifest["attempt_id"],
                      "source_sha": manifest["source_sha"], "after_frame": args.after_frame,
                      "before_frame": args.before_frame, "guard_ms": args.association_ms, **verdict}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
