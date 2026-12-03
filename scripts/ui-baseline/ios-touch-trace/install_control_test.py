"""Offline checks of archive, dispatch, and one-install simulator ownership."""
from io import BytesIO
import json
from pathlib import Path
import signal
import subprocess
import tarfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import install_control as control

UDID = "4DB761D6-23FE-4C68-BC7C-515EA8FEFFEA"
GIT_SHA = "42" * 20
DEVICE = {"name": control.DEVICE, "udid": UDID, "state": "Shutdown", "isAvailable": True}
DISPATCH = {
    "GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_REPOSITORY": control.REPOSITORY,
    "GITHUB_REF": control.REF,
    "GITHUB_WORKFLOW_REF": f"{control.REPOSITORY}/.github/workflows/ui-baseline.yml@{control.REF}",
    "GITHUB_SHA": GIT_SHA, "RUNNER_ENVIRONMENT": "github-hosted",
}


def app_inventory(present):
    return f'{{\n    "{control.IDENTIFIER}" = {{\n    }};\n}}\n' if present else "{\n}\n"


class HostInstallControlTest(unittest.TestCase):
    def test_dispatch_and_simulator_ownership_are_exact(self):
        self.assertEqual(control.hosted_revision(DISPATCH), GIT_SHA)
        for key in DISPATCH:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "exact manually dispatched"):
                control.hosted_revision(DISPATCH | {key: "other"})
        self.assertEqual(control.device_udid({control.RUNTIME: [DEVICE]}), UDID)
        for devices in ({}, {control.RUNTIME: [DEVICE, DEVICE]},
                        {control.RUNTIME: [DEVICE | {"state": "Booted"}]},
                        {control.RUNTIME: [DEVICE | {"name": "iPhone 16"}]},
                        {control.RUNTIME: [DEVICE | {"isAvailable": False}]}):
            with self.subTest(devices=devices), self.assertRaisesRegex(ValueError, "one available, stopped"):
                control.device_udid(devices)

    def test_only_the_exact_regular_simulator_host_is_extracted(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / "test.tar.gz"
            target = root / "target"
            binary = b"fixed public host"
            original = root / "original"
            original.write_bytes(binary)
            for kind in (tarfile.REGTYPE, tarfile.SYMTYPE):
                info = tarfile.TarInfo(control.HOST_PATH)
                info.mode = 0o755
                info.type = kind
                info.size = len(binary) if kind == tarfile.REGTYPE else 0
                info.linkname = "replacement"
                with tarfile.open(archive, "w:gz") as out:
                    out.addfile(info, BytesIO(binary))
                with patch.multiple(control, ARCHIVE_SHA=control.digest(archive), HOST_BYTES=len(binary),
                                    HOST_SHA=control.digest(original)):
                    if kind == tarfile.REGTYPE:
                        control.extract_host(archive, target)
                        self.assertEqual(target.read_bytes(), binary)
                        target.unlink()
                    else:
                        with self.assertRaisesRegex(ValueError, "exact simulator dev host"):
                            control.extract_host(archive, target)
            with self.assertRaisesRegex(ValueError, "archive SHA-256"):
                control.extract_host(archive, target)
            self.assertFalse(target.exists())

    def test_deadline_kills_only_its_own_simctl_child(self):
        child = Mock(pid=121, poll=Mock(return_value=None))
        command = [control.XCRUN, "simctl", "install", UDID, "/tmp/NshDev.app"]
        child.wait.side_effect = (subprocess.TimeoutExpired(command, 180), -signal.SIGKILL)
        with (patch.object(control.subprocess, "Popen", return_value=child) as popen,
              patch.object(control.os, "killpg") as kill):
            self.assertEqual(control.invoke(command, 180, 1, 2), (124, True))
        popen.assert_called_once_with(command, stdout=1, stderr=2, start_new_session=True)
        kill.assert_called_once_with(121, signal.SIGKILL)

    def run_control(self, *, install_code, previously_owned=False, installed=False, foreign=False,
                    developer_dir=control.DEVELOPER_DIR, toolchain_output=None):
        outcome = {"commands": {}, "status": "unverified"}
        commands = {}
        with TemporaryDirectory() as directory:
            root = Path(directory)
            work, output = root / "temp", root / "outputs"
            work.mkdir()
            output.mkdir()
            simulated = (root / "Library/Developer/CoreSimulator/Devices" / UDID
                         / "data/Containers/Bundle/Application")
            signed_bundle = (root / "foreign" if foreign else simulated / "owned") / "NshDev.app"
            signed_bundle.mkdir(parents=True)

            receipts = {"toolchain": "Xcode 26.2\nBuild version 17C52\n", "simulator-sdk": "26.2\n",
                        "simctl-location": f"{control.DEVELOPER_DIR}/usr/bin/simctl\n"}
            receipts.update(toolchain_output or {})

            def recorded(_output, _outcome, name, args, timeout, *, required=True):
                self.assertNotIn(name, commands)
                commands[name] = (args, timeout)
                stdout, status = receipts.get(name, ""), 0
                if name == "download-runtime":
                    (work / control.ASSET).write_bytes(b"test control archive")
                if name == "signature-identity":
                    (output / f"{name}.stderr").write_text(f"Identifier={control.IDENTIFIER}\nSignature=adhoc\n")
                if name == "devices-before":
                    stdout = json.dumps({"devices": {control.RUNTIME: [DEVICE]}})
                if name in ("apps-before", "apps-after"):
                    stdout = app_inventory(previously_owned if name == "apps-before" else installed)
                if name == "install":
                    status = install_code
                    if installed:
                        shutil_source = work / "NshDev.app"
                        for file in shutil_source.iterdir():
                            (signed_bundle / file.name).write_bytes(file.read_bytes())
                if name == "installed-container":
                    status = 0 if installed else 1
                    stdout = str(signed_bundle) if installed else ""
                (output / f"{name}.stdout").write_text(stdout)
                return status

            with (patch.dict(control.os.environ, DEVELOPER_DIR=developer_dir),
                  patch.object(control, "recorded", side_effect=recorded),
                  patch.object(control.Path, "home", return_value=root),
                  patch.object(control, "extract_host", side_effect=lambda archive, binary: binary.write_bytes(b"signed"))):
                error = None
                try:
                    control.control(output, work, outcome)
                except ValueError as exc:
                    error = str(exc)
        return outcome, commands, error

    def test_unpinned_toolchain_cannot_access_a_simulator(self):
        for kwargs, reason in (
            ({"developer_dir": ""}, "pinned DEVELOPER_DIR"),
            ({"toolchain_output": {"toolchain": "Xcode 16.4\nBuild version 16F6\n"}}, "requires Xcode 26.2"),
            ({"toolchain_output": {"toolchain": "Xcode 26.2\nBuild version changed\n"}}, "build 17C52"),
            ({"toolchain_output": {"simulator-sdk": "26.3\n"}}, "iPhoneSimulator 26.2 SDK"),
            ({"toolchain_output": {"simctl-location": "/other/usr/bin/simctl\n"}}, "outside the pinned Xcode"),
        ):
            with self.subTest(kwargs=kwargs):
                report, calls, error = self.run_control(install_code=0, installed=True, **kwargs)
                self.assertIn(reason, error)
                self.assertEqual(report["status"], "unverified")
                self.assertNotIn("devices-before", calls)
                self.assertNotIn("boot", calls)
                self.assertNotIn("install", calls)

    def test_one_bound_install_no_launch_and_only_owned_cleanup(self):
        report, calls, error = self.run_control(install_code=0, installed=True)
        self.assertIsNone(error)
        self.assertEqual(report["status"], "official-dev-host-installed")
        self.assertEqual(report["toolchain"]["build"], "17C52")
        self.assertEqual(report["toolchain"]["simulator_sdk"], "26.2")
        self.assertEqual(report["installed_host"]["bundle_id"], control.IDENTIFIER)
        self.assertEqual(calls["install"][0][:4], [control.XCRUN, "simctl", "install", UDID])
        self.assertEqual(calls["install"][1], 180)
        self.assertEqual(calls["cleanup-app"][0][2:], ["uninstall", UDID, control.IDENTIFIER])
        self.assertEqual(calls["cleanup-device"][0][2:], ["shutdown", UDID])
        self.assertFalse(any("launch" in args for args, _ in calls.values()))
        for installed in (False, True):
            report, calls, error = self.run_control(install_code=124, installed=installed)
            self.assertIn("did not report success", error)
            self.assertEqual(report["status"], "unverified")
            self.assertIn("guest-installer-log", calls)
            self.assertIn("host-simulator-log", calls)
            self.assertEqual("cleanup-app" in calls, installed)
        report, calls, error = self.run_control(install_code=0, installed=True, previously_owned=True)
        self.assertIn("already installed", error)
        self.assertNotIn("install", calls)
        self.assertNotIn("cleanup-app", calls)

    def test_foreign_bundle_path_is_never_accepted(self):
        report, calls, error = self.run_control(install_code=0, installed=True, foreign=True)
        self.assertIn("bundle inventory did not match", error)
        self.assertIn("outside the selected simulator", report["container_inspection_error"])
        self.assertIn("guest-installer-log", calls)
        self.assertEqual(report["status"], "unverified")
