"""Report same-window Windows Sheet renderer, submit, and capture timings offline."""

import argparse
import json
from math import isfinite
from pathlib import Path
import re
from statistics import median
import sys

from run import ARCHIVE_SHA, bind_trial, parse_trace

sys.path.append(str(Path(__file__).resolve().parents[1]))
import windows_presentmon as pm


PHASES = ("before", "open", "settled")
TRIALS = ("800ms", "800-repeat")


def csv_rows(path, columns, limit):
    if not 0 < path.stat().st_size <= 2 * 1024 * 1024:
        raise ValueError(f"{path.name} exceeds its byte budget")
    rows = pm.read_rows(path, set(columns.split()))
    if not 0 < len(rows) <= limit:
        raise ValueError(f"{path.name} exceeds its row budget or has no rows")
    return rows


def log_data(folder, name):
    path = folder / name
    if not 0 < path.stat().st_size <= 32 * 1024:
        raise ValueError(f"{name} exceeds its byte budget")
    return json.loads(path.read_bytes())


def submit_rows(folder, bound, endpoints):
    log = log_data(folder, "presentmon-correlation.json")
    pid, hwnd, rate = key = tuple(bound[name] for name in ("pid", "hwnd", "qpc_hz"))
    if (tuple(log[name] for name in ("pid", "hwnd", "qpc_hz")) != key
            or log["version"] != pm.VERSION or log["expected_sha256"] != pm.SHA256
            or log["mode"] != "submit" or log["status"] != "submissions-observed"
            or log["etw_reported_loss"] or log["control"]["status"] != "verified"):
        raise ValueError("PresentMon submit evidence lacks the matching owner, clock or positive control")
    source = csv_rows(folder / "presentmon.csv", """ProcessID SwapChainAddress Runtime SyncInterval
                      Dropped Application QPCTime msInPresentAPI""", 4096)
    control = folder / "present-control.jsonl"
    if not 0 < control.stat().st_size <= 32 * 1024:
        raise ValueError("PresentMon control exceeds its byte budget")
    if pm.match_control(folder, source, endpoints[0], log["launch_qpc_ns"], "submit") != log["control"]:
        raise ValueError("Raw PresentMon control does not match its accepted receipt")
    start_ms, end_ms = [endpoint["receive_qpc"] * 1000 / rate for endpoint in (endpoints[0], endpoints[-1])]
    app, chain, presents = pm.owner_presents(source, pid, rate, start_ms, end_ms, "submit")
    if (app, chain) != (log["application"], log["swap_chain"]):
        raise ValueError(f"Raw PresentMon submissions disagree on the app or swap chain for HWND {hwnd}")
    durations = {int(row["QPCTime"]): float(row["msInPresentAPI"]) for row in source
                 if int(row["ProcessID"]) == pid and row["SwapChainAddress"] == chain}
    submits = [(ticks, ms, durations[ticks]) for ticks, ms, _, dropped in presents if not dropped]
    if (any(not isfinite(duration) or duration < 0 for _, _, duration in submits)
            or any(left[0] >= right[0] for left, right in zip(submits, submits[1:]))):
        raise ValueError("Raw PresentMon submissions have invalid clocks or timing")
    return submits


def wgc_samples(folder, phase, a, b, rate):
    path = folder / f"{phase}-pts.csv"
    if not path.is_file():
        return []
    rows = csv_rows(path, "frame_100ns raw_index receive_qpc", 512)
    samples = [(int(row["frame_100ns"]), int(row["receive_qpc"]), int(row["raw_index"])) for row in rows]
    if (len(samples) < 2 or samples[0] != (a["frame_100ns"], a["receive_qpc"], 0)
            or samples[-1][:2] != (b["frame_100ns"], b["receive_qpc"])
            or samples[-1][2] >= 32 or any(t2 <= t1 or i2 not in (i1, i1 + 1)
                                          for (t1, _, i1), (t2, _, i2) in zip(samples, samples[1:]))
            or any(not -pm.MARGIN_MS <= qpc * 1000 / rate - stamp / 10_000 <= 250
                   for stamp, qpc, _ in samples)):
        raise ValueError(f"Invalid WGC {phase} original samples or endpoint brackets")
    return [(stamp / 10_000, index) for stamp, _, index in samples]


def desktop_samples(folder, endpoint):
    if not (folder / "desktop-duplication-stream.json").is_file():
        return []
    proof = log_data(folder, "desktop-duplication-stream.json")
    receipt = proof["observer"]
    name = proof["evidence"]
    directory = folder / name
    if (directory.name != name or not name.startswith("desktop-output-") or directory.is_symlink()
            or proof["status"] != "endpoint-matched-raw-roi"):
        raise ValueError("Desktop Duplication timing lacks an endpoint-matched ROI")
    layout = log_data(directory, "layout.json")
    keys = ("pid", "hwnd", "qpc_hz")
    key = tuple(endpoint[name] for name in keys)
    geom = endpoint["geometry"]
    if (tuple(layout[name] for name in keys) != key or tuple(receipt[name] for name in keys) != key
            or layout["client"] != geom["client"] or layout["monitor"] != geom["monitor"]
            or layout["monitor_id"] != geom["monitor_id"] or layout["poll_timeout_ms"] != 5
            or layout["adapter_luid"] != receipt["adapter_luid"] or receipt["monitor"] != layout["monitor_id"]
            or len(proof["control_samples"]) < 3):
        raise ValueError("Desktop Duplication ROI does not identify the same output and capture clock")
    polls = csv_rows(directory / "polls.csv", "kind present_qpc accumulated_frames sheet_index", 3500)
    rows = [(int(row["present_qpc"]), int(row["sheet_index"]), int(row["accumulated_frames"]))
            for row in polls if row["kind"] == "desktop"]
    if (not rows or any(stamp <= 0 or not 0 <= index < 96 or count < 1 for stamp, index, count in rows)
            or any(left[0] >= right[0] or right[1] not in (left[1], left[1] + 1)
                   for left, right in zip(rows, rows[1:]))):
        raise ValueError("Desktop Duplication frame times, retained indices or accumulation are invalid")
    return [(stamp * 1000 / endpoint["qpc_hz"], index, count) for stamp, index, count in rows]


def distributions(stages, rate):
    values = {}
    for name, begin, end in stages:
        values.setdefault(name, []).append((end - begin) * 1000 / rate)
    return {name: {"count": len(times), "median_ms": round(median(times), 6), "max_ms": round(max(times), 6)}
            for name, times in sorted(values.items())}


def phase_timing(stages, submits, rate, begin, end, wgc, desktop):
    if wgc:
        distinct = [(stamp, index) for i, (stamp, index) in enumerate(wgc)
                    if i and index != wgc[i - 1][1]]
        if distinct:
            begin = max(begin, distinct[0][0] - pm.MARGIN_MS)
            end = min(end, distinct[-1][0] + pm.MARGIN_MS)
    ms = lambda ticks: ticks * 1000 / rate
    native_presents = [(left, right) for name, left, right in stages if name == "present"]
    joins = []
    for qpc, stamp, duration in submits:
        if not begin <= stamp <= end:
            continue
        match = [(left, right) for left, right in native_presents if left <= qpc <= right]
        if len(match) != 1 or abs(ms(match[0][1] - match[0][0]) - duration) > 1:
            raise ValueError("A targeted PresentMon submission lacks a matching native Present interval")
        left, right = match[0]
        joins.append({"native_begin_qpc": left, "native_end_qpc": right, "submit_qpc": qpc,
                      "native_ms": round(ms(right - left), 6), "etw_ms_in_present_api": duration,
                      "entry_delta_ms": round(ms(qpc - left), 6)})
    if not joins:
        raise ValueError("No matched native Present and ETW submit in the measured phase")
    first, last = joins[0]["native_begin_qpc"], joins[-1]["native_end_qpc"]
    active = [row for row in stages if ms(row[2]) >= begin and ms(row[1]) <= end]
    gap = None
    # Exclude static screenshots and the long hold. Retain original duplicates
    # so a sampled yet unchanged frame cannot masquerade as a capture outage.
    if wgc and distinct:
        active_wgc = [row for row in wgc[1:] if begin <= row[0] <= distinct[-1][0]]
        if len(active_wgc) > 1:
            left, right = max(zip(active_wgc, active_wgc[1:]), key=lambda pair: pair[1][0] - pair[0][0])
            gap = {"left_wgc": left, "right_wgc": right, "duration_ms": round(right[0] - left[0], 6),
                   "overlapping_native_present_qpc": [
                       [a, b] for a, b in native_presents if ms(a) < right[0] and left[0] < ms(b)],
                   "desktop_poses_near_gap": [
                       row for row in desktop if left[0] - pm.MARGIN_MS <= row[0] <= right[0] + pm.MARGIN_MS]
                   if desktop else None}
    return {"joined_present_span_qpc": [first, last], "stage_distributions": distributions(active, rate),
            "matched_submissions": joins, "wgc_samples": wgc or None, "largest_active_wgc_sample_gap": gap,
            "desktop_poses": [row for row in desktop if begin <= row[0] <= end] if desktop else None}


def trial_timing(archives, folder):
    bound = bind_trial(archives, folder)
    rate = bound["qpc_hz"]
    _, stages = parse_trace(archives / bound["traces"]["settled"])
    endpoints = [log_data(folder, f"{phase}-frame.json") for phase in PHASES]
    submits = submit_rows(folder, bound, endpoints)
    desktop = desktop_samples(folder, endpoints[0])
    a, b, c = [stamp * 1000 / rate for stamp in bound["native_checkpoint_qpc"]]
    phases = {}
    for phase, start, end, left, right in (
            ("opening", a, b, endpoints[0], endpoints[1]), ("closing", b, c, endpoints[1], endpoints[2])):
        wgc = wgc_samples(folder, phase, left, right, rate)
        phases[phase] = phase_timing(stages, submits, rate, start, end, wgc, desktop)
    return {**bound, "phase_timing": phases}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="Existing unzipped artifact root containing sheet/")
    args = parser.parse_args()
    sheet = args.root / "sheet"
    archives = sheet / "renderer-timing"
    receipt = log_data(archives, "report.json")
    if (not re.fullmatch(r"[0-9a-f]{40}", receipt["source"]) or receipt["archive_sha256"] != ARCHIVE_SHA
            or not re.fullmatch(r"[0-9a-f]{64}", receipt["patch_sha256"])):
        raise ValueError("Unexpected Windows renderer timing source or archive provenance")
    report = {"source": receipt["source"], "render_scope": "same owner and host markers",
              "etw_scope": "submit-only; no inference of display or approval",
              "desktop_scope": "original Desktop Duplication ROI timestamps when available", "trials": {}}
    for trial in TRIALS:
        try:
            report["trials"][trial] = trial_timing(archives, sheet / "presentmon-trials" / trial / "sheet")
        except (OSError, ValueError, KeyError) as error:
            report["trials"][trial] = {"status": "unverified", "reason": str(error)}
    print(json.dumps(report, indent=2))
    return int(any(item["status"] == "unverified" for item in report["trials"].values()))


if __name__ == "__main__":
    sys.exit(main())
