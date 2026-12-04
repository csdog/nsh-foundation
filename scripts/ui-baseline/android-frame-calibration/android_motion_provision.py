"""Provision one stock Android guest without sending input, then run one command."""
import argparse
from contextlib import ExitStack, contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import select
import shutil
import signal
import stat
import subprocess
import sys
import time

from android_motion_admission import (
    ADB_HOST, ADB_OVERRIDES, BOOT_PATH, LISTENERS, canonical_boot, owned_listeners, require_adb_process,
    require_transport,
)


AVD = "nsh-baseline"
IMAGE = "system-images/android-35/google_apis/x86_64/"
VBMETA = "b3271ba499104f4631ae3723913d5c12574e01715fce5b82d60beed097ead264"
EMULATOR_VERSION = "Android emulator version 37.3.10.0 (build_id 16970787)"
# The stock launcher translates even singular -port into internal
# -android-ports, which suppresses the default protected controller.
# Admit the auto-selected console/ADB pair separately via owned listeners.
STOCK_FLAGS = ("-avd", AVD, "-no-window", "-no-audio", "-no-snapshot", "-no-boot-anim",
               "-gpu", "swiftshader_indirect")
STOCK_HEADLESS = Path("qemu/linux-x86_64/qemu-system-x86_64-headless")
LOG_HINT_BYTES = 256 * 1024
PROPERTIES_COMMAND = "id -u && getprop ro.build.version.sdk && getprop sys.boot_completed"
READY_COMMAND = (
    f"{PROPERTIES_COMMAND} && "
    f"cat {BOOT_PATH} && getprop ro.product.cpu.abi && getprop ro.boot.vbmeta.digest && "
    "wm size && wm density && cmd package path android"
)


def stock_launch_arguments(cmdline):
    executable, *args = cmdline.split(b"\0")
    return bool(executable) and args == [*map(os.fsencode, STOCK_FLAGS), b""]


def controller_log_hints(path):
    # Read only the beginning of the already-owned startup log. The hints
    # cannot identify a controller, and the private log is never serialized.
    report = {"event": "android-controller-startup", "readable": False,
              "grpc_start_logged": False, "advertisement_logged": False}
    try:
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as source:
            info = os.fstat(source.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                return report
            prefix = source.read(LOG_HINT_BYTES)
    except OSError:
        return report
    return dict(report, readable=True, grpc_start_logged=b"Started GRPC server at " in prefix,
                advertisement_logged=b"Advertising in: " in prefix)


def process_fields(pid):
    return (Path("/proc") / str(pid) / "stat").read_text().rsplit(") ", 1)[1].split()


def start_ticks(pid, *, live=True):
    fields = process_fields(pid)
    if len(fields) < 20 or (live and fields[0] == "Z") or not re.fullmatch(r"[1-9][0-9]*", fields[19]):
        raise ValueError(f"Unable to verify live PID {pid}")
    return fields[19]


CONFIG_KEYS = frozenset({
    "abi.type", "avd.id", "avd.ini.encoding", "avd.name", "hw.cpu.arch", "hw.device.hash2", "hw.device.name",
    "hw.gpu.enabled", "hw.gpu.mode", "image.sysdir.1", "path", "path.rel", "target", "Pkg.BuildId", "Pkg.Desc",
    "Pkg.Path", "Pkg.Revision", "Pkg.UserSrc",
})
PROPERTY_LINE = re.compile(rb"([A-Za-z0-9_.-]+)[ \t\f]*=[ \t\f]*([^\r]*)")


def config_evidence(descriptor, **details):
    print(json.dumps({"event": "android-preboot-config", "descriptor": descriptor, **details}), file=sys.stderr)


def properties(path, descriptor, *, owned=True):
    if path.is_symlink() or (owned and path.stat().st_uid != os.getuid()):
        raise ValueError("Unexpected owner or symlink in Android configuration")
    raw = path.read_bytes()
    config_evidence(descriptor, sha256=sha256(raw).hexdigest(), bytes=len(raw))
    fields = {}
    for number, line in enumerate(raw.split(b"\n"), 1):
        line = line.removesuffix(b"\r").lstrip(b" \t\f")
        if not line or line.startswith((b"#", b"!")):
            continue
        match = PROPERTY_LINE.fullmatch(line)
        # These SDK and AVD descriptors use literal single-line assignments.
        # Reject other syntax so an alternate key spelling cannot bypass the gate.
        if match is None or b"\\" in match[2] or b"\x00" in match[2]:
            config_evidence(descriptor, line=number, reason="unsupported assignment")
            raise ValueError("Unsupported Android configuration assignment")
        key, value = match[1].decode("ascii"), match[2].decode("utf-8")
        if key in fields:
            first_line, prior_value = fields[key]
            equal = value == prior_value
            config_evidence(descriptor, repeated_key=key if key in CONFIG_KEYS else "<unlisted>",
                            first_line=first_line, repeated_line=number, same_value=equal)
            if not equal:
                raise ValueError("Ambiguous duplicate Android AVD configuration")
        else:
            fields[key] = (number, value)
    return {key: value for key, (_, value) in fields.items()}


def verify_config(sdk, avd_home):
    if not Path("/dev/kvm").exists() or not os.access("/dev/kvm", os.R_OK | os.W_OK):
        raise ValueError("The runner does not provide accessible KVM")
    if avd_home.is_symlink() or avd_home.stat().st_uid != os.getuid() or avd_home.stat().st_mode & 0o077:
        raise ValueError("Use a fresh, private Android AVD directory")
    ini = properties(avd_home / f"{AVD}.ini", f"{AVD}.ini")
    avd_dir = avd_home / f"{AVD}.avd"
    if (ini.get("path") != str(avd_dir) or avd_dir.is_symlink() or avd_dir.stat().st_uid != os.getuid()
            or (avd_dir / "config.ini").is_symlink() or (avd_home / f"{AVD}.ini").is_symlink()
            or any(avd_dir.glob("*.lock")) or any(avd_dir.glob("userdata-qemu*")) or (avd_dir / "snapshots").exists()):
        raise ValueError("The exact stock AVD must be fresh and owned by this runner")
    config = properties(avd_dir / "config.ini", f"{AVD}.avd/config.ini")
    expected = {"image.sysdir.1": IMAGE, "abi.type": "x86_64", "hw.device.name": "pixel_6"}
    if any(config.get(key) != value for key, value in expected.items()) or not (sdk / IMAGE).is_dir():
        raise ValueError("The AVD is not the expected stock API 35 Google APIs x86_64 Pixel 6")
    revision = properties(sdk / "emulator/source.properties", "emulator/source.properties", owned=False).get("Pkg.Revision")
    if revision not in ("37.3.10", "37.3.10.0"):
        raise ValueError("The installed emulator revision differs from the original capture")
    for package, expected in (("build-tools/35.0.1", "35.0.1"), ("ndk/27.3.13750724", "27.3.13750724")):
        descriptor = f"{package}/source.properties"
        if properties(sdk / descriptor, descriptor, owned=False).get("Pkg.Revision") != expected:
            raise ValueError(f"Unexpected revision of Android SDK package {package}")


class Managed:
    """A child created here and permanently identified for cleanup by a pidfd."""

    def __init__(self, process):
        self.process = process
        self.pid = str(process.pid)
        self.handle = os.pidfd_open(process.pid)
        self.start = None
        self.gone = select.poll()
        self.gone.register(self.handle, select.POLLIN)

    def stop(self):
        try:
            for action, milliseconds in ((signal.SIGTERM, 20000), (signal.SIGKILL, 5000)):
                if self.gone.poll(0):
                    break
                try:
                    signal.pidfd_send_signal(self.handle, action)
                except ProcessLookupError:
                    break
                if self.gone.poll(milliseconds):
                    break
            else:
                raise RuntimeError(f"Owned PID {self.pid} did not stop")
            self.process.wait(timeout=2)
        finally:
            os.close(self.handle)

    def stop_session(self):
        # A new session confines callback descendants without signaling by PID or process group.
        # Open each matching live process by pidfd and check its session/start again before use.
        members = {}
        try:
            for action, seconds in ((signal.SIGTERM, 12), (signal.SIGKILL, 4)):
                deadline = time.monotonic() + seconds
                signaled = set()
                while time.monotonic() < deadline:
                    for pid, start in session_members(self.pid, self.start):
                        key = pid, start
                        if pid == self.pid or key in members:
                            continue
                        try:
                            descriptor = os.pidfd_open(int(pid))
                            try:
                                fields = process_fields(pid)
                                if (fields[3] != self.pid or fields[19] != start
                                        or replaced_leader(self.pid, self.start)):
                                    continue
                                waiter = select.poll()
                                waiter.register(descriptor, select.POLLIN)
                                members[key] = descriptor, waiter
                                descriptor = None
                            finally:
                                if descriptor is not None:
                                    os.close(descriptor)
                        except (FileNotFoundError, ProcessLookupError):
                            continue
                    active = [(fd, wait) for fd, wait in [(self.handle, self.gone), *members.values()]
                              if not wait.poll(0)]
                    if not active:
                        return
                    for fd, _ in active:
                        if fd in signaled:
                            continue
                        signaled.add(fd)
                        try:
                            signal.pidfd_send_signal(fd, action)
                        except ProcessLookupError:
                            continue
                    time.sleep(0.1)
            raise RuntimeError("Owned capture session did not stop")
        finally:
            for descriptor, _ in members.values():
                os.close(descriptor)
            self.stop()


def replaced_leader(session, leader_start):
    try:
        return process_fields(session)[19] != leader_start
    except (FileNotFoundError, ProcessLookupError):
        return False


def session_members(session, leader_start):
    if leader_start is None or replaced_leader(session, leader_start):
        return []
    found = []
    for process in Path("/proc").iterdir():
        if not process.name.isdecimal():
            continue
        try:
            fields = process_fields(process.name)
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue
        if fields[0] != "Z" and fields[3] == session and int(fields[19]) >= int(leader_start):
            found.append((process.name, fields[19]))
    return found


class Interrupts:
    def __init__(self):
        self.deferred = 0
        self.pending = False

    def handle(self, _signum, _frame):
        if self.deferred:
            self.pending = True
        else:
            raise KeyboardInterrupt

    @contextmanager
    def defer(self):
        self.deferred += 1
        try:
            yield
        finally:
            self.deferred -= 1
            if self.pending and not self.deferred:
                self.pending = False
                raise KeyboardInterrupt


def spawn(command, environment, stack, interrupts, *, stdout=None, session=False):
    with interrupts.defer():
        process = subprocess.Popen(command, env=environment, stdout=stdout,
                                   stderr=subprocess.STDOUT if stdout else None, start_new_session=session)
        managed = Managed(process)
        stack.callback(managed.stop_session if session else managed.stop)
        managed.start = start_ticks(process.pid, live=not session)
    return managed


def guest_identity(output):
    rows = output.splitlines()
    if len(rows) < 3 or rows[:2] != ["2000", "35"]:
        raise ValueError("Unexpected Android shell UID or SDK")
    if rows[2] != "1":
        return None
    if (len(rows) != 9 or not canonical_boot(rows[3])
            or rows[4:8] != ["x86_64", VBMETA, "Physical size: 1080x2400", "Physical density: 420"]
            or not re.fullmatch(r"package:/[^\n]+/framework-res\.apk", rows[8])):
        raise ValueError("The booted guest differs from the stock Android image or display")
    return rows[3]


def guest_ready(output):
    rows = output.splitlines()
    if len(rows) not in (2, 3) or rows[:2] != ["2000", "35"]:
        raise ValueError("Unexpected Android shell UID or SDK")
    return rows[2:] == ["1"]


class Worker:
    def __init__(self, sdk, avd_home, proof, stack, interrupts=None):
        self.sdk = sdk
        self.avd_home = avd_home
        self.proof = proof
        self.stack = stack
        self.interrupts = interrupts or Interrupts()
        self.adb = str(sdk / "platform-tools/adb")
        self.client = [self.adb, *ADB_HOST]
        self.emulator = str(sdk / "emulator/emulator")
        self.env = dict(os.environ)

    def run(self, cmd, name):
        result = subprocess.run(cmd, env=self.env, text=True, capture_output=True, timeout=8)
        (self.proof / f"{name}.stdout").write_text(result.stdout)
        (self.proof / f"{name}.stderr").write_text(result.stderr)
        result.check_returncode()
        if result.stderr:
            raise ValueError(f"Unexpected stderr from {name}")
        return result.stdout

    def start(self, command, name):
        with (self.proof / f"{name}.log").open("xb") as output:
            return spawn(command, self.env, self.stack, self.interrupts, stdout=output)

    def wait_ports(self, expected, seconds):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            observed = owned_listeners(self.run(LISTENERS, "listeners"), expected)
            if observed == expected.keys():
                return
            time.sleep(1)
        raise TimeoutError("Expected owned Android listeners never appeared")

    def adb_process(self, server):
        require_adb_process(server.pid, server.start)

    def emulator_process(self, emulator):
        process = (Path("/proc") / emulator.pid)
        arguments = (process / "cmdline").read_bytes()
        stock_binary = (self.sdk / "emulator").resolve(strict=True) / STOCK_HEADLESS
        if (start_ticks(int(emulator.pid)) != emulator.start or process.stat().st_uid != os.getuid()
                or (process / "exe").resolve(strict=True) != stock_binary
                or not stock_launch_arguments(arguments)):
            raise ValueError("The owned emulator PID, start time, UID, binary or stock launch arguments changed")

    def renderer(self):
        log = (self.proof / "emulator.log").read_text()
        if (EMULATOR_VERSION not in log or "Graphics backend: gfxstream" not in log
                or "vulkan_mode_selected:swiftshader gles_mode_selected:swiftshader" not in log):
            raise ValueError("The running emulator version or renderer differs from the original capture")

    def boot(self, emulator, server):
        deadline = time.monotonic() + 300
        transport = None
        expected = {"5037": server.pid, "5554": emulator.pid, "5555": emulator.pid}
        while time.monotonic() < deadline:
            self.adb_process(server)
            self.emulator_process(emulator)
            if owned_listeners(self.run(LISTENERS, "boot-listeners"), expected) != expected.keys():
                raise ValueError("An owned port disappeared while waiting for the guest")
            devices = self.run([*self.client, "devices", "-l"], "boot-transports")
            header, _, inventory = devices.partition("\n")
            rows = inventory.strip().splitlines()
            if header != "List of devices attached" or (rows and (
                    len(rows) != 1 or not re.match(r"^emulator-5554[ \t]+", rows[0]))):
                raise ValueError("Unexpected transport while waiting for the new guest")
            ready = re.fullmatch(r"emulator-5554[ \t]+device[ \t]+.*transport_id:([1-9][0-9]*)", rows[0]) if rows else None
            if ready:
                if transport is not None and ready[1] != transport:
                    raise ValueError("The guest transport changed during provisioning")
                transport = ready[1]
                require_transport(devices, transport)
                if self.run([*self.client, "-s", "emulator-5554", "emu", "avd", "name"],
                            "boot-avd").splitlines() != [AVD, "OK"]:
                    raise ValueError("The owned console reported the wrong AVD")
                adb = [*self.client, "-t", transport]
                ready = guest_ready(self.run([*adb, "shell", "-T", PROPERTIES_COMMAND], "boot-props"))
                boot = guest_identity(self.run([*adb, "shell", "-T", READY_COMMAND], "boot-guest")) if ready else None
                if boot:
                    self.renderer()
                    require_transport(self.run([*self.client, "devices", "-l"], "ready-transports"), transport)
                    self.adb_process(server)
                    self.emulator_process(emulator)
                    if owned_listeners(self.run(LISTENERS, "ready-listeners"), expected) != expected.keys():
                        raise ValueError("An owned port disappeared after guest readiness")
                    print(json.dumps(controller_log_hints(self.proof / "emulator.log")), file=sys.stderr)
                    return boot, transport
            time.sleep(2)
        raise TimeoutError("The owned stock guest did not finish booting")

    def provision(self):
        if (any(key in self.env for key in (*ADB_OVERRIDES, "ANDROID_SERIAL", "LD_PRELOAD", "LD_LIBRARY_PATH"))
                or any(key.startswith(("ANDROID_EMU_", "ANDROID_EMULATOR_", "QEMU_")) for key in self.env)):
            raise ValueError("ADB or emulator overrides are present on the isolated runner")
        if not hasattr(os, "pidfd_open") or not hasattr(signal, "pidfd_send_signal"):
            raise ValueError("The runner does not support PID-bound cleanup")
        os.close(os.pidfd_open(os.getpid()))
        if Path(shutil.which("adb") or "/unavailable").resolve() != Path(self.adb).resolve():
            raise ValueError("PATH must use the verified Android SDK ADB executable")
        ndk = self.sdk / "ndk/27.3.13750724"
        for name, expected in (("ANDROID_HOME", self.sdk), ("ANDROID_SDK_ROOT", self.sdk), ("ANDROID_NDK_HOME", ndk)):
            if name in self.env and Path(self.env[name]).resolve() != expected.resolve():
                raise ValueError(f"{name} differs from the supplied SDK")
        self.env.update(ANDROID_HOME=str(self.sdk), ANDROID_SDK_ROOT=str(self.sdk), ANDROID_NDK_HOME=str(ndk),
                        ANDROID_AVD_HOME=str(self.avd_home), RUNNER_TEMP=str(self.proof))
        verify_config(self.sdk, self.avd_home)
        if self.run(LISTENERS, "initial-listeners").strip():
            raise ValueError("ADB or emulator ports were occupied before provisioning")

        server = self.start([self.adb, "-L", "tcp:localhost:5037", "server", "nodaemon"], "adb")
        self.wait_ports({"5037": server.pid}, 15)
        self.adb_process(server)
        if self.run([*self.client, "devices", "-l"], "initial-transports").strip() != "List of devices attached":
            raise ValueError("The dedicated ADB server already has a transport")
        self.wait_ports({"5037": server.pid}, 2)
        emulator = self.start([self.emulator, *STOCK_FLAGS], "emulator")
        self.wait_ports({"5037": server.pid, "5554": emulator.pid, "5555": emulator.pid}, 60)
        boot, transport = self.boot(emulator, server)
        lease = {
            "LAUNCHER_OWNER": f"{emulator.pid} {emulator.start}",
            "ADB_SERVER_OWNER": f"{server.pid} {server.start}",
            "BOOT_ID": boot,
            "TRANSPORT_ID": transport,
        }
        (self.proof / "nsh-emulator.pid").write_text(lease["LAUNCHER_OWNER"] + "\n")
        (self.proof / "lease.json").write_text(json.dumps(lease, indent=2) + "\n")
        return lease


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=Path, required=True)
    parser.add_argument("--avd-home", type=Path, required=True)
    parser.add_argument("--proof", type=Path, required=True)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command and args.command[0] == "--" else args.command
    if not command or any(not arg.is_absolute() for arg in (args.sdk, args.avd_home, args.proof)):
        parser.error("Provide absolute runner paths and the one command to run under the lease")
    os.umask(0o077)
    args.proof.mkdir(exist_ok=False)

    interrupts = Interrupts()
    signal.signal(signal.SIGTERM, interrupts.handle)
    signal.signal(signal.SIGINT, interrupts.handle)
    stack = ExitStack()
    try:
        try:
            worker = Worker(args.sdk, args.avd_home, args.proof, stack, interrupts)
            lease = worker.provision()
            callback = spawn(command, dict(worker.env, **lease), stack, interrupts, session=True)
            return callback.process.wait()
        finally:
            with interrupts.defer():
                stack.close()
    except KeyboardInterrupt:
        parser.exit(130, "Android provisioning interrupted; owned processes cleaned up\n")
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        parser.exit(2, f"Android provisioning refused: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
