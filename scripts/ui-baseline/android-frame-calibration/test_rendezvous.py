from pathlib import Path
import tempfile
import unittest
import json
from unittest.mock import patch

from PIL import Image

from rendezvous import FIRST_BUDGET_MS, HEIGHT, WIDTH, Rendezvous, prepare


START_WALL = 1_780_000_000_123
START_NS = 100_000_000_000
ATTEMPT = "a" * 32
X, Y = 130, 172


def original(color, bottom_up=True):
    image = Image.new("RGB", (WIDTH, HEIGHT), "#d4d4d4")
    y = HEIGHT - Y - 1 if bottom_up else Y
    image.paste(color, (X - 5, y - 5, X + 6, y + 6))
    return image


class RendezvousTest(unittest.TestCase):
    def ready(self, scratch):
        project = Path(scratch) / "standalone"
        nonce = prepare(project)
        session = Rendezvous(project, nonce)
        ready = project / ".nsh" / f"calibration-ready-{nonce}-{ATTEMPT}-{X}-{Y}.png"
        original("white", bottom_up=False).save(ready)
        session.wait_ready()
        return project, nonce, session

    def begin(self, session):
        with patch("rendezvous.time.monotonic_ns", return_value=START_NS), patch(
            "rendezvous.time.time_ns", return_value=START_WALL * 1_000_000,
        ):
            session.begin()

    def frame(self, session, ms, seq, pixels, stamp=None):
        now_ns = START_NS + ms * 1_000_000
        made_us = (START_WALL + ms - 1) * 1000 if stamp is None else stamp
        with patch("rendezvous.time.monotonic_ns", return_value=now_ns), patch(
            "rendezvous.time.time_ns", return_value=(START_WALL + ms) * 1_000_000,
        ):
            session.frame(seq, made_us, now_ns, pixels)

    def test_first_raw_then_atomic_status_and_measured_postmark(self):
        with tempfile.TemporaryDirectory() as scratch:
            project, nonce, session = self.ready(scratch)
            status = project / ".nsh" / f"ui-motion-recorder-calibration-{nonce}-{ATTEMPT}.txt"
            self.begin(session)
            self.assertFalse(status.exists())
            self.frame(session, 35, 0, original("white").tobytes())
            self.assertEqual(status.read_text(), f"ready {nonce} {ATTEMPT} {START_WALL} "
                             f"{START_WALL + 35} {START_WALL + 35} {START_WALL + FIRST_BUDGET_MS}\n")
            with self.assertRaises(FileExistsError):
                session.wait_ready()
            with self.assertRaises(ValueError):
                session.begin()
            self.frame(session, 610, 1, original("white").tobytes())
            yellow = original("#facc15").tobytes()
            self.frame(session, 660, 2, yellow)
            output = Path(scratch) / "output"
            output.mkdir()
            with self.assertRaisesRegex(ValueError, "100 ms"):
                session.postmark()
            self.frame(session, 775, 3, yellow)
            self.assertTrue(session.finish(output))
            self.assertIn('"physical_presentation_verified": false', (output / "rendezvous.json").read_text())

    def test_reject_missing_full_frame_stale_timestamp_or_late_acknowledgement(self):
        with tempfile.TemporaryDirectory() as scratch:
            project, nonce, session = self.ready(scratch)
            self.begin(session)
            data = original("white").tobytes()
            for ms, pixels, stamp in (
                (30, data[:-1], None),
                (30, data, 0),
                (30, data, (START_WALL-5)*1000),
                (FIRST_BUDGET_MS + 1, data, None),
                (30, original("black").tobytes(), None),
            ):
                with self.subTest(ms=ms, stamp=stamp), self.assertRaises(ValueError):
                    self.frame(session, ms, 0, pixels, stamp)
            self.assertFalse(list((project / ".nsh").glob("ui-motion-recorder-*.txt")))

    def test_first_frame_at_budget_is_accepted_and_shared_with_test_module(self):
        with tempfile.TemporaryDirectory() as scratch:
            project, nonce, session = self.ready(scratch)
            self.begin(session)
            self.frame(session, FIRST_BUDGET_MS, 0, original("white").tobytes())
            status = project / ".nsh" / f"ui-motion-recorder-calibration-{nonce}-{ATTEMPT}.txt"
            self.assertTrue(status.read_text().endswith(f" {START_WALL + FIRST_BUDGET_MS}\n"))
            source = project / "calibration-session.ts"
            encoded = source.read_text()
            expected = f"export const firstFrameBudgetMs = {FIRST_BUDGET_MS};"
            self.assertIn(expected, encoded)
            source.write_text(encoded.replace(expected, f"export const firstFrameBudgetMs = {FIRST_BUDGET_MS + 1};"))
            self.assertEqual(Rendezvous(project, nonce).failure["stage"], "check_project")

    def test_post_link_clock_marks_late_publication_as_failure(self):
        with tempfile.TemporaryDirectory() as scratch:
            project, nonce, session = self.ready(scratch)
            self.begin(session)
            data = original("white").tobytes()
            arrival_ns = START_NS + 200_000_000
            late_ms = FIRST_BUDGET_MS + 1
            late_ns = START_NS + late_ms * 1_000_000
            with patch("rendezvous.time.monotonic_ns", side_effect=[arrival_ns, late_ns]), patch(
                "rendezvous.time.time_ns", side_effect=[
                    (START_WALL + 200) * 1_000_000, (START_WALL + 202) * 1_000_000,
                    (START_WALL + late_ms) * 1_000_000,
                ],
            ):
                session.coordinate(session.frame, 0, (START_WALL + 199) * 1000, arrival_ns, data)
            status = project / ".nsh" / f"ui-motion-recorder-calibration-{nonce}-{ATTEMPT}.txt"
            self.assertTrue(status.read_text().endswith(f" {START_WALL + FIRST_BUDGET_MS}\n"))
            self.assertEqual(session.failure["stage"], "frame")
            output = Path(scratch) / "output"
            output.mkdir()
            self.assertFalse(session.finish(output))
            report = json.loads((output / "rendezvous.json").read_text())
            self.assertEqual(report["status"], "failed")
            self.assertEqual(report["publication"]["published_wall_ms"], START_WALL + late_ms)
            self.assertEqual(report["publication"]["published_monotonic_ns"], late_ns)
            self.assertFalse(report["physical_presentation_verified"])
