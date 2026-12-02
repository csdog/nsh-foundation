"""Validate real input receipts and original-frame evidence from the Button sampler."""

from math import isfinite

from native_button_hold_capture import Unverified
from native_visual_fixture import rectangle


THEMES = ("light", "dark")
EVENT_PREFIX = "NSH_BUTTON_INPUT "
EXPECTED = [
    ("start", "enabled"), ("end", "enabled"), ("activate", "enabled"),
    ("start", "disabled"), ("end", "disabled"),
]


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
