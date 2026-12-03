"""Retain the original Android Drawer diagnostic recording and its recorder lifetime."""

import json
import os
import re
import select
from shlex import join, quote
import subprocess
import time


TAIL_SECONDS = 3
# The native fixture waits 30 seconds after its settled PNG. Leave time for
# observing that PNG, publishing the archive marker and the fixture polling it.
ARCHIVE_SECONDS = 26
ERRORS = (OSError, RuntimeError, ValueError, subprocess.SubprocessError)


class DrawerArchiveDeadline:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.deadline = None

    def start(self):
        if self.deadline is None:
            self.deadline = self.clock() + ARCHIVE_SECONDS
        return self.deadline

    def timeout(self, phase, maximum):
        remaining = self.start() - self.clock()
        if remaining <= 0:
            raise RuntimeError(f"Drawer archive deadline reached before {phase}")
        return min(maximum, remaining)


def read_pid(stream, *, clock=time.monotonic):
    deadline = clock() + 5
    line = b""
    while b"\n" not in line and len(line) < 12:
        remaining = deadline - clock()
        if remaining <= 0 or not select.select([stream], [], [], remaining)[0]:
            raise RuntimeError("Android Drawer recorder did not report a complete PID within five seconds")
        chunk = os.read(stream.fileno(), 12 - len(line))
        if not chunk:
            break
        line += chunk
    match = re.fullmatch(rb"([0-9]{1,10})\r?\n", line)
    if match is None or not 1 < int(match[1]) < 1 << 31:
        raise RuntimeError("Android Drawer recorder did not report a safe PID")
    return int(match[1])


def wait_tail(recorder, capture, *, clock=time.monotonic, pause=time.sleep):
    deadline = clock() + TAIL_SECONDS
    while True:
        if recorder.poll() is not None:
            raise RuntimeError("Android Drawer recorder exited before the settled tail finished")
        if capture.poll() is not None:
            raise RuntimeError("Native Drawer fixture exited before the recorder tail finished")
        remaining = deadline - clock()
        if remaining <= 0:
            return
        pause(min(0.05, remaining))


def stop_command(pid, command):
    if type(pid) is not int or not 1 < pid < 1 << 31:
        raise ValueError("Unsafe Android Drawer recorder PID")
    expected = quote("\n".join(command))
    # Check argv in the same guest shell before sending a signal. The recording
    # path is unique to the owning native test process and the trial.
    return (f"expected={expected}; "
            "printf 'Guest pre-SIGINT /proc/uptime: '; cat /proc/uptime; "
            f"actual=$(tr '\\000' '\\n' < /proc/{pid}/cmdline) || exit 1; "
            'if [ "$actual" != "$expected" ] && [ "$actual" != "/system/bin/$expected" ]; then '
            'echo "Drawer recorder PID did not match the original command" >&2; exit 1; fi; '
            f"kill -2 {pid}")


def record_drawer(adb, raw, remote, capture, on_started, wait_for_end, errors, archive):
    recorder_log = raw.with_name("recorder-process.json")
    command = ["screenrecord", "--verbose", "--time-limit", "40", remote]
    evidence = {"remote_path": remote, "tail_seconds": TAIL_SECONDS, "host_launch_monotonic_ns": time.monotonic_ns()}
    recorder, pid = None, None
    failures = []
    try:
        recorder = subprocess.Popen(
            [*adb, "shell", "echo $$; printf 'Guest recorder launch /proc/uptime: ' >&2; "
             f"cat /proc/uptime >&2; exec {join(command)} >&2"],
            stdout=subprocess.PIPE, stderr=errors, bufsize=0,
        )
        pid = read_pid(recorder.stdout)
        evidence["guest_recorder_pid"] = pid
        on_started()
        settled = raw.with_name("settled.png")
        wait_for_end(recorder, capture, settled, 40)
        if not settled.is_file():
            raise RuntimeError("Android Drawer never produced an original settled window PNG")
        archive.start()
        evidence["settled_png_host_mtime_ns"] = settled.stat().st_mtime_ns
        evidence["host_settled_observed_monotonic_ns"] = time.monotonic_ns()
        wait_tail(recorder, capture)
        evidence["host_tail_complete_monotonic_ns"] = time.monotonic_ns()
    except ERRORS as error:
        failures.append(str(error))
    finally:
        evidence["host_archive_deadline_monotonic_s"] = archive.start()
        if recorder is not None:
            evidence["recorder_status_before_stop"] = recorder.poll()
            try:
                if evidence["recorder_status_before_stop"] is not None:
                    failures.append("Android Drawer recorder ended before the intentional stop")
                elif pid is not None:
                    evidence["host_sigint_requested_monotonic_ns"] = time.monotonic_ns()
                    subprocess.run([*adb, "shell", stop_command(pid, command)], check=True,
                                   stdout=errors, stderr=errors, timeout=archive.timeout("recorder stop", 5))
                else:
                    recorder.terminate()
            except ERRORS as error:
                failures.append(f"Could not stop the owned Drawer recorder: {error}")
            try:
                evidence["recorder_exit_status"] = recorder.wait(timeout=archive.timeout("recorder finalize", 12))
                if evidence["recorder_exit_status"]:
                    failures.append("Android Drawer recorder did not exit cleanly")
            except (RuntimeError, subprocess.TimeoutExpired) as error:
                failures.append(f"Android Drawer recorder did not finalize: {error}")
                try:
                    recorder.kill()
                    # Kill/reap only the direct adb client, even when the guest
                    # or transport is slow. Leave it no further archive budget.
                    evidence["recorder_exit_status"] = recorder.wait(timeout=0.1)
                except ERRORS as error:
                    failures.append(str(error))
            except OSError as error:
                failures.append(str(error))
            finally:
                recorder.stdout.close()

    # Preserve the original remote bytes even when the drawer motion or recorder
    # failed. Only remove the remote after a clean local copy and recorder exit.
    try:
        partial = raw.with_suffix(".mp4.partial")
        subprocess.run([*adb, "pull", remote, str(partial)], check=True, stderr=errors,
                       timeout=archive.timeout("original MP4 pull", 10))
        if not partial.is_file() or not partial.stat().st_size:
            raise RuntimeError("Android Drawer recorder did not produce an original MP4")
        partial.replace(raw)
        evidence["original_mp4_bytes"] = raw.stat().st_size
        if not failures:
            subprocess.run([*adb, "shell", "rm", remote], check=True, stderr=errors,
                           timeout=archive.timeout("recorder cleanup", 2))
    except ERRORS as error:
        failures.append(f"Could not archive the Drawer recording: {error}")
    evidence["failures"] = failures
    recorder_log.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    if failures:
        raise RuntimeError("; ".join(failures))
