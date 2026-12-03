"""Drive the exact Android Resizable review case with the existing TouchProbe APK."""

from hashlib import sha256
import json
from math import floor
import re
import subprocess
import time
from uuid import uuid4

from PIL import Image

from android_drawer_input_trace import current_dispatcher_state, window_snapshot


INSTRUMENTATION = "com.nshfoundation.baseline.inputprobe/.TouchProbe"


def display_geometry(size, density):
    sizes = re.findall(r"^(?:Physical|Override) size: (\d+)x(\d+)$", size, re.MULTILINE)
    densities = re.findall(r"^(?:Physical|Override) density: (\d+)$", density, re.MULTILINE)
    if not sizes or not densities:
        raise RuntimeError("Android did not report effective display geometry")
    width, height = map(int, sizes[-1])
    return width, height, int(densities[-1]) / 160


def drag_pixels(marker, name, display):
    prefix = f"{name}-"
    encoded = marker.stem.removeprefix(prefix)
    if not marker.stem.startswith(prefix) or not re.fullmatch(r"-?\d+(?:_-?\d+){7}", encoded):
        raise RuntimeError("Invalid Android Resizable separator geometry marker")
    viewport_x, viewport_y, width, height, x, y, w, h = (int(value) / 1000 for value in encoded.split("_"))
    pixel_width, pixel_height, scale = display
    with Image.open(marker) as image:
        screenshot_size = image.size
        image.verify()
    if (viewport_x != 0 or viewport_y != 0 or screenshot_size != (pixel_width, pixel_height)
            or abs(width * scale - pixel_width) >= 0.5 or abs(height * scale - pixel_height) >= 0.5
            or not (0 <= x < x + w <= width and 0 <= y < y + h <= height)):
        raise RuntimeError("Resizable separator is not on the verified full-size Android display")
    start_x = floor((x + w / 2) * scale + 0.5)
    start_y = floor((y + h / 2) * scale + 0.5)
    dx = floor(56 * scale + 0.5)
    if not (0 < start_x < start_x + dx < pixel_width and 0 < start_y < pixel_height):
        raise RuntimeError("Resizable touch path is outside the Android display")
    return start_x, start_y, dx


def parse_receipt(raw, start_x, start_y, dx):
    chunks = raw.replace("\r\n", "\n").split("INSTRUMENTATION_STATUS_CODE: 1\n")
    if len(chunks) != 13 or chunks[-1].strip().splitlines() != ["INSTRUMENTATION_RESULT: result=up", "INSTRUMENTATION_CODE: -1"]:
        raise RuntimeError("TouchProbe did not acknowledge a complete DOWN → MOVE → UP stream")
    events = []
    try:
        for chunk in chunks[:-1]:
            fields = dict(re.findall(r"^INSTRUMENTATION_STATUS: (downTimeMs|eventTimeMs|action|x|y)=(.+)$", chunk, re.MULTILINE))
            events.append({key: (float(value) if key in ("x", "y") else int(value)) for key, value in fields.items()})
        down_time = events[0]["downTimeMs"]
        if events[0]["eventTimeMs"] != down_time:
            raise ValueError
        for index, event in enumerate(events):
            action = 0 if index == 0 else 1 if index == 11 else 2
            target_x = start_x + dx * min(index, 10) / 10
            if not (event["downTimeMs"] == down_time and event["action"] == action
                    and abs(event["x"] - target_x) < 0.01 and event["y"] == start_y):
                raise ValueError
            if index and event["eventTimeMs"] - events[index - 1]["eventTimeMs"] < (450 if action == 1 else 16):
                raise ValueError
    except (KeyError, ValueError) as error:
        raise RuntimeError("Android input receipt has the wrong pointer path or dwell") from error
    return events


def focused_window(raw, display):
    dispatcher = current_dispatcher_state(raw)
    window, _ = window_snapshot(dispatcher)
    width, height, _ = display
    if not re.search(rf"name={re.escape(window.name)}, id={window.window_id}, displayId=0, [^\n]*"
                     rf"frame=\[0,0\]\[{width},{height}\], globalScale=1(?:\.0+)?,", dispatcher):
        raise RuntimeError("Focused Native Shell window does not cover the measured Android display")
    return window


class ResizableProbe:
    def __init__(self, root, output, device, apk):
        self.root = root
        self.output = output
        self.adb = ["adb", "-s", device]
        self.apk = apk
        self.installation = None

    def adb_output(self, *command, timeout=10):
        return subprocess.check_output([*self.adb, *command], stderr=subprocess.STDOUT, text=True, timeout=timeout)

    def prepare(self, phase, captures):
        names = [path.stem for _, _, _, path in captures]
        if len(names) != 2 or set(names) != {f"resizable-handle-dragged-phone-{theme}" for theme in ("light", "dark")}:
            raise RuntimeError("Android Resizable TouchProbe requires both exact theme fixtures")
        token = uuid4().hex
        directory = self.output / "resizable-touch" / f"{phase}-{token}"
        directory.mkdir(parents=True)
        markers = {name: self.root / ".nsh" / f"ui-resizable-{token}-{name}.txt" for name in names}

        def capture(command, **options):
            if self.installation is None:
                (directory / "install.log").write_text(self.adb_output("install", "-t", str(self.apk), timeout=30))
                self.installation = sha256(self.apk.read_bytes()).hexdigest()
            with subprocess.Popen(command, **options) as runner:
                try:
                    for index, name in enumerate(names):
                        deadline = time.monotonic() + (1200 if index == 0 else 45)
                        marker = self.wait_for_marker(directory, name, runner, deadline)
                        try:
                            self.inject(directory, marker, name)
                        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
                            if options.get("stdout") is not None:
                                print(f"Android Resizable TouchProbe {name}: {error}", file=options["stdout"], flush=True)
                            markers[name].write_text("unavailable")
                        else:
                            markers[name].write_text("injected")
                    status = runner.wait(timeout=45)
                    if status:
                        raise subprocess.CalledProcessError(status, command)
                finally:
                    if runner.poll() is None:
                        runner.terminate()
                        try:
                            runner.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            runner.kill()
                    for marker in markers.values():
                        marker.unlink(missing_ok=True)

        return capture, {"directory": directory.as_posix(), "id": token}

    @staticmethod
    def wait_for_marker(directory, name, runner, deadline):
        while runner.poll() is None and time.monotonic() < deadline:
            markers = list(directory.glob(f"{name}-*.png"))
            if len(markers) > 1:
                raise RuntimeError("Multiple Android Resizable markers for the same fixture")
            if markers:
                try:
                    with Image.open(markers[0]) as image:
                        image.verify()
                except (OSError, SyntaxError):
                    pass
                else:
                    return markers[0]
            time.sleep(0.05)
        raise RuntimeError(f"Android Resizable did not reach the touch checkpoint for {name}")

    def inject(self, directory, marker, name):
        display = display_geometry(self.adb_output("shell", "wm", "size"), self.adb_output("shell", "wm", "density"))
        start_x, start_y, dx = drag_pixels(marker, name, display)
        window = focused_window(self.adb_output("shell", "dumpsys", "input"), display)
        receipt = directory / f"{name}-input.log"
        with receipt.open("w") as log:
            subprocess.run([*self.adb, "shell", "am", "instrument", "-w", "-e", "x", str(start_x), "-e", "y", str(start_y),
                            "-e", "dx", str(dx), "-e", "end", "up", INSTRUMENTATION],
                           stdout=log, stderr=subprocess.STDOUT, check=True, timeout=10)
        events = parse_receipt(receipt.read_text(), start_x, start_y, dx)
        (directory / f"{name}-receipt.json").write_text(json.dumps({"probe_apk_sha256": self.installation,
            "viewport_png": marker.name, "display_pixels": display[:2], "pixels_per_dp": display[2],
            "focused_window": window.name, "focused_window_id": window.window_id, "events": events}, indent=2) + "\n")
