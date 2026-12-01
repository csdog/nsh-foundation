"""Collect Android Carousel cancellation evidence for offline verification."""

from pathlib import Path
import json
import os
import re
import signal
import subprocess
import sys
from tempfile import mkdtemp
import time

from PIL import Image

from run import ROOT


TRIALS = {"carousel-cancel": "cancel", "carousel-cancel-up": "up", "carousel-cancel-no-move": "no-move"}
PROBE = Path(__file__).with_name("android-cancel")
INJECTOR = "com.nshfoundation.baseline.inputprobe"
ERRORS = (OSError, RuntimeError, ValueError, subprocess.SubprocessError)


def adb_output(adb, *arguments, timeout=5):
    return subprocess.check_output([*adb, *arguments], text=True, stderr=subprocess.STDOUT, timeout=timeout)


def wait_for_file(path, runner, seconds):
    deadline = time.monotonic() + seconds
    checkpoint = f"{path.parent.name}/{path.name}"
    while not path.is_file():
        if (result := runner.poll()) is not None:
            raise RuntimeError(f"Native test exited with status {result} before {checkpoint}")
        if time.monotonic() >= deadline:
            raise RuntimeError(f"Native test did not reach {checkpoint} within {seconds} seconds")
        time.sleep(0.05)


def collect_held_display(adb, folder, result, name, screen):
    prefix = "INSTRUMENTATION_RESULT: "
    bundle = dict(line.removeprefix(prefix).split("=", 1) for line in result
                  if line.startswith(prefix) and "=" in line)
    if bundle.get("heldFile") != name:
        raise RuntimeError(bundle.get("heldCaptureError", "Missing no-MOVE held display evidence"))
    start = int(bundle.get("heldCaptureStartBootNs", "0"))
    end = int(bundle.get("heldCaptureEndBootNs", "0"))
    if not 0 < start < end:
        raise RuntimeError("Invalid no-MOVE display capture clock bracket")
    remote = f"/data/user/0/{INJECTOR}/files/{name}"
    png = folder / "held-display.png"
    adb_output(adb, "pull", remote, str(png))
    with Image.open(png) as image:
        if image.format != "PNG" or image.size != screen:
            raise RuntimeError("No-MOVE hold screenshot does not match the full Android display")
        try:
            image.verify()
        except SyntaxError as error:
            raise ValueError("Invalid no-MOVE hold PNG") from error
    (folder / "held-display.json").write_text(json.dumps({
        "clock": "CLOCK_BOOTTIME", "capture_start_ns": start, "capture_end_ns": end,
        "image": png.name,
    }, indent=2) + "\n")
    adb_output(adb, "shell", "rm", remote)


def inject(adb, folder, runner, status, traces, failures):
    outcome = "unavailable"
    try:
        wait_for_file(folder / "before.png", runner, 12)
        region = next(folder.glob("region_*.png"), None)
        if region is None:
            raise RuntimeError("Missing Carousel touch target")
        x, y, left, top, width, height = map(int, region.stem.removeprefix("region_").split("_"))
        density = adb_output(adb, "shell", "wm", "density")
        (folder / "density.log").write_text(density)
        densities = re.findall(r"^(?:Physical|Override) density:\s*(\d+)\s*$", density, re.MULTILINE)
        if not densities:
            raise RuntimeError("Missing Android display density")
        scale = int(densities[-1]) / 160
        px, py, dx = round(x * scale), round(y * scale), -round(width * scale / 3)
        with Image.open(folder / "display.png") as display:
            screen = display.size
        if not (left < x < left + width and top < y < top + height
                and 0 < px + dx < px < screen[0] and 0 < py < screen[1]):
            raise RuntimeError("Carousel touch path is outside the captured viewport")
        mode = TRIALS[folder.name]
        (folder / "trial.json").write_text(json.dumps({
            "mode": mode, "touch_origin_points": [x, y], "carousel_bounds_points": [left, top, width, height],
            "display_pixels": screen, "scale": scale, "touch_pixels": [px, py], "delta_x_pixels": dx,
        }, indent=2) + "\n")
        (folder / "windows-before.log").write_text(adb_output(adb, "shell", "dumpsys", "input"))
        remote = f"/data/misc/perfetto-traces/nsh-{folder.parent.name}-{folder.name}.pftrace"
        # Preserve any trace Perfetto produced, including a partial one on setup failure.
        traces[remote] = (folder, time.monotonic() + 21)
        with (PROBE / "input-trace.textproto").open("rb") as config, (folder / "perfetto.log").open("wb") as log:
            subprocess.run([*adb, "shell", "perfetto", "--background-wait", "--txt", "-c", "-", "-o", remote],
                           stdin=config, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=5)
        # The device closes the trace at 15 seconds. Pull after it has finalized.
        traces[remote] = (folder, time.monotonic() + 16)
        held_file = f"{folder.parent.name}-held.png" if mode == "no-move" else None
        held_args = ["-e", "heldFile", held_file] if held_file else []
        with (folder / "instrumentation.log").open("wb") as log:
            subprocess.run([*adb, "shell", "am", "instrument", "-w",
                            "-e", "x", str(px), "-e", "y", str(py), "-e", "dx", str(dx), "-e", "end", mode,
                            *held_args, f"{INJECTOR}/.TouchProbe"],
                           stdout=log, stderr=subprocess.STDOUT, check=True, timeout=10)
        result = (folder / "instrumentation.log").read_text(errors="replace").splitlines()
        if f"INSTRUMENTATION_RESULT: result={mode}" not in result or "INSTRUMENTATION_CODE: -1" not in result:
            raise RuntimeError(f"Touch injector did not complete {mode}")
        (folder / "windows-after.log").write_text(adb_output(adb, "shell", "dumpsys", "input"))
        outcome = "injected"
        if held_file:
            try:
                collect_held_display(adb, folder, result, held_file, screen)
            except ERRORS as error:
                failures.append(f"{folder.name} held screenshot collection failed ({error})")
    except ERRORS as error:
        failures.append(f"{folder.name} input collection failed ({error})")
    finally:
        status.write_text(outcome)


def capture_probe(device, output, record, source):
    output.mkdir(parents=True, exist_ok=True)
    root = Path(mkdtemp(prefix="run-", dir=output))
    print(f"Carousel cancellation evidence directory {root}", flush=True)
    adb = ["adb", "-s", device]
    statuses = {trial: ROOT / ".nsh" / f"ui-motion-inject-{trial}-light-motion.txt" for trial in TRIALS}
    (ROOT / ".nsh").mkdir(exist_ok=True)
    for status in statuses.values():
        status.unlink(missing_ok=True)
    failures = []
    traces = {}
    runner = None
    runner_log = root / "native-test.log"
    try:
        build_type = adb_output(adb, "shell", "getprop", "ro.build.type").strip()
        if build_type not in ("userdebug", "eng") or adb_output(adb, "shell", "id", "-u").strip() != "0":
            raise RuntimeError("Use a dedicated userdebug or eng emulator and run adb root before capture")
        apk = root / "injector.apk"
        subprocess.run([str(PROBE / "build.sh"), str(apk)], check=True, timeout=40)
        (root / "install.log").write_text(adb_output(adb, "install", "-t", str(apk), timeout=20))
        for trial in TRIALS:
            (root / trial).mkdir()
        with runner_log.open("wb") as log:
            runner = subprocess.Popen([
                sys.executable, str(Path(__file__).with_name("native_motion.py")), "--capture-carousel-cancel",
                json.dumps(["android", device, str(root), list(TRIALS)]),
            ], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        # The first fixture waits for the cold Native Shell Android build.
        first = next(iter(TRIALS))
        wait_for_file(root / first / "ready.png", runner, 20 * 60)
        for trial, status in statuses.items():
            folder = root / trial
            try:
                wait_for_file(folder / "ready.png", runner, 45)
                raw, _ = record("android", device, folder, runner,
                                on_started=lambda: inject(adb, folder, runner, status, traces, failures))
                with (folder / "video-pts.json").open("wb") as timestamps:
                    subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                    "frame=best_effort_timestamp_time", "-of", "json", str(raw)],
                                   stdout=timestamps, check=True, timeout=10)
            except ERRORS as error:
                status.write_text("unavailable")
                failures.append(f"{trial} video collection failed ({error})")
        if runner.wait(timeout=15):
            failures.append("Native Carousel fixture failed. See native-test.xml.")
    except ERRORS as error:
        failures.append(f"Carousel cancellation setup failed ({error})")
    finally:
        if runner is not None and runner.poll() is None:
            # Stop the test wrapper and its Native Shell/Cargo children.
            try:
                os.killpg(runner.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                runner.wait(timeout=5)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(runner.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                runner.wait()
        for status in statuses.values():
            status.unlink(missing_ok=True)
    for remote, (folder, deadline) in traces.items():
        time.sleep(max(0, deadline - time.monotonic()))
        try:
            trace = folder / "input.pftrace"
            adb_output(adb, "pull", remote, str(trace))
            if not trace.stat().st_size:
                raise RuntimeError("Empty Perfetto trace")
            adb_output(adb, "shell", "rm", remote)
        except ERRORS as error:
            failures.append(f"{folder.name} trace collection failed ({error})")
    report = ["# Android Carousel cancellation diagnostic", "", f"Device `{device}` · Source `{source}`", "",
              "Result **Unverified**", "",
              "Offline verification must confirm window receipt of CANCEL and match the input clock to real video "
              "movement and restoration. Verify that UP lacks CANCEL. Confirm the no-MOVE screenshot is bracketed "
              "between DOWN receipt and CANCEL dispatch and matches the before and settled track.", "",
              *(["[Native test process log](./native-test.log)", ""] if runner_log.is_file() else []),
              *[f"- [{trial}](./{trial}/)" for trial in TRIALS if (root / trial).is_dir()], "",
              *[f"- {failure}" for failure in failures]]
    (root / "report.md").write_text("\n".join(report) + "\n")
    print("Android Carousel cancellation evidence is unverified pending window trace and video analysis.")
    return int(bool(failures))
