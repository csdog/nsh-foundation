"""Decode the API 35 Android input proof captured by the Drawer diagnostic."""

from collections import defaultdict
from dataclasses import dataclass
import re
import struct

# Perfetto v52 AndroidInputEvent, WinscopeExtensions, FtraceEventBundle and ClockSnapshot.
MONOTONIC, BOOTTIME = 3, 6
ACTIVITY = "com.longbridge.nsh.host/com.longbridge.nsh.DevActivity"
ACTIONS = {0: "DOWN", 1: "UP", 2: "MOVE", 3: "CANCEL"}


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def varint(data, offset):
    value = 0
    for shift in range(0, 70, 7):
        need(offset < len(data), "Truncated Perfetto varint")
        byte = data[offset]
        offset += 1
        value |= (byte & 127) << shift
        if byte < 128:
            need(value < 1 << 64, "Invalid Perfetto varint")
            return value, offset
    raise ValueError("Invalid Perfetto varint")


def fields(data):
    out = defaultdict(list)
    offset = 0
    while offset < len(data):
        tag, offset = varint(data, offset)
        key, kind = tag >> 3, tag & 7
        need(key > 0 and kind in (0, 1, 2, 5), "Unsupported Perfetto wire field")
        if kind == 0:
            value, offset = varint(data, offset)
        else:
            size = 8 if kind == 1 else 4
            if kind == 2:
                size, offset = varint(data, offset)
            need(offset + size <= len(data), "Truncated Perfetto wire field")
            raw = data[offset:offset + size]
            offset += size
            value = raw if kind == 2 else int.from_bytes(raw, "little")
        out[key].append(value)
    return out


def scalar(row, key, default=None):
    values = row.get(key, ())
    need(len(values) <= 1, f"Duplicate Perfetto scalar field {key}")
    return values[0] if values else default


def float32(value):
    need(type(value) is int and 0 <= value < 1 << 32, "Invalid Perfetto float32 field")
    return struct.unpack("<f", struct.pack("<I", value))[0]


def integer(value):
    return int(value, 16)


@dataclass(frozen=True)
class Window:
    name: str
    window_id: int
    pid: int
    uid: int


def window_snapshot(text, *, require_focus=True):
    need("  FocusedWindows:" in text, "Missing InputDispatcher window snapshot")
    focus = re.search(r"(?m)^  FocusedWindows:\s*\n((?:    [^\n]+\n)+)", text)
    names = re.findall(r"(?m)^    displayId=0, name='([^']+)'$", focus[1]) if focus else []
    app_windows = [
        Window(name, int(window_id), int(pid), int(uid))
        for name, window_id, pid, uid in re.findall(
            rf"(?m)^ +\d+: name=(\S+ {re.escape(ACTIVITY)}), id=(\d+), displayId=0, [^\n]*?"
            r"ownerPid=(\d+), ownerUid=(\d+),", text,
        )
    ]
    focused = [item for item in app_windows if names == [item.name]]
    need(len(focused) <= 1 and (focused or not require_focus), "Could not bind exactly one focused NSH activity window")
    return focused[0] if focused else None, app_windows


def current_dispatcher_state(text):
    before_anr = re.split(r"(?m)^Input Dispatcher State at time of last ANR:$", text, maxsplit=1)[0]
    current = re.split(r"(?m)^Input Dispatcher State:\n", before_anr)
    need(len(current) == 2, "Missing unique current InputDispatcher state")
    return current[1]


def display0_window_identities(text):
    """Read every window under InputDispatcher's display-zero window table."""
    displays = re.findall(r"(?m)^  Display: 0\n((?: {4,}[^\n]*\n)+)", text)
    need(len(displays) == 1, "Missing unique display-zero InputDispatcher inventory")
    tables = re.split(r"(?m)^    Windows:\n", displays[0])
    need(len(tables) == 2, "Missing unique display-zero InputDispatcher window table")
    entries = re.findall(r"(?m)^      ([0-9]+):([^\n]*)$", tables[1])
    need(entries and [int(index) for index, _ in entries] == list(range(len(entries))),
         "Incomplete display-zero InputDispatcher window table")
    identities = []
    for _, row in entries:
        match = re.match(r" name=(.+), id=(-?[0-9]+), displayId=0, inputConfig=", row)
        need(match is not None, "Malformed display-zero InputDispatcher window row")
        identities.append((match[1], int(match[2])))
    return identities


def injector_events(text, mode, origin, dy, screenshot, session):
    result_rows = re.findall(r"(?m)^INSTRUMENTATION_RESULT: (\w+)=([^\r\n]+)$", text)
    result = dict(result_rows)
    need(len(result) == len(result_rows) and result.get("result") == mode and "error" not in result
         and "heldCaptureError" not in result and result.get("heldFile") == f"{session}-{mode}-held.png"
         and re.findall(r"(?m)^INSTRUMENTATION_CODE: (-?\d+)$", text) == ["-1"],
         "Injector result or original screenshot identity is wrong")
    need(screenshot["clock"] == "CLOCK_BOOTTIME" and screenshot["image"] == "held-display.png"
         and screenshot["capture_start_ns"] == int(result["heldCaptureStartBootNs"])
         and screenshot["capture_end_ns"] == int(result["heldCaptureEndBootNs"]),
         "Screenshot clock differs from the injector receipt")
    events = []
    for block in text.split("INSTRUMENTATION_STATUS_CODE: 1\n")[:-1]:
        rows = re.findall(r"(?m)^INSTRUMENTATION_STATUS: (\w+)=([^\r\n]+)$", block)
        event = dict(rows)
        need(len(event) == len(rows) and set(event) == {"action", "downTimeMs", "eventTimeMs", "x", "y"},
             "Incomplete or ambiguous injector motion")
        events.append((int(event["action"]), int(event["downTimeMs"]), int(event["eventTimeMs"]),
                       float(event["x"]), float(event["y"])))
    terminal = 1 if mode == "up" else 3
    moves = 0 if mode == "no-move" else 10
    need([row[0] for row in events] == [0, *([2] * moves), terminal], "Wrong injected motion sequence")
    down = events[0][1]
    need(down > 0 and events[0][2] == down and all(e[1] == down for e in events)
         and all(a[2] < b[2] for a, b in zip(events, events[1:])),
         "Injector changed downTime or event ordering")
    for index, (_, _, _, x, y) in enumerate(events):
        offset = dy * min(index, moves) / moves if moves else 0
        need(abs(x - origin[0]) < 0.001 and abs(y - origin[1] - offset) < 0.001,
             "Injector did not use the recorded stationary or downward touch path")
    return events


def trace_parts(raw):
    motion, dispatch, clock_offsets, markers = [], [], [], []
    for data in fields(raw)[1]:
        packet = fields(data)
        need(not scalar(packet, 42) or scalar(packet, 87), "Perfetto dropped an input trace packet")
        for entry in packet[6]:
            clocks = dict((scalar(row, 1), scalar(row, 2)) for row in map(fields, fields(entry)[1]))
            if MONOTONIC in clocks and BOOTTIME in clocks:
                clock_offsets.append(clocks[BOOTTIME] - clocks[MONOTONIC])
        for winscope in packet[112]:
            for record in fields(winscope)[5]:
                time, clock = scalar(packet, 8), scalar(packet, 58)
                need(type(time) is int and time > 0 and clock == MONOTONIC, "Unbound structured input clock")
                event = fields(record)
                need(not event[2] and not event[6], "Android input trace contains redacted events")
                motion.extend((time, fields(body)) for body in event[1])
                dispatch.extend((time, fields(body)) for body in event[5])
        for data in packet[1]:
            bundle = fields(data)
            need(not any(scalar(bundle, n) for n in (3, 5, 6, 7)), "Lost ftrace data or unsupported ftrace clock")
            for record in bundle[2]:
                event = fields(record)
                for note in event[3]:
                    text = scalar(fields(note), 2, b"").decode("utf-8").strip()
                    marker = re.fullmatch(r"B\|(\d+)\|(.+)", text)
                    if marker:
                        markers.append((scalar(event, 1), int(marker[1]), marker[2]))
    need(len(clock_offsets) >= 2 and max(map(abs, clock_offsets)) <= 1_000,
         "Missing or inconsistent MONOTONIC to BOOTTIME snapshot mapping")
    return motion, dispatch, sorted(markers), (min(clock_offsets), max(clock_offsets))


def unique(rows, reason):
    need(len(rows) == 1, reason)
    return rows[0]


def socket_receipts(markers, window, motions):
    channel = re.escape(window.name)
    prepare = re.compile(rf"prepareDispatchCycleLocked\(inputChannel={channel} \(server\), id=(0x[0-9a-f]+)\)")
    prepares = [(stamp, process, integer(match[1])) for stamp, process, text in markers
                if (match := prepare.fullmatch(text))]
    identifiers = [event["id"] for event in motions]
    need([row[2] for row in prepares] == identifiers, "Target socket did not prepare exactly the recorded gesture")
    seen_sequences = set()

    def match(pattern, predicate, reason):
        return unique([(time, int(result[1], 16) if result.groups() else None)
                       for time, pid, body in markers if predicate(time, pid) and (result := re.fullmatch(pattern, body))],
                      reason)

    for index, (event, (when, server, _)) in enumerate(zip(motions, prepares)):
        next_prepare = prepares[index + 1][0] if index + 1 < len(prepares) else float("inf")
        action = event["action"]
        publish, _ = match(rf"publishMotionEvent\(inputChannel={channel} \(server\), action={action}\)",
                           lambda t, pid: pid == server and when < t < next_prepare, "Missing unique target motion publish")
        sent, seq = match(rf"sendMessage\(inputChannel={channel} \(server\), seq=(0x[0-9a-f]+), type=MOTION\)",
                          lambda t, pid: pid == server and publish < t < next_prepare, "Missing unique target socket write")
        need(seq not in seen_sequences, "Target input socket sequence was reused")
        seen_sequences.add(seq)

        def endpoint(verb, side, message, process, earlier):
            return match(rf"{verb}Message\(inputChannel={channel} \({side}\), seq={seq:#x}, type={message}\)",
                         lambda t, pid: pid == process and t > earlier, f"Missing target {side} {message} receipt")[0]

        received = endpoint("receive", "client", "MOTION", window.pid, sent)
        finished = endpoint("send", "client", "FINISHED", window.pid, received)
        acknowledged = endpoint("receive", "server", "FINISHED", server, finished)
        event.update(publish_boot_ns=publish, received_boot_ns=received,
                     finished_boot_ns=finished, acknowledged_boot_ns=acknowledged, sequence=seq)


def verify_input(raw, window, injected):
    motion, dispatch, markers, offsets = trace_parts(raw)
    target = [(ts, event) for ts, event in dispatch if scalar(event, 3) == window.window_id]
    need(len(target) == len(injected), "Target Perfetto dispatch count differs from injector")
    result = []
    for (when, delivery), (action, down, stamp, x, y) in zip(target, injected):
        event_id = scalar(delivery, 1)
        native_time, event = unique([(ts, part) for ts, part in motion if scalar(part, 1) == event_id],
                                    "No unique structured native motion for target dispatch")
        need(native_time <= when and scalar(event, 2) == stamp * 1_000_000
             and scalar(event, 17) == down * 1_000_000 and scalar(event, 3) == 4098
             and scalar(event, 4) == action and scalar(event, 6) == 0
             and bool(scalar(delivery, 5, 0) & 32) == (action == 3),
             "Raw target motion does not match the injected contact/source/action/time")
        pointer = fields(unique(event[9], "Expected one touchscreen pointer"))
        coordinates = {scalar(axis, 1): float32(scalar(axis, 2)) for axis in map(fields, pointer[1])}
        delivered = fields(unique(delivery[4], "Expected one target pointer"))
        need(scalar(pointer, 2) == scalar(delivered, 1) == 0 and scalar(pointer, 3) == 1
             and all(abs(a - b) < 0.001 for a, b in ((coordinates[0], x), (coordinates[1], y),
                     (float32(scalar(delivered, 2)), x), (float32(scalar(delivered, 3)), y))),
             "Structured target pointer coordinates or identity do not match")
        result.append({"id": event_id, "action": ACTIONS[action], "event_uptime_ns": stamp * 1_000_000,
                       "dispatch_monotonic_ns": when, "xy_display_px": [x, y]})
    need(all(a["dispatch_monotonic_ns"] < b["dispatch_monotonic_ns"] for a, b in zip(result, result[1:])),
         "Raw target dispatches are out of order")
    socket_receipts(markers, window, result)
    need(all(event["dispatch_monotonic_ns"] + offsets[1] < event["publish_boot_ns"] for event in result),
         "Input socket publish is inconsistent with the structured dispatch clock")
    return result, offsets
