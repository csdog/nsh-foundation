"""Probe the managed stock Android shell without building or launching an app."""

import argparse
import json
from pathlib import Path
import re
import subprocess

from android_input_snapshot import MANAGED, PREFIX, read_complete_input_dump


def probe(output: Path, source_sha: str):
    output.mkdir(parents=True, exist_ok=False)
    report = {"source_sha": source_sha, "status": "unverified", "commands": {}}

    def adb(name, *args, timeout=2):
        command = [*MANAGED, *args]
        details = {"argv": command}
        report["commands"][name] = details
        try:
            result = subprocess.run(command, capture_output=True, timeout=timeout)
            code, stdout, stderr = result.returncode, result.stdout, result.stderr
        except subprocess.TimeoutExpired as error:
            details["error"] = "host timeout"
            code, stdout, stderr = None, error.stdout or b"", error.stderr or b""
        except OSError as error:
            details["error"] = str(error)
            code, stdout, stderr = None, b"", b""
        details.update(returncode=code, stdout_bytes=len(stdout), stderr_bytes=len(stderr))
        (output / f"{name}.stdout").write_bytes(stdout)
        (output / f"{name}.stderr").write_bytes(stderr)
        return code, stdout, stderr

    def require(condition, message):
        if not condition:
            raise ValueError(message)

    def dump_complete(path):
        try:
            read_complete_input_dump(path)
        except (OSError, ValueError):
            return False
        return True

    boot_path = "/proc/sys/kernel/random/boot_id"
    try:
        require(adb("device-state", "get-state")[:2] == (0, b"device\n"), "Managed emulator not online")
        code, avd, _ = adb("avd", "emu", "avd", "name")
        require(code == 0 and avd.splitlines() == [b"nsh-baseline", b"OK"], "Unexpected AVD")
        require(adb("sdk", "shell", "getprop", "ro.build.version.sdk")[:2] == (0, b"35\n"), "Expected Android API 35")
        require(adb("emulator", "shell", "getprop", "ro.kernel.qemu")[:2] == (0, b"1\n"), "Expected emulator")
        require(adb("cpus", "shell", "cat", "/sys/devices/system/cpu/online")[:2] == (0, b"0-3\n"), "Expected four online guest CPUs")
        require(adb("shell-uid", "shell", "id", "-u")[:2] == (0, b"2000\n"), "Expected Android shell UID")
        boot_code, boot_id, _ = adb("boot-id", "shell", "cat", boot_path)
        require(boot_code == 0 and re.fullmatch(rb"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\n", boot_id),
                "Expected a valid managed guest boot ID")

        shell_uid = adb("no-pty-uid", "shell", "-T", "id", "-u")
        framing = adb("shell-v2", "shell", "-T",
                      r'printf "nsh-shell-stdout\n"; printf "nsh-shell-stderr\n" >&2; exit 23')
        adb("guest-temp-environment", "shell", "-T",
            "id; id -Z; command -v mktemp; ls -ldZ /data/local/tmp; test -w /data/local/tmp")
        direct = adb("direct-input", "shell", "dumpsys", "input")
        bounded = adb("bounded-input", "shell", "-T", "dumpsys", "-T", "1200", "input", timeout=3)
        report["direct_input_complete"] = direct[0] == 0 and dump_complete(output / "direct-input.stdout")
        report["bounded_input_complete"] = bounded[0] == 0 and dump_complete(output / "bounded-input.stdout")

        require(shell_uid[:2] == (0, b"2000\n"), "Non-PTY shell UID is unverified")
        require(framing == (23, b"nsh-shell-stdout\n", b"nsh-shell-stderr\n"), "ADB shell-v2 framing is unverified")
        require(adb("before-lease-boot", "shell", "-T", "cat", boot_path)[:2] == (0, boot_id),
                "Guest boot changed or is unverified before allocation")
        code, lease, _ = adb("guest-mktemp", "shell", "-T", f"umask 077; mktemp {PREFIX}XXXXXXXX")
        require(code == 0 and re.fullmatch(re.escape(PREFIX.encode()) + rb"[A-Za-z0-9]{8}\n", lease),
                "Guest mktemp did not return a valid owned path")
        remote = lease.rstrip(b"\n").decode("ascii")
        partial = output / "guest-input.log.partial"
        try:
            dumped = adb("guest-dump", "shell", "-T", f"test -f {remote} && test ! -L {remote} || exit 1; "
                         f"dumpsys -T 1200 input > {remote} 2>&1", timeout=3)
            pulled = adb("guest-pull", "pull", remote, str(partial), timeout=3)
            require(dumped[0] == 0 and pulled[0] == 0 and dump_complete(partial),
                    "Guest service or pull did not produce a complete InputDispatcher dump")
        finally:
            same_boot = adb("before-cleanup-boot", "shell", "-T", "cat", boot_path)[:2] == (0, boot_id)
            report["guest_cleanup"] = (
                same_boot and adb("guest-cleanup", "shell", "-T", "rm", "-f", "--", remote)[0] == 0
            )
        require(report["guest_cleanup"], "Guest cleanup is unverified")
        partial.rename(output / "guest-input.log")
        report["status"] = "guest-file-complete"
    except ValueError as error:
        report["reason"] = str(error)
    finally:
        (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-sha", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report = probe(args.output, args.source_sha)
    if report["status"] != "guest-file-complete":
        raise SystemExit(report["reason"])
    print("Guest-file InputDispatcher transport completed on the stock no-app emulator.")


if __name__ == "__main__":
    main()
