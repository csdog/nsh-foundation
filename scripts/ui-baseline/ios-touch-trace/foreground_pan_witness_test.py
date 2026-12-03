"""Regression tests for matching a foreground digitizer event to the real touch and stock pan."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PIL import Image

import foreground_pan_witness as witness
from presentation_witness_test import trace
from verify_phases import HEADER

GEOMETRY = (198, 248, 202, 252, 177, 48, 0, 0, 380, 400, 390)
RECT = [0, 0, 380, 400]
SCENE = (
    b"# nsh-ios-scene-trace/1 pid=43\nevent\twindow\tscene\tca_observed_s\n"
    b"window-attached\t0x20\t0x30\t0.5\ndidActivate\t0x20\t0x30\t0.75\n"
)


def observation_rows():
    contact = dict(pid=43, window=0x20, scene=0x30, touch=0x40, scroll=0x50, pan=0x60, rect=RECT, y=0)
    receipt = {"collection_mask": 128, "finger_mask": 128, "position": [152, 250]}
    return [
        dict(contact, phase=phase, ca_s=when, x=x, state=state, dragging=dragging, digitizer=packet)
        for phase, when, x, state, dragging, packet in (
            ("began", 1.1, 0, 0, False, None),
            ("request", 4, 38, 2, True, receipt),
            ("cancel-delivery", 4.2, 38, 2, True, None),
            ("cancelled", 4.3, 0, 4, False, None),
            ("restored", 5, 0, 0, False, None),
        )
    ]


def original_touch(*, ended=False, changed_touch=False, final_x=152, timestamp=4.1):
    phase = "ended" if ended else "cancelled"
    phase_id = 3 if ended else 4
    touch = "0x41" if changed_touch else "0x40"
    lines = [
        "# nsh-ios-window-touch-trace/2 pid=43",
        "\t".join(HEADER),
        "1\tuikit-began\t0x20\t0x40\t0x20\t0x30\t0\t1\t1\t1\t200\t250",
        "2\tuikit-moved\t0x20\t0x40\t0x20\t0x30\t1\t2\t2\t2\t178\t250",
        "3\tuikit-moved\t0x20\t0x40\t0x20\t0x30\t1\t3.5\t3.5\t3.5\t152\t250",
        f"4\tuikit-{phase}\t0x20\t{touch}\t0x20\t0x30\t{phase_id}\t4\t4\t{timestamp}\t{final_x}\t250",
    ]
    return ("\n".join(lines) + "\n").encode()


def verify(rows, touch=None):
    raw = "".join(json.dumps(row) + "\n" for row in rows).encode()
    return witness.verify_events(raw, original_touch() if touch is None else touch, SCENE, GEOMETRY, 43)


class ForegroundPanWitness(unittest.TestCase):
    def test_direct_launcher_uses_live_uuid_private_cli_and_stock_runtime(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            harness = SimpleNamespace(udid="owned", output=root, project=root,
                                      trials={witness.LIFT: "lift"}, config=Mock(), start_native=Mock(return_value=9))
            receipt = root / "direct-cli-build.json"
            with (patch.dict(witness.os.environ, {"PATH": "/stock/bin", witness.DIRECT_UUID_ENV: "foreign"}),
                  patch.object(witness, "verified_environment", return_value=(root / "bin", root / "runtime")),
                  patch.object(witness, "prove_live_uuid", return_value="owned") as probe):
                self.assertEqual(witness.open_native_pair(harness, root / "shim", direct_receipt=receipt), ("lift", 9))
                probe.assert_called_once_with(root, "owned")
                env = harness.start_native.call_args.kwargs["env"]
                self.assertEqual(env[witness.DIRECT_UUID_ENV], "owned")
                self.assertEqual(env["PATH"], f"{root}/shim:{root}/bin:/stock/bin")
                self.assertEqual(env["NSH_RUNTIME"], str(root / "runtime"))
                witness.open_native_pair(harness, root / "shim")
                self.assertNotIn(witness.DIRECT_UUID_ENV, harness.start_native.call_args.kwargs["env"])
                probe.assert_called_once()

    def test_failed_live_uuid_never_launches_private_cli(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            harness = SimpleNamespace(udid="owned", output=root, project=root, config=Mock(), start_native=Mock())
            with (patch.object(witness, "verified_environment", return_value=(root / "bin", root / "runtime")),
                  patch.object(witness, "prove_live_uuid", side_effect=ValueError("lost simulator"))):
                with self.assertRaisesRegex(ValueError, "lost simulator"):
                    witness.open_native_pair(harness, root / "shim", direct_receipt=root / "direct-cli-build.json")
                harness.start_native.assert_not_called()

    def test_cancel_launch_permit_follows_verified_lift_archive(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            lift = SimpleNamespace(pid=43, record_marker=root / "record", finalize_marker=root / "final")
            ordinary = {"terminal": "uikit-ended", "pid": lift.pid}
            harness = SimpleNamespace(output=root, udid="selected", archive=Mock(return_value=ordinary))
            permit = root / witness.LAUNCH_PERMIT
            with (patch.object(witness, "unchanged_native_capture", side_effect=ValueError("changed")),
                  patch.object(witness, "paired_launches", return_value=(witness.LIFT,)),
                  patch.object(witness, "verify_host")):
                with self.assertRaisesRegex(ValueError, "changed"):
                    witness.archive_ordinary_lift(harness, lift, {})
            self.assertFalse(permit.exists())
            self.assertFalse(lift.finalize_marker.exists())
            lift.record_marker.unlink()
            with (patch.object(witness, "unchanged_native_capture"),
                  patch.object(witness, "paired_launches", return_value=(witness.LIFT,)),
                  patch.object(witness, "verify_host")):
                self.assertEqual(witness.archive_ordinary_lift(harness, lift, {}), ordinary)
            self.assertEqual(permit.read_bytes(), witness.CANCEL_ARM)
            self.assertEqual(lift.finalize_marker.read_bytes(), b"archived")
            harness.archive.assert_called_with(lift, finalize=False)

    def test_records_held_offset_before_stock_delegate_can_reposition(self):
        rows = observation_rows()
        self.assertEqual(verify(rows), (RECT, 38, rows))

    def test_missing_or_wrong_hand_and_finger_masks_fail_closed(self):
        for receipt in (None, {"collection_mask": 128, "position": [152, 250]},
                        {"collection_mask": 2, "finger_mask": 128, "position": [152, 250]},
                        {"collection_mask": 128, "finger_mask": 130, "position": [152, 250]}):
            with self.subTest(receipt=receipt), self.assertRaisesRegex(ValueError, "digitizer Cancel mask"):
                rows = observation_rows()
                rows[1]["digitizer"] = receipt
                verify(rows)

    def test_ordinary_ends_foreign_touch_or_other_coordinates_do_not_count(self):
        for touch, message in (
            (original_touch(ended=True), "did not end with uikit-cancelled"),
            (original_touch(changed_touch=True), "did not end with uikit-cancelled"),
            (original_touch(final_x=160), "share the original held coordinates"),
            (original_touch(timestamp=4.35), "do not bracket digitizer delivery"),
        ):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                verify(observation_rows(), touch)

    def test_missing_stock_action_or_already_reset_offset_does_not_count(self):
        rows = observation_rows()
        with self.assertRaisesRegex(ValueError, "one stock pan cancellation"):
            verify(rows[:3] + rows[4:])
        rows[2]["x"] = 0
        with self.assertRaisesRegex(ValueError, "measured held pose"):
            verify(rows)

    def test_requires_the_same_original_built_host_on_warm_start(self):
        with TemporaryDirectory() as directory:
            output = Path(directory)
            binary = output / "aarch64-apple-ios-sim/debug/nsh-app-docs-ios-host"
            binary.parent.mkdir(parents=True)
            binary.write_bytes(b"first original host bytes")
            receipt = {
                "host": binary.name, "target": "aarch64-apple-ios-sim",
                "foreground_patch_sha256": witness.FOREGROUND_PATCH_SHA,
                "host_binary": str(binary), "host_binary_sha256": sha256(binary.read_bytes()).hexdigest(),
            }
            artifact = output / "host-build.json"
            artifact.write_text(json.dumps(receipt))
            harness = SimpleNamespace(output=output)
            original = witness.verify_host(harness)
            self.assertEqual(witness.verify_host(harness, original), original)
            binary.write_bytes(b"changed host bytes")
            with self.assertRaisesRegex(ValueError, "does not match the pinned patch"):
                witness.verify_host(harness, original)
            receipt["host_binary_sha256"] = sha256(binary.read_bytes()).hexdigest()
            artifact.write_text(json.dumps(receipt))
            with self.assertRaisesRegex(ValueError, "changed the verified host build"):
                witness.verify_host(harness, original)


    def test_presentation_diagnostic_requires_original_bytes_and_same_native_owner(self):
        data, native = trace(transitioned=True)
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            trial = SimpleNamespace(folder=folder, touch=folder / "touch.tsv", pid=data["pid"])
            live = folder / f'nsh-ios-foreground-frames-{trial.pid}.json'
            archived = folder / "original-presentation.json"
            raw = (json.dumps(data) + "\n").encode()
            live.write_bytes(raw)
            archived.write_bytes(raw)
            result = witness.presentation_diagnostic(trial, native)
            self.assertEqual(result["status"], "presentation-transition-sampled")
            self.assertEqual(result["sha256"], witness.sha256(raw).hexdigest())

            live.write_bytes(raw + b" ")
            self.assertIn("changed during archival", witness.presentation_diagnostic(trial, native)["reason"])
            data["window"] += 1
            foreign = (json.dumps(data) + "\n").encode()
            live.write_bytes(foreign)
            archived.write_bytes(foreign)
            self.assertIn("another native target", witness.presentation_diagnostic(trial, native)["reason"])

    def test_presentation_diagnostic_refuses_missing_symlink_and_oversized_live_files(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            trial = SimpleNamespace(folder=folder, touch=folder / "touch.tsv", pid=367)
            live = folder / "nsh-ios-foreground-frames-367.json"
            other = folder / "unowned.json"
            other.write_bytes(b"{}\n")
            with self.assertRaisesRegex(ValueError, "No original display trace"):
                witness.live_presentation_trace(trial)
            live.symlink_to(other)
            with self.assertRaisesRegex(ValueError, "No original display trace"):
                witness.live_presentation_trace(trial)
            live.unlink()
            live.write_bytes(b"x" * (witness.PRESENTATION_MAX_BYTES + 1))
            with self.assertRaisesRegex(ValueError, "size limit"):
                witness.live_presentation_trace(trial)

    def test_matching_presentation_trace_cannot_supply_missing_original_movie_poses(self):
        data, native = trace(transitioned=True)
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            trial = SimpleNamespace(folder=folder, touch=folder / "touch.tsv", pid=367)
            raw = (json.dumps(data) + "\n").encode()
            (folder / "nsh-ios-foreground-frames-367.json").write_bytes(raw)
            (folder / "original-presentation.json").write_bytes(raw)
            self.assertEqual(witness.presentation_diagnostic(trial, native)["status"],
                             "presentation-transition-sampled")
        before = Image.new("L", (192, 96))
        before.putdata([(x * 83 + y * 73 + x * y * 5) % 256 for y in range(96) for x in range(192)])
        hold, shift = Image.new("L", before.size), 25
        hold.paste(before.crop((shift, 0, before.width, before.height)), (0, 0))
        with self.assertRaisesRegex(ValueError, "fewer than two distinct recoil poses"):
            witness.visible_return(before, hold, before, [before, hold, hold, before, before], shift)
