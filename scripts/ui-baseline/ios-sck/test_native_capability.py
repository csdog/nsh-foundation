"""Offline capability receipts. The new fixture's native execution still requires a Mac."""
from datetime import datetime
from io import BytesIO
import json
import os
from pathlib import Path
import plistlib
import tarfile
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from PIL import Image, ImageDraw

import native_capability as capability
from native_tools import CLEANUP, TIMELINE
from warm_stock import PRIMARY_FILES, adopt_stock, primary_input


UUID = "FD02B600-5405-4EAA-A0CC-D4380BE71419"
HOME = f"/Users/runner/Library/Developer/CoreSimulator/Devices/{UUID}/data"
XCODE = "/Applications/Xcode_16.4.app/Contents/Developer"
APP = XCODE + "/Applications/Simulator.app"
WINDOW = {"frame": [362, 29, 300, 668], "id": 28, "pid": 46979, "title": capability.DEVICE}
UPLOAD = {"artifact_id": "123", "artifact_sha256": "a" * 64, "source": "b" * 40, "workflow_sha": "c" * 40,
          "run_id": "55", "attempt": "1", "job": "probe", "runner_name": "mac",
          "runner_environment": "github-hosted", "scope": capability.SCOPE}
JUNIT = b"""<testsuites tests="1" failures="0" errors="0" skipped="0">
<testsuite name="Probe.test.ts" tests="1" failures="0" errors="0" skipped="0">
<testcase name="stock native simulator capability" classname="Probe.test.ts"/>
</testsuite></testsuites>"""


def write(folder, name, data):
    (folder / name).write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode())


def seal(folder):
    receipt = {name: UPLOAD[name] for name in capability.CONTEXT} | {
        "scope": capability.SCOPE, "status": "native-capability-only", "workflow_ref": capability.WORKFLOW_REF, "uuid": UUID,
        "original_sha256": {name: capability.digest((folder / name).read_bytes()) for name in capability.ORIGINALS},
    }
    write(folder, capability.RECEIPT, receipt)


def stage(folder):
    for name in capability.FIXTURE:
        write(folder, name, (capability.HERE / "native-capability" / name).read_bytes())
    component = json.dumps(capability.SDK).encode()
    write(folder, "ios-component.json", component)
    write(folder, "assets.json", {"cli_archive_sha256": capability.CLI_ARCHIVE, "ios_archive_sha256": capability.IOS_ARCHIVE,
          "members_sha256": {"nsh/" + capability.CLI_MEMBER: "1" * 64, "nsh/" + capability.IOS_MEMBER: "2" * 64,
                             "nsh/" + capability.COMPONENT_MEMBER: capability.digest(component)}})
    plist = {"name": capability.DEVICE, "deviceType": capability.DEVICE_TYPE, "runtime": capability.RUNTIME,
             "UDID": UUID, "isDeleted": False, "state": 1}
    write(folder, "before-device.plist", plistlib.dumps(plist))
    write(folder, "after-device.plist", plistlib.dumps(dict(plist, state=3, lastBootedAt=datetime(2026, 12, 4, 3))))
    write(folder, "before-windows.stdout", capability.EMPTY_GUI)
    write(folder, "after-windows.stdout", {"applications": [{"pid": WINDOW["pid"], "bundle": APP}], "windows": [WINDOW]})
    write(folder, "named-booted.json", [UUID])
    write(folder, "developer-dir.stdout", (XCODE + "\n").encode())
    write(folder, "guest-home.stdout", (HOME + "\n").encode())
    write(folder, "cli-version.stdout", b"nsh 0.7.0 (3f8ecd8)\n")
    write(folder, "native-invocation.json", {
        "cwd": "/private/tmp/probe/project", "runtime": "/private/tmp/probe/tools/runtime", "exit": 0,
        "status": "finished", "tmpdir": "/private/tmp/probe/native-tmp", "deadline_s": 320,
        "argv": ["/private/tmp/probe/tools/bin/nsh", "test", "Probe.test.ts", "--target", "ios",
                 "--device", UUID, "--junit", "/proof/native.junit.xml"],
    })
    write(folder, "native.junit.xml", JUNIT)
    stages = (("xcrun", "device-list"), ("xcrun", "device-boot"), ("xcrun", "device-bootstatus"),
              ("codesign", "host-sign"), ("xcrun", "host-install"), ("xcrun", "host-launch"))
    timeline = []
    for index, (tool, name) in enumerate(stages, start=1):
        row = {"tool": tool, "stage": name}
        timeline.extend((dict(row, status="started", host_ns=index * 2),
                         dict(row, status="finished", host_ns=index * 2 + 1, exit=0)))
    write(folder, TIMELINE, ("\n".join(json.dumps(row) for row in timeline) + "\n").encode())
    write(folder, CLEANUP, {"status": "group-signals-complete", "supervisor_exit": -15,
                            "signals": [{"target": "group", "signal": "SIGTERM", "status": "sent"},
                                        {"target": "group", "signal": "SIGKILL", "status": "sent"}]})
    with Image.new("RGB", (1320, 2868), "#193958") as screenshot:
        ImageDraw.Draw(screenshot).rectangle((360, 1254, 959, 1613), fill="#e42da4")
        screenshot.save(folder / "native.png")
    seal(folder)


class CapabilityTest(unittest.TestCase):
    def setUp(self):
        path = self.enterContext(TemporaryDirectory())
        self.folder = Path(path)
        stage(self.folder)

    def test_exact_scope_and_originals(self):
        info, files = primary_input(self.folder, UPLOAD)
        self.assertEqual((info["uuid"], info["home"], info["window"], info["app"]), (UUID, HOME, WINDOW, APP))
        self.assertEqual(set(files), {*capability.ORIGINALS, capability.RECEIPT})
        for update in ({"scope": "unexpected"}, {"attempt": "2"}, {"job": "different"}, {"artifact_id": "x"},
                       {"runner_environment": "self-hosted"}):
            with self.subTest(update=update), self.assertRaises(RuntimeError):
                primary_input(self.folder, UPLOAD | update)

    def test_live_capability_requires_the_disposable_github_runner(self):
        hosted = {
            "GITHUB_ACTIONS": "true", "GITHUB_REPOSITORY": "csdog/nsh-foundation",
            "GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_REF": capability.REF,
            "GITHUB_WORKFLOW_REF": capability.WORKFLOW_REF, "GITHUB_WORKFLOW_SHA": UPLOAD["workflow_sha"],
            "GITHUB_SHA": UPLOAD["workflow_sha"], "GITHUB_RUN_ID": UPLOAD["run_id"],
            "GITHUB_RUN_ATTEMPT": UPLOAD["attempt"], "GITHUB_JOB": UPLOAD["job"],
            "RUNNER_NAME": UPLOAD["runner_name"], "RUNNER_ENVIRONMENT": "github-hosted",
        }
        with patch("native_capability.sys.platform", "darwin"):
            with patch.dict(os.environ, hosted, clear=True):
                self.assertEqual(capability.hosted_context(UPLOAD["source"])["runner_environment"], "github-hosted")
            with patch.dict(os.environ, hosted | {"RUNNER_ENVIRONMENT": "self-hosted"}, clear=True):
                with self.assertRaisesRegex(RuntimeError, "exact guarded hosted diagnostic"):
                    capability.hosted_context(UPLOAD["source"])

    def test_original_hashes_and_approved_fixture(self):
        write(self.folder, "App.tsx", b"copied unauthorized fixture\n")
        with self.assertRaisesRegex(RuntimeError, "same-job receipt"):
            primary_input(self.folder, UPLOAD)
        seal(self.folder)
        with self.assertRaisesRegex(RuntimeError, "fixture file"):
            primary_input(self.folder, UPLOAD)

    def test_native_timeout_keeps_only_the_scoped_early_receipts(self):
        def timed_out(*_args, record_outcome, record_cleanup):
            record_outcome(None, "timed-out")
            record_cleanup({"status": "unverified"})
            return None, "timed-out"

        with TemporaryDirectory() as path:
            root = Path(path)
            folder, work = root / "output", root / "project"
            folder.mkdir()
            work.mkdir()
            cli = root / "tools/bin/nsh"
            budget = capability.RunBudget(Event(), acquisition=390)
            with patch("native_capability.run_cli", side_effect=timed_out) as run:
                with self.assertRaisesRegex(RuntimeError, "330-second process deadline"):
                    capability.native_test(folder, work, cli, UUID, Path(XCODE), budget)
            args, cwd, env, timeout = run.call_args.args
            self.assertEqual((args[0], cwd, timeout), (str(cli), work, 330))
            self.assertEqual(env["NSH_STOCK_OWNED_UUID"], UUID)
            self.assertEqual((env["TMPDIR"], env["NSH_STOCK_DEVELOPER_DIR"]), (str(root / "native-tmp"), XCODE))
            self.assertEqual(set(item.name for item in folder.iterdir()), {TIMELINE, CLEANUP, "native-invocation.json"})
            invocation = json.loads((folder / "native-invocation.json").read_text())
            self.assertEqual((invocation["status"], invocation["exit"]), ("timed-out", None))

    def test_native_budget_and_cleanup_fail_closed(self):
        budget = capability.RunBudget(Event(), acquisition=390)
        self.assertEqual(capability.native_timeout(budget), 330)
        budget.deadline = monotonic() + 350.5
        self.assertEqual(capability.native_timeout(budget), 315)
        budget.deadline = monotonic() + 339
        with self.assertRaisesRegex(RuntimeError, "Insufficient time"):
            capability.native_timeout(budget)
        write(self.folder, CLEANUP, {"status": "unverified", "supervisor_exit": -15, "signals": []})
        seal(self.folder)
        with self.assertRaisesRegex(RuntimeError, "process-group cleanup receipt"):
            primary_input(self.folder, UPLOAD)

    def test_different_native_case_or_uuid_does_not_pass(self):
        write(self.folder, "native.junit.xml", JUNIT.replace(b"stock native simulator capability", b"passed generic test"))
        seal(self.folder)
        with self.assertRaisesRegex(RuntimeError, "native JUnit did not pass"):
            primary_input(self.folder, UPLOAD)
        stage(self.folder)
        path = self.folder / "native-invocation.json"
        path.write_text(path.read_text().replace(UUID, "A" * 36))
        seal(self.folder)
        with self.assertRaisesRegex(RuntimeError, "fixed native stock probe"):
            primary_input(self.folder, UPLOAD)

    def test_boot_title_and_mac_process_must_remain_exclusive(self):
        for name, update in (
            ("guest-home.stdout", b"/Users/foreign/Library/Developer/CoreSimulator/Devices/a/data\n"),
            ("before-windows.stdout", {"applications": [{"pid": 17}], "windows": []}),
            ("named-booted.json", [UUID, "another"]),
            ("after-windows.stdout", {"applications": [{"pid": 123, "bundle": APP}], "windows": [WINDOW]}),
        ):
            with self.subTest(name=name):
                stage(self.folder)
                write(self.folder, name, update)
                seal(self.folder)
                with self.assertRaises(RuntimeError):
                    primary_input(self.folder, UPLOAD)

    def test_fresh_live_mac_window_must_match_capability_before_install(self):
        other = dict(WINDOW, pid=WINDOW["pid"] + 1)
        developer = self.folder / "Developer"
        app = developer / "Applications/Simulator.app"
        app.mkdir(parents=True)
        write(self.folder, "developer-dir.stdout", (str(developer) + "\n").encode())
        write(self.folder, "after-windows.stdout", {"applications": [{"pid": WINDOW["pid"], "bundle": str(app)}],
                                                    "windows": [WINDOW]})
        seal(self.folder)
        output = self.folder / "optional"
        output.mkdir()
        with (patch("warm_stock.stock_boot", return_value=Path(HOME)),
              patch("warm_stock.command", return_value=str(developer)),
              patch("warm_stock.stock_window", return_value=other),
              patch("warm_stock.install_guest") as install):
            with self.assertRaisesRegex(RuntimeError, "differs from the original native capability"):
                adopt_stock(output, "recorder", output, capability.RunBudget(Event()), self.folder, UPLOAD)
            install.assert_not_called()

    def test_official_member_extraction_checks_hash_before_copy(self):
        source = self.folder / "fixture.tar.gz"
        destination = self.folder / "tools/bin/nsh"
        payload = b"offline example member"
        member = tarfile.TarInfo("nsh/" + capability.CLI_MEMBER)
        member.size = len(payload)
        with tarfile.open(source, "w:gz") as archive:
            archive.addfile(member, BytesIO(payload))
        outputs = {member.name: (destination, 32, 0o700)}
        with self.assertRaisesRegex(RuntimeError, "Unexpected official NSH archive"):
            capability.copy_archive(source, capability.CLI_ARCHIVE, outputs)
        self.assertFalse(destination.exists())
        capability.copy_archive(source, capability.digest(source.read_bytes()), outputs)
        self.assertEqual(destination.read_bytes(), payload)

    def test_authentic_old_local_inputs_keep_their_original_scope(self):
        path = Path("/tmp/nsh-continuation/release/motion/p3-ios-short-sck-47252243959.zip")
        if not path.is_file():
            self.skipTest("Authenticated historical stock receipt is local to this scratch server")
        self.assertEqual(capability.digest(path.read_bytes()), "0a75df5444f439e1c9b01552cefeaa6866a0922377830e79efbff0a93fa2ad5c")
        with ZipFile(path) as evidence:
            for old, new in (
                ("canonical/workflow-device-selected.plist", "before-device.plist"),
                ("canonical/workflow-device-canonical.plist", "after-device.plist"),
                ("canonical/workflow-simulator-windows-before.json", "before-windows.stdout"),
                ("developer-dir.stdout", "developer-dir.stdout"),
                ("stock-window-before.stdout", "after-windows.stdout"),
                ("stock-home.stdout", "guest-home.stdout"),
            ):
                write(self.folder, new, evidence.read("run/calibration/" + old))
            seal(self.folder)
            # Only the same-device schema is exercised with genuine historical receipts.
            # This project's standalone fixture has not been run.
            info, _ = primary_input(self.folder, UPLOAD)
            self.assertEqual(info["window"], WINDOW)
            write(self.folder, "native.png", evidence.read("run/calibration/original/guest-anchor.png"))
            seal(self.folder)
            with self.assertRaisesRegex(RuntimeError, "color witness"):
                primary_input(self.folder, UPLOAD)


    def test_real_foundation_receipt_keeps_original_canonical_path(self):
        base = Path("/tmp/nsh-continuation/release/motion")
        official = base / "p3-ios-short-fixture-47252243959.zip"
        optional = base / "p3-ios-short-sck-47252243959.zip"
        if not official.is_file() or not optional.is_file():
            self.skipTest("Authenticated historical native archive is local to this scratch server")
        canonical = self.folder / "canonical"
        canonical.mkdir()
        with ZipFile(optional) as probe:
            session = json.loads(probe.read("run/calibration/warm-stock-session.json"))
        self.assertEqual(capability.digest(official.read_bytes()), session["upload"]["artifact_sha256"])
        with ZipFile(official) as proof:
            for name in PRIMARY_FILES:
                write(canonical, name, proof.read(name))
        ready, originals = primary_input(canonical, session["upload"])
        self.assertEqual(ready["uuid"], UUID)
        self.assertNotIn(capability.RECEIPT, originals)


if __name__ == "__main__":
    unittest.main()
