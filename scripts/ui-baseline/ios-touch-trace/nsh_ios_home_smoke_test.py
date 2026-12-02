"""Local host-side tests. The Apple process is replaced by a fake xcrun."""
import json
import os
from pathlib import Path
import plistlib
import tempfile
import unittest
from unittest.mock import patch

from nsh_ios_home_smoke import smoke
from nsh_ios_home_xcode import APP, APP_ID, TESTS, TEST_ID


UDID = "C3049F9E-A545-446F-B749-7DAE34F61FDB"
XCRUN = r"""#!/usr/bin/env python3
import http.client, json, os, sys
with open(os.environ["MOCK_LOG"], "a") as output:
    output.write(json.dumps(sys.argv[1:]) + "\n")
args = sys.argv[1:]
udid = os.environ["MOCK_UDID"]
mode = os.environ["MOCK_MODE"]
if args[:2] == ["simctl", "list"]:
    print(json.dumps({"devices": {"com.apple.CoreSimulator.SimRuntime.iOS-18-5": [
        {"udid": udid, "state": "Booted", "isAvailable": True},
    ]}}))
    sys.exit()
if args[:2] == ["simctl", "listapps"]:
    assert args[2] == udid
    print('{"com.longbridge.nsh.host" = {};}' if mode == "installed" else "{}")
    sys.exit()
assert args[:2] == ["xcodebuild", "test-without-building"]
assert args[args.index("-destination") + 1] == f"platform=iOS Simulator,id={udid}"
assert args[args.index("-parallel-testing-enabled") + 1] == "NO"
assert "-only-testing:NSHHomeInterruptionUITests/NSHHomeInterruptionTests/testLoopbackReachability" in args
assert "build-for-testing" not in args
assert os.environ["TEST_RUNNER_NSH_HOME_PILOT_REACHABILITY"] == "1"
if mode == "ats":
    print("NSH_HOME_LOOPBACK_ERROR NSURLErrorDomain -1022: App Transport Security blocked a cleartext HTTP resource.")
    sys.exit(65)
if mode == "permission":
    print("NSH_HOME_LOOPBACK_ERROR NSURLErrorDomain -1009 [network path: unsatisfied (Local network prohibited)].")
    sys.exit(65)
if mode == "skip":
    sys.exit(0)
port = int(os.environ["TEST_RUNNER_NSH_HOME_PILOT_PORT"])
token = os.environ["TEST_RUNNER_NSH_HOME_PILOT_RUN_ID"]
conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
conn.request("GET", f"/v1/pilot/{token if mode == 'ok' else 'wrong-token'}/reachability")
reply = conn.getresponse()
if mode == "ok":
    assert reply.status == 200 and reply.read() == b"NSH_HOME_LOOPBACK_OK"
else:
    assert reply.status == 404 and reply.read() == b""
conn.close()
"""


class LoopbackSmokeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.xcrun_log = self.root / "commands.jsonl"
        xcrun = self.root / "xcrun"
        xcrun.write_text(XCRUN)
        xcrun.chmod(0o700)
        self.xctestrun = self.root / "Smoke.xctestrun"
        runner = self.root / f"{TESTS}-Runner.app"
        app = self.root / f"{APP}.app"
        bundle = runner / "PlugIns" / f"{TESTS}.xctest"
        for product, identifier in ((runner, TEST_ID + ".xctrunner"), (app, APP_ID), (bundle, TEST_ID)):
            product.mkdir(parents=True)
            (product / "Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": identifier}))
        self.xctestrun.write_bytes(plistlib.dumps({TESTS: {
            "TestHostPath": "__TESTROOT__/" + runner.name,
            "TestBundlePath": "__TESTHOST__/PlugIns/" + bundle.name,
            "UITargetAppPath": "__TESTROOT__/" + app.name,
        }}))

    def run_smoke(self, mode):
        env = dict(PATH=f"{self.root}:{os.environ['PATH']}", MOCK_UDID=UDID,
                   MOCK_LOG=str(self.xcrun_log), MOCK_MODE=mode)
        with patch.dict(os.environ, env):
            return smoke(self.xctestrun, UDID, self.root / mode)

    def test_positive_delivers_same_run_challenge(self):
        report = self.run_smoke("ok")
        self.assertEqual(report["status"], "reachable")
        self.assertEqual(report["authenticated_requests"], 1)
        self.assertFalse(report["runner_has_explicit_ipv4_ats_exception"])
        self.assertEqual(len(self.xcrun_log.read_text().splitlines()), 3)

    def test_missing_or_foreign_challenge_cannot_pass(self):
        for mode in ("skip", "wrong"):
            with self.subTest(mode=mode):
                report = self.run_smoke(mode)
                self.assertEqual(report["status"], "unverified")
                self.assertEqual(report["test_exit"], 0)
                self.assertEqual(report["authenticated_requests"], 0)
                self.assertEqual(report["unexpected_gets"], int(mode == "wrong"))

    def test_preserves_exact_network_errors(self):
        for mode, message in (("ats", "NSURLErrorDomain -1022"), ("permission", "Local network prohibited")):
            with self.subTest(mode=mode):
                report = self.run_smoke(mode)
                self.assertEqual(report["status"], "unverified")
                self.assertEqual(report["test_exit"], 65)
                self.assertIn(message, report["diagnostics"][0])

    def test_refuses_simulator_with_nsh_installed(self):
        with self.assertRaisesRegex(ValueError, "before the NSH development host is installed"):
            self.run_smoke("installed")
        commands = [json.loads(line) for line in self.xcrun_log.read_text().splitlines()]
        self.assertEqual(len(commands), 2)
        self.assertTrue(all(args[0] == "simctl" for args in commands))


if __name__ == "__main__":
    unittest.main(verbosity=2)
