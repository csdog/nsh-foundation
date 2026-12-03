"""Install one official prebuilt NSH dev host in the owned GitHub simulator."""
import hashlib
import json
import os
from pathlib import Path
import platform
import plistlib
import re
import shutil
import signal
import subprocess
import tarfile
import tempfile
import time
from uuid import UUID

REPOSITORY = "csdog/nsh-foundation"
REF = "refs/heads/baseline-ios-host-install-control"
RUNTIME = "com.apple.CoreSimulator.SimRuntime.iOS-26-2"
DEVICE = "iPhone 16 Pro Max"
IDENTIFIER = "com.nshfoundation.diagnostics.ios-install-control"
EXECUTABLE = "nsh-ios-host"
ASSET = "nsh-ios-macos-arm64.tar.gz"
RELEASE = f"https://github.com/longbridge/nsh/releases/download/v0.7.0/{ASSET}"
ARCHIVE_SHA = "4d3a45bd7c4a85f464cd05de775ae3d5d01dcc3a8abdf167f93ba94fd230cb97"
HOST_PATH = f"nsh/runtime/ios/iphonesimulator/{EXECUTABLE}"
HOST_BYTES = 54_463_328
HOST_SHA = "5faf8bc3307064da1018b1dd585083cf28215ddf570c797465f35be3621fe7ce"
XCRUN = "/usr/bin/xcrun"
DEVELOPER_DIR = "/Applications/Xcode_26.2.app/Contents/Developer"
XCODE_VERSION = "26.2"
XCODE_BUILD = "17C52"
INSTALL_LIMIT = 180


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def hosted_revision(env):
    revision = env.get("GITHUB_SHA", "")
    need(env.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
         and env.get("GITHUB_REPOSITORY") == REPOSITORY and env.get("GITHUB_REF") == REF
         and env.get("GITHUB_WORKFLOW_REF") == f"{REPOSITORY}/.github/workflows/ui-baseline.yml@{REF}"
         and env.get("RUNNER_ENVIRONMENT") == "github-hosted"
         and re.fullmatch("[0-9a-f]{40}", revision) is not None,
         "The install control requires the exact manually dispatched hosted workflow")
    return revision


def device_udid(devices):
    matches = [item for item in devices.get(RUNTIME, ())
               if item.get("name") == DEVICE and item.get("isAvailable") is True]
    need(len(matches) == 1 and matches[0].get("state") == "Shutdown",
         "Expected one available, stopped iPhone 16 Pro Max on exactly iOS 26.2")
    udid = matches[0]["udid"]
    need(str(UUID(udid)).upper() == udid, "Expected a canonical simulator UDID")
    return udid


def extract_host(archive, executable):
    need(digest(archive) == ARCHIVE_SHA, "The downloaded NSH runtime archive SHA-256 differs")
    with tarfile.open(archive) as runtime:
        members = [member for member in runtime.getmembers() if member.name == HOST_PATH]
        need(len(members) == 1 and members[0].isfile() and members[0].size == HOST_BYTES
             and members[0].mode & 0o111, "The archive does not contain the exact simulator dev host")
        with runtime.extractfile(members[0]) as source, executable.open("xb") as output:
            shutil.copyfileobj(source, output)
    need(digest(executable) == HOST_SHA, "The extracted simulator executable SHA-256 differs")
    executable.chmod(0o755)


def host_plist():
    # Installation essentials of NSH v0.7.0 run.rs info_plist(Target::Ios).
    return {
        "CFBundleExecutable": EXECUTABLE, "CFBundleIdentifier": IDENTIFIER,
        "CFBundleName": "NshDev", "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": "0.1.0", "CFBundleVersion": "1",
        "CFBundleSupportedPlatforms": ["iPhoneSimulator"], "MinimumOSVersion": "15.0",
        "UIDeviceFamily": [1, 2], "UILaunchScreen": {},
        "UIApplicationSupportsMultipleScenes": False, "CADisableMinimumFrameDurationOnPhone": True,
        "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True},
        "NSMicrophoneUsageDescription": "The app's web pages use the microphone.",
        "NSCameraUsageDescription": "The app's web pages use the camera.",
    }


def invoke(arguments, timeout, stdout, stderr):
    child = subprocess.Popen(arguments, stdout=stdout, stderr=stderr, start_new_session=True)
    try:
        return child.wait(timeout=timeout), False
    except subprocess.TimeoutExpired:
        return 124, True
    finally:
        if child.poll() is None:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.wait(timeout=5)


def recorded(output, report, name, arguments, timeout, *, required=True):
    stdout_path, stderr_path = (output / f"{name}.{suffix}" for suffix in ("stdout", "stderr"))
    start = time.monotonic()
    print(f"iOS install control: {name} started (limit {timeout}s)", flush=True)
    with stdout_path.open("xb") as stdout, stderr_path.open("xb") as stderr:
        code, expired = invoke(arguments, timeout, stdout, stderr)
    report["commands"][name] = {
        "exit": code, "timed_out": expired, "limit_s": timeout, "started_monotonic_s": start,
        "elapsed_s": time.monotonic() - start,
        **{suffix: {"path": path.name, "bytes": path.stat().st_size, "sha256": digest(path)}
           for suffix, path in (("stdout", stdout_path), ("stderr", stderr_path))},
    }
    outcome = "timed out" if expired else f"exited {code}"
    print(f"iOS install control: {name} {outcome} ({report['commands'][name]['elapsed_s']:.2f}s)", flush=True)
    need(not required or code == 0, f"{name} {outcome}")
    return code


def app_present(path):
    raw = path.read_bytes().strip()
    need(raw.startswith(b"{") and raw.endswith(b"}"), "No complete simulator app inventory")
    return re.search(rb'(?m)^\s*"?' + re.escape(IDENTIFIER.encode()) + rb'"?\s*=\s*\{', raw) is not None


def inspect_install(output, report, bundle, udid, command):
    if command("installed-container", [XCRUN, "simctl", "get_app_container", udid, IDENTIFIER, "app"], 15,
               required=False) != 0:
        return False
    installed = Path((output / "installed-container.stdout").read_text().strip())
    simulator_bundles = (Path.home() / "Library/Developer/CoreSimulator/Devices" / udid
                         / "data/Containers/Bundle/Application").resolve()
    need(installed.is_absolute() and installed.name == bundle.name
         and installed.resolve().parent.parent == simulator_bundles,
         "Installed control bundle is outside the selected simulator")
    plist = plistlib.loads((installed / "Info.plist").read_bytes())
    installed_host = installed / EXECUTABLE
    report["installed_host"] = {"bundle_id": plist.get("CFBundleIdentifier"), "sha256": digest(installed_host),
                                "bytes": installed_host.stat().st_size}
    return (plist == host_plist()
            and report["installed_host"]["sha256"] == report["bundle"]["signed_executable_sha256"])


def control(output, work, report):
    def command(name, args, timeout, *, required=True):
        return recorded(output, report, name, args, timeout, required=required)

    archive = work / ASSET
    command("download-runtime", ["/usr/bin/curl", "--proto", "=https", "--fail", "--location", "--silent",
                                 "--show-error", "--max-time", "80", RELEASE, "-o", str(archive)], 85)
    bundle = work / "NshDev.app"
    bundle.mkdir()
    binary = bundle / EXECUTABLE
    extract_host(archive, binary)
    (bundle / "Info.plist").write_bytes(plistlib.dumps(host_plist()))
    command("codesign", ["/usr/bin/codesign", "--force", "--sign", "-", "--timestamp=none", str(bundle)], 30)
    command("signature-verify", ["/usr/bin/codesign", "--verify", "--strict", "--verbose=2", str(bundle)], 20)
    command("signature-identity", ["/usr/bin/codesign", "-d", "--verbose=4", str(bundle)], 20)
    signature = (output / "signature-identity.stderr").read_text().splitlines()
    need(f"Identifier={IDENTIFIER}" in signature and "Signature=adhoc" in signature,
         "The control app does not carry the exact ad-hoc signing identity")
    report["bundle"] = {
        "bundle_id": IDENTIFIER, "archive_sha256": ARCHIVE_SHA, "archive_bytes": archive.stat().st_size,
        "source_executable_sha256": HOST_SHA, "source_executable_bytes": HOST_BYTES,
        "signed_executable_sha256": digest(binary), "signed_executable_bytes": binary.stat().st_size,
        "info_plist_sha256": digest(bundle / "Info.plist"),
        "bytes": sum(file.stat().st_size for file in bundle.rglob("*") if file.is_file()),
    }
    need(os.environ.get("DEVELOPER_DIR") == DEVELOPER_DIR, "The install control requires pinned DEVELOPER_DIR")
    command("toolchain", ["/usr/bin/xcodebuild", "-version"], 20)
    version = (output / "toolchain.stdout").read_text().splitlines()
    need(version == [f"Xcode {XCODE_VERSION}", f"Build version {XCODE_BUILD}"],
         f"The install control requires Xcode {XCODE_VERSION} build {XCODE_BUILD}")
    command("simulator-sdk", [XCRUN, "--sdk", "iphonesimulator", "--show-sdk-version"], 20)
    sdk = (output / "simulator-sdk.stdout").read_text().strip()
    need(sdk == XCODE_VERSION, f"The install control requires the iPhoneSimulator {XCODE_VERSION} SDK")
    command("simctl-location", [XCRUN, "--find", "simctl"], 20)
    simctl = (output / "simctl-location.stdout").read_text().strip()
    need(simctl == f"{DEVELOPER_DIR}/usr/bin/simctl", "simctl resolved outside the pinned Xcode toolchain")
    report["toolchain"] = {"developer_dir": DEVELOPER_DIR, "xcode_version": XCODE_VERSION, "build": XCODE_BUILD,
                           "simulator_sdk": sdk, "simctl": simctl}
    command("devices-before", [XCRUN, "simctl", "list", "-j", "devices", "available"], 25)
    udid = device_udid(json.loads((output / "devices-before.stdout").read_bytes())["devices"])
    report.update(udid=udid, runtime=RUNTIME, device=DEVICE)
    owned_app = False
    try:
        command("boot", [XCRUN, "simctl", "boot", udid], 45)
        command("bootstatus", [XCRUN, "simctl", "bootstatus", udid, "-b"], 180)
        command("apps-before", [XCRUN, "simctl", "listapps", udid], 15)
        need(not app_present(output / "apps-before.stdout"), "The diagnostic bundle ID is already installed")

        code = command("install", [XCRUN, "simctl", "install", udid, str(bundle)], INSTALL_LIMIT, required=False)
        # One request only. Container visibility after a timeout is recorded as diagnostic evidence.
        available = False
        try:
            available = inspect_install(output, report, bundle, udid, command)
        except (OSError, ValueError, plistlib.InvalidFileException) as error:
            report["container_inspection_error"] = str(error)
        if command("apps-after", [XCRUN, "simctl", "listapps", udid], 15, required=False) == 0:
            try:
                owned_app = app_present(output / "apps-after.stdout")
            except ValueError as error:
                report["app_inventory_error"] = str(error)
        predicate = ('(process == "installd" OR process == "installcoordinationd") AND '
                     f'(eventMessage CONTAINS[c] "{IDENTIFIER}" OR eventMessage CONTAINS[c] "NshDev.app")')
        command("guest-installer-log", [XCRUN, "simctl", "spawn", udid, "log", "show", "--last", "5m", "--style",
                                        "compact", "--info", "--predicate", predicate], 20, required=False)
        command("host-simulator-log", ["/usr/bin/log", "show", "--last", "5m", "--style", "compact", "--info",
                                       "--predicate", f'process == "CoreSimulatorService" AND (eventMessage '
                                       f'CONTAINS[c] "{udid}" OR eventMessage CONTAINS[c] "{IDENTIFIER}")'],
                20, required=False)
        need(code == 0, "The single installer process did not report success")
        need(available and owned_app, "The installed executable identity or bundle inventory did not match")
        report["status"] = "official-dev-host-installed"
    finally:
        cleanup_errors = []
        if owned_app and command("cleanup-app", [XCRUN, "simctl", "uninstall", udid, IDENTIFIER], 20,
                                 required=False):
            cleanup_errors.append("The owned diagnostic app was not uninstalled")
        # This exact device was stopped before this hosted control attempted to boot it.
        if command("cleanup-device", [XCRUN, "simctl", "shutdown", udid], 20, required=False):
            cleanup_errors.append("The selected simulator did not report successful shutdown")
        command("devices-after", [XCRUN, "simctl", "list", "-j", "devices", "available"], 25, required=False)
        if cleanup_errors:
            report["cleanup_errors"] = cleanup_errors


def main():
    revision = hosted_revision(os.environ)
    need(platform.system() == "Darwin" and platform.machine() == "arm64",
         "This control uses the hosted Apple Silicon simulator distribution")
    actual = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, timeout=8).strip()
    need(actual == revision, "The checked-out diagnostic source does not match the workflow revision")
    root = Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    output = root / "nsh-ios-install-control-report"
    output.mkdir()
    report = {"status": "unverified", "source_revision": revision, "commands": {},
              "scope": "installation of the public prebuilt NSH dev host"}
    try:
        with tempfile.TemporaryDirectory(prefix="nsh-ios-install-control-", dir=root) as work:
            control(output, Path(work), report)
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as error:
        report.update(status="unverified", reason=str(error))
    finally:
        (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps({key: value for key, value in report.items() if key != "commands"}, indent=2))
    return 0 if report["status"] == "official-dev-host-installed" and not report.get("cleanup_errors") else 2


if __name__ == "__main__":
    def handle_term(signum, _frame):
        raise SystemExit(128 + signum)

    signal.signal(signal.SIGTERM, handle_term)
    raise SystemExit(main())
