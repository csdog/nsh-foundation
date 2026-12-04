"""Inject the already provisioned Android worker lease into the reviewed trace collector."""
from contextlib import contextmanager
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
from types import SimpleNamespace

from android_motion_admission import (
    ADB_HOST, ADB_OVERRIDES, BOOT_PATH, LISTENERS, canonical_boot, require_listeners, require_transport,
)
from android_motion_provision import AVD, READY_COMMAND, Worker, guest_identity


SERIAL = "emulator-5554"
CONFIG_SHA = "27f7ef2c1fe10f0fb89ee33c8f7f40c6ec40ad361a9c2e7aaedb1ea6451c2b25"
MAX_TRACE = 32 * 1024 * 1024
NUMBER = re.compile(r"[1-9][0-9]*")
OWNER = re.compile(r"[1-9][0-9]* [1-9][0-9]*")
CONSOLE = ("emu", "avd", "name")
PREFLIGHT_IDENTITY = (
    "shell",
    f"cat {BOOT_PATH}; getprop ro.build.version.sdk; getprop sys.boot_completed; getprop ro.build.fingerprint",
)
FULL_IDENTITY = (
    "shell", "-T", READY_COMMAND + " && getprop ro.build.fingerprint && getprop ro.build.type",
)
INSPECT = {
    ("shell", "-T", "id", "-u"),
    ("shell", "-T", "cat", BOOT_PATH),
    ("shell", "-T", "getprop", "ro.build.version.sdk"),
    ("shell", "-T", "getprop", "ro.build.type"),
    ("shell", "-T", "perfetto", "--query", "--long"),
    ("exec-out", "/system/bin/toybox", "head", "-c", "1", BOOT_PATH),
}
TRACE_START = ("shell", "-T", "perfetto", "--background-wait", "--txt", "-c", "-", "-o")
TRACE_READ = ("exec-out", "/system/bin/toybox", "head", "-c")
TRACE_STAT = ("shell", "-T", "stat", "-c", "%s")
TRACE_PID = ("shell", "-T", "test", "-d")
RECEIPT_KEYS = {"LAUNCHER_OWNER", "ADB_SERVER_OWNER", "BOOT_ID", "TRANSPORT_ID"}


def issued(proof, env):
    if not proof.is_absolute() or env.get("RUNNER_TEMP") != str(proof):
        raise ValueError("Expected the provisioner's private runner proof directory")
    info = proof.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("Expected the provisioner's private runner proof directory")
    receipt = proof / "lease.json"
    with os.fdopen(os.open(receipt, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as source:
        info = os.fstat(source.fileno())
        if (not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= 4096
                or info.st_uid != os.getuid() or info.st_mode & 0o077):
            raise ValueError("Expected the original private provisioning receipt")
        record = json.loads(source.read(4097))
    if (not isinstance(record, dict) or record.keys() != RECEIPT_KEYS
            or any(not isinstance(value, str) or env.get(key) != value for key, value in record.items())
            or not OWNER.fullmatch(record["LAUNCHER_OWNER"]) or not OWNER.fullmatch(record["ADB_SERVER_OWNER"])
            or not NUMBER.fullmatch(record["TRANSPORT_ID"]) or not canonical_boot(record["BOOT_ID"])):
        raise ValueError("Callback environment does not match the issued Android lease")
    return record


class TraceLease:
    """A single calibration nonce on the original disposable transport, with no serial fallback."""

    serial = SERIAL

    def __init__(self, sdk, proof, nonce, *, runner=None):
        if not re.fullmatch(r"[0-9a-f]{16}", nonce) or nonce == "0" * 16:
            raise ValueError("Expected the exact prepared trial nonce")
        self._environment = dict(os.environ)
        if any(key in self._environment for key in (*ADB_OVERRIDES, "ANDROID_SERIAL", "LD_PRELOAD", "LD_LIBRARY_PATH")):
            raise ValueError("Unexpected ambient ADB or loader configuration")
        record = issued(proof, self._environment)
        avd_home = self._environment.get("ANDROID_AVD_HOME")
        if (not sdk.is_absolute() or not avd_home
                or Path(self._environment.get("ANDROID_HOME", "/missing")).resolve() != sdk.resolve()):
            raise ValueError("Expected the leased worker's exact Android SDK")
        self._adb = (str((sdk / "platform-tools/adb").resolve(strict=True)), *ADB_HOST)
        self._provisioner = Worker(sdk, Path(avd_home), proof, None)
        launch_pid, launch_start = record["LAUNCHER_OWNER"].split()
        adb_pid, adb_start = record["ADB_SERVER_OWNER"].split()
        self._launcher = SimpleNamespace(pid=launch_pid, start=launch_start)
        self._adb_server = SimpleNamespace(pid=adb_pid, start=adb_start)
        self._boot = record["BOOT_ID"]
        self._transport = record["TRANSPORT_ID"]
        self._nonce = nonce
        self._exec = runner if runner is not None else subprocess.run
        self._trace_path = None
        self._trace_pid = None
        self._trace_exited = False
        self._trace_size = None
        self._trace_read = False
        self._lost_identity = False
        self._owner = self._snapshot()

    @property
    def owner(self):
        """The admitted owner record, copied for the caller's same-boot checks."""
        return self._owner.copy()

    def _command(self, argv, timeout, data=None):
        return self._exec(argv, env=self._environment, input=data, capture_output=True, timeout=timeout)

    @staticmethod
    def _checked(result):
        result.check_returncode()
        if result.stderr or not isinstance(result.stdout, bytes):
            raise ValueError("Unexpected Android lease command response")
        return result.stdout

    @contextmanager
    def _expect_original_identity(self):
        if self._lost_identity:
            raise ValueError("Android lease already lost its original identity")
        try:
            yield
        except (OSError, ValueError, subprocess.SubprocessError):
            self._lost_identity = True
            raise

    def _hosts(self):
        adb = shutil.which("adb")
        if adb is None or Path(adb).resolve() != Path(self._adb[0]):
            raise ValueError("ADB executable differs from the leased SDK")
        self._provisioner.adb_process(self._adb_server)
        self._provisioner.emulator_process(self._launcher)
        listeners = self._checked(self._command(tuple(LISTENERS), 2))
        require_listeners(listeners.decode(), self._launcher.pid, self._adb_server.pid)

    def _transport_check(self):
        with self._expect_original_identity():
            self._hosts()
            devices = self._checked(self._command((*self._adb, "devices", "-l"), 2))
            require_transport(devices.decode(), self._transport)

    def _on_guest(self, argv, timeout, data=None):
        self._transport_check()
        # Recheck owner/listeners after the inventory query, before contacting this exact route.
        with self._expect_original_identity():
            self._hosts()
        if argv == CONSOLE:
            route = ("-s", self.serial)
        else:
            route = ("-t", self._transport)
        with self._expect_original_identity():
            try:
                return self._command((*self._adb, *route, *argv), timeout, data)
            finally:
                self._transport_check()

    def _snapshot(self):
        with self._expect_original_identity():
            if self._checked(self._on_guest(CONSOLE, 2)).decode().splitlines() != [AVD, "OK"]:
                raise ValueError("The owned console no longer identifies the stock AVD")
            rows = self._checked(self._on_guest(FULL_IDENTITY, 4)).decode().splitlines()
            if (len(rows) != 11 or guest_identity("\n".join(rows[:9])) != self._boot
                    or not rows[9] or len(rows[9]) > 256 or not rows[9].isascii()
                    or not all(character.isprintable() and not character.isspace() for character in rows[9])
                    or rows[10] != "userdebug"):
                raise ValueError("The original stock x86_64 API 35 userdebug boot is no longer proved")
            return {"pid": int(self._launcher.pid), "launcher_start_ticks": int(self._launcher.start),
                    "boot": self._boot, "fingerprint": rows[9]}

    def verify(self, owner):
        """Verify both the collector's claimed owner and a new complete boot identity."""
        if owner != self._owner:
            raise ValueError("Trace collector owner differs from the admitted Android lease")
        with self._expect_original_identity():
            if self._snapshot() != self._owner:
                raise ValueError("Android lease fingerprint or boot changed during capture")

    def _permit(self, argv, data):
        if argv[:len(TRACE_START)] == TRACE_START:
            if (len(argv) == len(TRACE_START) + 1 and self._trace_path is None
                    and re.fullmatch(rf"/data/misc/perfetto-traces/nsh-calibration-{self._nonce}-[0-9a-f]{{32}}\.pftrace",
                                     argv[-1])
                    and isinstance(data, bytes) and len(data) <= 4096 and sha256(data).hexdigest() == CONFIG_SHA):
                return "start"
            raise ValueError("Unapproved Perfetto capture path, configuration or duplicate start")
        if data is not None:
            raise ValueError("Input is allowed only for the reviewed Perfetto configuration")
        if argv == CONSOLE or argv == PREFLIGHT_IDENTITY or argv in INSPECT:
            return "inspect"
        if self._trace_pid is not None and argv == (*TRACE_PID, f"/proc/{self._trace_pid}"):
            return "poll"
        if self._trace_exited and self._trace_size is None and argv == (*TRACE_STAT, self._trace_path):
            return "size"
        if (self._trace_size is not None and not self._trace_read
                and argv == (*TRACE_READ, str(self._trace_size + 1), self._trace_path)):
            return "collect"
        raise ValueError("Command is outside the owned calibration trace contract")

    def run(self, argv, *, timeout, input=None):
        """Accept the exact reviewed observer argv and return a byte CompletedProcess."""
        if (not isinstance(argv, (list, tuple)) or not all(isinstance(word, str) for word in argv)
                or not isinstance(timeout, (int, float)) or isinstance(timeout, bool)
                or not math.isfinite(timeout) or not 0 < timeout <= 8):
            raise ValueError("Expected a bounded calibration command")
        command = tuple(argv)
        kind = self._permit(command, input)
        if kind == "start":
            self.verify(self._owner)
            self._trace_path = command[-1]  # Even a failed or interrupted start is one-use.
        if kind == "collect":
            self._trace_read = True
        if command == PREFLIGHT_IDENTITY:
            command = ("shell", "-T", command[1])
        result = self._on_guest(command, timeout, input)
        if kind in ("start", "size") and result.returncode == 0:
            # Perfetto's exact caller preserves its original stderr output as evidence.
            text = result.stdout.decode().strip()
            if not NUMBER.fullmatch(text) or len(text) > 9:
                raise ValueError("Unexpected Perfetto receipt from the owned guest")
            if kind == "start":
                self._trace_pid = text
            elif int(text) <= MAX_TRACE:
                self._trace_size = int(text)
            else:
                raise ValueError("Perfetto output exceeds the pinned byte bound")
        elif kind == "poll" and result.returncode == 1 and not result.stdout and not result.stderr:
            self._trace_exited = True
        if kind == "collect" and (result.returncode != 0 or len(result.stdout) != self._trace_size):
            raise ValueError("Perfetto raw byte count differs from the owned file size")
        return result
