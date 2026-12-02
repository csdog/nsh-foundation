"""Compare recorder capability on one preinstalled, runner-owned iOS simulator."""

import argparse
from fractions import Fraction
from hashlib import file_digest
import json
import os
from pathlib import Path
import platform
import re
import signal
import struct
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
import time

from ios_simvideo_preflight import (
    ARCHIVE_SHA, BINARY_SHA, CONTROL_ERROR, DEVICE_TYPE, EDGE_MATCH_FRACTION, OBSERVED_EDGE,
    REFERENCE_EDGE, SAMPLE_SIZE, SAMPLE_WIDTH, UDID, check_binary, command, geometry,
    mean_difference, original_timeline, probe, samples, simulator_command, simulator_stage,
)


MODEL = "iPhone 16 Pro Max"
IOS_RUNTIME = "com.apple.CoreSimulator.SimRuntime.iOS-"
CONTROL_RUNTIME = "18.5"
SIMCTL = ("xcrun", "simctl")
STOCK_APPS = (("calendar", "com.apple.mobilecal"), ("settings", "com.apple.Preferences"))
IDB_URL = "https://github.com/meta/idb/releases/download/v1.8.0/idb-companion.macos-arm64.tar.gz"


def stock_device(catalog, requested_runtime=None):
    if requested_runtime not in (None, CONTROL_RUNTIME):
        raise ValueError(f"Unsupported preseeded simulator control runtime: {requested_runtime}")
    exact = IOS_RUNTIME + CONTROL_RUNTIME.replace(".", "-") if requested_runtime else None
    devices = [(runtime, item) for runtime, items in catalog["devices"].items()
               if runtime.startswith(IOS_RUNTIME) and (exact is None or runtime == exact)
               for item in items if item["name"] == MODEL and item.get("isAvailable")
               and item.get("deviceTypeIdentifier") == DEVICE_TYPE]
    if not devices:
        raise ValueError(f"No preinstalled {MODEL} simulator is available for {requested_runtime or 'the default selection'}")
    # The runner's stock catalog can contain the same model on several runtimes.
    newest = max(tuple(map(int, runtime.removeprefix(IOS_RUNTIME).split("-"))) for runtime, _ in devices)
    latest = [(runtime, item) for runtime, item in devices
              if tuple(map(int, runtime.removeprefix(IOS_RUNTIME).split("-"))) == newest]
    if len(latest) != 1 or UDID.fullmatch(latest[0][1]["udid"]) is None:
        raise ValueError("The selected preinstalled simulator does not identify one unique UDID")
    return latest[0]


def distinctive_edges(expected, other):
    edges = []
    for y in range(28, 144):
        for x in range(8, 87):
            point = y * SAMPLE_WIDTH + x
            for stride in (1, SAMPLE_WIDTH):
                delta = expected[point + stride] - expected[point]
                sign = 1 if delta > 0 else -1
                if abs(delta) >= REFERENCE_EDGE and sign * (other[point + stride] - other[point]) < OBSERVED_EDGE:
                    edges.append((point, stride, sign))
    if len(edges) < 32 or len({point // SAMPLE_WIDTH // 12 for point, _, _ in edges}) < 3:
        raise ValueError("Stock app screenshots do not have distinct content edges across the viewport")
    return edges


def ordered_content(raw, frames, before, after):
    if len(raw) != len(frames) * SAMPLE_SIZE or len(before) != SAMPLE_SIZE or len(after) != SAMPLE_SIZE:
        raise ValueError("Stock endpoints or decoded samples do not match the original timeline")
    references = (before, after)
    edges = (distinctive_edges(before, after), distinctive_edges(after, before))
    hits = []
    for index, frame in enumerate(frames):
        image = raw[index * SAMPLE_SIZE:(index + 1) * SAMPLE_SIZE]
        phase = len(hits)
        errors = [mean_difference(image, reference) for reference in references]
        retained = [sum(sign * (image[point + step] - image[point]) >= OBSERVED_EDGE
                        for point, step, sign in group) / len(group) for group in edges]
        if (errors[phase] <= CONTROL_ERROR and retained[phase] >= EDGE_MATCH_FRACTION
                and retained[1 - phase] < EDGE_MATCH_FRACTION):
            hits.append({"zero_based_frame": index, "original_pts_seconds": frame["pts_time"],
                         "mean_luma_error": round(errors[phase], 4),
                         "distinctive_edges": len(edges[phase]), "retained_fraction": round(retained[phase], 4)})
            if len(hits) == 2:
                return dict(zip((name for name, _ in STOCK_APPS), hits))
    raise ValueError("Original video does not show Calendar then Settings in order")


def launch(device, app):
    receipt = command([*SIMCTL, "launch", device, app], 20)
    if re.fullmatch(re.escape(app) + r":\s*[1-9][0-9]*", receipt) is None:
        raise ValueError(f"Could not verify stock app launch for {app}")
    return receipt


def screenshot(device, path):
    command([*SIMCTL, "io", device, "screenshot", str(path)], 15)
    stream, = probe(path)["streams"]
    geometry(stream)
    return samples(path)


def digest(path):
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def record(device, output, evidence, codec, tool=None):
    output.mkdir()
    calendar, settings = (output / f"{name}.png" for name, _ in STOCK_APPS)
    with simulator_stage(evidence, f"{codec}-stock-calendar-before"):
        (output / "calendar-launch.txt").write_text(launch(device, STOCK_APPS[0][1]) + "\n")
        time.sleep(1)
        before = screenshot(device, calendar)
    raw = output / "original.mov"
    log = output / "recorder.log"
    if tool is None:
        args = [*SIMCTL, "io", device, "recordVideo", "--codec=h264", str(raw)]
        ready_message = "Recording started"
    else:
        devices = Path.home() / "Library/Developer/CoreSimulator/Devices"
        args = [str(tool), "record", str(raw), "--set", str(devices), "--udid", device,
                "--encoding", "hevc", "--fps", "0", "--scale", "1", "--duration", "12"]
        ready_message = "Going into PLAYING state."
    with log.open("wb") as file:
        recorder = subprocess.Popen(args, stdout=file, stderr=subprocess.STDOUT)
        try:
            with simulator_stage(evidence, f"{codec}-recorder-ready", 20):
                deadline = time.monotonic() + 20
                while recorder.poll() is None and time.monotonic() < deadline:
                    if ready_message in log.read_text(errors="replace"):
                        break
                    time.sleep(0.1)
                else:
                    raise ValueError(f"{codec} recorder did not reach readiness")
            time.sleep(1)
            with simulator_stage(evidence, f"{codec}-stock-settings-during-recording", 20):
                (output / "settings-launch.txt").write_text(launch(device, STOCK_APPS[1][1]) + "\n")
            time.sleep(2)
            if tool is None and recorder.poll() is None:
                recorder.send_signal(signal.SIGINT)
            with simulator_stage(evidence, f"{codec}-recorder-finalize", 20):
                if recorder.wait(timeout=20) != 0:
                    raise ValueError(f"{codec} recorder did not finalize successfully")
        finally:
            if recorder.poll() is None:
                recorder.kill()
                recorder.wait(timeout=5)
    with simulator_stage(evidence, f"{codec}-original-pts-and-controls"):
        after = screenshot(device, settings)
        metadata = probe(raw, frames=True)
        (output / "original-pts.json").write_text(json.dumps(metadata, indent=2) + "\n")
        stream, frames = original_timeline(metadata, codec=codec)
        tick = Fraction(stream["time_base"])
        if any(abs(Fraction(frame["pts_time"]) - int(frame["pts"]) * tick) > Fraction(1, 1_000_000)
               for frame in frames):
            raise ValueError("Original PTS ticks and decimal timestamps disagree")
        controls = ordered_content(samples(raw), frames, before, after)
        return {"codec": codec, "original_frames": len(frames), "time_base": stream["time_base"],
                "width": stream["width"], "height": stream["height"], "controls": controls,
                "sha256": {path.name: digest(path) for path in (raw, calendar, settings)}}


def preflight(output, evidence, requested_runtime=None):
    if (os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted"
            or os.environ.get("RUNNER_OS") != "macOS" or os.environ.get("RUNNER_ARCH") != "ARM64"
            or platform.system() != "Darwin"
            or platform.machine() != "arm64" or os.environ.get("DEVELOPER_DIR")):
        raise ValueError("Use the default toolchain on a disposable GitHub-hosted macOS ARM64 runner")
    evidence["xcode"] = command(["xcrun", "xcodebuild", "-version"], 20)
    if requested_runtime:
        evidence["requested_runtime"] = requested_runtime
        if evidence["xcode"] != "Xcode 16.4\nBuild version 16F6":
            raise ValueError("The iOS 18.5 capability control requires the default Xcode 16.4 (16F6)")
    catalog = simulator_command(evidence, "list-preinstalled-devices", [*SIMCTL, "list", "devices", "available", "--json"], 45)
    (output / "preinstalled-devices.json").write_text(catalog + "\n")
    runtime, selected = stock_device(json.loads(catalog), requested_runtime)
    device = selected["udid"]
    evidence.update(runtime=runtime, device_type=DEVICE_TYPE, simulator_udid=device, model=MODEL)
    if selected["state"] != "Booted":
        simulator_command(evidence, "boot-preinstalled-device", [*SIMCTL, "boot", device], 30)
    boot = simulator_command(evidence, "wait-for-preinstalled-device", [*SIMCTL, "bootstatus", device, "-b"], 150)
    (output / "boot.log").write_text(boot + "\n")
    with simulator_stage(evidence, "open-simulator-behind", 21):
        try:
            command(["open", "-g", "-b", "com.apple.iphonesimulator"], 8)
        except subprocess.CalledProcessError:
            developer = Path(command(["xcode-select", "-p"], 5))
            command(["open", "-g", str(developer.parent / "Applications/DeviceHub.app")], 8)
    evidence["builtin_h264"] = record(device, output / "builtin-h264", evidence, "h264")
    with TemporaryDirectory(prefix="nsh-verified-idb-") as scratch:
        root = Path(scratch)
        bundle = root / "idb.tar.gz"
        with simulator_stage(evidence, "download-and-verify-pinned-idb", 50):
            command(["curl", "--fail", "--location", "--max-time", "45", "--output", str(bundle), IDB_URL], 50)
            if digest(bundle) != ARCHIVE_SHA:
                raise ValueError("Official idb v1.8.0 archive SHA-256 differs")
            with tarfile.open(bundle, "r:gz") as archive:
                archive.extractall(root, filter="data")
            tool = root / "sim-video"
            with tool.open("rb") as file:
                check_binary(file)
        evidence["idb_hevc"] = record(device, output / "idb-hevc", evidence, "hevc", tool)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--runtime", choices=(CONTROL_RUNTIME,), help="Use the exact iOS 18.5 capability control")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    evidence = {"status": "unverified", "scope": "stock recorder capability only",
                "source": command(["git", "rev-parse", "HEAD"], 5),
                "idb_archive_sha256": ARCHIVE_SHA, "idb_binary_sha256": BINARY_SHA,
                "pts_clock": "original recorder media PTS", "compositor_pts": "unavailable"}
    try:
        preflight(args.output.resolve(), evidence, args.runtime)
        evidence["status"] = "stock-controls-observed"
    except (OSError, ValueError, TypeError, KeyError, struct.error, tarfile.TarError, subprocess.SubprocessError) as error:
        evidence["reason"] = str(error)
        if getattr(error, "output", None):
            evidence["command_output_tail"] = error.output.decode(errors="replace")[-2000:]
    (args.output / "preflight.json").write_text(json.dumps(evidence, indent=2) + "\n")
    print(json.dumps(evidence, indent=2))
    return int(evidence["status"] != "stock-controls-observed")


if __name__ == "__main__":
    sys.exit(main())
