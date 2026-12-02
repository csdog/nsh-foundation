"""Exercise the macOS prerequisites locally with a simulated Xcode toolchain."""
import json
import os
from pathlib import Path
import plistlib
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree as XML

SCRIPT = Path(__file__).with_name("nsh_ios_home_xcode.py")
VALUES = runpy.run_path(str(SCRIPT))
UDID = "C3049F9E-A545-446F-B749-7DAE34F61FDB"
SWIFT = Path(__file__).with_name("NSHHomeInterruptionTests.swift")

STUB = r"""#!/usr/bin/env python3
import json, os, pathlib, plistlib, sys
from pathlib import Path
a = sys.argv[1:]
with open(os.environ["MOCK_LOG"], "a") as log:
    log.write(json.dumps(a) + "\n")
if a[:2] == ["simctl", "list"]:
    assert a == ["simctl", "list", "devices", "booted", "--json"]
    devices = [] if os.environ.get("MOCK_NOT_BOOTED") else [
        {"udid":os.environ["MOCK_UDID"],"state":"Booted","isAvailable":True}]
    print(json.dumps({"devices":{"com.apple.CoreSimulator.SimRuntime.iOS-18-6":devices}}))
    sys.exit()
assert a[:2] == ["xcodebuild", "build-for-testing"], a
assert a[a.index("-destination")+1] == f"platform=iOS Simulator,id={os.environ['MOCK_UDID']}"
assert a[a.index("-parallel-testing-enabled")+1] == "NO"
assert a[a.index("-maximum-concurrent-test-simulator-destinations")+1] == "1"
project = Path(a[a.index("-project")+1], "project.pbxproj")
assert ("com.longbridge.nsh.host" not in project.read_text()
        and "org.nshfoundation.diagnostics.home-placeholder" in project.read_text())
products = Path(a[a.index("-derivedDataPath")+1], "Build", "Products")
config = products / "Debug-iphonesimulator"
runner = config / "NSHHomeInterruptionUITests-Runner.app"
app = config / "NSHHomePilotPlaceholder.app"
bundle = runner / "PlugIns" / "NSHHomeInterruptionUITests.xctest"
for artifact, bundle_id in (
    (runner, "org.nshfoundation.diagnostics.home-sidecar.xctrunner"),
    (app, "com.longbridge.nsh.host" if os.environ.get("MOCK_BAD_ID") else "org.nshfoundation.diagnostics.home-placeholder"),
    (bundle, "org.nshfoundation.diagnostics.home-sidecar"),
):
    artifact.mkdir(parents=True, exist_ok=True)
    with (artifact / "Info.plist").open("wb") as file:
        plistlib.dump({"CFBundleIdentifier":bundle_id}, file)
row = {
    "BlueprintName":"NSHHomeInterruptionUITests",
    "TestHostPath":"__TESTROOT__/Debug-iphonesimulator/NSHHomeInterruptionUITests-Runner.app",
    "UITargetAppPath":"__TESTROOT__/Debug-iphonesimulator/NSHHomePilotPlaceholder.app",
    "TestBundlePath":"__TESTHOST__/PlugIns/NSHHomeInterruptionUITests.xctest",
    "DependentProductPaths":["__TESTROOT__/Debug-iphonesimulator/NSHHomePilotPlaceholder.app"],
}
with (products / "NSHHomePilot.xctestrun").open("wb") as file:
    plistlib.dump({"__xctestrun_metadata__":{"FormatVersion":2},
                   "TestConfigurations":[{"IsEnabled":True,"TestTargets":[row]}]}, file)
"""


class PilotProjectTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(prefix="nsh-home-xcode-mock-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "NSHHomeInterruptionTests.swift"
        self.source.write_bytes(SWIFT.read_bytes())
        self.project = self.root / "isolated"
        mock = self.root / "xcrun"
        mock.write_text(STUB)
        mock.chmod(0o700)
        self.log = self.root / "calls"
        self.env = dict(os.environ, PATH=f"{self.root}:{os.environ['PATH']}",
                        MOCK_LOG=str(self.log), MOCK_UDID=UDID)

    def invoke(self, *cli, **env):
        return subprocess.run([sys.executable, "-B", SCRIPT, "--source", self.source,
                               "--output", self.project, *cli], env=dict(self.env, **env),
                              capture_output=True, text=True)

    def test_generate_only(self):
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        project = Path(json.loads(result.stdout)["xcodeproj"])
        scheme = XML.parse(project / "xcshareddata/xcschemes/NSHHomePilot.xcscheme")
        tests = scheme.findall(".//TestableReference")
        self.assertEqual(len(tests), 1)
        self.assertEqual(tests[0].get("parallelizable"), "NO")
        self.assertEqual(tests[0][0].get("BlueprintName"), "NSHHomeInterruptionUITests")
        self.assertEqual((self.project / self.source.name).read_bytes(), self.source.read_bytes())
        self.assertFalse(self.log.exists())

    def test_preflight_audits_products_and_only_prints_test_command(self):
        result = self.invoke("--build-for-testing", "--udid", UDID)
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["placeholder_id"], "org.nshfoundation.diagnostics.home-placeholder")
        self.assertIn("-parallel-testing-enabled NO", report["test_command"])
        self.assertIn(UDID, report["test_command"])
        self.assertIn("-only-testing:" + VALUES["TEST_CASE"], report["test_command"])
        self.assertFalse(report["runner_has_explicit_ipv4_ats_exception"])
        self.assertEqual(len(self.log.read_text().splitlines()), 2)

    def test_reject_replacement_app(self):
        result = self.invoke("--build-for-testing", "--udid", UDID, MOCK_BAD_ID="yes")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("keep all test identifiers separate", result.stderr)

    def test_reject_missing_destination(self):
        result = self.invoke("--build-for-testing")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.log.exists())
        result = self.invoke("--build-for-testing", "--udid", UDID, MOCK_NOT_BOOTED="yes")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not booted and available", result.stderr)
        self.assertEqual(len(self.log.read_text().splitlines()), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
