"""Require native rounded-Card containment for the Android small fixture."""

from collections import Counter
from math import hypot
from pathlib import PurePosixPath
import json
import re

from collapsible_clip_trace import PHASE, Scene, contains, f32, step_trace


START = "Android Card trace start "
BEFORE = "Android Card trace before frame "
SAVED = "Android Card trace saved frame "

TEXT = (
    "Scheduled reports", "Weekly snapshots. No more manual exports.",
    "Choose a schedule (daily, or weekly).", "Send to channels or specific teammates.",
    "Include charts, tables, and key metrics.",
)
ACTIONS = ("Set up scheduled reports", "See what's new")
CORNERS = "corner_radius: Corners { top_left: None, top_right: None, bottom_right: None, bottom_left: None }"
ZERO_BORDERS = "borders: Borders { widths: Edges { top: 0pt, right: 0pt, bottom: 0pt, left: 0pt },"
OUTER_RING = re.compile(
    r"effects: Some\(Effects \{ box_shadows: \[BoxShadow \{ "
    r"offset_x: 0pt, offset_y: 0pt, blur: 0pt, spread: 1pt, color: Color\(\d+\), inset: false \},"
)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def marker(line, prefix):
    return json.loads(line.removeprefix(prefix)) if line.startswith(prefix) else None


def rounded_inside(outer, child, radius):
    if not contains(outer, child):
        return False
    left, top, right, bottom = outer
    x0, y0, x1, y1 = child
    return all(
        hypot(max(left + radius - x, x - (right - radius), 0),
              max(top + radius - y, y - (bottom - radius), 0)) < radius
        for x in (x0, x1) for y in (y0, y1)
    )


def card_scene(lines, theme):
    batches, presses = step_trace(lines)
    require(not presses and len(batches) == 1
            and batches[0][1] == "open(apps/docs/tests/ui-visual-component-details.tsx)",
            "missing or changing Android Card mount checkpoint")
    scene = Scene()
    roles = {}
    for item in batches[0][2]:
        scene.apply(item)
        if p := re.match(r"ViewProps \{ id: (\d+), .*?\brole: (\w+)", item):
            roles[int(p[1])] = p[2]
    require(scene.appearance == theme, "Card mount theme disagrees with case")
    roots = [nid for nid, node in scene.nodes.items()
             if node.test_id == f"visual-details-card-small-{theme}" and scene.connected(nid)]
    require(len(roots) == 1, "missing or ambiguous Card fixture viewport")
    root, = roots
    card = scene.unique(root, "test_id", "card-small")
    viewport = scene.corners(root)
    require(viewport == (0., 0., f32(1080 / 2.625), f32(2400 / 2.625)), "Card is outside the full original viewport")
    descendants = [nid for nid in scene.nodes if nid != card and scene.connected(nid) and card in scene.path(nid)]
    text_ids = [nid for nid in descendants if scene.nodes[nid].kind == "Text"]
    button_ids = [nid for nid in descendants if roles.get(nid) == "Button"]
    require(Counter(scene.nodes[nid].text for nid in text_ids) == Counter((*TEXT, *ACTIONS)),
            "incomplete or unexpected mounted Card text")
    require(Counter(scene.nodes[nid].label for nid in button_ids) == Counter(ACTIONS),
            "incomplete or unexpected mounted Card actions")
    # NSH mounts SVGs as Canvas when its native SVG feature is enabled, Image otherwise.
    icons = [nid for nid in descendants if scene.nodes[nid].kind in ("Image", "Canvas")]
    row_texts = [scene.unique(card, "text", line) for line in TEXT[2:]]
    require(all(scene.nodes[nid].painted for nid in icons)
            and Counter(scene.nodes[nid].parent for nid in icons)
            == Counter(scene.nodes[nid].parent for nid in row_texts),
            "expected one mounted chevron beside each Card list item")
    card_box = scene.corners(card)
    require(contains(viewport, card_box), "Card extends outside its viewport")
    relevant = {i for nid in (*text_ids, *button_ids, *icons) for i in scene.path(nid)}
    require({i for i in relevant if scene.nodes[i].style and
             "overflow_hidden: true" in scene.nodes[i].style} == {card},
            "unexpected Card overflow ancestor")
    require(all(not (style := scene.nodes[i].style) or
                "effects: None" in style or "clip_path: None" in style for i in relevant),
            "unexpected path clipping in Card ancestry")
    style = scene.nodes[card].style
    require(style and "border_radius: 24pt," in style and CORNERS in style
            and "continuous_corners: false" in style, "unexpected Card rounded clipping shape")
    # Android clips children inside a uniform rounded border. The stock
    # Card has four zero border widths and paints its ring as an outer shadow.
    require(ZERO_BORDERS in style, "Card border changes the established rounded clip")
    require(OUTER_RING.search(style) is not None, "unexpected Card ring representation")
    require(all(rounded_inside(card_box, scene.corners(nid), 24.) for nid in (*text_ids, *button_ids)),
            "mounted Card text or action actually exceeds the rounded clip")
    require(all(rounded_inside(card_box, scene.corners(nid, kinds=("View", "Canvas", "Image")), 24.)
                for nid in icons), "mounted Card chevron exceeds the rounded clip")
    queries = {"viewport": root, "id:card-small": card}
    queries.update({f"text:{text}": scene.unique(card, "text", text) for text in TEXT})
    queries.update({f"role:button[{label}]": scene.unique(card, "label", label) for label in ACTIONS})
    return {key: (scene.corners(nid), scene.nodes[nid].frame) for key, nid in queries.items()}


def require_card_original_frame(log, frame, theme):
    require(frame.is_file(), "missing Card original PNG")
    try:
        lines = log.read_text(encoding="utf-8").splitlines()
        phase = frame.parent.name
        key = f"card-small-phone-{theme}"
        identity = {"case": key, "theme": theme, "phase": phase, "output": frame.resolve().as_posix()}
        require(phase in ("actual", "repeat") and theme in ("light", "dark")
                and frame.name == key + ".png" and frame.parts[-3] == "android", "invalid Card frame scope")
        starts = []
        current = None
        for index, line in enumerate(lines):
            if match := PHASE.fullmatch(line):
                current = match[1]
            if item := marker(line, START):
                if current == phase and item.get("case") == key:
                    starts.append((index, item))
        require(len(starts) == 1 and starts[0][1] == identity, "unbound Card trace start")
        first = starts[0][0]
        end = next((i for i in range(first + 1, len(lines))
                    if PHASE.fullmatch(lines[i]) or lines[i].startswith((START, "Android Combobox trace start ",
                                                                        "Android component trace start "))), len(lines))
        segment = lines[first + 1:end]
        before = [(i, item) for i, line in enumerate(segment) if (item := marker(line, BEFORE))]
        saved = [(i, item) for i, line in enumerate(segment) if (item := marker(line, SAVED))]
        require(len(before) == len(saved) == 1 and saved[0][1] == identity and before[0][0] < saved[0][0],
                "missing or unordered Card original frame boundaries")
        start, receipt = before[0]
        require(set(receipt) == {*identity, "regions"} and all(receipt[k] == v for k, v in identity.items()),
                "Card geometry is for another source frame")
        require(not any(line.startswith(("── ", "   ")) for line in segment[start + 1:saved[0][0]]),
                "Card layout changed during screenshot")
        expected = card_scene(segment[:start], theme)
        measured = receipt["regions"]
        require(set(measured) == set(expected), "unbound measured Card query set")
        for name, (corners, mounted) in expected.items():
            x, y, w, h = (*corners[:2], *mounted[2:])
            rounding = (f32(corners[2] - x) != w or f32(corners[3] - y) != h)
            clipped = name not in ("viewport", "id:card-small") and rounding
            require(measured[name] == dict(x=x, y=y, width=w, height=h, hidden=False, clipped=clipped),
                    f"Card live geometry differs from rounded mount proof: {name}")
    except (ValueError, TypeError, KeyError, IndexError) as error:
        raise ValueError(f"Invalid Android Card clip proof for {frame.name}: {error}") from error
