"""Offline full-display PNG controls without an Android controller."""
import io
import json
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import zlib

from PIL import Image

import inline_png
import preflight
from rendezvous import FIRST_BUDGET_MS, HEIGHT, WIDTH, Rendezvous, prepare, swatch
from test_preflight_retention import ImageFormat, fake_transport

START = 1_000_000_000
WALL = 2_000_000_000
X, Y = 112, 444
WITNESS = (X, Y)


def png(color, dimensions=(WIDTH, HEIGHT), *, y=Y, transparent_point=False, mode="RGBA"):
    screen = Image.new(mode, dimensions, (19, 40, 50, 16) if mode == "RGBA" else (19, 40, 50))
    if dimensions == (WIDTH, HEIGHT):
        screen.paste(color, (X - 1, y - 1, X + 2, y + 2))
    if transparent_point:
        screen.putpixel((X - 1, y + 1), (*color[:3], 0))
    result = io.BytesIO()
    screen.save(result, format="PNG")
    return result.getvalue()


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def join_idat(original):
    result = b""
    offset = 8
    while offset < len(original):
        length, tag = struct.unpack_from(">I4s", original, offset)
        if tag == b"IDAT":
            result += original[offset + 8:offset + 8 + length]
        offset += 12 + length
    return result


class PngImageFormat(ImageFormat):
    PNG = 0

    def HasField(self, field):
        assert field == "transport"
        return False

    def SerializeToString(self):
        return b"" if self.format == self.PNG else b"\x08\x02"


class InlinePngTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.white = png((255, 255, 255, 255))
        cls.yellow = png((255, 190, 42, 255))

    def test_truecolor_rgb_drops_alpha_without_blending_or_losing_extent(self):
        white, opacity = inline_png.decode(self.white, swatch_xy=WITNESS)
        self.assertEqual(len(white), WIDTH * HEIGHT * 3)
        self.assertEqual(opacity, (False,))
        self.assertEqual(swatch(white, X, Y), "white")
        yellow, opacity = inline_png.decode(self.yellow, swatch_xy=WITNESS)
        self.assertEqual(opacity, (False,))
        self.assertEqual(swatch(yellow, X, Y), "yellow")
        flipped, opacity = inline_png.decode(png((255, 255, 255, 255), y=HEIGHT - Y - 1), swatch_xy=WITNESS)
        self.assertEqual(opacity, (True,))
        self.assertEqual(swatch(flipped, X, Y, bottom_up=True), "white")
        rgb, opacity = inline_png.decode(png((255, 255, 255), mode="RGB"), swatch_xy=WITNESS)
        self.assertEqual(opacity, (False, True))
        self.assertEqual(rgb, white)

    def test_rejects_trailing_truncated_wrong_extent_crc_or_nonterminal_stream(self):
        data = join_idat(self.white)
        header = self.white[:33]
        end = chunk(b"IEND", b"")
        for bad in (self.white + b"garbage" + end, self.white[:-1], png((1, 2, 3, 4), (100, 100)),
                    bytes([*self.white[:30], self.white[30] ^ 1]) + self.white[31:],
                    header + chunk(b"IDAT", data[:-1]) + end,
                    header + chunk(b"IDAT", data + zlib.compress(b"extra")) + end):
            with self.subTest(size=len(bad)), self.assertRaises(ValueError):
                inline_png.decode(bad, swatch_xy=WITNESS)

    def test_stock_descriptor_must_send_zero_enum_primary_display_without_mmap(self):
        self.assertEqual(inline_png.request(PngImageFormat).SerializeToString(), b"")
        with patch.object(PngImageFormat, "HasField", return_value=True), self.assertRaises(ValueError):
            inline_png.request(PngImageFormat)
        with patch.object(PngImageFormat, "PNG", 2), self.assertRaises(ValueError):
            inline_png.request(PngImageFormat)

    def test_only_first_frame_decodes_in_stream_and_original_bytes_are_kept(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            project = root / "control"
            nonce = prepare(project)
            attempt = "b" * 32
            ready = project / ".nsh" / f"calibration-ready-{nonce}-{attempt}-{X}-{Y}.png"
            ready.write_bytes(self.white)
            session = Rendezvous(project, nonce)
            self.assertTrue(session.read_ready(ready))
            session.started, session.started_wall = START, WALL
            observer = inline_png.PngObservation()
            payloads = [self.white, self.yellow, self.yellow]
            image_format = SimpleNamespace(width=WIDTH, height=HEIGHT, format=0, display=0,
                                           transport=SimpleNamespace(channel=0))
            frames = [SimpleNamespace(seq=index, timestampUs=(WALL + delta - 1) * 1000,
                                      format=image_format, image=original)
                      for index, (delta, original) in enumerate(zip((20, 700, 805), payloads))]
            cancel = Mock()
            modules, channel, rpc = fake_transport(frames, cancel)
            modules["aemu.proto.emulator_controller_pb2"].ImageFormat = PngImageFormat
            events = []

            def controlled_clock():
                return next(clock)

            clock = iter((
                START + 20_000_000,  # first parsed response
                START + 55_000_000,  # first validated decode
                START + 56_000_000,  # pre-publication deadline check
                START + 57_000_000,  # actual publication
                START + 700_000_000,
                START + 805_000_000,
                START + 1_205_000_000,  # channel is closed before this drain timestamp
                START + 1_210_000_000,
                START + 1_240_000_000,
            ))
            observed_wall = [WALL + delta for delta in (20, 56, 57, 700, 805)]
            with (patch.dict("sys.modules", modules),
                  patch("rendezvous.verify_stock_proto"),
                  patch.object(session, "begin"),
                  patch.object(session, "wait_ready"),
                  patch.object(inline_png.time, "monotonic_ns", side_effect=controlled_clock),
                  patch.object(inline_png.time, "time_ns", side_effect=[w * 1_000_000 for w in observed_wall]),
                  patch.object(inline_png, "decode", side_effect=lambda data, **kwargs: (
                      events.append("decode"), DECODE(data, **kwargs))[1])):
                close = Mock()
                close.__enter__ = Mock(return_value=object())
                close.__exit__ = Mock(side_effect=lambda *_: events.append("close"))
                channel.return_value = close
                cancel.side_effect = lambda: events.append("cancel")
                images = preflight.capture("localhost:0", "test-only", session, root / "proto", Mock(), png=observer)
            rpc.assert_called_once()
            self.assertEqual(rpc.call_args.kwargs, {"timeout": 1.2})
            self.assertEqual(rpc.call_args.args[0].SerializeToString(), b"")
            self.assertEqual(events, ["decode", "cancel", "close", "decode", "decode"])
            self.assertEqual(observer.stream_drained_ns, START + 1_205_000_000)
            self.assertEqual(observer.decoded_ns, [START + 55_000_000, START + 1_210_000_000, START + 1_240_000_000])
            self.assertEqual(session.postmark()["observed_postmark_receive_ns"], 105_000_000)
            out = root / "png"
            preflight.write_originals(out, {"pid": 10}, "localhost:0", images, png=observer)
            self.assertEqual([path.read_bytes() for path in sorted(out.glob("*.png"))], payloads)
            raw = json.loads((out / "receipt.json").read_bytes())
            self.assertEqual(raw["stream_drained_monotonic_ns"], observer.stream_drained_ns)
            record = {"publication": session.publication, **session.postmark()}
            inline_png.verify_clocks(raw["samples"], record, raw["stream_drained_monotonic_ns"])
            mutations = {
                "host_received_monotonic_ns": observer.stream_drained_ns,
                "host_before_copy_unix_us": raw["samples"][2]["host_before_copy_unix_us"] + 1,
                "host_png_decoded_monotonic_ns": observer.stream_drained_ns - 1,
                "host_received_wall_ms": WALL - 1,
            }
            first_after_ack = [dict(sample) for sample in raw["samples"]]
            first_after_ack[0]["host_png_decoded_monotonic_ns"] = session.publication["published_monotonic_ns"] + 1
            with self.assertRaises(ValueError):
                inline_png.verify_clocks(first_after_ack, record, raw["stream_drained_monotonic_ns"])
            for field, false_value in mutations.items():
                falsified = [dict(sample) for sample in raw["samples"]]
                falsified[2][field] = false_value
                with self.subTest(field=field), self.assertRaises(ValueError):
                    inline_png.verify_clocks(falsified, record, raw["stream_drained_monotonic_ns"])

    def test_first_decode_cannot_extend_ack_budget(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            project = root / "control"
            nonce = prepare(project)
            attempt = "b" * 32
            ready = project / ".nsh" / f"calibration-ready-{nonce}-{attempt}-{X}-{Y}.png"
            ready.write_bytes(self.white)
            session = Rendezvous(project, nonce)
            self.assertTrue(session.read_ready(ready))
            session.started, session.started_wall = START, WALL
            observer = inline_png.PngObservation()
            with (patch.object(inline_png.time, "monotonic_ns", return_value=START + (FIRST_BUDGET_MS + 1) * 1_000_000),
                  patch.object(inline_png.time, "time_ns",
                               side_effect=[(WALL + 50) * 1_000_000, (WALL + FIRST_BUDGET_MS + 1) * 1_000_000])):
                observer.receive(session, (0, (WALL + 40) * 1000, START + 50_000_000, self.white))
            self.assertEqual(session.failure["stage"], "observe")
            self.assertIsNone(session.publication)
            self.assertFalse(any(session.assets.glob("*.txt")))

    def test_single_transparent_witness_pixel_prevents_white_ack_and_yellow_postmark(self):
        cases = ((255, 255, 255, 255), (255, 190, 42, 255))
        for color in cases:
            with self.subTest(color=color), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                project = root / "control"
                nonce = prepare(project)
                ready = project / ".nsh" / f"calibration-ready-{nonce}-{'b' * 32}-{X}-{Y}.png"
                ready.write_bytes(self.white)
                session = Rendezvous(project, nonce)
                self.assertTrue(session.read_ready(ready))
                session.started, session.started_wall = START, WALL
                observer = inline_png.PngObservation()
                transparent = png(color, transparent_point=True)
                with patch.object(inline_png.time, "monotonic_ns", return_value=START + 100_000_000):
                    if color == cases[0]:
                        with patch.object(inline_png.time, "time_ns", return_value=(WALL + 50) * 1_000_000):
                            observer.receive(session, (0, (WALL + 40) * 1000, START + 50_000_000, transparent))
                        self.assertIsNone(session.publication)
                        self.assertEqual(session.failure["stage"], "observe")
                    else:
                        session.acknowledge = Mock()
                        with patch.object(inline_png.time, "time_ns", side_effect=[
                            (WALL + delta) * 1_000_000 for delta in (50, 700, 810)
                        ]):
                            samples = [(index, (WALL + delta - 1) * 1000, START + delta * 1_000_000, original)
                                       for index, (delta, original) in enumerate(zip(
                                           (50, 700, 810), (self.white, transparent, transparent)
                                       ))]
                            for sample in samples:
                                observer.receive(session, sample)
                            observer.finish(session, samples)
                        self.assertEqual([sample[-1] for sample in session.samples], ["white", "other", "other"])
                        with self.assertRaises(ValueError):
                            session.postmark()

    def test_png_refuses_unleased_capture_before_rpc(self):
        modules, channel, rpc = fake_transport([], Mock())
        with patch.dict("sys.modules", modules), self.assertRaises(ValueError):
            preflight.capture("localhost:0", "test-only", png=inline_png.PngObservation())
        channel.assert_not_called()
        rpc.assert_not_called()


DECODE = inline_png.decode
