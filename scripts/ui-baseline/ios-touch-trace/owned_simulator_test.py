"""Synthetic exact-device readiness checks without a simulator or subprocess."""
import json
import os
from pathlib import Path
import plistlib
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from owned_simulator import DEVICE_SET_PARTS, device_properties, prove_live_uuid, selected_device, verify


class OwnedSimulator(unittest.TestCase):
    udid = "383AFE6B-0670-4FE2-A83A-052AC9C5C34A"
    runtime = "com.apple.CoreSimulator.SimRuntime.iOS-26-2"
    model = "iPhone 16 Pro Max"

    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        parent = Path(root.name)
        self.output = parent / "evidence"
        self.output.mkdir()
        self.host_home = parent / "home"
        self.device_set = self.host_home.joinpath(*DEVICE_SET_PARTS)
        self.directory = self.device_set / self.udid
        (self.directory / "data").mkdir(parents=True)
        self.selected = {"udid": self.udid, "initial_state": "Shutdown",
                         "runtime": self.runtime, "device": self.model}
        self.record("simulator-selection.json", self.selected)
        self.write_receipt("simulator-list", ["list", "-j", "devices", "available"],
                           self.inventory("Shutdown"))
        self.write_receipt("simulator-boot", ["boot", self.udid], b"")
        self.write_receipt(
            "simulator-bootstatus", ["bootstatus", self.udid, "-b"],
            f"Monitoring boot status for {self.model} ({self.udid}).\n"
            "[2026-12-03 16:30:39 +0000] Status=4294967295, isTerminal=YES, Elapsed=01:35.\n"
            "\tFinished\n\n")
        self.direct = ["getenv", self.udid, "HOME"]
        self.home = str(self.directory / "data") + "\n"
        self.write_receipt("simulator-owned-home", self.direct, self.home)
        self.plist = self.directory / "device.plist"
        self.properties = {"UDID": self.udid, "runtime": self.runtime, "name": self.model, "state": 3}
        self.plist.write_bytes(plistlib.dumps(self.properties))

    def inventory(self, state, **overrides):
        dev = {"udid": self.udid, "state": state, "name": self.model, "isAvailable": True,
               "dataPath": str(self.directory / "data")}
        return json.dumps({"devices": {self.runtime: [dict(dev, **overrides)]}})

    def record(self, name, data):
        (self.output / name).write_text(json.dumps(data))

    def write_receipt(self, stage, command, data, *, result=0, timed_out=False, stderr=b""):
        self.record(stage + ".json", {"command": ["xcrun", "simctl", *command],
                                      "exit": result, "timed_out": timed_out})
        (self.output / (stage + ".stdout")).write_bytes(data.encode() if isinstance(data, str) else data)
        (self.output / (stage + ".stderr")).write_bytes(stderr)

    def test_exact_direct_and_nsh_inventory_match(self):
        self.assertEqual(verify(self.output, self.host_home), self.selected)
        self.assertEqual((self.output / "simulator-owned-device.plist").read_bytes(), self.plist.read_bytes())
        command = ["list", "devices", "available", "--json"]
        self.write_receipt("simulator-nsh-inventory", command, self.inventory("Booted"))
        verify(self.output, self.host_home, nsh_inventory=True)
        self.write_receipt("simulator-nsh-inventory", command, self.inventory("Shutdown"))
        with self.assertRaisesRegex(ValueError, "expected Booted"):
            verify(self.output, self.host_home, nsh_inventory=True)
        self.write_receipt("simulator-nsh-inventory", command, b"", result=124, timed_out=True)
        with self.assertRaisesRegex(ValueError, "did not succeed"):
            verify(self.output, self.host_home, nsh_inventory=True)

    def test_direct_cli_requires_fresh_matching_home_and_retains_initial_bytes(self):
        initial = self.output / "simulator-owned-home.stdout"
        with patch("owned_simulator.Path.home", return_value=self.host_home), patch("owned_simulator.run_owned") as run:
            def success(command, limit, *, stdout, stderr):
                self.assertEqual(command, ["/usr/bin/xcrun", "simctl", "getenv", self.udid, "HOME"])
                self.assertEqual(limit, 30)
                stdout.write(self.home.encode())
                return 0, False

            run.side_effect = success
            self.assertEqual(prove_live_uuid(self.output, self.udid), self.udid)
            run.assert_called_once()
            self.assertEqual(initial.read_bytes(), self.home.encode())
            self.assertEqual((self.output / "simulator-direct-home.plist").read_bytes(), self.plist.read_bytes())
            with self.assertRaises(FileExistsError):
                prove_live_uuid(self.output, self.udid)
            run.assert_called_once()

    def test_direct_cli_rejects_foreign_and_timed_out_live_home(self):
        with patch("owned_simulator.Path.home", return_value=self.host_home), patch(
            "owned_simulator.run_owned", return_value=(124, True)
        ) as run:
            with self.assertRaisesRegex(ValueError, "another simulator"):
                prove_live_uuid(self.output, "11111111-1111-1111-1111-111111111111")
            run.assert_not_called()
            with self.assertRaisesRegex(ValueError, "did not succeed"):
                prove_live_uuid(self.output, self.udid)
            self.assertEqual((self.output / "simulator-direct-home.stdout").read_bytes(), b"")
            self.assertFalse((self.output / "simulator-direct-home.plist").exists())

    def test_uuid_request_is_bound_to_the_real_inventory_name(self):
        self.record("simulator-selection.json", dict(self.selected, device=self.udid))
        actual = verify(self.output, self.host_home)
        self.assertEqual(actual, self.selected)
        command = ["list", "devices", "available", "--json"]
        self.write_receipt("simulator-nsh-inventory", command, self.inventory("Booted"))
        verify(self.output, self.host_home, nsh_inventory=True)
        self.write_receipt("simulator-nsh-inventory", command, self.inventory("Booted", name="Another model"))
        with self.assertRaisesRegex(ValueError, "name changed"):
            verify(self.output, self.host_home, nsh_inventory=True)
        self.record("simulator-selection.json", dict(self.selected, device="A foreign request"))
        with self.assertRaisesRegex(ValueError, "does not match"):
            verify(self.output, self.host_home)

    def test_both_inventories_require_the_same_trusted_device_set(self):
        initial = ["list", "-j", "devices", "available"]
        final = ["list", "devices", "available", "--json"]
        foreign = str(self.host_home / "different-set" / self.udid / "data")
        self.write_receipt("simulator-list", initial, self.inventory("Shutdown", dataPath=foreign))
        with self.assertRaisesRegex(ValueError, "Shutdown inventory belongs to another device set"):
            verify(self.output, self.host_home)
        self.write_receipt("simulator-list", initial, self.inventory("Shutdown"))
        self.write_receipt("simulator-nsh-inventory", final, self.inventory("Booted", dataPath=foreign))
        with self.assertRaisesRegex(ValueError, "Booted inventory belongs to another device set"):
            verify(self.output, self.host_home, nsh_inventory=True)

    def test_rejects_mismatched_live_transport_and_cached_state(self):
        for cmd, body, status, timed_out, error in (
            (self.direct, b"", 0, False, b""),
            (self.direct, self.home + self.home, 0, False, b""),
            (self.direct, "/other/data\n", 0, False, b""),
            (self.direct, self.home, 0, False, b"device reported an error"),
            (self.direct, b"", 124, True, b""),
            (["getenv", "booted", "HOME"], self.home, 0, False, b""),
        ):
            with self.subTest(cmd=cmd, body=body, status=status, error=error):
                self.write_receipt("simulator-owned-home", cmd, body, result=status,
                                   timed_out=timed_out, stderr=error)
                with self.assertRaises(ValueError):
                    verify(self.output, self.host_home)
        self.write_receipt("simulator-owned-home", self.direct, self.home)
        for change in ({"state": 1}, {"state": True}, {"runtime": "foreign"}, {"UDID": "other"}):
            self.plist.write_bytes(plistlib.dumps(dict(self.properties, **change)))
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "does not attest"):
                verify(self.output, self.host_home)

    def test_rejects_alias_and_duplicate_device_receipts(self):
        data = json.loads(self.inventory("Booted"))
        original = data["devices"][self.runtime][0]
        data["devices"][self.runtime].append(dict(original, udid=self.udid.lower()))
        with self.assertRaisesRegex(ValueError, "duplicated"):
            selected_device(json.dumps(data), self.selected, "Booted")
        self.write_receipt("simulator-bootstatus", ["bootstatus", self.udid, "-b"], b"partial output")
        with self.assertRaisesRegex(ValueError, "terminal Finished"):
            verify(self.output, self.host_home)

    def test_will_not_follow_links_or_read_special_property_files(self):
        self.plist.unlink()
        other = self.output / "foreign.plist"
        other.write_bytes(plistlib.dumps(self.properties))
        self.plist.symlink_to(other)
        with self.assertRaises(OSError):
            device_properties(self.host_home, self.udid)
        self.plist.unlink()
        os.mkfifo(self.plist)
        with self.assertRaisesRegex(ValueError, "not a regular file"):
            device_properties(self.host_home, self.udid)
        self.plist.unlink()
        self.plist.write_bytes(b"x" * (64 * 1024 + 1))
        with self.assertRaisesRegex(ValueError, "bounded"):
            device_properties(self.host_home, self.udid)
        self.plist.unlink()
        self.plist.write_bytes(other.read_bytes())
        (self.directory / "data").rmdir()
        (self.directory / "data").symlink_to(self.output, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "not a real directory"):
            device_properties(self.host_home, self.udid)
        moved = self.device_set / "stale-device"
        self.directory.rename(moved)
        self.directory.symlink_to(moved, target_is_directory=True)
        with self.assertRaises(OSError):
            device_properties(self.host_home, self.udid)

    def test_rejects_symlink_ancestor_under_trusted_home(self):
        original = self.device_set.parent.parent  # Developer
        moved = self.host_home / "moved-developer"
        original.rename(moved)
        original.symlink_to(moved, target_is_directory=True)
        with self.assertRaises(OSError):
            verify(self.output, self.host_home)

    def test_accepts_a_canonical_trusted_host_home_alias(self):
        alias = self.host_home.with_name("home-alias")
        alias.symlink_to(self.host_home, target_is_directory=True)
        self.assertEqual(verify(self.output, alias), self.selected)
        alias_guest = alias.joinpath(*DEVICE_SET_PARTS, self.udid, "data")
        self.write_receipt("simulator-owned-home", self.direct, str(alias_guest) + "\n")
        self.assertEqual(verify(self.output, alias), self.selected)
