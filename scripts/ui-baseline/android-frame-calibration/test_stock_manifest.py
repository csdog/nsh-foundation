"""Probe exact stock discovery records without reading a real credential."""
from ipaddress import ip_address
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import preflight


STOCK_PROPERTIES = {
    "avd.id": "nsh-baseline",
    "avd.name": "nsh-baseline",
    "emulator.build": "16970787",
    "emulator.version": "37.3.10.0",
    "grpc.port": "8554",
    "grpc.token": "t" * 88,
    "port.adb": "5555",
    "port.serial": "5554",
}


class StockManifestTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "avd/running/pid_19.ini"
        self.path.parent.mkdir(parents=True)

    def record(self, properties, extra=""):
        fields = "".join(f"{key}={value}\n" for key, value in sorted(properties.items()))
        self.path.write_text(fields + extra)
        # EmulatorAdvertisement uses one owner-readable/writable sticky file.
        self.path.chmod(0o1600)

    def test_pinned_stock_shape_uses_owned_filename_and_ports(self):
        self.record(STOCK_PROPERTIES)
        config = preflight.manifest(self.path, 19, stock=True)
        self.assertEqual(config, STOCK_PROPERTIES)
        with patch.object(preflight, "loopback_listeners", return_value="[::1]:8554") as validate:
            self.assertEqual(preflight.endpoint(config, 19), "[::1]:8554")
            validate.assert_called_once_with(19, 8554)
        with self.assertRaises(preflight.Unavailable):
            preflight.manifest(self.path, 20, stock=True)
        with self.assertRaises(preflight.Unavailable):
            preflight.manifest(self.path, 19)

    def test_existing_synthetic_fixture_still_requires_pid_outside_stock_mode(self):
        self.record({"pid": "19"})
        self.assertEqual(preflight.manifest(self.path, 19), {"pid": "19"})
        self.record({})
        with self.assertRaises(preflight.Unavailable):
            preflight.manifest(self.path, 19)

    def test_stock_refuses_malformed_or_foreign_identity(self):
        changes = {"pid": "20", "port.serial": "5556", "port.adb": "5557", "avd.id": "foreign"}
        for key, value in changes.items():
            self.record(STOCK_PROPERTIES | {key: value})
            with self.subTest(key=key), self.assertRaises(preflight.Unavailable):
                preflight.manifest(self.path, 19, stock=True)
        for required in ("port.adb", "port.serial", "avd.id"):
            self.record({key: value for key, value in STOCK_PROPERTIES.items() if key != required})
            with self.subTest(missing=required), self.assertRaises(preflight.Unavailable):
                preflight.manifest(self.path, 19, stock=True)
        self.record(STOCK_PROPERTIES | {"pid": "19"}, extra="port.adb=5555\n")
        with self.assertRaises(preflight.Unavailable):
            preflight.manifest(self.path, 19, stock=True)

    def test_stock_mode_keeps_protected_file_requirement(self):
        self.record(STOCK_PROPERTIES)
        self.path.chmod(0o662)
        with self.assertRaises(preflight.Unavailable):
            preflight.manifest(self.path, 19, stock=True)
        self.path.unlink()
        self.path.symlink_to(self.path.with_name("foreign.ini"))
        with self.assertRaises(OSError):
            preflight.manifest(self.path, 19, stock=True)



class StockEndpointTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.process = Path(temp.name)
        (self.process / "net").mkdir()
        (self.process / "fd").mkdir()
        (self.process / "fd" / "23").symlink_to("socket:[826]")
        self.rows()

    def rows(self, *entries):
        tables = {4: [], 6: []}
        for address, inode in entries:
            ip = ip_address(address)
            raw = ip.packed
            words = "".join(f"{int.from_bytes(raw[i:i + 4], sys.byteorder):08X}" for i in range(0, len(raw), 4))
            tables[ip.version].append(f"0: {words}:216A 0:0000 0A 0 0 0 1001 0 {inode}\n")
        for version, name in [(4, "tcp"), (6, "tcp6")]:
            (self.process / "net" / name).write_text("proc tcp header\n" + "".join(tables[version]))

    def endpoint(self):
        with patch.object(preflight, "Path", return_value=self.process):
            return preflight.endpoint(STOCK_PROPERTIES, 19)

    def test_same_inode_loopbacks_including_real_grpc_kernel_representation(self):
        for address, destination in (("::ffff:127.0.0.1", "127.0.0.1:8554"),
                                     ("127.0.0.1", "127.0.0.1:8554"), ("::1", "[::1]:8554")):
            self.rows((address, 826))
            with self.subTest(address=address):
                self.assertEqual(self.endpoint(), destination)

    def test_mapped_wildcard_foreign_address_owner_and_duplicate_still_refuse(self):
        reason = preflight.AdmissionReason
        cases = [
            ((), reason.LISTENER_ABSENT),
            ((("::ffff:0.0.0.0", 826),), reason.LISTENER_NONLOOPBACK),
            ((("::", 826),), reason.LISTENER_NONLOOPBACK),
            ((("::ffff:192.0.2.5", 826),), reason.LISTENER_NONLOOPBACK),
            ((("::ffff:127.0.0.1", 309),), reason.LISTENER_FOREIGN),
            ((("::ffff:127.0.0.1", 826), ("127.0.0.1", 826)), reason.LISTENER_MULTIPLE),
        ]
        for rows, expected in cases:
            self.rows(*rows)
            with self.subTest(rows=rows), self.assertRaises(preflight.Unavailable) as failure:
                self.endpoint()
            self.assertEqual(failure.exception.reason, expected)

    def test_safe_endpoint_diagnostic_distinguishes_metadata_from_kernel_state(self):
        reason = preflight.AdmissionReason
        cases = [
            ({"grpc.server_cert": "private-path"}, reason.CONTROLLER_ADDRESS_POLICY),
            ({"grpc.address": "private-address"}, reason.CONTROLLER_ADDRESS_POLICY),
            ({"grpc.token": ""}, reason.CONTROLLER_TOKEN),
            ({"grpc.port": "65536"}, reason.CONTROLLER_PORT),
        ]
        for fields, expected in cases:
            with self.subTest(expected=expected), self.assertRaises(preflight.Unavailable) as failure:
                preflight.endpoint(STOCK_PROPERTIES | fields, 19)
            self.assertEqual(failure.exception.reason, expected)
