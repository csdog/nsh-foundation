"""Compile the full recorder and check its existing screen-recording permission."""

from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
from tempfile import TemporaryDirectory


def run(command, seconds):
    return subprocess.run(command, capture_output=True, text=True, timeout=seconds, check=False)


def version(command):
    completed = run(command, 10)
    if completed.returncode != 0 or not completed.stdout.strip():
        raise RuntimeError(f"Could not establish {command[-1]} toolchain facts")
    return completed.stdout.strip()


def inspect(output, source_sha, calibrate=False):
    source = Path(__file__).with_name("CaptureSimulator.swift")
    receipt = {
        "scope": "existing-permission-only",
        "source_sha": source_sha,
        "swift_source_sha256": sha256(source.read_bytes()).hexdigest(),
        "status": "error",
        "recorded_frames": 0,
    }
    try:
        system, arch = platform.system(), platform.machine()
        receipt.update(system=system, architecture=arch)
        if system != "Darwin" or arch not in ("arm64", "x86_64"):
            raise RuntimeError("Expected a stock macOS host")
        receipt["macos"] = version(["/usr/bin/sw_vers", "-productVersion"])
        if not receipt["macos"].startswith("15."):
            raise RuntimeError("Expected macOS 15")
        receipt["xcode"] = version(["/usr/bin/xcodebuild", "-version"])
        receipt["swift"] = version(["/usr/bin/xcrun", "swiftc", "--version"])
        receipt["macos_sdk"] = version(["/usr/bin/xcrun", "--sdk", "macosx", "--show-sdk-version"])
        with TemporaryDirectory(prefix="ios-sck-build-") as temporary:
            binary = Path(temporary, "capture-simulator")
            command = ["/usr/bin/xcrun", "swiftc", "-swift-version", "5", "-parse-as-library", "-O",
                       "-target", f"{arch}-apple-macos15.0", str(source)]
            for framework in ("AppKit", "CoreGraphics", "CoreMedia", "CoreVideo", "CryptoKit", "ScreenCaptureKit"):
                command.extend(["-framework", framework])
            compiled = run(command + ["-o", str(binary)], 120)
            (output / "compile.log").write_text(compiled.stdout + compiled.stderr)
            receipt["compile_exit"] = compiled.returncode
            if compiled.returncode != 0 or not binary.is_file():
                raise RuntimeError("Recorder compile failed")
            receipt["binary_sha256"] = sha256(binary.read_bytes()).hexdigest()
            result = run([str(binary), "--preflight-only"], 10)
            receipt["preflight_exit"] = result.returncode
            if (result.returncode, result.stdout) == (0, "granted\n"):
                receipt["status"] = "existing-permission-granted"
                if calibrate:
                    completed = run([sys.executable, "-B", str(source.with_name("calibrate.py")),
                                     str(output / "calibration"), str(binary)], 305)
                    (output / "calibration.log").write_text(completed.stdout + completed.stderr)
                    receipt["calibration_exit"] = completed.returncode
            elif (result.returncode, result.stdout) == (3, "denied\n"):
                receipt["status"] = "existing-permission-denied"
            else:
                raise RuntimeError("Recorder did not return an exact preflight result")
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
        receipt["error"] = error.__class__.__name__
        if isinstance(error, RuntimeError):
            receipt["detail"] = str(error)
    serialized = json.dumps(receipt, indent=2, sort_keys=True) + "\n"
    (output / "preflight.json").write_text(serialized)
    print(serialized, end="")
    return 1 if receipt["status"] == "error" or (
        calibrate and (receipt["status"] != "existing-permission-granted" or receipt["calibration_exit"] != 0)
    ) else 0


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[3:] not in ([], ["--calibrate"]):
        sys.exit("Use OUTPUT_DIR SOURCE_SHA [--calibrate]")
    output = Path(sys.argv[1])
    source_sha = sys.argv[2]
    if not re.fullmatch(r"[0-9a-f]{40}", source_sha):
        sys.exit("Provide the dispatched source commit")
    os.umask(0o077)
    output.mkdir()
    sys.exit(inspect(output, source_sha, sys.argv[3:] == ["--calibrate"]))
