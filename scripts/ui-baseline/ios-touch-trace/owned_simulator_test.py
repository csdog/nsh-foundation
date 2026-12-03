"""Synthetic exact-device readiness checks without a simulator or subprocess."""
import json
import os
from pathlib import Path
import plistlib
import shutil
from subprocess import TimeoutExpired
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from owned_simulator import (
    DEVICE_SET_PARTS, HOME_REPROBE_TIMEOUT, HOME_TIMEOUT, PRIMARY_HOME, REPROBE_HOME,
    capture_owned_home, device_properties, prove_live_uuid, selected_device, verify,
)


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

    def mock_home_probe(self, responses):
        replies = iter(responses)

        def probe(command, limit, *, stdout, stderr):
            expected_limit, status, timed_out, out, err = next(replies)
            self.assertEqual(command, ["/usr/bin/xcrun", "simctl", "getenv", self.udid, "HOME"])
            self.assertEqual(limit, expected_limit)
            stdout.write(out)
            stderr.write(err)
            return status, timed_out

        return patch("owned_simulator.run_owned", side_effect=probe)

    def test_owned_home_primary_success_does_not_reprobe(self):
        replies = [(HOME_TIMEOUT, 0, False, self.home.encode(), b"")]
        with self.mock_home_probe(replies) as run:
            capture_owned_home(self.output, self.host_home)
        run.assert_called_once()
        self.assertEqual((self.output / f"{PRIMARY_HOME}.stdout").read_bytes(), self.home.encode())
        self.assertEqual((self.output / f"{PRIMARY_HOME}.plist").read_bytes(), self.plist.read_bytes())
        self.assertFalse((self.output / f"{REPROBE_HOME}.json").exists())

    def test_owned_home_reprobes_once_and_archives_both_exact_reads(self):
        replies = [(HOME_TIMEOUT, 124, True, b"", b""),
                   (HOME_REPROBE_TIMEOUT, 0, False, self.home.encode(), b"")]
        clock = (0, HOME_TIMEOUT, HOME_TIMEOUT + 1, HOME_TIMEOUT + 8)
        with self.mock_home_probe(replies) as run, patch("owned_simulator.time.monotonic", side_effect=clock):
            capture_owned_home(self.output, self.host_home)
        self.assertEqual(run.call_count, 2)
        command = ["/usr/bin/xcrun", "simctl", "getenv", self.udid, "HOME"]
        first = json.loads((self.output / f"{PRIMARY_HOME}.json").read_bytes())
        second = json.loads((self.output / f"{REPROBE_HOME}.json").read_bytes())
        self.assertEqual(first, {"command": command, "elapsed_seconds": HOME_TIMEOUT, "timeout_seconds": HOME_TIMEOUT,
                                 "timed_out": True, "cleanup_timed_out": False, "exit": 124})
        self.assertEqual(second, {"command": command, "elapsed_seconds": 7, "timeout_seconds": HOME_REPROBE_TIMEOUT,
                                  "timed_out": False, "cleanup_timed_out": False, "exit": 0})
        first_stdout = self.output / f"{PRIMARY_HOME}.stdout"
        self.assertEqual(first_stdout.read_bytes(), b"")
        self.assertEqual((self.output / f"{PRIMARY_HOME}.stderr").read_bytes(), b"")
        self.assertEqual((self.output / f"{REPROBE_HOME}.stdout").read_bytes(), self.home.encode())
        for name in (f"{REPROBE_HOME}.plist", "simulator-device-before-home-reprobe.plist"):
            self.assertEqual((self.output / name).read_bytes(), self.plist.read_bytes())

        with (patch("owned_simulator.Path.home", return_value=self.host_home),
              self.mock_home_probe([(HOME_TIMEOUT, 0, False, b"/different/device\n", b"")]) as launch_probe):
            with self.assertRaisesRegex(ValueError, "does not identify"):
                prove_live_uuid(self.output, self.udid)
        launch_probe.assert_called_once()
        self.assertEqual(first_stdout.read_bytes(), b"")

    def test_owned_home_does_not_reprobe_other_results(self):
        outcomes = (
            (124, False, b"", b"", HOME_TIMEOUT),
            (124, True, b"partial output", b"", HOME_TIMEOUT),
            (124, True, b"", b"device error", HOME_TIMEOUT),
            (124, True, b"", b"", HOME_TIMEOUT - 1),
            (0, False, b"/different/device\n", b"", 1),
            (1, False, b"", b"device error", 1),
        )
        for index, (status, timed_out, out, err, elapsed) in enumerate(outcomes):
            with self.subTest(index=index):
                output = self.output.with_name(f"evidence-{index}")
                shutil.copytree(self.output, output)
                replies = [(HOME_TIMEOUT, status, timed_out, out, err)]
                with self.mock_home_probe(replies) as run, patch("owned_simulator.time.monotonic", side_effect=(0, elapsed)):
                    with self.assertRaises(ValueError):
                        capture_owned_home(output, self.host_home)
                run.assert_called_once()
                self.assertFalse((output / f"{REPROBE_HOME}.json").exists())

    def test_owned_home_does_not_reprobe_after_uncertain_cleanup(self):
        command = ["/usr/bin/xcrun", "simctl", "getenv", self.udid, "HOME"]
        with (patch("owned_simulator.time.monotonic", side_effect=(0, HOME_TIMEOUT + 5)),
              patch("owned_simulator.run_owned", side_effect=TimeoutExpired(command, 5)) as run):
            with self.assertRaisesRegex(ValueError, f"{PRIMARY_HOME} did not succeed"):
                capture_owned_home(self.output, self.host_home)
        run.assert_called_once()
        first = json.loads((self.output / f"{PRIMARY_HOME}.json").read_bytes())
        self.assertEqual(first, {"command": command, "elapsed_seconds": HOME_TIMEOUT + 5,
                                 "timeout_seconds": HOME_TIMEOUT, "timed_out": True,
                                 "cleanup_timed_out": True, "exit": None})
        self.assertEqual((self.output / f"{PRIMARY_HOME}.stdout").read_bytes(), b"")
        self.assertEqual((self.output / f"{PRIMARY_HOME}.stderr").read_bytes(), b"")
        self.assertFalse((self.output / f"{REPROBE_HOME}.json").exists())

    def test_owned_home_requires_terminal_boot_and_current_plist_for_reprobe(self):
        command = ["bootstatus", self.udid, "-b"]
        boot_log = (self.output / "simulator-bootstatus.stdout").read_bytes()
        self.write_receipt("simulator-bootstatus", command, b"not finished")
        with self.mock_home_probe([]) as run:
            with self.assertRaisesRegex(ValueError, "terminal Finished"):
                capture_owned_home(self.output, self.host_home)
        run.assert_not_called()

        self.write_receipt("simulator-bootstatus", command, boot_log)
        self.plist.write_bytes(plistlib.dumps(dict(self.properties, state=1)))
        replies = [(HOME_TIMEOUT, 124, True, b"", b"")]
        with self.mock_home_probe(replies) as run, patch("owned_simulator.time.monotonic", side_effect=(0, HOME_TIMEOUT)):
            with self.assertRaisesRegex(ValueError, "does not attest"):
                capture_owned_home(self.output, self.host_home)
        run.assert_called_once()
        self.assertFalse((self.output / f"{REPROBE_HOME}.json").exists())

    def test_owned_home_never_retries_the_reprobe_or_accepts_plist_alone(self):
        replies = [(HOME_TIMEOUT, 124, True, b"", b""), (HOME_REPROBE_TIMEOUT, 124, True, b"", b"")]
        clock = (0, HOME_TIMEOUT, HOME_TIMEOUT + 1, HOME_TIMEOUT + HOME_REPROBE_TIMEOUT + 1)
        with self.mock_home_probe(replies) as run, patch("owned_simulator.time.monotonic", side_effect=clock):
            with self.assertRaisesRegex(ValueError, f"{REPROBE_HOME} did not succeed"):
                capture_owned_home(self.output, self.host_home)
        self.assertEqual(run.call_count, 2)
        self.assertTrue((self.output / f"{REPROBE_HOME}.json").exists())
        self.assertFalse((self.output / f"{REPROBE_HOME}.plist").exists())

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
