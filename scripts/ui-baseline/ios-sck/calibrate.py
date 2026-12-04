"""Exercise one original Simulator window capture using a native calibration guest."""

from contextlib import suppress
from hashlib import sha256
import json
import os
import re
from pathlib import Path
import plistlib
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

from verify_calibration import (DEVICE_TYPE, RUNTIME, SHUTDOWN, UUID_NAME, device_state, fresh_created_uuid,
                                grid_value, terminal_boot, verify)

HERE = Path(__file__).resolve().parent
GUEST_BUNDLE = "com.nshfoundation.sckcalibration"
GUEST_RECEIPT = "guest-callbacks.json"
DRAW_CHANNEL = "draw-observation"
# Leave headroom for optical replay and the unchanged final stock checks after
# the two bounded post-capture calls. This cannot guarantee host scheduling.
DRAW_MIN_REMAINING = 15
DISPLAY_STILL_BUDGET = 8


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


def snapshot_device_set(device_set):
    require(device_set.resolve() == device_set, "The account's default Simulator device set is not canonical")
    if not device_set.exists():
        return []
    require(device_set.is_dir(), "The Simulator device set is not a directory")
    return sorted({sha256(path.name.upper().encode("ascii")).hexdigest()
                   for path in device_set.iterdir() if UUID_NAME.fullmatch(path.name)})


def build_guest(budget, folder, build, bundle=GUEST_BUNDLE, *, swift_seconds=35):
    app = build / "CalibrationGuest.app"
    app.mkdir()
    source = HERE / "CalibrationGuest.swift"
    plist = (HERE / "CalibrationGuest-Info.plist").read_bytes()
    if bundle != GUEST_BUNDLE:
        manifest = plistlib.loads(plist)
        manifest["CFBundleIdentifier"] = bundle
        plist = plistlib.dumps(manifest)
    (app / "Info.plist").write_bytes(plist)
    executable = app / "CalibrationGuest"
    arch = os.uname().machine
    require(arch in ("arm64", "x86_64"), "Unsupported Simulator host architecture")
    xcrun = ["/usr/bin/xcrun", "--sdk", "iphonesimulator"]
    sdk = command(budget, folder, "guest-sdk", [*xcrun, "--show-sdk-path"]).strip()
    require(Path(sdk).is_absolute() and Path(sdk).is_dir(), "The selected iOS Simulator SDK is missing")
    target = f"{arch}-apple-ios18.0-simulator"
    command(budget, folder, "guest-build", [*xcrun, "swiftc", "-swift-version", "5", "-parse-as-library",
            "-O", "-target", target, "-sdk", sdk, source, "-o", executable], swift_seconds)
    command(budget, folder, "guest-sign", ["/usr/bin/codesign", "--force", "--sign", "-", app])
    write_json(folder / "guest-build.json", {
        "bundle": bundle, "target": target, "sdk": sdk,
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


def read_bounded_file(path, limit, *, dir_fd=None):
    try:
        handle = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)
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


def install_guest(budget, folder, udid, device_home, app, bundle):
    simctl(budget, folder, "guest-install", ["install", udid, app], 20)
    data_argument = ["get_app_container", udid, bundle, "data"]
    return guest_documents(simctl(budget, folder, "guest-container", data_argument), device_home)


def launch_guest(budget, folder, udid, device_home, app, nonce, *, bundle=GUEST_BUNDLE, documents=None,
                 observe_draws=False):
    if documents is None:
        documents = install_guest(budget, folder, udid, device_home, app, bundle)
    arguments = ["launch", udid, bundle, "--calibration-nonce", nonce]
    if observe_draws:
        arguments.append("--observe-calibration-draws")
    launched = simctl(budget, folder, "guest-launch", arguments, 20).strip()
    match = re.fullmatch(re.escape(bundle) + r": ([1-9][0-9]*)", launched)
    require(match is not None, "Native calibration launch did not return the owned bundle and PID")
    write_json(folder / "guest-launch.json", {
        "udid": udid, "bundle": bundle, "pid": int(match[1]), "nonce": nonce,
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


def record_draw_outcome(folder, outcome):
    try:
        write_json(folder / "draw-observation-outcome.json", {"scope": "calibration-guest-only", **outcome})
    except OSError as error:
        print(f"Could not retain optional iOS draw outcome: {error}", file=sys.stderr)


def close_draw_directory(fd):
    if fd is not None:
        try:
            os.close(fd)
        except OSError as error:
            print(f"Could not close optional iOS draw directory: {error}", file=sys.stderr)


def retain_draw_directory(folder, documents):
    """Open each path component without symlinks, then keep the private channel open."""
    parent = None
    channel = None
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    try:
        require(documents.is_absolute() and ".." not in documents.parts, "Draw directory path is not canonical")
        parent = os.open(documents.anchor, flags)
        for part in documents.parts[1:]:
            child = os.open(part, flags, dir_fd=parent)
            close_draw_directory(parent)
            parent = child
        os.mkdir(DRAW_CHANNEL, mode=0o700, dir_fd=parent)
        channel = os.open(DRAW_CHANNEL, flags, dir_fd=parent)
        metadata = os.fstat(channel)
        require(metadata.st_uid == os.geteuid() and stat.S_IMODE(metadata.st_mode) == 0o700,
                "Draw channel is not private and owned by the runner account")
        return channel
    except (OSError, RuntimeError) as error:
        close_draw_directory(channel)
        record_draw_outcome(folder, {"status": "unverified", "reason": str(error)})
        return None
    finally:
        close_draw_directory(parent)


def draw_observation(budget, folder, documents, directory_fd, udid, nonce, callback_original):
    """Request one guest receipt after the recorder has exited."""
    try:
        launch = json.loads(read_bounded_file(folder / "guest-launch.json", 4096))
        directory = os.fstat(directory_fd)
        require(launch["documents"] == str(documents) and launch["nonce"] == nonce and launch["udid"] == udid
                and type(launch["pid"]) is int and launch["pid"] > 0
                and re.fullmatch(r"[0-9a-f]{8}", nonce) and stat.S_ISDIR(directory.st_mode)
                and not os.listdir(directory_fd),
                "Draw observation is outside the original private guest session")
        require(read_bounded_file(folder / "guest-launch.stdout", 4096).decode().strip()
                == f"{launch['bundle']}: {launch['pid']}", "Draw observation launch PID was not proved")
        request = f"{nonce}\n{secrets.token_hex(16)}\n".encode("ascii")
        budget.check()
        with (folder / "draw-request.txt").open("xb") as original:
            original.write(request)
        pending = "request.pending"
        pending_fd = os.open(pending, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory_fd)
        try:
            with os.fdopen(pending_fd, "wb") as original:
                original.write(request)
            os.link(pending, "request", src_dir_fd=directory_fd, dst_dir_fd=directory_fd, follow_symlinks=False)
        finally:
            os.unlink(pending, dir_fd=directory_fd)

        raw = None

        def received():
            nonlocal raw
            raw = read_bounded_file(Path("reply"), 4096, dir_fd=directory_fd)
            return raw is not None

        budget.wait_for(received, 2, "No post-capture draw acknowledgment arrived")
        with (folder / "guest-draw-observations.json").open("xb") as original:
            original.write(raw)
        receipt = json.loads(raw)
        require(receipt["run"] == nonce and receipt["request_sha256"] == sha256(request).hexdigest()
                and receipt["callback_sha256"] == sha256(callback_original).hexdigest()
                and receipt["bundle"] == launch["bundle"] and type(receipt["pid"]) is int
                and receipt["pid"] == launch["pid"], "Draw acknowledgment is not from the original calibration guest")
        require(type(receipt["directory_device"]) is type(receipt["directory_inode"]) is int
                and (receipt["directory_device"], receipt["directory_inode"]) == (directory.st_dev, directory.st_ino),
                "Draw acknowledgment used a different private directory")
        rows = receipt["draws"]
        require(type(rows) is list and 1 <= len(rows) <= 33, "Original draw records were empty or oversize")
        ordinals = [row["ordinal"] for row in rows]
        ticks = [row["mach_ticks"] for row in rows]
        require(ordinals[0] == 0 and all(type(n) is int and 0 <= n <= 32 for n in ordinals)
                and all(type(t) is int and 0 < t < 2**64 for t in ticks)
                and all(a < b for seq in (ordinals, ticks) for a, b in zip(seq, seq[1:])),
                "Original draw records are invalid or unordered")
        outcome = {"status": "guest-draw-observed", "original_sha256": sha256(raw).hexdigest()}
        # This post-capture comparison is capability evidence, without a bound on live event ordering.
        clock = {"status": "unverified"}
        guest_boot = receipt.get("kernel_boot_uuid")
        if isinstance(guest_boot, str) and UUID_NAME.fullmatch(guest_boot):
            try:
                budget.check()
                host_boot = subprocess.check_output(["/usr/sbin/sysctl", "-n", "kern.bootsessionuuid"],
                                                    timeout=2, text=True).strip()
                manifest = json.loads(read_bounded_file(folder / "original" / "capture.json", 4096))
                require(guest_boot.upper() == host_boot.upper()
                        and all(type(receipt.get(key)) is type(manifest.get(key)) is int and receipt[key] == manifest[key] > 0
                                for key in ("mach_timebase_numer", "mach_timebase_denom")),
                        "Guest boot UUID or Mach timebase differs from the recorder host")
                clock = {"status": "post-capture-match", "host_kernel_boot_uuid": host_boot}
            except (OSError, RuntimeError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
                clock["reason"] = str(error)
        else:
            clock["reason"] = "The guest did not report an available Darwin boot UUID"
        outcome["clock_capability"] = clock
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, AttributeError) as error:
        outcome = {"status": "unverified", "reason": str(error)}
    record_draw_outcome(folder, outcome)


def capture(budget, folder, binary, udid, nonce, window, documents, *, warm_stock=False, draw_directory_fd=None,
            display_inclusion=False):
    original = folder / "original"
    require(not display_inclusion or warm_stock, "Display inclusion requires an admitted warm stock Simulator")
    if display_inclusion:
        require(not os.path.lexists(original) and not os.path.lexists(documents / "release"),
                "Display inclusion requires a fresh original archive and guest release")
    nonce_bytes = nonce.encode("ascii")
    budget.wait_for(lambda: read_bounded_file(documents / "ready", len(nonce_bytes)) == nonce_bytes, 20,
                    "Owned native guest did not show its fresh nonce")
    released = False
    recorder_scope = "--warm-stock-calibration" if warm_stock else "--managed-calibration"
    if display_inclusion:
        recorder_scope = "--warm-stock-display-inclusion"
    stderr = folder / "capture.stderr"
    args = [binary, recorder_scope, udid, RUNTIME, str(window["id"]), str(window["pid"]),
            window["title"], nonce, original]
    with (folder / "capture.stdout").open("xb") as out, stderr.open("xb") as err:
        process = subprocess.Popen(args, stdout=out, stderr=err, start_new_session=True)
        retain_originals = False
        still_deadline = None
        stills_matched = False
        try:
            limit = monotonic() + 35
            while monotonic() < limit and process.poll() is None:
                budget.check()
                if display_inclusion and not stills_matched:
                    with stderr.open("rb") as transcript:
                        stages = transcript.read(4097)
                    require(len(stages) <= 4096, "Oversize display recorder stage transcript")
                    if still_deadline is None and b"capture-stage display-admission-start\n" in stages:
                        still_deadline = monotonic() + DISPLAY_STILL_BUDGET
                    require(still_deadline is None or monotonic() < still_deadline,
                            "Native display still admission exceeded its deadline")
                    stills_matched = (still_deadline is not None
                                      and b"capture-stage display-admission-matched\n" in stages)
                    if not stills_matched:
                        sleep(.015)
                        continue
                first = first_frame(original)
                if first:
                    if display_inclusion:
                        from warm_stock import display_inclusion_receipt

                        display_inclusion_receipt(original, window["frame"], first["raw_sha256"])
                    guest_grid, window_grid = guides(original, nonce)
                    if display_inclusion:
                        require(process.poll() is None, "Display recorder exited before the guest could start")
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
            retain_originals = True
        finally:
            try:
                stop(process)
            finally:
                if display_inclusion and not retain_originals:
                    with suppress(FileNotFoundError):
                        directory = os.open(original, os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY)
                        try:
                            for name in ("frames.bgra", "frames.jsonl"):
                                with suppress(FileNotFoundError):
                                    os.unlink(name, dir_fd=directory)
                        finally:
                            os.close(directory)
    if draw_directory_fd is not None:
        if budget.deadline - monotonic() >= DRAW_MIN_REMAINING:
            draw_observation(budget, folder, documents, draw_directory_fd, udid, nonce, payload)
        else:
            record_draw_outcome(folder, {"status": "unverified", "reason": "Reserved time for final stock checks"})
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
    developer = Path(command(budget, folder, "developer-dir", ["/usr/bin/xcode-select", "-p"]).strip()).resolve()
    app = (developer / "Applications/Simulator.app").resolve(strict=True)
    executable = app / "Contents/MacOS/Simulator"
    require(executable.is_file() and executable.resolve() == executable, "Unexpected Simulator executable")
    guest = build_guest(budget, folder, build)

    device_set = Path.home().resolve(strict=True) / "Library/Developer/CoreSimulator/Devices"
    command_args = ["create", name, DEVICE_TYPE, RUNTIME]
    existing = snapshot_device_set(device_set)
    write_json(folder / "device-set-before.json", {
        "device_set": str(device_set), "existing_uuid_sha256": existing, "create": command_args,
    })

    def admission(udid):
        home = device_set / udid / "data"
        shutdown_state, original = local_device(udid, name, home)
        require(shutdown_state == SHUTDOWN, "Newly created Simulator is not in Shutdown")
        (folder / "created-device.plist").write_bytes(original)
        return home, shutdown_state

    try:
        udid = fresh_created_uuid(simctl(budget, folder, "create", command_args, 30), existing)
    except (OSError, ValueError, RuntimeError) as error:
        budget.begin_cleanup()
        write_json(folder / "capture-failure.json", {"detail": str(error)})
        try:
            udid = fresh_created_uuid((folder / "create.stdout").read_text(), existing)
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


def run_calibration(archive, binary, *, procedure=calibrate):
    archive.mkdir()
    cancelled = Event()
    signals = (signal.SIGINT, signal.SIGTERM)
    old_handlers = {sig: signal.signal(sig, lambda *_: cancelled.set()) for sig in signals}
    try:
        with TemporaryDirectory(prefix="ios-sck-guest-") as build:
            count = procedure(archive, binary, Path(build), RunBudget(cancelled))
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        write_json(archive / "outcome.json", {"status": "unverified", "detail": str(error)})
        print(f"Calibration unverified: {error}", file=sys.stderr)
        return {"status": "unverified"}
    finally:
        for sig, handler in old_handlers.items():
            signal.signal(sig, handler)
    write_json(archive / "outcome.json", {"status": "calibration-only", "complete_frames": count})
    return {"status": "calibration-only", "complete_frames": count}
