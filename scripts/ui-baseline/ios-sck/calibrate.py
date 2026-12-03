"""Exercise one original simulator window capture using only a calibration page."""

from contextlib import contextmanager
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import signal
import subprocess
import sys
from threading import Event, Thread
from time import monotonic, monotonic_ns, sleep
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

from PIL import Image, ImageChops

from verify_calibration import grid_value, verify

RUNTIME = "com.apple.CoreSimulator.SimRuntime.iOS-26-2"
DEVICE_TYPE = "com.apple.CoreSimulator.SimDeviceType.iPhone-16-Pro-Max"
HERE = Path(__file__).parent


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


def owned_device(budget, folder, stage, udid, name, *, exclusive=True):
    all_devices = parse_devices(simctl(budget, folder, f"{stage}-devices", ["list", "-j", "devices"]))
    matches = [(runtime, row) for runtime, row in all_devices if row["udid"] == udid or row["name"] == name]
    require(len(matches) == 1, f"{stage}: expected exactly one device with owned UUID or name")
    runtime, device = matches[0]
    home = Path.home().resolve() / "Library/Developer/CoreSimulator/Devices" / udid / "data"
    require(runtime == RUNTIME and device["udid"] == udid and device["name"] == name
            and device["deviceTypeIdentifier"] == DEVICE_TYPE and device["isAvailable"] is True
            and Path(device["dataPath"]) == home and home.resolve() == home,
            f"{stage}: unproven Simulator ownership")
    require(not exclusive or all(item["state"] == "Shutdown" for _, item in all_devices if item["udid"] != udid),
            f"{stage}: another Simulator is active")
    return device


@contextmanager
def calibration_page(folder, nonce):
    page = (HERE / "calibration.html").read_bytes()
    ready, release, receipt = Event(), Event(), Event()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def route(self):
            query = urlsplit(self.path)
            return query.path if self.client_address[0] == "127.0.0.1" and parse_qs(query.query).get("run") == [nonce] else ""

        def send(self, code, payload=b"", kind="text/plain"):
            self.send_response(code)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self):
            route = self.route()
            if route == "/calibration.html":
                self.send(200, page, "text/html; charset=utf-8")
            elif route == "/release":
                ready.set()
                self.send(200 if release.is_set() else 204)
            else:
                self.send(404)

        def do_POST(self):
            size = self.headers.get("Content-Length", "")
            if self.route() != "/receipt" or not release.is_set() or not size.isdecimal() or not 0 < int(size) <= 16_384:
                self.send(404)
                return
            try:
                self.connection.settimeout(2)
                with (folder / "guest-callbacks.json").open("xb") as original:
                    original.write(self.rfile.read(int(size)))
            except (FileExistsError, TimeoutError):
                self.send(409)
                return
            receipt.set()
            self.send(200)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        http = Thread(target=server.serve_forever, daemon=True)
        http.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/calibration.html?run={nonce}&managed=1", ready, release, receipt
        finally:
            server.shutdown()
            http.join(timeout=2)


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


def capture(budget, folder, binary, udid, nonce, window, events):
    ready, release, receipt = events
    original = folder / "original"
    budget.wait_for(ready.is_set, 20, "Owned Safari did not show the local ready page")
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
                    release.set()
                    break
                sleep(.015)
            require(release.is_set(), "Recorder did not copy a complete ready frame before deadline")
            rc = budget.wait_for_exit(process, 35, "Managed recorder exceeded its deadline")
            require(rc == 0, "Managed recorder did not finish successfully")
            budget.wait_for(receipt.is_set, 2, "No original Safari frame callback receipt")
        finally:
            stop(process)
    proof = verify(original, guest_grid, window_grid, udid, window["id"], window["pid"], nonce,
                   folder / "guest-callbacks.json")
    require(proof["status"] == "calibration-only", "Unexpected verifier result")
    return proof


def cleanup_device(budget, folder, udid, name):
    checked = 0
    stopped_states = set()

    def shutdown_complete():
        nonlocal checked
        checked += 1
        state = owned_device(budget, folder, f"cleanup-{checked:02d}", udid, name, exclusive=False)["state"]
        if state == "Shutdown":
            return True
        require(state in ("Booted", "Booting", "Shutting Down"), f"Unexpected owned Simulator state {state}")
        if state in ("Booted", "Booting") and state not in stopped_states:
            stopped_states.add(state)
            try:
                simctl(budget, folder, f"shutdown-{checked:02d}", ["shutdown", udid], 12)
            except RuntimeError:
                # simctl can race a transition; recheck only this proved UUID before any later action.
                budget.check()
        sleep(.25)
        return False

    budget.wait_for(shutdown_complete, 35, "Owned Simulator did not reach Shutdown")
    simctl(budget, folder, "delete", ["delete", udid], 12)
    final = parse_devices(simctl(budget, folder, "deleted-devices", ["list", "-j", "devices"], 8))
    require(all(row["udid"] != udid and row["name"] != name for _, row in final),
            "Owned Simulator still exists after cleanup")


def calibrate(folder, binary, budget):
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
    def created_uuid(raw):
        created = raw.strip()
        udid = str(UUID(created)).upper()
        require(created == udid and udid not in previous_ids, "Simulator creation did not return a unique new UUID")
        return udid

    try:
        udid = created_uuid(simctl(budget, folder, "create", ["create", name, DEVICE_TYPE, RUNTIME], 30))
    except (OSError, ValueError, RuntimeError) as error:
        try:
            uid = created_uuid((folder / "create.stdout").read_text())
        except (OSError, ValueError, RuntimeError):
            raise error
        budget.begin_cleanup()
        write_json(folder / "capture-failure.json", {"detail": str(error)})
        cleanup_device(budget, folder, uid, name)
        raise
    simulator = None
    try:
        require(owned_device(budget, folder, "created", udid, name)["state"] == "Shutdown",
                "Newly created Simulator is already active")
        simctl(budget, folder, "bootstatus", ["bootstatus", udid, "-b"], 140)
        require(owned_device(budget, folder, "booted", udid, name)["state"] == "Booted", "Created Simulator is not Booted")
        initial = json.loads(command(budget, folder, "prelaunch-windows", [binary, "--simulator-windows"]))
        require(initial == {"applications": [], "windows": []}, "Another Simulator application appeared")
        budget.check()
        with (folder / "simulator.stdout").open("xb") as out, (folder / "simulator.stderr").open("xb") as err:
            simulator = subprocess.Popen([executable, "-CurrentDeviceUDID", udid], stdout=out, stderr=err)
        window = wait_for_window(budget, folder, binary, app, name, simulator)
        write_json(folder / "owned-window.json", window)
        with calibration_page(folder, nonce) as (url, *events):
            simctl(budget, folder, "page", ["openurl", udid, url], 20)
            proof = capture(budget, folder, binary, udid, nonce, window, events)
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
            cleanup_device(budget, folder, udid, name)
    write_json(folder / "calibration-proof.json", proof)
    return len(proof["all_complete_frames"])


def run_calibration(archive, binary):
    archive.mkdir()
    cancelled = Event()
    signals = (signal.SIGINT, signal.SIGTERM)
    old_handlers = {sig: signal.signal(sig, lambda *_: cancelled.set()) for sig in signals}
    try:
        count = calibrate(archive, binary, RunBudget(cancelled))
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        write_json(archive / "outcome.json", {"status": "unverified", "detail": str(error)})
        print(f"Calibration unverified: {error}", file=sys.stderr)
        return {"status": "unverified"}
    finally:
        for sig, handler in old_handlers.items():
            signal.signal(sig, handler)
    write_json(archive / "outcome.json", {"status": "calibration-only", "complete_frames": count})
    return {"status": "calibration-only", "complete_frames": count}
