"""Validate real input receipts and original-frame evidence from the Button sampler."""

import argparse
import json
from math import isfinite
from pathlib import Path

from native_visual_fixture import rectangle
from native_button_hold_frame import Unverified, select

THEMES = ("light", "dark")
EVENT_PREFIX = "NSH_BUTTON_INPUT "
EXPECTED = [
    ("start", "enabled"), ("end", "enabled"), ("activate", "enabled"),
    ("start", "disabled"), ("end", "disabled"),
]
PHASES = {"enabled": ("3f48cc", "07c96d", "16b9dc"), "disabled": ("16b9dc", "df7b13", "a44ed4")}
ACTIVATIONS = {"0": (51, 51, 51), "1": (238, 238, 238)}


def receipts(log):
    by_theme = {theme: [] for theme in THEMES}
    decoder = json.JSONDecoder()
    for line in log.splitlines():
        if EVENT_PREFIX not in line:
            continue
        event, _ = decoder.raw_decode(line.split(EVENT_PREFIX, 1)[1])
        if event.get("theme") not in by_theme:
            raise ValueError(f"Invalid input receipt theme: {event}")
        by_theme[event["theme"]].append(event)
    return by_theme


def check_input(calls, request, pointer):
    if not calls:
        raise Unverified("No app input receipts")
    if [(call.get("action"), call.get("button")) for call in calls] != EXPECTED:
        raise ValueError(f"Invalid ordered real input receipts: {calls}")
    latest = float("-inf")
    for start, end in ((calls[0], calls[1]), (calls[3], calls[4])):
        rect = rectangle(request[start["button"]])
        for event in (start, end):
            if event["pointerType"] != pointer:
                raise ValueError(f"Expected a {pointer} input: {event}")
            if (type(event["identifier"]) is not int or type(event["target"]) is not int
                    or not all(isfinite(event[k]) for k in ("timestamp", "pageX", "pageY"))
                    or event["timestamp"] < latest):
                raise ValueError(f"Invalid app input coordinates or time: {event}")
            latest = event["timestamp"]
            if not (rect[0] <= event["pageX"] <= rect[2] and rect[1] <= event["pageY"] <= rect[3]):
                raise ValueError(f"Input outside the {event['button']} button: {event}")
        if (start["identifier"], start["target"]) != (end["identifier"], end["target"]):
            raise ValueError(f"{start['button']} input changed identity before release")
        if start["button"] == "disabled" and (pointer == "touch" or request.get("version") == 2):
            center_x, center_y = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
            if any(abs(event["pageX"] - center_x) > 1 or abs(event["pageY"] - center_y) > 1 for event in (start, end)):
                raise ValueError("The extended contact missed the disabled Button center")
            if end["timestamp"] - start["timestamp"] < 500:
                raise ValueError("The disabled Button did not receive at least 500 ms of continuous contact")


def inner_marker(box):
    left, top, right, bottom = rectangle(box)
    width, height = right - left, bottom - top
    return {"x": left + width / 4, "y": top + height / 4, "width": width / 2, "height": height / 2,
            "hidden": False, "clipped": False}


def verify(output, theme, calls, platform):
    prefix = output / f"{theme}-sampler"
    request = json.loads(Path(f"{prefix}-request.json").read_text(encoding="utf-8"))
    result = json.loads(Path(f"{prefix}-report.json").read_text(encoding="utf-8"))
    if request.get("version") not in (1, 2) or request.get("theme") != theme:
        raise ValueError("Sampler request schema or theme mismatch")
    if result.get("status") != "captured":
        raise Unverified(result.get("reason", "No sampler capture"))
    if (result.get("platform"), result.get("theme"), result.get("clock")) != (platform, theme, "host monotonic ns"):
        raise ValueError("Capture platform, theme, or clock mismatch")
    previous = -1
    for sample in result["samples"]:
        started, ended = sample["capture_started_ns"], sample["time"]
        path = Path(sample["path"])
        if (type(started) is not int or type(ended) is not int or not previous <= started <= ended or ended <= previous
                or path.is_absolute() or path.parts[:-1] != (f"{theme}-samples",)):
            raise Unverified("A raw capture window or path is ambiguous")
        previous = ended
    check_input(calls, request, "mouse" if platform == "windows" else "touch")
    measures = {}
    for kind, codes in PHASES.items():
        manifest = {
            "button_state": kind,
            "viewport": request["viewport"], "button": request[kind],
            "phase_region": inner_marker(request["phase_region"]),
            "activation_region": inner_marker(request["activation_region"]),
            "phase_rgb": dict(zip(("before", "held", "released"), (list(bytes.fromhex(code)) for code in codes))),
            "activation_rgb": ACTIVATIONS,
            "samples": result["samples"],
        }
        if result.get("viewport_crop_px") is not None:
            manifest["viewport_crop_px"] = result["viewport_crop_px"]
        measures[kind] = select(manifest, Path.read_bytes, out_base=output)
    return {"theme": theme, "status": "verified", "input": calls, "images": measures}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", required=True, choices=("windows", "android"))
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--log", required=True, type=Path)
    args = parser.parse_args()
    try:
        events = receipts(args.log.read_text(encoding="utf-8", errors="replace"))
        evidence = [verify(args.output, theme, events[theme], args.platform) for theme in THEMES]
    except Unverified as error:
        print(json.dumps({"status": "unverified", "reason": str(error)}))
        return 2
    except (KeyError, OSError, TypeError, ValueError) as error:
        print(json.dumps({"status": "failed", "reason": str(error)}))
        return 1
    print(json.dumps(evidence, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
