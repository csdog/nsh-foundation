"""Replay the authentic outer-window shape with synthetic API 35 editor sections."""

import unittest

from android_input_focus import focused_editor, require_same_editor


# Excerpt of the first Drawer window receipt in artifact 15674319181,
# archive SHA256 aeb5cdfc503f9747075f5df0cb5b769fa9efd45430010f7cdc8ccefc807bde69.
# This is an outer NSH window binding, not evidence of a focused editor.
INPUT_DUMP = """Input Dispatcher State:
  FocusedDisplayId: 0
  FocusedApplications:
    displayId=0, name='ActivityRecord{8e4d751 u0 com.longbridge.nsh.host/com.longbridge.nsh.DevActivity t8}', dispatchingTimeout=5000ms
  FocusedWindows:
    displayId=0, name='6a2e2e8 com.longbridge.nsh.host/com.longbridge.nsh.DevActivity'
  FocusRequests:
    displayId=0, name='6a2e2e8 com.longbridge.nsh.host/com.longbridge.nsh.DevActivity' result='OK'
  Display: 0
    Windows:
      7: name=6a2e2e8 com.longbridge.nsh.host/com.longbridge.nsh.DevActivity, id=144, displayId=0, inputConfig=0x0, alpha=1, frame=[0,0][1080,2400], globalScale=1, applicationInfo.name=ActivityRecord{8e4d751 u0 com.longbridge.nsh.host/com.longbridge.nsh.DevActivity t8}, applicationInfo.token=0x77aaf66d7ef0, touchableRegion=[0,0][1080,2400], ownerPid=5055, ownerUid=10210, dispatchingTimeout=5000ms, token=0x77ac76716110, touchOcclusionMode=BLOCK_UNTRUSTED, canOccludePresentation
"""


def activity_dump(*, focused=False, touch_mode=True):
    # Synthetic Android 15 ActivityTaskManagerService and ViewRootImpl
    # formatting. The differing Activity and ActivityRecord identities are intentional.
    flags = ".F......" if focused else "........"
    return f"""TASK com.longbridge.nsh.host id=8 userId=0 displayId=0(type=INTERNAL)
  ACTIVITY com.longbridge.nsh.host/com.longbridge.nsh.DevActivity 8e4d751 pid=5055 userId=0 uid=10210 displayId=0(type=INTERNAL)
    Local Activity 0c11be1 State:
      mResumed=true mStopped=false mFinished=false
    ViewRoot:
      mAttachInfo=       AttachInfo:
        mHasWindowFocus=true
        mWindowVisibility=0
        mInTouchMode={str(touch_mode).lower()}
    View Hierarchy:
      com.android.internal.policy.DecorView{{1234567 V.ED..... R....... 0,0-1080,2400}}[DevActivity]
        com.longbridge.nsh.InputBox{{7ec68e6 V.ED..... ........ 120,1100-960,1184}}
          com.longbridge.nsh.InputBox$1{{123abcd VFED..CL. {flags} 24,0-816,84}}
    Looper (main, tid 2) {{12c493e}}
    ResourcesManager:
      total apks: 6
      resources: 3
      resource impls: 3
"""


class AndroidEditorFocusTest(unittest.TestCase):
    def test_join_native_focus_without_confusing_focusability(self):
        before = focused_editor(INPUT_DUMP, activity_dump())
        after = focused_editor(INPUT_DUMP, activity_dump(focused=True, touch_mode=False).replace("\n", "\r\n"))
        require_same_editor(before, after)
        self.assertEqual(before.identity.activity_record, "8e4d751")
        self.assertEqual(before.identity.window.pid, 5055)
        self.assertEqual(before.identity.window.window_id, 144)
        self.assertEqual(before.identity.editor_bounds, (24, 0, 816, 84))
        self.assertEqual((before.focused, after.focused), (False, True))
        self.assertEqual((before.in_touch_mode, after.in_touch_mode), (True, False))

    def test_missing_or_foreign_activity_cannot_supply_focus(self):
        original = activity_dump(focused=True)
        foreign = (
            original.replace("pid=5055", "pid=5056"),
            original.replace("uid=10210", "uid=10211"),
            original.replace("DevActivity 8e4d751", "DevActivity 7e4d751"),
            original.replace("userId=0", "userId=10"),
            original.replace("displayId=0", "displayId=1"),
            original.replace("mHasWindowFocus=true", "mHasWindowFocus=false"),
            original.replace("mWindowVisibility=0", "mWindowVisibility=8"),
            original.replace("mWindowVisibility=0", "mWindowVisibility=0\n        mWindowVisibility=0"),
            original.replace("mStopped=false", "mStopped=true"),
            original + original,
        )
        for wrong in foreign:
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                focused_editor(INPUT_DUMP, wrong)

    def test_ambiguous_or_truncated_child_is_inconclusive(self):
        original = activity_dump(focused=True)
        box_line = next(line for line in original.splitlines() if "InputBox{" in line)
        editor_line = next(line for line in original.splitlines() if "InputBox$1{" in line)
        invalid = (
            original.replace(editor_line, ""),
            original.replace(editor_line, editor_line + "\n" + editor_line),
            original.replace(editor_line, "        " + editor_line.lstrip()),
            original.replace(box_line, " " + box_line).replace(editor_line, " " + editor_line),
            original.replace(box_line, "  " + box_line).replace(editor_line, "  " + editor_line),
            original.replace(editor_line, editor_line.replace("0-816,84", "0-876,84")),
            original.replace("mInTouchMode=true", "mInTouchMode=true\n        mInTouchMode=unknown"),
            original.split("    Looper")[0],
            original.rstrip(),
            original + "    Failure while dumping the activity: TIMEOUT\n",
        )
        for wrong in invalid:
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                focused_editor(INPUT_DUMP, wrong)

    def test_outer_window_must_bind_same_focused_record(self):
        invalid = (
            INPUT_DUMP.replace("FocusedDisplayId: 0", "FocusedDisplayId: 1"),
            INPUT_DUMP.replace("  FocusedWindows:", "  FocusedWindows: <none>\n  FocusedWindows:"),
            INPUT_DUMP.replace("    displayId=0, name='6a2e2e8", "    displayId=0, name='5a2e2e8", 1),
            INPUT_DUMP.replace("applicationInfo.name=ActivityRecord{8e4d751", "applicationInfo.name=ActivityRecord{9e4d751"),
            INPUT_DUMP.replace("ownerPid=5055", "ownerPid=5056"),
        )
        for wrong in invalid:
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                focused_editor(wrong, activity_dump())

    def test_pair_rejects_editor_or_bound_change(self):
        original = activity_dump(focused=True)
        receipt = focused_editor(INPUT_DUMP, original)
        for changed in (original.replace("123abcd", "223abcd"), original.replace("24,0-816,84", "25,0-816,84")):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                require_same_editor(receipt, focused_editor(INPUT_DUMP, changed))


if __name__ == "__main__":
    unittest.main()
