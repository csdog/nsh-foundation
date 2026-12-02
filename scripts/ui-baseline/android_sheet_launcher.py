"""One guarded Launcher ANR recovery before the managed Sheet input handshake."""

from dataclasses import asdict, dataclass
from hashlib import sha256
from io import BytesIO
import json
import re
import subprocess
import time

from PIL import Image

from android_frame_timeline import HOST_PACKAGE, host_identity


LAUNCHER = "com.google.android.apps.nexuslauncher"
ACTIVITY = f"{HOST_PACKAGE}/com.longbridge.nsh.DevActivity"
ANR = f"Application Not Responding: {LAUNCHER}"
MANAGED = ["adb", "-s", "emulator-5554"]
BUDGET_SECONDS = 8
INPUT_HEADER = b"INPUT MANAGER (dumpsys input)\n"
BUFFERED_INPUT_DUMP = (
    "snapshot=$(mktemp /data/local/tmp/nsh-sheet-input.XXXXXXXX) || exit; "
    "trap 'rm -f \"$snapshot\"' EXIT; dumpsys -T 1200 input > \"$snapshot\" 2>&1; result=$?; "
    "cat \"$snapshot\" || exit; exit \"$result\""
)


@dataclass(frozen=True)
class Window:
    name: str
    input_id: int
    pid: int
    uid: int


def require_complete_buffered_dump(dump):
    # Android 15's Java dump ends with the mic-mute LED count and that many rows.
    tail = re.search(r"(?m)^ +KeyboardLedController: (\d+) keyboard mic mute lights\n([\s\S]*)$", dump)
    if (not dump.startswith(INPUT_HEADER.decode()) or not dump.endswith("\n") or tail is None
            or "\nInput Manager Service (Java) State:\n" not in dump[:tail.start()]
            or int(tail[1]) != len(tail[2].strip().splitlines())
            or any(error in dump for error in ("DUMP TIMEOUT", "Failed to ", "Error in poll while dumping service",
                                                "Error with service 'input' while dumping"))):
        raise ValueError("Incomplete buffered InputDispatcher snapshot")


def confirmed_windows(input_dump, wm_dump):
    # As in the Drawer guard, bind the InputDispatcher name to the WM window token.
    block = re.findall(r"(?m)^  FocusedWindows:\n((?:    [^\n]+\n)+)", input_dump)
    focus = [name for item in block for name in re.findall(r"(?m)^    displayId=0, name='([^'\n]+)'$", item)]
    wm_focus = re.findall(r"(?m)^ *mCurrentFocus=Window\{([a-f0-9]+) u0 ([^}\n]+)\}$", wm_dump)
    if len(focus) != 1 or [" ".join(parts) for parts in wm_focus] != focus:
        raise ValueError("InputDispatcher and Window Manager do not confirm the same focused window")
    entries = re.split(r"(?m)^  Window #\d+ Window\{([a-f0-9]+) u0 ([^}\n]+)\}:\n", wm_dump)
    windows = list(zip(entries[1::3], entries[2::3], entries[3::3]))

    def window(title, category, package):
        candidates = [(f"{token} {name}", body) for token, name, body in windows if name == title
                      and re.search(r"(?m)^    mDisplayId=0\b", body)
                      and re.search(r"(?m)^    isVisible=true$", body)
                      and re.search(r"(?m)^    mHasSurface=true\b", body)
                      and re.search(rf"(?m)^    mAttrs=[^\n]*\bty={category}\b", body)]
        if len(candidates) != 1:
            raise ValueError(f"Expected one visible Android {category} window for {title}")
        name, body = candidates[0]
        session = re.findall(r"\bmSession=Session\{[a-f0-9]+ ([1-9][0-9]*):[^}\n]+\}", body)
        owner = re.findall(rf"(?m)^    mOwnerUid=(\d+) [^\n]*\bpackage={re.escape(package)}(?=\s|$)", body)
        inputs = re.findall(rf"(?m)^ +\d+: name={re.escape(name)}, id=(\d+), displayId=0, "
                            r"([^\n]*?)ownerPid=(\d+), ownerUid=(\d+),", input_dump)
        if len(inputs) != 1 or len(session) != 1 or len(owner) != 1:
            raise ValueError("Could not bind one InputDispatcher and WM token/PID")
        ident, fields, pid, uid = inputs[0]
        if (pid != session[0] or uid != owner[0] or not 1 < int(pid) < 1 << 31
                or (title == ACTIVITY and "frame=[0,0][1080,2400], globalScale=1," not in fields)):
            raise ValueError("InputDispatcher and WM owner do not match the visible fixture window")
        return Window(name, int(ident), int(pid), int(uid))

    target = window(ACTIVITY, "BASE_APPLICATION", HOST_PACKAGE)
    if focus == [target.name]:
        return target, target
    alert = window(ANR, "SYSTEM_ALERT", "android")
    if alert.uid != 1000 or focus != [alert.name]:
        raise ValueError("The focused system alert is not the exact Pixel Launcher ANR")
    return target, alert


def recover_launcher(adb, folder, obscured, before_input, check_visibility, log):
    if adb != MANAGED or not before_input():
        raise ValueError("Launcher recovery requires the managed fixture before recording or input")
    deadline = time.monotonic() + BUDGET_SECONDS
    receipt = {"status": "unverified", "force_stop_attempted": False,
               "force_stop_confirmed": False, "focus_confirmations": 0, "input_transport": "direct"}

    def bound(limit):
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not before_input():
            raise ValueError("Launcher recovery lost the live pre-input window or exceeded its budget")
        return min(limit, remaining)

    def archive(name, *args):
        path = folder / f"launcher-recovery-{name}.log"
        timeout = bound(2)
        if name == "force-stop":
            receipt["force_stop_attempted"] = True
        try:
            data = subprocess.check_output([*adb, "shell", *args], stderr=subprocess.STDOUT, timeout=timeout)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            path.write_bytes(error.output or b"")
            raise
        path.write_bytes(data)
        return data.decode()

    def snapshot(name):
        if receipt["input_transport"] == "direct":
            try:
                input_dump = archive(f"{name}-input", "dumpsys", "input")
            except subprocess.CalledProcessError as error:
                partial = error.output or b""
                # One original hosted attempt lost exactly the first dumpsys buffer.
                # Keep those bytes and use a regular file for the service's stdout.
                if (name != "before" or error.returncode != 255 or len(partial) != 4096
                        or not partial.startswith(INPUT_HEADER) or partial.endswith(b"\n")):
                    raise
                receipt["input_transport"] = "buffered-after-partial-direct-dump"
        if receipt["input_transport"] != "direct":
            input_dump = archive(f"{name}-input-buffered", BUFFERED_INPUT_DUMP)
            require_complete_buffered_dump(input_dump)
        wm_dump = archive(f"{name}-wm", "dumpsys", "window")
        return confirmed_windows(input_dump, wm_dump)

    def original_png(name, data):
        (folder / f"launcher-recovery-{name}.png").write_bytes(data)
        receipt[f"{name}_sha256"] = sha256(data).hexdigest()
        with Image.open(BytesIO(data)) as image:
            if image.format != "PNG" or image.size != (1080, 2400):
                raise ValueError("Launcher recovery requires original full-screen Android PNGs")
            try:
                image.verify()
            except SyntaxError as error:
                raise ValueError("Malformed original Android display PNG") from error

    try:
        original_png("before", obscured)
        if (archive("sdk", "getprop", "ro.build.version.sdk").strip() != "35"
                or archive("emulator", "getprop", "ro.kernel.qemu").strip() != "1"):
            raise ValueError("Launcher recovery requires the managed API 35 emulator")
        target, alert = snapshot("before")
        if target == alert:
            raise ValueError("The obscured frame did not have a focused Pixel Launcher ANR")
        host = host_identity(adb, timeout=bound(2))
        if target.pid != host["pid"] or snapshot("confirmed") != (target, alert):
            raise ValueError("Launcher alert focus or the original NSH window changed before recovery")
        receipt.update(original_target=asdict(target), alert=asdict(alert), host=host)
        archive("force-stop", "am", "force-stop", LAUNCHER)
        receipt["force_stop_confirmed"] = True
        for index in range(1, 5):
            time.sleep(min(0.15, bound(0.15)))
            original, focused = snapshot(f"after-{index}")
            if original != target or focused not in (target, alert):
                raise ValueError("The original NSH window or focused alert changed during recovery")
            receipt["focus_confirmations"] = receipt["focus_confirmations"] + 1 if focused == target else 0
            if receipt["focus_confirmations"] == 2:
                break
        else:
            raise ValueError("Original NSH window did not regain stable focus in both services")
        if host_identity(adb, timeout=bound(2)) != host:
            raise ValueError("The managed boot or NSH process changed during recovery")
        after = subprocess.check_output([*adb, "exec-out", "screencap", "-p"], stderr=log, timeout=bound(2))
        original_png("after", after)
        check_visibility(after)
        bound(2)
        receipt["status"] = "recovered"
        return after
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        receipt["reason"] = str(error)
        raise
    finally:
        (folder / "launcher-recovery-audit.json").write_text(json.dumps(receipt, indent=2) + "\n")
