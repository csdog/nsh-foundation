"""Independent file checks for the e4083a0 UIKit Home pilot."""
from hashlib import sha256
from io import BytesIO
from math import isfinite

from PIL import Image, ImageChops

from nsh_ios_home_auto import Evidence, PendingEvidence, publish_file


def read_file(path, label, *, trace=False, png=False):
    try:
        data = path.read_bytes()
    except FileNotFoundError as error:
        raise PendingEvidence(f"{label} has not arrived") from error
    if not data or (trace and not data.endswith(b"\n")):
        raise PendingEvidence(f"{label} is still being written")
    if png:
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError(f"{label} has an invalid PNG signature")
        if not data.endswith(b"IEND\xaeB`\x82"):
            raise PendingEvidence(f"{label} is still being written")
    return data


def held_difference(before, held, crop):
    with Image.open(BytesIO(before)) as a, Image.open(BytesIO(held)) as b:
        if a.format != "PNG" or b.format != "PNG" or a.size != b.size:
            raise ValueError("Before and held must be native PNGs at matching dimensions")
        x1, y1, x2, y2 = crop
        if not (0 <= x1 < x2 <= a.width and 0 <= y1 < y2 <= a.height):
            raise ValueError("The controlled Carousel crop is outside the native frames")
        left, right = [image.crop(crop).convert("RGB") for image in (a, b)]
        red, green, blue = ImageChops.difference(left, right).split()
        pixels = sum(ImageChops.lighter(ImageChops.lighter(red, green), blue).histogram()[17:])
    if pixels < 24:
        raise ValueError("The held PNG lacks a visible change inside the supplied Carousel crop")
    return pixels


def held_touch(module, raw, rect, minimum, half_page):
    pid, rows = module.load_trace(raw, allow_header_only=True)
    left, top, right, bottom = rect
    starts = [row for row in rows if row["source"] == "uikit-began"
              and left <= row["x_points"] <= right and top <= row["y_points"] <= bottom]
    if not starts:
        raise PendingEvidence("No raw UIKit touch began inside the Carousel")
    if len(starts) != 1:
        raise ValueError("Ambiguous UIKit Carousel touch start")
    start, = starts
    chain = [row for row in rows if row["touch"] == start["touch"]]
    identity = {key: start[key] for key in module.IDENTITY}
    if not all(identity.values()) or any(any(row[key] != value for key, value in identity.items()) for row in chain):
        raise ValueError("The raw UIKit touch changed tracker, window, or scene")
    if chain[0] != start or any(row["source"] != "uikit-moved" for row in chain[1:]):
        raise ValueError("A terminal or recognizer takeover preceded the Home permit")
    if len(chain) == 1:
        raise PendingEvidence("No raw UIKit MOVE for the original Carousel touch")
    for key in ("touch_uptime_s", "ui_event_uptime_s"):
        if chain[0][key] < 0 or any(a[key] > b[key] for a, b in zip(chain, chain[1:])):
            raise ValueError("The raw UIKit held touch clock is out of order")
    positions = [(start["x_points"] - row["x_points"], row["y_points"] - start["y_points"]) for row in chain[1:]]
    if max(abs(x) for x, _ in positions) >= half_page:
        raise ValueError("The held UIKit touch met or crossed half of a Carousel page")
    if not any(x >= minimum and x > abs(y) for x, y in positions):
        raise PendingEvidence("No qualifying horizontal UIKit MOVE in the Carousel")
    return ({"pid": pid, "window": hex(identity["window"]), "scene": hex(identity["scene"])},
            chain[-1]["ca_observed_s"])


def scene_prefix(module, raw, host, required, last_move):
    rows = raw.decode().splitlines()
    if (len(rows) < 2 or rows[0] != f'# nsh-ios-scene-trace/1 pid={host["pid"]}'
            or rows[1] != "event\twindow\tscene\tca_observed_s"):
        raise ValueError("Scene stream does not belong to the original NSH process")
    events, clock = [], []
    for line in rows[2:]:
        event, window, scene, observed = line.split("\t")
        if (module.pointer_value(window), module.pointer_value(scene)) != (
            int(host["window"], 16), int(host["scene"], 16)
        ):
            raise ValueError("The lifecycle stream changed UIWindow or UIWindowScene")
        events.append(event)
        clock.append(float(observed))
    if not all(isfinite(t) and t >= 0 for t in clock) or any(a >= b for a, b in zip(clock, clock[1:])):
        raise ValueError("The lifecycle Core Animation clock is out of order")
    staging = ["window-attached", "didActivate", "willDeactivate", "didEnterBackground", "didActivate"]
    if events[:2] == ["window-attached", "willDeactivate"]:
        del staging[1]
    if events != staging[:len(events)]:
        raise ValueError("Unexpected lifecycle event on the original UIWindowScene")
    if len(events) < 2 or required not in events[2 if len(staging) == 5 else 1:]:
        if required != "interrupt" or not events:
            raise PendingEvidence(f"Waiting for original window {required}")
    if required == "interrupt" and "willDeactivate" in events:
        raise ValueError("The original scene was already interrupted before the Home permit")
    if required == "didEnterBackground" and events[-1] != "didEnterBackground":
        raise ValueError("The original scene reactivated before the resume permit")
    if "willDeactivate" in events and not clock[0] <= last_move <= clock[events.index("willDeactivate")]:
        raise ValueError("UIKit movement did not precede the matched scene interruption")
    return list(zip(events, clock))


class FileEvidence:
    """Inspect fixed paths, geometry, and a caller-owned live recorder check."""

    def __init__(self, phases, *, before, held, touch, scene, crop, rect, half_page, recorder_active, minimum=4):
        self.phases = phases
        self.before, self.held, self.touch, self.scene = before, held, touch, scene
        self.crop, self.rect, self.half_page = crop, rect, half_page
        self.minimum, self.recorder_active = minimum, recorder_active
        self.hold_touch = self.hold_scene = self.background_touch = self.background_scene = self.last_move = None
        if not all(map(isfinite, (*rect, half_page, minimum))) or not (
            rect[0] < rect[2] and rect[1] < rect[3] and 0 < minimum < half_page
        ):
            raise ValueError("Invalid controlled Carousel touch geometry")

    def __call__(self, stage, host, root):
        if not self.recorder_active():
            raise PendingEvidence("The caller has not confirmed an active original recorder")
        touch = read_file(self.touch, "original UIKit touch trace", trace=True)
        scene = read_file(self.scene, "original UIKit scene trace", trace=True)
        if stage == "interrupt":
            host, self.last_move = held_touch(self.phases, touch, self.rect, self.minimum, self.half_page)
            scene_prefix(self.phases, scene, host, "interrupt", self.last_move)
            before = read_file(self.before, "original before PNG", png=True)
            held = read_file(self.held, "original held PNG", png=True)
            pixels = held_difference(before, held, self.crop)
            self.hold_touch, self.hold_scene = touch, scene
            details = {"before_sha256": sha256(before).hexdigest(), "held_sha256": sha256(held).hexdigest(),
                       "changed_pixels_in_carousel_crop": pixels}
        else:
            touch_anchor, scene_anchor = (
                (self.hold_touch, self.hold_scene) if stage == "resume"
                else (self.background_touch, self.background_scene)
            )
            if not touch.startswith(touch_anchor) or not scene.startswith(scene_anchor):
                raise ValueError("Original diagnostic streams no longer preserve their earlier bytes")
            phase = "didEnterBackground" if stage == "resume" else "didActivate"
            details = {"lifecycle_ca_seconds": scene_prefix(self.phases, scene, host, phase, self.last_move)}
            if stage == "resume":
                self.background_touch, self.background_scene = touch, scene
            else:
                details["uikit_cancel"] = "unverified"
                try:
                    cancelled = self.phases.extract(touch, "uikit-cancelled", self.rect,
                                                    self.half_page, self.minimum, "left")
                    details["uikit_scene"] = self.phases.verify_scene(scene, cancelled)
                except ValueError as error:
                    details["uikit_reason"] = str(error)
                else:
                    details["uikit_cancel"] = "callback-observed"
        for label, raw in (("touch", touch), ("scene", scene)):
            publish_file(root / f"{stage}-{label}.tsv", raw)
            details[f"{label}_sha256"] = sha256(raw).hexdigest()
        return Evidence(host, details)
