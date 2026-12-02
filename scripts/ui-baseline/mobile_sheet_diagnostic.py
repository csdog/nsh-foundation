"""Capture a manual, non-publishing mobile Sheet diagnostic in one native build."""

import argparse
from contextlib import ExitStack, contextmanager
from decimal import Decimal
from io import BytesIO
import json
import os
from pathlib import Path
import re
import select
from shlex import join, quote
import signal
from statistics import median
import subprocess
import sys
from tempfile import mkdtemp
import time
from uuid import uuid4

from PIL import Image, ImageChops, ImageStat

from native_motion import (
    SCREEN_MATCH_LIMIT, comparable, ios_recorder_status, original_video_samples, record, require_visible,
    wait_for_recording_end,
)
from run import Case, ROOT, capture_native, revision


MODES = ("ordinary", "reverse", "reduced")
CAPTURE_ERRORS = (OSError, RuntimeError, ValueError, ArithmeticError, KeyError, subprocess.SubprocessError)
ANALYSIS_ERRORS = (*CAPTURE_ERRORS, Image.DecompressionBombError, Image.DecompressionBombWarning)
PNG_END = b"\x00\x00\x00\x00IEND\xaeB\x60\x82"
BEFORE_CAPTION = re.compile(r"before_" + "_".join([r"(\d{1,7})"] * 6) + r"\.png")


def native_cases(output):
    return [(Case(f"sheet-diagnostic-{mode}", "/docs/components/sheet", "Sheet",
                  "sheet-diagnostic-trigger", f"sheet-diagnostic-{mode}"), "phone", "light",
             output / f"sheet-diagnostic-{mode}" / "settled.png") for mode in MODES]


def wait_ready(folder, runner, seconds):
    deadline = time.monotonic() + seconds
    while True:
        if runner.poll() is not None or time.monotonic() >= deadline:
            raise RuntimeError(f"Native fixture did not reach ready for {folder.name}")
        try:
            with (folder / "ready.png").open("rb") as image:
                if image.seek(-len(PNG_END), os.SEEK_END) >= 8 and image.read() == PNG_END:
                    return
        except OSError:
            # The PNG can appear before the screenshot write has finished.
            pass
        time.sleep(0.05)


def analyze_timestamps(raw):
    samples = original_video_samples(raw, timeout=15, include_pts=True)
    raw.with_name("original-pts.json").write_text(json.dumps(samples, indent=2) + "\n")
    pts = [Decimal(sample["pts_time"]) for sample in samples]
    if (len(pts) < 3 or not all(value.is_finite() for value in pts)
            or any(a >= b for a, b in zip(pts, pts[1:]))
            or pts != [Decimal(sample["best_effort_timestamp_time"]) for sample in samples]):
        raise ValueError("Video lacks matching original, finite, ordered presentation timestamps")
    return {"frames": len(pts), "first_original_pts_seconds": samples[0]["pts_time"],
            "largest_clip_gap_ms": float(max(b - a for a, b in zip(pts, pts[1:])) * 1000)}


def ready_caption_regions(path, before, observed):
    match = BEFORE_CAPTION.fullmatch(path.name)
    if match is None:
        raise ValueError("Missing geometry bound to the original native Ready screenshot")
    x, y, w, h, vw, vh = (int(value) / 1000 for value in match.groups())
    width, height = before.size
    if (not 0 < vw or not 0 < vh or not 0 < w <= vw / 4 or not 0 < h <= vh / 10
            or not 0.40 <= (x + w / 2) / vw <= 0.60 or not 0.42 <= (y + h / 2) / vh <= 0.72):
        raise ValueError("Native Ready geometry is outside the central closed fixture")
    scale = width / vw
    ow, oh = observed.size
    if (not 0.5 <= scale <= 6 or abs(vh * scale - height) > height * 0.12
            or abs((ow / width) / (oh / height) - 1) > 0.02):
        raise ValueError("Original video and native Ready viewport have incompatible geometry")
    pad = max(2, round(5 * scale))
    left, top, right, bottom = (round(value * scale) for value in (x, y, x + w, y + h))
    roi = left - pad, top - pad, right + pad, bottom + pad
    if (right <= left or bottom <= top or not width / 5 <= roi[0] < roi[2] <= width
            or not height / 12 <= roi[1] < roi[3] <= height * 11 / 12):
        raise ValueError("Native Ready pixels are outside the marker-free content")
    if observed.size != before.size:
        observed = observed.resize(before.size, Image.Resampling.BILINEAR)
    return before.crop(roi).convert("L"), observed.crop(roi).convert("L"), roi


def ready_ink(image, contrast):
    width, height = image.size
    pixels = image.tobytes()
    boundary = pixels[:width] + pixels[-width:] + pixels[width:-width:width] + pixels[2 * width - 1:-width:width]
    backdrop = median(boundary)
    flat = backdrop >= 160 and sum(abs(value - backdrop) <= 8 for value in boundary) >= len(boundary) * 0.9
    return backdrop, {i for i, value in enumerate(pixels) if backdrop - value >= contrast}, flat


@contextmanager
def decoded_analysis_image(source, label):
    with ExitStack() as cleanup:
        try:
            image = cleanup.enter_context(Image.open(source))
            # Pillow may parse late PNG chunks only when pixels are loaded.
            image.load()
        except SyntaxError as error:
            raise ValueError(f"Malformed {label} PNG: {error}") from error
        yield image


def closed_before(raw):
    anchors = list(raw.parent.glob("before_*.png"))
    if len(anchors) != 1:
        raise ValueError("Expected one original native screenshot bound to the Ready caption")
    first = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", str(raw), "-map", "0:v:0", "-frames:v", "1",
        "-f", "image2pipe", "-c:v", "png", "pipe:1",
    ], timeout=15)

    def content(image):
        # Exclude the recorder marker strip and the system bars.
        width, height = image.size
        return image.crop((width // 5, height // 12, width, height * 11 // 12)).resize((96, 160)).convert("L")

    with (decoded_analysis_image(anchors[0], "native pre-input") as before_png,
          decoded_analysis_image(raw.with_name("settled.png"), "native settled") as settled_png,
          decoded_analysis_image(BytesIO(first), "original video frame") as video_frame):
        native_label, observed_label, roi = ready_caption_regions(anchors[0], before_png, video_frame)
        before, settled, observed = map(content, (before_png, settled_png, video_frame))
    native_backdrop, native_ink, native_flat = ready_ink(native_label, 40)
    if not native_flat:
        raise ValueError("Native Ready caption lacks a flat light local backdrop")
    label_pixels = native_label.width * native_label.height
    if not max(8, label_pixels * 0.01) <= len(native_ink) <= label_pixels * 0.45:
        raise ValueError("Native before screenshot lacks positive Ready caption ink")
    observed_backdrop, observed_ink, observed_flat = ready_ink(observed_label, 32)
    retained = len(native_ink & observed_ink) / len(native_ink)
    witness = ImageChops.difference(before, settled).point(lambda value: 255 if value > 24 else 0)
    count = witness.histogram()[255]
    if count < 8:
        raise ValueError("Native pre-input state could not be distinguished from post-close state outside the marker")
    initial_error = ImageChops.difference(observed, before)
    final_error = ImageChops.difference(observed, settled)
    pre = ImageStat.Stat(initial_error, witness).mean[0]
    post = ImageStat.Stat(final_error, witness).mean[0]
    evidence = {"native_before": anchors[0].name, "ready_caption_roi": roi, "native_ready_ink_pixels": len(native_ink),
                "retained_ready_ink_fraction": round(retained, 4),
                "ready_backdrop_luma": [native_backdrop, observed_backdrop],
                "original_ready_backdrop_flat": observed_flat,
                "witness_pixels": count, "first_to_before_luma": round(pre, 3),
                "first_to_settled_luma": round(post, 3)}
    if not observed_flat or retained < 0.70 or abs(native_backdrop - observed_backdrop) > 18:
        return {**evidence, "status": "unverified", "reason": "Original first frame does not retain the native Ready caption"}
    if ImageStat.Stat(initial_error).mean[0] > SCREEN_MATCH_LIMIT or pre + 6 >= post:
        return {**evidence, "status": "unverified", "reason": "Original first frame does not show the native pre-input state"}
    return {**evidence, "status": "observed"}


def read_pid(stream, *, clock=time.monotonic):
    # Match the bounded PID handshake from the Drawer diagnostic (e61d66a).
    deadline = clock() + 5
    line = b""
    while b"\n" not in line and len(line) < 12:
        remaining = deadline - clock()
        if remaining <= 0 or not select.select([stream], [], [], remaining)[0]:
            raise RuntimeError("Android Sheet recorder did not report a complete PID within five seconds")
        fragment = os.read(stream.fileno(), 12 - len(line))
        if not fragment:
            break
        line += fragment
    match = re.fullmatch(rb"([0-9]{1,10})\r?\n", line)
    if match is None or not 1 < int(match[1]) < 1 << 31:
        raise RuntimeError("Android Sheet recorder did not report a safe PID")
    return int(match[1])


def recorder_identity_command(pid, command):
    if type(pid) is not int or not 1 < pid < 1 << 31:
        raise ValueError("Unsafe Android Sheet recorder PID")
    # Keep the original argv check, including the unique path for this case.
    expected = quote("\n".join(command))
    return (f"expected={expected}; "
            f"actual=$(tr '\\000' '\\n' < /proc/{pid}/cmdline) || exit 1; "
            'if [ "$actual" != "$expected" ] && [ "$actual" != "/system/bin/$expected" ]; then '
            'echo "Sheet recorder PID did not match the original command" >&2; exit 1; fi')


def stop_command(pid, command):
    return f"{recorder_identity_command(pid, command)}; kill -2 {pid}"


def acknowledge_android_recorder(adb, folder, recorder, capture, pid, command, log):
    deadline = time.monotonic() + 5
    while recorder.poll() is None and capture.poll() is None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        try:
            checked = subprocess.run([*adb, "shell", recorder_identity_command(pid, command)],
                                     check=False, stdout=log, stderr=log, timeout=min(2, remaining))
        except subprocess.TimeoutExpired:
            time.sleep(0.05)
            continue
        if checked.returncode == 0 and recorder.poll() is None and capture.poll() is None:
            status = ios_recorder_status(folder)
            temporary = status.with_suffix(".tmp")
            (folder / "recorder-handshake.json").write_text(json.dumps({
                "status": "transport-ready", "guest_pid": pid, "host_monotonic_ns": time.monotonic_ns(),
                "first_original_frame": "pending offline verification",
            }, indent=2) + "\n")
            temporary.write_text("transport-ready")
            temporary.replace(status)
            return
        time.sleep(0.05)
    raise RuntimeError("Android Sheet recorder transport did not reach a verified live process")


def record_android(device, folder, capture):
    adb = ["adb", "-s", device]
    raw, settled = folder / "gesture.mp4", folder / "settled.png"
    partial = raw.with_suffix(".mp4.partial")
    remote = f"/sdcard/nsh-sheet-diagnostic-{uuid4().hex}.mp4"
    command = ["screenrecord", "--time-limit", "40", remote]
    failures = []
    with (folder / "recorder-adb.log").open("wb") as log:
        display = subprocess.check_output([*adb, "exec-out", "screencap", "-p"], stderr=log, timeout=5)
        (folder / "display.png").write_bytes(display)
        require_visible(comparable(folder / "ready.png"), [comparable(BytesIO(display))], "ready")
        recorder = subprocess.Popen([*adb, "shell", f"echo $$; exec {join(command)} >&2"],
                                    stdout=subprocess.PIPE, stderr=log, bufsize=0)
        pid = None
        try:
            pid = read_pid(recorder.stdout)
            acknowledge_android_recorder(adb, folder, recorder, capture, pid, command, log)
            wait_for_recording_end(recorder, capture, settled, 40)
            if not settled.is_file():
                raise RuntimeError("Android Sheet never produced a settled window PNG")
        except CAPTURE_ERRORS as error:
            failures.append(str(error))
        finally:
            try:
                if recorder.poll() is not None:
                    failures.append("Android Sheet recorder ended before the intentional stop")
                elif pid is not None:
                    subprocess.run([*adb, "shell", stop_command(pid, command)], check=True,
                                   stdout=log, stderr=log, timeout=5)
                else:
                    recorder.terminate()
            except CAPTURE_ERRORS as error:
                failures.append(f"Could not stop the owned Sheet recorder ({error})")
            try:
                if recorder.wait(timeout=12) != 0:
                    failures.append("Android Sheet recorder did not exit cleanly")
            except CAPTURE_ERRORS as error:
                failures.append(f"Android Sheet recorder did not finalize ({error})")
                try:
                    recorder.kill()
                    recorder.wait(timeout=2)
                except CAPTURE_ERRORS as cleanup_error:
                    failures.append(f"Could not reap the recorder client ({cleanup_error})")
            finally:
                recorder.stdout.close()

        # A timeout may have left a partial local download. Keep it separately.
        try:
            subprocess.run([*adb, "pull", remote, str(partial)], check=True, stdout=log, stderr=log, timeout=10)
            if not partial.is_file() or not partial.stat().st_size:
                raise RuntimeError("No original Android Sheet MP4 was available")
            partial.replace(raw)
            if not failures:
                subprocess.run([*adb, "shell", "rm", remote], check=True, stdout=log, stderr=log, timeout=2)
        except CAPTURE_ERRORS as error:
            failures.append(f"Could not archive the Sheet recording ({error})")
    if failures:
        raise RuntimeError("; ".join(failures))
    return raw


def capture(platform, device, output):
    folders = [item[3].parent for item in native_cases(output)]
    statuses = [ios_recorder_status(folder) for folder in folders]
    for folder in folders:
        folder.mkdir()
    for status in statuses:
        status.unlink(missing_ok=True)
    recorded, results, failures = {}, {}, []
    runner = None
    try:
        with (output / "native-test.log").open("wb") as log:
            runner = subprocess.Popen([
                sys.executable, str(Path(__file__).resolve()), "--native-child", "--platform", platform,
                "--device", device, "--output", str(output),
            ], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        for index, folder in enumerate(folders):
            mode = MODES[index]
            wait_ready(folder, runner, 48 * 60 if index == 0 else 45)
            if platform == "android":
                try:
                    raw = record_android(device, folder, runner)
                except CAPTURE_ERRORS:
                    raw = folder / "gesture.mp4"
                    if raw.is_file():
                        recorded[mode] = (raw, False)
                    raise
            else:
                raw, _ = record(platform, device, folder, runner)
            recorded[mode] = (raw, True)
        if runner.wait(timeout=30) != 0:
            failures.append("Native assertions failed. See native-test.xml and native-test.log.")
    except CAPTURE_ERRORS as error:
        failures.append(str(error))
    finally:
        try:
            if runner is not None and runner.poll() is None:
                os.killpg(runner.pid, signal.SIGTERM)
                try:
                    runner.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(runner.pid, signal.SIGKILL)
                    runner.wait(timeout=5)
        except (OSError, subprocess.SubprocessError) as error:
            failures.append(f"Native capture cleanup failed ({error})")
        for status in statuses:
            status.unlink(missing_ok=True)
            status.with_suffix(".tmp").unlink(missing_ok=True)
    # Offline analysis must not delay the next case's recorder handshake.
    for mode, (raw, finalized) in recorded.items():
        result = results.setdefault(mode, {})
        try:
            result.update(analyze_timestamps(raw))
            if finalized:
                evidence = closed_before(raw)
                result["closed_before"] = {"original_pts_seconds": result["first_original_pts_seconds"], **evidence}
                if evidence["status"] != "observed":
                    failures.append(f"{mode} original pre-input evidence: {evidence['reason']}")
        except ANALYSIS_ERRORS as error:
            result["analysis_error"] = str(error)
            failures.append(f"{mode} original recording analysis: {error}")
    report = {
        "source": revision(ROOT), "platform": platform, "device": device,
        "capture_status": "failed" if failures else "captured", "motion_status": "unverified",
        "reason": "Requires proof of visible marker, ordinary moving poses and original cadence at both inputs.",
        "video": results, "failures": failures,
    }
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(output / "report.json")
    return int(bool(failures))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", choices=("android", "ios"), required=True)
    parser.add_argument("--device", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--native-child", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    output = args.output.resolve()
    if args.native_child:
        capture_native(args.platform, native_cases(output), args.device, motion=True, junit=output / "native-test.xml")
        return 0
    output.mkdir(exist_ok=True, parents=True)
    return capture(args.platform, args.device, Path(mkdtemp(prefix="sheet-diagnostic-", dir=output)))


if __name__ == "__main__":
    raise SystemExit(main())
