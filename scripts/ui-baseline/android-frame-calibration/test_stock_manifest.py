"""Probe exact stock discovery records without reading a real credential."""
from pathlib import Path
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
