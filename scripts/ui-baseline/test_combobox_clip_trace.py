"""Exercise the Android Combobox proof with the 0.10 and 0.11.1 popup geometry."""

from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

import combobox_clip_trace as trace
from combobox_clip_geometry import f32


def dp(px):
    return f32(px / 2.625)


def region(*pixels, clipped=False):
    keys = ("x", "y", "width", "height")
    return dict(zip(keys, map(dp, pixels)), hidden=False, clipped=clipped)


CASE = "combobox-filtered-phone-light"


def fixture(output=f"/build/android/actual/{CASE}.png", *, controls="[23]", clip_height=84,
            text_top=1502, clipped=True):
    # TestAgent.bounds measures each scrolled origin independently in px.
    # Adding the 16px text offset to the Option in f32 points loses one ULP.
    regions = {
        "viewport": region(0, 0, 1080, 2400),
        "input": region(143, 1163, 721, 74),
        "list": region(0, 1475, 1080, 105),
        "option": region(11, 1486, 1059, 84),
        "text": region(32, text_top, 954, 52, clipped=clipped),
    }
    mount = ["Appearance { appearance: Light }"]
    for nid, parent, kind, pixels in (
        (4, 1, "View", (0, 0, 1080, 2400)),
        (15, 4, "Input", (143, 1163, 721, 74)),
        (13, 4, "Canvas", (870, 1163, 42, 42)),
        (23, 1, "Scroll", (0, 1475, 1080, 105)),
        (25, 23, "View", (11, 11, 1059, clip_height)),
        (55, 25, "View", (0, 0, 1059, 84)),
        (89, 55, "Text", (21, 16, 954, 52)),
    ):
        x, y, w, h = map(dp, pixels)
        mount.extend((
            f"Create {{ id: {nid}, kind: {kind} }}",
            f"Insert {{ parent: {parent}, child: {nid}, before: None }}",
            f"Frame {{ id: {nid}, x: {x}, y: {y}, w: {w}, h: {h} }}",
        ))
    mount.extend((
        'ViewProps { id: 4, test_id: Some("form-states-light") }',
        'ViewProps { id: 15, role: Combobox, label: Some("Framework"), expanded: Some(true), '
        f'controls: {controls} }}',
        "Canvas { id: 13, drawing: Drawing { ops: [], slots: [], nodes: [], view_paints: [] } }",
        "ViewProps { id: 23, role: Listbox }",
        "ScrollConfig { id: 23, horizontal: false, mirrored: false }",
        "ViewStyle { id: 25, hidden: false, overflow_hidden: true, transform: [], transition: None, "
        "animation: None, effects: None, border_radius: 0pt, corner_radius: Corners { "
        "top_left: None, top_right: None, bottom_right: None, bottom_left: None } }",
        'ViewProps { id: 55, role: Option, label: Some("Nuxt.js") }',
        "Events { id: 55, events: EventMask([1, 0]) }",
        'Text { id: 89, text: "Nuxt.js", content: None }',
    ))
    start = {"case": CASE, "output": output}
    frame = dict(start, phase="actual", theme="light", original=output)
    return [
        "[actual native test]", trace.START + json.dumps(start),
        f"── open(apps/docs/tests/ui-baseline-form-states.tsx): {len(mount)} items",
        *("   " + item for item in mount),
        trace.BEFORE + json.dumps(dict(frame, regions=regions)),
        trace.SAVED + json.dumps(frame),
        "perf event Press on view 55",
        trace.SELECTED + json.dumps(dict(frame, value="Nuxt.js", expanded=False)),
    ]


class AndroidComboboxClip(unittest.TestCase):
    def test_only_the_original_caret_off_frame_is_retained(self):
        with TemporaryDirectory() as directory:
            raw = Path(directory) / f"{CASE}.png"
            field = region(143, 1163, 721, 74)
            off = Image.new("RGB", (1080, 2400), "#f2f2f2")
            on = off.copy()
            on.paste((0, 133, 119), (188, 1178, 193, 1221))
            files = [raw.with_name(f"{raw.stem}-caret-{i}.png") for i in range(5)]

            def select():
                hashes = [sha256(file.read_bytes()).hexdigest() for file in files]
                return trace.select_caret_sample(raw, hashes, field)

            for image, file in zip((on, off, on, off, off), files):
                image.save(file)
            self.assertEqual(select()["original_sample"], files[1].name)
            self.assertEqual(raw.read_bytes(), files[1].read_bytes())
            with self.assertRaisesRegex(ValueError, "unbound"):
                trace.select_caret_sample(raw, ["0" * 64] * 5, field)
            for file in files:
                on.save(file)
            with self.assertRaisesRegex(ValueError, "no Android Combobox caret-off"):
                select()
            off.putpixel((1000, 1300), (240, 240, 240))
            off.save(files[-1])
            with self.assertRaisesRegex(ValueError, "outside the Android insertion caret"):
                select()

    def test_full_suite_can_exceed_the_per_case_limit(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve() / "android"
            raw = root / "actual" / f"{CASE}.png"
            raw.parent.mkdir(parents=True)
            raw.touch()
            log = root / "capture.log"
            noise = ("x" * 1024 + "\n") * (trace.MAX_CASE_BYTES // 1024)
            log.write_text(noise + "\n".join(fixture(raw.as_posix())) + "\n" + noise)
            proof = trace.require_original_frame(log, raw, "light")
            self.assertEqual(proof["checked_ancestors"], [23, 25])
            self.assertEqual(proof["possible_scroll_content_origin"][1], (dp(1475), dp(1475)))

    def test_rejects_incomplete_or_duplicate_receipts_and_oversized_evidence(self):
        lines = fixture()
        for changed in (lines[:-1], lines + [lines[-1]], lines + lines, lines[:-2] + lines[-1:],
                        lines[:2] + ["x" * trace.MAX_CASE_BYTES] + lines[2:]):
            with self.assertRaises(ValueError):
                trace.verify_trace_frame(iter(changed), "actual", "light")

    def test_rejects_ambiguous_popup_and_unrelated_canvas(self):
        for controls in ("[]", "[23, 25]", "[25]"):
            with self.assertRaisesRegex(ValueError, "does not own"):
                trace.verify_trace_frame(fixture(controls=controls), "actual", "light")
        with self.assertRaisesRegex(ValueError, "canvas drawing"):
            lines = (line.replace("Canvas { id: 13", "Canvas { id: 25") for line in fixture())
            trace.verify_trace_frame(lines, "actual", "light")

    def test_one_pixel_clip_or_inconsistent_native_origin_still_fails(self):
        for kwargs, message in (({"clip_height": 83}, "clipping ancestor 25"),
                                ({"text_top": 1503}, "scroll-content origin"),
                                ({"text_top": 1502.01}, "native pixel grid"),
                                ({"clipped": False}, "live clipping flag"),
                                ({"controls": "Some(23)"}, "scroll-content origin")):
            with self.subTest(kwargs=kwargs), self.assertRaisesRegex(ValueError, message):
                trace.verify_trace_frame(fixture(**kwargs), "actual", "light")
