"""Produce and verify a stock NSH native window capability receipt on one hosted Mac."""
import argparse
from datetime import datetime
from hashlib import file_digest, sha256
from io import BytesIO
import json
from math import isfinite
import os
from pathlib import Path
import plistlib
import re
import stat
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic
from xml.etree import ElementTree

from PIL import Image

from calibrate import RunBudget, command, require, simctl, write_json
from native_tools import CLEANUP, MAX_TIMELINE, TIMELINE, TOOLS, run_cli, verify_timeline
from verify_calibration import DEVICE, DEVICE_TYPE, RUNTIME, SHUTDOWN, UUID_NAME
from warm_stock import BOOTED, DIGEST, EMPTY_GUI, NUMBER, SHA, boot_properties, original

SCOPE = "stock-nsh-ios-native-capability-v1"
REF = "refs/heads/diagnostic-ios-sck-stock-capability"
WORKFLOW_REF = "csdog/nsh-foundation/.github/workflows/ui-baseline.yml@" + REF
SDK = {"version": "0.7.0", "commit": "3f8ecd8"}
HERE = Path(__file__).resolve().parent
FIXTURE = {
    "App.tsx": "fdb8dc59551a977ddadd97d8662124ae641ee6064741b4c6c7eb70f51ec2841b",
    "Probe.test.ts": "cfc1fd3581050a2eab2f2c0092a7b068155f70beebe88e87424a8d3c20fa8e4e",
    "nsh.json": "6a327611649a69a658cb81dd8858384ba00887b40c22bf2c07ea4f8b286186ce",
}
CLI_ARCHIVE = "5b2e5385e09a65ed63b178a8dd9cef03a9dcab204d2efc942300e0c5baea3853"
IOS_ARCHIVE = "4d3a45bd7c4a85f464cd05de775ae3d5d01dcc3a8abdf167f93ba94fd230cb97"
CLI_MEMBER = "bin/nsh"
IOS_MEMBER = "runtime/ios/iphonesimulator/nsh-ios-host"
COMPONENT_MEMBER = "components/ios.json"
CONTEXT = ("source", "workflow_sha", "run_id", "attempt", "job", "runner_name", "runner_environment")
MIB = 1024 * 1024
ACQUISITION_SECONDS = 390
POST_NATIVE_RESERVE_SECONDS = 35
MIN_NATIVE_SECONDS = 305
MAX_NATIVE_SECONDS = 330
ORIGINALS = dict.fromkeys((
    *FIXTURE, "assets.json", "ios-component.json", "before-device.plist", "after-device.plist",
    "before-windows.stdout", "after-windows.stdout", "named-booted.json", "guest-home.stdout",
    "developer-dir.stdout", "cli-version.stdout", "native-invocation.json", "native.junit.xml", CLEANUP,
), 65_536) | {"native.png": 16 * MIB, TIMELINE: MAX_TIMELINE}
RECEIPT = "native-capability.json"


def digest(data):
    return sha256(data).hexdigest()


def hosted_context(source):
    require(sys.platform == "darwin" and os.environ.get("GITHUB_ACTIONS") == "true"
            and os.environ.get("GITHUB_REPOSITORY") == "csdog/nsh-foundation"
            and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
            and os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch" and os.environ.get("GITHUB_REF") == REF
            and os.environ.get("GITHUB_WORKFLOW_REF") == WORKFLOW_REF
            and os.environ.get("GITHUB_WORKFLOW_SHA") == os.environ.get("GITHUB_SHA")
            and SHA.fullmatch(source) is not None,
            "This capability requires the exact guarded hosted diagnostic dispatch")
    return {"source": source, "workflow_sha": os.environ["GITHUB_WORKFLOW_SHA"],
            "run_id": os.environ["GITHUB_RUN_ID"], "attempt": os.environ["GITHUB_RUN_ATTEMPT"],
            "job": os.environ["GITHUB_JOB"], "runner_name": os.environ["RUNNER_NAME"],
            "runner_environment": os.environ["RUNNER_ENVIRONMENT"]}


def copy_archive(path, expected, outputs):
    # Authenticate the archives before reading only their expressly named regular members.
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as raw:
        info = os.fstat(raw.fileno())
        require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= 256 * MIB
                and file_digest(raw, "sha256").hexdigest() == expected, "Unexpected official NSH archive")
        raw.seek(0)
        captured = {}
        with tarfile.open(fileobj=raw, mode="r:gz") as archive:
            for entry in archive:
                if entry.name not in outputs:
                    continue
                dest, limit, mode = outputs[entry.name]
                require(entry.name not in captured and entry.isreg() and 0 < entry.size <= limit,
                        "Unexpected, unbounded or duplicate official NSH archive member")
                with archive.extractfile(entry) as member:
                    contents = member.read(limit + 1)
                require(len(contents) == entry.size, "Incomplete official NSH archive member")
                dest.parent.mkdir(parents=True, exist_ok=True)
                with dest.open("xb") as output:
                    output.write(contents)
                dest.chmod(mode)
                captured[entry.name] = digest(contents)
        require(captured.keys() == outputs.keys(), "Official NSH archive is missing a required member")
        return captured


def stage_assets(cli_archive, ios_archive, tools, output):
    cli, host = tools / CLI_MEMBER, tools / IOS_MEMBER
    cli_files = copy_archive(cli_archive, CLI_ARCHIVE, {"nsh/" + CLI_MEMBER: (cli, 256 * MIB, 0o700)})
    ios_files = copy_archive(ios_archive, IOS_ARCHIVE, {
        "nsh/" + IOS_MEMBER: (host, 256 * MIB, 0o700),
        "nsh/" + COMPONENT_MEMBER: (output / "ios-component.json", 65_536, 0o600),
    })
    require(json.loads(original(output, "ios-component.json")) == SDK, "iOS runtime component is not the pinned NSH SDK")
    write_json(output / "assets.json", {
        "cli_archive_sha256": CLI_ARCHIVE, "ios_archive_sha256": IOS_ARCHIVE,
        "members_sha256": dict(cli_files, **ios_files),
    })
    return cli, host


def stock_devices():
    root = Path.home().resolve(strict=True) / "Library/Developer/CoreSimulator/Devices"
    require(root.resolve(strict=True) == root, "Expected the current account's default Simulator device set")
    records = []
    for item in sorted(root.iterdir()):
        if not UUID_NAME.fullmatch(item.name) or item.name != item.name.upper():
            continue
        require(item.resolve(strict=True) == item and item.is_dir(), "Unexpected Simulator device directory")
        raw = original(item, "device.plist")
        props = plistlib.loads(raw)
        if props.get("name") == DEVICE and props.get("isDeleted") is False:
            require(props["UDID"] == item.name, "The original Simulator directory does not match its UUID")
            records.append((item, props, raw))
    return records


def native_timeout(budget):
    budget.check()
    seconds = min(MAX_NATIVE_SECONDS, int(budget.deadline - monotonic() - POST_NATIVE_RESERVE_SECONDS))
    require(seconds >= MIN_NATIVE_SECONDS, "Insufficient time for the bounded stock test and post-test proof")
    return seconds


def native_test(folder, work, cli, udid, developer, budget):
    timeout = native_timeout(budget)
    argv = [str(cli), "test", "Probe.test.ts", "--target", "ios", "--device", udid, "--junit", str(folder / "native.junit.xml")]
    shim = work.parent / "native-tools"
    shim.mkdir(mode=0o700)
    temporary = work.parent / "native-tmp"
    temporary.mkdir(mode=0o700)
    for name in TOOLS:
        (shim / name).symlink_to(HERE / "native_tools.py")
    timeline = folder / TIMELINE
    timeline.touch(exist_ok=False)
    child_env = dict(os.environ, NSH_RUNTIME=str(cli.parent.parent / "runtime"), TMPDIR=str(temporary),
                     PATH=str(shim) + os.pathsep + os.environ["PATH"],
                     NSH_STOCK_REAL_PATH=os.environ["PATH"],
                     NSH_STOCK_OWNED_UUID=udid,
                     NSH_STOCK_DEVELOPER_DIR=str(developer),
                     NSH_STOCK_HOST_BUNDLE=str(work / ".nsh/test/ios/ios/NshDev.app"),
                     NSH_STOCK_TOOL_TIMELINE=str(timeline))
    def record_outcome(exit_code, status):
        write_json(folder / "native-invocation.json", {
            "argv": argv, "cwd": str(work), "runtime": child_env["NSH_RUNTIME"], "tmpdir": str(temporary),
            "exit": exit_code, "status": status, "deadline_s": timeout,
        })

    exit_code, status = run_cli(argv, work, child_env, timeout, record_outcome=record_outcome,
                                record_cleanup=lambda receipt: write_json(folder / CLEANUP, receipt))
    require(status == "finished", f"The stock NSH native probe exceeded its {timeout}-second process deadline")
    require(json.loads(original(folder, CLEANUP))["status"] == "group-signals-complete",
            "Stock NSH host-side process-group cleanup is unverified")
    require(exit_code == 0, "The stock NSH native probe did not pass")
    with (folder / "native.png").open("xb") as out:
        out.write(original(work, "native.png", ORIGINALS["native.png"]))


def prove_window(files, udid):
    require(json.loads(files["before-windows.stdout"]) == EMPTY_GUI,
            "A Simulator process or window existed before the native probe")
    after = json.loads(files["after-windows.stdout"])
    require(len(after["applications"]) == len(after["windows"]) == 1, "No unique already-visible stock Simulator window")
    application, = after["applications"]
    window, = after["windows"]
    xcode_bytes = files["developer-dir.stdout"].decode()
    developer = Path(xcode_bytes.removesuffix("\n"))
    app = developer / "Applications/Simulator.app"
    require(developer.is_absolute() and ".." not in developer.parts and xcode_bytes == str(developer) + "\n"
            and application["bundle"] == str(app) and type(window["pid"]) is int and window["pid"] > 0
            and application["pid"] == window["pid"] and type(window["id"]) is int and window["id"] > 0
            and window["title"] == DEVICE and len(window["frame"]) == 4
            and all(type(value) in (int, float) and isfinite(value) for value in window["frame"])
            and min(window["frame"][2:]) > 0 and json.loads(files["named-booted.json"]) == [udid],
            "Stock Simulator window does not match the named boot and active Xcode")
    return window


def prove_native(files, udid):
    for name, checksum in FIXTURE.items():
        require(digest(files[name]) == checksum, f"Unexpected original native fixture file: {name}")
    assets = json.loads(files["assets.json"])
    require(assets["cli_archive_sha256"] == CLI_ARCHIVE and assets["ios_archive_sha256"] == IOS_ARCHIVE
            and files["cli-version.stdout"] == b"nsh 0.7.0 (3f8ecd8)\n"
            and json.loads(files["ios-component.json"]) == SDK, "Native probe is missing the exact stock release assets")
    members = assets["members_sha256"]
    require(members.keys() == {"nsh/" + member for member in (CLI_MEMBER, IOS_MEMBER, COMPONENT_MEMBER)}
            and all(DIGEST.fullmatch(value) is not None for value in members.values())
            and members["nsh/" + COMPONENT_MEMBER] == digest(files["ios-component.json"]),
            "The release archive member receipt is incomplete")
    invocation = json.loads(files["native-invocation.json"])
    args = invocation["argv"]
    cli, work, report = Path(args[0]), Path(invocation["cwd"]), Path(args[-1])
    require(cli.is_absolute() and cli.parts[-3:] == ("tools", "bin", "nsh") and work == cli.parents[2] / "project"
            and invocation["runtime"] == str(cli.parent.parent / "runtime")
            and invocation["tmpdir"] == str(work.parent / "native-tmp")
            and report.is_absolute() and report.name == "native.junit.xml" and invocation["exit"] == 0
            and invocation["status"] == "finished"
            and type(invocation["deadline_s"]) is int
            and MIN_NATIVE_SECONDS <= invocation["deadline_s"] <= MAX_NATIVE_SECONDS
            and args[1:-1] == ["test", "Probe.test.ts", "--target", "ios", "--device", udid, "--junit"],
            "The original invocation does not identify the fixed native stock probe")
    cleanup = json.loads(files[CLEANUP])
    require(cleanup["status"] == "group-signals-complete" and type(cleanup["supervisor_exit"]) is int,
            "The stock native process-group cleanup receipt is unverified")
    verify_timeline(files[TIMELINE])
    try:
        xml = ElementTree.fromstring(files["native.junit.xml"])
    except ElementTree.ParseError as error:
        raise RuntimeError("Invalid original stock native JUnit") from error
    require(xml.tag == "testsuites" and len(xml) == 1 and xml[0].tag == "testsuite" and len(xml[0]) == 1,
            "Expected exactly one genuine native probe result")
    suite, = xml
    case, = suite
    require(suite.get("name") == "Probe.test.ts" and case.tag == "testcase" and len(case) == 0
            and case.get("classname") == "Probe.test.ts" and case.get("name") == "stock native simulator capability"
            and all(xml.get(key) == suite.get(key) == value for key, value in {
                "tests": "1", "failures": "0", "errors": "0", "skipped": "0"}.items()),
            "The exact stock native JUnit did not pass")
    raw = files["native.png"]
    with Image.open(BytesIO(raw)) as image:
        require(image.format == "PNG" and image.size == (1320, 2868)
                and raw.endswith(b"\x00\x00\x00\x00IEND\xaeB`\x82"), "Expected the full original iPhone PNG")
        image.verify()
    with Image.open(BytesIO(raw)) as image:
        sample = image.convert("RGB")
        for positions, color in (
            (((100, 250), (1220, 250), (100, 2600)), (25, 57, 88)),
            (((510, 1354), (810, 1354), (510, 1514), (810, 1514)), (228, 45, 164)),
        ):
            require(all(max(abs(a - b) for a, b in zip(sample.getpixel(point), color)) <= 8 for point in positions),
                    "Original native PNG does not show the fixed fixture's color witness")


def verify_originals(files, udid):
    require(isinstance(udid, str) and UUID_NAME.fullmatch(udid) and udid == udid.upper(), "Invalid capability UUID")
    before = boot_properties(files["before-device.plist"], udid, SHUTDOWN)
    booted = boot_properties(files["after-device.plist"], udid, BOOTED)
    home_raw = files["guest-home.stdout"].decode()
    home = Path(home_raw.removesuffix("\n"))
    require(isinstance(booted, datetime)
            and (before is None or isinstance(before, datetime) and before < booted)
            and home.is_absolute() and ".." not in home.parts and home_raw == str(home) + "\n"
            and str(home).endswith(f"/Library/Developer/CoreSimulator/Devices/{udid}/data"),
            "The native capability did not prove one fresh stock boot and its exact guest HOME")
    window = prove_window(files, udid)
    prove_native(files, udid)
    return {"uuid": udid, "home": str(home), "last_booted_at": booted.isoformat(), "window": window,
            "app": json.loads(files["after-windows.stdout"])["applications"][0]["bundle"]}


def primary_proof(folder, upload):
    require(upload.get("scope") == SCOPE and upload.get("runner_environment") == "github-hosted"
            and all(isinstance(upload.get(key), str) and NUMBER.fullmatch(upload[key])
                for key in ("artifact_id", "run_id", "attempt"))
            and all(isinstance(upload.get(key), str) and SHA.fullmatch(upload[key]) for key in ("source", "workflow_sha"))
            and isinstance(upload.get("artifact_sha256"), str) and DIGEST.fullmatch(upload["artifact_sha256"])
            and all(isinstance(upload.get(key), str) and 0 < len(upload[key]) <= 128 for key in ("job", "runner_name")),
            "Incomplete same-job native capability upload identity")
    files = {name: original(folder, name, limit) for name, limit in ORIGINALS.items()}
    files[RECEIPT] = original(folder, RECEIPT)
    receipt = json.loads(files[RECEIPT])
    require(receipt["scope"] == SCOPE and receipt["status"] == "native-capability-only"
            and receipt["workflow_ref"] == WORKFLOW_REF
            and all(receipt[key] == upload[key] for key in CONTEXT)
            and receipt["original_sha256"] == {name: digest(files[name]) for name in ORIGINALS},
            "The original capability archive does not match the same-job receipt")
    return verify_originals(files, receipt["uuid"]), files


def prepare(output, work, budget, context, cli_archive, ios_archive):
    project = work / "project"
    project.mkdir(mode=0o700)
    for name, expected in FIXTURE.items():
        data = original(HERE / "native-capability", name)
        require(digest(data) == expected, "Local native probe source differs from the fixed fixture")
        (project / name).write_bytes(data)
        (output / name).write_bytes(data)
    cli, host = stage_assets(cli_archive, ios_archive, work / "tools", output)
    arch = os.uname().machine
    require(arch == "arm64", "Stock iOS capability requires hosted Apple Silicon")
    recorder = work / "recorder"
    command(budget, output, "recorder-compile", [
        "/usr/bin/xcrun", "swiftc", "-swift-version", "5", "-parse-as-library", "-O",
        "-target", "arm64-apple-macos15.0", HERE / "CaptureSimulator.swift", "-o", recorder,
        "-framework", "AppKit", "-framework", "CoreFoundation", "-framework", "CoreGraphics",
        "-framework", "CoreMedia", "-framework", "CoreVideo", "-framework", "CryptoKit",
        "-framework", "ScreenCaptureKit",
    ], 90)
    developer_raw = command(budget, output, "developer-dir", ["/usr/bin/xcode-select", "-p"], 8)
    developer = Path(developer_raw.removesuffix("\n"))
    require(developer.is_absolute() and ".." not in developer.parts and developer_raw == str(developer) + "\n",
            "Unexpected active Xcode developer directory")
    devices = stock_devices()
    selected = [(item, props, raw) for item, props, raw in devices
                if props.get("runtime") == RUNTIME and props.get("deviceType") == DEVICE_TYPE]
    require(len(selected) == 1 and selected[0][1].get("state") == SHUTDOWN
            and all(props.get("state") == SHUTDOWN for _, props, _ in devices),
            "Require one exact selected stock UUID and no already-running same-name device")
    path, _, before = selected[0]
    udid = path.name
    (output / "before-device.plist").write_bytes(before)
    inventory = command(budget, output, "before-windows", [recorder, "--simulator-windows"], 8)
    require(json.loads(inventory) == EMPTY_GUI, "A Simulator process or window existed before the native probe")
    command(budget, output, "cli-version", [cli, "--version"], 8)
    version = original(output, "cli-version.stdout").decode()
    require(re.fullmatch(r"nsh 0\.7\.0 \(3f8ecd8\)\n", version) is not None and host.is_file(),
            "Expected the exact stock NSH 0.7.0 native host")
    native_test(output, project, cli, udid, developer, budget)
    devices = stock_devices()
    require(all(props.get("state") in (SHUTDOWN, BOOTED) for _, props, _ in devices),
            "A same-name stock Simulator did not have a settled final state")
    booted = [item.name for item, props, _ in devices if props.get("state") == BOOTED]
    (output / "after-device.plist").write_bytes(original(path, "device.plist"))
    write_json(output / "named-booted.json", booted)
    home = simctl(budget, output, "guest-home", ["getenv", udid, "HOME"], 15)
    require(home == str(path / "data") + "\n", "The exact boot's guest HOME was not retained")
    command(budget, output, "after-windows", [recorder, "--simulator-windows"], 8)
    files = {name: original(output, name, limit) for name, limit in ORIGINALS.items()}
    verify_originals(files, udid)
    write_json(output / RECEIPT, dict(context, scope=SCOPE, status="native-capability-only", workflow_ref=WORKFLOW_REF, uuid=udid,
                                     original_sha256={name: digest(raw) for name, raw in files.items()}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli-archive", type=Path, required=True)
    parser.add_argument("--ios-archive", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--source", required=True)
    args = parser.parse_args()
    context = hosted_context(args.source)
    actual_source = subprocess.check_output(
        ["/usr/bin/git", "-C", str(HERE), "rev-parse", "HEAD"], text=True, timeout=6,
    ).strip()
    require(actual_source == args.source, "Native capability source checkout differs from its pinned commit")
    os.umask(0o077)
    args.output.mkdir()
    output = args.output.resolve(strict=True)
    try:
        with TemporaryDirectory(prefix="ios-stock-native-") as work:
            prepare(output, Path(work).resolve(), RunBudget(Event(), acquisition=ACQUISITION_SECONDS), context,
                    args.cli_archive, args.ios_archive)
    except (ElementTree.ParseError, OSError, ValueError, RuntimeError, KeyError, TypeError,
            tarfile.TarError, subprocess.SubprocessError) as error:
        write_json(output / "native-capability-outcome.json", {"status": "unverified", "detail": str(error)})
        raise
    write_json(output / "native-capability-outcome.json", {"status": "native-capability-only"})


if __name__ == "__main__":
    try:
        main()
    except (ElementTree.ParseError, OSError, ValueError, RuntimeError, KeyError, TypeError,
            tarfile.TarError, subprocess.SubprocessError) as error:
        sys.exit(f"Stock native capability unverified: {error}")
