"""Generated test patterns exercise only the offline calibration validator."""

from hashlib import sha256
import json
from pathlib import Path
import plistlib
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from verify_calibration import BUNDLE, DEVICE, DEVICE_TYPE, RUNTIME, verify


UUID = "FD02B600-5405-4EAA-A0CC-D4380BE71419"
NONCE = "01234567"
HOME = f"/Users/runner/Library/Developer/CoreSimulator/Devices/{UUID}/data"
GRID = (0, 0, 16, 6)


def ordinal(number, nonce=NONCE):
    image = Image.new("RGB", (16, 6))
    for y, byte in enumerate(b"\x9d" + bytes.fromhex(nonce) + bytes([number])):
        for x in range(8):
            color = 255 if byte & (128 >> x) else 0
            image.putpixel((x, y), (color,) * 3)
            image.putpixel((x + 8, y), (255 - color,) * 3)
    return image


def archive(path, ordinals=range(20), *, managed=None):
    ordinal(0).save(path / "guest-anchor.png")
    inventory = {"devices": {RUNTIME: [{"udid": UUID, "name": DEVICE, "state": "Booted",
                                       "dataPath": HOME, "isAvailable": True}]}}
    for stage in ("before", "after"):
        (path / f"{stage}-inventory.stdout").write_text(json.dumps(inventory))
        (path / f"{stage}-home.stdout").write_text(HOME + "\n")
    rows = []
    with (path / "frames.bgra").open("wb") as raw:
        for i, number in enumerate(ordinals):
            frame = ordinal(number).convert("RGBA").tobytes("raw", "BGRA")
            rows.append({"index": i + 1, "complete": True, "status": 0, "host_ticks": str(20_000_000 * (i + 1)),
                         "callback_finished_ticks": str(20_000_000 * (i + 1) + 100), "display_ticks": str(20_000_000 * i + 1),
                         "pts_value": str(i), "pts_timescale": 50, "pts_flags": 1, "pts_epoch": "0",
                         "geometry": {"width": 16, "height": 6, "source_stride": 64, "packed_stride": 64,
                                      "content_rect": [0, 0, 16, 6], "content_scale": 1, "scale_factor": 1},
                         "raw_offset": raw.tell(), "raw_length": len(frame), "raw_sha256": sha256(frame).hexdigest()})
            raw.write(frame)
        size = raw.tell()
    manifest = {
        "schema": 1, "status": "finished", "observer_error": None, "capture_error": None, "udid": UUID,
        "runtime": RUNTIME, "window_id": 23, "owner_pid": 17, "run": NONCE, "owner_bundle": BUNDLE, "guest_home": HOME,
        "guest_anchor_sha256": sha256((path / "guest-anchor.png").read_bytes()).hexdigest(),
        "width": 16, "height": 6, "point_pixel_scale": 1, "filter_content_rect_points": [0, 0, 16, 6],
        "capture_started_ticks": "1", "capture_stopped_ticks": "1000000000", "mach_timebase_numer": 1,
        "mach_timebase_denom": 1, "callbacks": len(rows), "complete_frames": len(rows), "raw_bytes": size,
    }
    if managed:
        title = f"NSH SCK Calibration {NONCE}"
        manifest.update(ownership=managed, title=title)
        (path.parent / "create.stdout").write_text(UUID + "\n")
        if managed == "managed-direct-local":
            (path.parent / "device-set-before.json").write_text(json.dumps({
                "create": ["create", title, DEVICE_TYPE, RUNTIME],
                "device_set": str(Path(HOME).parent.parent), "existing_uuid_sha256": [],
            }))
        else:
            created = dict(udid=UUID, name=title, state="Shutdown", dataPath=HOME, isAvailable=True,
                           deviceTypeIdentifier=DEVICE_TYPE)
            (path.parent / "created-devices.stdout").write_text(json.dumps({"devices": {RUNTIME: [created]}}))
        (path.parent / "bootstatus.stdout").write_text(
            f"Monitoring boot status for {title} ({UUID}).\n[time] Status=4294967295, isTerminal=YES.\n\tFinished\n")
        (path.parent / "booted-home.stdout").write_text(HOME + "\n")
        props = dict(UDID=UUID, name=title, runtime=RUNTIME, deviceType=DEVICE_TYPE, isDeleted=False)
        for stage, state in (("created", 1), ("booted", 3), ("before", 3), ("after", 3)):
            root = path if stage in ("before", "after") else path.parent
            (root / f"{stage}-device.plist").write_bytes(plistlib.dumps(dict(props, state=state)))
        for stage in ("before", "after"):
            (path / f"{stage}-inventory.stdout").unlink()
    (path / "capture.json").write_text(json.dumps(manifest))
    write_rows(path, rows)
    return rows


def write_rows(path, rows):
    (path / "frames.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))


class Calibration(unittest.TestCase):
    def test_pixels_and_clocks(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)
            archive(path)
            proof = verify(path, GRID, GRID, UUID, 23, 17, NONCE)
            self.assertEqual(proof["status"], "calibration-only")
            self.assertEqual(proof["consecutive_interval"], [1, 19])

    def test_managed_direct_proof_uses_only_the_exact_postboot_uuid(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "original"
            path.mkdir()
            archive(path, managed="managed-direct")
            proof = verify(path, GRID, GRID, UUID, 23, 17, NONCE)
            self.assertEqual(proof["status"], "calibration-only")
            boot = path.parent / "bootstatus.stdout"
            original = boot.read_text()
            boot.write_text(original.replace(UUID, "another"))
            with self.assertRaisesRegex(ValueError, "bootstatus did not finish"):
                verify(path, GRID, GRID, UUID, 23, 17, NONCE)
            boot.write_text(original)
            (path.parent / "booted-home.stdout").write_text("/different/device/data\n")
            with self.assertRaisesRegex(ValueError, "prove the Simulator Booted"):
                verify(path, GRID, GRID, UUID, 23, 17, NONCE)
            (path.parent / "booted-home.stdout").write_text(HOME + "\n")
            changed = path / "after-device.plist"
            props = plistlib.loads(changed.read_bytes())
            changed.write_bytes(plistlib.dumps(dict(props, UDID="another")))
            with self.assertRaisesRegex(ValueError, "no longer belongs"):
                verify(path, GRID, GRID, UUID, 23, 17, NONCE)

    def test_managed_exact_create_cannot_promote_a_prior_or_non_shutdown_uuid(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "original"
            path.mkdir()
            archive(path, managed="managed-direct-local")
            self.assertEqual(verify(path, GRID, GRID, UUID, 23, 17, NONCE)["status"], "calibration-only")
            receipt = path.parent / "device-set-before.json"
            creation = json.loads(receipt.read_text())
            receipt.write_text(json.dumps(dict(creation, existing_uuid_sha256=[sha256(UUID.encode()).hexdigest()])))
            with self.assertRaisesRegex(ValueError, "unique new UUID"):
                verify(path, GRID, GRID, UUID, 23, 17, NONCE)
            receipt.write_text(json.dumps(dict(creation, device_set="/different/Devices")))
            with self.assertRaisesRegex(ValueError, "exact create operation"):
                verify(path, GRID, GRID, UUID, 23, 17, NONCE)
            receipt.write_text(json.dumps(creation))
            created = path.parent / "created-device.plist"
            props = plistlib.loads(created.read_bytes())
            created.write_bytes(plistlib.dumps(dict(props, state=2)))
            with self.assertRaisesRegex(ValueError, "not in Shutdown"):
                verify(path, GRID, GRID, UUID, 23, 17, NONCE)

    def test_presentation_alias_and_buffer_tampering(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)
            rows = archive(path)
            rows[2]["display_ticks"] = rows[1]["display_ticks"]
            write_rows(path, rows)
            with self.assertRaisesRegex(ValueError, "not both strictly increasing"):
                verify(path, GRID, GRID, UUID, 23, 17, NONCE)
            archive(path)
            with (path / "frames.bgra").open("r+b") as raw:
                raw.write(b"\xaa")
            with self.assertRaisesRegex(ValueError, "pixels changed"):
                verify(path, GRID, GRID, UUID, 23, 17, NONCE)

    def test_unowned_window_and_missing_cadence(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)
            archive(path, list(range(10)) + list(range(11, 22)))
            with self.assertRaisesRegex(ValueError, "identity changed"):
                verify(path, GRID, GRID, UUID, 24, 17, NONCE)
            with self.assertRaisesRegex(ValueError, "lacks 16 consecutive"):
                verify(path, GRID, GRID, UUID, 23, 17, NONCE)


if __name__ == "__main__":
    unittest.main()
