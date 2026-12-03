"""Verify original Android Combobox frames against NSH 0.7.0 mount evidence."""

import json
import re
from dataclasses import dataclass
from pathlib import PurePosixPath

from combobox_clip_geometry import MountNode, f32, need, prove


PHASE = re.compile(r"\[(actual|repeat) native test\]")
BATCH = re.compile(r"── (.+): (\d+) items")
PRESS = re.compile(r"perf event Press on view (\d+)")
CREATE = re.compile(r"Create \{ id: (\d+), kind: (\w+) \}")
INSERT = re.compile(r"Insert \{ parent: (\d+), child: (\d+), before: (?:None|Some\(\d+\)) \}")
DELETE = re.compile(r"(Remove|Delete) \{ id: (\d+) \}")
FRAME = re.compile(r"Frame \{ id: (\d+), x: ([^,]+), y: ([^,]+), w: ([^,]+), h: ([^ ]+) \}")
RECORD = re.compile(r"(\w+) \{ id: (\d+), (.+) \}")
STRING = r'"(?:[^"\\]|\\.)*"'
START = "Android Combobox trace start "
BEFORE = "Android Combobox trace before frame "
SAVED = "Android Combobox trace saved frame "
SELECTED = "Android Combobox trace selected "

# These alter content, events, ordering metadata or a scroll offset. Exact
# current scroll-content origins are independently constrained by live boxes.
KNOWN_NODE_RECORDS = {
    "TrackStates", "ProjectStates", "Overflow", "ScrollContent", "ScrollBy",
    "ScrollBehavior", "Input", "InputValue", "InputContent",
}
KNOWN_PACKETS = ("TreeOrder(", "Keymap(")
KEYBOARD_OPACITY = re.compile(
    r"LayoutAnimation\(LayoutAnimation \{ create: None, update: Some\(LayoutTransition "
    r"\{ curve: Keyboard, property: Opacity, duration_ms: [0-9.]+, delay_ms: [0-9.]+ \}\), delete: None \}\)"
)
KNOWN_COMMANDS = ("Tokens(", "Focus", "Blur", "SetSelection {", "ScrollTo {")


@dataclass
class TraceNode:
    kind: str
    parent: int | None = None
    frame: tuple | None = None
    clips: bool = False
    square: bool = True
    hidden: bool = False
    plain_transform: bool = True
    motion_transform: int | None = None
    role: str | None = None
    label: str | None = None
    test_id: str | None = None
    text: str | None = None
    controls: int | None = None
    expanded: str | None = None
    events: int = 0
    seen_scroll_config: bool = False


def field(body, name, pattern):
    match = re.search(rf"(?:^|[, {{]){name}: ({pattern})(?=[, }}]|$)", body)
    return match[1] if match else None


def optional_string(body, name):
    match = field(body, name, rf"Some\({STRING}\)|None")
    return json.loads(match[5:-1]) if match and match != "None" else None


def marker(line, tag):
    return json.loads(line.removeprefix(tag)) if line.startswith(tag) else None


class Replay:
    def __init__(self):
        self.nodes = {1: TraceNode("Root")}
        self.appearance = None
        self.animation = {}

    def mount(self, item):
        if match := CREATE.fullmatch(item):
            nid = int(match[1])
            need(nid not in self.nodes, "duplicate live mount view")
            self.nodes[nid] = TraceNode(match[2])
        elif match := INSERT.fullmatch(item):
            parent, child = map(int, match.groups())
            need(parent in self.nodes and child in self.nodes and child != 1, "unresolved mount insertion")
            self.nodes[child].parent = parent
        elif match := DELETE.fullmatch(item):
            nid = int(match[2])
            need(nid in self.nodes and nid != 1, "unresolved mount deletion")
            if match[1] == "Delete":
                del self.nodes[nid]
            else:
                self.nodes[nid].parent = None
        elif match := FRAME.fullmatch(item):
            self.nodes[int(match[1])].frame = tuple(f32(float(v)) for v in match.groups()[1:])
        elif match := re.fullmatch(r"Appearance \{ appearance: (Light|Dark) \}", item):
            self.appearance = match[1].lower()
        elif item.startswith("Animation("):
            self.add_animation(item)
        elif item == "LayoutDirection { rtl: false }" or item.startswith(KNOWN_PACKETS) or KEYBOARD_OPACITY.fullmatch(item):
            pass
        elif match := RECORD.fullmatch(item):
            self.node_record(match[1], self.nodes[int(match[2])], match[3])
        else:
            raise ValueError(f"unsupported native mount item: {item[:96]}")

    def add_animation(self, item):
        if match := re.fullmatch(r"Animation\((CreateValue|Set) \{ node: (\d+), value: (-?[0-9.]+) \}\)", item):
            nid = int(match[2])
            need((nid in self.animation) == (match[1] == "Set")
                 and (nid not in self.animation or self.animation[nid][0] == "value"),
                 "unbound or incompatible animation value")
            self.animation[nid] = ("value", f32(float(match[3])))
        elif match := re.fullmatch(
            r"Animation\(CreateInterpolate \{ node: (\d+), input: (\d+), input_range: \[0\.0, 1\.0\], "
            r"output: Numbers\(\[1\.0, 0\.0\]\), extrapolate_left: Clamp, extrapolate_right: Clamp, easing: Linear \}\)",
            item,
        ):
            nid, value = map(int, match.groups())
            need(nid not in self.animation and value in self.animation, "unbound animation interpolation")
            self.animation[nid] = ("reverse-unit", value)
        elif match := re.fullmatch(r"Animation\(CreateMath \{ node: (\d+), op: (Mul|Add), a: Node\((\d+)\), b: Node\((\d+)\) \}\)", item):
            nid, left, right = int(match[1]), int(match[3]), int(match[4])
            need(nid not in self.animation and left in self.animation and right in self.animation, "unbound animation math")
            self.animation[nid] = (match[2], left, right)
        else:
            raise ValueError("unmodeled native animation at clipping checkpoint")

    def animation_value(self, nid):
        operation, *inputs = self.animation[nid]
        if operation == "value":
            return inputs[0]
        if operation == "reverse-unit":
            return f32(1. - min(1., max(0., self.animation_value(inputs[0]))))
        left, right = map(self.animation_value, inputs)
        return f32(left * right if operation == "Mul" else left + right)

    def node_record(self, kind, node, body):
        if kind == "ViewStyle":
            hidden = field(body, "hidden", "true|false")
            overflow = field(body, "overflow_hidden", "true|false")
            need(hidden is not None and overflow is not None, "unrecognized native style")
            node.hidden, node.clips = hidden == "true", overflow == "true"
            corners = r"Corners \{ top_left: (?:None|Some\(0pt\)), top_right: (?:None|Some\(0pt\)), " \
                r"bottom_right: (?:None|Some\(0pt\)), bottom_left: (?:None|Some\(0pt\)) \}"
            node.square = field(body, "border_radius", "0pt") is not None and field(body, "corner_radius", corners) is not None
            node.plain_transform = (
                field(body, "transform", r"\[\]|\[TransformOp \{ kind: TranslateY, value: 0\.0 \}\]") is not None
                and field(body, "transition", "None") is not None
                and field(body, "animation", "None") is not None
                and (field(body, "effects", "None") is not None
                     or ("effects: Some(Effects {" in body and field(body, "clip_path", "None") is not None))
            )
        elif kind == "ViewProps":
            node.role = field(body, "role", r"\w+")
            if node.role == "None":
                node.role = None
            node.label = optional_string(body, "label")
            node.test_id = optional_string(body, "test_id")
            controls = field(body, "controls", r"Some\(\d+\)|None")
            node.controls = int(controls[5:-1]) if controls and controls != "None" else None
            node.expanded = field(body, "expanded", r"Some\((?:true|false)\)|None")
        elif kind == "AccessibilityLabel":
            node.label = optional_string(body, "label")
        elif kind == "Text":
            match = re.match(rf"text: ({STRING}), content: ", body)
            need(match is not None, "unexpected native text")
            node.text = json.loads(match[1])
        elif kind == "Events":
            match = re.fullmatch(r"events: EventMask\(\[(\d+), \d+\]\)", body)
            need(match is not None, "unexpected native event mask")
            node.events = int(match[1])
        elif kind == "ScrollConfig":
            need(node.kind == "Scroll" and field(body, "horizontal", "false") is not None
                 and field(body, "mirrored", "false") is not None, "unsupported popup Scroll")
            node.seen_scroll_config = True
        elif kind == "AnimationBindings":
            if body in ("bindings: []",) or re.fullmatch(r"bindings: \[\(Opacity, \d+\)\]", body):
                node.motion_transform = None
            elif match := re.fullmatch(r"bindings: \[\(Transform\(0\), (\d+)\)\]", body):
                node.motion_transform = int(match[1])
            else:
                raise ValueError("unmodeled native transform binding")
        elif kind in KNOWN_NODE_RECORDS:
            pass
        elif kind == "Command" and body.startswith("command: ") and body[9:].startswith(KNOWN_COMMANDS):
            pass
        else:
            raise ValueError(f"unsupported native mount record: {kind}")

    def attached(self, nid):
        marked = set()
        while nid != 1 and nid is not None:
            need(nid in self.nodes and nid not in marked, "unresolved or cyclic mount ancestry")
            marked.add(nid)
            nid = self.nodes[nid].parent
        return nid == 1

    def choose(self, predicate):
        matched = [nid for nid, node in self.nodes.items() if predicate(node) and self.attached(nid)]
        need(len(matched) == 1, f"expected one connected native anchor: {matched}")
        return matched[0]

    def checkpoint(self, theme):
        need(self.appearance == theme, "native mount appearance disagrees with the case")
        viewport = self.choose(lambda node: node.test_id == f"form-states-{theme}")
        editor = self.choose(lambda node: node.role == "Combobox" and node.label == "Framework")
        popup = self.choose(lambda node: node.role == "Listbox")
        option = self.choose(lambda node: node.role == "Option" and node.label == "Nuxt.js")
        text = self.choose(lambda node: node.kind == "Text" and node.text == "Nuxt.js")
        need(self.nodes[editor].controls == popup and self.nodes[editor].expanded == "Some(true)",
             "editor does not own this expanded popup")
        need(self.nodes[popup].seen_scroll_config and self.nodes[option].events & 1,
             "native scroll or option Press handler was not witnessed")
        # Pull only relevant nodes into the geometry proof, keeping each true ancestor.
        anchors = {"viewport": viewport, "input": editor, "list": popup, "option": option, "text": text}
        selected = {}
        for nid in anchors.values():
            while nid != 1 and nid not in selected:
                node = self.nodes[nid]
                need(node.parent is not None and node.frame is not None and node.plain_transform,
                     "missing, detached, clipped by path, or transformed native ancestor")
                need(node.motion_transform is None or self.animation_value(node.motion_transform) == 0.,
                     "native transform binding is not settled at zero")
                need(not (node.clips or node.kind == "Scroll") or node.square,
                     f"native clipping ancestor {nid} has rounded corners")
                selected[nid] = MountNode(node.parent, node.kind, node.frame, node.clips, node.hidden)
                nid = node.parent
        need(any(n.kind == "View" and n.clips and self.nodes[nid].test_id is None
                 and self.nodes[nid].role is None for nid, n in selected.items()),
             "missing anonymous native clipping View")
        return selected, anchors


def verify_trace_frame(lines, phase, theme):
    """Validate one original frame and subsequent real selection in the same case."""
    need(phase in ("actual", "repeat") and theme in ("light", "dark"), "invalid phase/theme")
    key = f"combobox-filtered-phone-{theme}"
    sections = []
    active = None
    for index, line in enumerate(lines):
        if match := PHASE.fullmatch(line):
            active = match[1]
        if start := marker(line, START):
            sections.append((index, active, start))
    starts = [(index, start) for index, p, start in sections if p == phase and start.get("case") == key]
    need(len(starts) == 1, "missing or duplicate trace start")
    start_index, start = starts[0]
    output = PurePosixPath(start["output"])
    need(set(start) == {"case", "output"} and output.is_absolute()
         and output.parts[-3:] == ("android", phase, f"{key}.png"), "wrong captured case")
    end = next((i for i, _, _ in sections if i > start_index), len(lines))
    end = next((i for i in range(start_index + 1, end) if PHASE.fullmatch(lines[i])), end)
    chunk = lines[start_index + 1:end]

    def once(tag):
        matches = [(i, r) for i, line in enumerate(chunk) if (r := marker(line, tag))]
        need(len(matches) == 1, f"missing/duplicate {tag.strip()}")
        return matches[0]

    before_i, before = once(BEFORE)
    saved_i, saved = once(SAVED)
    selected_i, selected = once(SELECTED)
    expected = {**start, "phase": phase, "theme": theme, "original": str(output)}
    need(set(before) == {*expected, "regions"} and all(before[k] == v for k, v in expected.items())
         and saved == expected and selected == {**expected, "value": "Nuxt.js", "expanded": False}
         and before_i < saved_i < selected_i, "unbound frame or native selection")
    need(not any(line.startswith(("── ", "   ")) or PRESS.fullmatch(line)
                 for line in chunk[before_i + 1:saved_i]),
         "mount or native Press changed during the frame")

    replay = Replay()
    idx = 0
    opens = 0
    while idx < before_i:
        line = chunk[idx]
        if match := BATCH.fullmatch(line):
            count = int(match[2])
            stop = idx + count + 1
            need(0 < count <= 1000 and stop <= before_i and all(x.startswith("   ") for x in chunk[idx + 1:stop]),
                 "truncated/unframed native mount batch")
            if match[1] == "open(apps/docs/tests/ui-baseline-form-states.tsx)":
                opens += 1
            for item in chunk[idx + 1:stop]:
                replay.mount(item[3:])
            idx = stop
        else:
            need(not line.startswith(("── ", "   ")), "unframed mount item")
            idx += 1
    need(opens == 1, "missing upstream fixture open mount")
    nodes, anchors = replay.checkpoint(theme)
    presses = [int(m[1]) for line in chunk[saved_i + 1:selected_i] if (m := PRESS.fullmatch(line))]
    need(presses == [anchors["option"]], "selection is not a unique real Press on the measured option")
    return {"case": key, "frame": str(output), **prove(nodes, anchors, before["regions"])}


def require_original_frame(log, raw, theme):
    if not raw.is_file():
        raise ValueError("Missing original Android Combobox PNG for clip proof")
    try:
        if not 0 < log.stat().st_size <= 8 * 1024 * 1024:
            raise ValueError("Missing or excessive Android Combobox mount evidence")
        evidence = verify_trace_frame(log.read_text(encoding="utf-8").splitlines(), raw.parent.name, theme)
        if PurePosixPath(evidence["frame"]) != PurePosixPath(raw.resolve().as_posix()):
            raise ValueError("Native Combobox clip evidence names a different original PNG")
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise ValueError(f"Invalid Android Combobox clip evidence for {raw.name}: {error}") from error
    return evidence
