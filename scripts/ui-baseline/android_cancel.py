"""Collect Android touch cancellation evidence for offline verification."""

from hashlib import sha256
from pathlib import Path
import json
import math
import os
import re
import signal
import subprocess
import sys
from tempfile import mkdtemp
import time

from PIL import Image

from android_drawer_recorder import DrawerArchiveDeadline
from run import ROOT


TRIALS = {
    component: {f"{component}-cancel{suffix}": mode
                for suffix, mode in (("", "cancel"), ("-up", "up"), ("-no-move", "no-move"))}
    for component in ("carousel", "drawer")
}
DRAWER_SWIPE_POINTS = 180
DRAWER_HANDLE_MARK_POINTS = (100, 6)  # Horizontal mark centered in the bottom Drawer hit target.
DRAWER_HOLD_PLATEAU = {"quiet_dwell_ms": 600, "capture_gap_ms": 120}
PROBE = Path(__file__).with_name("android-cancel")
INJECTOR = "com.nshfoundation.baseline.inputprobe"
PIXEL_LAUNCHER = "com.google.android.apps.nexuslauncher"
NSH_ACTIVITY = "com.longbridge.nsh.host/com.longbridge.nsh.DevActivity"
ERRORS = (OSError, RuntimeError, ValueError, subprocess.SubprocessError)


def adb_output(adb, *arguments, timeout=5):
    return subprocess.check_output([*adb, *arguments], text=True, stderr=subprocess.STDOUT, timeout=timeout)


def adb_archive(adb, path, *arguments, timeout=5):
    try:
        output = adb_output(adb, *arguments, timeout=timeout)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        raw = error.output or b""
        path.write_bytes(raw.encode() if isinstance(raw, str) else raw)
        raise
    path.write_text(output)
    return output


def collect_settled_drawer_window(adb, folder, runner, archive, source):
    settled = folder / "settled.png"
    original_recorder = (folder / "recorder-process.json").read_bytes()
    recorder = json.loads(original_recorder)
    expected_remote = f"/sdcard/nsh-baseline-{runner.pid}-{folder.name}.mp4"
    if (runner.poll() is not None or recorder["remote_path"] != expected_remote
            or recorder["settled_png_host_mtime_ns"] != settled.stat().st_mtime_ns):
        raise RuntimeError("The settled Drawer no longer belongs to the live recorder trial")
    settled_hash = sha256(settled.read_bytes()).hexdigest()
    # Reserve time for the mandatory native archive acknowledgement.
    timeout = archive.timeout("settled Drawer window snapshot", 3) - 1
    if timeout <= 0:
        raise RuntimeError("No archive budget remains for the settled Drawer window")
    partial = folder / "windows-settled.log.partial"
    start = time.monotonic_ns()
    output = adb_archive(adb, partial, "shell",
                         "printf 'NSH_DRAWER_WINDOW_BEGIN '; cat /proc/uptime && "
                         "dumpsys input && printf 'NSH_DRAWER_WINDOW_END ' && cat /proc/uptime",
                         timeout=timeout)
    end = time.monotonic_ns()
    if runner.poll() is not None or recorder["settled_png_host_mtime_ns"] != settled.stat().st_mtime_ns:
        raise RuntimeError("The native Drawer ended or changed during settled window capture")
    receipt = {
        "source": source, "session": folder.parent.name, "case": folder.name, "runner_pid": runner.pid,
        "settled_png_sha256": settled_hash, "recorder_sha256": sha256(original_recorder).hexdigest(),
        "snapshot_sha256": sha256(output.encode()).hexdigest(),
        "host_capture_monotonic_ns": [start, end],
    }
    partial.replace(folder / "windows-settled.log")
    (folder / "windows-settled.json").write_text(json.dumps(receipt, indent=2) + "\n")


def clear_launcher_anr(adb, folder):
    if adb != ["adb", "-s", "emulator-5554"]:
        return False

    def archive(log, *args):
        return adb_archive(adb, folder / log, "shell", *args, timeout=3)

    def focus(log):
        output = archive(log, "dumpsys", "input")
        blocks = re.findall(r"^  FocusedWindows:\n((?:    [^\n]+\n)+)", output, re.MULTILINE)
        return [name for block in blocks
                for name in re.findall(r"^    displayId=0, name='([^'\n]+)'$", block, re.MULTILINE)]

    anr_title = f"Application Not Responding: {PIXEL_LAUNCHER}"
    before = focus("launcher-anr-focus-before.log")
    if len(before) != 1 or not re.fullmatch(rf"[a-f0-9]+ {re.escape(anr_title)}", before[0]):
        return False
    windows = archive("launcher-anr-window-inventory.log", "dumpsys", "window", "windows")
    entries = re.split(r"^  Window #[0-9]+ Window\{([a-f0-9]+) u0 ([^}\n]+)\}:\n", windows, flags=re.MULTILINE)
    visible = [(token, title, body) for token, title, body in zip(entries[1::3], entries[2::3], entries[3::3])
               if re.search(r"^    mDisplayId=0\b", body, re.MULTILINE)
               and re.search(r"^    isVisible=true$", body, re.MULTILINE)]
    anrs = [f"{token} {title}" for token, title, body in visible if title == anr_title
            and re.search(r"^    mOwnerUid=1000 [^\n]*\bpackage=android\b[^\n]*$", body, re.MULTILINE)
            and re.search(r"^    mAttrs=[^\n]*\bty=SYSTEM_ALERT\b", body, re.MULTILINE)]
    # The Drawer is a native Dialog (APPLICATION) over the separate BASE_APPLICATION activity window.
    modals = [f"{token} {title}" for token, title, body in visible if title == NSH_ACTIVITY
              and re.search(r"^    mAttrs=[^\n]*\bty=APPLICATION\b", body, re.MULTILINE)]
    if anrs != before or len(modals) != 1:
        return False
    if archive("launcher-anr-api.log", "getprop", "ro.build.version.sdk").strip() != "35":
        return False
    if focus("launcher-anr-focus-confirmed.log") != before:
        return False
    archive("launcher-anr-force-stop.log", "am", "force-stop", PIXEL_LAUNCHER)
    for attempt in range(1, 5):
        time.sleep(0.2)
        if focus(f"launcher-anr-focus-after-{attempt}.log") == modals:
            return True
    return False


def wait_for_file(path, runner, seconds):
    deadline = time.monotonic() + seconds
    checkpoint = f"{path.parent.name}/{path.name}"
    while not path.is_file():
        if (result := runner.poll()) is not None:
            raise RuntimeError(f"Native test exited with status {result} before {checkpoint}")
        if time.monotonic() >= deadline:
            raise RuntimeError(f"Native test did not reach {checkpoint} within {seconds} seconds")
        time.sleep(0.05)


def pull_held_display(adb, png, name, screen, *, timeout=5):
    remote = f"/data/user/0/{INJECTOR}/files/{name}"
    partial = png.with_suffix(".png.partial")
    adb_output(adb, "pull", remote, str(partial), timeout=timeout)
    with Image.open(partial) as image:
        if image.format != "PNG" or image.size != screen:
            raise RuntimeError("Held screenshot does not match the full Android display")
        try:
            image.verify()
        except SyntaxError as error:
            raise ValueError("Invalid held PNG") from error
    partial.replace(png)
    return remote


def collect_held_display(adb, folder, result, name, screen, *, capture="held", timeout=5):
    prefix = "INSTRUMENTATION_RESULT: "
    bundle = dict(line.removeprefix(prefix).split("=", 1) for line in result
                  if line.startswith(prefix) and "=" in line)
    if bundle.get(capture + "File") != name:
        raise RuntimeError(bundle.get(capture + "CaptureError", "Missing held display evidence"))
    start = int(bundle.get(capture + "CaptureStartBootNs", "0"))
    end = int(bundle.get(capture + "CaptureEndBootNs", "0"))
    if not 0 < start < end:
        raise RuntimeError("Invalid held display capture clock bracket")
    png = folder / f"{capture}-display.png"
    remote = pull_held_display(adb, png, name, screen, timeout=timeout)
    png.with_suffix(".json").write_text(json.dumps({
        "clock": "CLOCK_BOOTTIME", "capture_start_ns": start, "capture_end_ns": end,
        "image": png.name,
    }, indent=2) + "\n")
    adb_output(adb, "shell", "rm", remote, timeout=timeout)


def collect_plateau_display(adb, folder, result, name, screen):
    try:
        collect_held_display(adb, folder, result, name, screen, capture="plateau", timeout=1)
    except (*ERRORS, Image.DecompressionBombError, Image.DecompressionBombWarning) as error:
        try:
            (folder / "plateau-display-error.log").write_text(str(error) + "\n")
        except OSError as log_error:
            print(f"Could not write optional Drawer screenshot diagnostic ({log_error}): {error}", file=sys.stderr)


def drawer_handle_mark(image, expected, scale):
    """Find the unique light-theme swipe handle near its window-local center."""
    width, height = (round(points * scale) for points in DRAWER_HANDLE_MARK_POINTS)
    margin_x = math.ceil(12 * scale)
    margin_y = math.ceil(64 * scale)  # The modal content origin can differ from the display origin.
    delta_x = math.ceil(4 * scale)
    x, y = expected
    left = max(0, x - width // 2 - margin_x)
    right = min(image.width, x + width // 2 + margin_x + 1)
    top, bottom = max(0, y - margin_y), min(image.height, y + margin_y + 1)
    search = image.crop((left, top, right, bottom)).convert("L")
    groups = []
    for row in range(search.height):
        pixels = search.crop((0, row, search.width, row + 1)).tobytes()
        for run in re.finditer(rb"([\x40-\x96])\1*", pixels):
            start, end = run.span()
            if (width - math.ceil(8 * scale) <= end - start <= width + 4
                    and abs(left + (start + end) / 2 - x) <= delta_x
                    and start > 4 and end + 4 < len(pixels)
                    and min(pixels[start - 4], pixels[end + 3]) >= 220):
                if not groups or groups[-1][-1][0] != row - 1:
                    groups.append([])
                groups[-1].append((row, start, end, pixels[start]))
                break

    candidates = []
    for group in groups:
        widths = [end - start for _, start, end, _ in group]
        if (abs(len(group) - height) <= 2 and abs(max(widths) - width) <= 4
                and max(widths) > max(widths[0], widths[-1])
                and len({color for _, _, _, color in group}) == 1):
            candidates.append((left + min(row[1] for row in group), top + group[0][0],
                               left + max(row[2] for row in group), top + group[-1][0] + 1))
    if len(candidates) != 1:
        raise RuntimeError(f"Expected one Drawer swipe handle on a real image, found {len(candidates)}")
    return candidates[0]


def drawer_touch_evidence(ready, display, origin, scale):
    if ready.size != display.size:
        raise RuntimeError("Drawer ready image and Android display have different dimensions")
    expected = tuple(round(point * scale) for point in origin)
    ready_box = drawer_handle_mark(ready, expected, scale)
    display_box = drawer_handle_mark(display, expected, scale)
    if any(abs(a - b) > 1 for a, b in zip(ready_box, display_box)):
        raise RuntimeError("Drawer swipe handle differs between native ready image and Android display")
    center = ((display_box[0] + display_box[2]) // 2, (display_box[1] + display_box[3]) // 2)
    return {
        "viewport_pixels": [0, 0, *display.size],
        "window_local_center_pixels": expected,
        "display_center_pixels": center,
        "window_to_display_offset_pixels": [actual - initial for actual, initial in zip(center, expected)],
        "mark_size_points": DRAWER_HANDLE_MARK_POINTS,
        "ready_mark_pixels": ready_box,
        "display_mark_pixels": display_box,
    }


def touch_path(component, region, scale, screen, display_center=None):
    x, y, left, top, width, height = region
    if component == "drawer" and display_center is None:
        raise RuntimeError("Missing verified Drawer handle display coordinates")
    px, py = display_center if display_center is not None else (round(x * scale), round(y * scale))
    dx = -round(width * scale / 3) if component == "carousel" else 0
    dy = round(DRAWER_SWIPE_POINTS * scale) if component == "drawer" else 0
    if not (left < x < left + width and top < y < top + height
            and 0 < px < screen[0] and 0 < py < screen[1]
            and 0 < px + dx < screen[0] and 0 < py + dy < screen[1]
            and (dx < 0 or dy > 0)):
        raise RuntimeError(f"{component.title()} touch path is outside the captured viewport")
    return px, py, dx, dy


def inject(adb, folder, runner, status, traces, failures, component, *, standalone=False):
    outcome = "unavailable"

    def snapshot(phase):
        path = folder / f"windows-{phase}.log"
        if component == "drawer":
            adb_archive(adb, path, "shell", "dumpsys", "input")
        else:
            path.write_text(adb_output(adb, "shell", "dumpsys", "input"))

    try:
        wait_for_file(folder / "before.png", runner, 12)
        region = next(folder.glob("region_*.png"), None)
        if region is None:
            raise RuntimeError(f"Missing {component.title()} touch target")
        x, y, left, top, width, height = map(int, region.stem.removeprefix("region_").split("_"))
        density = adb_output(adb, "shell", "wm", "density")
        (folder / "density.log").write_text(density)
        densities = re.findall(r"^(?:Physical|Override) density:\s*(\d+)\s*$", density, re.MULTILINE)
        if not densities:
            raise RuntimeError("Missing Android display density")
        scale = int(densities[-1]) / 160
        mark = None
        with Image.open(folder / "display.png") as display:
            screen = display.size
            if component == "drawer":
                if standalone:
                    if screen != (1080, 2400) or scale != 2.625:
                        raise RuntimeError("Uncalibrated standalone Drawer display or scale")
                    ready_png = (folder / "ready.png").read_bytes()
                    if ready_png != region.read_bytes() or ready_png != (folder / "before.png").read_bytes():
                        raise RuntimeError("Standalone Drawer layout, ready and before images must match before injection")
                with Image.open(folder / "ready.png") as ready:
                    mark = drawer_touch_evidence(ready, display, (x, y), scale)
        center = mark["display_center_pixels"] if mark is not None else None
        px, py, dx, dy = touch_path(component, (x, y, left, top, width, height), scale, screen, center)
        mode = TRIALS[component][folder.name]
        evidence = {
            "mode": mode, "touch_origin_points": [x, y], f"{component}_bounds_points": [left, top, width, height],
            "display_pixels": screen, "scale": scale, "touch_pixels": [px, py], "delta_x_pixels": dx,
        }
        if mark is not None:
            evidence["delta_y_pixels"] = dy
            evidence["handle_display_mapping"] = mark
        plateau_file = f"{folder.parent.name}-{mode}-plateau.png" if component == "drawer" and mode != "no-move" else None
        if plateau_file:
            evidence["hold_plateau"] = DRAWER_HOLD_PLATEAU
        (folder / "trial.json").write_text(json.dumps(evidence, indent=2) + "\n")
        if standalone:
            from android_drawer_input_trace import current_dispatcher_state, display0_window_identities, window_snapshot
            from android_input_snapshot import pull_guest_input_dump, read_complete_input_dump

            path = folder / "windows-before.log"
            partial = path.with_suffix(".log.partial")
            pull_guest_input_dump(adb, partial)
            dispatcher = current_dispatcher_state(read_complete_input_dump(partial))
            focused, windows = window_snapshot(dispatcher)
            identities = display0_window_identities(dispatcher)
            if (runner.poll() is not None or (focused.name, focused.window_id) not in identities
                    or len([window for window in windows if (window.pid, window.uid) == (focused.pid, focused.uid)]) != 2):
                raise RuntimeError("Expected the live standalone Drawer window and its NSH activity before injection")
            partial.replace(path)
        else:
            snapshot("before")
        remote = f"/data/misc/perfetto-traces/nsh-{folder.parent.name}-{folder.name}.pftrace"
        # Preserve any trace Perfetto produced, including a partial one on setup failure.
        traces[remote] = (folder, time.monotonic() + 21)
        with (PROBE / "input-trace.textproto").open("rb") as config, (folder / "perfetto.log").open("wb") as log:
            subprocess.run([*adb, "shell", "perfetto", "--background-wait", "--txt", "-c", "-", "-o", remote],
                           stdin=config, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=5)
        # The device closes the trace at 15 seconds. Pull after it has finalized.
        traces[remote] = (folder, time.monotonic() + 16)
        held_file = f"{folder.parent.name}-{mode}-held.png" if component == "drawer" else (
            f"{folder.parent.name}-held.png" if mode == "no-move" else None)
        direction = ["-e", "dy", str(dy)] if component == "drawer" else []
        held_args = ["-e", "heldFile", held_file] if held_file else []
        if plateau_file:
            held_args.extend(["-e", "plateauFile", plateau_file])
        try:
            with (folder / "instrumentation.log").open("wb") as log:
                subprocess.run([*adb, "shell", "am", "instrument", "-w",
                                "-e", "x", str(px), "-e", "y", str(py), "-e", "dx", str(dx), "-e", "end", mode,
                                *direction, *held_args, f"{INJECTOR}/.TouchProbe"],
                               stdout=log, stderr=subprocess.STDOUT, check=True, timeout=10)
            result = (folder / "instrumentation.log").read_text(errors="replace").splitlines()
            if f"INSTRUMENTATION_RESULT: result={mode}" not in result or "INSTRUMENTATION_CODE: -1" not in result:
                raise RuntimeError(f"Touch injector did not complete {mode}")
        except (RuntimeError, subprocess.SubprocessError):
            if plateau_file:
                try:
                    # A timed-out companion may leave the first PNG on device.
                    # Without the final input receipt this is diagnostic only.
                    pull_held_display(adb, folder / "held-display-unconfirmed.png", held_file, screen)
                except ERRORS as error:
                    (folder / "held-display-unconfirmed.log").write_text(str(error) + "\n")
            raise
        snapshot("after")
        if plateau_file and not all((folder / f"windows-{phase}.log").stat().st_size for phase in ("before", "after")):
            raise RuntimeError("Missing original Drawer input window snapshots")
        if held_file:
            try:
                collect_held_display(adb, folder, result, held_file, screen)
            except ERRORS as error:
                failures.append(f"{folder.name} held screenshot collection failed ({error})")
                if plateau_file:
                    return None
        outcome = "injected"
        if plateau_file:
            return result, plateau_file, screen
    except ERRORS as error:
        failures.append(f"{folder.name} input collection failed ({error})")
    finally:
        status.write_text(outcome)


def collect_trace(adb, remote, folder, deadline, failures, *, archive=None):
    trace = folder / "input.pftrace"
    try:
        delay = max(0, deadline - time.monotonic())
        if archive is not None and deadline >= archive.start():
            raise RuntimeError("Perfetto cannot finalize before the Drawer archive deadline")
        time.sleep(delay)
        if archive is not None:
            partial = trace.with_suffix(".pftrace.partial")
            adb_archive(adb, folder / "trace-pull.log", "pull", remote, str(partial),
                        timeout=archive.timeout("Perfetto trace pull", 5))
            if not partial.stat().st_size:
                raise RuntimeError("Empty Perfetto trace")
            partial.replace(trace)
        else:
            adb_output(adb, "pull", remote, str(trace))
            if not trace.stat().st_size:
                raise RuntimeError("Empty Perfetto trace")
        if archive is not None:
            adb_archive(adb, folder / "trace-cleanup.log", "shell", "rm", remote,
                        timeout=archive.timeout("Perfetto trace cleanup", 2))
        else:
            adb_output(adb, "shell", "rm", remote)
    except ERRORS as error:
        failures.append(f"{folder.name} trace collection failed ({error})")
        return False
    return True


def capture_probe(device, output, record, source, component="carousel", *, standalone=False):
    trials = TRIALS[component]
    label = component.title()
    output.mkdir(parents=True, exist_ok=True)
    root = Path(mkdtemp(prefix="run-", dir=output))
    print(f"{label} cancellation evidence directory {root}", flush=True)
    adb = ["adb", "-s", device]
    statuses = {trial: ROOT / ".nsh" / f"ui-motion-inject-{trial}-light-motion.txt" for trial in trials}
    drawer = component == "drawer"
    archives = ({trial: ROOT / ".nsh" / f"ui-motion-archive-{trial}-light-motion.txt" for trial in trials}
                if drawer else {})
    markers = [*statuses.values(), *archives.values()]
    (ROOT / ".nsh").mkdir(exist_ok=True)
    for marker in markers:
        marker.unlink(missing_ok=True)
    failures = []
    traces = {}
    drawer_budgets = {}
    runner = None
    runner_log = root / "native-test.log"
    recovery_available = True

    def recover_obscured(folder):
        nonlocal recovery_available
        if not recovery_available:
            return False
        recovery_available = False
        return clear_launcher_anr(adb, folder)

    try:
        build_type = adb_output(adb, "shell", "getprop", "ro.build.type").strip()
        if build_type not in ("userdebug", "eng") or adb_output(adb, "shell", "id", "-u").strip() != "0":
            raise RuntimeError("Use a dedicated userdebug or eng emulator and run adb root before capture")
        apk = root / "injector.apk"
        subprocess.run([str(PROBE / "build.sh"), str(apk)], check=True, timeout=40)
        (root / "install.log").write_text(adb_output(adb, "install", "-t", str(apk), timeout=20))
        for trial in trials:
            (root / trial).mkdir()
        capture_command = f"--capture-{component}-cancel" + ("-standalone" if standalone else "")
        with runner_log.open("wb") as log:
            runner = subprocess.Popen([
                sys.executable, str(Path(__file__).with_name("native_motion.py")), capture_command,
                json.dumps(["android", device, str(root), list(trials)]),
            ], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        # The first fixture waits for the cold Native Shell Android build.
        first = next(iter(trials))
        wait_for_file(root / first / "ready.png", runner, 20 * 60)
        for trial, status in statuses.items():
            folder = root / trial
            previous_failures = len(failures)
            raw = None
            plateau = None
            archive = DrawerArchiveDeadline() if drawer else None
            if archive is not None:
                drawer_budgets[folder] = archive

            def start_input():
                nonlocal plateau
                plateau = inject(adb, folder, runner, status, traces, failures, component, standalone=standalone)

            try:
                wait_for_file(folder / "ready.png", runner, 45)
                options = ({"recover_obscured": recover_obscured, "adb_log": folder / "recorder-adb.log",
                            "drawer_archive": archive}
                           if drawer else {})
                raw, _ = record("android", device, folder, runner, on_started=start_input, **options)
            except ERRORS as error:
                status.write_text("unavailable")
                failures.append(f"{trial} video collection failed ({error})")
                if archive is not None:
                    archive.start()
                if drawer and (folder / "gesture.mp4").is_file():
                    raw = folder / "gesture.mp4"
            if raw is not None:
                try:
                    final_pts = folder / "video-pts.json"
                    pts = final_pts.with_suffix(".json.partial") if drawer else final_pts
                    timeout = archive.timeout("original PTS extraction", 10) if drawer else 10
                    with pts.open("wb") as timestamps:
                        subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                        "frame=best_effort_timestamp_time", "-of", "json", str(raw)],
                                       stdout=timestamps, check=True, timeout=timeout)
                    if drawer:
                        pts.replace(final_pts)
                except ERRORS as error:
                    status.write_text("unavailable")
                    failures.append(f"{trial} video collection failed ({error})")
            if drawer:
                pending = [remote for remote, (owner, _) in traces.items() if owner == folder]
                trace_ready = False
                for remote in pending:
                    _, deadline = traces.pop(remote)
                    trace_ready = collect_trace(adb, remote, folder, deadline, failures, archive=archive)
                if trace_ready and len(failures) == previous_failures:
                    try:
                        collect_settled_drawer_window(adb, folder, runner, archive, source)
                    except (*ERRORS, KeyError, TypeError) as error:
                        (folder / "windows-settled-unavailable.log").write_text(str(error) + "\n")
                try:
                    archive.timeout("archive acknowledgement", 1)
                except RuntimeError as error:
                    failures.append(f"{trial} {error}")
                archived = trace_ready and len(failures) == previous_failures
                archives[trial].write_text("archived" if archived else "unavailable")
                if plateau is not None:
                    # This optional pull must not delay the fixture seeing its
                    # core archive result or share its already-closed deadline.
                    collect_plateau_display(adb, folder, *plateau)
                if not archived:
                    failures.append(f"{trial} evidence archive unavailable; stopping before the next Drawer input")
                    break
        if runner.wait(timeout=15):
            failures.append(f"Native {label} fixture failed. See native-test.xml.")
    except ERRORS as error:
        failures.append(f"{label} cancellation setup failed ({error})")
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
        for marker in markers:
            marker.unlink(missing_ok=True)
    for remote, (folder, deadline) in traces.items():
        collect_trace(adb, remote, folder, deadline, failures, archive=drawer_budgets.get(folder))
    visual_evidence = ("For Drawer, confirm the held display timestamp falls between the last MOVE and terminal event. "
                       "Match the displaced panel to the video, verify return to the open pose after CANCEL, "
                       "dismissal after UP and unchanged panel during no-MOVE.")
    report = [f"# Android {label} cancellation diagnostic", "", f"Device `{device}` · Source `{source}`", "",
              *(["Fixture `variant_drawer_swipe_handle` · standalone app window", ""] if standalone else []),
              "Result **Unverified**", "",
              "Offline verification must confirm window receipt of CANCEL and match the input clock to real video "
              "movement and restoration. Verify that UP lacks CANCEL. Confirm the no-MOVE screenshot is bracketed "
              "between DOWN receipt and CANCEL dispatch and matches the before and settled pose.",
              *([visual_evidence] if component == "drawer" else []), "",
              *(["[Native test process log](./native-test.log)", ""] if runner_log.is_file() else []),
              *[f"- [{trial}](./{trial}/)" for trial in trials if (root / trial).is_dir()], "",
              *[f"- {failure}" for failure in failures]]
    (root / "report.md").write_text("\n".join(report) + "\n")
    print(f"Android {label} cancellation evidence is unverified pending window trace and video analysis.")
    return int(bool(failures))
