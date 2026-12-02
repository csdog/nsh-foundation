"""Check original recorder PTS and a visible iOS Settings appearance change."""

import argparse
from contextlib import contextmanager
from fractions import Fraction
from hashlib import file_digest
import json
import os
from pathlib import Path
import platform
import re
from shutil import rmtree
import statistics
import struct
import subprocess
import sys
import tarfile
from tempfile import mkdtemp
import time


ARCHIVE_SHA = "0c6712efea15926e163160bce2295c02a01dd26b2e488089536e2f18028c4c3a"
BINARY_SHA = "560ca56eb3f34021a6e1bf5976714651afcbd5de8cc83c71fca380cd8447a023"
DEVICE_TYPE = "com.apple.CoreSimulator.SimDeviceType.iPhone-16-Pro-Max"
RUNTIME = "com.apple.CoreSimulator.SimRuntime.iOS-26-2"
WIDTH, HEIGHT = 1320, 2868
SAMPLE_WIDTH, SAMPLE_HEIGHT = 96, 160
SAMPLE_SIZE = SAMPLE_WIDTH * SAMPLE_HEIGHT
CONTROL_ERROR = 12
REFERENCE_EDGE = 20
OBSERVED_EDGE = 14
EDGE_MATCH_FRACTION = 0.70
UDID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)


def check_binary(binary):
    if file_digest(binary, "sha256").hexdigest() != BINARY_SHA:
        raise ValueError("Official sim-video executable SHA-256 differs")
    binary.seek(0)
    magic, cpu = struct.unpack("<2I", binary.read(8))
    if (magic, cpu) != (0xFEEDFACF, 0x0100000C):
        raise ValueError("Expected macOS arm64 sim-video")


def command(args, seconds):
    return subprocess.check_output(args, timeout=seconds, stderr=subprocess.STDOUT).decode().strip()


@contextmanager
def simulator_stage(evidence, stage, seconds=None):
    start = time.monotonic()
    timing = {"stage": stage, "status": "failed"}
    evidence.setdefault("simulator_stages", []).append(timing)
    if seconds is not None:
        timing["limit_seconds"] = seconds
    limit = f" (limit {seconds}s)" if seconds is not None else ""
    print(f"CoreSimulator: {stage}{limit}", flush=True)
    try:
        yield
    except subprocess.TimeoutExpired:
        timing["status"] = "timed-out"
        raise
    else:
        timing["status"] = "complete"
    finally:
        timing["elapsed_seconds"] = round(time.monotonic() - start, 3)


def simulator_command(evidence, stage, args, seconds):
    with simulator_stage(evidence, stage, seconds):
        return command(args, seconds)


def probe(path, *, frames=False):
    entries = "stream=codec_name,width,height,time_base"
    if frames:
        entries += ":frame=pts,pts_time,best_effort_timestamp_time"
    return json.loads(subprocess.check_output(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", entries, "-of", "json", str(path)],
        timeout=15,
    ))


def geometry(stream):
    if (stream["width"], stream["height"]) != (WIDTH, HEIGHT):
        raise ValueError("Unexpected native iPhone 16 Pro Max frame dimensions")


def samples(path):
    return subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v:0",
        "-vf", f"scale={SAMPLE_WIDTH}:{SAMPLE_HEIGHT}:flags=area,format=gray",
        "-fps_mode", "passthrough", "-f", "rawvideo", "pipe:1",
    ], timeout=15)


def mean_difference(a, b):
    return statistics.mean(abs(x - y) for x, y in zip(a, b, strict=True))


def original_timeline(data, *, codec="hevc"):
    stream, = data["streams"]
    geometry(stream)
    if stream["codec_name"] != codec or Fraction(stream["time_base"]) <= 0:
        raise ValueError("Unexpected native video codec or time base")
    frames = data["frames"]
    pts = [int(frame["pts"]) for frame in frames]
    times = [Fraction(frame["pts_time"]) for frame in frames]
    if (not 2 <= len(frames) <= 600
            or any(frame["pts_time"] != frame["best_effort_timestamp_time"] for frame in frames)
            or any(a >= b for a, b in zip(pts, pts[1:]))
            or any(a >= b for a, b in zip(times, times[1:]))):
        raise ValueError("Missing or inconsistent original recording PTS")
    return stream, frames


def settings_content_edges(light, dark):
    # Keep the Settings list body and leave out system bars and bottom gestures.
    matches = []
    for y in range(28, 144):
        for x in range(8, 87):
            point = y * SAMPLE_WIDTH + x
            for stride in (1, SAMPLE_WIDTH):
                light_edge = light[point + stride] - light[point]
                dark_edge = dark[point + stride] - dark[point]
                if min(abs(light_edge), abs(dark_edge)) >= REFERENCE_EDGE:
                    matches.append((point, stride, 1 if light_edge > 0 else -1, 1 if dark_edge > 0 else -1))
    rows = {point // SAMPLE_WIDTH // 12 for point, stride, _, _ in matches if stride == SAMPLE_WIDTH}
    if len(matches) < 32 or len(rows) < 3:
        raise ValueError("Native Settings references lack shared foreground or row edges in the content area")
    return matches


def retained_settings_edges(image, matches, *, dark):
    retained = sum((image[point + stride] - image[point]) * (dark_sign if dark else light_sign) >= OBSERVED_EDGE
                   for point, stride, light_sign, dark_sign in matches)
    return retained / len(matches)


def matching_controls(raw, frames, light, dark):
    if len(light) != SAMPLE_SIZE or len(dark) != SAMPLE_SIZE:
        raise ValueError("Stock Settings screenshots are missing their control pixels")
    contrast = mean_difference(light, dark)
    if not (statistics.mean(light) > 160 and statistics.mean(dark) < 100 and contrast > 60):
        raise ValueError("The native control screenshots do not show a visible light-to-dark transition")
    if len(raw) != len(frames) * SAMPLE_SIZE:
        raise ValueError("Decoded samples and original PTS do not agree")
    content = settings_content_edges(light, dark)
    light_frame = None
    for index, frame in enumerate(frames):
        image = raw[index * SAMPLE_SIZE:(index + 1) * SAMPLE_SIZE]
        to_light, to_dark = mean_difference(image, light), mean_difference(image, dark)
        if light_frame is None and to_light <= CONTROL_ERROR and to_dark >= contrast - CONTROL_ERROR:
            retained = retained_settings_edges(image, content, dark=False)
            if retained >= EDGE_MATCH_FRACTION:
                light_frame = {"index_zero_based": index, "original_pts_seconds": frame["pts_time"],
                               "mean_luma_error": to_light, "settings_content_edge_fraction": round(retained, 4)}
        elif light_frame is not None and to_dark <= CONTROL_ERROR and to_light >= contrast - CONTROL_ERROR:
            retained = retained_settings_edges(image, content, dark=True)
            if retained >= EDGE_MATCH_FRACTION:
                return {"light": light_frame, "dark": {"index_zero_based": index,
                        "original_pts_seconds": frame["pts_time"], "mean_luma_error": to_dark,
                        "settings_content_edge_fraction": round(retained, 4)},
                        "control_endpoints_mean_luma_difference": contrast,
                        "shared_settings_content_edges": len(content)}
    raise ValueError("Original video does not contain the independent light and dark Settings control in order")


def stock_screenshot(simctl, device, name, output):
    path = output / f"settings-{name}.png"
    command([*simctl, "io", device, "screenshot", str(path)], 10)
    info, = probe(path)["streams"]
    geometry(info)
    return path


def capture(tool, simctl, device_set, device, output, evidence):
    simulator_command(evidence, "set-light-appearance", [*simctl, "ui", device, "appearance", "light"], 8)
    with simulator_stage(evidence, "launch-stock-settings", 15):
        receipt = command([*simctl, "launch", device, "com.apple.Preferences"], 15)
        (output / "settings-launch.txt").write_text(receipt + "\n")
        if re.fullmatch(r"com\.apple\.Preferences:\s*[1-9][0-9]*", receipt) is None:
            raise ValueError("Could not verify the stock Settings launch")
    time.sleep(1)
    with simulator_stage(evidence, "capture-light-settings"):
        light = stock_screenshot(simctl, device, "light", output)
    raw = output / "core-simulator-original.mov"
    log = output / "recorder.log"
    with log.open("wb") as file:
        with simulator_stage(evidence, "launch-recorder"):
            recorder = subprocess.Popen([str(tool), "record", str(raw), "--set", str(device_set), "--udid", device,
                                         "--encoding", "hevc", "--fps", "0", "--scale", "1", "--duration", "12"],
                                        stdout=file, stderr=subprocess.STDOUT)
        try:
            with simulator_stage(evidence, "wait-for-recorder-playing", 12):
                until = time.monotonic() + 12
                while recorder.poll() is None and time.monotonic() < until:
                    if "Going into PLAYING state." in log.read_text(errors="replace"):
                        break
                    time.sleep(0.1)
                else:
                    raise ValueError("Verified recorder never reported PLAYING")
            time.sleep(0.6)
            simulator_command(evidence, "set-dark-appearance", [*simctl, "ui", device, "appearance", "dark"], 6)
            time.sleep(1)
            with simulator_stage(evidence, "capture-dark-settings"):
                dark = stock_screenshot(simctl, device, "dark", output)
            with simulator_stage(evidence, "finalize-recorder", 20):
                status = recorder.wait(timeout=20)
                if status != 0:
                    raise ValueError(f"Original recorder stopped unsuccessfully (exit {status})")
        finally:
            try:
                if recorder.poll() is None:
                    recorder.terminate()
                    try:
                        recorder.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        recorder.kill()
                        recorder.wait(timeout=3)
            except (OSError, subprocess.SubprocessError) as error:
                evidence.setdefault("cleanup", []).append(f"recorder: {error}")
                evidence["recorder_cleanup_failed"] = True
    with simulator_stage(evidence, "verify-original-video-and-settings"):
        metadata = probe(raw, frames=True)
        (output / "original-pts.json").write_text(json.dumps(metadata, indent=2) + "\n")
        stream, original = original_timeline(metadata)
        matches = matching_controls(samples(raw), original, samples(light), samples(dark))
        with raw.open("rb") as file:
            sha = file_digest(file, "sha256").hexdigest()
    return {"video_sha256": sha, "original_frame_count": len(original), "time_base": stream["time_base"],
            "stock_control": matches}


def inventory_ids(devices):
    if not isinstance(devices, dict) or not all(isinstance(rows, list) for rows in devices.values()):
        raise ValueError("Invalid CoreSimulator device inventory")
    ids = [row["udid"] for rows in devices.values() for row in rows]
    if not all(isinstance(udid, str) and UDID.fullmatch(udid) for udid in ids):
        raise ValueError("Invalid UUID in CoreSimulator device inventory")
    return [udid.casefold() for udid in ids]


def release_owned_device(simctl, device, evidence, standard_set):
    clean = True
    for action in ("shutdown", "delete"):
        try:
            simulator_command(evidence, f"cleanup-{action}-owned-device", [*simctl, action, device], 30)
        except (OSError, subprocess.SubprocessError) as error:
            evidence.setdefault("cleanup", []).append(f"{action}: {error}")
            clean = False
    if not clean:
        return False
    try:
        with simulator_stage(evidence, "verify-owned-device-deleted", 20):
            raw = command([*simctl, "list", "devices", "-j"], 20)
            devices = json.loads(raw)["devices"]
            if standard_set:
                if device.casefold() in inventory_ids(devices):
                    raise ValueError("Standard DeviceSet still contains the owned device after deletion")
            elif not isinstance(devices, dict) or any(devices.values()):
                raise ValueError("Private DeviceSet still has devices after deletion")
    except (OSError, TypeError, ValueError, KeyError, subprocess.SubprocessError) as error:
        evidence.setdefault("cleanup", []).append(f"verify delete: {error}")
        return False
    return True


def preflight(official_archive, output, evidence, standard_set=False):
    if standard_set and (os.environ.get("GITHUB_ACTIONS") != "true"
                         or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted"):
        raise ValueError("The standard DeviceSet probe requires a disposable GitHub-hosted runner")
    evidence["device_set_scope"] = "standard-owned-device" if standard_set else "private"
    with official_archive.open("rb") as source:
        if file_digest(source, "sha256").hexdigest() != ARCHIVE_SHA:
            raise ValueError("Official idb v1.8.0 archive SHA-256 differs")
        source.seek(0)
        with tarfile.open(fileobj=source, mode="r:gz") as archive:
            with archive.extractfile("./sim-video") as binary:
                check_binary(binary)
            if platform.system() != "Darwin" or platform.machine() != "arm64" or int(platform.mac_ver()[0].split(".")[0]) < 15:
                raise ValueError("This preflight requires macOS 15+ arm64")
            version = command(["xcrun", "xcodebuild", "-version"], 12)
            if re.match(r"Xcode 26\.2(?:\.0)?\n", version) is None:
                raise ValueError("This preflight requires Xcode 26.2 and the matching installed simulator runtime")
            evidence.update(xcode=version, runtime=RUNTIME, device_type=DEVICE_TYPE)
            root = Path(mkdtemp(prefix="nsh-simvideo-preflight-"))
            safe_to_remove = True
            try:
                tool_dir = root / "official-idb"
                tool_dir.mkdir()
                archive.extractall(tool_dir, filter="data")
                tool = tool_dir / "sim-video"
                with tool.open("rb") as binary:
                    check_binary(binary)
                simctl = ["xcrun", "simctl"]
                if standard_set:
                    # Pinned idb requires --set even for CoreSimulator's documented standard path.
                    device_set = Path.home() / "Library/Developer/CoreSimulator/Devices"
                else:
                    device_set = root / "devices"
                    device_set.mkdir()
                    simctl.extend(("--set", str(device_set)))
                # Installed runtimes belong to Xcode/CoreSimulator, outside the private device inventory.
                raw = simulator_command(evidence, "discover-installed-runtimes",
                                        ["xcrun", "simctl", "list", "runtimes", "-j"], 60)
                (output / "runtimes.json").write_text(raw + "\n")
                installed = json.loads(raw)["runtimes"]
                if sum(item["identifier"] == RUNTIME and item["isAvailable"] for item in installed) != 1:
                    raise ValueError("The fixed iOS 26.2 runtime is not available")
                if standard_set:
                    raw = simulator_command(evidence, "list-standard-devices-before", [*simctl, "list", "devices", "-j"], 30)
                    (output / "standard-devices-before.json").write_text(raw + "\n")
                    existing_ids = set(inventory_ids(json.loads(raw)["devices"]))
                # A timed-out create can already have created a device the runner still owns.
                safe_to_remove = False
                device = simulator_command(evidence, "create-owned-device" if standard_set else "create-private-device",
                                           [*simctl, "create", "NSH Recorder Preflight", DEVICE_TYPE, RUNTIME], 60)
                if UDID.fullmatch(device) is None:
                    raise ValueError("Simulator create did not return a device UUID")
                if standard_set:
                    if device.casefold() in existing_ids:
                        raise ValueError("Refusing to use a simulator UUID already in the standard DeviceSet before create")
                    raw = simulator_command(evidence, "list-standard-devices-after", [*simctl, "list", "devices", "-j"], 30)
                    (output / "standard-devices-after.json").write_text(raw + "\n")
                    devices = json.loads(raw)["devices"]
                    if (inventory_ids(devices).count(device.casefold()) != 1
                            or not any(item["udid"].casefold() == device.casefold() and item["deviceTypeIdentifier"] == DEVICE_TYPE
                                       and item["isAvailable"] for item in devices.get(RUNTIME, []))):
                        raise ValueError("Standard DeviceSet did not confirm the newly created pinned device")
                    directory = device_set / device
                    if directory.is_symlink() or not (directory / "device.plist").is_file():
                        raise ValueError("Fresh device is missing from the documented standard DeviceSet path used by idb")
                    evidence["recorder_device_set"] = str(device_set)
                evidence["simulator_udid"] = device
                try:
                    if not standard_set:
                        raw = simulator_command(evidence, "list-private-devices", [*simctl, "list", "devices", "-j"], 20)
                        (output / "private-devices.json").write_text(raw + "\n")
                        devices = json.loads(raw)["devices"]
                        if (sum(map(len, devices.values())) != 1
                                or not any(item["udid"] == device and item["deviceTypeIdentifier"] == DEVICE_TYPE
                                           and item["isAvailable"] for item in devices.get(RUNTIME, []))):
                            raise ValueError("Private DeviceSet does not contain exactly the fresh pinned iPhone simulator")
                    simulator_command(evidence, "boot-owned-device" if standard_set else "boot-private-device",
                                      [*simctl, "boot", device], 40)
                    boot = simulator_command(evidence, "wait-for-owned-boot" if standard_set else "wait-for-private-boot",
                                             [*simctl, "bootstatus", device, "-b"], 150)
                    (output / "boot.log").write_text(boot + "\n")
                    return capture(tool, simctl, device_set, device, output, evidence)
                finally:
                    released = release_owned_device(simctl, device, evidence, standard_set)
                    safe_to_remove = released and not evidence.get("recorder_cleanup_failed")
            finally:
                if safe_to_remove:
                    try:
                        rmtree(root)
                    except OSError as error:
                        evidence.setdefault("cleanup", []).append(f"remove scratch: {error}")
                        safe_to_remove = False
                # Leave a live or uncertain owned simulator to ephemeral runner teardown.
                if not safe_to_remove:
                    evidence["retained_scratch" if standard_set else "retained_private_scratch"] = str(root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--standard-device-set", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    evidence = {"status": "unverified", "scope": "stock CoreSimulator recorder capability only",
                "source": command(["git", "rev-parse", "HEAD"], 5),
                "official_idb_archive_sha256": ARCHIVE_SHA, "sim_video_binary_sha256": BINARY_SHA,
                "pts_clock": "recorder host monotonic media PTS", "compositor_pts": "unavailable"}
    try:
        evidence.update(preflight(args.archive, args.output.resolve(), evidence, args.standard_device_set))
        evidence["status"] = "stock-control-observed"
    except (OSError, ValueError, TypeError, KeyError, struct.error, tarfile.TarError, subprocess.SubprocessError) as error:
        evidence["reason"] = str(error)
        if getattr(error, "output", None):
            evidence["command_output_tail"] = error.output.decode(errors="replace")[-2000:]
    (args.output / "preflight.json").write_text(json.dumps(evidence, indent=2) + "\n")
    print(json.dumps(evidence, indent=2))
    return int(evidence["status"] != "stock-control-observed")


if __name__ == "__main__":
    sys.exit(main())
