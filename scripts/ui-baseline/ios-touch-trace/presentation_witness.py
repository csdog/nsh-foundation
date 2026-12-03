"""Interpret native display-link samples separately from the original video gate."""
import json
from math import isfinite

MAX_BYTES = 160 * 1024
FRAME_GAP_S = 0.035
RETURN_WINDOW_S = 0.200
TOLERANCE_POINTS = 2


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def point(value):
    need(isinstance(value, list) and len(value) == 2
         and all(type(v) in (float, int) and isfinite(v) for v in value),
         "The sampled model or presentation offset is unavailable")
    return value


def verify_presentation(raw, native):
    """Bind one display-link span to the independently verified native pan."""
    need(0 < len(raw) <= MAX_BYTES and raw.endswith(b"\n"), "The display trace is missing or incomplete")
    packet = json.loads(raw)
    begin, request, delivery, cancelled, restored = native
    layer = packet["model_layer"]
    owner_keys = ("pid", "window", "scene", "touch", "scroll", "pan")
    need(packet["version"] == 1 and packet["complete"] is True and type(layer) is int and layer > 0
         and all(type(packet[key]) is int and packet[key] == begin[key] for key in owner_keys),
         "The display observer is incomplete or belongs to another native target")
    started = packet["started_ca_s"]
    samples = packet["samples"]
    need(begin["ca_s"] <= started < request["ca_s"] and 3 <= len(samples) <= 300,
         "The display observer did not start on the original drag")

    previous = (0, 0, 0)
    for row in samples:
        tick = (row["ca_s"], row["display_timestamp_s"], row["target_timestamp_s"])
        need(all(type(t) in (float, int) and isfinite(t) for t in tick)
             and all(x < y for x, y in zip(previous, tick))
             and tick[1] < tick[2] and tick[1] <= tick[0] <= tick[2] + FRAME_GAP_S
             and started <= tick[0] <= restored["ca_s"] and tick[0] - started <= 3,
             "A display-link timestamp is stale, unordered, or outside the original run")
        need(type(row["presentation_model"]) is int and row["presentation_model"] == layer,
             "The presentation layer does not resolve to the original scroll model layer")
        for key in ("model_offset", "model_bounds", "presentation_bounds"):
            point(row[key])
        previous = tick

    def equals(left, right):
        return all(abs(a - b) <= TOLERANCE_POINTS for a, b in zip(left, right))

    rest = (begin["x"], begin["y"])
    held = (delivery["x"], delivery["y"])
    anchors = [row for row in samples if row["ca_s"] < request["ca_s"]
               and equals(row["model_offset"], rest) and equals(row["presentation_bounds"], row["model_bounds"])]
    need(anchors, "No initial presentation sample matches the unshifted stock layer")
    anchor = anchors[0]
    origin = tuple(layer_point - scroll_point for layer_point, scroll_point
                   in zip(anchor["model_bounds"], anchor["model_offset"]))

    def normalized(row, key):
        return tuple(a - b for a, b in zip(row[key], origin))

    need(all(equals(normalized(row, "model_bounds"), row["model_offset"]) for row in samples),
         "Layer bounds do not track the stock scroll view's content offset")
    previous_held = [row for row in samples if row["ca_s"] < request["ca_s"]
                     and equals(row["model_offset"], held) and equals(normalized(row, "presentation_bounds"), held)]
    need(len(previous_held) >= 2, "No repeated held pose independently calibrates the presentation layer")
    after = [row for row in samples if row["ca_s"] >= cancelled["ca_s"]]
    prefix = [row for row in samples if row["ca_s"] < cancelled["ca_s"]]
    need(after and prefix and equals(normalized(prefix[-1], "presentation_bounds"), held),
         "No held presentation sample immediately precedes the real cancellation")

    end = cancelled["ca_s"] + RETURN_WINDOW_S
    candidates = [row for row in after if row["ca_s"] <= end]
    tail = next((row for row in after if row["ca_s"] >= end), None)
    need(candidates and tail is not None, "Display samples do not span the bounded return window")
    bracket = [prefix[-1], *candidates]
    if tail is not bracket[-1]:
        bracket.append(tail)
    gaps = [b["ca_s"] - a["ca_s"] for a, b in zip(bracket, bracket[1:])]
    poses = [(row["ca_s"], normalized(row, "presentation_bounds")) for row in candidates]
    middle = [
        {"ca_s": when, "presentation_x": x, "model_x": row["model_offset"][0]}
        for row, (when, (x, y)) in zip(candidates, poses)
        if rest[0] + TOLERANCE_POINTS < x < held[0] - TOLERANCE_POINTS
        and abs(y - rest[1]) <= TOLERANCE_POINTS
    ]
    diagnostic = {
        "status": "unverified",
        "model_layer": layer, "original_samples": len(samples),
        "held_presentation_samples": len(previous_held), "post_cancel_samples": len(candidates),
        "largest_callback_gap_s": max(gaps),
        "first_post_cancel_sample": {"ca_s": poses[0][0], "presentation_offset": poses[0][1],
                                     "model_offset": candidates[0]["model_offset"]},
        "intermediate_presentation_samples": middle,
    }
    if middle:
        diagnostic["status"] = "presentation-transition-sampled"
    elif max(gaps) <= FRAME_GAP_S and all(equals(pose, rest) for _, pose in poses):
        diagnostic["status"] = "at-rest-at-first-sampled-callback"
    else:
        diagnostic["reason"] = "Sampling gaps or non-resting endpoints leave presentation unresolved"
    return diagnostic
