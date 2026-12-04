"""Exercise the integration between reviewed Android capability helpers."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, call, patch
from contextlib import redirect_stderr
from io import StringIO

import pair_driver
import pair_entry


class EntryTest(unittest.TestCase):
    def test_wrapper_records_original_installed_member_receipts(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "evidence").mkdir()
            (root / "sdk").mkdir()
            vendor_emulator = root / "vendor-emulator"
            (vendor_emulator / "lib").mkdir(parents=True)
            original_proto = vendor_emulator / "lib/emulator_controller.proto"
            original_proto.write_bytes(b"offline fixture")
            (root / "sdk/emulator").symlink_to(vendor_emulator)
            path = root / ".android/avd/running/pid_19.ini"
            path.parent.mkdir(parents=True)
            path.write_text("avd.id=nsh-baseline\nport.adb=5555\nport.serial=5554\n"
                            "grpc.token=never-display-this-test-secret\n")
            path.chmod(0o600)
            leased = Mock(owner={"pid": 19, "boot": "pinned-boot"})
            apk_hash = "a" * 64
            absent = {"package": "com.longbridge.nsh.host", "apk": None, "status": "absent"}
            present = {"package": "com.longbridge.nsh.host", "apk": {"sha256": apk_hash}, "status": "present"}

            def fake_pair(settings, preflight, installed_apk, new_lease):
                self.assertEqual(settings.root, root / "trials")
                self.assertEqual(settings.discovery_manifest, path)
                self.assertEqual(settings.stock_proto, original_proto)
                self.assertEqual(settings.cli_sha256, pair_entry.CLI_SHA256)
                self.assertIs(preflight, pair_entry.preflight)
                same_lease = new_lease("a" * 16)
                self.assertIs(same_lease, leased)
                self.assertIsNone(installed_apk(same_lease))
                self.assertEqual(installed_apk(same_lease), apk_hash)
                self.assertIs(new_lease("b" * 16), leased)
                self.assertEqual([entry for entry in leased.mock_calls if entry[0] in ("verify", "_on_guest")], [
                    call.verify(leased.owner),
                    call._on_guest(("shell", "-T", "input", "keyevent", "82"), 12),
                    call.verify(leased.owner),
                ])

            logs = StringIO()
            with redirect_stderr(logs), patch.dict(os.environ, {
                "NSH_ANDROID_CALIBRATION_WORK": str(root), "ANDROID_HOME": str(root / "sdk"),
            }, clear=True), patch.object(pair_entry, "HOME_CONTEXT", root), \
                 patch.object(pair_entry, "issued", return_value={"LAUNCHER_OWNER": "19 20"}), \
                 patch.object(pair_entry, "TraceLease", return_value=leased), \
                 patch.object(pair_entry, "inspect_installed_host", side_effect=[absent, present]), \
                 patch.object(pair_entry, "run_pair", side_effect=fake_pair):
                pair_entry.main()

            events = [json.loads(line) for line in logs.getvalue().splitlines()]
            self.assertEqual([event["phase"] for event in events if event.get("status") == "passed"],
                             ["callback-environment", "issued-lease", "discovery-selection",
                              "discovery-protection", "callback-settings", "startup-lease-create",
                              "startup-unlock-preverify", "startup-unlock-keyevent", "startup-unlock-postverify",
                              "startup-lease-create"])
            self.assertNotIn(str(root), logs.getvalue())
            self.assertNotIn("never-display-this-test-secret", logs.getvalue())
            output = (root / "evidence" / "installed-host.jsonl").read_text()
            self.assertEqual([json.loads(line) for line in output.splitlines()], [absent, present])

    def test_attempted_startup_unlock_is_never_sent_again_after_timeout(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stock_proto = root / "sdk/emulator/lib/emulator_controller.proto"
            stock_proto.parent.mkdir(parents=True)
            stock_proto.write_bytes(b"offline fixture")
            unlock = ("shell", "-T", "input", "keyevent", "82")
            private = "never-output-this-test-command-or-its-streams"
            leased = Mock(owner={"pid": 19, "boot": "pinned-boot"})
            leased._on_guest.side_effect = subprocess.TimeoutExpired(
                [private, *unlock], 12, output=private.encode(), stderr=private.encode()
            )

            def fake_pair(_settings, *, new_lease, **_):
                with self.assertRaises(subprocess.TimeoutExpired):
                    new_lease("a" * 16)
                with self.assertRaisesRegex(ValueError, "one startup unlock"):
                    new_lease("b" * 16)
                leased._on_guest.assert_called_once_with(unlock, 12)
                leased.verify.assert_called_once_with(leased.owner)

            logs = StringIO()
            with (redirect_stderr(logs), patch.dict(os.environ, {
                      "NSH_ANDROID_CALIBRATION_WORK": str(root), "ANDROID_HOME": str(root / "sdk"),
                  }, clear=True),
                  patch.object(pair_entry, "issued", return_value={"LAUNCHER_OWNER": "19 20"}),
                  patch.object(pair_entry, "discovery", return_value=root / "pid_19.ini"),
                  patch.object(pair_entry.preflight, "manifest"),
                  patch.object(pair_entry, "TraceLease", return_value=leased) as create,
                  patch.object(pair_entry, "run_pair", side_effect=fake_pair)):
                pair_entry.main()
            create.assert_called_once()
            events = map(json.loads, logs.getvalue().splitlines())
            self.assertEqual([event for event in events if event.get("status") == "failed"],
                             [{"event": "android-calibration-callback", "phase": "startup-unlock-keyevent",
                               "status": "failed", "classification": "unlock-input-timeout"}])
            self.assertNotIn(private, logs.getvalue())

    def test_unlock_route_timeout_can_remain_unattributed(self):
        logs = StringIO()
        with redirect_stderr(logs), self.assertRaises(subprocess.TimeoutExpired):
            with pair_driver.callback_stage("startup-unlock-keyevent"):
                raise subprocess.TimeoutExpired(["ss", "private-route"], 2)
        self.assertEqual(json.loads(logs.getvalue().splitlines()[-1])["classification"], "timeout")
        self.assertNotIn("private-route", logs.getvalue())

    def test_native_ready_admits_existing_terminal_png_and_classifies_child_exit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".nsh").mkdir()
            name = f"calibration-ready-{'a' * 16}-{'b' * 32}-10-20.png"
            ready = root / ".nsh" / name
            ready.write_bytes(b"Example original PNG" + bytes.fromhex("0000000049454e44ae426082"))
            self.assertEqual(pair_driver.original_ready(root, "a" * 16, Mock(poll=Mock(return_value=None))),
                             (ready, "b" * 32))
            with self.assertRaises(pair_driver.NativeReadyError) as error:
                pair_driver.original_ready(root, "a" * 16, Mock(poll=Mock(return_value=7)))
            self.assertEqual((error.exception.reason, error.exception.child_exit), ("child-exit", 7))

    def test_native_ready_failure_log_reports_only_pinned_markers(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            log = root / "host.log"
            log.write_bytes(b"errors from path secret: no App.tsx\n"
                            b"apksigner failed: hidden private content\n" + b" " * (128 * 1024)
                            + b"INSTALL_FAILED_TIMEOUT")
            log.chmod(0o600)
            self.assertEqual(pair_driver.native_failure_hints(log), ["app-entry", "android-build"])
            log.chmod(0o644)
            self.assertEqual(pair_driver.native_failure_hints(log), [])
            alias = root / "host-alias.log"
            alias.symlink_to(log)
            self.assertEqual(pair_driver.native_failure_hints(alias), [])

    def test_ready_archive_keeps_exact_bytes_and_excludes_link(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "evidence").mkdir()
            name = f"calibration-ready-{'a' * 16}-{'b' * 32}-10-20.png"
            stock = root / "trials/stock/project/.nsh"
            tagged = root / "trials/tagged/project/.nsh"
            stock.mkdir(parents=True)
            tagged.mkdir(parents=True)
            raw = b"\x89PNG\r\n\x1a\n" + bytes.fromhex("0000000049454e44ae426082")
            (stock / name).write_bytes(raw)
            (tagged / name).symlink_to(stock / name)
            pair_entry.archive_ready(root)
            self.assertEqual((root / "evidence" / f"stock-{name}").read_bytes(), raw)
            self.assertFalse((root / "evidence" / f"tagged-{name}").exists())


if __name__ == "__main__":
    unittest.main()
