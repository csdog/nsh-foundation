"""Archive the original opt-in iOS Sheet renderer sidecar beside each video."""

import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import subprocess


BUNDLE = "com.longbridge.nsh.host"
REPORT = "presentation-trace.json"
ERRORS = (OSError, ValueError, subprocess.SubprocessError)


def container_temp(device):
    output = subprocess.check_output(
        ["xcrun", "simctl", "get_app_container", device, BUNDLE, "data"],
        text=True, timeout=5,
    )
    root = Path(output.strip())
    if not root.is_absolute() or not root.is_dir():
        raise ValueError("Simulator did not return an absolute app-data container")
    temporary = root.resolve(strict=True) / "tmp"
    if temporary.resolve(strict=True) != temporary or not temporary.is_dir():
        raise ValueError("Simulator app temporary directory is redirected")
    return temporary


def read_original(fd, filename, limit):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(filename, flags, dir_fd=fd), "rb") as source:
        metadata = os.fstat(source.fileno())
        if not stat.S_ISREG(metadata.st_mode) or not 0 < metadata.st_size <= limit:
            raise ValueError(f"Unexpected native sidecar file type or size: {filename}")
        data = source.read(limit + 1)
        if (len(data) != metadata.st_size or not data.endswith(b"\n")
                or os.fstat(source.fileno()).st_mtime_ns != metadata.st_mtime_ns):
            raise ValueError(f"Native sidecar is incomplete: {filename}")
        return data, metadata.st_mtime_ns


def original_header(data, pid, window, scene, ready_ca):
    binding, status, columns, *rows = data.decode("ascii").splitlines()
    expected = ("last_display_ca,target_ca,callback_ca,read_ca,applied_ca,changed,presentation_x,"
                "presentation_panel_alpha,presentation_overlay_alpha,model_x,model_panel_alpha,model_overlay_alpha")
    if columns != expected or len(rows) > 64 or any(len(row.split(",")) != 12 for row in rows):
        raise ValueError("Invalid bounded native trace rows")
    identity = re.fullmatch(
        r"# nsh-ios-sheet-trace/1 pid=([1-9][0-9]*) window=([1-9][0-9]*) scene=([1-9][0-9]*) "
        r"modal=[1-9][0-9]* panel=[1-9][0-9]*:[1-9][0-9]* overlay=[1-9][0-9]*:[1-9][0-9]*",
        binding,
    )
    if identity is None or tuple(map(int, identity.groups())) != (pid, window, scene):
        raise ValueError("Trace header does not match the PID, window and scene locked before recording")
    timing = re.fullmatch(r"# status=(Complete|Inconclusive) close_release_ca=([0-9.]+) finished_ca=([0-9.]+)", status)
    if timing is None:
        raise ValueError("Unknown native trace disposition")
    if timing[1] == "Complete" and not rows:
        raise ValueError("Complete native trace has no sample rows")
    first, last = map(float, timing.groups()[1:])
    if not ready_ca < first < last or not math.isfinite(last):
        raise ValueError("Native trace clock does not follow the ready receipt")
    return timing[1]


def keep(folder, name, data):
    with (folder / name).open("xb") as copy:
        copy.write(data)
    return {"file": name, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


class SheetArchive:
    def __init__(self, device, nonce, started_ns):
        self.device = device
        self.nonce = nonce
        self.after_ns = started_ns
        self.seen = set()

    def bind(self, folder, state):
        # The native marker is written before the existing ready PNG is sent
        # back to the test driver. Only markers from this ready window apply.
        ready_ns = (folder / "ready.png").stat().st_mtime_ns
        if ready_ns <= self.after_ns:
            raise ValueError("Native ready checkpoints did not advance in host filesystem time")
        after_ns, self.after_ns = self.after_ns, ready_ns
        path = container_temp(self.device)
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            prefix = re.compile(rf"nsh-ios-sheet-trace-{re.escape(self.nonce)}-([1-9][0-9]*)[.]ready")
            matches = []
            for name in sorted(os.listdir(fd)):
                match = prefix.fullmatch(name)
                if match is None or (pid := int(match[1])) in self.seen:
                    continue
                record, created_ns = read_original(fd, name, 512)
                if not after_ns < created_ns <= ready_ns:
                    continue
                try:
                    os.kill(pid, 0)
                except (OverflowError, ProcessLookupError):
                    continue
                try:
                    image = subprocess.check_output(["ps", "-ww", "-p", str(pid), "-o", "comm="],
                                                    text=True, timeout=2).strip()
                except subprocess.CalledProcessError:
                    continue
                if Path(image).name != "nsh-ios-host":
                    continue
                fields = record.decode("ascii").split()
                if len(fields) != 6 or fields[:3] != ["nsh-ios-sheet-trace/1", self.nonce, str(pid)]:
                    raise ValueError("Malformed live native ready receipt")
                window, scene = map(int, fields[3:5])
                ready_ca = float(fields[5])
                if min(window, scene, ready_ca) <= 0 or not math.isfinite(ready_ca):
                    raise ValueError("Native ready receipt has invalid window, scene or clock")
                matches.append((name, record, pid, window, scene, ready_ca))
            if len(matches) != 1:
                raise ValueError(f"Expected one fresh live same-nonce native host at ready; found {len(matches)}")
            name, record, pid, window, scene, ready_ca = matches[0]
            self.seen.add(pid)
            state.update(pid=pid, window=window, scene=scene, app_temp=str(path),
                         ready=keep(folder, "presentation.ready", record))
            return fd, name.removesuffix(".ready") + ".csv", pid, window, scene, ready_ca
        except BaseException:
            os.close(fd)
            raise

    def archive(self, folder, state, lock):
        fd, name, pid, window, scene, ready_ca = lock
        try:
            # Read exactly the previously locked PID's file from the same
            # directory descriptor, even if the next host already started.
            data, _ = read_original(fd, name, 64 * 1024)
            state["trace"] = keep(folder, "presentation.csv", data)
            status = original_header(data, pid, window, scene, ready_ca)
            state.update(status="archived" if status == "Complete" else "native-inconclusive", native_status=status)
            if status == "Inconclusive":
                state["reason"] = "Native renderer trace marked the observation inconclusive"
        finally:
            os.close(fd)

    def attempt(self, fixture):
        return {"status": "unverified", "nonce": self.nonce, "fixture": fixture, "device": self.device}

    def write(self, folder, state):
        with (folder / REPORT).open("x", encoding="utf-8") as output:
            json.dump(state, output, indent=2)
            output.write("\n")
