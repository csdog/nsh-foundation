"""Run or compare two independent NSH Button holds before publishing native baselines."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path
import platform
import re
import subprocess
import sys
from tempfile import mkdtemp
from uuid import uuid4
from xml.etree import ElementTree

from PIL import Image, ImageChops


THEMES = ("light", "dark")
DEFAULT_IOS_DEVICE = "iPhone 16 Pro Max"
IOS_RUNTIME_PREFIX = "com.apple.CoreSimulator.SimRuntime.iOS-"
DEFAULT_IOS_RUNTIME = IOS_RUNTIME_PREFIX + "26-2"
SIMULATOR_UDID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.IGNORECASE)
SDK_VERSION = re.compile(r"[0-9]+(?:\.[0-9]+)+")
ORIGINALS = {
    f"{theme}-{state}{phase}.png"
    for theme in THEMES
    for state in ("", "disabled-")
    for phase in ("before", "held", "released")
}
INVALID = (OSError, ValueError, TypeError, KeyError, ElementTree.ParseError)


def check(condition, message):
    if not condition:
        raise ValueError(message)


def command(args, repo):
    return subprocess.check_output(args, cwd=repo, text=True).strip()


def fixed_source(repo, source):
    check(command(["git", "rev-parse", "HEAD"], repo) == source
          and not command(["git", "status", "--porcelain", "--untracked-files=no"], repo),
          "Expected the frozen source SHA with no tracked modifications")


def resolved_device(platform_name, requested, repo):
    if platform_name == "linux":
        return None
    listed = json.loads(command(["xcrun", "simctl", "list", "-j", "devices", "available"], repo))
    by_udid = SIMULATOR_UDID.fullmatch(requested) is not None
    matches = [
        {"name": device["name"], "udid": device["udid"], "runtime": runtime}
        for runtime, devices in listed["devices"].items()
        if runtime.startswith(IOS_RUNTIME_PREFIX)
        and (requested != DEFAULT_IOS_DEVICE or runtime == DEFAULT_IOS_RUNTIME)
        for device in devices
        if device.get("isAvailable")
        and (device["udid"].casefold() == requested.casefold() if by_udid else device["name"] == requested)
    ]
    pinned = " on iOS 26.2" if requested == DEFAULT_IOS_DEVICE else ""
    check(len(matches) == 1, f"Expected one available iOS simulator for {requested!r}{pinned}, found {len(matches)}")
    sdk = command(["xcrun", "--sdk", "iphonesimulator", "--show-sdk-version"], repo)
    check(SDK_VERSION.fullmatch(sdk), f"Unexpected iOS simulator SDK version {sdk!r}")
    return matches[0] | {"sdk": sdk}


def capture_attempt(repo, source, output, platform_name, device):
    fixed_source(repo, source)
    renderer = command(["nsh", "--version"], repo)
    output.mkdir()
    runner = repo / "scripts/ui-baseline/native_button_held.py"
    invocation = [sys.executable, str(runner), "--platform", platform_name, "--output", str(output)]
    if device:
        invocation += ["--device", device["udid"]]
    with (output / "runner.log").open("wb") as log:
        status = subprocess.run(invocation, cwd=repo, stdout=log, stderr=subprocess.STDOUT).returncode
    fixed_source(repo, source)
    check(command(["nsh", "--version"], repo) == renderer, "Native Shell version changed during capture")
    directories = sorted(path for path in (output / platform_name).glob("button-held-*") if path.is_dir())
    check(len(directories) == 1, f"Expected one raw attempt under {output}; see runner.log")
    attempt = directories[0]
    identity = {"attempt": uuid4().hex, "source": source, "platform": platform_name, "device": device,
                "renderer": renderer, "runner": platform.platform(), "exit_status": status}
    (attempt / "capture-identity.json").write_text(json.dumps(identity) + "\n", encoding="utf-8")
    return attempt


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def png(path):
    with Image.open(path) as original:
        check(original.format == "PNG", f"{path.name} is not a PNG")
        original.verify()
    with Image.open(path) as original:
        return original.convert("RGBA")


def verify_attempt(directory, source, measure):
    identity = json.loads((directory / "capture-identity.json").read_text(encoding="utf-8"))
    check(identity["source"] == source and bool(identity["attempt"]), "Unexpected capture source or attempt identity")
    check(identity["platform"] in ("linux", "ios") and bool(identity["renderer"]) and bool(identity["runner"]),
          "Missing or unsupported platform provenance")
    device = identity["device"]
    if identity["platform"] == "ios":
        check(isinstance(device, dict) and bool(device["name"]) and SIMULATOR_UDID.fullmatch(device["udid"])
              and device["runtime"].startswith(IOS_RUNTIME_PREFIX) and SDK_VERSION.fullmatch(device["sdk"]),
              "Missing iOS simulator provenance")
    else:
        check(device is None, "A Linux capture cannot name an iOS simulator")
    check(identity["exit_status"] == 0, f"Native runner exited {identity['exit_status']}; see capture.log")
    tests = ElementTree.parse(directory / "native-test.xml").findall(".//testcase")
    names = sorted(test.get("name") or "" for test in tests)
    check(names == sorted(f"button-held-{theme}" for theme in THEMES)
          and all(test.find(tag) is None for test in tests for tag in ("failure", "error", "skipped")),
          "Expected exactly two passed native Button tests")
    found = {path.name for path in directory.glob("*.png")}
    check(found == ORIGINALS, f"Raw PNG set differs; missing={sorted(ORIGINALS - found)}, extra={sorted(found - ORIGINALS)}")
    recorded = json.loads((directory / "measurements.json").read_text(encoding="utf-8"))
    check(sorted(item["geometry"]["theme"] for item in recorded) == sorted(THEMES),
          "Expected one measurement report per theme")
    for item in recorded:
        replayed = json.loads(json.dumps(measure(directory, item["geometry"])))
        check(replayed == item["poses"], f"{item['geometry']['theme']} raw PNG measurements disagree with report")
    return identity, {item["geometry"]["theme"]: item["geometry"] for item in recorded}


def image_comparison(first, second):
    with png(first) as a, png(second) as b:
        evidence = {"first_sha256": digest(first), "repeat_sha256": digest(second),
                    "first_size": a.size, "repeat_size": b.size, "pixels_equal": False}
        if a.size != b.size:
            return evidence | {"reason": "PNG sizes differ"}
        red, green, blue, alpha = ImageChops.difference(a, b).split()
        delta = ImageChops.lighter(ImageChops.lighter(red, green), ImageChops.lighter(blue, alpha))
        different_pixels = a.width * a.height - delta.histogram()[0]
        return evidence | {"pixels_equal": different_pixels == 0, "different_pixels": different_pixels,
                           "max_channel_delta": delta.getextrema()[1], "difference_bounds": delta.getbbox()}


def compare_attempts(first, repeat, source, measure):
    report = {"source": source, "first": {"path": str(first)}, "repeat": {"path": str(repeat)},
              "images": {}, "mismatches": []}
    verified = []
    for phase, directory in (("first", first), ("repeat", repeat)):
        try:
            identity, geometry = verify_attempt(directory, source, measure)
            report[phase].update(identity=identity, native_tests=2)
            verified.append((identity, geometry))
        except INVALID as error:
            report["mismatches"].append(f"{phase}: {error}")
    if len(verified) == 2:
        (before, before_geometry), (after, after_geometry) = verified
        check_distinct = first.resolve() != repeat.resolve() and before["attempt"] != after["attempt"]
        if not check_distinct:
            report["mismatches"].append("Captured directories or attempt identities are the same")
        for key in ("platform", "device", "renderer", "runner"):
            if before[key] != after[key]:
                report["mismatches"].append(f"{key}: capture identities differ")
        if before_geometry != after_geometry:
            report["mismatches"].append("Fixture geometry differs between attempts")
    for name in sorted(ORIGINALS):
        absent = [phase for phase, route in (("first", first), ("repeat", repeat)) if not (route / name).is_file()]
        if absent:
            report["mismatches"].append(f"{name}: missing in {', '.join(absent)} capture")
            continue
        try:
            evidence = image_comparison(first / name, repeat / name)
        except INVALID as error:
            report["mismatches"].append(f"{name}: {error}")
            continue
        report["images"][name] = evidence
        if not evidence["pixels_equal"]:
            report["mismatches"].append(f"{name}: PNG pixels differ")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, type=Path, help="Frozen checkout with native_button_held.py")
    parser.add_argument("--source", required=True, help="Full source SHA")
    subparsers = parser.add_subparsers(dest="mode", required=True)
    capture = subparsers.add_parser("capture", help="Capture and review two sequential native test sessions")
    capture.add_argument("--platform", required=True, choices=("linux", "ios"))
    capture.add_argument("--device", help="Unique iOS simulator name or UDID")
    capture.add_argument("--output", required=True, type=Path)
    replay = subparsers.add_parser("compare", help="Read and compare two previously captured attempts")
    replay.add_argument("first", type=Path)
    replay.add_argument("repeat", type=Path)
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{40}", args.source):
        parser.error("--source must be a full Git SHA")
    repo = args.repo.resolve()
    sys.path.insert(0, str(repo / "scripts/ui-baseline"))
    from native_button_held import measure

    output = None
    try:
        fixed_source(repo, args.source)
        if args.mode == "capture":
            if (args.platform == "ios") != bool(args.device):
                parser.error("Specify an explicit simulator on iOS only")
            device = resolved_device(args.platform, args.device, repo)
            args.output.mkdir(parents=True, exist_ok=True)
            output = Path(mkdtemp(prefix="button-held-review-", dir=args.output.resolve()))
            # Separate child processes open new native hosts while sharing the checkout's normal build cache.
            first, repeat = (capture_attempt(repo, args.source, output / phase, args.platform, device)
                             for phase in ("first", "repeat"))
        else:
            first, repeat = args.first.resolve(), args.repeat.resolve()
        report = compare_attempts(first, repeat, args.source, measure)
    except (*INVALID, subprocess.SubprocessError) as error:
        report = {"source": args.source, "mismatches": [str(error)]}
    if output is not None:
        report["output"] = str(output)
        (output / "review.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return int(bool(report["mismatches"]))


if __name__ == "__main__":
    raise SystemExit(main())
