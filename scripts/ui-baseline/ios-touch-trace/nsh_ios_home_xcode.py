#!/usr/bin/env python3
"""Generate and optionally build the isolated NSH Home XCUITest sidecar."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import plistlib
import shlex
import subprocess
import sys
import uuid
from xml.etree import ElementTree as XML

PROJECT = "NSHHomePilot"
APP = "NSHHomePilotPlaceholder"
TESTS = "NSHHomeInterruptionUITests"
APP_ID = "org.nshfoundation.diagnostics.home-placeholder"
TEST_ID = "org.nshfoundation.diagnostics.home-sidecar"
TEST_CASE = f"{TESTS}/NSHHomeInterruptionTests/testHomeInterruption"
FOREIGN_ID = "com.longbridge.nsh.host"

PLACEHOLDER = """#import <UIKit/UIKit.h>

@interface PilotPlaceholder : UIResponder <UIApplicationDelegate>
@property (strong, nonatomic) UIWindow *window;
@end

@implementation PilotPlaceholder
- (BOOL)application:(UIApplication *)application didFinishLaunchingWithOptions:(NSDictionary *)options {
    self.window = [[UIWindow alloc] initWithFrame:UIScreen.mainScreen.bounds];
    self.window.rootViewController = [UIViewController new];
    self.window.rootViewController.view.backgroundColor = UIColor.systemBackgroundColor;
    [self.window makeKeyAndVisible];
    return YES;
}
@end

int main(int argc, char *argv[]) {
    @autoreleasepool {
        return UIApplicationMain(argc, argv, nil, NSStringFromClass(PilotPlaceholder.class));
    }
}
"""


def quoted(value):
    return json.dumps(value, ensure_ascii=True)


def pbx(value):
    if isinstance(value, dict):
        return "{ " + " ".join(f"{quoted(key)} = {pbx(item)};" for key, item in value.items()) + " }"
    if isinstance(value, list):
        return "( " + "".join(f"{pbx(item)}, " for item in value) + ")"
    if isinstance(value, int):
        return str(value)
    return quoted(value)


def build_project(root, swift):
    objects = {}

    def ref(number):
        return f"{number:024X}"

    def put(number, kind, **fields):
        key = ref(number)
        objects[key] = {"isa": kind, **fields}
        return key

    swift_file = put(1, "PBXFileReference", lastKnownFileType="sourcecode.swift",
                     path=swift.name, sourceTree="<group>")
    main_file = put(2, "PBXFileReference", lastKnownFileType="sourcecode.c.objc",
                    path="Placeholder.m", sourceTree="<group>")
    app = put(3, "PBXFileReference", explicitFileType="wrapper.application", includeInIndex=0,
              path=f"{APP}.app", sourceTree="BUILT_PRODUCTS_DIR")
    test = put(4, "PBXFileReference", explicitFileType="wrapper.cfbundle", includeInIndex=0,
               path=f"{TESTS}.xctest", sourceTree="BUILT_PRODUCTS_DIR")
    products = put(5, "PBXGroup", children=[app, test], name="Products", sourceTree="<group>")
    group = put(6, "PBXGroup", children=[swift_file, main_file, products], sourceTree="<group>")
    swift_build = put(7, "PBXBuildFile", fileRef=swift_file)
    main_build = put(8, "PBXBuildFile", fileRef=main_file)
    app_sources = put(9, "PBXSourcesBuildPhase", buildActionMask=2147483647, files=[main_build],
                      runOnlyForDeploymentPostprocessing=0)
    test_sources = put(10, "PBXSourcesBuildPhase", buildActionMask=2147483647, files=[swift_build],
                       runOnlyForDeploymentPostprocessing=0)
    proxy = put(11, "PBXContainerItemProxy", containerPortal=ref(20), proxyType=1,
                remoteGlobalIDString=ref(18), remoteInfo=APP)
    dependency = put(12, "PBXTargetDependency", target=ref(18), targetProxy=proxy)

    common = {"SDKROOT": "iphonesimulator", "SUPPORTED_PLATFORMS": "iphonesimulator",
              "IPHONEOS_DEPLOYMENT_TARGET": "17.0", "TARGETED_DEVICE_FAMILY": "1,2",
              "CLANG_ENABLE_MODULES": "YES", "CLANG_ENABLE_OBJC_ARC": "YES", "SWIFT_VERSION": "5.0",
              "CODE_SIGN_STYLE": "Automatic", "CODE_SIGN_IDENTITY": "-"}
    app_settings = {"PRODUCT_NAME": APP, "PRODUCT_BUNDLE_IDENTIFIER": APP_ID,
                    "GENERATE_INFOPLIST_FILE": "YES", "INFOPLIST_KEY_UILaunchScreen_Generation": "YES",
                    "OTHER_LDFLAGS": ["$(inherited)", "-framework", "UIKit"]}
    test_settings = {"PRODUCT_NAME": TESTS, "PRODUCT_BUNDLE_IDENTIFIER": TEST_ID,
                     "GENERATE_INFOPLIST_FILE": "YES", "TEST_TARGET_NAME": APP,
                     "LD_RUNPATH_SEARCH_PATHS": ["$(inherited)", "@executable_path/Frameworks", "@loader_path/Frameworks"]}
    for item, parent, settings in ((13, 21, common), (14, 22, app_settings), (15, 23, test_settings)):
        configuration = put(item, "XCBuildConfiguration", name="Debug", buildSettings=settings)
        put(parent, "XCConfigurationList", buildConfigurations=[configuration],
            defaultConfigurationIsVisible=0, defaultConfigurationName="Debug")

    placeholder = put(18, "PBXNativeTarget", buildConfigurationList=ref(22),
                      buildPhases=[app_sources], buildRules=[], dependencies=[], name=APP,
                      productName=APP, productReference=app, productType="com.apple.product-type.application")
    ui_tests = put(19, "PBXNativeTarget", buildConfigurationList=ref(23),
                   buildPhases=[test_sources], buildRules=[], dependencies=[dependency], name=TESTS,
                   productName=TESTS, productReference=test, productType="com.apple.product-type.bundle.ui-testing")
    project = put(20, "PBXProject", buildConfigurationList=ref(21),
                  attributes={"TargetAttributes": {ui_tests: {"TestTargetID": placeholder}}},
                  compatibilityVersion="Xcode 14.0", developmentRegion="en", hasScannedForEncodings=0,
                  knownRegions=["en", "Base"], mainGroup=group, productRefGroup=products,
                  projectDirPath="", projectRoot="", targets=[placeholder, ui_tests])
    xcodeproj = root / f"{PROJECT}.xcodeproj"
    schemes = xcodeproj / "xcshareddata" / "xcschemes"
    schemes.mkdir(parents=True)
    text = ["// !$*UTF8*$!", "{", "  archiveVersion = 1;", "  classes = {};", "  objectVersion = 56;", "  objects = {"]
    text.extend(f"    {key} = {pbx(value)};" for key, value in objects.items())
    text.extend(["  };", f"  rootObject = {project};", "}", ""])
    (xcodeproj / "project.pbxproj").write_text("\n".join(text))
    (root / "Placeholder.m").write_text(PLACEHOLDER)
    (root / swift.name).write_bytes(swift.read_bytes())

    def buildable(parent, identifier, name, suffix):
        XML.SubElement(parent, "BuildableReference", BuildableIdentifier="primary",
                       BlueprintIdentifier=identifier, BuildableName=f"{name}.{suffix}",
                       BlueprintName=name, ReferencedContainer=f"container:{xcodeproj.name}")

    scheme = XML.Element("Scheme", version="1.7")
    build = XML.SubElement(scheme, "BuildAction", parallelizeBuildables="NO", buildImplicitDependencies="YES")
    entries = XML.SubElement(build, "BuildActionEntries")
    for identifier, name, suffix in ((placeholder, APP, "app"), (ui_tests, TESTS, "xctest")):
        entry = XML.SubElement(entries, "BuildActionEntry", buildForTesting="YES", buildForRunning="NO",
                              buildForProfiling="NO", buildForArchiving="NO", buildForAnalyzing="NO")
        buildable(entry, identifier, name, suffix)
    test_action = XML.SubElement(scheme, "TestAction", buildConfiguration="Debug",
                                selectedDebuggerIdentifier="Xcode.DebuggerFoundation.Debugger.LLDB",
                                selectedLauncherIdentifier="Xcode.DebuggerFoundation.Launcher.LLDB",
                                shouldUseLaunchSchemeArgsEnv="NO")
    testables = XML.SubElement(test_action, "Testables")
    buildable(XML.SubElement(testables, "TestableReference", skipped="NO", parallelizable="NO"),
              ui_tests, TESTS, "xctest")
    XML.indent(scheme)
    XML.ElementTree(scheme).write(schemes / f"{PROJECT}.xcscheme", encoding="utf-8", xml_declaration=True)
    return xcodeproj


def target_row(document):
    if "TestConfigurations" in document:
        rows = [row for configuration in document["TestConfigurations"] if configuration.get("IsEnabled", True)
                for row in configuration["TestTargets"]]
    else:
        rows = [row for name, row in document.items() if not name.startswith("__")]
    if len(rows) != 1 or not isinstance(rows[0], dict):
        raise ValueError("Expected one UI test runner in the generated xctestrun")
    return rows[0]


def audit_xctestrun(path):
    with path.open("rb") as file:
        row = target_row(plistlib.load(file))
    if row.get("BlueprintName", TESTS) != TESTS or row.get("IsUITestBundle", True) is not True:
        raise ValueError("Unexpected XCTest target in the xctestrun")
    if row.get("ParallelizationEnabled", False) or row.get("UseDestinationArtifacts", False):
        raise ValueError("Parallel or preinstalled destination artifacts are invalid for this pilot")
    root = path.parent.resolve()
    runner = None

    def product(value):
        path = Path(value.replace("__TESTROOT__", str(root))
                         .replace("__TESTHOST__", str(runner) if runner is not None else "__TESTHOST__")).resolve()
        if not path.is_relative_to(root) or not path.exists():
            raise ValueError(f"Unexpected or missing built artifact: {value}")
        return path

    runner = product(row["TestHostPath"])
    app = product(row["UITargetAppPath"])
    bundle = product(row["TestBundlePath"])
    expected_names = (f"{TESTS}-Runner.app", f"{APP}.app", f"{TESTS}.xctest")
    if (runner.name, app.name, bundle.name) != expected_names or not bundle.is_relative_to(runner):
        raise ValueError("UI runner, placeholder or embedded test bundle identity changed")
    if row.get("UITargetAppBundleIdentifier", APP_ID) != APP_ID:
        raise ValueError("Unexpected UI target bundle identifier")
    for dependency in row.get("DependentProductPaths", []):
        if dependency.endswith(".app") and product(dependency) not in (runner, app):
            raise ValueError("Unexpected installable app in the Xcode test dependencies")
    infos = []
    for artifact in (runner, app, bundle):
        with (artifact / "Info.plist").open("rb") as file:
            infos.append(plistlib.load(file))
    runner_id, app_id, test_id = [item["CFBundleIdentifier"] for item in infos]
    if runner_id != f"{TEST_ID}.xctrunner" or app_id != APP_ID or test_id != TEST_ID or FOREIGN_ID in (runner_id, app_id, test_id):
        raise ValueError("The built products do not keep all test identifiers separate from NSH")
    ats = infos[0].get("NSAppTransportSecurity", {})
    localhost = ats.get("NSExceptionDomains", {}).get("127.0.0.1", {})
    return {"runner_id": runner_id, "placeholder_id": app_id, "test_bundle_id": test_id,
            "runner_info_plist": str(runner / "Info.plist"),
            "runner_has_explicit_ipv4_ats_exception": localhost.get("NSExceptionAllowsInsecureHTTPLoads") is True,
            "runner_allows_local_networking": ats.get("NSAllowsLocalNetworking") is True}


def destination(udid):
    if str(uuid.UUID(udid)).casefold() != udid.casefold():
        raise ValueError("Specify the simulator's full UDID")
    return f"platform=iOS Simulator,id={udid}"


def booted_ios(udid, *, timeout=None):
    report = json.loads(subprocess.check_output(
        ["xcrun", "simctl", "list", "devices", "booted", "--json"], timeout=timeout,
    ))
    return any(device["udid"].casefold() == udid.casefold() and device["state"] == "Booted"
               and device.get("isAvailable", False)
               for runtime, devices in report["devices"].items()
               if runtime.startswith("com.apple.CoreSimulator.SimRuntime.iOS-") for device in devices)


def test_command(path, udid, result, *, case=TEST_CASE):
    return ["xcrun", "xcodebuild", "test-without-building", "-xctestrun", str(path),
            "-destination", destination(udid), "-parallel-testing-enabled", "NO",
            "-maximum-concurrent-test-simulator-destinations", "1",
            "-only-testing:" + case, "-resultBundlePath", str(result)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="The existing NSHHomeInterruptionTests.swift")
    parser.add_argument("--output", type=Path, required=True, help="New isolated project and build directory")
    parser.add_argument("--udid", help="Exact booted simulator UDID when building")
    parser.add_argument("--build-for-testing", action="store_true")
    args = parser.parse_args()
    swift = args.source.resolve(strict=True)
    if swift.name != "NSHHomeInterruptionTests.swift":
        parser.error("--source must name NSHHomeInterruptionTests.swift")
    if args.build_for_testing and not args.udid:
        parser.error("--build-for-testing requires an explicit --udid")
    root = args.output.resolve()
    if root.exists():
        parser.error("--output must be a new independent project directory")
    project = build_project(root, swift)
    report = {"xcodeproj": str(project), "source_sha256": sha256(swift.read_bytes()).hexdigest()}
    if args.build_for_testing:
        selected = destination(args.udid)
        if not booted_ios(args.udid):
            raise ValueError("The exact iOS simulator is not booted and available")
        derived = root / "DerivedData"
        command = ["xcrun", "xcodebuild", "build-for-testing", "-project", str(project),
                   "-scheme", PROJECT, "-destination", selected, "-parallel-testing-enabled", "NO",
                   "-maximum-concurrent-test-simulator-destinations", "1", "-derivedDataPath", str(derived)]
        subprocess.run(command, stdout=sys.stderr, check=True)
        candidates = list((derived / "Build" / "Products").glob("*.xctestrun"))
        if len(candidates) != 1:
            raise ValueError("Expected one fresh generated xctestrun")
        path, = candidates
        report.update(audit_xctestrun(path), xctestrun=str(path))
        report["test_command"] = shlex.join(test_command(path, args.udid, root / "HomePilot.xcresult"))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"NSH Home sidecar: {error}")
