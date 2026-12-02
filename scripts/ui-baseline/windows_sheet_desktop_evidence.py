"""Read a normalized Windows Sheet evidence JSON on stdin and report on stdout."""

import base64
from binascii import Error as Base64Error
import json
from statistics import median
import sys


ENDPOINTS = ("before", "open", "settled")
RGB_THRESHOLD = 8
PIXEL_TOLERANCE = 0.005
ALIGNMENT_MS = 20
MAX_IDLE_MS = 5
MAX_ACQUIRE_MS = 20
UNSUPPORTED = {"DXGI_ERROR_UNSUPPORTED", "DXGI_ERROR_NOT_CURRENTLY_AVAILABLE", "E_ACCESSDENIED"}
CONTROL_COLORS = ((51, 76, 204), (204, 76, 51))


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def rect(value):
    require(len(value) == 4 and all(type(x) is int for x in value), "Malformed screen rectangle")
    l, t, r, b = value
    require(l < r and t < b, "Empty screen rectangle")
    return l, t, r, b


def inside(outer, inner):
    l, t, r, b = outer
    x, y, z, w = inner
    return l <= x < z <= r and t <= y < w <= b


def overlaps(a, b):
    return max(a[0], b[0]) < min(a[2], b[2]) and max(a[1], b[1]) < min(a[3], b[3])


def positive_int(value):
    require(type(value) is int and value > 0, "Expected a positive integer QPC or identifier")
    return value


def strictly_increasing(values):
    return all(a < b for a, b in zip(values, values[1:]))


class PoseCrop:
    """The frozen desktop Sheet pose strips, in client-space RGB order."""

    def __init__(self, target):
        left, top, right, bottom = rect(target["client_screen"])
        monitor = rect(target["output_screen"])
        self.width, height = right - left, bottom - top
        w, h = self.width, height
        self.scan_right = min(w, monitor[2] - left)
        self.span = max(2, w // 100)
        samples = [(w // 24, h // 8, w // 5, h // 6),
                   (w * 7 // 8, h // 2, w * 15 // 16, h * 5 // 8)]
        for y in (h * 24 // 100, h * 32 // 100, h * 53 // 100, h * 65 // 100):
            samples.append((w // 2, y, self.scan_right, y + 1))
        self.lengths = [(x1 - x0) * (y1 - y0) for x0, y0, x1, y1 in samples]
        self.rects = [(left + x0, top + y0, left + x1, top + y1) for x0, y0, x1, y1 in samples]
        require(all(inside(monitor, part) for part in self.rects), "A required pose strip is off-screen")
        self.bytes = 3 * sum(self.lengths)

    def rgb(self, sample):
        encoded = sample["roi_rgb"]
        require(isinstance(encoded, str) and len(encoded) == 4 * ((self.bytes + 2) // 3), "ROI size differs")
        data = base64.b64decode(encoded, validate=True)
        require(len(data) == self.bytes, "ROI size differs")
        return data

    def pose(self, rgb):
        # Match Pillow's integer Rec. 601 conversion used by the Sheet selector.
        gray = [(19595 * r + 38470 * g + 7471 * b + 32768) >> 16
                for r, g, b in zip(rgb[::3], rgb[1::3], rgb[2::3])]
        shade_area, panel_area, *lines = self.lengths
        shade, offset = median(gray[:shade_area]), shade_area + panel_area
        panel = median(gray[shade_area:offset])
        edges = []
        for length in lines:
            row = gray[offset:offset + length]
            offset += length
            edge = next((i + self.width // 2 for i in range(length - self.span + 1)
                         if min(row[i:i + self.span]) >= shade + 5), None)
            if edge is not None:
                edges.append(edge)
        return shade, panel, median(edges) if len(edges) >= 3 else None


def pixel_ratio(a, b):
    require(len(a) == len(b) > 0 and len(a) % 3 == 0, "Invalid paired RGB strips")
    return sum(any(abs(a[i + k] - b[i + k]) > RGB_THRESHOLD for k in (0, 1, 2))
               for i in range(0, len(a), 3)) / (len(a) // 3)


def verify_control(control, target):
    require(positive_int(control["probe_hwnd"]) != target["hwnd"], "Control window equals the Sheet window")
    patch = rect(control["patch_screen"])
    require(inside(target["output_screen"], patch) and not overlaps(target["client_screen"], patch),
            "The control must be on the same monitor outside the application client")
    started, destroyed = (positive_int(control[key]) for key in ("started_qpc", "destroyed_qpc"))
    require(started < destroyed, "Invalid control lifetime")
    colors, stamps = [], []
    for frame in control["frames"]:
        stamp = positive_int(frame["present_qpc"])
        require(started <= stamp < destroyed and type(frame["accumulated_frames"]) is int
                and frame["accumulated_frames"] == 1,
                "Control output was accumulated or outside its lifetime")
        pixel = frame["patch_rgb"]
        require(len(pixel) == 3 and all(type(v) is int and 0 <= v <= 255 for v in pixel),
                "Malformed actual control pixel")
        distances = [max(abs(a - b) for a, b in zip(pixel, color)) for color in CONTROL_COLORS]
        match = min(range(len(distances)), key=distances.__getitem__)
        if distances[match] <= RGB_THRESHOLD and (not colors or colors[-1] != match):
            colors.append(match)
        stamps.append(stamp)
    require(strictly_increasing(stamps) and len(colors) >= 3, "No ordered alternating desktop pixel control")
    return destroyed, len(colors)


def verify_polls(polls, left, right, frequency, crop, *, guard_after=True):
    margin = frequency * ALIGNMENT_MS // 1000
    start, end = left - margin, right + (margin if guard_after else 0)
    window = [p for p in polls if p["end_qpc"] >= start and p["start_qpc"] <= end]
    require(window and window[0]["start_qpc"] <= start and window[-1]["end_qpc"] >= end,
            "Desktop polls do not cover the guarded interval")
    last_end, presents = window[0]["start_qpc"], []
    for poll in window:
        a, b = (positive_int(poll[key]) for key in ("start_qpc", "end_qpc"))
        require(last_end <= a <= b and (a - last_end) * 1000 <= frequency * MAX_IDLE_MS
                and (b - a) * 1000 <= frequency * MAX_ACQUIRE_MS, "Desktop poll coverage has a hole")
        last_end = b
        kind = poll["kind"]
        require(kind in ("desktop", "timeout", "pointer-only"), "Failed Desktop Duplication acquisition")
        stamp, count = poll.get("present_qpc", 0), poll.get("accumulated_frames", 0)
        require(type(stamp) is int and type(count) is int, "Invalid desktop QPC or accumulation count")
        if kind != "desktop":
            require(stamp == count == 0 and "roi_rgb" not in poll, "Non-image poll contains fake frame data")
            continue
        stamp = positive_int(stamp)
        require(count == 1 and a - margin <= stamp <= b, "Desktop image accumulated or has an invalid QPC")
        presents.append((stamp, crop.rgb(poll)))
    require(strictly_increasing([stamp for stamp, _ in presents]), "Nonmonotonic desktop presents")
    return presents, len(window)


def assess_capture(data):
    capability = data["capability"]
    if capability["status"] == "unsupported":
        require(capability["hresult"] in UNSUPPORTED and type(capability["forced"]) is bool,
                "Unrecognized Desktop Duplication failure")
        return {"status": "unsupported", "hresult": capability["hresult"], "forced": capability["forced"]}
    require(capability["status"] == "available" and not capability.get("forced"),
            "No usable Desktop Duplication capability result")
    target = data["target"]
    for key in ("hwnd", "pid", "monitor", "qpc_hz"):
        positive_int(target[key])
    require(target["rotation"] == 0 and isinstance(target["adapter_luid"], str)
            and bool(target["adapter_luid"]), "Unsupported desktop output geometry")
    for key in ("control", "desktop", "wgc", "presentmon"):
        require(data[key]["target"] == target, f"{key} is not bound to the same window, monitor, clock and geometry")

    frequency = target["qpc_hz"]
    margin = frequency * ALIGNMENT_MS // 1000
    require(margin > 0, "Invalid QPC precision")
    crop = PoseCrop(target)
    require(data["rectangles_screen"] == [list(p) for p in crop.rects], "Unexpected layout or order of pose strips")
    destroyed, alternations = verify_control(data["control"], target)

    desktop, wgc, pm = (data[key] for key in ("desktop", "wgc", "presentmon"))
    require(pm["mode"] == "submit" and pm["status"] == "submissions-observed"
            and pm["control"] == "verified" and pm["trace_loss"] is False,
            "Missing attributable PresentMon submit control")
    samples = wgc["closing"]
    times = [positive_int(frame["present_qpc"]) for frame in samples]
    require(len(times) >= 2 and strictly_increasing(times), "Missing original WGC closing timeline")
    i = data["left_wgc_index"]
    require(type(i) is int and 0 <= i < len(times) - 1, "Invalid predeclared adjacent WGC gap")
    left, right = times[i:i + 2]
    require(right - left > 2 * margin and destroyed < left - margin, "No guarded gap after the control")
    scope_start, scope_end = (positive_int(p) for p in pm["scope_qpc"])
    submits = [positive_int(p) for p in pm["closing_submit_qpc"]]
    require(scope_start <= left - margin and right + margin <= scope_end
            and all(scope_start <= p <= scope_end for p in submits)
            and strictly_increasing(submits) and any(left <= p <= right for p in submits),
            "PresentMon close scope does not cover this gap")

    require(wgc["native_endpoints_verified"] is True, "WGC/native endpoint validation is unavailable")
    desktop_before, desktop_open, desktop_settled = (
        positive_int(desktop["endpoints"][phase]["present_qpc"]) for phase in ENDPOINTS)
    wgc_before, wgc_open, wgc_settled = (
        positive_int(wgc["endpoints"][phase]["present_qpc"]) for phase in ENDPOINTS)
    require(destroyed < desktop_before < desktop_open < desktop_settled
            and destroyed < wgc_before < wgc_open == times[0] < times[-1] == wgc_settled,
            "Endpoint QPC order or close boundaries differ")
    end_images = {e: crop.rgb(wgc["endpoints"][e]) for e in ENDPOINTS}
    require(crop.rgb(samples[0]) == end_images["open"] and crop.rgb(samples[-1]) == end_images["settled"],
            "Original WGC close boundary pixels differ")
    endpoint_diffs = {e: pixel_ratio(end_images[e], crop.rgb(desktop["endpoints"][e])) for e in ENDPOINTS}
    require(all(ratio <= PIXEL_TOLERANCE for ratio in endpoint_diffs.values()), "Desktop ROI endpoint differs from WGC")
    light, _, closed_edge = crop.pose(end_images["settled"])
    dark, white, rest = crop.pose(end_images["open"])
    require(closed_edge is None and rest is not None and light - dark >= 32
            and rest + crop.width / 20 + crop.span <= crop.scan_right, "Unmeasurable Sheet endpoint geometry")
    left_rgb, right_rgb = [crop.rgb(sample) for sample in samples[i:i + 2]]
    require(pixel_ratio(left_rgb, right_rgb) > PIXEL_TOLERANCE, "Gap anchors do not show distinct poses")
    presents, polls = verify_polls(desktop["polls"], left, right, frequency, crop)

    def anchor(tick, pixels):
        matches = [t for t, rgb in presents if abs(t - tick) <= margin and pixel_ratio(pixels, rgb) <= PIXEL_TOLERANCE]
        require(len(matches) == 1, "Missing or ambiguous desktop counterpart for a WGC gap anchor")
        return matches[0]

    a, b = anchor(left, left_rgb), anchor(right, right_rgb)
    require(desktop_open <= a < b <= desktop_settled, "Desktop gap anchors are outside the closing endpoints")
    between = [(t, rgb) for t, rgb in presents if a < t < b]
    guarded = [(t, rgb) for t, rgb in between if left + margin < t < right - margin]
    candidates = []
    for t, rgb in guarded:
        shade, panel, edge = crop.pose(rgb)
        progress = (light - shade) / (light - dark)
        if (0.08 < progress < 0.94 and edge is not None and 2 < edge - rest <= crop.width / 20
                and shade < panel < white - 2 and pixel_ratio(left_rgb, rgb) > PIXEL_TOLERANCE
                and pixel_ratio(right_rgb, rgb) > PIXEL_TOLERANCE):
            candidates.append(t)

    summary = {"wgc_gap_qpc": [left, right], "desktop_anchor_qpc": [a, b], "polls": polls,
               "alternating_control_states": alternations, "endpoint_rgb_difference": endpoint_diffs,
               "additional_desktop_present_qpc": [t for t, _ in between],
               "eligible_desktop_only_qpc": candidates, "display_scanout": "unverified"}
    if candidates:
        return {"status": "wgc-omission-observed", **summary}
    if not between:
        return {"status": "sparse-evidence", **summary}
    return {"status": "inconclusive", "reason": "Additional output presents do not establish a guarded Sheet pose", **summary}


def assess(data):
    try:
        return assess_capture(data)
    except (KeyError, TypeError, ValueError, Base64Error) as error:
        return {"status": "inconclusive", "reason": str(error)}


if __name__ == "__main__":
    try:
        evidence = json.load(sys.stdin)
    except ValueError as error:
        print(json.dumps({"status": "inconclusive", "reason": str(error)}, indent=2))
    else:
        print(json.dumps(assess(evidence), indent=2))
