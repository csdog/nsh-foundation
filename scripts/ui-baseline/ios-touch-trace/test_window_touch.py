"""Contract checks for the passive UIWindow observer and its raw evidence."""

from pathlib import Path
import unittest

from verify_phases import HEADER, extract, load_trace


ROOT = Path(__file__).parent


class WindowTouchContract(unittest.TestCase):
    def test_pinned_objc_entry_and_single_forwarding(self):
        patch = (ROOT / "nsh-0.7.0-window-touch.patch").read_text()
        scene = (ROOT / "nsh-0.7.0-scene-lifecycle.patch").read_text()
        self.assertIn('#[cfg(target_abi = "sim")]', patch)
        self.assertIn('var_os("NSH_IOS_TOUCH_TRACE_DIR")?', patch)
        self.assertIn("use objc2::{DefinedClass, MainThreadMarker, MainThreadOnly,", patch)
        self.assertIn("self.ivars().trace.try_borrow_mut()", patch)
        self.assertIn('#[unsafe(method(sendEvent:))]', patch)
        self.assertIn("fn send_event(&self, event: &UIEvent)", patch)
        self.assertEqual(patch.count("msg_send![super(self), sendEvent: event]"), 1)
        self.assertIn("msg_send![super(window), initWithWindowScene: scene]", patch)
        self.assertIn("event.touchesForWindow(window)", patch)
        self.assertIn("Retained::as_ptr(&scene) != self.scene", patch)
        self.assertIn("std::ptr::eq(&*owned, window)", patch)
        self.assertIn("const LIMIT: usize = 512;", patch)
        self.assertIn("_ => continue", patch)
        self.assertNotIn("nsh-scroll-takeover", patch)
        self.assertIn("diagnostic_window::create(mtm, scene)", scene)
        self.assertIn("unwrap_or_else(|| UIWindow::initWithWindowScene", scene)
        for phase in ("Began", "Moved", "Ended", "Cancelled"):
            self.assertIn(f'UITouchPhase::{phase} => "uikit-{phase.lower()}"', patch)

    def test_mixed_touch_rejected_sources_and_identity(self):
        def raw(terminal, *, phase=4, source="uikit-moved", window="0x20", scene="0x40"):
            lines = [
                "# nsh-ios-window-touch-trace/2 pid=32",
                "\t".join(HEADER),
                "1\tuikit-began\t0x20\t0x30\t0x20\t0x40\t0\t1\t1\t1\t40\t12",
                "2\tuikit-began\t0x20\t0x31\t0x20\t0x40\t0\t1\t1\t1\t70\t12",
                f"3\t{source}\t0x20\t0x30\t{window}\t{scene}\t1\t2\t2\t2\t30\t12",
                f"4\t{terminal}\t0x20\t0x30\t0x20\t0x40\t{phase}\t3\t3\t3\t30\t12",
                "5\tuikit-ended\t0x20\t0x31\t0x20\t0x40\t3\t3\t3\t3\t70\t12",
            ]
            return ("\n".join(lines) + "\n").encode()

        def chain(data, terminal="uikit-cancelled"):
            return extract(data, terminal, (38, 10, 42, 14), 24, 4, "left")

        data = raw("uikit-cancelled")
        self.assertEqual(chain(data)["rows"], [1, 3, 4])
        self.assertEqual(chain(raw("uikit-ended", phase=3), "uikit-ended")["pid"], 32)
        for changed, expected in (
            (raw("uikit-ended", phase=3), "did not end"),
            (raw("uikit-cancelled", phase=3), "phase disagree"),
            (raw("uikit-cancelled", source="nsh-scroll-takeover"), "Unknown trace source"),
            (raw("uikit-cancelled", source="uikit-stationary"), "Unknown trace source"),
            (raw("uikit-cancelled", window="0x99"), "unrelated"),
            (raw("uikit-cancelled", scene="0x99"), "changed observing window or scene"),
            (data + b"# trace truncated\n", "truncated"),
        ):
            with self.subTest(expected=expected), self.assertRaisesRegex(ValueError, expected):
                chain(changed)
        with self.assertRaisesRegex(ValueError, "Unknown UIKit trace version"):
            load_trace(data.replace(b"nsh-ios-window-touch-trace/2", b"nsh-ios-touch-trace/1"))
