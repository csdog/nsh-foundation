"""Check UIKit touch chains. A separate recording must prove Home and visual recovery."""

import argparse
import csv
from hashlib import sha256
import io
import json
from math import isfinite
from pathlib import Path
import re

HEADER = (
    "row source tracker touch window scene phase touch_uptime_s ui_event_uptime_s "
    "ca_observed_s x_points y_points"
).split()
RAW_PHASES = {"uikit-began": 0, "uikit-moved": 1, "uikit-ended": 3, "uikit-cancelled": 4}
NSH_ONLY = {"nsh-scroll-takeover", "nsh-tracker-reset"}
IDENTITY = ("tracker", "touch", "window", "scene")


def pointer_value(value):
    if not re.fullmatch(r"0[xX][0-9a-fA-F]+", value):
        raise ValueError(f"Invalid UIKit pointer: {value}")
    return int(value, 16)


def load_trace(data, *, allow_header_only=False):
    lines = data.decode("utf-8").splitlines()
    minimum_lines = 2 if allow_header_only else 3
    if len(lines) < minimum_lines or not data.endswith(b"\n") or any(line.startswith("#") for line in lines[1:]):
        raise ValueError("Trace is empty, incomplete, or truncated")
    header = re.fullmatch(r"# nsh-ios-touch-trace/1 pid=([1-9][0-9]*)", lines[0])
    if not header:
        raise ValueError("Unknown UIKit trace version or PID missing")
    reader = csv.DictReader(lines[1:], delimiter="\t")
    if reader.fieldnames != HEADER:
        raise ValueError("Unknown UIKit trace columns")
    readings = []
    last_observation = float("-inf")
    for sequence, row in enumerate(reader, 1):
        if None in row or any(value is None for value in row.values()) or int(row["row"]) != sequence:
            raise ValueError("UIKit trace row is incomplete or out of sequence")
        source = row["source"]
        if source not in RAW_PHASES and source not in NSH_ONLY:
            raise ValueError(f"Unknown trace source: {source}")
        row["row"] = sequence
        row["phase"] = int(row["phase"])
        if source in RAW_PHASES and RAW_PHASES[source] != row["phase"]:
            raise ValueError(f"UIKit callback and reported phase disagree at row {sequence}")
        for key in IDENTITY:
            row[key] = pointer_value(row[key])
        for key in ("touch_uptime_s", "ui_event_uptime_s", "ca_observed_s", "x_points", "y_points"):
            row[key] = float(row[key])
            needs_finite = key != "ui_event_uptime_s" or source in RAW_PHASES
            if needs_finite and not isfinite(row[key]):
                raise ValueError(f"Invalid {key} at row {sequence}")
        if row["ca_observed_s"] < last_observation:
            raise ValueError("Core Animation observations are not ordered")
        last_observation = row["ca_observed_s"]
        readings.append(row)
    return int(header[1]), readings


def extract(data, terminal, start_rect, maximum_slide, min_move, direction):
    pid, rows = load_trace(data)
    left, top, right, bottom = start_rect
    matches = [row for row in rows if row["source"] == "uikit-began"
               and left <= row["x_points"] <= right and top <= row["y_points"] <= bottom]
    if len(matches) != 1:
        raise ValueError(f"Expected one UIKit touch to begin inside the target, observed {len(matches)}")
    first, = matches
    chain = [row for row in rows if row["touch"] == first["touch"]]
    ident = tuple(first[key] for key in IDENTITY)
    if not all(ident) or any(tuple(row[key] for key in IDENTITY) != ident for row in chain):
        raise ValueError("UIKit touch changed tracker, window or scene, or omitted identity")
    if len(chain) < 3 or chain[0] != first or chain[-1]["source"] != terminal:
        raise ValueError(f"UIKit chain did not end with {terminal}")
    if any(row["source"] != "uikit-moved" for row in chain[1:-1]):
        raise ValueError("UIKit chain included a take-over, reset, or extra terminal before completion")
    for key in ("touch_uptime_s", "ui_event_uptime_s"):
        if chain[0][key] < 0 or any(a[key] > b[key] for a, b in zip(chain, chain[1:])):
            raise ValueError(f"UIKit chain {key} is not ordered")
    positions = [(row["x_points"] - first["x_points"], row["y_points"] - first["y_points"])
                 for row in chain[1:-1]]
    if max(abs(x) for x, _ in positions) >= maximum_slide:
        raise ValueError("Tracked Carousel movement reached its configured half page")
    sign = -1 if direction == "left" else 1
    if not any(x * sign >= min_move and abs(x) > abs(y) for x, y in positions):
        raise ValueError(f"UIKit chain did not contain a horizontal Carousel drag to the {direction}")
    return {"pid": pid, "sha256": sha256(data).hexdigest(), "identity": dict(zip(IDENTITY, map(hex, ident))),
            "rows": [row["row"] for row in chain], "terminal": terminal, "direction": direction,
            "start_points": [first["x_points"], first["y_points"]],
            "ca_observed_s": [row["ca_observed_s"] for row in (first, chain[-2], chain[-1])],
            "peak_x_points": max(x * sign for x, _ in positions)}


def verify_scene(data, interruption):
    lines = data.decode("utf-8").splitlines()
    expected_header = f"# nsh-ios-scene-trace/1 pid={interruption['pid']}"
    if (len(lines) < 6 or not data.endswith(b"\n") or lines[0] != expected_header
            or lines[1] != "event\twindow\tscene\tca_observed_s"):
        raise ValueError("Expected a complete scene trace from the interruption process")
    events, times = [], []
    expected_window = pointer_value(interruption["identity"]["window"])
    expected_scene = pointer_value(interruption["identity"]["scene"])
    for line in lines[2:]:
        event, window, scene, observed = line.split("\t")
        identities = pointer_value(window), pointer_value(scene)
        if not all(identities) or identities != (expected_window, expected_scene):
            raise ValueError("Scene lifecycle changed the window or scene from the raw touch trace")
        events.append(event)
        times.append(float(observed))
    expected_cycle = ["willDeactivate", "didEnterBackground", "didActivate"]
    if events[:-3] not in (["window-attached"], ["window-attached", "didActivate"]) or events[-3:] != expected_cycle:
        raise ValueError("Expected one background and resume cycle on the original window")
    if not all(isfinite(t) and t >= 0 for t in times) or any(a >= b for a, b in zip(times, times[1:])):
        raise ValueError("Scene observations are not ordered on the same Core Animation clock")
    began, moved, cancelled = interruption["ca_observed_s"]
    if not (times[0] <= began <= moved <= times[-3] and moved <= cancelled <= times[-1]):
        raise ValueError("UIKit movement or cancellation falls outside the matched scene cycle")
    return {"sha256": sha256(data).hexdigest(), "events": dict(zip(expected_cycle, times[-3:]))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lift", type=Path, required=True)
    parser.add_argument("--interruption", type=Path, required=True)
    parser.add_argument("--scene", type=Path, help="Original scene trace from the interruption process")
    parser.add_argument("--start-rect", type=float, nargs=4, required=True, metavar=("LEFT", "TOP", "RIGHT", "BOTTOM"))
    parser.add_argument("--minimum-move", type=float, default=4)
    parser.add_argument("--half-page", type=float, required=True)
    parser.add_argument("--direction", choices=("left", "right"), default="left")
    args = parser.parse_args()
    left, top, right, bottom = args.start_rect
    if (not all(map(isfinite, (left, top, right, bottom, args.minimum_move, args.half_page)))
            or not (left < right and top < bottom and 0 < args.minimum_move < args.half_page)):
        parser.error("Give a positive start rectangle and ordered Carousel movement limits")
    try:
        lift, interruption = args.lift.read_bytes(), args.interruption.read_bytes()
        if lift == interruption:
            raise ValueError("Ordinary lift and interruption inputs must be independently captured")
        verdict = {key: extract(data, terminal, args.start_rect, args.half_page, args.minimum_move, args.direction)
                   for key, data, terminal in (("lift", lift, "uikit-ended"), ("interruption", interruption, "uikit-cancelled"))}
        if any(abs(a - b) > 2 for a, b in zip(verdict["lift"]["start_points"], verdict["interruption"]["start_points"])):
            raise ValueError("Lift and interruption use different Carousel start positions")
        if args.scene:
            verdict["scene_lifecycle"] = verify_scene(args.scene.read_bytes(), verdict["interruption"])
    except (OSError, ValueError) as error:
        print(json.dumps({"status": "unverified", "reason": str(error)}))
        return 2
    print(json.dumps({"status": "uikit-callbacks-observed", "home_and_visual_recovery": "unverified", **verdict}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
