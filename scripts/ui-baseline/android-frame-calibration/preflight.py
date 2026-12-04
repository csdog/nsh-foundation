#!/usr/bin/env python3
"""Check one owned Android Emulator controller without changing the runner."""
import argparse
from enum import StrEnum
from hashlib import sha256
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import time

SERIAL = "emulator-5554"
WIDTH, HEIGHT = 1080, 2400
FRAME_BYTES = WIDTH * HEIGHT * 3
MAX_FRAMES = 48
STOCK_DISCOVERY_IDENTITY = {
    "port.serial": "5554",
    "port.adb": "5555",
    "avd.id": "nsh-baseline",
}


class AdmissionReason(StrEnum):
    OWNER_FORMAT = "owner-format"
    OWNER_UID = "owner-uid"
    LEASE_SERIAL = "lease-serial"
    AVD_NAME = "avd-name"
    BOOT_RESPONSE = "boot-response"
    BOOT_ID = "boot-id"
    GUEST_SDK = "guest-sdk"
    GUEST_UNBOOTED = "guest-unbooted"
    DISCOVERY_PATH = "discovery-path"
    DISCOVERY_PRIVACY = "discovery-privacy"
    DISCOVERY_DUPLICATE = "discovery-duplicate"
    DISCOVERY_IDENTITY = "discovery-identity"
    CONTROLLER_ADDRESS_POLICY = "controller-address-policy"
    CONTROLLER_TOKEN = "controller-token"
    CONTROLLER_PORT = "controller-port"
    LISTENER_NONLOOPBACK = "listener-nonloopback"
    LISTENER_FOREIGN = "listener-foreign"
    LISTENER_ABSENT = "listener-absent"
    LISTENER_MULTIPLE = "listener-multiple"


class Unavailable(Exception):
    def __init__(self, message, *, reason=None):
        super().__init__(message)
        self.reason = reason


def run(*argv):
    return subprocess.check_output(argv, stderr=subprocess.DEVNULL, text=True, timeout=6).strip()


def identity(launcher, lease=None):
    owned = run("bash", str(launcher), "--owner")
    if not re.fullmatch(r"[1-9][0-9]* [0-9]+", owned):
        raise Unavailable("managed launcher ownership could not be verified",
                          reason=AdmissionReason.OWNER_FORMAT)
    pid, started = map(int, owned.split())
    if Path(f"/proc/{pid}").stat().st_uid != os.getuid():
        raise Unavailable("managed controller is owned by a different user", reason=AdmissionReason.OWNER_UID)
    if lease is not None and getattr(lease, "serial", None) != SERIAL:
        raise Unavailable("Expected the exact managed emulator ADB lease",
                          reason=AdmissionReason.LEASE_SERIAL)

    def guest(*argv):
        if lease is None:
            return run("adb", "-s", SERIAL, *argv)
        result = lease.run(argv, timeout=6, input=None)
        result.check_returncode()
        return result.stdout.decode().strip()

    if guest("emu", "avd", "name").splitlines() != ["nsh-baseline", "OK"]:
        raise Unavailable("unexpected AVD", reason=AdmissionReason.AVD_NAME)
    values = guest("shell", "cat /proc/sys/kernel/random/boot_id; getprop ro.build.version.sdk; "
                   "getprop sys.boot_completed; getprop ro.build.fingerprint").splitlines()
    if len(values) != 4 or not values[3]:
        raise Unavailable("unexpected response from the owned Android guest", reason=AdmissionReason.BOOT_RESPONSE)
    if not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", values[0]):
        raise Unavailable("unexpected Android boot ID", reason=AdmissionReason.BOOT_ID)
    if values[1] != "35":
        raise Unavailable("expected a managed API 35 guest", reason=AdmissionReason.GUEST_SDK)
    if values[2] != "1":
        raise Unavailable("expected a booted managed Android guest", reason=AdmissionReason.GUEST_UNBOOTED)
    owner = {"pid": pid, "launcher_start_ticks": started, "boot": values[0], "fingerprint": values[3]}
    if lease is not None:
        lease.verify(owner)
    return owner


def parse_manifest(text):
    pairs = {}
    for line in text.splitlines():
        key, separator, value = line.partition("=")
        if separator:
            if key.strip() in pairs:
                raise Unavailable("ambiguous emulator discovery record",
                                  reason=AdmissionReason.DISCOVERY_DUPLICATE)
            pairs[key.strip()] = value.strip()
    return pairs


def manifest(path, pid, *, stock=False):
    parent = path.parent.resolve(strict=True)
    if path.name != f"pid_{pid}.ini" or parent.parts[-2:] != ("avd", "running"):
        raise Unavailable("expected the exact managed PID's avd/running discovery record",
                          reason=AdmissionReason.DISCOVERY_PATH)
    with os.fdopen(os.open(parent / path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK),
                   "r", encoding="utf-8") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_size > 8192
                or info.st_mode & 0o022):
            raise Unavailable("discovery record is not a protected current-user file",
                              reason=AdmissionReason.DISCOVERY_PRIVACY)
        if info.st_mode & 0o044 and not any(
            ancestor.stat().st_uid == os.getuid() and ancestor.stat().st_mode & 0o077 == 0
            for ancestor in (parent, *parent.parents)
        ):
            raise Unavailable("discovery record may disclose protected credentials",
                              reason=AdmissionReason.DISCOVERY_PRIVACY)
        result = parse_manifest(stream.read(8193))
    if stock:
        # Stock EmulatorAdvertisement writes the owner PID into the filename.
        # The official client derives it there, outside the advertised properties.
        if (("pid" in result and result["pid"] != str(pid))
                or any(result.get(key) != value for key, value in STOCK_DISCOVERY_IDENTITY.items())):
            raise Unavailable("stock discovery record does not identify the leased emulator",
                              reason=AdmissionReason.DISCOVERY_IDENTITY)
    elif result.get("pid") != str(pid):
        raise Unavailable("discovery record does not identify the managed PID",
                          reason=AdmissionReason.DISCOVERY_IDENTITY)
    return result


def loopback_listeners(pid, port):
    proc = Path(f"/proc/{pid}")
    links = (entry.readlink().name for entry in (proc / "fd").iterdir())
    owned = {name[8:-1] for name in links if re.fullmatch(r"socket:\[\d+\]", name)}
    found = []
    for table in ("tcp", "tcp6"):
        for line in (proc / "net" / table).read_text().splitlines()[1:]:
            columns = line.split()
            address, number = columns[1].split(":")
            if columns[3] != "0A" or int(number, 16) != port:
                continue
            raw = bytes.fromhex(address)
            # Linux renders each 32-bit word in native byte order.
            raw = b"".join(int.from_bytes(raw[i:i + 4], "big").to_bytes(4, sys.byteorder)
                           for i in range(0, len(raw), 4))
            addr = ipaddress.ip_address(raw)
            # gRPC can bind an IPv4 loopback endpoint using a dual-stack socket.
            # Normalize the IPv4 address before checking loopback and building the destination.
            if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
                addr = addr.ipv4_mapped
            if not addr.is_loopback:
                raise Unavailable("controller listener is not loopback", reason=AdmissionReason.LISTENER_NONLOOPBACK)
            if columns[9] not in owned:
                raise Unavailable("controller listener has a foreign owner", reason=AdmissionReason.LISTENER_FOREIGN)
            found.append(f"[{addr}]:{port}" if addr.version == 6 else f"{addr}:{port}")
    if not found:
        raise Unavailable("controller listener is absent", reason=AdmissionReason.LISTENER_ABSENT)
    if len(found) != 1:
        raise Unavailable("more than one owned controller listener", reason=AdmissionReason.LISTENER_MULTIPLE)
    return found[0]


def endpoint(config, pid):
    if config.get("grpc.server_cert") or config.get("grpc.ca_root") or config.get("grpc.address"):
        raise Unavailable("explicit address or TLS needs the runner's existing verifying client",
                          reason=AdmissionReason.CONTROLLER_ADDRESS_POLICY)
    if not re.fullmatch(r"[!-~]{32,256}", config.get("grpc.token", "")):
        raise Unavailable("existing protected stock token unavailable; no auth changes attempted",
                          reason=AdmissionReason.CONTROLLER_TOKEN)
    port = config.get("grpc.port", "")
    if not port.isascii() or not port.isdecimal() or not 1 <= int(port) <= 65535:
        raise Unavailable("no stock controller port in the owned discovery record",
                          reason=AdmissionReason.CONTROLLER_PORT)
    return loopback_listeners(pid, int(port))


def capture(target, token, session=None, stock_proto=None, trace=None, *, png=None):
    try:
        import grpc
        from aemu.proto.emulator_controller_pb2 import DESCRIPTOR, ImageFormat
        from aemu.proto.emulator_controller_pb2_grpc import EmulatorControllerStub
    except ImportError:
        raise Unavailable("runner has no existing grpcio and stock aemu-grpc bindings") from None
    if session is not None:
        from rendezvous import verify_stock_proto
        verify_stock_proto(stock_proto, DESCRIPTOR)
    credentials = grpc.composite_channel_credentials(
        grpc.local_channel_credentials(grpc.LocalConnectionType.LOCAL_TCP),
        grpc.access_token_call_credentials(token),
    )
    if png is not None and (session is None or stock_proto is None or trace is None):
        raise ValueError("Inline PNG requires the owned full calibration session")
    if png is None:
        request = ImageFormat(format=ImageFormat.RGB888, display=0)
    else:
        from inline_png import request as png_request

        request = png_request(ImageFormat)
    images = []
    with grpc.secure_channel(target, credentials, options=[
        ("grpc.max_receive_message_length", FRAME_BYTES + 65536), ("grpc.enable_http_proxy", 0),
    ]) as channel:
        try:
            grpc.channel_ready_future(channel).result(timeout=2)
            stub = EmulatorControllerStub(channel)
            if session is not None:
                session.coordinate(session.wait_ready)
                if trace is not None:
                    session.coordinate(trace.start, session.attempt)
                session.coordinate(session.begin)
                if trace is not None:
                    session.coordinate(trace.bind_stream, session.started)
            # One bounded RPC, no input, no restart, no stream retries.
            stream = stub.streamScreenshot(request, timeout=1.2)
            try:
                for image in stream:
                    received = time.monotonic_ns()
                    pixels = image.image
                    if ((image.format.width, image.format.height, image.format.format)
                            != (WIDTH, HEIGHT, request.format) or image.timestampUs <= 0):
                        raise Unavailable("Controller did not supply the expected native display format")
                    if ((png is None and len(pixels) != FRAME_BYTES)
                            or (png is not None and not 45 <= len(pixels) <= FRAME_BYTES + 65536)):
                        raise Unavailable("Controller did not supply a bounded complete image body")
                    images.append((image.seq, image.timestampUs, received, pixels))
                    if session is not None:
                        if image.format.display != 0 or image.format.transport.channel != 0:
                            raise ValueError("Expected the primary inline capture")
                        if png is None:
                            session.coordinate(session.frame, *images[-1])
                        else:
                            png.receive(session, images[-1])
                    if len(images) == MAX_FRAMES:
                        break
            except grpc.RpcError as error:
                if error.code() != grpc.StatusCode.DEADLINE_EXCEEDED:
                    raise
            finally:
                stream.cancel()
        except grpc.FutureTimeoutError:
            raise Unavailable("protected local controller channel did not become ready") from None
        except grpc.RpcError:
            raise Unavailable("authenticated controller rejected or lost the screenshot stream") from None
    if not images:
        raise Unavailable("protected stream returned no original frames")
    if png is not None:
        png.finish(session, images)
    return images


def write_originals(path, owner, target, images, *, png=None):
    path.mkdir(mode=0o700, exist_ok=False)
    samples = []
    extension = "rgb" if png is None else "png"
    for index, (sequence, stamp, receipt, pixels) in enumerate(images):
        name = f"{index:03d}.{extension}"
        (path / name).write_bytes(pixels)
        samples.append({"file": name, "sha256": sha256(pixels).hexdigest(), "seq": sequence,
                        "host_before_copy_unix_us": stamp, "host_received_monotonic_ns": receipt})
        if png is not None:
            samples[-1].update(bytes=len(pixels), host_received_wall_ms=png.received_wall_ms[index],
                               host_png_decoded_monotonic_ns=png.decoded_ns[index])
    sequence_steps = [b["seq"] - a["seq"] for a, b in zip(samples, samples[1:])]
    receipt = {
        "owner": owner, "endpoint": target, "width": WIDTH, "height": HEIGHT,
        "format": "RGB888" if png is None else "PNG", "physical_timeline": "unverified",
        "missing_reported_sequences": sum(max(0, count - 1) for count in sequence_steps),
        "repeated_or_reversed_sequences": sum(count <= 0 for count in sequence_steps),
        "samples": samples,
    }
    if png is not None:
        receipt.update(frame_limit_reached=len(images) == MAX_FRAMES,
                       stream_drained_monotonic_ns=png.stream_drained_ns)
    (path / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")


def main(*, trace_lease=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner-script", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--authorized-capture-output", type=Path, help="record short RGB capability sample")
    parser.add_argument("--calibration-project", type=Path)
    parser.add_argument("--calibration-nonce")
    parser.add_argument("--stock-proto", type=Path)
    parser.add_argument("--trace-output", type=Path)
    parser.add_argument("--stock-inline-png", action="store_true")
    args = parser.parse_args()
    session = None
    trace = None
    rendezvous_requested = any((args.calibration_project, args.calibration_nonce, args.stock_proto, args.trace_output))
    if rendezvous_requested and not all((
        args.calibration_project, args.calibration_nonce, args.stock_proto, args.authorized_capture_output
    )):
        parser.error("Calibrating requires private project, nonce, stock proto and authorized original output")
    if args.trace_output is not None and (
        trace_lease is None or args.trace_output.resolve() == args.authorized_capture_output.resolve()
        or args.trace_output.parent.resolve() != args.authorized_capture_output.parent.resolve()
    ):
        parser.error("Trace capture requires a caller-owned ADB lease and a distinct sibling output directory")
    lease = trace_lease if args.trace_output is not None else None
    if args.stock_inline_png and (lease is None or not rendezvous_requested):
        parser.error("Inline PNG requires the owned stock calibration callback")
    png = None
    if args.stock_inline_png:
        from inline_png import PngObservation

        png = PngObservation()
    try:
        if lease is None and not shutil.which("adb"):
            raise Unavailable("adb is unavailable in this environment")
        owner = identity(args.owner_script, lease)
        config = manifest(args.manifest, owner["pid"], stock=lease is not None)
        target = endpoint(config, owner["pid"])
        if args.authorized_capture_output is None:
            print(json.dumps({"owner": owner, "endpoint": target, "capture": "not requested"}))
            return
        if args.authorized_capture_output.exists():
            raise Unavailable("use a new private capture directory")
        if shutil.disk_usage(args.authorized_capture_output.parent).free < FRAME_BYTES * MAX_FRAMES * 2:
            raise Unavailable("insufficient scratch space for bounded originals")
        if rendezvous_requested:
            from rendezvous import Rendezvous
            session = Rendezvous(args.calibration_project, args.calibration_nonce)
        if args.trace_output is not None:
            from trace_capture import TraceCapture
            trace = TraceCapture(args.trace_output, lease, owner, args.calibration_nonce)
        images = capture(target, config["grpc.token"], session, args.stock_proto, trace, png=png)
        current = identity(args.owner_script, lease)
        current_config = manifest(args.manifest, owner["pid"], stock=lease is not None)
        if (current != owner or endpoint(current_config, owner["pid"]) != target
                or current_config["grpc.token"] != config["grpc.token"]):
            raise Unavailable("owned launcher, boot or controller changed during sampling")
        write_originals(args.authorized_capture_output, owner, target, images, png=png)
        rendezvous_ok = session is None or session.finish(args.authorized_capture_output)
        trace_ok = trace is None or trace.finish()
        if not rendezvous_ok or not trace_ok:
            raise Unavailable("incomplete calibration; validated originals and separate receipts retained")
        media = "RGB" if png is None else "PNG"
        print(f"Retained {len(images)} initial host {media} originals. Physical cadence remains unverified.")
    except Unavailable as error:
        parser.exit(2, f"Unverified: {error}\n")
    except (OSError, ValueError, subprocess.SubprocessError):
        # RPC metadata and the discovery manifest can contain protected credentials.
        parser.exit(2, "Unverified: existing owned runner metadata is unavailable or invalid\n")
    finally:
        if trace is not None and not trace.finished:
            trace.finish()


if __name__ == "__main__":
    main()
