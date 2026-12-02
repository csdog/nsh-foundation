"""Bind one held Windows Sheet close from sealed original capture files."""

import argparse
from base64 import b64encode
import csv
import gzip
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
import sys

from PIL import Image

from run import ARCHIVE_SHA, PATCH_SHA, bind_trial

sys.path.append(str(Path(__file__).resolve().parents[1]))
from animation import TOLERANCE, sheet_pose
from windows_desktop_output import REPORT, controls_in_capture, poll_report
from windows_held_desktop import verify_held_frame
from windows_sheet_desktop_evidence import PoseCrop, pixel_ratio, require, verify_polls


PHASES = ("before", "open", "settled")
OWNER = ("pid", "hwnd", "qpc_hz")
GEOMETRY = ("monitor_id", "monitor", "client")
SEAL = "phase-evidence.json"
INVALID_EVIDENCE = (OSError, ValueError, KeyError, TypeError, IndexError, StopIteration, EOFError, csv.Error)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def locations(root):
    native = root / "renderer-timing"
    trial = root / "presentmon-trials" / "800ms" / "sheet"
    dd_name = read_json(trial / REPORT)["evidence"]
    require(re.fullmatch(r"desktop-output-[a-zA-Z0-9_]+", dd_name), "Invalid Desktop Duplication attempt")
    return native, trial, trial / dd_name


def originals(root):
    native, trial, dd = locations(root)
    layout = read_json(native / "phase-input.json")
    traces = [native / f"sheet-renderer-{int(layout['pid'])}-{int(layout['hwnd'])}-{phase}.csv"
              for phase in ("open", "settled")]
    held = list(root.glob("held-desktop-*"))
    require(len(held) == 1, "Expected exactly one held display attempt")
    paths = [native / name for name in ("report.json", "phase-input.json", "phase-native.json")]
    paths += [root / "native-deadline.json", held[0] / "hold.jsonl", held[0] / "restore.jsonl"]
    paths += traces + [trial / name for name in (REPORT, "present-control.jsonl", "trial-status.json",
                                                 "wgc-boundaries.csv", "closing-pts.csv", "closing-frames.bgra.gz")]
    paths += [trial / f"{phase}{suffix}" for phase in PHASES
              for suffix in (".png", "-window.bgra", "-frame.json", "-captured-client.png")]
    paths += [dd / name for name in ("observer.json", "layout.json", "polls.csv", "sheet.rgb",
                                     "control.rgb", "control.rect")]
    return paths


def seal(root, source):
    require(re.fullmatch(r"[0-9a-f]{40}", source), "Expected a full source commit SHA")
    files = digest_originals(root)
    with (root / SEAL).open("x", encoding="utf-8") as file:
        json.dump({"version": 1, "source": source, "renderer_archive": ARCHIVE_SHA,
                   "renderer_patch": PATCH_SHA, "files": files}, file, indent=2)


def digest_originals(root):
    result = {}
    for path in originals(root):
        relative = path.relative_to(root)
        require(path.resolve() == root.resolve() / relative, "Original evidence is linked outside its recorded path")
        with path.open("rb") as file:
            result[relative.as_posix()] = file_digest(file, "sha256").hexdigest()
    return result


def verify_phase(phase, bound):
    plan = phase["plan"]
    press = bound["close_input"]
    dispatch, period = phase["press_dispatch_qpc"], phase["period_qpc"]
    require(tuple(phase[key] for key in OWNER) == tuple(bound[key] for key in OWNER)
            and all(type(phase[key]) is int and phase[key] > 0 for key in ("root", "node", "press_generation"))
            and type(phase["pointer_id"]) is int and phase["pointer_id"] >= 0,
            "Exclusive native Press owner is unavailable")
    frequency = bound["qpc_hz"]
    require(type(period) is int and max(8, frequency // 360) <= period <= frequency // 30
            and type(dispatch) is int and plan
            and press["press_qpc"][0] <= dispatch <= press["press_qpc"][1],
            "Phase dispatch does not match the original semantic Press")
    rows = phase["wakes"]
    require(2 <= len(rows) <= 48 and phase["wake_columns"] == ["before_qpc", "after_qpc", "hresult"]
            and all(len(row) == 3 and all(type(v) is int for v in row) and 0 < row[0] < row[1] for row in rows)
            and all(a[2] == 0 and a[1] <= b[0] for a, b in zip(rows, rows[1:])),
            "Original wake ledger is absent, malformed or unordered")
    arm, seen, wake = (plan[k] for k in ("arm_qpc", "observed_qpc", "wake_qpc"))
    require(all(type(v) is int for v in (arm, seen, wake))
            and (arm - press["down_qpc"][1]) * 1000 >= 60 * bound["qpc_hz"],
            "Phase armed before the stock 60 ms native hold")
    warm = [b[1] for a, b in zip(rows, rows[1:])
            if a[2] == b[2] == 0 and arm <= b[1] <= arm + 4 * period
            and 3 * period // 4 <= b[1] - a[1] <= 5 * period // 4]
    target = wake + period // 2
    earliest, latest = target - period // 8, target + period // 8
    require(warm and warm[0] == wake and wake <= seen <= wake + period // 8
            and [plan[k] for k in ("target_qpc", "first_qpc", "last_qpc")] == [target, earliest, latest]
            and earliest <= press["up_qpc"][0] <= dispatch <= latest
            and [r[1:] for r in rows if r[1] <= dispatch][-1] == [wake, 0],
            "The first healthy wake was stale, replaced, or outside the actual dispatch window")
    return dispatch, period


def wgc_frames(trial, meta):
    width, height = meta["open"]["width"], meta["open"]["height"]
    x, y, w, h = meta["open"]["crop"]
    require(all(info["width"] == width and info["height"] == height and info["crop"] == [x, y, w, h]
                for info in meta.values()) and min(w, h) > 0 and 0 <= x <= width-w and 0 <= y <= height-h,
            "Original WGC bounds changed")
    stride = width * height * 4
    require(stride <= 128 * 1024 * 1024, "Oversized original WGC geometry")

    def client(raw):
        return Image.frombytes("RGB", (width, height), raw, "raw", "BGRX").crop((x, y, x + w, y + h))

    endpoints = {}
    for phase in PHASES:
        with (trial / f"{phase}-window.bgra").open("rb") as file:
            raw = file.read(stride + 1)
        require(len(raw) == stride, "Incomplete original WGC endpoint")
        image = client(raw)
        with Image.open(trial / f"{phase}.png") as native:
            require(native.size == image.size and pixel_ratio(native.convert("RGB").tobytes(), image.tobytes())
                    <= TOLERANCE["windows"][1], "Original WGC/native endpoint differs")
        with Image.open(trial / f"{phase}-captured-client.png") as cached:
            require(cached.size == image.size and cached.convert("RGB").tobytes() == image.tobytes(),
                    "Derived WGC endpoint does not reproduce its original BGRA")
        endpoints[phase] = raw

    with (trial / "closing-pts.csv").open(newline="", encoding="utf-8") as file:
        rows = [(int(r["frame_100ns"]), int(r["receive_qpc"]), int(r["copied_qpc"]), int(r["raw_index"]))
                for r in csv.DictReader(file)]
    require(2 <= len(rows) <= 512 and 0 < rows[-1][3] < 32 and (rows[-1][3] + 1) * stride <= 128*1024*1024
            and all(a[0] < b[0] and a[2] <= b[1] and b[3] in (a[3], a[3] + 1) for a, b in zip(rows, rows[1:]))
            and all(0 < t * meta["open"]["qpc_hz"] <= recv * 10_000_000 and recv <= copy
                    for t, recv, copy, _ in rows)
            and rows[0] == (meta["open"]["frame_100ns"], meta["open"]["receive_qpc"],
                            meta["open"]["copied_qpc"], 0)
            and rows[-1][:3] == (meta["settled"]["frame_100ns"], meta["settled"]["receive_qpc"],
                                  meta["settled"]["copied_qpc"]),
            "Original WGC frame timestamps are incomplete or not causal")
    frames = []
    previous = None
    with gzip.open(trial / "closing-frames.bgra.gz", "rb") as file:
        for t, _, _, i in rows:
            if i < len(frames):
                continue
            raw = file.read(stride)
            require(len(raw) == stride and raw != previous and (i != 0 or raw == endpoints["open"])
                    and (i != rows[-1][3] or raw == endpoints["settled"]), "Raw WGC frame or boundary differs")
            frames.append((t, client(raw), sha256(raw).hexdigest()))
            previous = raw
        require(not file.read(1), "Unindexed original WGC frame data")
    return frames


def physical(shade, panel, edge, light, dark, white, rest, width):
    return (0.08 < (light - shade) / (light - dark) < 0.94 and edge is not None
            and 2 < edge - rest <= width / 20 and shade < panel < white - 2)


def match_time(presents, sample, frequency, period):
    # Exact cross-products avoid fitting or jitter from 100 ns-to-QPC conversion.
    nearby = [(stamp, rgb) for stamp, rgb in presents
              if abs(sample * frequency - stamp * 10_000_000) * 4 <= period * 10_000_000]
    require(len(nearby) == 1, "Missing or ambiguous Desktop Duplication timestamp for the original WGC frame")
    return nearby[0]


def verify(root, source):
    require(re.fullmatch(r"[0-9a-f]{40}", source), "Expected a full source commit SHA")
    manifest = read_json(root / SEAL)
    require(manifest == {"version": 1, "source": source, "renderer_archive": ARCHIVE_SHA,
                         "renderer_patch": PATCH_SHA, "files": digest_originals(root)},
            "Phase evidence seal or pinned source differs")
    native, trial, dd = locations(root)
    report = read_json(native / "report.json")
    require(report["source"] == source and report["archive_sha256"] == ARCHIVE_SHA
            and report["patch_sha256"] == PATCH_SHA and report["resolved_renderer"] and report["capture_exit"] == 0,
            "Capture build provenance is unavailable")
    deadline = read_json(root / "native-deadline.json")
    require(deadline["status"] == "exited" and deadline["returncode"] == 0 and deadline["cleanup"] == "confirmed",
            "Owned native process did not exit and clean up successfully")
    bound = bind_trial(native, trial, press_receipt=True)
    dispatch, period = verify_phase(read_json(native / "phase-native.json"), bound)
    layout = read_json(dd / "layout.json")
    expected = read_json(native / "phase-input.json")
    meta = {phase: read_json(trial / f"{phase}-frame.json") for phase in PHASES}
    observer = read_json(dd / "observer.json")
    require(expected["source"] == source and all(expected[k] == layout[k] for k in (*OWNER, *GEOMETRY, "adapter_luid"))
            and all(all(info[k] == expected[k] for k in OWNER)
                    and all(info["geometry"][k] == expected[k] for k in GEOMETRY) for info in meta.values())
            and observer["status"] == "desktop-stream" and observer["hresult"] == "0x00000000"
            and all(observer[k] == expected[k] for k in (*OWNER, "adapter_luid"))
            and observer["monitor"] == expected["monitor_id"] and observer["desktop_coordinates"] == expected["monitor"],
            "Raw streams do not use the immutable held output")
    held = next(root.glob("held-desktop-*"))
    hold = [json.loads(line) for line in (held / "hold.jsonl").read_text(encoding="ascii").splitlines()]
    restored, = [json.loads(line) for line in (held / "restore.jsonl").read_text(encoding="ascii").splitlines()]
    require(len(hold) >= 2 and hold[0]["stage"] == "original" and hold[-1]["stage"] == "held"
            and restored["stage"] == "restored"
            and all(record["qpc_hz"] == expected["qpc_hz"] for record in (hold[0], hold[-1], restored))
            and hold[0]["qpc"] < hold[-1]["qpc"] < meta["before"]["receive_qpc"]
            <= meta["settled"]["copied_qpc"] < restored["qpc"],
            "Held display lifecycle does not bracket the original capture")
    geometry = None
    for info in meta.values():
        geometry = verify_held_frame(info, hold[-1], geometry)
    rows = [(phase, (info["pid"], info["hwnd"]), info["frame_100ns"], 0) for phase, info in meta.items()]
    boundaries = [(row["phase"], int(row["marker_observed_qpc_ns"]),
                   int(row["acknowledgement_qpc_ns"]), row["status"]) for row in bound["wgc_host_boundaries"]]
    frequency = expected["qpc_hz"]
    for (_, _, ack, _), info in zip(boundaries, meta.values()):
        require(0 < info["frame_100ns"] * frequency <= info["receive_qpc"] * 10_000_000
                and info["receive_qpc"] <= info["copied_qpc"]
                and info["copied_qpc"] * 1_000_000_000 <= ack * frequency,
                "Original WGC checkpoint is outside its accepted host receipt")
    require(all(a[2] < b[2] for a, b in zip(rows, rows[1:])), "Original WGC endpoints are unordered")
    polls, dd_report = poll_report(dd, layout, trial, rows, boundaries)
    dd_capture = read_json(trial / REPORT)
    require(dd_report["status"] == dd_capture["status"] == "endpoint-matched-raw-roi"
            and dd_report["brackets_wgc_settle_receipt"] and dd_capture["observer"] == observer,
            "Independent Desktop Duplication endpoint proof is missing")
    control_path = trial / "present-control.jsonl"
    colors = controls_in_capture(dd, layout, control_path, polls)
    control_end = json.loads(control_path.read_text(encoding="utf-8").splitlines()[-1])["destroyed_qpc"]
    control_stamps = {sample["present_qpc"] for sample in colors}
    require(control_end < meta["before"]["receive_qpc"] and colors == dd_capture["control_samples"]
            and all(p["accumulated_frames"] == 1 for p in polls if p["present_qpc"] in control_stamps),
            "Original desktop color control was accumulated, late, or inconsistent")

    frames = wgc_frames(trial, meta)
    first, last = frames[0][1], frames[-1][1]
    light, _, _ = sheet_pose(last)
    dark, white, rest = sheet_pose(first)
    require(rest is not None and light - dark >= 32, "Unmeasurable original Sheet pose")
    for i, (stamp, image, digest) in enumerate(frames[1:-1], 1):
        if physical(*sheet_pose(image), light, dark, white, rest, image.width):
            require(dispatch * 10_000_000 < stamp * frequency, "First physical pose predates actual Press")
            break
    else:
        raise ValueError("No first original physical closing pose")

    crop = PoseCrop({"client_screen": expected["client"], "output_screen": expected["monitor"]})
    require(layout["sheet_rects"] == [list(part) for part in crop.rects]
            and layout["sheet_stride"] == crop.bytes, "Independent pose-strip layout differs")
    raw = (dd / "sheet.rgb").read_bytes()
    # The native DD observer is stopped by the accepted WGC settle receipt.
    # Require coverage up to that receipt, retaining the pre-Press guard.
    end_qpc = meta["settled"]["receive_qpc"]
    normalized = []
    for p in polls:
        item = {"start_qpc": p["begin_qpc"], "end_qpc": p["released_qpc"],
                "kind": "pointer-only" if p["kind"] == "pointer" else p["kind"],
                "present_qpc": p["present_qpc"], "accumulated_frames": p["accumulated_frames"]}
        if p["kind"] == "desktop":
            a = p["sheet_index"] * crop.bytes
            item["roi_rgb"] = b64encode(raw[a:a+crop.bytes]).decode("ascii")
        normalized.append(item)
    presents, _ = verify_polls(normalized, dispatch, end_qpc, frequency, crop, guard_after=False)
    dd_stamp, dd_pixels = match_time(presents, stamp, frequency, period)
    require(dispatch < dd_stamp <= end_qpc and physical(*crop.pose(dd_pixels), light, dark, white, rest, image.width)
            and not any(dispatch < t < dd_stamp and physical(
        *crop.pose(pixels), light, dark, white, rest, image.width) for t, pixels in presents),
        "Independent desktop found an earlier pose or did not show the first WGC pose")
    cl, ct, *_ = expected["client"]
    rgb = b"".join(image.crop((l-cl, t-ct, r-cl, b-ct)).tobytes() for l, t, r, b in crop.rects)
    require(pixel_ratio(rgb, dd_pixels) <= TOLERANCE["windows"][1], "First original closing pose differs on desktop")
    return {"status": "first-physical-close-bound", "source": source, "press_qpc": dispatch,
            "first_wgc_raw_index": i, "first_wgc_frame_100ns": stamp, "first_wgc_bgra_sha256": digest,
            "desktop_present_qpc": dd_stamp, "baseline_comparison": "separate; unchanged 0.5% full-client gate"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="Captured sheet directory")
    parser.add_argument("--source", required=True, help="Exact capture source commit")
    args = parser.parse_args()
    try:
        result = verify(args.root, args.source)
    except INVALID_EVIDENCE as error:
        print(json.dumps({"status": "unverified", "reason": str(error)}, indent=2))
        raise SystemExit(2) from None
    print(json.dumps(result, indent=2))
