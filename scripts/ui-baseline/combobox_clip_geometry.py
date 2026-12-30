"""Verify pinned NSH f32 geometry for one scroll containing a clipped virtual list.

Input is a single reconstructed mount checkpoint and corresponding live geometry.
Archive/trace origin and the source frame must be authenticated by the caller.
"""

import math
import struct
from dataclasses import dataclass


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def f32(value):
    try:
        return struct.unpack("!f", struct.pack("!f", value))[0]
    except OverflowError:
        return math.copysign(math.inf, value)


def ordered_f32(key):
    bits = (key ^ 0x80000000) if key >= 0x80000000 else (key ^ 0xFFFFFFFF)
    return struct.unpack("!f", bits.to_bytes(4, "big"))[0]


MIN_FLOAT_KEY = 0x00800000
MAX_FLOAT_KEY = 0xFF7FFFFF
ANDROID_DENSITY = 2.625


def android_pixel(points):
    """Invert the pinned emulator's px -> f32 points exactly, without tolerance."""
    px = round(points * ANDROID_DENSITY)
    need(f32(px / ANDROID_DENSITY) == points, "Android coordinate is not on the native pixel grid")
    return px


def native_origins(witnesses):
    origins = {observed - sum(offsets) for offsets, observed in witnesses}
    need(len(origins) == 1, "no one native scroll-content origin matches the live witnesses")
    origin = origins.pop()
    return origin, origin


def add_origins(origin, offsets):
    for offset in offsets:
        origin = f32(origin + offset)
    return origin


def first_key(start, stop, predicate):
    """First ordered, finite f32 key satisfying a monotone predicate."""
    while start < stop:
        midpoint = (start + stop) // 2
        if predicate(ordered_f32(midpoint)):
            stop = midpoint
        else:
            start = midpoint + 1
    return start


def possible_origins(witnesses):
    """All possible post-scroll scene origins consistent with live measurements."""
    start, stop = MIN_FLOAT_KEY, MAX_FLOAT_KEY + 1
    for offsets, observed in witnesses:
        start = first_key(start, stop, lambda origin: add_origins(origin, offsets) >= observed)
        stop = first_key(start, stop, lambda origin: add_origins(origin, offsets) > observed)
        need(start < stop, "no one scroll-content origin matches the live witnesses")
    return ordered_f32(start), ordered_f32(stop - 1)


@dataclass(frozen=True)
class MountNode:
    parent: int
    kind: str
    frame: tuple[float, float, float, float]
    clips: bool = False
    hidden: bool = False
    # The replay adapter must reject transforms and unobserved ancestry.
    # Scroll content translation is handled separately below.


def live_bounds(raw):
    need(set(raw) == {"x", "y", "width", "height", "hidden", "clipped"}, "unknown/missing live keys")
    box = tuple(raw[key] for key in ("x", "y", "width", "height"))
    need(raw["hidden"] is False and type(raw["clipped"]) is bool, "hidden or invalid live geometry")
    need(all(type(v) in (int, float) and math.isfinite(v) and f32(v) == v for v in box)
         and min(box[2:]) > 0, "invalid live f32 geometry")
    need(f32(box[0] + box[2]) > box[0] and f32(box[1] + box[3]) > box[1], "empty live box")
    return box


def exact_inside(inner, outer):
    return all(outer[a] <= inner[a]
               and f32(inner[a] + inner[a + 2]) <= f32(outer[a] + outer[a + 2]) for a in (0, 1))


def prove(nodes, anchors, live, *, native_scroll=False):
    """Require every feasible f32 layout to contain the painted Option and Text."""
    expected = {"viewport", "input", "list", "option", "text"}
    need(set(anchors) == set(live) == expected and len(set(anchors.values())) == len(expected),
         "missing or ambiguous anchored geometry")

    def chain(nid):
        result = []
        while nid != 1:
            need(nid not in result and nid in nodes, "detached, unknown, or cyclic mount parent")
            result.append(nid)
            nid = nodes[nid].parent
        return list(reversed(result))

    paths = {key: chain(nid) for key, nid in anchors.items()}
    relevant = set().union(*paths.values())
    need(all(nodes[nid].kind in {"View", "Input", "Scroll", "Text"}
             and not nodes[nid].hidden
             and all(math.isfinite(v) and f32(v) == v for v in nodes[nid].frame)
             and min(nodes[nid].frame[2:]) > 0 for nid in relevant), "unsupported live mount chain")
    scroller = anchors["list"]
    need([i for i in relevant if nodes[i].kind == "Scroll"] == [scroller], "unexpected nested or outer Scroll")
    need(nodes[anchors["input"]].kind == "Input" and nodes[anchors["text"]].kind == "Text"
         and nodes[anchors["option"]].kind == "View" and nodes[anchors["viewport"]].kind == "View",
         "unexpected marked view kinds")
    for child, parent in (("input", "viewport"), ("option", "list"), ("text", "option")):
        p = paths[parent]
        c = paths[child]
        need(c[:len(p)] == p and len(c) > len(p), f"unexpected logical chain: {child} in {parent}")
    # NSH mounts the overlay in the surface root, outside the fixture View.
    need(paths["list"][0] != paths["input"][0], "popup was not mounted in its own surface-root branch")

    def moves(ids, axis):
        return tuple(nodes[nid].frame[axis] for nid in ids)

    box = {key: live_bounds(val) for key, val in live.items()}
    need(box["viewport"] == (0, 0, f32(1080 / ANDROID_DENSITY), f32(2400 / ANDROID_DENSITY))
         and not live["viewport"]["clipped"], "unexpected full Android viewport")
    need(all(box[key][2:] == nodes[nid].frame[2:] for key, nid in anchors.items()),
         "a measured native box has a different size than the mount checkpoint")
    for key in ("viewport", "input", "list"):
        need(all(add_origins(0., moves(paths[key], a)) == box[key][a] for a in (0, 1)),
             f"{key} origin disagrees with mounted frames")
        need(not live[key]["clipped"] and exact_inside(box[key], box["viewport"]), f"clipped {key}")

    leaves = ("option", "text")
    below_scroll = {
        key: ids[ids.index(scroller) + 1:] for key, ids in paths.items() if scroller in ids
    }
    need(any(nodes[nid].kind == "View" and nodes[nid].clips for nid in below_scroll["option"][:-1]),
         "anonymous clipping view was not witnessed")
    # NSH 0.10/0.11 Agent::layout reads scroll descendants from Android
    # TestAgent.bounds (getLocationInWindow in integer pixels). Non-scrolled
    # anchors above still use scene f32 addition, as did the entire 0.7 trace.
    def units(value):
        return android_pixel(value) if native_scroll else value

    def offset(origin, offsets):
        return origin + sum(map(android_pixel, offsets)) if native_scroll else add_origins(origin, offsets)

    infer = native_origins if native_scroll else possible_origins
    origins = [infer([(tuple(map(units, moves(below_scroll[key], a))), units(box[key][a]))
                      for key in leaves]) for a in (0, 1)]

    checked = set()
    for key in leaves:
        inside = box[key]
        need(exact_inside(inside, box["list"]) and exact_inside(inside, box["viewport"]),
             f"{key} geometrically exceeds its real scroll viewport")
        clipping_ancestors = [nid for nid in paths[key][:-1] if nodes[nid].clips or nid == scroller]
        for nid in clipping_ancestors:
            checked.add(nid)
            path = chain(nid)
            for axis in (0, 1):
                if scroller in path and nid != scroller:
                    offsets = moves(path[path.index(scroller) + 1:], axis)
                    start, end = (offset(x, offsets) for x in origins[axis])
                else:
                    start = end = offset(0, moves(path, axis))
                left = units(inside[axis])
                right = offset(left, (inside[axis + 2],))
                outer_end = offset(start, (nodes[nid].frame[axis + 2],))
                # The inner origin is known. Prove containment at both
                # extremes of the ancestor origin, not just one inferred offset.
                need(end <= left and right <= outer_end,
                     f"{key} genuinely exceeds clipping ancestor {nid} on axis {axis}")
        rounding = any(f32(f32(inside[a] + inside[a + 2]) - inside[a]) != inside[a + 2] for a in (0, 1))
        need(live[key]["clipped"] == (bool(clipping_ancestors) and rounding),
             f"{key} live clipping flag disagrees with exact f32 reconstruction")
    if native_scroll:
        origins = [tuple(f32(px / ANDROID_DENSITY) for px in pair) for pair in origins]
    return {"checked_ancestors": sorted(checked), "possible_scroll_content_origin": origins}
