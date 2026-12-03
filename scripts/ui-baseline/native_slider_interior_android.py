"""Collect an opt-in Android Slider interior-position diagnostic on an owned emulator."""

import argparse
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
from shlex import quote
import shutil
import stat
import subprocess
from tempfile import TemporaryDirectory, mkdtemp
import time
from uuid import uuid4
from xml.etree import ElementTree

from PIL import Image

from android_drawer_input_trace import current_dispatcher_state
from android_input_snapshot import read_complete_input_dump
from native_button_hold_android import PACKAGE, focused_window, validate_pixelcopy
from native_button_hold_capture import COLD_READY_SECONDS, Unverified, atomic_json, native_runner, wait_for_native_exit, wait_for_request
from native_visual_fixture import ROOT, rectangle, within

SIZE = (1080, 2400)
SCALE = 2.625
ORIGIN = (740, 1200)
DX = (*range(13, 105, 13), 117, 120, 122)
THEMES = ("light", "dark")
BOOT = "/proc/sys/kernel/random/boot_id"
UUID = re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
STAGE_PREFIX = "INSTRUMENTATION_STATUS: "
RESULT_PREFIX = "INSTRUMENTATION_RESULT: "


def launcher_owner(timeout=2):
    try:
        owner = subprocess.check_output(["bash", str(ROOT / "scripts/ui-baseline/boot-android.sh"), "--owner"],
                                        text=True, stderr=subprocess.STDOUT, timeout=timeout).strip()
    except subprocess.SubprocessError as error:
        raise Unverified("No live Android launcher owner receipt") from error
    if not re.fullmatch(r"[1-9][0-9]* [0-9]+", owner):
        raise Unverified("Malformed Android launcher owner receipt")
    return owner


class ManagedBoot:
    def __init__(self, adb, boot, owner, latch):
        self.adb, self.boot, self.owner, self.latch = adb, boot, owner, latch

    def verify(self, adb=None):
        adb = adb or self.adb
        if launcher_owner() != self.owner or (
            adb("shell", "id", "-u").strip(), adb("shell", "cat", BOOT).strip(),
            adb("shell", "getprop", "ro.build.version.sdk").strip(),
        ) != ("0", self.boot, "35"):
            raise Unverified("Managed Android launcher, rooted boot or API 35 changed")

    def begin(self, nonce):
        if os.path.lexists(self.latch):
            raise Unverified("This Android boot has a pending or quarantined Slider contact")
        atomic_json(self.latch, {"boot": self.boot, "owner": self.owner, "nonce": nonce})

    def finish(self, nonce):
        if json.loads(self.latch.read_bytes()) != {"boot": self.boot, "owner": self.owner, "nonce": nonce}:
            raise Unverified("Outstanding managed Android contact no longer matches this lease")
        self.latch.unlink()


def private_directory(path):
    path.mkdir(mode=0o700, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise Unverified("Managed Android contact state must be launcher-owned and private")


@contextmanager
def managed_boot(adb, boot):
    runner = Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    parent = runner / "nsh-slider-interior"
    private_directory(parent)
    directory = parent / boot
    private_directory(directory)
    descriptor = os.open(directory / "lock", os.O_CREAT | os.O_NOFOLLOW | os.O_RDWR, 0o600)
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise Unverified("Unsafe managed Android contact lock")
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise Unverified("A Slider diagnostic already owns this managed Android boot") from error
        lease = ManagedBoot(adb, boot, launcher_owner(), directory / "outstanding.json")
        lease.verify()
        if os.path.lexists(lease.latch):
            raise Unverified("This Android boot has a pending or quarantined Slider contact")
        yield lease
    finally:
        os.close(descriptor)


def png(path):
    with Image.open(path) as image:
        if image.format != "PNG" or image.size != SIZE:
            raise Unverified(f"Expected the original 1080×2400 Slider PNG: {path.name}")
        image.verify()


def geometry(receipt, stage, nonce, theme, value):
    if (receipt.get("stage"), receipt.get("nonce"), receipt.get("theme")) != (stage, nonce, theme):
        raise Unverified(f"Missing the current Slider {stage} nonce and theme")
    view, rail, thumb = [rectangle(receipt.get(name)) for name in ("viewport", "track", "thumb")]
    if view[:2] != (0, 0) or any(abs(scale / SCALE - 1) > 0.00001 for scale in (SIZE[0] / view[2], SIZE[1] / view[3])):
        raise Unverified("Unexpected Slider viewport or density")
    if not all(within(box, view, slack=0) for box in (rail, thumb)):
        raise Unverified("Slider rail or thumb is outside its standalone viewport")
    rail_width, thumb_width = rail[2] - rail[0], thumb[2] - thumb[0]
    travel = rail_width - thumb_width
    if abs(rail_width - 320) > 0.0001 or abs(thumb_width - 16) > 0.0001:
        raise Unverified("Unexpected slider rail or thumb width")
    if abs(thumb[0] - rail[0] - travel * value / 100) > min(0.75, travel / 250):
        raise Unverified(f"Slider {stage} thumb did not reach exact tick {value}")
    center = tuple(round((thumb[axis] + thumb[axis + 2]) / 2 * SCALE) for axis in (0, 1))
    if (value == 75 and center != ORIGIN) or (value == 90 and center != (859, 1200)):
        raise Unverified(f"Unexpected physical Slider {stage} thumb center {center}")
    return view, rail


def owned_window(adb, boot, path):
    if adb("shell", "cat", BOOT).strip() != boot:
        raise Unverified("Managed emulator boot changed")
    try:
        text = adb("shell", "dumpsys", "input")
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        output = error.output or b""
        raw = output if isinstance(output, bytes) else output.encode("utf-8")
        path.with_suffix(".raw.log").write_bytes(raw)
        path.write_text(raw.decode("utf-8", errors="replace"), encoding="utf-8")
        atomic_json(path.with_suffix(".status.json"), {
            "boot": boot, "operation": "dumpsys input",
            "returncode": getattr(error, "returncode", None),
            "timed_out": isinstance(error, subprocess.TimeoutExpired),
            "window_verified": False,
        })
        raise
    path.write_text(text, encoding="utf-8")
    return focused_window(text)


def precontact_window(adb, lease, child, request_path, request, log_path, nonce, theme, path):
    try:
        return owned_window(adb, lease.boot, path)
    except subprocess.CalledProcessError as error:
        if error.returncode != 255 or tuple(error.cmd[-2:]) != ("dumpsys", "input"):
            raise

    deadline = time.monotonic() + 2.0

    def bounded_adb(*command, timeout=2):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise Unverified("Managed Android focus recheck exceeded its precontact deadline")
        return adb(*command, timeout=min(timeout, remaining))

    lease.verify(adb=bounded_adb)
    if (child.poll() is not None or os.path.lexists(lease.latch)
            or request_path.read_bytes() != request or contacts(log_path, nonce, theme)):
        raise Unverified("Managed Slider request changed before its read-only focus recheck")
    owner = owned_window(bounded_adb, lease.boot, path.with_name(path.stem + "-recheck.log"))
    if (time.monotonic() >= deadline or child.poll() is not None or os.path.lexists(lease.latch)
            or request_path.read_bytes() != request or contacts(log_path, nonce, theme)):
        raise Unverified("Managed Slider request ended before contact authorization")
    return owner


def held_guest_guard(lease, remote):
    return (
        f'[ "$(cat {BOOT})" = {quote(lease.boot)} ] && [ "$(id -u)" = 0 ] '
        f'&& [ "$(getprop ro.build.version.sdk)" = 35 ] '
        f'&& [ ! -e {quote(remote)} ] && [ ! -L {quote(remote)} ]'
    )


def release_rechecked_contact(adb, lease, remote, down, timeout):
    # The single marker write must use the same guest and original Java deadline
    # even if the ADB transport changed after the host's window recheck.
    seconds, centiseconds = divmod((down + 2400 - 100) // 10, 100)
    command = f"""set -e
{held_guest_guard(lease, remote)} || exit 1
read -r uptime unused < /proc/uptime
whole=${{uptime%%.*}}
fraction=${{uptime#*.}}
case "$whole" in ''|*[!0-9]*) exit 1 ;; esac
case "$fraction" in [0-9][0-9]) ;; *) exit 1 ;; esac
[ "$whole" != "$uptime" ] || exit 1
if [ "$whole" -lt {seconds} ] ||
   {{ [ "$whole" -eq {seconds} ] && [ "$((1${{fraction}} - 100))" -lt {centiseconds} ]; }}; then
    set -C
    : > {quote(remote)}
    printf 'NSH_SLIDER_MARKER_CREATED\n'
else
    exit 1
fi
"""
    if adb("shell", "-T", command, timeout=timeout).strip() != "NSH_SLIDER_MARKER_CREATED":
        raise Unverified("Managed Slider release marker result is unknown")


def held_focus_recheck(adb, lease, owner, remote, down, path, assert_current):
    # This is one held read, not a renewed contact or Java release deadline.
    started = time.monotonic()
    deadline = started + 0.6

    def remaining():
        available = deadline - time.monotonic()
        if available <= 0:
            raise Unverified("Held Slider focus recheck exhausted its host budget")
        return available

    def verify_owner():
        if launcher_owner(timeout=remaining()) != lease.owner:
            raise Unverified("Held Slider launcher changed during the focus recheck")

    ready = (
        held_guest_guard(lease, remote)
        + " && read -r uptime unused < /proc/uptime "
        """&& printf 'NSH_SLIDER_UPTIME %s\n' "$uptime" """
    )
    recheck = path.with_name(path.stem + "-recheck.log")
    raw_receipt = recheck.with_suffix(".raw.log")
    assert_current()
    verify_owner()
    try:
        raw = adb("shell", "-T", f"({ready}) && dumpsys -T 450 input && ({ready})",
                  timeout=remaining(), raw_output=True)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        raw_receipt.write_bytes(error.output or b"")
        atomic_json(recheck.with_suffix(".status.json"), {
            "boot": lease.boot, "returncode": getattr(error, "returncode", None),
            "timed_out": isinstance(error, subprocess.TimeoutExpired), "window_verified": False,
        })
        raise
    raw_receipt.write_bytes(raw)
    lines = raw.splitlines(keepends=True)
    samples = [re.fullmatch(rb"NSH_SLIDER_UPTIME ([0-9]+)\.([0-9]{2})\n", line)
               for line in (lines[0], lines[-1])] if len(lines) >= 3 else []
    if len(samples) != 2 or not all(samples):
        raise Unverified("Missing the held focus guest clock bracket")
    before, after = [int(sample[1]) * 1000 + int(sample[2]) * 10 for sample in samples]
    recheck.write_bytes(b"".join(lines[1:-1]))
    current = current_dispatcher_state(read_complete_input_dump(recheck))
    if len(re.findall(r"(?m)^  FocusedWindows:", current)) != 1:
        raise Unverified("Held Slider recheck did not get a unique current focus section")
    window = focused_window(current)
    if window != owner:
        raise Unverified("The focused NSH window changed during the held recheck")
    verify_owner()
    assert_current()
    # /proc/uptime includes suspend unlike Java uptimeMillis; rounding and
    # time spent since starting this receipt only make this bound stricter.
    upper_now = after + 10 + (time.monotonic() - started) * 1000
    release_timeout = min(remaining(), (down + 2400 - upper_now - 100) / 1000)
    if not down <= before <= after or release_timeout <= 0:
        raise Unverified("No time remains for the held Slider release within its original guest deadline")
    atomic_json(recheck.with_suffix(".status.json"), {
        "boot": lease.boot, "returncode": 0, "timed_out": False, "window_verified": True,
        "uptime_before_ms": before, "uptime_after_ms": after, "down_ms": down,
    })
    return min(release_timeout, remaining())


def records(lines, prefix, delimiter, *, complete=False):
    fields = {}
    for line in lines:
        if line.startswith(prefix):
            key, value = line[len(prefix):].split("=", 1)
            if key in fields:
                raise Unverified(f"Duplicate instrumentation field {key}")
            fields[key] = value
        elif fields and line.startswith(delimiter):
            yield fields
            fields = {}
    if fields and complete:
        raise Unverified("Incomplete instrumentation record")


def down_accepted(text, marker, *, complete=False):
    statuses = list(records(text.splitlines(), STAGE_PREFIX, "INSTRUMENTATION_STATUS_CODE:", complete=complete))
    if not statuses:
        return None
    status = statuses[0]
    if set(status) != {"downAccepted", "downMs", "downReturnedMs"} or status["downAccepted"] != marker:
        raise Unverified("Wrong contact in Slider instrumentation DOWN")
    down, returned = int(status["downMs"]), int(status["downReturnedMs"])
    if not 0 < down <= returned:
        raise Unverified("Invalid Slider DOWN acknowledgement timing")
    if any("downAccepted" in later for later in statuses[1:]):
        raise Unverified("Duplicate Slider DOWN acknowledgement")
    return down, returned


def accepted(text, marker, *, complete=False):
    if f"{STAGE_PREFIX}endpointAccepted={marker}\n" not in text:
        return None
    lines = text.splitlines()
    status = list(records(lines, STAGE_PREFIX, "INSTRUMENTATION_STATUS_CODE:", complete=complete))
    if len(status) < 13:
        return None
    if len(status) != 13 or set(status[-1]) != {"endpointAccepted", "endpointMs"} or status[-1]["endpointAccepted"] != marker:
        raise Unverified("Wrong contact or ordering in Slider instrumentation")
    down, returned = down_accepted(text, marker)
    times = accepted_moves(status[1:-1], marker)
    endpoint = int(status[-1]["endpointMs"])
    if not returned < times[0] <= times[-1] <= endpoint < down + 2400:
        raise Unverified("Slider endpoint acknowledgement is outside the bounded MOVE sequence")
    return down, returned, times, endpoint


def accepted_moves(moves, marker):
    if len(moves) > len(DX):
        raise Unverified("Too many Android Slider move receipts")
    times = []
    for dx, move in zip(DX, moves):
        if set(move) != {"moveContact", "moveMs", "moveX", "moveY"} or move["moveContact"] != marker:
            raise Unverified("Unexpected Slider move receipt")
        if (int(move["moveX"]), int(move["moveY"])) != (ORIGIN[0] + dx, ORIGIN[1]):
            raise Unverified("Unexpected physical Slider MOVE position")
        times.append(int(move["moveMs"]))
    spacing = [next_time - previous for previous, next_time in zip(times, times[1:])]
    if any(gap < minimum for gap, minimum in zip(spacing, (24,) * 7 + (32,) * 3)):
        raise Unverified("Slider endpoint movements were not individually paced")
    return times


def terminal(text, marker, live):
    if accepted(text, marker, complete=True) != live:
        raise Unverified("Slider accepted MOVE receipts changed after endpoint acknowledgement")
    lines = text.splitlines()
    rows = list(records(lines, RESULT_PREFIX, "INSTRUMENTATION_CODE:", complete=True))
    if len(rows) != 1 or [line for line in lines if line.startswith("INSTRUMENTATION_CODE:")] != ["INSTRUMENTATION_CODE: -1"]:
        raise Unverified("Slider instrumentation did not finish cleanly")
    row = rows[0]
    if row.get("release") != marker or "probeFailure" in row or not {"downMs", "downReturnedMs", "releaseSeenMs",
        "upMs", "terminalReturnedMs", "terminalAction", "terminalX", "terminalY"} <= row.keys():
        raise Unverified("Incomplete Slider terminal receipt")
    down, returned, release, up, finished = [int(row[key]) for key in ("downMs", "downReturnedMs", "releaseSeenMs", "upMs", "terminalReturnedMs")]
    live_down, live_returned, times, endpoint = live
    if (down, returned) != (live_down, live_returned):
        raise Unverified("Slider terminal echoed the wrong live DOWN receipt")
    if (int(row["terminalAction"]), int(row["terminalX"]), int(row["terminalY"])) != (1, 862, 1200):
        raise Unverified("Slider did not emit the expected native UP")
    if not down <= returned < times[0] <= endpoint <= release <= up <= down + 2400 or not up <= finished <= up + 250:
        raise Unverified("Slider UP or approval timing is inconsistent")
    return down, up, finished


def contacts(path, nonce, theme):
    prefix = "NSH_SLIDER_INPUT "
    events = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if prefix in line:
            event, _ = json.JSONDecoder().raw_decode(line.split(prefix, 1)[1])
            if event.get("nonce") == nonce:
                if event.get("theme") != theme:
                    raise Unverified("Slider contact changed theme")
                events.append(event)
    return events


def contact(event, action, x):
    if (event.get("action"), event.get("phase")) != (action, "down" if action == "start" else "up"):
        raise Unverified("Slider did not observe the expected native contact phase")
    if not all(type(event.get(key)) is int and event[key] >= 0 for key in ("identifier", "target")):
        raise Unverified("Slider contact lacks a native identifier")
    if abs(event["pageX"] * SCALE - x) > 1 or abs(event["pageY"] * SCALE - ORIGIN[1]) > 1:
        raise Unverified("Slider native contact missed its expected physical position")
    return event["identifier"], event["target"]


def wait_for(predicate, child, seconds):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        if child.poll() is not None:
            raise Unverified("Slider instrumentation exited before release authorization")
        if (result := predicate()) is not None:
            return result
        time.sleep(0.015)
    raise Unverified("Slider instrumentation did not produce the required live evidence")


def known_cancel(text, marker):
    lines = text.splitlines()
    if [line for line in lines if line.startswith("INSTRUMENTATION_CODE:")] != ["INSTRUMENTATION_CODE: 0"]:
        return False
    try:
        rows = list(records(lines, RESULT_PREFIX, "INSTRUMENTATION_CODE:", complete=True))
        if len(rows) != 1 or rows[0].get("release") != marker or rows[0].get("terminalAction") != "3":
            return False
        row = rows[0]
        down, returned, up, ended = [int(row[key]) for key in ("downMs", "downReturnedMs", "upMs", "terminalReturnedMs")]
        if down_accepted(text, marker, complete=True) != (down, returned) or not 0 < down <= returned <= up <= ended:
            return False
        statuses = list(records(lines, STAGE_PREFIX, "INSTRUMENTATION_STATUS_CODE:", complete=True))
        if "endpointAccepted" in statuses[-1]:
            live = accepted(text, marker, complete=True)
            return live is not None and live[-1] <= up
        times = accepted_moves(statuses[1:], marker)
        return not times or returned < times[0] <= times[-1] <= up
    except (Unverified, KeyError, ValueError):
        return False


def capture_contact(adb, output, child, log_path, lease, theme, nonce, *, ready_seconds):
    boot = lease.boot
    prefix = f"slider-touch-dragged-phone-{theme}"

    def artifact(suffix):
        return output / f"{prefix}{suffix}"

    request_path = artifact("-request.json")
    wait_for_request(request_path, child, ready_seconds)
    request = request_path.read_bytes()
    initial = geometry(json.loads(request), "request", nonce, theme, 75)
    png(artifact("-before.png"))
    lease.verify()
    owner = precontact_window(adb, lease, child, request_path, request, log_path, nonce, theme, artifact("-focus-before.log"))
    marker = f"slider-interior-{nonce}.release"
    remote = f"/data/user/0/{PACKAGE}/files/{marker}"
    command = ["adb", "-s", "emulator-5554", "shell", "am", "instrument", "-w", "-r", "-e", "scenario",
               "slider-interior", "-e", "release", marker, "-e", "x", "740", "-e", "y", "1200", f"{PACKAGE}/.ButtonHoldProbe"]
    input_log = artifact("-input.log")
    with input_log.open("wb") as stream:
        lease.begin(nonce)
        raw = subprocess.Popen(command, stdout=stream, stderr=subprocess.STDOUT)
        may_release = False
        recheck_marker_attempted = False
        try:
            live = wait_for(lambda: accepted(input_log.read_text(), marker), raw, 4)
            down, returned, times, endpoint = live
            atomic_json(artifact("-endpoint.json"), {"stage": "endpoint", "nonce": nonce, "endpointMs": endpoint})
            held_file = artifact("-held.json")
            wait_for(lambda: True if held_file.is_file() else None, raw, 1.0)
            held_bytes = held_file.read_bytes()
            held = json.loads(held_bytes)
            if held.get("endpointMs") != endpoint or geometry(held, "held", nonce, theme, 90) != initial:
                raise Unverified("Held Slider geometry does not match the live contact")
            events = contacts(log_path, nonce, theme)
            if len(events) != 1:
                raise Unverified("Exactly one Slider DOWN must still be active before release")
            start = events[0]
            identity = contact(start, "start", ORIGIN[0])
            if not down <= start["timestamp"] <= returned < times[0] or returned - down > 250:
                raise Unverified("Slider fixture DOWN is outside the live native DOWN receipt")
            lease.verify()
            held_focus = artifact("-focus-held.log")
            release_timeout = None
            try:
                focused = owned_window(adb, boot, held_focus)
            except subprocess.CalledProcessError as error:
                if error.returncode != 255 or error.output or tuple(error.cmd[-2:]) != ("dumpsys", "input"):
                    raise

                def assert_current():
                    status = input_log.read_text()
                    if (raw.poll() is not None or child.poll() is not None or held_file.read_bytes() != held_bytes
                            or json.loads(lease.latch.read_bytes()) != {"boot": boot, "owner": lease.owner, "nonce": nonce}
                            or "INSTRUMENTATION_RESULT:" in status or "INSTRUMENTATION_CODE:" in status
                            or accepted(status, marker, complete=True) != live or contacts(log_path, nonce, theme) != [start]):
                        raise Unverified("The original Slider contact ended or changed during the held recheck")

                release_timeout = held_focus_recheck(adb, lease, owner, remote, down, held_focus, assert_current)
                focused = owner
            if focused != owner or raw.poll() is not None or child.poll() is not None:
                raise Unverified("Managed Slider fixture or touch probe ended or changed with a contact down")
            if release_timeout is None:
                adb("shell", "touch", remote, timeout=1)
            else:
                recheck_marker_attempted = True
                release_rechecked_contact(adb, lease, remote, down, release_timeout)
            may_release = True
            if raw.wait(timeout=4):
                raise Unverified("Slider touch probe returned an error")
        finally:
            if raw.poll() is None:
                try:
                    raw.wait(timeout=5)
                except subprocess.TimeoutExpired as error:
                    raw.kill()
                    raw.wait(timeout=2)
                    atomic_json(output / "QUARANTINED.json", {"boot": boot, "nonce": nonce,
                        "marker": marker, "status": "guest contact unverified; do not reuse this boot"})
                    raise Unverified("Managed boot quarantined: guest touch completion is unknown") from error
            if known_cancel(input_log.read_text(), marker):
                lease.finish(nonce)
            if not may_release:
                stage = "release unconfirmed" if recheck_marker_attempted else "release not authorized"
                atomic_json(artifact("-unverified.json"), {"nonce": nonce, "stage": stage})
    down, up, finished = terminal(input_log.read_text(), marker, live)
    lease.verify()
    if owned_window(adb, boot, artifact("-focus-after.log")) != owner:
        raise Unverified("Managed Slider input window changed after native UP")
    until = time.monotonic() + 1.0
    while len(events := contacts(log_path, nonce, theme)) == 1 and time.monotonic() < until:
        time.sleep(0.015)
    if len(events) != 2 or events[0] != start or contact(events[1], "end", 862) != identity:
        raise Unverified("Managed Slider fixture did not observe the same contact's native UP")
    if not up <= events[1]["timestamp"] <= finished:
        raise Unverified("Slider fixture UP is outside the native injection receipt")
    lease.finish(nonce)
    atomic_json(artifact("-up.json"), {"stage": "up", "nonce": nonce, "upMs": up})
    wait_for_request(artifact("-released.json"), child, 4)
    released = json.loads(artifact("-released.json").read_bytes())
    if geometry(released, "released", nonce, theme, 90) != initial:
        raise Unverified("Slider changed geometry or failed to settle at 90 after native UP")
    png(artifact(".png"))
    pixelcopy = adb("shell", "logcat", "-d", "--pid", str(owner["pid"]), "-b", "main", "-s", "nsh:W")
    artifact("-guest-pixelcopy.log").write_text(pixelcopy, encoding="utf-8")
    validate_pixelcopy(pixelcopy)
    atomic_json(artifact("-captured.json"), {"stage": "captured", "nonce": nonce})
    return {"theme": theme, "nonce": nonce, "boot": boot, "launcher": lease.owner, "owner": owner, "movesMs": times,
            "endpointMs": endpoint, "input": events, "image": artifact(".png").name}


def require_junit(path, entry):
    tests = ElementTree.parse(path).findall(".//testcase")
    names = {f"slider-touch-dragged-phone-{theme}" for theme in THEMES}
    if len(tests) != len(names) or {test.get("name") for test in tests} != names or any(
        len(test) or test.get("classname", "").replace("\\", "/") != entry for test in tests
    ):
        raise Unverified("Expected exactly the two passing Android Slider interaction JUnit cases")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", type=Path, required=True, help="APK built with the existing Android Button probe builder")
    parser.add_argument("--boot-id", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if os.environ.get("NSH_MANAGED_ANDROID_SLIDER") != "1" or not UUID.fullmatch(args.boot_id) or not args.probe.is_file():
        parser.error("Expected an owned managed emulator boot and the locally built Slider-enabled probe")

    def adb(*command, timeout=2, raw_output=False):
        response = subprocess.check_output(["adb", "-s", "emulator-5554", *command],
                                           stderr=subprocess.STDOUT, timeout=timeout)
        return response if raw_output else response.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")

    with managed_boot(adb, args.boot_id) as lease:
        return capture(args, adb, lease)


def capture(args, adb, lease):
    for key, want in (("size", "1080x2400"), ("density", "420")):
        values = re.findall(rf"(?m)^(?:Physical|Override) {key}: (\S+)\s*$", adb("shell", "wm", key))
        if not values or values[-1] != want:
            raise Unverified(f"Unexpected managed emulator {key}")

    args.output.mkdir(parents=True, exist_ok=True)
    output = Path(mkdtemp(prefix="slider-interior-", dir=args.output.resolve()))
    print(f"Slider diagnostic evidence: {output}", flush=True)
    (output / "probe-install.log").write_text(adb("install", "-r", "-t", str(args.probe.resolve()), timeout=30), encoding="utf-8")
    work = ROOT / ".nsh"
    work.mkdir(exist_ok=True)
    cases = [{"theme": theme, "nonce": uuid4().hex, "output": output.as_posix()} for theme in THEMES]
    test_log = output / "capture.log"
    junit = output / "native-test.xml"
    with TemporaryDirectory(prefix="slider-interior-", dir=work) as scratch, test_log.open("wb") as diagnostics:
        folder = Path(scratch)
        entry = folder / "slider-interior.test.ts"
        shutil.copyfile(ROOT / "apps/docs/tests/ui-visual-slider-interior-android.native.ts", entry)
        (folder / "ui-visual-slider-interior-cases.ts").write_text(f"export const captures = {json.dumps(cases)} as const;\n", encoding="utf-8")
        test_config = work / "test" / folder.name
        test_config.mkdir(parents=True)
        try:
            atomic_json(test_config / "nsh.json", {"capabilities": {"fs": {"read": [output.as_posix()], "write": [output.as_posix()]}}})
            command = ["bash", "scripts/docs-web.sh", "test", entry.as_posix(), "--target", "android",
                       "--device", "emulator-5554", "--junit", junit.as_posix()]
            with native_runner(command, output, diagnostics) as child:
                captures = [capture_contact(adb, output, child, test_log, lease, row["theme"], row["nonce"],
                            ready_seconds=COLD_READY_SECONDS["android"] if i == 0 else 20) for i, row in enumerate(cases)]
                if wait_for_native_exit(child):
                    raise Unverified("Native Android Slider diagnostic exited unsuccessfully")
            require_junit(junit, entry.relative_to(ROOT).as_posix())
        finally:
            shutil.rmtree(test_config)
    if any(contacts(test_log, row["nonce"], row["theme"]) != row["input"] for row in captures):
        raise Unverified("Unexpected further Slider input after capture")
    atomic_json(output / "measurements.json", {"status": "diagnostic", "captures": captures})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
