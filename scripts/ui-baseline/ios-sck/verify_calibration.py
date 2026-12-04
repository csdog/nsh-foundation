"""Verify a bounded ScreenCaptureKit calibration archive, never Carousel evidence."""

import argparse
from fractions import Fraction
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import plistlib
import re
from xml.parsers.expat import ExpatError

from PIL import Image


BUNDLE = "com.apple.iphonesimulator"
DEVICE = "iPhone 16 Pro Max"
DEVICE_TYPE = "com.apple.CoreSimulator.SimDeviceType.iPhone-16-Pro-Max"
RUNTIME = "com.apple.CoreSimulator.SimRuntime.iOS-26-2"
SHUTDOWN = 1
UUID_NAME = re.compile(r"[0-9A-Fa-f]{8}(?:-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}")
MAX_CALLBACKS = 120
MAX_BYTES = 512 * 1024 * 1024
MAX_GAP = Fraction(35, 1000)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def decimal(value):
    require(isinstance(value, str) and re.fullmatch(r"(?:0|[1-9][0-9]*)", value),
            "Missing exact unsigned clock value")
    return int(value)


def grid_value(read_pixel, grid, extent, nonce):
    x, y, width, height = grid
    require(width >= 16 and height >= 6 and x >= 0 and y >= 0 and x + width <= extent[0] and y + height <= extent[1],
            "The measured witness grid is outside the original pixels")
    rows = []
    for row in range(6):
        bits = []
        for col in range(16):
            rgb = read_pixel(x + (2 * col + 1) * width // 32, y + (2 * row + 1) * height // 12)
            if min(rgb) >= 220:
                bits.append(1)
            elif max(rgb) <= 35:
                bits.append(0)
            else:
                raise ValueError("A measured grid cell is neither black nor white")
        require(bits[8:] == [1 - bit for bit in bits[:8]], "The original witness complement does not match")
        rows.append(sum(bit << (7 - bit_index) for bit_index, bit in enumerate(bits[:8])))
    require(bytes(rows[:5]) == b"\x9d" + bytes.fromhex(nonce) and 0 <= rows[5] <= 32,
            "The captured pixels do not show the expected calibration nonce and counter")
    return rows[5]


def fresh_created_uuid(raw, existing_hashes):
    udid = raw.strip()
    require(UUID_NAME.fullmatch(udid) is not None and udid == udid.upper()
            and sha256(udid.encode("ascii")).hexdigest() not in existing_hashes,
            "Simulator creation did not return a unique new UUID")
    return udid


def terminal_boot(transcript, udid, name):
    lines = transcript.rstrip().splitlines()
    require(len(lines) >= 3 and lines[0] == f"Monitoring boot status for {name} ({udid})."
            and lines[-1].strip() == "Finished" and "isTerminal=YES" in lines[-2],
            "Direct bootstatus did not finish for the owned Simulator")


def device_state(data, udid, name, runtime):
    require(0 < len(data) <= 65_536, "Invalid owned device.plist size")
    try:
        properties = plistlib.loads(data)
    except (plistlib.InvalidFileException, ExpatError) as error:
        raise ValueError("Unreadable owned device.plist") from error
    require(isinstance(properties, dict) and properties.get("UDID") == udid and properties.get("name") == name
            and properties.get("deviceType") == DEVICE_TYPE and properties.get("runtime") == runtime
            and properties.get("isDeleted") is False and type(properties.get("state")) is int,
            "The local device.plist no longer belongs to the owned Simulator")
    return properties["state"]


def verify_managed_identity(folder, manifest, udid, nonce):
    root = folder.parent
    title = f"NSH SCK Calibration {nonce}"
    home = manifest["guest_home"]
    require(manifest.get("title") == title and manifest["runtime"] == RUNTIME
            and (root / "create.stdout").read_text() == udid + "\n",
            "The managed capture is not bound to the created Simulator")
    if manifest["ownership"] == "managed-direct-local":
        creation = json.loads((root / "device-set-before.json").read_bytes())
        hashes = creation["existing_uuid_sha256"]
        require(creation["create"] == ["create", title, DEVICE_TYPE, RUNTIME]
                and creation["device_set"] == str(Path(home).parent.parent)
                and isinstance(hashes, list) and all(isinstance(item, str) and re.fullmatch("[0-9a-f]{64}", item)
                                                    for item in hashes)
                and hashes == sorted(set(hashes))
                and fresh_created_uuid((root / "create.stdout").read_text(), hashes) == udid,
                "The managed capture does not match the exact create operation and prior device paths")
        require(device_state((root / "created-device.plist").read_bytes(), udid, title, RUNTIME) == SHUTDOWN,
                "The newly created Simulator was not in Shutdown")
    else:
        initial = json.loads((root / "created-devices.stdout").read_bytes())["devices"]
        matches = [(runtime, device) for runtime, devices in initial.items() for device in devices
                   if device["udid"] == udid or device["name"] == title]
        require(len(matches) == 1, "The created Simulator identity was missing or duplicated")
        runtime, device = matches[0]
        require(runtime == RUNTIME and device["udid"] == udid and device["name"] == title
                and device["deviceTypeIdentifier"] == DEVICE_TYPE and device["dataPath"] == home
                and device["state"] == "Shutdown" and device["isAvailable"] is True,
                "The managed capture does not match the preboot device identity")
        require(device_state((root / "created-device.plist").read_bytes(), udid, title, RUNTIME) != 3,
                "The managed capture did not acquire a fresh device before booting")
    terminal_boot((root / "bootstatus.stdout").read_text(), udid, title)
    require((root / "booted-home.stdout").read_text() == home + "\n"
            and device_state((root / "booted-device.plist").read_bytes(), udid, title, RUNTIME) == 3,
            "The managed capture did not prove the Simulator Booted by direct UUID")
    for stage in ("before", "after"):
        require((folder / f"{stage}-home.stdout").read_text() == home + "\n"
                and device_state((folder / f"{stage}-device.plist").read_bytes(), udid, title, RUNTIME) == 3,
                "Direct Simulator ownership receipt changed")


def verify_identity(folder, manifest, udid, window_id, owner_pid, nonce):
    require(manifest["schema"] == 1 and manifest["status"] == "finished"
            and manifest["observer_error"] is None and manifest["capture_error"] is None,
            "The window capture did not finish cleanly")
    require((manifest["udid"], manifest["window_id"], manifest["owner_pid"], manifest["run"], manifest["owner_bundle"])
            == (udid, window_id, owner_pid, nonce, BUNDLE), "The archived window identity changed")
    home = manifest["guest_home"]
    named = manifest.get("title") == f"NSH SCK Calibration {nonce}"
    require(home.endswith(f"/Library/Developer/CoreSimulator/Devices/{udid}/data"),
            "The archived guest HOME belongs to a different device set")
    if manifest.get("ownership") == "warm-stock":
        from warm_stock import verify_warm_capture
        verify_warm_capture(folder, manifest)
        return
    if manifest.get("ownership") in ("managed-direct", "managed-direct-local"):
        verify_managed_identity(folder, manifest, udid, nonce)
        return
    require("ownership" not in manifest, "Unknown Simulator ownership proof")
    for stage in ("before", "after"):
        require((folder / f"{stage}-home.stdout").read_text() == home + "\n", "Guest HOME receipt changed")
        inventory = json.loads((folder / f"{stage}-inventory.stdout").read_bytes())["devices"]
        matches = [(runtime, record) for runtime, devices in inventory.items()
                   for record in devices if record["udid"] == udid]
        require(len(matches) == 1, "Simulator inventory did not contain a unique UUID")
        runtime, record = matches[0]
        require(runtime == manifest["runtime"] and record["state"] == "Booted" and record["isAvailable"] is True
                and record["dataPath"] == home and record["name"] == (manifest["title"] if named else DEVICE)
                and (not named or record.get("deviceTypeIdentifier") == DEVICE_TYPE),
                "Simulator ownership receipt changed")


def verify(folder, guest_grid, window_grid, udid, window_id, owner_pid, nonce, guest_receipt=None):
    require(re.fullmatch("[0-9a-f]{8}", nonce), "An eight-digit lowercase nonce is required")
    manifest = json.loads((folder / "capture.json").read_bytes())
    guest_payload = None
    display_mode = manifest.get("capture_mode") is not None
    require(not display_mode or manifest.get("ownership") == "warm-stock", "Display source requires warm stock ownership")
    if manifest.get("ownership") == "warm-stock":
        from warm_stock import DISPLAY_INCLUSION, display_inclusion_receipt, warm_guest_callbacks

        require(not display_mode or manifest["capture_mode"] == DISPLAY_INCLUSION, "Unexpected warm capture source")
        guest_payload = warm_guest_callbacks(folder, nonce, guest_receipt)
    verify_identity(folder, manifest, udid, window_id, owner_pid, nonce)
    anchor = folder / "guest-anchor.png"
    require(0 < anchor.stat().st_size <= 64 * 1024 * 1024, "Guest anchor size is outside its budget")
    require(sha256(anchor.read_bytes()).hexdigest() == manifest["guest_anchor_sha256"], "Guest anchor PNG changed")
    with Image.open(anchor) as source:
        require(source.format == "PNG", "Expected the original simulator PNG")
        guest = source.convert("RGBA")
        def guest_rgb(x, y):
            rgb = guest.getpixel((x, y))
            require(rgb[3] == 255, "Guest witness cell is translucent")
            return rgb[:3]
        require(grid_value(guest_rgb, guest_grid, guest.size, nonce) == 0,
                "Guest screenshot must preserve the ready state")

    width, height = extent = (manifest["width"], manifest["height"])
    require(all(type(n) is int and 1 <= n <= 4096 for n in extent), "Invalid source buffer dimensions")
    scale = manifest["point_pixel_scale"]
    window_rect = manifest["filter_content_rect_points"]
    require(isfinite(scale) and scale > 0 and len(window_rect) == 4
            and all(isfinite(v) for v in window_rect) and [scale * n for n in window_rect[2:]] == list(extent),
            "The buffer is not at the window filter's native dimensions")
    start, end = (decimal(manifest[name]) for name in ("capture_started_ticks", "capture_stopped_ticks"))
    numer, denom = (manifest[name] for name in ("mach_timebase_numer", "mach_timebase_denom"))
    require(0 < start < end and type(numer) is int and type(denom) is int and min(numer, denom) > 0,
            "Invalid host clock receipt")
    tick_seconds = Fraction(numer, denom * 1_000_000_000)
    transcript = folder / "frames.jsonl"
    require(0 < transcript.stat().st_size <= 1024 * 1024, "Callback transcript size is outside its budget")
    rows = [json.loads(line) for line in transcript.read_bytes().splitlines()]
    require(0 < len(rows) == manifest["callbacks"] <= MAX_CALLBACKS, "The callback transcript is incomplete")

    geometry = None
    display_alpha = None
    display_exterior = ()
    decoded = []
    previous_arrival = start - 1
    previous_pts = None
    previous_display = 0
    size = width * height * 4
    with (folder / "frames.bgra").open("rb") as raw:
        for index, row in enumerate(rows, 1):
            arrival, finished = (decimal(row[k]) for k in ("host_ticks", "callback_finished_ticks"))
            require(row["index"] == index and start <= arrival <= finished <= end and arrival > previous_arrival,
                    "Callback order or host timing changed")
            previous_arrival = arrival
            if row["complete"] is not True:
                require("raw_offset" not in row and "raw_sha256" not in row, "Incomplete frame has original pixels")
                continue
            require(type(row["pts_timescale"]) is int and row["pts_timescale"] > 0 and row["pts_flags"] & 1
                    and not row["pts_flags"] & 28 and row["pts_epoch"] == "0", "Invalid original sample PTS")
            pts = Fraction(int(row["pts_value"]), row["pts_timescale"])
            show = decimal(row["display_ticks"])
            require(show > previous_display and (previous_pts is None or pts > previous_pts),
                    "The original sample and display clocks are not both strictly increasing")
            previous_pts, previous_display = pts, show
            current = row["geometry"]
            rect = current["content_rect"]
            require((current["width"], current["height"], current["packed_stride"]) == (width, height, width * 4)
                    and current["source_stride"] >= width * 4 and len(rect) == 4
                    and all(isfinite(v) for v in rect) and min(rect[2:]) > 0
                    and all(isfinite(current[key]) and current[key] > 0 for key in ("content_scale", "scale_factor")),
                    "Invalid original frame geometry")
            require(geometry is None or geometry == current, "The recorded source geometry changed")
            geometry = current
            require(row["raw_offset"] == raw.tell() and row["raw_length"] == size
                    and raw.tell() + size <= MAX_BYTES, "The raw frame range is invalid")
            frame = raw.read(size)
            require(len(frame) == size and row["raw_sha256"] == sha256(frame).hexdigest(), "Raw frame pixels changed")
            if display_mode:
                require(rect == [0, 0, 300, 668] and current["content_scale"] == current["scale_factor"] == scale == 1
                        and extent == (300, 668) and window_rect == manifest["window_frame_points"],
                        "Original display geometry does not retain the whole native window")
                alpha = frame[3::4]
                if display_alpha is None:
                    display_inclusion_receipt(folder, window_rect, row["raw_sha256"])
                    require(all(alpha[index] == 0 for index in (0, width - 1, (height - 1) * width, len(alpha) - 1)),
                            "The admitted window has no transparent exterior")
                    display_alpha = alpha
                    display_exterior = tuple((offset, frame[offset:offset + 3]) for offset, opacity in
                                             zip(range(0, len(frame), 4), alpha) if opacity < 255)
                require(alpha == display_alpha, "Original display frame changed the admitted window alpha")
                require(all(frame[offset:offset + 3] == rgb for offset, rgb in display_exterior),
                        "Original display frame changed the admitted nonopaque BGRA pixels")

            def rgb_at(x, y):
                begin = (y * width + x) * 4
                require(frame[begin + 3] == 255, "Original window witness cell is translucent")
                return frame[begin:begin + 3][::-1]

            number = grid_value(rgb_at, window_grid, extent, nonce)
            decoded.append((number, index, pts, show))
        require(raw.tell() == manifest["raw_bytes"] and raw.read(1) == b""
                and len(decoded) == manifest["complete_frames"], "Original payload or sample count changed")

    require(decoded and decoded[0][0] == 0, "The first original complete window frame must match the guest ready anchor")
    require(all(a[0] <= b[0] for a, b in zip(decoded, decoded[1:])), "Captured ordinals went backward")
    # Keep every callback in the proof. For each multi-frame ordinal, use its first original sample.
    changes = [a for index, a in enumerate(decoded) if a[0] and (index == 0 or a[0] != decoded[index - 1][0])]
    streak = []
    best = []
    for current in changes:
        if streak:
            previous = streak[-1]
            if (current[0] != previous[0] + 1 or current[2] - previous[2] > MAX_GAP
                    or (current[3] - previous[3]) * tick_seconds > MAX_GAP):
                streak = []
        streak.append(current)
        if len(streak) > len(best):
            best = streak.copy()
    require(len(best) >= 16, "The original stream lacks 16 consecutive numbered frames within the 35 ms gap limit")
    proof = {
        "status": "calibration-only",
        "udid": udid,
        "window_id": window_id,
        "owner_pid": owner_pid,
        "nonce": nonce,
        "guest_grid": guest_grid,
        "window_grid": window_grid,
        "all_complete_frames": [[ordinal, index, str(pts), str(display)] for ordinal, index, pts, display in decoded],
        "consecutive_interval": [best[0][0], best[-1][0]],
    }
    if display_mode:
        proof["capture_mode"] = manifest["capture_mode"]
    if guest_payload is None and guest_receipt is not None:
        guest_payload = guest_receipt.read_bytes()
    if guest_payload is not None:
        guest_timing = json.loads(guest_payload)
        callbacks = guest_timing["callbacks"]
        require(guest_timing["run"] == nonce and guest_timing["frameCount"] == 32
                and [row["frame"] for row in callbacks] == list(range(1, 33)), "Guest callback receipt does not match")
        times = [row["callback_ms"] for row in callbacks]
        require(all(isfinite(t) and 0 <= t <= row["observed_ms"] and isfinite(row["observed_ms"])
                    for t, row in zip(times, callbacks)) and all(a < b for a, b in zip(times, times[1:])),
                "Guest callbacks are unordered")
        proof["guest_callback_receipt"] = {"sha256": sha256(guest_payload).hexdigest(),
                                           "largest_gap_ms": max(b - a for a, b in zip(times, times[1:]))}
    return proof


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--udid", required=True)
    parser.add_argument("--window-id", type=int, required=True)
    parser.add_argument("--owner-pid", type=int, required=True)
    parser.add_argument("--nonce", required=True)
    parser.add_argument("--guest-grid", type=int, nargs=4, required=True, metavar=("X", "Y", "W", "H"))
    parser.add_argument("--window-grid", type=int, nargs=4, required=True, metavar=("X", "Y", "W", "H"))
    parser.add_argument("--guest-receipt", type=Path)
    args = parser.parse_args()
    try:
        proof = verify(args.archive, args.guest_grid, args.window_grid, args.udid,
                       args.window_id, args.owner_pid, args.nonce, args.guest_receipt)
    except (OSError, KeyError, ValueError, RuntimeError, TypeError, ArithmeticError) as error:
        parser.exit(1, f"Unverified: {error}\n")
    print(json.dumps(proof, indent=2))


if __name__ == "__main__":
    main()
