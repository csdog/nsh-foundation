"""Opt-in Windows Button evidence from original client PNGs and native receipt timing."""

import json
from math import ceil, floor
from pathlib import Path
import time

from native_button_held import button_edges
from native_button_hold_capture import atomic_json, png_image
from native_button_hold_frame import Unverified
from native_button_hold_verify import EXPECTED, EVENT_PREFIX, THEMES, check_input
from native_visual_fixture import rectangle, scale_for, within

GUARD_NS = 20_000_000


def held_samples(samples, armed, start_seen, end_seen, duration_ms):
    # Receipt timestamps use the surface epoch. Only their elapsed interval
    # is comparable to host QPC. Down occurs after arming and before its
    # receipt is observed, so the real up cannot precede armed + duration.
    if not 500 <= duration_ms <= 3000 or not armed < start_seen < end_seen:
        raise Unverified("Missing or inconsistent native Button receipt timing")
    lower = start_seen + GUARD_NS
    upper = min(armed + floor(duration_ms * 1_000_000) - GUARD_NS, end_seen)
    if lower >= upper:
        raise Unverified("The start receipt arrived too late to prove a held frame")
    previous, paths, enclosed = armed, set(), []
    for sample in samples:
        started, ended, path = (sample[key] for key in ("start_ns", "end_ns", "path"))
        if (type(started) is not int or type(ended) is not int or not previous <= started < ended < end_seen
                or path in paths):
            raise Unverified("Overlapping, reused or out-of-order original Button sample")
        previous = ended
        paths.add(path)
        if lower <= started and ended < upper:
            enclosed.append(sample)
    if not enclosed:
        raise Unverified("No original Button capture lies entirely inside the proven hold")
    return enclosed, (lower, upper)


def verify_pose(output, viewport, rect, before, held, released, kind):
    if kind == "disabled" and len(held) < 2:
        raise Unverified("Need two independently captured disabled hold samples")
    scale, base = button_edges(output / before["path"], viewport, rect)
    lower, upper = (max(1, floor(scale)), ceil(scale)) if kind == "enabled" else (0, 0)
    for sample, bounds in [(sample, (lower, upper)) for sample in held] + [(released, (0, 0))]:
        current_scale, current = button_edges(output / sample["path"], viewport, rect)
        offsets = [row - initial for row, initial in zip(current, base)]
        if current_scale != scale or not all(bounds[0] <= value <= bounds[1] for value in offsets):
            raise ValueError(f"{kind} {sample['path']} moved {offsets}px, expected {bounds}")
        sample.update(edge_rows_px=current, delta_px=offsets)
    before.update(edge_rows_px=base, delta_px=[0, 0])
    return scale


def events_since(log, theme):
    # Ignore an incomplete final write. Time the observation after reading,
    # so buffering can only narrow the provable interval.
    with log.open("rb") as body:
        lines = body.read().split(b"\n")[:-1]
    decoder = json.JSONDecoder()
    events = []
    for line in lines:
        if EVENT_PREFIX.encode() in line:
            value, _ = decoder.raw_decode(line.decode("utf-8", errors="replace").split(EVENT_PREFIX, 1)[1])
            if value["theme"] not in THEMES:
                raise ValueError("Unexpected Button receipt theme")
            if value["theme"] == theme:
                events.append(value)
    return events


def capture_theme(output, theme, log, child, source, previous_calls, *, clock=time.perf_counter_ns, pause=time.sleep):
    report_path = output / f"{theme}-sampler-report.json"
    report = {"theme": theme, "clock": "Windows QPC perf_counter_ns", "contacts": {}}
    seen_calls = []
    prior_release = -1
    try:
        for kind, start_index, count in (("enabled", 0, 3), ("disabled", 3, 5)):
            prefix = output / f"{theme}-clean-{kind}"
            ready = Path(f"{prefix}-ready.json")
            reply = Path(f"{prefix}-report.json")
            request_file = Path(f"{prefix}-request.json")
            while not request_file.exists():
                if child.poll() is not None:
                    raise Unverified("Native test exited before the clean capture request")
                pause(0.025)
            request = json.loads(request_file.read_text(encoding="utf-8"))
            expected_basename = f"{prefix.name}-native-before.png"
            if (request["version"], request["theme"], request["button"], request["before"]) != (
                    2, theme, kind, expected_basename):
                raise ValueError("Native clean capture request does not match the current contact")
            viewport = rectangle(request["viewport"])
            if (viewport[2] - viewport[0], viewport[3] - viewport[1]) != (384, 480):
                raise ValueError("Expected the fixed 384×480 logical Windows fixture")
            if any(not within(rectangle(request[key]), viewport, slack=0) for key in ("enabled", "disabled")):
                raise ValueError("Button geometry is outside the fixture viewport")
            geometry = {key: request[key] for key in ("viewport", "enabled", "disabled")}
            if kind == "enabled":
                grab, target = source()
                report.update(window=target, geometry=geometry)
            elif geometry != report["geometry"]:
                raise ValueError("Button layout changed between the two contacts")
            contact = {"samples": [], "calls": []}
            report["contacts"][kind] = contact
            native = png_image((output / expected_basename).read_bytes())

            def acquire(name):
                started = clock()
                data = grab()
                ended = clock()
                path = f"{prefix.name}-{name}.png"
                image = png_image(data)
                if image.size != native.size:
                    raise ValueError("Clean original does not match the native client dimensions")
                (output / path).write_bytes(data)
                return {"path": path, "start_ns": started, "end_ns": ended}, image

            before, original = acquire("before")
            contact["before"] = before
            scale_for(native, viewport)
            if native.convert("RGB").tobytes() != original.convert("RGB").tobytes():
                raise ValueError("Clean PrintWindow client does not match the native resting screenshot")
            if events_since(log, theme) != seen_calls:
                raise ValueError("Unexpected Button receipt before arming the contact")
            armed = clock()
            contact["armed_ns"] = armed
            if not prior_release < before["start_ns"] < before["end_ns"] <= armed:
                raise Unverified("Native before sample does not precede the armed contact")
            atomic_json(ready, {"status": "ready", "armed_ns": armed})
            deadline = armed + 7_000_000_000
            while clock() < deadline:
                if child.poll() is not None:
                    raise Unverified("Native test exited during Button capture")
                calls = events_since(log, theme)
                observed = clock()
                if calls[:len(seen_calls)] != seen_calls:
                    raise ValueError("Button input receipt history changed during capture")
                for event in calls[len(seen_calls):]:
                    index = len(seen_calls)
                    if index >= count or (event.get("action"), event.get("button")) != EXPECTED[index]:
                        raise ValueError(f"Unexpected real Button event in the armed contact: {event}")
                    contact["calls"].append({**event, "observed_ns": observed})
                    seen_calls.append(event)
                if len(seen_calls) == count:
                    break
                sample, _ = acquire(f"raw-{len(contact['samples']):03}")
                contact["samples"].append(sample)
                pause(0.020)
            else:
                raise Unverified("Timed out waiting for native Button input receipts")
            start, end = contact["calls"][:2]
            held, limits = held_samples(contact["samples"], armed, start["observed_ns"], end["observed_ns"],
                                        end["timestamp"] - start["timestamp"])
            contact.update(proven_hold_qpc_ns=limits, held=held)
            last_seen = contact["calls"][-1]["observed_ns"]
            while clock() < last_seen + GUARD_NS:
                pause(0.005)
            released, _ = acquire("released")
            contact["released"] = released
            if (not last_seen < released["start_ns"] < released["end_ns"]
                    or released["start_ns"] < contact["samples"][-1]["end_ns"]):
                raise Unverified("Release sample is not independently captured after the observed receipts")
            prior_release = released["end_ns"]
            contact["scale"] = verify_pose(output, viewport, rectangle(request[kind]), before, held, released, kind)
            if kind == "disabled":
                check_input(seen_calls, request, "mouse")
                for event in (seen_calls[0], seen_calls[1]):
                    x, y, right, bottom = rectangle(request["enabled"])
                    if abs(event["pageX"] - (x + right) / 2) > 1 or abs(event["pageY"] - (y + bottom) / 2) > 1:
                        raise ValueError("The real mouse contact missed the enabled Button center")
            atomic_json(reply, {"status": "captured"})
        previous_calls[theme] = seen_calls
        atomic_json(report_path, {**report, "status": "captured"})
    except (KeyError, TypeError, ValueError, OSError, Unverified) as error:
        status = "unverified" if isinstance(error, Unverified) else "failed"
        reason = {"status": status, "reason": str(error)}
        atomic_json(ready if not ready.exists() else reply, reason)
        atomic_json(report_path, {**report, **reason})
        raise
    return report_path
