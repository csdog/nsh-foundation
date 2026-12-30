"""Verify original Android Combobox frames against the native mount evidence."""

from hashlib import sha256
from io import BytesIO
import json
import re
from dataclasses import dataclass
from pathlib import PurePosixPath

from PIL import Image, ImageChops

from combobox_clip_geometry import ANDROID_DENSITY, MountNode, f32, need, prove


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
MAX_CASE_BYTES = 8 * 1024 * 1024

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
    legacy_controls: bool = False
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
            # The editor must control exactly one listbox, including on SDKs
            # where accessibility controls is a list of IDs.
            controls = field(body, "controls", r"Some\(\d+\)|\[\d+\]")
            node.legacy_controls = bool(controls and controls.startswith("Some("))
            node.controls = int(controls[5:-1] if node.legacy_controls else controls[1:-1]) if controls else None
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
        elif kind == "Canvas":
            # The chevron and checkmarks are paint-only Canvas children.
            # A Canvas in an anchor's ancestry is still rejected by prove().
            need(node.kind == "Canvas" and body.startswith("drawing: Drawing { ops: [")
                 and body.endswith(" }"), "unexpected native canvas drawing")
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


def case_trace(lines, phase, key):
    """Bound evidence per case, scanning the whole suite for duplicate receipts."""
    active = None
    start = None
    collecting = selected = False
    chunk = []
    size = 0
    for line in lines:
        line = line.rstrip("\r\n")
        if match := PHASE.fullmatch(line):
            active = match[1]
            collecting = False
        elif line.startswith(START):
            entry = marker(line, START)
            need(isinstance(entry, dict), "invalid trace start")
            collecting = active == phase and entry.get("case") == key
            if collecting:
                need(start is None, "missing or duplicate trace start")
                start = entry
                size = len(line.encode()) + 1
        elif collecting:
            if selected:
                need(not line.startswith((BEFORE, SAVED, SELECTED)), "duplicate frame receipt")
                continue
            size += len(line.encode()) + 1
            need(size <= MAX_CASE_BYTES, "excessive Android Combobox mount evidence")
            chunk.append(line)
            selected = line.startswith(SELECTED)
    need(start is not None, "missing or duplicate trace start")
    return start, chunk


def verify_trace_frame(lines, phase, theme):
    """Validate one original frame and subsequent real selection in the same case."""
    need(phase in ("actual", "repeat") and theme in ("light", "dark"), "invalid phase/theme")
    key = f"combobox-filtered-phone-{theme}"
    start, chunk = case_trace(lines, phase, key)
    output = PurePosixPath(start["output"])
    need(set(start) == {"case", "output"} and output.is_absolute()
         and output.parts[-3:] == ("android", phase, f"{key}.png"), "wrong captured case")

    def once(tag):
        matches = [(i, r) for i, line in enumerate(chunk) if (r := marker(line, tag))]
        need(len(matches) == 1, f"missing/duplicate {tag.strip()}")
        return matches[0]

    before_i, before = once(BEFORE)
    saved_i, saved = once(SAVED)
    selected_i, selected = once(SELECTED)
    samples = saved.pop("samples", None)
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
    geometry = prove(nodes, anchors, before["regions"],
                     native_scroll=not replay.nodes[anchors["input"]].legacy_controls)
    return {"case": key, "frame": str(output), "samples": samples, "input": before["regions"]["input"], **geometry}


def select_caret_sample(raw, samples, field):
    """Keep the first original without the Android editor caret. No baseline lookup."""
    need(isinstance(samples, list) and len(samples) == 5, "missing Android Combobox burst")
    # The stock API 35 emulator paints a solid 5 × 43 px teal insertion
    # bar just after 'Nu'. The app and all other pixels must stay fixed.
    x, y = (round(field[key] * ANDROID_DENSITY) for key in ("x", "y"))
    center = y + round(field["height"] * ANDROID_DENSITY / 2)
    ink = (0, 133, 119)
    off = on = selected = None
    for i, digest in enumerate(samples):
        file = raw.with_name(f"{raw.stem}-caret-{i}.png")
        data = file.read_bytes()
        need(sha256(data).hexdigest() == digest, "unbound Android Combobox sample")
        with Image.open(BytesIO(data)) as image:
            need(image.format == "PNG" and image.size == (1080, 2400), "invalid Android Combobox sample")
            frame = image.convert("RGBA")
        field_start = frame.crop((x, center - 28, x + 80, center + 28))
        if (*ink, 255) in field_start.get_flattened_data():
            need(on is None or on == frame, "unstable Android Combobox caret-on frame")
            on = frame
        elif off is None:
            off, selected = frame, (file, data)
        else:
            need(off == frame, "unstable Android Combobox caret-off frame")
    need(off is not None, "no Android Combobox caret-off sample")
    if on is not None:
        box = ImageChops.difference(on, off).getbbox(alpha_only=False)
        left, top, right, bottom = box
        need(x + 32 <= left <= x + 64 and abs((top + bottom) / 2 - center) <= 2
             and right - left == 5 and bottom - top == 43
             and on.crop(box).getcolors(1) == [(215, (*ink, 255))]
             and off.crop(box).getcolors(1) == [(215, off.getpixel((right, top)))],
             "unexpected change outside the Android insertion caret")
    file, data = selected
    raw.write_bytes(data)
    return {"original_sample": file.name, "sha256": sha256(data).hexdigest()}


def require_original_frame(log, raw, theme, *, burst=False):
    if not burst and not raw.is_file():
        raise ValueError("Missing original Android Combobox PNG for clip proof")
    try:
        with log.open(encoding="utf-8") as lines:
            evidence = verify_trace_frame(lines, raw.parent.name, theme)
        if PurePosixPath(evidence["frame"]) != PurePosixPath(raw.resolve().as_posix()):
            raise ValueError("Native Combobox clip evidence names a different original PNG")
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise ValueError(f"Invalid Android Combobox clip evidence for {raw.name}: {error}") from error
    if burst:
        evidence["capture"] = select_caret_sample(raw, evidence["samples"], evidence["input"])
    return evidence
