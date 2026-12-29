"""Check original Android Collapsible frames against the pinned NSH mount trace."""
import json
import math
import re
import struct
from dataclasses import dataclass, field
from pathlib import PurePosixPath

ROOT = 1
FRAME = re.compile(r"Frame \{ id: (\d+), x: ([^,]+), y: ([^,]+), w: ([^,]+), h: ([^ ]+) \}")
CREATE = re.compile(r"Create \{ id: (\d+), kind: (\w+) \}")
INSERT = re.compile(r"Insert \{ parent: (\d+), child: (\d+), before: (?:None|Some\(\d+\)) \}")
DELETE = re.compile(r"(Remove|Delete) \{ id: (\d+) \}")
DETAIL = re.compile(r"(ViewStyle|ViewProps|Text|Events|Image|Canvas) \{ id: (\d+), (.+) \}")
BATCH = re.compile(r"── (.+): (\d+) items")
PRESS = re.compile(r"perf event Press on view (\d+)")
PHASE = re.compile(r"\[(actual|repeat) native test\]")
STRING = r'("(?:[^"\\]|\\.)*")'
EXPECTED_TEXT = ("Shipping address", "Items", "100 Market St, San Francisco", "2x Studio Headphones")
START = "Android component trace start "
BEFORE_SOURCE_PNG = "Android Collapsible source frame before "
AFTER_SOURCE_PNG = "Android Collapsible source frame saved "
SIMPLE = (
    "Appearance { ", "LayoutDirection { ", "TrackStates { ", "Command { id: 1, command: Tokens(",
)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def f32(value):
    return struct.unpack("=f", struct.pack("=f", value))[0]


def field_string(body, name):
    match = re.search(rf"(?:^|[, {{]){name}: Some\({STRING}\)", body)
    return json.loads(match[1]) if match else None


def json_marker(line, prefix):
    if line.startswith(prefix):
        return json.loads(line.removeprefix(prefix))
    return None


@dataclass
class Node:
    kind: str
    parent: int | None = None
    frame: tuple | None = None
    test_id: str | None = None
    label: str | None = None
    text: str | None = None
    expanded: str | None = None
    events: str | None = None
    style: str | None = None
    painted: bool = False


@dataclass
class Scene:
    nodes: dict = field(default_factory=lambda: {ROOT: Node("Root")})
    appearance: str | None = None

    def apply(self, item):
        if m := CREATE.fullmatch(item):
            nid = int(m[1])
            require(nid not in self.nodes, "duplicate live mount ID")
            self.nodes[nid] = Node(m[2])
        elif m := INSERT.fullmatch(item):
            parent, child = map(int, m.groups())
            require(parent in self.nodes and child in self.nodes and child != ROOT, "unbound parent/child")
            self.nodes[child].parent = parent
        elif m := DELETE.fullmatch(item):
            nid = int(m[2])
            require(nid in self.nodes and nid != ROOT, "remove/delete names no live view")
            if m[1] == "Remove":
                self.nodes[nid].parent = None
            else:
                del self.nodes[nid]
        elif m := FRAME.fullmatch(item):
            frame = tuple(f32(float(x)) for x in m.groups()[1:])
            require(all(map(math.isfinite, frame)) and min(frame[2:]) >= 0, "nonfinite/negative native frame")
            self.nodes[int(m[1])].frame = frame
        elif m := DETAIL.fullmatch(item):
            kind, nid, body = m.groups()
            node = self.nodes[int(nid)]
            if kind == "ViewStyle":
                node.style = body
            elif kind == "ViewProps":
                node.test_id = field_string(body, "test_id")
                node.label = field_string(body, "label")
                state = re.search(r"[, {]expanded: Some\((true|false)\)", body)
                node.expanded = state[1] if state else None
            elif kind == "Events":
                node.events = body
            elif kind in ("Image", "Canvas"):
                require(kind == node.kind, "image or canvas content targets a different view kind")
                node.painted = body.startswith("drawing: Drawing { " if kind == "Canvas" else "source: Some(")
            elif m := re.match(rf"text: {STRING}, content: ", body):
                node.text = json.loads(m[1])
        elif item.startswith(SIMPLE):
            if m := re.fullmatch(r"Appearance \{ appearance: (Light|Dark) \}", item):
                self.appearance = m[1].lower()
        else:
            raise ValueError(f"unsupported mount item: {item[:80]}")

    def path(self, nid):
        chain = []
        while nid != ROOT:
            require(nid in self.nodes and nid not in chain, "detached/cyclic mount parent")
            chain.append(nid)
            nid = self.nodes[nid].parent
        return chain

    def connected(self, nid):
        seen = set()
        while nid != ROOT:
            require(nid in self.nodes and nid not in seen, "unbound/cyclic live node")
            seen.add(nid)
            nid = self.nodes[nid].parent
            if nid is None:
                return False
        return True

    def unique(self, parent, attr, value):
        ids = [nid for nid, node in self.nodes.items()
               if getattr(node, attr) == value and self.connected(nid) and parent in self.path(nid)]
        require(len(ids) == 1, f"expected one live {attr} {value!r}, got {ids}")
        return ids[0]

    def corners(self, nid, *, kinds=("View", "Text")):
        x = y = 0.0
        for ancestor in reversed(self.path(nid)):
            node = self.nodes[ancestor]
            require(node.kind in kinds and node.frame is not None, "unsupported or missing ancestor frame")
            style = node.style
            if style:
                require(re.search(r"(?:^|[, {])hidden: false(?:[, }])", style)
                        and "transform: []" in style and "transition: None" in style and "animation: None" in style,
                        "hidden/animated/transformed ancestor")
            dx, dy, width, height = node.frame
            x, y = f32(x + dx), f32(y + dy)
        require(min(width, height) > 0, "empty mounted frame")
        return (x, y, f32(x + width), f32(y + height))


def step_trace(lines):
    batches, events = [], []
    index = 0
    while index < len(lines):
        line = lines[index]
        if m := BATCH.fullmatch(line):
            count = int(m[2])
            end = index + 1 + count
            require(0 < count <= 500 and end <= len(lines), "truncated or excessive mount batch")
            chunk = lines[index + 1:end]
            require(all(s.startswith("   ") for s in chunk), "interrupted or truncated mount batch")
            batches.append((index, m[1], [s[3:] for s in chunk]))
            index = end
            continue
        require(not line.startswith(("── ", "   ")), "unframed or extra mount item")
        if m := PRESS.fullmatch(line):
            events.append((index, int(m[1])))
        index += 1
    return batches, events


def select_case(log, frame, theme):
    phase = frame.parent.name
    require(phase in ("actual", "repeat") and theme in ("light", "dark"), "unsupported phase/theme")
    case = f"collapsible-open-phone-{theme}"
    require(frame.name == case + ".png" and frame.parent.parent.name == "android",
            "unexpected Android Collapsible full PNG path")
    sections = []
    active = None
    for index, line in enumerate(log):
        if match := PHASE.fullmatch(line):
            active = match[1]
        if record := json_marker(line, START):
            sections.append((index, active, record))
    matches = [(i, record) for i, section, record in sections
               if section == phase and record.get("case") == case]
    require(len(matches) == 1, "missing or duplicate exact phase/theme start")
    start, marker = matches[0]
    require(PurePosixPath(marker["output"]) == PurePosixPath(frame.as_posix()),
            "case start disagrees with canonical phase/theme PNG")
    end = next((i for i in range(start + 1, len(log))
                if PHASE.fullmatch(log[i]) or log[i].startswith(START)), len(log))
    window = log[start + 1:end]
    before = [(i, record) for i, line in enumerate(window)
              if (record := json_marker(line, BEFORE_SOURCE_PNG))]
    saved = [(i, record) for i, line in enumerate(window)
             if (record := json_marker(line, AFTER_SOURCE_PNG))]
    require(len(before) == len(saved) == 1 and saved[0][0] > before[0][0],
            "missing, duplicate or truncated source frame markers")
    stop, receipt = before[0]
    identity = {"case": case, "theme": theme, "phase": phase, "output": frame.as_posix()}
    require(set(receipt) == set(identity) | {"regions"} and saved[0][1] == identity
            and all(receipt[key] == value for key, value in identity.items()), "source frame identity mismatch")
    require(not any(line.startswith(("── ", "   ")) for line in window[stop + 1:saved[0][0]]),
            "mount changed between geometry proof and source screenshot")
    return window[:stop], receipt["regions"], theme


def contains(outer, inner):
    return outer[0] <= inner[0] < inner[2] <= outer[2] and outer[1] <= inner[1] < inner[3] <= outer[3]


def prove_collapsible(log, frame, theme):
    lines, measured, theme = select_case(log, frame, theme)
    steps, presses = step_trace(lines)
    button_selector = f"id:form-states-{theme} >> role:button[Toggle details]"
    require(len(steps) == 2 and steps[0][1] == "open(apps/docs/tests/ui-baseline-form-states.tsx)"
            and steps[1][1] == f"press({button_selector})", "missing or unexpected native open/press mount steps")
    scene = Scene()
    for item in steps[0][2]:
        scene.apply(item)
    require(scene.appearance == theme, "native mounted color scheme disagrees with case")
    # The root anchor has ROOT as its ancestor. Use an exact connected lookup instead.
    viewports = [nid for nid, n in scene.nodes.items() if n.test_id == "form-states-" + theme and scene.connected(nid)]
    require(len(viewports) == 1, "missing/ambiguous fixture viewport")
    viewport = viewports[0]
    trigger = scene.unique(viewport, "label", "Toggle details")
    require(scene.nodes[trigger].expanded == "false" and scene.nodes[trigger].events == "events: EventMask([1, 0])",
            "collapsed fixture button did not register the native PRESS handler")
    require(len(presses) == 1 and steps[0][0] < presses[0][0] < steps[1][0] and presses[0][1] == trigger,
            "press is missing, stale, or attributed to another native node")
    for item in steps[1][2]:
        scene.apply(item)
    require(scene.appearance == theme and scene.nodes[trigger].expanded == "true", "same fixture trigger did not expand")
    viewport_corners = scene.corners(viewport)
    require(viewport_corners[:2] == (0.0, 0.0), "viewport is not at the full original display origin")
    content = scene.unique(viewport, "test_id", "collapsible-order-details")
    expected = [(scene.unique(content, "text", text), text) for text in EXPECTED_TEXT]
    clipping = [nid for nid in scene.path(content)[1:]
                if (scene.nodes[nid].style or "").find("overflow_hidden: true") >= 0]
    require(len(clipping) == 1, "Collapsible content is missing its exact clipping wrapper or has an extra clip")
    clip = clipping[0]
    clip_style = scene.nodes[clip].style
    require("border_radius: 0pt" in clip_style
            and "corner_radius: Corners { top_left: None, top_right: None, bottom_right: None, bottom_left: None }" in clip_style,
            "actual clipping wrapper has rounded corners")
    clip_corners = scene.corners(clip)
    require(contains(viewport_corners, clip_corners), "clipping wrapper exceeds the original display")
    require(contains(clip_corners, scene.corners(content)), "actual content exceeds its clipping wrapper")
    leaves = {}
    for nid, text in expected:
        corners = scene.corners(nid)
        actual_clips = [p for p in scene.path(nid)[1:]
                        if "overflow_hidden: true" in (scene.nodes[p].style or "")]
        require(actual_clips == [clip] and contains(clip_corners, corners) and contains(scene.corners(content), corners),
                f"{text} has an unproven clip ancestor or extends outside the measured content")
        leaves[text] = (nid, corners)
    names = {"viewport": viewport, "trigger": trigger, "content": content,
             **{text: value[0] for text, value in leaves.items()}}
    require(set(measured) == set(names), "missing/ambiguous live geometry receipt")
    for name, nid in names.items():
        box = measured[name]
        x, y, _, _ = scene.corners(nid)
        _, _, w, h = scene.nodes[nid].frame
        require((box.get("x"), box.get("y"), box.get("width"), box.get("height")) == (x, y, w, h)
                and box.get("hidden") is False and isinstance(box.get("clipped"), bool),
                f"live geometry receipt does not match actual mounted view: {name}")
    return measured


def require_original_frame_regions(log, frame, theme):
    """Return live regions only after proving one exact saved frame in the native span."""
    try:
        return prove_collapsible(log.read_text(encoding="utf-8").splitlines(), frame.resolve(), theme)
    except (AttributeError, KeyError, OverflowError, TypeError) as error:
        raise ValueError("Invalid Android Collapsible clip trace") from error
