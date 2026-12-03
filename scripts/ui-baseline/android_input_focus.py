"""Bind an Android 15 activity's native EditText focus to its InputDispatcher window."""

from dataclasses import dataclass
import re

from android_drawer_input_trace import ACTIVITY, Window, current_dispatcher_state, need, window_snapshot


INPUT_BOX = "com.longbridge.nsh.InputBox"
EDITOR = INPUT_BOX + "$1"  # Native Shell 0.7 InputBox.java's anonymous EditText.
ACTIVITY_RECORD = rf"ActivityRecord\{{([0-9a-f]+) u0 {re.escape(ACTIVITY)} t[0-9]+\}}"
# Android 15 View.toString() prints visibility and focusability first and
# private flags second. Only the second character of the latter is focus.
VIEW = re.compile(
    r" +[\w.$]+\{([0-9a-f]+) ([VIG.][F.][E.][D.][H.][V.][C.][L.][X.])"
    r" ([R.][F.][S.][pP.][H.][A.][I.][D.]) (-?\d+),(-?\d+)-(-?\d+),(-?\d+)(?: [^{}\r\n]*)?\}"
)


@dataclass(frozen=True)
class EditorIdentity:
    window: Window
    activity_record: str
    input_box: str
    input_bounds: tuple[int, int, int, int]
    editor: str
    editor_bounds: tuple[int, int, int, int]


@dataclass(frozen=True)
class EditorFocus:
    identity: EditorIdentity
    focused: bool
    in_touch_mode: bool


def focused_editor(input_dump: str, activity_dump: str) -> EditorFocus:
    """Read one editor from a fresh, complete pair of API 35 dumps.

    The caller must verify command success, guest boot ownership and window
    continuity across collection. Validate the InputDispatcher dump with
    read_complete_input_dump before calling. Missing evidence raises ValueError.
    """
    dispatch = current_dispatcher_state(input_dump)
    need(re.findall(r"(?m)^  FocusedDisplayId: (\d+)$", dispatch) == ["0"]
         and len(re.findall(r"(?m)^  FocusedApplications:[^\n]*$", dispatch)) == 1
         and len(re.findall(r"(?m)^  FocusedWindows:[^\n]*$", dispatch)) == 1,
         "Missing unique current focus on Android display zero")
    window, _ = window_snapshot(dispatch)
    need(window.pid > 0 and window.uid > 0, "The focused NSH window has no live owner")
    apps = re.findall(r"(?m)^  FocusedApplications:\n((?:    [^\n]+\n)+)", dispatch)
    need(len(apps) == 1, "Missing unique Android focused activity section")
    app_rows = re.findall(rf"(?m)^    displayId=0, name='({ACTIVITY_RECORD})', dispatchingTimeout=\d+ms$",
                          apps[0])
    need(len(apps[0].splitlines()) == len(app_rows) == 1, "The focused activity is not the sole DevActivity")
    record_text, record = app_rows[0]
    window_row = rf"(?m)^ +\d+: name={re.escape(window.name)}, id={window.window_id}, displayId=0, [^\n]+$"
    windows = re.findall(window_row, dispatch)
    need(len(windows) == 1 and f", applicationInfo.name={record_text}, applicationInfo.token=" in windows[0],
         "DevActivity record differs from its focused Android window")

    activity_dump = activity_dump.replace("\r\n", "\n")
    need(activity_dump.endswith("\n") and not re.search(
        r"(?i)DUMP TIMEOUT|Failure while dumping the activity|Got a RemoteException while dumping the activity",
        activity_dump), "Incomplete Android Activity dump")
    sections = re.split(r"(?m)^  ACTIVITY (.*)\n", activity_dump)
    candidates = [(header, body) for header, body in zip(sections[1::2], sections[2::2])
                  if header.startswith(ACTIVITY + " ")]
    need(len(candidates) == 1, "Missing or ambiguous DevActivity dump")
    header, body = candidates[0]
    expected_header = f"{ACTIVITY} {record} pid={window.pid} userId=0 uid={window.uid} displayId=0(type=INTERNAL)"
    need(header == expected_header, "DevActivity record or process does not match InputDispatcher")
    need(re.findall(r"(?m)^ +mResumed=([^\n]+)$", body) == ["true mStopped=false mFinished=false"],
         "DevActivity is not uniquely resumed")
    # ViewRootImpl prints its prefix and mAttachInfo= before AttachInfo.dump
    # prints the same prefix and the heading on that same line.
    attach = re.findall(r"(?m)^      mAttachInfo= {7}AttachInfo:\n((?: {8,}[^\n]+\n)+)", body)
    need(len(attach) == 1 and re.findall(r"(?m)^ +mHasWindowFocus=([^\n]+)$", attach[0]) == ["true"],
         "DevActivity window focus is missing or ambiguous")
    need(re.findall(r"(?m)^ +mWindowVisibility=([^\n]+)$", attach[0]) == ["0"],
         "DevActivity window is not uniquely visible")
    touch_mode = re.findall(r"(?m)^ +mInTouchMode=([^\n]+)$", attach[0])
    need(touch_mode in (["true"], ["false"]), "DevActivity touch mode is missing or ambiguous")

    need(len(re.findall(r"(?m)^    View Hierarchy:$", body)) == 1, "Missing unique Android view hierarchy")
    hierarchy = re.findall(r"(?m)^    View Hierarchy:\n((?: {6,}[^\n]+\n)+)", body)
    need(len(hierarchy) == 1 and re.search(
        r"(?m)^    ResourcesManager:\n      total apks: \d+\n      resources: \d+\n      resource impls: \d+\n",
        body[body.index(hierarchy[0]) + len(hierarchy[0]):]), "Incomplete Android view hierarchy")
    views = hierarchy[0].splitlines()
    indents = [len(line) - len(line.lstrip(" ")) for line in views]
    need(views[0].startswith("      com.android.internal.policy.DecorView{")
         and all(indent >= 8 and indent % 2 == 0 for indent in indents[1:])
         and all(next_indent - indent <= 2 for indent, next_indent in zip(indents, indents[1:])),
         "DevActivity hierarchy has no single DecorView root or skips a view depth")
    parents = [i for i, line in enumerate(views) if line.lstrip().startswith(INPUT_BOX + "{")]
    editors = [i for i, line in enumerate(views) if line.lstrip().startswith(EDITOR + "{")]
    need(len(parents) == len(editors) == 1, "Missing or ambiguous NSH native editor")
    editor_index = editors[0]
    editor_line = views[editor_index]
    editor_indent = indents[editor_index]
    parent = next((i for i in range(editor_index - 1, -1, -1) if indents[i] < editor_indent), None)
    need(parent == parents[0] and indents[parent] == editor_indent - 2,
         "NSH editor is not a direct child of the input box")
    box, editor = VIEW.fullmatch(views[parent]), VIEW.fullmatch(editor_line)
    need(box and editor and box[2][0] == editor[2][0] == "V" and editor[2][1:3] == "FE",
         "Malformed or unavailable NSH native editor")
    input_bounds = tuple(map(int, box.groups()[3:]))
    editor_bounds = tuple(map(int, editor.groups()[3:]))
    left, top, right, bottom = editor_bounds
    need(0 <= left < right <= input_bounds[2] - input_bounds[0]
         and 0 <= top < bottom <= input_bounds[3] - input_bounds[1], "NSH editor is outside its input box")
    identity = EditorIdentity(window, record, box[1], input_bounds, editor[1], editor_bounds)
    return EditorFocus(identity, editor[3][1] == "F", touch_mode[0] == "true")


def require_same_editor(before: EditorFocus, after: EditorFocus):
    """Reject a changed native identity or bounds before interpreting focus."""
    need(before.identity == after.identity, "Android editor, window or bounds changed between samples")
