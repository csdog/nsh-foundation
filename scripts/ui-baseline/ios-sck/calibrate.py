"""Exercise one original Simulator window capture using a native calibration guest."""

from hashlib import sha256
import json
import os
import re
from pathlib import Path
import secrets
import signal
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, monotonic_ns, sleep
from uuid import UUID

from PIL import Image, ImageChops

from verify_calibration import DEVICE_TYPE, RUNTIME, device_state, grid_value, terminal_boot, verify

HERE = Path(__file__).resolve().parent
GUEST_BUNDLE = "com.nshfoundation.sckcalibration"
GUEST_RECEIPT = "guest-callbacks.json"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def write_json(path, item):
    with path.open("x") as stream:
        json.dump(item, stream, indent=2, sort_keys=True)
        stream.write("\n")


class RunBudget:
    """Reserve a separate cleanup interval and cancel only acquisition."""

    def __init__(self, cancelled, acquisition=245, cleanup=60):
        self.cancelled = cancelled
        self.deadline = monotonic() + acquisition
        self.cleanup = cleanup
        self.cleaning = False

    def begin_cleanup(self):
        self.cleaning = True
        self.deadline = monotonic() + self.cleanup

    def check(self):
        require(self.cleaning or not self.cancelled.is_set(), "Calibration cancelled")
        require(monotonic() < self.deadline, "Calibration phase budget exhausted")

    def wait_for(self, condition, seconds, message):
        local_deadline = monotonic() + seconds
        while True:
            self.check()
            require(monotonic() < local_deadline, message)
            if condition():
                return
            sleep(.025)

    def wait_for_exit(self, process, seconds, message):
        self.wait_for(lambda: process.poll() is not None, seconds, message)
        return process.returncode


def stop(process, *, group=True):
    if process.poll() is not None:
        return
    send = (lambda sig: os.killpg(process.pid, sig)) if group else process.send_signal
    try:
        send(signal.SIGTERM)
        process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        send(signal.SIGKILL)
        process.wait(timeout=2)
    except ProcessLookupError:
        process.wait(timeout=2)


def command(budget, folder, label, argv, seconds=10):
    budget.check()
    with (folder / f"{label}.stdout").open("xb") as out, (folder / f"{label}.stderr").open("xb") as err:
        process = subprocess.Popen(argv, stdout=out, stderr=err, start_new_session=True)
        try:
            rc = budget.wait_for_exit(process, seconds, f"{label} exceeded its deadline")
            require(rc == 0, f"{label} exited unsuccessfully")
        finally:
            stop(process)
    return (folder / f"{label}.stdout").read_text()


def simctl(budget, folder, label, arguments, seconds=10):
    return command(budget, folder, label, ["/usr/bin/xcrun", "simctl", *arguments], seconds)


def parse_devices(raw):
    devices = json.loads(raw)["devices"]
    return [(runtime, row) for runtime, rows in devices.items() for row in rows]


def owned_device(budget, folder, stage, udid, name):
    all_devices = parse_devices(simctl(budget, folder, f"{stage}-devices", ["list", "-j", "devices"]))
    matches = [(runtime, row) for runtime, row in all_devices if row["udid"] == udid or row["name"] == name]
    require(len(matches) == 1, f"{stage}: expected exactly one device with owned UUID or name")
    runtime, device = matches[0]
    home = Path.home().resolve() / "Library/Developer/CoreSimulator/Devices" / udid / "data"
    require(runtime == RUNTIME and device["udid"] == udid and device["name"] == name
            and device["deviceTypeIdentifier"] == DEVICE_TYPE and device["isAvailable"] is True
            and Path(device["dataPath"]) == home and home.resolve() == home,
            f"{stage}: unproven Simulator ownership")
    require(all(item["state"] == "Shutdown" for _, item in all_devices if item["udid"] != udid),
            f"{stage}: another Simulator is active")
    return device


def build_guest(budget, folder, build):
    app = build / "CalibrationGuest.app"
    app.mkdir()
    source = HERE / "CalibrationGuest.swift"
    plist = (HERE / "CalibrationGuest-Info.plist").read_bytes()
    (app / "Info.plist").write_bytes(plist)
    executable = app / "CalibrationGuest"
    arch = os.uname().machine
    require(arch in ("arm64", "x86_64"), "Unsupported Simulator host architecture")
    xcrun = ["/usr/bin/xcrun", "--sdk", "iphonesimulator"]
    sdk = command(budget, folder, "guest-sdk", [*xcrun, "--show-sdk-path"]).strip()
    require(Path(sdk).is_absolute() and Path(sdk).is_dir(), "The selected iOS Simulator SDK is missing")
    target = f"{arch}-apple-ios18.0-simulator"
    command(budget, folder, "guest-build", [*xcrun, "swiftc", "-swift-version", "5", "-parse-as-library",
            "-O", "-target", target, "-sdk", sdk, source, "-o", executable], 35)
    command(budget, folder, "guest-sign", ["/usr/bin/codesign", "--force", "--sign", "-", app])
    write_json(folder / "guest-build.json", {
        "bundle": GUEST_BUNDLE, "target": target, "sdk": sdk,
        "source_sha256": sha256(source.read_bytes()).hexdigest(),
        "plist_sha256": sha256(plist).hexdigest(),
        "executable_sha256": sha256(executable.read_bytes()).hexdigest(),
    })
    return app


def guest_documents(raw, device_home):
    container = Path(raw.strip())
    apps = device_home / "Containers/Data/Application"
    require(container.parent == apps and str(UUID(container.name)).upper() == container.name
            and container.resolve(strict=True) == container and container.is_dir(),
            "Guest data container is outside the owned Simulator or is not canonical")
    documents = container / "Documents"
    documents.mkdir(exist_ok=True)
    require(documents.is_dir() and documents.resolve(strict=True) == documents,
            "Guest Documents directory is not canonical")
    require(all(not os.path.lexists(documents / name) for name in ("ready", "release", GUEST_RECEIPT)),
            "Guest data container has a prior calibration witness")
    return documents


def read_bounded_file(path, limit):
    try:
        handle = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    with os.fdopen(handle, "rb") as stream:
        metadata = os.fstat(stream.fileno())
        require(stat.S_ISREG(metadata.st_mode) and 0 < metadata.st_size <= limit,
                f"Unexpected bounded file {path.name}")
        data = stream.read(limit + 1)
        require(len(data) == metadata.st_size, f"Bounded file changed while reading {path.name}")
        return data


def release_guest(documents, nonce):
    # An exclusive hard link publishes the completed file atomically without replacing a prior release.
    pending = documents / "host-release.pending"
    with pending.open("xb") as original:
        original.write(nonce.encode("ascii"))
    try:
        os.link(pending, documents / "release")
    finally:
        pending.unlink()


def launch_guest(budget, folder, udid, device_home, app, nonce):
    simctl(budget, folder, "guest-install", ["install", udid, app], 20)
    data_argument = ["get_app_container", udid, GUEST_BUNDLE, "data"]
    documents = guest_documents(simctl(budget, folder, "guest-container", data_argument), device_home)
    launched = simctl(budget, folder, "guest-launch",
                      ["launch", udid, GUEST_BUNDLE, "--calibration-nonce", nonce], 20).strip()
    match = re.fullmatch(re.escape(GUEST_BUNDLE) + r": ([1-9][0-9]*)", launched)
    require(match is not None, "Native calibration launch did not return the owned bundle and PID")
    write_json(folder / "guest-launch.json", {
        "udid": udid, "bundle": GUEST_BUNDLE, "pid": int(match[1]), "nonce": nonce,
        "documents": str(documents),
    })
    return documents


def wait_for_window(budget, folder, binary, app, name, simulator):
    limit = monotonic() + 20
    round_number = 0
    while monotonic() < limit:
        round_number += 1
        require(simulator.poll() is None, "Owned Simulator GUI exited before showing its device")
        raw = command(budget, folder, f"window-{round_number:02d}", [binary, "--simulator-windows"], 5)
        inventory = json.loads(raw)
        applications, windows = inventory["applications"], inventory["windows"]
        if not applications and not windows:
            sleep(.25)
            continue
        require(len(applications) == 1 and applications[0]["pid"] == simulator.pid
                and Path(applications[0]["bundle"]).resolve() == app,
                "Simulator process does not match the selected Xcode application")
        matches = [row for row in windows if row["title"] == name]
        if len(matches) == 1:
            window = matches[0]
            require(len(windows) == 1 and window["pid"] == applications[0]["pid"]
                    and window["id"] > 0 and window["frame"][2] > 0 and window["frame"][3] > 0,
                    "Exact Simulator window is not isolated, visible, or owned")
            return window
        sleep(.25)
    raise RuntimeError("No unique on-screen Simulator window has the exact ephemeral device name")


def canvas_grid(image):
    rgba = image.convert("RGBA")
    red, green, blue, alpha = rgba.split()
    high = [0] * 180 + [255] * 76
    dark = [255] * 64 + [0] * 192
    opaque = [0] * 255 + [255]
    mask = ImageChops.multiply(ImageChops.multiply(red.point(high), blue.point(high)),
                               ImageChops.multiply(green.point(dark), alpha.point(opaque)))
    bounds = mask.getbbox()
    require(bounds is not None, "Original screenshot has no opaque magenta canvas guide")
    left, top, right, bottom = bounds
    center_x, center_y = (left + right) // 2, (top + bottom) // 2
    horizontal = [x for x in range(left, right) if not mask.getpixel((x, center_y))]
    vertical = [y for y in range(top, bottom) if not mask.getpixel((center_x, y))]
    require(horizontal and vertical and horizontal == list(range(horizontal[0], horizontal[-1] + 1))
            and vertical == list(range(vertical[0], vertical[-1] + 1)), "Canvas guide contains gaps")
    x, y = horizontal[0], vertical[0]
    width, height = len(horizontal), len(vertical)
    require(left < x and top < y and x + width < right and y + height < bottom
            and 2 <= width / height <= 3, "Canvas guide is outside the expected original geometry")
    return x, y, width, height


def first_frame(folder):
    transcript = folder / "frames.jsonl"
    if not transcript.is_file():
        return None
    for line in transcript.read_bytes().splitlines(keepends=True):
        if not line.endswith(b"\n"):
            return None
        row = json.loads(line)
        if row["complete"]:
            return row
    return None


def ready_grid(image, nonce):
    rgba = image.convert("RGBA")
    grid = canvas_grid(rgba)

    def rgb(x, y):
        pixel = rgba.getpixel((x, y))
        require(pixel[3] == 255, "Ready witness pixel is translucent")
        return pixel[:3]

    require(grid_value(rgb, grid, rgba.size, nonce) == 0, "Original source is not in the fresh ready state")
    return grid


def guides(folder, nonce):
    with Image.open(folder / "guest-anchor.png") as guest:
        guest_grid = ready_grid(guest, nonce)
    row = first_frame(folder)
    require(row is not None and row["raw_offset"] == 0, "Missing first original complete window frame")
    with (folder / "frames.bgra").open("rb") as stream:
        data = stream.read(row["raw_length"])
    require(sha256(data).hexdigest() == row["raw_sha256"], "First original window frame hash differs")
    size = row["geometry"]["width"], row["geometry"]["height"]
    image = Image.frombytes("RGBA", size, data, "raw", "BGRA")
    return guest_grid, ready_grid(image, nonce)


def capture(budget, folder, binary, udid, nonce, window, documents):
    original = folder / "original"
    nonce_bytes = nonce.encode("ascii")
    budget.wait_for(lambda: read_bounded_file(documents / "ready", len(nonce_bytes)) == nonce_bytes, 20,
                    "Owned native guest did not show its fresh nonce")
    released = False
    args = [binary, "--managed-calibration", udid, RUNTIME, str(window["id"]), str(window["pid"]),
            window["title"], nonce, original]
    with (folder / "capture.stdout").open("xb") as out, (folder / "capture.stderr").open("xb") as err:
        process = subprocess.Popen(args, stdout=out, stderr=err, start_new_session=True)
        try:
            limit = monotonic() + 35
            while monotonic() < limit and process.poll() is None:
                budget.check()
                first = first_frame(original)
                if first:
                    guest_grid, window_grid = guides(original, nonce)
                    write_json(folder / "release.json", {
                        "nonce": nonce, "udid": udid, "window_id": window["id"],
                        "ready_frame_sha256": first["raw_sha256"], "guest_grid": guest_grid,
                        "window_grid": window_grid, "host_monotonic_ns": monotonic_ns(),
                    })
                    release_guest(documents, nonce)
                    released = True
                    break
                sleep(.015)
            require(released, "Recorder did not copy a complete ready frame before deadline")
            rc = budget.wait_for_exit(process, 35, "Managed recorder exceeded its deadline")
            require(rc == 0, "Managed recorder did not finish successfully")
            payload = None

            def receipt_arrived():
                nonlocal payload
                payload = read_bounded_file(documents / GUEST_RECEIPT, 16_384)
                return payload is not None

            budget.wait_for(receipt_arrived, 2, "No original native guest frame callback receipt")
            with (folder / GUEST_RECEIPT).open("xb") as receipt:
                receipt.write(payload)
        finally:
            stop(process)
    proof = verify(original, guest_grid, window_grid, udid, window["id"], window["pid"], nonce,
                   folder / GUEST_RECEIPT)
    require(proof["status"] == "calibration-only", "Unexpected verifier result")
    return proof


def local_device(udid, name, home):
    require(home.name == "data" and home.parent.name == udid
            and home.is_dir() and home.resolve(strict=True) == home, "Owned Simulator data path changed")
    data = read_bounded_file(home.parent / "device.plist", 65_536)
    require(data is not None, "Missing owned device.plist")
    return device_state(data, udid, name, RUNTIME), data

def cleanup_device(budget, folder, udid, name, home, shutdown_state):
    state, original = local_device(udid, name, home)
    (folder / "cleanup-before.plist").write_bytes(original)
    if state != shutdown_state:
        try:
            simctl(budget, folder, "shutdown", ["shutdown", udid], 12)
        except RuntimeError:
            # A state transition can race the direct command. Never delete without rechecking.
            budget.check()
        budget.wait_for(lambda: local_device(udid, name, home)[0] == shutdown_state, 23,
                        "Owned Simulator did not reach its proved Shutdown state")
    state, original = local_device(udid, name, home)
    require(state == shutdown_state, "Owned Simulator left Shutdown before deletion")
    (folder / "cleanup-shutdown.plist").write_bytes(original)
    simctl(budget, folder, "delete", ["delete", udid], 12)
    budget.wait_for(lambda: not os.path.lexists(home.parent), 8,
                    "Owned Simulator path still exists after deletion")
    write_json(folder / "cleanup-deleted.json", {"udid": udid, "removed_path": str(home.parent)})


def calibrate(folder, binary, build, budget):
    nonce = secrets.token_hex(4)
    name = f"NSH SCK Calibration {nonce}"
    initial = json.loads(command(budget, folder, "before-windows", [binary, "--simulator-windows"]))
    require(initial == {"applications": [], "windows": []}, "Another Simulator application is already running")
    runtimes = json.loads(simctl(budget, folder, "runtimes", ["list", "-j", "runtimes"]))["runtimes"]
    matching = [row for row in runtimes if row["identifier"] == RUNTIME and row["isAvailable"] is True]
    require(len(matching) == 1, "The exact iOS 26.2 runtime is unavailable")
    existing = parse_devices(simctl(budget, folder, "initial-devices", ["list", "-j", "devices"]))
    require(all(row["state"] == "Shutdown" and row["name"] != name for _, row in existing),
            "Another device is active or owns the generated calibration name")
    previous_ids = {row["udid"] for _, row in existing}
    developer = Path(command(budget, folder, "developer-dir", ["/usr/bin/xcode-select", "-p"]).strip()).resolve()
    app = (developer / "Applications/Simulator.app").resolve(strict=True)
    executable = app / "Contents/MacOS/Simulator"
    require(executable.is_file() and executable.resolve() == executable, "Unexpected Simulator executable")
    guest = build_guest(budget, folder, build)

    def created_uuid(raw):
        created = raw.strip()
        udid = str(UUID(created)).upper()
        require(created == udid and udid not in previous_ids, "Simulator creation did not return a unique new UUID")
        return udid

    def admission(udid):
        device = owned_device(budget, folder, "created", udid, name)
        require(device["state"] == "Shutdown", "Newly created Simulator is already active")
        home = Path(device["dataPath"])
        shutdown_state, original = local_device(udid, name, home)
        require(shutdown_state != 3, "The local Simulator state is already Booted")
        (folder / "created-device.plist").write_bytes(original)
        return home, shutdown_state

    try:
        udid = created_uuid(simctl(budget, folder, "create", ["create", name, DEVICE_TYPE, RUNTIME], 30))
    except (OSError, ValueError, RuntimeError) as error:
        budget.begin_cleanup()
        write_json(folder / "capture-failure.json", {"detail": str(error)})
        try:
            udid = created_uuid((folder / "create.stdout").read_text())
            home, shutdown_state = admission(udid)
        except (OSError, ValueError, RuntimeError):
            # Without the exact preboot identity, leave the ephemeral device to the runner.
            raise error
        cleanup_device(budget, folder, udid, name, home, shutdown_state)
        raise
    simulator = None
    owned = None
    try:
        owned = admission(udid)
        home, _ = owned
        boot = simctl(budget, folder, "bootstatus", ["bootstatus", udid, "-b"], 140)
        terminal_boot(boot, udid, name)
        initial = json.loads(command(budget, folder, "prelaunch-windows", [binary, "--simulator-windows"]))
        require(initial == {"applications": [], "windows": []}, "Another Simulator application appeared")
        budget.check()
        with (folder / "simulator.stdout").open("xb") as out, (folder / "simulator.stderr").open("xb") as err:
            simulator = subprocess.Popen([executable, "-CurrentDeviceUDID", udid], stdout=out, stderr=err)
        window = wait_for_window(budget, folder, binary, app, name, simulator)
        write_json(folder / "owned-window.json", window)
        # The first exact HOME lookup can still be cold after the terminal bootstatus.
        reported_home = simctl(budget, folder, "booted-home", ["getenv", udid, "HOME"], 75)
        require(reported_home == str(home) + "\n", "Booted Simulator HOME changed")
        state, original = local_device(udid, name, home)
        require(state == 3, "The direct Simulator device.plist is not Booted")
        (folder / "booted-device.plist").write_bytes(original)
        documents = launch_guest(budget, folder, udid, home, guest, nonce)
        proof = capture(budget, folder, binary, udid, nonce, window, documents)
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        write_json(folder / "capture-failure.json", {"detail": str(error)})
        raise
    finally:
        budget.begin_cleanup()
        try:
            if simulator is not None:
                # The direct child PID exists even when window identity could not be observed.
                stop(simulator, group=False)
        finally:
            if owned is not None:
                cleanup_device(budget, folder, udid, name, *owned)
    write_json(folder / "calibration-proof.json", proof)
    return len(proof["all_complete_frames"])


def run_calibration(archive, binary):
    archive.mkdir()
    cancelled = Event()
    signals = (signal.SIGINT, signal.SIGTERM)
    old_handlers = {sig: signal.signal(sig, lambda *_: cancelled.set()) for sig in signals}
    try:
        with TemporaryDirectory(prefix="ios-sck-guest-") as build:
            count = calibrate(archive, binary, Path(build), RunBudget(cancelled))
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        write_json(archive / "outcome.json", {"status": "unverified", "detail": str(error)})
        print(f"Calibration unverified: {error}", file=sys.stderr)
        return {"status": "unverified"}
    finally:
        for sig, handler in old_handlers.items():
            signal.signal(sig, handler)
    write_json(archive / "outcome.json", {"status": "calibration-only", "complete_frames": count})
    return {"status": "calibration-only", "complete_frames": count}
