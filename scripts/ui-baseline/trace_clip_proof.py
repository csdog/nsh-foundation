"""Replay source-frame evidence for the Android Trace disclosure diagnostic."""

import argparse
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
import math
from pathlib import Path, PurePosixPath
import re

from PIL import Image

from collapsible_clip_trace import DETAIL, PHASE, Scene, contains, f32, json_marker, require, step_trace


START = "Android Trace diagnostic start "
BEFORE = "Android Trace diagnostic before frame "
SAVED = "Android Trace diagnostic saved frame "
LINES = ("$ node --version", "v24.18.0")
CORNER_DEFAULTS = "corner_radius: Corners { top_left: None, top_right: None, bottom_right: None, bottom_left: None }"
SCROLL_CONFIG = re.compile(
    r"ScrollConfig \{ id: (\d+), horizontal: false, scrollbar_visible: (?:true|false), replaced: false, "
    r"scroll_value: None, pull_value: None, keyboard_dismiss: None, mirrored: false \}"
)
SCROLL_CONTENT = re.compile(r"ScrollContent \{ id: (\d+), size: Size \{ width: ([^ ]+)pt, height: ([^ ]+)pt \} \}")
OVERFLOW = re.compile(
    r"Overflow \{ id: (\d+), extent: (?:None|Some\(Bounds \{ origin: Point \{ x: [^ ]+pt, y: [^ ]+pt \}, "
    r"size: Size \{ width: [^ ]+pt, height: [^ ]+pt \} \}\)) \}"
)
PREVIOUS_FAILURE = re.compile(
    r"^✗ \.nsh/ui-baseline-native\.test\.ts › trace-disclosure-open-phone-light \([0-9.]+s\)$"
)
COMMIT = re.compile(r"perf commit: .*?, (\d+) mount items, \d+ nodes")


class TraceScene(Scene):
    def __init__(self):
        super().__init__()
        self.vertical_scrolls = set()
        self.scroll_content = {}
        self.props = {}

    def apply(self, item):
        if match := SCROLL_CONFIG.fullmatch(item):
            node = int(match[1])
            require(self.nodes[node].kind == "Scroll", "scroll config applies to a non-scroll view")
            self.vertical_scrolls.add(node)
        elif match := SCROLL_CONTENT.fullmatch(item):
            node = int(match[1])
            require(self.nodes[node].kind == "Scroll", "scroll content applies to a non-scroll view")
            self.scroll_content[node] = tuple(f32(float(value)) for value in match.groups()[1:])
        elif match := OVERFLOW.fullmatch(item):
            # Layout overflow metadata is separate from the clipping style and viewport.
            require(int(match[1]) in self.nodes, "overflow metadata names no live view")
        else:
            super().apply(item)
            if (match := DETAIL.fullmatch(item)) and match[1] == "ViewProps":
                self.props[int(match[2])] = match[3]

    def corners(self, nid):
        for ancestor in self.path(nid):
            style = self.nodes[ancestor].style or ""
            require(not style or re.search(r"(?:^|[, {])opacity: 1(?:\.0)?(?:[, }])", style),
                    "Trace paint has a translucent ancestor")
            require("clip_path: Some" not in style
                    and ("mask_images:" not in style or "mask_images: []" in style),
                    "Trace has an unsupported clip path or mask")
            props = self.props.get(ancestor)
            require(props is None or "hidden: false, live_region:" in props, "Trace has a hidden ancestor")
        return super().corners(nid, kinds=("View", "Text", "Scroll"))

    def clips(self, nid):
        return [node for node in self.path(nid)[1:] if
                self.nodes[node].kind == "Scroll" or "overflow_hidden: true" in (self.nodes[node].style or "")]

    def live_layout(self, nid):
        x, y, right, bottom = self.corners(nid)
        _, _, width, height = self.nodes[nid].frame
        clipped = False
        for ancestor in self.clips(nid):
            l, t, r, b = self.corners(ancestor)
            clipped |= (max(x, l), max(y, t), f32(min(right, r) - max(x, l)),
                        f32(min(bottom, b) - max(y, t))) != (x, y, width, height)
        return {"x": x, "y": y, "width": width, "height": height, "hidden": False, "clipped": clipped}


def find_frame(log, frame, theme, *, review=False):
    phase = frame.parent.name
    case = f"trace-disclosure-open-phone-{theme}"
    members = ("android", phase, f"{case}.png") if review else ("trace-diagnostics", phase, f"{case}-visibility-unverified.png")
    start_marker, before_marker, saved_marker = (
        (marker.replace("diagnostic", "review") for marker in (START, BEFORE, SAVED)) if review else (START, BEFORE, SAVED)
    )
    require(phase in ("actual", "repeat") and theme in ("light", "dark") and frame.parts[-3:] == members,
            "expected a full Android Trace diagnostic frame path")
    active_phase = None
    starts = []
    for i, line in enumerate(log):
        if match := PHASE.fullmatch(line):
            active_phase = match[1]
        if marker := json_marker(line, start_marker):
            starts.append((i, active_phase, marker))
    indices = [i for i, section, marker in starts if section == phase and marker.get("case") == case]
    require(len(indices) == 1, "missing or duplicate Android Trace diagnostic case")
    start = indices[0]
    header = json_marker(log[start], start_marker)
    identity = {"case": case, "phase": phase, "theme": theme, "output": header["output"]}
    output = PurePosixPath(identity["output"])
    require(header == identity and output.is_absolute() and output.parts[-3:] == members,
            "Trace frame identity differs from its mount trace")
    require(not review or output == PurePosixPath(frame.resolve()),
            "Trace review did not capture the original frame at its claimed path")
    end = next((i for i in range(start + 1, len(log))
                if PHASE.fullmatch(log[i]) or log[i].startswith(start_marker)), len(log))
    span = log[start + 1:end]
    before = [(i, record) for i, line in enumerate(span) if (record := json_marker(line, before_marker))]
    saved = [(i, record) for i, line in enumerate(span) if (record := json_marker(line, saved_marker))]
    require(len(before) == len(saved) == 1 and before[0][0] < saved[0][0], "missing or duplicate native frame receipt")
    start_frame, measured = before[0]
    saved_frame = dict(saved[0][1])
    digest = saved_frame.pop("sha256", None) if review else None
    require(not review or isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest),
            "missing original Trace frame digest")
    require(measured == saved_frame and set(measured) == set(identity) | {"regions", "trigger"}
            and all(measured[key] == value for key, value in identity.items()), "Trace before/saved receipts differ")
    require(not any(line.startswith(("── ", "   ", "perf event ", "perf commit:"))
                    for line in span[start_frame + 1:saved[0][0]]),
            "native mount or input changed between Trace frame receipts")
    native = span[:start_frame]
    # The runner can print the previous light failure after it announces dark.
    if theme == "dark" and native and PREVIOUS_FAILURE.fullmatch(native[0]):
        require(len(native) >= 4 and native[1].startswith(
            "    Expected id:visual-details-trace-disclosure-open-light >> "
        ) and native[2].startswith("    at <anonymous>") and native[3].startswith("    on screen: "),
            "incomplete previous Trace test report")
        native = native[4:]
    return native, measured, digest


def mounted_trace_regions(lines, receipt, theme):
    root_selector = f"id:visual-details-trace-disclosure-open-{theme}"
    trigger_selector = f"{root_selector} >> id:trace-trigger"
    disclosure_selector = f"{root_selector} >> id:trace-disclosure"
    batches, presses = step_trace(lines)
    require(len(batches) == 2 and batches[0][1] == "open(apps/docs/tests/ui-visual-component-details.tsx)"
            and batches[1][1] == f"press({trigger_selector})", "unexpected mount steps for Trace")
    require([int(match[1]) for line in lines if (match := COMMIT.fullmatch(line))]
            == [len(batch[2]) for batch in batches], "Trace mount batches differ from native commit counts")
    scene = TraceScene()
    for item in batches[0][2]:
        scene.apply(item)
    viewport = fixture_viewport(scene, root_selector.removeprefix("id:"))
    trigger = scene.unique(viewport, "test_id", "trace-trigger")
    trigger_view = scene.nodes[trigger]
    require(scene.appearance == theme and trigger_view.expanded == "false"
            and trigger_view.events == "events: EventMask([1, 0])", "closed Trace has no native button press binding")
    require(len(presses) == 1 and presses[0][1] == trigger and batches[0][0] < presses[0][0] < batches[1][0],
            "missing matching native Trace press")
    require(not any(node.test_id == "trace-disclosure" for node in scene.nodes.values()), "Trace output was mounted before input")
    closed_clips = {node for node, view in scene.nodes.items() if view.frame is not None and view.frame[3] == 0
                    and "overflow_hidden: true" in (view.style or "") and viewport in scene.path(node)}
    for item in batches[1][2]:
        scene.apply(item)
    require(scene.appearance == theme and scene.nodes[trigger] is trigger_view and trigger_view.expanded == "true"
            and "role: Button," in scene.props.get(trigger, ""), "same Trace button did not expand")
    state = receipt["trigger"]
    require(state.get("role") == "button" and state.get("expanded") is True and state.get("disabled") is False
            and state.get("label") == trigger_view.label == "Ran node --version", "live Trace trigger receipt disagrees")
    disclosure = scene.unique(viewport, "test_id", "trace-disclosure")
    actual = {root_selector: viewport, trigger_selector: trigger, disclosure_selector: disclosure}
    headers = scene.clips(disclosure)
    require(len(headers) == 1 and headers[0] in closed_clips, "missing original Trace reveal wrapper")
    reveal = headers[0]
    style = scene.nodes[reveal].style
    require("border_radius: 0pt" in style and CORNER_DEFAULTS in style, "Trace has an unsupported rounded reveal")
    for line in LINES:
        leaf = scene.unique(disclosure, "text", line)
        actual[f"{disclosure_selector} >> text:{line}"] = leaf
    measured = receipt["regions"]
    require(set(actual) == set(measured), "missing or additional Trace layout regions")
    require(scene.corners(viewport)[:2] == (0, 0) and
            all(scene.live_layout(node) == measured[key] for key, node in actual.items()),
            "Trace live geometry differs from replayed mount frames")

    wrapper = scene.corners(reveal)
    require(contains(scene.corners(viewport), wrapper), "Trace reveal lies outside the measured viewport")
    require(not scene.clips(trigger) and contains(scene.corners(viewport), scene.corners(trigger)),
            "Trace trigger extends beyond its visible fixture")
    output = []
    scrolls = set()
    for key in actual:
        if " >> text:" not in key:
            continue
        node = actual[key]
        clips = scene.clips(node)
        require(len(clips) == 2 and clips[1] == reveal and clips[0] in scene.vertical_scrolls,
                "Trace leaf has an unknown clip ancestor or is missing its vertical scroll")
        scroll = clips[0]
        scrolls.add(scroll)
        require(scene.nodes[scroll].frame[2:] == scene.scroll_content.get(scroll),
                "Trace scroll can offset its content or lacks exact scroll metrics")
        scroll_style = scene.nodes[scroll].style or ""
        require(not scroll_style or ("border_radius: 0pt" in scroll_style and CORNER_DEFAULTS in scroll_style),
                "Trace vertical scroll has unsupported rounded geometry")
        bounds = scene.corners(node)
        require(contains(wrapper, scene.corners(scroll)) and contains(scene.corners(disclosure), bounds)
                and all(contains(scene.corners(clip), bounds) for clip in clips),
                "Trace text is genuinely clipped by the reveal or scroll")
        output.append(bounds)
    require(len(scrolls) == 1 and output[0][3] <= output[1][1], "Trace output must show both lines in order in one scroll")
    return scene.corners(viewport), wrapper, scene.corners(scrolls.pop()), output


def fixture_viewport(scene, test_id):
    nodes = [node for node, view in scene.nodes.items() if view.test_id == test_id and scene.connected(node)]
    require(len(nodes) == 1, "missing or ambiguous Trace fixture viewport")
    return nodes[0]


def require_frame_foreground(frame, theme, viewport, text_bounds):
    with Image.open(frame) as original:
        require(original.format == "PNG" and original.size == (1080, 2400), "expected unmodified full Android PNG")
        image = original.convert("L")
    sx, sy = image.width / viewport[2], image.height / viewport[3]
    require(math.isfinite(sx) and math.isfinite(sy) and abs(sx - sy) < 0.02,
            "Android frame does not match the measured viewport")
    for left, top, right, bottom in text_bounds:
        l, t, r, b = (round(left * sx), round(top * sy), round(right * sx), round(bottom * sy))
        require(0 <= l < r <= image.width and 0 <= t < b <= image.height, "Trace text lies outside the original frame")
        pixels = image.crop((l, t, r, b)).get_flattened_data()
        background = Counter(pixels).most_common(1)[0][0]
        polarity = 1 if theme == "light" else -1
        ink = [divmod(i, r - l) for i, color in enumerate(pixels) if (background - color) * polarity >= 40]
        require(len({y for y, _ in ink}) >= math.ceil(4 * sy)
                and len({x for _, x in ink}) >= math.ceil(16 * sx), "Trace line lacks visible glyphs in the original frame")


def replay(log, frame, theme, *, review=False):
    """Return verified mounted rectangles and check the full source frame without writing it."""
    try:
        lines, receipt, digest = find_frame(log, frame, theme, review=review)
        viewport, reveal, scroll, text = mounted_trace_regions(lines, receipt, theme)
        original = frame.read_bytes()
        require(not review or sha256(original).hexdigest() == digest, "original Trace frame digest differs")
        require_frame_foreground(BytesIO(original), theme, viewport, text)
        return {"phase": frame.parent.name, "theme": theme, "viewport": viewport,
                "reveal": reveal, "scroll": scroll, "text": dict(zip(LINES, text))}
    except (AttributeError, KeyError, OverflowError, TypeError) as error:
        raise ValueError(f"Invalid Trace evidence for {frame.name}: {error}") from error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path, help="extracted isolated Trace diagnostic artifact")
    evidence = parser.parse_args().evidence
    lines = (evidence / "capture.log").read_text(encoding="utf-8").splitlines()
    print(json.dumps([
        replay(lines, evidence / "trace-diagnostics" / phase / f"trace-disclosure-open-phone-{theme}-visibility-unverified.png", theme)
        for phase in ("actual", "repeat") for theme in ("light", "dark")
    ], indent=2))


if __name__ == "__main__":
    main()
