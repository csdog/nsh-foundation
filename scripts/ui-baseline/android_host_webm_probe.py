"""Capture the stock Android window through the emulator's host console."""

import argparse
import csv
from fractions import Fraction
import hashlib
import json
from math import isfinite
import os
from pathlib import Path
import re
from statistics import median
import struct
import subprocess
import time

from android_input_snapshot import MANAGED


GEOMETRY = (1080, 2400)
BOOT_PATH = "/proc/sys/kernel/random/boot_id"
BOOT_ID = re.compile(rb"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\n")
PNG_HEADER = b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR"
SIGNIFICANT_LUMA_CHANGE = 2.0
LUMA_KEY = "lavfi.signalstats.YDIF="
GPU_MODES = ("swiftshader_indirect", "lavapipe")
SETTINGS = "com.android.settings"
HOME = "com.google.android.apps.nexuslauncher"
SDK_SETUP = "com.google.android.googlesdksetup"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def managed_process(pid_file, gpu):
    pid, started = pid_file.read_text().split()
    require(pid.isdecimal() and int(pid) > 1 and started.isdecimal(), "Invalid managed emulator PID receipt")
    proc = Path("/proc") / pid
    fields = (proc / "stat").read_text().rsplit(")", 1)[1].split()
    args = (proc / "cmdline").read_bytes().rstrip(b"\0").split(b"\0")
    require(fields[0] != "Z" and fields[19] == started and b"-no-window" in args, "Managed headless emulator is not live")
    for flag, value in ((b"-avd", b"nsh-baseline"), (b"-port", b"5554"), (b"-gpu", gpu.encode())):
        require(flag in args and args[args.index(flag) + 1:][:1] == [value], "Unexpected managed emulator arguments")
    return {"pid": int(pid), "started": int(started), "argv": [arg.decode() for arg in args]}


def renderer_receipt(log, gpu):
    fields = {
        "build": r"Android emulator version (\S+ \(build_id \d+\))",
        "backend": r"Graphics backend: (\S+)",
        "modes": r"vulkan_mode_selected:(\S+ gles_mode_selected:\S+)",
        "icd": r"ICD set to '([^']+)'",
        "icd_file": r"Setting ICD filenames for the loader = ([^\r\n]+)",
        "vulkan": r"Selecting Vulkan device: ([^\r\n]+)",
        "gles": r"Graphics Adapter (?!Vendor )([^\r\n]+)",
        "gles_api": r"Graphics API Version ([^\r\n]+)",
        "display": r"Setting display: 0 configuration to: ([^\r\n]+)",
    }
    result = {}
    for field, pattern in fields.items():
        values = {value.strip() for value in re.findall(pattern, log)}
        require(len(values) == 1, f"Missing or ambiguous active emulator {field} receipt")
        result[field] = values.pop()
    require(result["build"] == "37.3.10.0 (build_id 16970787)" and result["backend"] == "gfxstream"
            and result["display"] == "1080x2400, dpi: 420x420", "Unexpected emulator build or physical display")
    result["vulkan_mode"], result["gles_mode"] = result["modes"].split(" gles_mode_selected:")
    if gpu == "lavapipe":
        require(result["icd"] == result["vulkan_mode"] == "lavapipe" and result["gles_mode"] == "swangle"
                and Path(result["icd_file"]).name == "lvp_icd.json"
                and re.fullmatch(r"llvmpipe \(LLVM 21\.1\.8, \d+ bits\), Version: 1\.4\.363", result["vulkan"])
                and all(driver in result["gles"] for driver in
                        ("ANGLE", "Vulkan 1.2.0 (SwiftShader Device (Subzero)", "SwiftShader driver-5.0.0")),
                "Expected host Lavapipe Vulkan and ANGLE/SwiftShader GLES")
    else:
        require(result["icd"] == result["vulkan_mode"] == result["gles_mode"] == "swiftshader"
                and Path(result["icd_file"]).name == "vk_swiftshader_icd.json"
                and all("swiftshader" in result[field].lower() for field in ("vulkan", "gles")),
                "Stock SwiftShader Vulkan or GLES is unverified")
    return result


def owned_setup_paths(pid_file, renderer_log):
    runner_temp = Path(os.environ["RUNNER_TEMP"]).resolve()
    expected = (runner_temp / "nsh-emulator.pid", runner_temp / "nsh-emulator.log", runner_temp / "nsh-avd")
    actual = (pid_file.resolve(), renderer_log.resolve(), Path(os.environ["ANDROID_AVD_HOME"]).resolve())
    require(actual == expected and os.environ.get("GITHUB_ACTIONS") == "true",
            "SDK setup skip requires the workflow-owned disposable AVD")


def skip_sdk_setup(adb):
    require(adb("setup-shell-uid", "shell", "-T", "id", "-u") == b"2000\n",
            "Expected ordinary Android shell UID before SDK setup skip")
    package = f"package:{SDK_SETUP}".encode()
    args = ("shell", "-T", "cmd", "package", "list", "packages", "-s", "--user", "0")
    require(adb("setup-system-package", *args, SDK_SETUP).splitlines() == [package],
            "Expected the exact preinstalled Google SDK Setup package")
    result = adb("setup-disable", "shell", "-T", "pm", "disable-user", "--user", "0", SDK_SETUP)
    require(result.splitlines() == [f"Package {SDK_SETUP} new state: disabled-user".encode()],
            "Google SDK Setup did not confirm disabled-user")
    require(adb("setup-disabled-package", *args, "-d", SDK_SETUP).splitlines() == [package],
            "Google SDK Setup remains enabled")


def luma_deltas(log):
    values = [float(line.removeprefix(LUMA_KEY)) for line in log.splitlines() if line.startswith(LUMA_KEY)]
    require(all(isfinite(value) and value >= 0 for value in values), "Invalid decoded frame luma delta")
    return values


def analyze(output, run):
    video = output / "original.webm"
    require(video.is_file() and not video.is_symlink(), "Host console did not write the expected WebM")
    size = video.stat().st_size
    with video.open("rb") as source:
        require(b"\x42\x82\x84webm" in source.read(64), "Missing original WebM document header")
        source.seek(0)
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    probe = run("ffprobe", "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=codec_name,width,height,time_base:format=format_name,duration:frame=pts,width,height",
                "-of", "json", str(video), timeout=15)
    meta = json.loads(probe)
    stream, = meta["streams"]
    require((stream["width"], stream["height"]) == GEOMETRY and stream["codec_name"] in ("vp8", "vp9", "av1"),
            "Host encoder output is not the full native 1080x2400 WebM")
    duration = float(meta["format"]["duration"])
    time_base = Fraction(stream["time_base"])
    require("webm" in meta["format"]["format_name"].split(",") and isfinite(duration) and duration > 0 and time_base > 0,
            "Host WebM duration is unavailable after an explicit stop")
    samples = meta["frames"]
    pts = [sample["pts"] for sample in samples]
    require(len(pts) >= 2 and all(a < b for a, b in zip(pts, pts[1:]))
            and all((sample["width"], sample["height"]) == GEOMETRY for sample in samples),
            "Original frames lack strictly ordered native-size PTS")

    # Decode every original frame once for exact pixel hashes and mean luma differences.
    # Both measurements use the full frame and leave the original WebM untouched.
    run("ffmpeg", "ffmpeg", "-v", "error", "-xerror", "-noautorotate", "-i", str(video), "-map", "0:v:0",
        "-vf", "signalstats,metadata=print:key=lavfi.signalstats.YDIF:file=decoded-luma.log",
        "-fps_mode", "passthrough", "-f", "framemd5", "decoded-frames.md5", timeout=30)
    hashes = [line.rsplit(",", 1)[1].strip() for line in (output / "decoded-frames.md5").read_text().splitlines()
              if line and not line.startswith("#")]
    luma = luma_deltas((output / "decoded-luma.log").read_text())
    require(len(hashes) == len(luma) == len(pts), "Original PTS and one-to-one decoded frame counts disagree")
    with (output / "frames.csv").open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(("original_pts", "time_base", "decoded_md5", "mean_luma_delta", "change_from_previous"))
        classifications = []
        for index, timestamp in enumerate(pts):
            if index == 0:
                change = "first"
            elif hashes[index] == hashes[index - 1]:
                change = "exact-repeat"
            elif luma[index] >= SIGNIFICANT_LUMA_CHANGE:
                change = "substantial"
            else:
                change = "small"
            classifications.append(change)
            writer.writerow((timestamp, stream["time_base"], hashes[index], luma[index], change))
    with video.open("rb") as source:
        require(hashlib.file_digest(source, "sha256").hexdigest() == digest, "Host WebM changed after explicit stop")
    gaps = [b - a for a, b in zip(pts, pts[1:])]
    milliseconds = float(time_base * 1000)
    return {"width": stream["width"], "height": stream["height"], "codec": stream["codec_name"],
            "duration": meta["format"]["duration"], "time_base": stream["time_base"], "original_sha256": digest,
            "bytes": size, "frames": len(pts),
            "largest_pts_gap_ms": milliseconds * max(gaps), "median_pts_gap_ms": milliseconds * median(gaps),
            "exact_repeats": classifications.count("exact-repeat"), "small_changes": classifications.count("small"),
            "substantial_changes": classifications.count("substantial"),
            "substantial_mean_luma_threshold": SIGNIFICANT_LUMA_CHANGE}


def probe(output, pid_file, source_sha, gpu=GPU_MODES[0], renderer_log=None):
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    report = {"source_sha": source_sha, "status": "unverified", "commands": {}}

    def run(name, *command, timeout=3, stdout_suffix="stdout"):
        started = time.monotonic_ns()
        try:
            proc = subprocess.run(command, cwd=output, capture_output=True, timeout=timeout)
            code, stdout, stderr = proc.returncode, proc.stdout, proc.stderr
        except subprocess.TimeoutExpired as error:
            code, stdout, stderr = None, error.stdout or b"", error.stderr or b""
        report["commands"][name] = {"argv": command, "returncode": code, "started_monotonic_ns": started,
                                    "elapsed_ns": time.monotonic_ns() - started}
        (output / f"{name}.{stdout_suffix}").write_bytes(stdout)
        (output / f"{name}.stderr").write_bytes(stderr)
        require(code == 0, f"{name} failed or timed out. See original command receipts.")
        return stdout

    def adb(name, *command, **kw):
        return run(name, *MANAGED, *command, **kw)

    def console(name, *args, **kw):
        lines = adb(name, "emu", *args, **kw).splitlines()
        require(lines and lines[-1] == b"OK" and not any(line.startswith(b"KO:") for line in lines),
                f"Unverified emulator console reply at {name}")
        return lines[:-1]

    def screenshot(name):
        data = adb(name, "exec-out", "screencap", "-p", timeout=5, stdout_suffix="png")
        require(data.startswith(PNG_HEADER) and len(data) >= 24 and struct.unpack(">II", data[16:24]) == GEOMETRY,
                "Guest display screenshot is not a native 1080x2400 PNG")
        return hashlib.sha256(data).hexdigest()

    def focused(name, package, *, settle=False):
        attempts = 4 if settle and renderer_log is not None else 1
        for index in range(attempts):
            raw = adb(name if index == 0 else f"{name}-{index + 1}", "shell", "-T",
                      "dumpsys", "-T", "1200", "window", "displays")
            current = re.findall(rb"(?m)^ *mCurrentFocus=Window\{[a-f0-9]+ u0 ([^/ }]+)/", raw)
            app = re.findall(rb"(?m)^ *mFocusedApp=ActivityRecord\{[a-f0-9]+ u0 ([^/ }]+)/", raw)
            if current == [package.encode()] and (renderer_log is None or app == current):
                return
            if index + 1 < attempts:
                time.sleep(0.25)
        raise ValueError(f"Expected visible stock {package} window at {name}")

    try:
        report["emulator"] = managed_process(pid_file, gpu)
        if renderer_log is not None:
            owned_setup_paths(pid_file, renderer_log)
            report["renderer"] = renderer_receipt(renderer_log.read_text(errors="replace"), gpu)
            require("-wipe-data" in report["emulator"]["argv"], "Renderer comparison requires a fresh AVD data partition")
        require(console("avd", "avd", "name") == [b"nsh-baseline"], "Unexpected managed AVD")
        require(adb("sdk", "shell", "getprop", "ro.build.version.sdk") == b"35\n", "Expected Android API 35")
        boot = adb("boot", "shell", "cat", BOOT_PATH)
        require(BOOT_ID.fullmatch(boot), "Missing Android boot ID")
        report["boot_id"] = boot.decode().strip()
        if renderer_log is not None:
            fingerprint = adb("fingerprint", "shell", "getprop", "ro.build.fingerprint").decode().strip()
            cpus = adb("cpus", "shell", "cat", "/sys/devices/system/cpu/online")
            require(fingerprint and cpus == b"0-3\n", "Missing Android build fingerprint or four online guest CPUs")
            report["android_fingerprint"] = fingerprint
            report["guest_online_cpus"] = cpus.decode().strip()
        help_lines = console("console-help", "help", "screenrecord", "start")
        help_text = b"\n".join(help_lines)
        require(all(flag in help_text for flag in (b"--size", b"--fps", b"--time-limit", b".webm")),
                "Installed emulator console does not advertise the exact native-size recording options")
        video = output / "original.webm"
        require(re.fullmatch(r"/[A-Za-z0-9._/-]+\.webm", str(video)), "Console output path must be absolute and space-free")
        if renderer_log is not None:
            require(managed_process(pid_file, gpu) == report["emulator"]
                    and adb("before-setup-boot", "shell", "cat", BOOT_PATH) == boot,
                    "Managed emulator or Android boot changed before SDK setup skip")
            skip_sdk_setup(adb)
            report["sdk_setup"] = "disabled-user"
            adb("setup-home", "shell", "input", "keyevent", "KEYCODE_HOME")
            focused("setup-home-focus", HOME, settle=True)
        # Finish the cold launch before opening the timed recording.
        warm = adb("warm-settings", "shell", "am", "start", "-W", "-a", "android.settings.SETTINGS",
                   "-p", SETTINGS, timeout=20).splitlines()
        require(b"Status: ok" in warm and any(line.startswith(f"Activity: {SETTINGS}/".encode()) for line in warm),
                "Android did not confirm the stock Settings warm-up")
        focused("warm-settings-focus", SETTINGS, settle=True)
        adb("home", "shell", "input", "keyevent", "KEYCODE_HOME")
        time.sleep(1)
        focused("before-focus", HOME, settle=True)
        report["before_png_sha256"] = screenshot("before")
        require(not console("start", "screenrecord", "start", "--size", "1080x2400",
                            "--fps", "60", "--time-limit", "12", str(video), timeout=8),
                "Unexpected recorder start response")
        try:
            time.sleep(1)
            adb("settings", "shell", "am", "start", "-a", "android.settings.SETTINGS", "-p", SETTINGS, timeout=5)
            time.sleep(2)
            focused("after-focus", SETTINGS)
        except (OSError, ValueError) as error:
            report["activity_failure"] = str(error)
        finally:
            stopped = console("stop", "screenrecord", "stop", timeout=10)
            require(not stopped, "Host recorder was already stopped or did not acknowledge explicit finalization")
        report["finalization_confirmed"] = True
        try:
            require(managed_process(pid_file, gpu) == report["emulator"]
                    and adb("after-boot", "shell", "cat", BOOT_PATH) == boot, "Managed emulator or Android boot changed")
            report["after_png_sha256"] = screenshot("after")
        finally:
            report["video"] = analyze(output, run)
        require(report["after_png_sha256"] != report["before_png_sha256"], "Stock display did not change")
        require(report["video"]["substantial_changes"] > 0, "No substantial full-frame luma change in the original video")
        if "activity_failure" in report:
            report["reason"] = report["activity_failure"]
        else:
            report["status"] = "host-webm-capability-verified"
    except (KeyError, OSError, ValueError, ZeroDivisionError) as error:
        report["reason"] = report.get("activity_failure", str(error))
        if report["reason"] != str(error):
            report["additional_failure"] = str(error)
    finally:
        (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pid-file", type=Path, required=True)
    parser.add_argument("--source-sha", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--gpu", choices=GPU_MODES, default=GPU_MODES[0])
    parser.add_argument("--renderer-log", type=Path)
    args = parser.parse_args()
    report = probe(args.output, args.pid_file, args.source_sha, args.gpu, args.renderer_log)
    if report["status"] != "host-webm-capability-verified":
        raise SystemExit(report["reason"])
    print("The managed headless emulator saved a native-size host WebM with original PTS and visible changes.")


if __name__ == "__main__":
    main()
