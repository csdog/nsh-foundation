"""One-use local file rendezvous for the existing private gRPC preflight."""
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import subprocess
import tempfile
import time

from PIL import Image

WIDTH, HEIGHT = 1080, 2400
FRAME_BYTES = WIDTH * HEIGHT * 3
FIRST_BUDGET_MS = 350
FIRST_BUDGET_NS = FIRST_BUDGET_MS * 1_000_000
STREAM_NS = 1_200_000_000
STOCK_PROTO = "9a4b0f704b0d4cdda652f89fbd50bb3d54da3d46ec8efe6e8b2a2a135ef10e69"
HEX16 = re.compile(r"[0-9a-f]{16}")


def session_source(nonce):
    return f'export const nonce = "{nonce}";\nexport const firstFrameBudgetMs = {FIRST_BUDGET_MS};\n'


def prepare(destination):
    destination.mkdir(mode=0o700, exist_ok=False)
    for source in (Path(__file__).parent / "control").iterdir():
        shutil.copyfile(source, destination / source.name)
    (destination / ".nsh").mkdir(mode=0o700)
    nonce = secrets.token_hex(8)
    if not int(nonce, 16):
        raise ValueError("Cannot use the zero session nonce")
    (destination / "calibration-session.ts").write_text(session_source(nonce))
    return nonce


def verify_stock_proto(path, description):
    if sha256(path.read_bytes()).hexdigest() != STOCK_PROTO:
        raise ValueError("Expected the checked stock emulator_controller.proto")
    expected = {
        "Image": {"format": (1, 11), "image": (4, 12), "seq": (5, 13), "timestampUs": (6, 4)},
        "ImageFormat": {"format": (1, 14), "width": (3, 13), "height": (4, 13),
                        "display": (5, 13), "transport": (6, 11)},
    }
    try:
        for name, fields in expected.items():
            message = description.message_types_by_name[name]
            if any((message.fields_by_name[key].number, message.fields_by_name[key].type) != value
                   for key, value in fields.items()):
                raise ValueError("Stock binding field mismatch")
        if description.message_types_by_name["ImageFormat"].enum_types_by_name[
            "ImgFormat"
        ].values_by_name["RGB888"].number != 2:
            raise ValueError("Stock binding pixel format mismatch")
        method = description.services_by_name["EmulatorController"].methods_by_name["streamScreenshot"]
    except KeyError:
        raise ValueError("Missing checked fields in the stock binding") from None
    if (method.input_type.name != "ImageFormat" or method.output_type.name != "Image"
            or method.client_streaming or not method.server_streaming):
        raise ValueError("Stock binding streaming method mismatch")


def require_private(path):
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("Expected a private current-user calibration directory")


def swatch(pixels, x, y, *, bottom_up=False):
    if bottom_up:
        y = HEIGHT - y - 1
    values = [
        tuple(pixels[3 * ((y + dy) * WIDTH + x + dx):3 * ((y + dy) * WIDTH + x + dx) + 3])
        for dy in (-1, 0, 1)
        for dx in (-1, 0, 1)
    ]
    if all(min(pixel) >= 245 for pixel in values):
        return "white"
    if all(r >= 210 and g >= 155 and b <= 110 for r, g, b in values):
        return "yellow"
    return "other"


class Rendezvous:
    def __init__(self, project, nonce):
        self.assets = project / ".nsh"
        self.nonce = nonce
        self.started = None
        self.attempt = None
        self.samples = []
        self.failure = None
        self.publication = None
        self.coordinate(self.check_project, project)

    def coordinate(self, action, *args):
        """A sidecar failure must not interrupt the original RGB collection."""
        if self.failure is not None:
            return
        try:
            return action(*args)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            self.failure = {"stage": action.__name__, "reason": str(error)}

    def check_project(self, project):
        require_private(project)
        require_private(self.assets)
        if not HEX16.fullmatch(self.nonce) or not int(self.nonce, 16) or (
            project / "calibration-session.ts"
        ).read_text() != session_source(self.nonce):
            raise ValueError("Expected the prepared nonce-scoped project")

    def wait_ready(self):
        # Claim once, even if the awaited test never supplies a valid screenshot.
        (self.assets / f"calibration-{self.nonce}.claimed").touch(mode=0o600, exist_ok=False)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            ready = sorted(self.assets.glob(f"calibration-ready-{self.nonce}-*.png"))
            if len(ready) > 1:
                raise ValueError("Multiple calibration invocations in the prepared project")
            if ready and self.read_ready(ready[0]):
                return
            time.sleep(0.025)
        raise ValueError("Missing complete native ready screenshot")

    def read_ready(self, path):
        match = re.fullmatch(
            rf"calibration-ready-{self.nonce}-([0-9a-f]{{32}})-(\d{{1,4}})-(\d{{1,4}})\.png", path.name,
        )
        if match is None or not stat.S_ISREG(path.lstat().st_mode):
            raise ValueError("Unexpected native ready file")
        self.attempt, x, y = match.groups()
        self.x, self.y = int(x), int(y)
        if not 1 <= self.x <= WIDTH - 2 or not 1 <= self.y <= HEIGHT - 2:
            raise ValueError("Swatch lies outside the full display")
        try:
            png = path.read_bytes()
            if not png.endswith(b"\x00\x00\x00\x00IEND\xaeB`\x82"):
                return False
            with Image.open(BytesIO(png)) as image:
                if image.format != "PNG" or image.size != (WIDTH, HEIGHT):
                    raise ValueError("Ready screenshot is not a full portrait PNG")
                ready = image.convert("RGB").tobytes()
        except OSError:
            return False  # app.screenshot writes the file in one blocking operation.
        if swatch(ready, self.x, self.y) != "white" or swatch(
            ready, self.x, self.y, bottom_up=True
        ) != "other":
            raise ValueError("Ready screenshot cannot disambiguate raw swatch row order")
        self.ready_name = path.name
        self.ready_sha = sha256(png).hexdigest()
        return True

    def begin(self):
        if self.started is not None:
            raise ValueError("Calibration stream is one-use")
        self.started = time.monotonic_ns()
        self.started_wall = time.time_ns() // 1_000_000

    def frame(self, sequence, reported_us, received_ns, pixels, *, received_wall_ms=None, opaque_rows=(False, True)):
        wall = time.time_ns() // 1_000_000 if received_wall_ms is None else received_wall_ms
        if self.started is None or not 0 <= received_ns - self.started <= STREAM_NS or len(pixels) != FRAME_BYTES:
            raise ValueError("Frame outside the bounded complete RGB receive window")
        if not self.started_wall * 1000 <= reported_us <= (wall + 1) * 1000:
            raise ValueError("Missing or stale host pre-copy timestamp")
        def visible_state(bottom_up):
            return swatch(pixels, self.x, self.y, bottom_up=bottom_up) if bottom_up in opaque_rows else "other"

        if self.samples:
            previous = self.samples[-1]
            if sequence < previous[0] or reported_us <= previous[1] or received_ns <= previous[2]:
                raise ValueError("Reordered or repeated capture timestamps")
        else:
            orientations = [
                bottom_up for bottom_up in (False, True)
                if visible_state(bottom_up) == "white" and visible_state(not bottom_up) == "other"
            ]
            if len(orientations) != 1:
                raise ValueError("First raw response does not agree with the ready swatch anchors")
            self.bottom_up = orientations[0]
            self.acknowledge(received_ns, wall)
        self.samples.append((sequence, reported_us, received_ns, visible_state(self.bottom_up)))

    def acknowledge(self, received_ns, received_wall):
        if received_ns - self.started > FIRST_BUDGET_NS:
            raise ValueError("First full RGB response was too late")
        path = self.assets / f"ui-motion-recorder-calibration-{self.nonce}-{self.attempt}.txt"
        launch_by = self.started_wall + FIRST_BUDGET_MS
        with tempfile.NamedTemporaryFile(dir=self.assets) as staged:
            pre_link_wall = time.time_ns() // 1_000_000
            if not self.started_wall <= received_wall <= pre_link_wall <= launch_by:
                raise ValueError("First-frame acknowledgement wall clock is stale or inconsistent")
            staged.write(
                f"ready {self.nonce} {self.attempt} {self.started_wall} {received_wall} {pre_link_wall} {launch_by}\n"
                .encode()
            )
            staged.flush()
            if time.monotonic_ns() - self.started > FIRST_BUDGET_NS:
                raise ValueError("Acknowledgement publication was too late")
            # Hard-link the complete file atomically without replacing a stale acknowledgement.
            os.link(staged.name, path)
            published_ns = time.monotonic_ns()
            published_wall = time.time_ns() // 1_000_000
            self.publication = {
                "first_received_monotonic_ns": received_ns,
                "published_monotonic_ns": published_ns,
                "first_received_wall_ms": received_wall,
                "published_wall_ms": published_wall,
                "stream_started_monotonic_ns": self.started,
                "stream_started_wall_ms": self.started_wall,
                "launch_by_wall_ms": launch_by,
            }
            if (not pre_link_wall <= published_wall <= launch_by
                    or not 0 <= published_ns - self.started <= FIRST_BUDGET_NS):
                raise ValueError("Acknowledgement was published outside the timing bound")

    def postmark(self):
        yellow = next((i for i, sample in enumerate(self.samples) if sample[3] == "yellow"), None)
        if yellow is None or yellow == 0 or self.samples[yellow - 1][3] != "white":
            raise ValueError("Missing white-to-yellow input mark in the original RGB sequence")
        _, start_us, start_ns, _ = self.samples[yellow]
        for _, end_us, end_ns, state in self.samples[yellow:]:
            if state != "yellow":
                break
            if end_us - start_us >= 100_000 and end_ns - start_ns >= 100_000_000:
                return {
                    "first_yellow_index": yellow,
                    "observed_postmark_us": end_us - start_us,
                    "observed_postmark_receive_ns": end_ns - start_ns,
                }
        raise ValueError("Missing 100 ms of postmark RGB coverage within the stream")

    def finish(self, output):
        postmark = self.coordinate(self.postmark)
        report = {
            "status": "failed" if self.failure is not None else "observed",
            "nonce": self.nonce, "attempt": self.attempt,
            "publication": self.publication, "failure": self.failure,
            "physical_presentation_verified": False,
        }
        if hasattr(self, "ready_sha"):
            report.update(swatch_px=[self.x, self.y], ready_png=self.ready_name, ready_png_sha256=self.ready_sha)
        if hasattr(self, "bottom_up"):
            report["raw_rows"] = "bottom-up" if self.bottom_up else "top-down"
        if postmark is not None:
            report.update(postmark)
        (output / "rendezvous.json").write_text(json.dumps(report, indent=2) + "\n")
        return self.failure is None


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", required=True, type=Path)
    args = parser.parse_args()
    print(prepare(args.prepare))
