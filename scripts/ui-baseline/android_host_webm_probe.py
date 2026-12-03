"""Capture the stock Android window through the emulator's host console."""

import argparse
import csv
from fractions import Fraction
import hashlib
import json
from math import isfinite
from pathlib import Path
import re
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


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def managed_process(pid_file):
    pid, started = pid_file.read_text().split()
    require(pid.isdecimal() and int(pid) > 1 and started.isdecimal(), "Invalid managed emulator PID receipt")
    proc = Path("/proc") / pid
    fields = (proc / "stat").read_text().rsplit(")", 1)[1].split()
    args = (proc / "cmdline").read_bytes().rstrip(b"\0").split(b"\0")
    require(fields[0] != "Z" and fields[19] == started and b"-no-window" in args, "Managed headless emulator is not live")
    for flag, value in ((b"-avd", b"nsh-baseline"), (b"-port", b"5554"), (b"-gpu", b"swiftshader_indirect")):
        require(flag in args and args[args.index(flag) + 1:][:1] == [value], "Unexpected managed emulator arguments")
    return {"pid": int(pid), "started": int(started), "argv": [arg.decode() for arg in args]}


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
    return {"width": stream["width"], "height": stream["height"], "codec": stream["codec_name"],
            "duration": meta["format"]["duration"], "time_base": stream["time_base"], "original_sha256": digest,
            "bytes": size, "frames": len(pts),
            "largest_pts_gap_ms": float(1000 * time_base * max(b - a for a, b in zip(pts, pts[1:]))),
            "exact_repeats": classifications.count("exact-repeat"), "small_changes": classifications.count("small"),
            "substantial_changes": classifications.count("substantial"),
            "substantial_mean_luma_threshold": SIGNIFICANT_LUMA_CHANGE}


def probe(output, pid_file, source_sha):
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

    try:
        report["emulator"] = managed_process(pid_file)
        require(console("avd", "avd", "name") == [b"nsh-baseline"], "Unexpected managed AVD")
        require(adb("sdk", "shell", "getprop", "ro.build.version.sdk") == b"35\n", "Expected Android API 35")
        boot = adb("boot", "shell", "cat", BOOT_PATH)
        require(BOOT_ID.fullmatch(boot), "Missing Android boot ID")
        help_lines = console("console-help", "help", "screenrecord", "start")
        help_text = b"\n".join(help_lines)
        require(all(flag in help_text for flag in (b"--size", b"--fps", b"--time-limit", b".webm")),
                "Installed emulator console does not advertise the exact native-size recording options")
        video = output / "original.webm"
        require(re.fullmatch(r"/[A-Za-z0-9._/-]+\.webm", str(video)), "Console output path must be absolute and space-free")
        adb("home", "shell", "input", "keyevent", "KEYCODE_HOME")
        time.sleep(0.8)
        report["before_png_sha256"] = screenshot("before")
        require(not console("start", "screenrecord", "start", "--size", "1080x2400",
                            "--fps", "60", "--time-limit", "12", str(video), timeout=8),
                "Unexpected recorder start response")
        try:
            time.sleep(1)
            activity = adb("settings", "shell", "am", "start", "-W", "-a", "android.settings.SETTINGS",
                           "-p", "com.android.settings", timeout=5)
            require(b"Status: ok" in activity.splitlines()
                    and any(line.startswith(b"Activity: com.android.settings/") for line in activity.splitlines()),
                    "Android did not confirm the stock Settings activity")
            time.sleep(1)
        except (OSError, ValueError) as error:
            report["activity_failure"] = str(error)
        finally:
            stopped = console("stop", "screenrecord", "stop", timeout=10)
            require(not stopped, "Host recorder was already stopped or did not acknowledge explicit finalization")
        report["finalization_confirmed"] = True
        report["video"] = analyze(output, run)
        require(managed_process(pid_file) == report["emulator"]
                and adb("after-boot", "shell", "cat", BOOT_PATH) == boot, "Managed emulator or Android boot changed")
        report["after_png_sha256"] = screenshot("after")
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
    args = parser.parse_args()
    report = probe(args.output, args.pid_file, args.source_sha)
    if report["status"] != "host-webm-capability-verified":
        raise SystemExit(report["reason"])
    print("The managed headless emulator saved a native-size host WebM with original PTS and visible changes.")


if __name__ == "__main__":
    main()
