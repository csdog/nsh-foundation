"""Collect an isolated diagnostic for one Android system-dispatched Tab."""

from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
import json
import os
import re
from secrets import token_hex
import shutil
import signal
import subprocess
import time

from PIL import Image

from android_drawer_input_trace import current_dispatcher_state
from android_input_focus import focused_editor, require_same_editor
from android_input_snapshot import MANAGED, read_complete_input_dump


KEY = ("shell", "-T", "input", "keyboard", "-d", "0", "keyevent", "KEYCODE_TAB")
LAUNCHER = "com.google.android.apps.nexuslauncher"


def focused_display_zero(input_dump):
    dispatch = current_dispatcher_state(input_dump)
    if re.findall(r"(?m)^  FocusedDisplayId: (\d+)$", dispatch) != ["0"]:
        return dispatch, None
    focus = re.findall(r"(?m)^  FocusedWindows:[^\n]*\n((?:    [^\n]+\n)*)", dispatch)
    if len(focus) != 1:
        return dispatch, None
    match = re.fullmatch(r"    displayId=0, name='([a-f0-9]+ [^'\n]+)'\n", focus[0])
    return dispatch, match[1] if match else None


def focused_launcher_anr(input_dump):
    """Identify only a live system-owned Pixel Launcher ANR on display zero."""
    dispatch, name = focused_display_zero(input_dump)
    if not name or name.split(" ", 1)[1] != f"Application Not Responding: {LAUNCHER}":
        return None
    rows = re.findall(rf"(?m)^ +\d+: name={re.escape(name)}, id=([1-9]\d*), displayId=0, "
                      r"[^\n]*?ownerPid=([1-9]\d*), ownerUid=(\d+),", dispatch)
    if len(rows) == 1 and rows[0][2] == "1000":
        return name, *rows[0][:2]
    return None


def ready_launcher_window(input_dump):
    """Require the stock full-screen Launcher to own focus after a new boot."""
    dispatch, name = focused_display_zero(input_dump)
    if not name or name.split(" ", 1)[1] != f"{LAUNCHER}/{LAUNCHER}.NexusLauncherActivity":
        return None
    apps = re.findall(r"(?m)^  FocusedApplications:\n((?:    [^\n]+\n)+)", dispatch)
    activity = (re.fullmatch(rf"    displayId=0, name='(ActivityRecord\{{[0-9a-f]+ u0 "
                             rf"{re.escape(LAUNCHER)}/\.NexusLauncherActivity t\d+\}})', dispatchingTimeout=\d+ms\n",
                             apps[0]) if len(apps) == 1 else None)
    if not activity:
        return None
    rows = re.findall(
        rf"(?m)^ +\d+: name={re.escape(name)}, id=([1-9]\d*), displayId=0, inputConfig=([^,]+), "
        rf"alpha=1, frame=\[0,0\]\[1080,2400\], globalScale=1, applicationInfo.name={re.escape(activity[1])}, "
        r"applicationInfo.token=(0x[1-9a-f][0-9a-f]*), [^\n]*?ownerPid=([1-9]\d*), ownerUid=(\d+),",
        dispatch,
    )
    if len(rows) != 1 or int(rows[0][4]) < 10000:
        return None
    ident, flags, _, pid, uid = rows[0]
    if {"NOT_VISIBLE", "NOT_FOCUSABLE", "NO_INPUT_CHANNEL"} & set(flags.split(" | ")):
        return None
    return name, activity[1], ident, pid, uid


def managed_launch_arguments(cmdline: bytes):
    # The emulator launcher replaces argv[0] when it execs QEMU, keeping the options.
    if not cmdline.endswith(b"\0"):
        return False
    argv = cmdline.split(b"\0")[1:-1]
    if any(arg == b"-ports" or arg.startswith((b"@", b"-ports=", b"-port=", b"-avd=")) for arg in argv):
        return False
    for flag, value in ((b"-avd", b"nsh-baseline"), (b"-port", b"5554")):
        if argv.count(flag) != 1:
            return False
        start = argv.index(flag) + 1
        if argv[start:start + 1] != [value]:
            return False
    return True


def verify_original(path):
    with Image.open(path) as image:
        if image.format != "PNG" or image.size != (1080, 2400):
            raise ValueError("Expected an original Android 1080×2400 PNG")
        image.verify()
    return sha256(path.read_bytes()).hexdigest()


class AndroidInputSystemTab:
    def __init__(self, root, output):
        self.root = root
        self.output = output
        self.nonce = token_hex(16)
        self.ack = root / ".nsh" / f"ui-input-system-tab-{self.nonce}.txt"

    def adb(self, stem, *command, deadline, extension="log"):
        stdout = self.output / f"{stem}.{extension}"
        with stdout.open("xb") as raw, (self.output / f"{stem}.stderr").open("xb") as errors:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Android focus observation exceeded its deadline")
            started = time.monotonic_ns()
            result = subprocess.run([*MANAGED, *command], stdout=raw, stderr=errors, timeout=min(6, remaining))
            (self.output / f"{stem}.status").write_text(
                f"start_ns={started}\nfinish_ns={time.monotonic_ns()}\nexit={result.returncode}\n", encoding="ascii")
            result.check_returncode()
        return stdout

    def owner(self, phase, deadline):
        launch = Path(os.environ["RUNNER_TEMP"]) / "nsh-emulator.pid"
        identity = launch.read_text(encoding="ascii").strip()
        if not re.fullmatch(r"[1-9][0-9]* [0-9]+", identity):
            raise ValueError("Missing managed emulator PID/start receipt")
        pid, started = identity.split()
        proc = Path("/proc") / pid
        fields = (proc / "stat").read_text().rpartition(") ")[2].split()
        if (len(fields) < 20 or fields[0] == "Z" or fields[19] != started
                or not (proc / "comm").read_text().startswith(("emulator", "qemu-system-"))):
            raise ValueError("Managed emulator process identity changed")
        if not managed_launch_arguments((proc / "cmdline").read_bytes()):
            raise ValueError("Managed emulator does not own the expected AVD and console port")
        avd = self.adb(f"{phase}-avd", "emu", "avd", "name", deadline=deadline).read_text().strip()
        boot = self.adb(f"{phase}-boot", "shell", "-T", "cat", "/proc/sys/kernel/random/boot_id",
                        deadline=deadline).read_text().strip()
        if avd != "nsh-baseline\nOK" or not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", boot):
            raise ValueError("Missing managed Android AVD and boot identity")
        return pid, started, boot

    def require_owner(self, owner, phase, deadline):
        if self.owner(phase, deadline) != owner:
            raise ValueError("Managed Android emulator or boot changed")

    def input_dump(self, phase, deadline):
        raw = self.adb(f"{phase}-input", "shell", "-T", "dumpsys", "-T", "1200", "input", deadline=deadline)
        return read_complete_input_dump(raw)

    def require_shell_guest(self, phase, deadline):
        sdk = self.adb(f"{phase}-sdk", "shell", "-T", "getprop", "ro.build.version.sdk", deadline=deadline)
        uid = self.adb(f"{phase}-uid", "shell", "-T", "id", "-u", deadline=deadline)
        if sdk.read_text().strip() != "35" or uid.read_text().strip() != "2000":
            raise ValueError("The diagnostic requires the owned API 35 guest with ordinary shell ADB")

    def restart_before_build(self, owner, observation):
        temporary = Path(os.environ["RUNNER_TEMP"])
        if Path(os.environ["ANDROID_AVD_HOME"]) != temporary / "nsh-avd":
            raise ValueError("Android Input restart requires the temporary AVD from the managed boot setup")
        prior = self.output / "prebuild-original-emulator.log"
        shutil.copyfile(temporary / "nsh-emulator.log", prior)
        observation["original_emulator_log_sha256"] = sha256(prior.read_bytes()).hexdigest()
        script = self.root / "scripts/ui-baseline/boot-android.sh"
        with (self.output / "prebuild-restart.log").open("x", encoding="utf-8") as log:
            self.require_owner(owner, "prebuild-before-stop", time.monotonic() + 8)
            observation["restart_attempted"] = True
            subprocess.run(["bash", str(script), "--stop"], cwd=self.root,
                           stdout=log, stderr=subprocess.STDOUT, timeout=36, check=True)
            subprocess.run(["bash", str(script), "--no-input"], cwd=self.root,
                           stdout=log, stderr=subprocess.STDOUT, timeout=310, check=True)
        deadline = time.monotonic() + 12
        fresh = self.owner("restart", deadline)
        if fresh[2] == owner[2] or fresh[:2] == owner[:2]:
            raise ValueError("Managed restart did not prove a fresh emulator process and Android boot")
        observation["fresh_guest"] = {"host_pid": fresh[0], "host_start": fresh[1], "boot": fresh[2]}
        self.require_shell_guest("restart", deadline)
        previous = None
        for index in range(4):
            snapshot = self.input_dump(f"restart-ready-{index}", deadline)
            if focused_launcher_anr(snapshot):
                raise ValueError("The fresh emulator also has a focused Pixel Launcher ANR")
            window = ready_launcher_window(snapshot)
            if window is not None and window == previous:
                self.require_owner(fresh, "restart-end", deadline)
                observation.update(status="restarted", focused_launcher=window)
                return fresh
            previous = window
            time.sleep(0.5)
        raise ValueError("The fresh emulator did not prove stable foreground Launcher focus")

    def launcher_preflight(self, owner, outcome):
        deadline = time.monotonic() + 8
        try:
            alert = focused_launcher_anr(self.input_dump("prebuild", deadline))
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            # This extra prebuild check only rejects a positive obstruction.
            # The existing owned window and editor check still runs before any Tab.
            outcome["prebuild_launcher_anr"] = {"status": "unverified", "error": str(error)}
            return owner
        if alert is None:
            outcome["prebuild_launcher_anr"] = {"status": "not_observed"}
            return owner
        observation = {"status": "seen", "window": alert,
                       "original_guest": {"host_pid": owner[0], "host_start": owner[1], "boot": owner[2]}}
        outcome["prebuild_launcher_anr"] = observation
        display = self.adb("prebuild-display", "exec-out", "screencap", "-p", deadline=deadline, extension="png")
        observation["display_sha256"] = verify_original(display)
        confirmed = focused_launcher_anr(self.input_dump("prebuild-confirmed", deadline))
        self.require_owner(owner, "prebuild-end", deadline)
        if alert == confirmed:
            return self.restart_before_build(owner, observation)
        observation["status"] = "changed"
        return owner

    def sample(self, phase, owner, deadline):
        self.require_owner(owner, f"{phase}-begin", deadline)
        windows = self.input_dump(phase, deadline)
        activity = self.adb(f"{phase}-activity", "shell", "-T", "dumpsys", "-T", "2000", "activity", "top",
                            deadline=deadline).read_text()
        display = self.adb(f"{phase}-display", "exec-out", "screencap", "-p", deadline=deadline, extension="png")
        receipt = focused_editor(windows, activity)
        self.require_owner(owner, f"{phase}-end", deadline)
        # Bracket the Activity sample with window identities. The editor
        # state is an observation from that one Activity dump.
        require_same_editor(receipt, focused_editor(self.input_dump(f"{phase}-end", deadline), activity))
        return receipt, verify_original(display)

    def wait_ready(self, runner):
        deadline = time.monotonic() + 1200
        while runner.poll() is None and time.monotonic() < deadline:
            neutral = list(self.output.glob("input-neutral_*.png"))
            if len(neutral) > 1:
                raise ValueError("Multiple Android Input neutral files appeared before Tab")
            if neutral:
                try:
                    return verify_original(neutral[0])
                except (OSError, SyntaxError):
                    pass  # The native test may still be writing the file.
            time.sleep(0.1)
        raise RuntimeError("Native Android Input test did not reach its neutral screenshot")

    def acknowledge(self, status):
        staged = self.ack.with_suffix(".pending")
        with staged.open("x", encoding="ascii") as marker:
            marker.write(status)
        staged.replace(self.ack)

    def run(self, command, environment, diagnostics):
        deadline = time.monotonic() + 25
        owner = self.owner("launch", deadline)
        self.require_shell_guest("launch", deadline)
        outcome = {"device": MANAGED[-1], "avd": "nsh-baseline", "console_port": 5554,
                   "host_pid": owner[0], "host_start": owner[1],
                   "boot": owner[2], "nonce": self.nonce,
                   "native_and_selector_focus_observed": False, "visual_baseline": "unverified",
                   "baseline_eligible": False}
        started = False
        runner = None
        try:
            owner = self.launcher_preflight(owner, outcome)
            outcome.update(host_pid=owner[0], host_start=owner[1], boot=owner[2])
            runner = subprocess.Popen(command, cwd=self.root, env=environment, stdout=diagnostics,
                                      stderr=subprocess.STDOUT, start_new_session=True)
            outcome["app_neutral_sha256"] = self.wait_ready(runner)
            deadline = time.monotonic() + 50
            before, outcome["before_display_sha256"] = self.sample("before", owner, deadline)
            outcome["before"] = asdict(before)
            if before.focused or runner.poll() is not None:
                raise ValueError("The editor was not neutral in the running test before Tab")
            started = True
            self.adb("tab", *KEY, deadline=deadline)
            # Android's shell command discards InputManager's injection result.
            outcome["tab_shell_exit"] = 0
            after, outcome["after_display_sha256"] = self.sample("after", owner, deadline)
            outcome["after"] = asdict(after)
            require_same_editor(before, after)
            self.acknowledge("sampled")
            status = runner.wait(timeout=15)
            outcome["native_test_exit"] = status
            outcome["app_post_tab_sha256"] = verify_original(self.output / "input-post-tab.png")
            outcome["app_after_sha256"] = verify_original(self.output / "input.png")
            outcome["app_held_sha256"] = verify_original(self.output / "input-held.png")
            if status or not after.focused:
                raise ValueError("Native Android editor focus or NSH selector/geometry checks failed")
            outcome["native_and_selector_focus_observed"] = True
        except Exception as error:
            outcome["error"] = str(error)
            if runner is not None and runner.poll() is None and not self.ack.exists():
                self.acknowledge("unverified")
                try:
                    runner.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    pass
            raise
        finally:
            if runner is not None and runner.poll() is None:
                try:
                    os.killpg(runner.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                runner.wait(timeout=5)
            self.ack.unlink(missing_ok=True)
            outcome["tab_attempted"] = started
            (self.output / "diagnostic.json").write_text(json.dumps(outcome, indent=2) + "\n", encoding="utf-8")
