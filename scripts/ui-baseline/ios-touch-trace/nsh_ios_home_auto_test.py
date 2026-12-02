"""Local loopback and original parser fixtures. No iOS runtime is used."""
from contextlib import contextmanager
import http.client
import json
from pathlib import Path
import queue
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from PIL import Image, ImageDraw

import verify_phases
from nsh_ios_home_auto import run
from nsh_ios_home_evidence import FileEvidence

F = "runningForeground"
B = "runningBackground"
S = "runningBackgroundSuspended"
PHASES = verify_phases


class Trial:
    def __init__(self, root, timeout, *, change=True, recorder=True):
        self.root = root
        self.before, self.held = root / "before.png", root / "held.png"
        self.touch, self.scene = root / "touch.tsv", root / "scene.tsv"
        self.recorder_live = recorder
        self.photos(self.before, False)
        self.photos(self.held, change)
        self.touches()
        self.scenes()
        evidence = FileEvidence(PHASES, before=self.before, held=self.held, touch=self.touch, scene=self.scene,
                                crop=(10, 5, 55, 24), rect=(38, 13, 42, 17), half_page=34,
                                recorder_active=lambda: self.recorder_live)
        announcement = queue.Queue()
        self.result = queue.Queue()
        self.thread = Thread(target=lambda: self.result.put(
            run(root, root, evidence, announcement.put, timeout=timeout)), daemon=True)
        self.thread.start()
        self.info = announcement.get(timeout=2)
        self.marker = root / self.info["marker_name"]
        self.run_dir = Path(self.info["run_dir"])

    def photos(self, path, moved):
        image = Image.new("RGB", (64, 40), "#ececec")
        drawing = ImageDraw.Draw(image)
        drawing.rectangle((22 if moved else 35, 10, 30 if moved else 43, 19), fill="#123456")
        image.save(path)

    def touches(self, terminal=None, *, changed_prefix=False):
        name = "# nsh-ios-window-touch-trace/2 pid=458"
        lines = [
            name, "\t".join(PHASES.HEADER),
            "1\tuikit-began\t0xef\t0xcd\t0xef\t0x11\t0\t1\t1\t2\t40\t15",
            f"2\tuikit-moved\t0xef\t0xcd\t0xef\t0x11\t1\t1.2\t1.2\t2.2\t{10 if changed_prefix else 23}\t15",
        ]
        if terminal is not None:
            lines += [f"3\t{terminal}\t0xef\t0xcd\t0xef\t0x11\t{PHASES.RAW_PHASES[terminal]}\t1.4\t1.4\t2.4\t23\t15"]
        self.touch.write_text("\n".join(lines) + "\n")

    def scenes(self, stage="front", *, window="0xef"):
        lines = ["# nsh-ios-scene-trace/1 pid=458", "event\twindow\tscene\tca_observed_s"]
        records = [("window-attached", 1.0), ("didActivate", 1.1)]
        if stage != "front":
            records += [("willDeactivate", 2.3), ("didEnterBackground", 2.5)]
        if stage == "resumed":
            records += [("didActivate", 3.0)]
        for event, clock in records:
            lines.append(f"{event}\t{window}\t0x11\t{clock}")
        self.scene.write_text("\n".join(lines) + "\n")

    def request(self, method, path, body=None, *, token=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.info["port"], timeout=2)
        try:
            conn.request(method, f"/v1/pilot/{token or self.info['run_id']}{path}", body=body,
                         headers={"Content-Type":"application/json"} if body is not None else {})
            reply = conn.getresponse()
            return reply.status, reply.read()
        finally:
            conn.close()

    def event(self, event, state, uptime, pid=85):
        payload = json.dumps({"event":event, "state":state, "observerUptimeSeconds":uptime, "observerPID":pid})
        return self.request("POST", "/events", payload)

    def permit(self, stage):
        return self.request("GET", f"/permit/{stage}")

    def finish(self):
        status = self.result.get(timeout=3)
        return status, self.marker.read_bytes()

    def log(self):
        return [json.loads(line) for line in (self.run_dir / "events.jsonl").read_text().splitlines()]

    def background(self, test):
        test.assertEqual(self.event("armed", F, 1), (204, b""))
        test.assertEqual(self.permit("interrupt"), (200, b"interrupt"))
        test.assertEqual(self.event("home-request", F, 2), (204, b""))
        test.assertEqual(self.event("home-returned", B, 3), (204, b""))
        test.assertEqual(self.event("background-observed", B, 3.1), (204, b""))
        test.assertEqual(self.permit("resume"), (204, b""))
        test.assertEqual(self.event("background-observed", S, 3.6), (204, b""))


@contextmanager
def trial(timeout=1.3, **kwargs):
    with TemporaryDirectory(prefix="nsh-ios-home-auto-") as path:
        instance = Trial(Path(path), timeout, **kwargs)
        try:
            yield instance
        finally:
            instance.thread.join(timeout + 2)
            assert not instance.thread.is_alive()


class CoordinatorTests(unittest.TestCase):
    def test_valid_cancel_and_missing_cancel_are_kept_distinct(self):
        for cancel, expected in ((None, "unverified"), ("uikit-cancelled", "callback-observed")):
            with self.subTest(cancel=cancel), trial() as t:
                self.assertEqual(t.request("GET", "/permit/interrupt", token="f"*32), (404, b""))
                t.background(self)
                self.assertEqual(t.permit("resume"), (204, b""))
                t.scenes("background")
                t.touches(cancel)
                self.assertEqual(t.permit("resume"), (200, b"resume"))
                self.assertEqual(t.event("activate-request", S, 3.7), (204, b""))
                self.assertEqual(t.event("activate-returned", F, 4), (204, b""))
                self.assertEqual(t.event("foreground-observed", F, 4.2), (204, b""))
                self.assertFalse(t.marker.exists())
                t.scenes("resumed")
                self.assertEqual(t.finish(), (0, b"foreground-observed"))
                rows = t.log()
                self.assertEqual([r["stage"] for r in rows if r["kind"] == "permit"], ["interrupt", "resume"])
                final, = [r["details"] for r in rows if r["kind"] == "evidence-ready" and r["stage"] == "foreground"]
                self.assertEqual(final["uikit_cancel"], expected)
                driver, = [r for r in rows if r["kind"] == "driver-resume"]
                self.assertEqual(driver["home_and_visual_recovery"], "unverified")
                self.assertEqual(len(list(t.run_dir.glob("*-*.tsv"))), 6)

    def test_absent_and_partial_held_frame_remain_pending(self):
        with trial(timeout=0.55, recorder=False) as t:
            self.assertEqual(t.event("armed", F, 1), (204, b""))
            self.assertEqual(t.permit("interrupt"), (204, b""))
            t.recorder_live = True
            valid = t.held.read_bytes()
            t.held.unlink()
            self.assertEqual(t.permit("interrupt"), (204, b""))
            t.held.write_bytes(valid[:-8])
            self.assertEqual(t.permit("interrupt"), (204, b""))
            self.assertEqual(t.finish(), (2, b"interruption-failed"))
            self.assertTrue(any("still being written" in r.get("reason", "") for r in t.log()))

    def test_header_only_waits_for_first_native_callback(self):
        with trial() as t:
            original = t.touch.read_text()
            header = original.splitlines(keepends=True)[:2]
            t.touch.write_text("".join(header))
            self.assertEqual(t.event("armed", F, 1), (204, b""))
            self.assertEqual(t.permit("interrupt"), (204, b""))
            t.touch.write_text(original)
            self.assertEqual(t.permit("interrupt"), (200, b"interrupt"))

    def test_static_png_and_early_end_fail(self):
        with trial(change=False) as t:
            self.assertEqual(t.event("armed", F, 1), (204, b""))
            self.assertEqual(t.permit("interrupt"), (409, b""))
            self.assertEqual(t.finish(), (2, b"interruption-failed"))
        with trial() as t:
            t.touches("uikit-ended")
            self.assertEqual(t.event("armed", F, 1), (204, b""))
            self.assertEqual(t.permit("interrupt"), (409, b""))
            self.assertEqual(t.finish(), (2, b"interruption-failed"))

    def test_changed_trace_or_lifecycle_and_observer_fail(self):
        for failure in ("raw-prefix", "wrong-window", "observer"):
            with self.subTest(failure=failure), trial() as t:
                t.background(self)
                if failure == "observer":
                    self.assertEqual(t.event("background-observed", S, 3.7, pid=90), (409, b""))
                else:
                    if failure == "raw-prefix":
                        t.touches(changed_prefix=True)
                        t.scenes("background")
                    else:
                        original = t.scene.read_text()
                        t.scene.write_text(original + "willDeactivate\t0x99\t0x11\t2.3\n")
                    self.assertEqual(t.permit("resume"), (409, b""))
                self.assertEqual(t.finish(), (2, b"interruption-failed"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
