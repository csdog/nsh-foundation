"""Collect and audit independent DXGI output for one already-owned Sheet window."""

import csv
import gzip
from hashlib import file_digest
import json
from pathlib import Path
import shutil
import subprocess
import time

from PIL import Image, ImageChops

from animation import TOLERANCE, sheet_pose


SIZE = (1028, 749)
CONTROL_SIZE = (16, 16)
PHASES = ("before", "open", "settled")
CONTROL_COLORS = ((51, 76, 204), (204, 76, 51))
POLL_FIELDS = ("begin_qpc", "acquired_qpc", "released_qpc", "kind", "present_qpc",
               "accumulated_frames", "client_index", "control_index")


def sha(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def verified_polls(path):
    with path.open(newline="", encoding="ascii") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != list(POLL_FIELDS):
            raise ValueError("Desktop Duplication poll fields changed")
        polls = []
        last_release = last_present = 0
        last_client_index = last_control_index = -1
        control_ended = False
        for row in reader:
            if set(row) != set(POLL_FIELDS) or any(value is None for value in row.values()) or len(polls) == 3500:
                raise ValueError("Invalid or oversized Desktop Duplication poll trace")
            row = {key: value if key == "kind" else int(value) for key, value in row.items()}
            begin, acquired, released, kind, present, count, client, control = row.values()
            if not 0 < begin <= acquired <= released or begin < last_release:
                raise ValueError("Desktop Duplication poll times are unordered")
            if kind == "desktop":
                if (not last_present < present <= acquired or count < 1 or not 0 <= client < 48
                        or client not in (last_client_index, last_client_index + 1)
                        or not -1 <= control < 64 or (control >= 0 and (
                            control_ended or control not in (last_control_index, last_control_index + 1)))):
                    raise ValueError("Desktop Duplication frame provenance is incomplete")
                last_present, last_client_index = present, client
                if control >= 0:
                    last_control_index = control
                else:
                    control_ended = True
            elif kind not in ("pointer", "timeout") or (present, count, client, control) != (0, 0, -1, -1):
                raise ValueError("Non-image poll contains a Desktop Duplication frame")
            polls.append(row)
            last_release = released
        if last_client_index < 0 or last_control_index < 0 or not control_ended:
            raise ValueError("Desktop capture or independent calibration is missing")
        return polls, last_client_index + 1, last_control_index + 1


def images(path, count, size):
    stride = size[0] * size[1] * 4
    opener = gzip.open if path.suffix == ".gz" else Path.open
    archive = path.suffix == ".gz"
    # Gzip.open and Path.open accept a binary mode and a Path source.
    with opener(path, "rb") as stream:
        if not archive and path.stat().st_size != count * stride:
            raise ValueError("Original packed frame count differs from the poll stream")
        for _ in range(count):
            raw = stream.read(stride)
            if len(raw) != stride:
                raise ValueError("Original packed frame is truncated")
            yield Image.frombytes("RGB", size, raw, "raw", "BGRX")
        if stream.read(1):
            raise ValueError("Original frame stream has unreferenced trailing bytes")


def validate_control(path, layout, rows, control_images, wgc_before):
    entries = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    if len(entries) != 19:
        raise ValueError("Expected sixteen independent DXGI calibration presents")
    header, control, *calls, shutdown = entries
    geometry = header["target_geometry"]
    if ((header["target_pid"], header["target_hwnd"], header["qpc_hz"])
            != (layout["pid"], layout["hwnd"], layout["qpc_hz"])
            or any(geometry[key] != layout[key] for key in ("monitor", "monitor_id", "client"))
            or geometry["foreground"] != layout["hwnd"] or control["control_bounds"] != layout["control"]
            or control["hwnd"] <= 0 or control["pid"] <= 0
            or control["hwnd"] == layout["hwnd"] or control["pid"] == layout["pid"]):
        raise ValueError("Calibration device or window geometry disagrees with the independent observer")
    x, y, r, b = layout["control"]
    left, top, right, bottom = layout["client"]
    if (r - x, b - y) != CONTROL_SIZE or (x < right and r > left and y < bottom and b > top):
        raise ValueError("Calibration patch is not disjoint from the captured app client")
    destroyed = shutdown["destroyed_qpc"]
    bounds = [(call["before_qpc"], call["after_qpc"]) for call in calls]
    if (not rows[0]["begin_qpc"] < bounds[0][0] or not destroyed < wgc_before
            or any(call["hresult"] != 0 for call in calls)
            or any(not 0 < a < b < destroyed for a, b in bounds)
            or any(b >= c for (_, b), (c, _) in zip(bounds, bounds[1:]))):
        raise ValueError("Calibration calls did not precede the first WGC checkpoint")
    found = []
    for row in rows:
        stamp = row["present_qpc"]
        index = row["control_index"]
        if index < 0 or not bounds[0][0] <= stamp < destroyed:
            continue
        sample = control_images[index].tobytes()
        for color in CONTROL_COLORS:
            if all(abs(value - color[i % 3]) <= 8 for i, value in enumerate(sample)):
                if not found or color != found[-1]["rgb"]:
                    found.append({"qpc": stamp, "raw_index": index, "rgb": color})
                break
    if len(found) < 4:
        raise ValueError("Desktop Duplication did not observe at least three independent calibration color changes")
    return destroyed, found


def difference(actual, reference):
    if actual.size != reference.size:
        raise ValueError("Desktop capture has an inconsistent client size")
    red, green, blue = ImageChops.difference(actual, reference).split()
    channel_max = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    rgb_limit, _ = TOLERANCE["windows"]
    return sum(channel_max.histogram()[rgb_limit + 1:]) / (actual.width * actual.height)


def bounds(folder, identities):
    with (folder / "wgc-boundaries.csv").open(newline="", encoding="ascii") as stream:
        receipts = list(csv.DictReader(stream))
    if len(receipts) != len(PHASES):
        raise ValueError("Missing native WGC owner acknowledgements")
    stamps = []
    last = 0
    for receipt, info, phase in zip(receipts, identities, PHASES):
        observed, ack, pid, hwnd = (
            int(receipt[key]) for key in ("marker_observed_qpc_ns", "acknowledgement_qpc_ns", "owned_pid", "owned_hwnd"))
        if (receipt["phase"], receipt["status"], pid, hwnd) != (phase, "captured", info["pid"], info["hwnd"]):
            raise ValueError("WGC replay owner differs from the native receipt")
        copied_ns = info["copied_qpc"] * 1_000_000_000 // info["qpc_hz"]
        if not last < observed <= ack or not 0 < copied_ns <= ack:
            raise ValueError("Invalid native owner receipt QPC")
        stamps.append(ack * info["qpc_hz"] // 1_000_000_000)
        last = ack
    return stamps


def observed_poses(frames, opened, closed):
    light, _, _ = sheet_pose(closed)
    dark, white, full_edge = sheet_pose(opened)
    if full_edge is None or light - dark < 32:
        raise ValueError("The verified endpoints do not form an open and closed Sheet")
    poses = []
    for frame in frames:
        shade, panel, edge = sheet_pose(frame)
        progress = (light - shade) / (light - dark)
        eligible = (0.08 < progress < 0.94 and edge is not None and 2 < edge - full_edge <= frame.width / 20
                    and shade < panel < white - 2)
        poses.append((progress, edge, eligible))
    return poses


def wgc_phase(folder, phase, first, last, qpf):
    start, end = ("before", "open") if phase == "opening" else ("open", "settled")
    with (folder / f"{phase}-pts.csv").open(newline="", encoding="ascii") as stream:
        rows = [{key: int(value) for key, value in row.items()} for row in csv.DictReader(stream)]
    if (not 2 <= len(rows) <= 2000
            or rows[0]["frame_100ns"] != first["frame_100ns"]
            or rows[-1]["frame_100ns"] != last["frame_100ns"]
            or rows[0]["raw_index"] != 0 or not 1 <= rows[-1]["raw_index"] < 32
            or any(a["frame_100ns"] >= b["frame_100ns"] or b["raw_index"] not in (
                a["raw_index"], a["raw_index"] + 1) for a, b in zip(rows, rows[1:]))):
        raise ValueError(f"Invalid original WGC {phase} boundaries or frame order")
    archive = folder / f"{phase}-frames.bgra"
    packed = archive if archive.is_file() else archive.with_suffix(".bgra.gz")
    size = first["width"], first["height"]
    x, y, w, h = first["crop"]
    if (size != (last["width"], last["height"]) or first["crop"] != last["crop"]
            or min(x, y) < 0 or size[0] > 2048 or size[1] > 1200
            or x + w > size[0] or y + h > size[1] or (w, h) != SIZE):
        raise ValueError("WGC raw compositor geometry changed in the captured cycle")
    count = rows[-1]["raw_index"] + 1
    decoded = list(images(packed, count, size))
    for frame, boundary in ((decoded[0], start), (decoded[-1], end)):
        raw = (folder / f"{boundary}-window.bgra").read_bytes()
        if len(raw) != size[0] * size[1] * 4:
            raise ValueError("Original WGC endpoint has the wrong length")
        original = Image.frombytes("RGB", size, raw, "raw", "BGRX")
        if ImageChops.difference(frame, original).getbbox() is not None:
            raise ValueError("Original WGC stream does not reproduce its exact endpoint")
    distinct_qpc = {}
    for row in rows:
        distinct_qpc.setdefault(row["raw_index"], row["frame_100ns"] * qpf // 10_000_000)
    return [frame.crop((x, y, x + w, y + h)) for frame in decoded], distinct_qpc


def phase_report(folder, phase, frames, polls, ep, identities, stamps, qpf):
    opening = phase == "opening"
    ix = 0 if opening else 1
    start, end = stamps[ix], identities[ix + 1]["receive_qpc"]
    scoped = [row for row in polls if row["released_qpc"] >= start and row["begin_qpc"] <= end]
    if not scoped or not scoped[0]["begin_qpc"] <= start < end <= scoped[-1]["released_qpc"]:
        raise ValueError(f"Independent observer did not bracket {phase} input and endpoint")
    polls_inside = [row for row in scoped if row["kind"] == "desktop" and start <= row["present_qpc"] <= end]
    largest_idle = max((b["begin_qpc"] - a["released_qpc"] for a, b in zip(scoped, scoped[1:])), default=0)
    largest_poll = max(row["released_qpc"] - row["begin_qpc"] for row in scoped)
    accumulation = [row["present_qpc"] for row in polls_inside if row["accumulated_frames"] != 1]
    continuous = largest_idle * 1000 <= 5 * qpf and largest_poll * 1000 <= 20 * qpf and not accumulation
    wgc, wgc_qpc = wgc_phase(folder, phase, identities[ix], identities[ix + 1], qpf)
    wgc_poses = observed_poses(wgc, ep["open"], ep["before"])
    wgc_eligible = [i for i, (_, _, ok) in enumerate(wgc_poses) if ok]
    desktop_poses = observed_poses(frames, ep["open"], ep["before"])
    eligible = {}
    _, tolerance = TOLERANCE["windows"]
    for row in polls_inside:
        index = row["client_index"]
        progress, edge, ok = desktop_poses[index]
        if not ok or index in eligible:
            continue
        stamp = row["present_qpc"]
        # Retain full frame identity and surrounding timing. A positive sample
        # is diagnostic even if a different interval suffered accumulation.
        equivalent = [i for i, frame in enumerate(wgc) if difference(frames[index], frame) <= tolerance]
        eligible[index] = {"index": index, "present_qpc": stamp, "progress": progress,
                           "panel_edge": edge, "nearest_wgc_ms": min(
                               abs(t - stamp) * 1000 / qpf for t in wgc_qpc.values()),
                           "wgc_pixel_matches": equivalent}
    return {
        "input_ack_and_endpoint_qpc": [start, end],
        "desktop_presentations": [
            {"qpc": row["present_qpc"], "raw_index": row["client_index"],
             "accumulated_frames": row["accumulated_frames"]}
            for row in polls_inside
        ],
        "desktop_distinct_poses": [{"raw_index": i, "progress": desktop_poses[i][0],
                                    "panel_edge": desktop_poses[i][1]}
                                   for i in sorted({row["client_index"] for row in polls_inside})],
        "wgc_distinct_poses": [{"raw_index": i, "qpc": wgc_qpc[i], "progress": progress, "panel_edge": edge}
                               for i, (progress, edge, _) in enumerate(wgc_poses)],
        "polls_continuous": continuous,
        "largest_poll_idle_ms": largest_idle * 1000 / qpf,
        "largest_acquire_release_ms": largest_poll * 1000 / qpf,
        "desktop_accumulation_qpc": accumulation,
        "desktop_full_frame_eligible": list(eligible.values()),
        "wgc_full_frame_eligible": wgc_eligible,
    }


def audit_capture(folder, owner, packed=None):
    desktop = folder / "desktop-duplication"
    layout = read_json(desktop / "layout.json")
    original = read_json(desktop / "observer.json")
    if original != {"status": "desktop-stream"}:
        raise ValueError("Desktop Duplication did not return a complete stream")
    identities = [read_json(folder / f"{phase}-frame.json") for phase in PHASES]
    names = ("pid", "hwnd", "qpc_hz")
    geometry = ("monitor_id", "monitor", "client")
    if (owner != (layout["pid"], layout["hwnd"]) or not all(type(layout[k]) is int and layout[k] > 0 for k in names)
            or layout["poll_timeout_ms"] != 5 or layout["monitor"] != [0, 0, 1440, 900]
            or any(any(info[k] != layout[k] for k in names) or any(info["geometry"][k] != layout[k] for k in geometry)
                   or info["geometry"]["foreground"] != layout["hwnd"] or info["dpi"] != 96 for info in identities)):
        raise ValueError("Desktop observer, WGC and native target owners, geometry, or clocks differ")
    qpf = layout["qpc_hz"]
    stamps = bounds(folder, identities)
    polls, clients, controls = verified_polls(desktop / "polls.csv")
    frames = list(images(packed or desktop / "client.bgra", clients, SIZE))
    calibration = list(images(desktop / "control.bgra", controls, CONTROL_SIZE))
    destroyed, control = validate_control(desktop / "present-control.jsonl", layout, polls, calibration,
                                          identities[0]["receive_qpc"])
    endpoint_frames, endpoints = {}, {}
    _, tolerance = TOLERANCE["windows"]
    for phase, info in zip(PHASES, identities):
        received = info["receive_qpc"]
        accepted = next((row for row in reversed(polls)
                         if row["kind"] == "desktop" and row["present_qpc"] <= received), None)
        # A static desktop need not present another frame when the calibration
        # window is removed. The control lies outside this entire owned client.
        # Its verified live original remains usable when it has the same pixels
        # and the independent observer kept polling across the named boundary.
        lower_bound = control[0]["qpc"] if phase == "before" else destroyed
        if (accepted is None or accepted["present_qpc"] < lower_bound or received <= destroyed
                or not polls[0]["begin_qpc"] <= received <= polls[-1]["released_qpc"]):
            raise ValueError(f"Independent observer has no original present at {phase}")
        calibrated_sample = accepted["present_qpc"] < destroyed
        if calibrated_sample:
            intervening = [row for row in polls if row["released_qpc"] >= accepted["released_qpc"]
                           and row["begin_qpc"] <= received]
            if (any(row["released_qpc"] - row["begin_qpc"] > qpf // 50 for row in intervening)
                    or any(b["begin_qpc"] - a["released_qpc"] > qpf // 200
                           for a, b in zip(intervening, intervening[1:]))):
                raise ValueError("Desktop poll coverage was interrupted before the static WGC checkpoint")
        independent = frames[accepted["client_index"]]
        with Image.open(folder / f"{phase}-captured-client.png") as image:
            endpoint_frames[phase] = image.convert("RGB")
        with Image.open(folder / f"{phase}.png") as native:
            dd_to_native = difference(independent, native.convert("RGB"))
        dd_to_wgc = difference(independent, endpoint_frames[phase])
        if max(dd_to_native, dd_to_wgc) > tolerance:
            raise ValueError(f"Independently acquired full client differs at {phase}")
        endpoints[phase] = {"client_index": accepted["client_index"], "present_qpc": accepted["present_qpc"],
                            "sampled_during_disjoint_calibration": calibrated_sample,
                            "fraction_changed_vs_native": dd_to_native, "fraction_changed_vs_wgc": dd_to_wgc}
    return {"owner": list(owner), "qpc_hz": qpf,
            "calibration": {"destroyed_qpc": destroyed, "observed_colors": control}, "endpoints": endpoints,
            "phases": {phase: phase_report(folder, phase, frames, polls, endpoint_frames, identities, stamps, qpf)
                       for phase in ("opening", "closing")}}


class OwnedDesktop:
    def __init__(self, folder, probe, executable, owner):
        self.parent = folder
        self.folder = folder / "desktop-duplication"
        self.folder.mkdir()
        self.executable = executable
        self.probe = probe
        self.owner = owner
        self.process = None
        self.report = {"status": "unverified"}

    def command(self, tool, *arguments):
        pid, hwnd = self.owner
        return [str(tool), *arguments, str(hwnd), str(pid)]

    def start(self):
        with (self.folder / "observer.json").open("wb") as output, (self.folder / "observer.log").open("wb") as log:
            self.process = subprocess.Popen([*self.command(self.executable), str(self.folder)],
                                            stdin=subprocess.DEVNULL, stdout=output, stderr=log)
        ready = self.folder / "layout.json"
        deadline = time.monotonic() + 3
        while not ready.is_file():
            if self.process.poll() is not None or time.monotonic() >= deadline:
                raise ValueError("Owned Desktop Duplication observer did not publish a ready layout")
            time.sleep(0.01)
        layout = read_json(ready)
        if self.owner != (layout["pid"], layout["hwnd"]):
            raise ValueError("Desktop observer selected a different process or window")
        with (self.folder / "control.log").open("wb") as log:
            subprocess.run([*self.command(self.probe, "--owned-present-control"),
                            str(self.folder / "present-control.jsonl")],
                           stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, timeout=4, check=True)
        (self.folder / "calibrated").touch()

    def stop(self):
        if self.process is None:
            return
        (self.folder / "stop").touch()
        try:
            code = self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=3)
            raise ValueError("Owned Desktop Duplication observer exceeded its stop deadline")
        if code != 0:
            raise ValueError(f"Owned Desktop Duplication observer exited {code}")

    def finish(self, capture_complete):
        try:
            self.stop()
            if capture_complete:
                self.report.update(audit_capture(self.parent, self.owner))
                self.report["status"] = "verified-independent-originals"
        except (ValueError, KeyError, OSError, csv.Error, subprocess.SubprocessError) as error:
            self.report["reason"] = str(error)
        finally:
            original = self.folder / "client.bgra"
            if original.is_file() and original.stat().st_size:
                packed = original.with_suffix(".bgra.gz")
                with original.open("rb") as source, gzip.open(packed, "xb", compresslevel=3) as archive:
                    shutil.copyfileobj(source, archive)
                self.report["original_client_sha256"] = sha(original)
                self.report["packed_client_sha256"] = sha(packed)
                original.unlink()
            (self.folder / "report.json").write_text(json.dumps(self.report, indent=2) + "\n", encoding="utf-8")
        return self.report["status"] == "verified-independent-originals"
