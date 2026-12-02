"""Capture the paired NSH iOS native lift and Home diagnostic using one host build."""
import argparse
from dataclasses import dataclass
from decimal import Decimal
from io import BytesIO
import json
from pathlib import Path
import os
import re
import shutil
import signal
import subprocess
import time
import xml.etree.ElementTree as ET

from PIL import Image

import verify_phases as phases
from nsh_ios_home_auto import PendingEvidence, publish_file, run
from nsh_ios_home_evidence import FileEvidence, held_difference, read_file, scene_prefix
from nsh_ios_home_xcode import TESTS, FOREIGN_ID, audit_xctestrun, booted_ios, destination, test_command


SOURCE = Path(__file__).resolve().parent
MODES = ("lift", "interruption")
ALLOWED_STATUS = "evidence-collected"
START_TEXT = "Recording started"
SCENE_FILE = re.compile(r"nsh-ios-scene-trace-([1-9][0-9]*)\.tsv")
FIRST_BOOT_LIMIT = 55 * 60
FIRST_GEOMETRY_LIMIT = 120
BUILD_HEARTBEAT_SECONDS = 180


@dataclass
class Trial:
    mode: str
    folder: Path
    record_marker: Path
    finalize_marker: Path
    pid: int | None = None
    touch: Path | None = None
    scene: Path | None = None
    recorder: subprocess.Popen | None = None
    geometry: tuple = ()
    crop: tuple = ()

    @property
    def movie(self):
        return self.folder / "gesture.mov"

    @property
    def before(self):
        return self.folder / "before.png"


def capture_command(args, log, *, env=None, cwd=None):
    with log.open("x") as stream:
        return subprocess.Popen(args, stdout=stream, stderr=subprocess.STDOUT,
                                start_new_session=True, env=env, cwd=cwd)


def signal_owned(process, first):
    if process is None or process.poll() is not None:
        return
    for next_signal in (first, signal.SIGKILL):
        if process.poll() is not None:
            return
        try:
            os.killpg(process.pid, next_signal)
        except ProcessLookupError:
            return
        try:
            process.wait(timeout=3)
            return
        except subprocess.TimeoutExpired:
            continue


def complete_png(path):
    return read_file(path, path.name, png=True)


def observation(folder):
    files = list(folder.glob("before_*.png"))
    if not files:
        raise PendingEvidence("Waiting for the native before screenshot and geometry")
    if len(files) != 1:
        raise ValueError("Expected exactly one native before screenshot")
    frame, = files
    fields = frame.stem.removeprefix("before_").split("_")
    if len(fields) != 11 or not all(re.fullmatch(r"-?[0-9]+", item) for item in fields):
        raise ValueError("Unexpected Carousel geometry filename")
    geometry = tuple(int(item) / 1000 for item in fields)
    left, top, right, bottom, half, drag, x, y, width, height, viewport = geometry
    if not (0 <= x <= left < right <= x + width <= viewport and 0 <= y <= top < bottom <= y + height
            and 0 < drag < half and height > 0):
        raise ValueError("Carousel geometry or half-page movement is invalid")
    raw = complete_png(frame)
    with Image.open(BytesIO(raw)) as image:
        scale = image.width / viewport
        if round(scale) not in (2, 3) or abs(scale - round(scale)) > 0.01 or image.width >= image.height:
            raise ValueError("Native portrait PNG does not match the configured full-width viewport")
        crop = tuple(round(point * scale) for point in (x, y, x + width, y + height))
        if not (0 <= crop[0] < crop[2] <= image.width and 0 <= crop[1] < crop[3] <= image.height):
            raise ValueError("Measured Carousel crop falls outside the native image")
    publish_file(folder / "before.png", raw)
    return geometry, crop


def original_timestamps(movie, output):
    raw = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "frame=pts_time,best_effort_timestamp_time", "-of", "json", str(movie),
    ], timeout=15)
    publish_file(output, raw)
    data = json.loads(raw)["frames"]
    pts = [Decimal(item["pts_time"]) for item in data]
    if (len(pts) < 3 or not all(t.is_finite() for t in pts)
            or any(a >= b for a, b in zip(pts, pts[1:]))
            or pts != [Decimal(item["best_effort_timestamp_time"]) for item in data]):
        raise ValueError("The movie lacks a complete original, ordered PTS timeline")
    return len(pts)


def host_identity(resolved):
    return {"pid": resolved["pid"], **{key: resolved["identity"][key] for key in ("window", "scene")}}


def check_junit(path, modes=MODES):
    root = ET.parse(path).getroot()
    if root.tag != "testsuites" or len(root) != 1 or root[0].tag != "testsuite":
        raise ValueError("Expected one native JUnit suite for the diagnostic")
    counts = {"tests": str(len(modes)), "failures": "0", "errors": "0", "skipped": "0"}
    suite = root[0]
    if not all(root.get(key) == suite.get(key) == value for key, value in counts.items()):
        raise ValueError("The native JUnit suite did not pass every configured case")
    expected = {f"ios-carousel-touch-{mode}" for mode in modes}
    if len(suite) != len(modes) or {case.get("name") for case in suite} != expected or any(
        case.tag != "testcase" or len(case) for case in suite
    ):
        raise ValueError("The JUnit result lacks the configured clean diagnostic cases")


class Harness:
    def __init__(self, project, output, udid, xctestrun):
        self.project, self.output, self.udid, self.xctestrun = project, output, udid, xctestrun
        self.nsh = self.sidecar = None
        self.trials = {}
        self.seen = set()
        self.sidecar_armed = False
        self.evidence = None
        self.junit = output / "native.junit.xml"
        self.native_log = output / "native.log"
        self.started = time.monotonic()
        self.last_milestone = None

    def milestone(self, stage, **details):
        entry = {"stage": stage, "elapsed_s": round(time.monotonic() - self.started, 3), **details}
        with (self.output / "milestones.jsonl").open("a") as stream:
            stream.write(json.dumps(entry) + "\n")
        self.last_milestone = stage
        print(f"iOS Carousel Home: {stage} ({entry['elapsed_s']:.1f}s)", flush=True)

    def simctl(self, *args):
        return subprocess.check_output(["xcrun", "simctl", *args], timeout=10)

    def wait(self, detail, seconds, read, *, live=()):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            for process in live:
                if process is not None and process.poll() is not None:
                    raise ValueError(f"{detail}: required child exited with {process.returncode}")
            try:
                found = read()
            except PendingEvidence:
                found = None
            if found is not None:
                return found
            time.sleep(0.05)
        raise ValueError(f"Timed out while {detail}")

    def locate_trace(self, trial):
        path = self.simctl("get_app_container", self.udid, FOREIGN_ID, "data").decode().strip()
        if not Path(path).is_absolute():
            raise ValueError("The simulator did not return an absolute app data container")
        container = Path(path).resolve(strict=True)
        temp = container / "tmp"
        if not temp.resolve().is_relative_to(container):
            raise ValueError("NSH temporary directory is outside the app data container")
        files = []
        for scene in temp.glob("nsh-ios-scene-trace-*.tsv"):
            match = SCENE_FILE.fullmatch(scene.name)
            if match and int(match[1]) not in self.seen and not scene.is_symlink():
                files.append((int(match[1]), scene))
        if not files:
            raise PendingEvidence("No fresh original NSH scene trace")
        if len(files) != 1:
            raise ValueError("The simulator contains multiple unassigned NSH host PIDs")
        pid, scene = files[0]
        raw = read_file(scene, "initial scene", trace=True)
        lines = raw.decode().splitlines()
        if len(lines) < 3:
            raise PendingEvidence("Native scene is not attached yet")
        if (lines[0] != f"# nsh-ios-scene-trace/1 pid={pid}"
                or lines[1] != "event\twindow\tscene\tca_observed_s"
                or not lines[2].startswith("window-attached\t")):
            raise ValueError("Unexpected initial standalone scene trace")
        os.kill(pid, 0)
        touch = temp / f"nsh-ios-touch-trace-{pid}.tsv"
        window_pid, rows = phases.load_trace(read_file(touch, "initial window touch trace", trace=True),
                                             allow_header_only=True)
        if window_pid != pid or rows:
            raise ValueError("Expected a fresh UIKit window observer on the selected host before input")
        self.seen.add(pid)
        trial.pid, trial.scene, trial.touch = pid, scene, touch
        publish_file(trial.folder / "trace-source.json", json.dumps({
            "pid": pid, "app_data_container": str(container), "scene": str(scene), "touch": str(trial.touch),
        }, indent=2).encode())
        return pid

    def ready_recorder(self, trial, before_timeout):
        trial.geometry, trial.crop = self.wait("reading original native geometry", before_timeout,
                                              lambda: observation(trial.folder), live=(self.nsh,))
        self.milestone("native-geometry-captured", trial=trial.mode)
        if self.host_receipt() != (self.output / "host-build.json").read_bytes():
            raise ValueError("The scoped NSH host receipt changed between trials")
        self.wait("binding the new native host PID", 10, lambda: self.locate_trace(trial), live=(self.nsh,))
        self.milestone("native-scene-bound", trial=trial.mode, pid=trial.pid)
        log = trial.folder / "recorder.log"
        trial.recorder = capture_command([
            "xcrun", "simctl", "io", self.udid, "recordVideo", "--codec=h264", str(trial.movie),
        ], log)
        self.wait("starting the original simulator recording", 25,
                  lambda: True if START_TEXT in log.read_text(errors="replace") else None,
                  live=(self.nsh, trial.recorder))
        self.milestone("recorder-started", trial=trial.mode)

    def host_receipt(self):
        receipt = Path(os.environ["CARGO"]).absolute().parent / "host-build.json"
        try:
            data = receipt.read_bytes()
        except FileNotFoundError:
            return None
        return data if data.endswith(b"\n") else None

    def wait_for_first_build(self, deadline):
        next_heartbeat = time.monotonic() + BUILD_HEARTBEAT_SECONDS

        def receipt_or_heartbeat():
            nonlocal next_heartbeat
            receipt = self.host_receipt()
            now = time.monotonic()
            if receipt is None and now >= next_heartbeat:
                self.build_heartbeat(now, deadline)
                next_heartbeat = now + BUILD_HEARTBEAT_SECONDS
            return receipt

        data = self.wait("waiting for the scoped NSH host build receipt", deadline - time.monotonic(),
                         receipt_or_heartbeat, live=(self.nsh,))
        publish_file(self.output / "host-build.json", data)
        self.milestone("scoped-host-built")

    def build_heartbeat(self, now, deadline):
        with self.native_log.open("rb") as log:
            size = log.seek(0, os.SEEK_END)
            log.seek(max(0, size - 8192))
            tail = log.read(8192).decode(errors="replace")
        tail = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", tail)
        statuses = re.findall(r"^[ \t]*((?:Compiling|Finished)\b[^\r\n]*)", tail, re.MULTILINE)
        status = "".join(char for char in statuses[-1] if char.isprintable())[:240] if statuses else ""
        entry = {"elapsed_s": round(now - self.started, 3), "remaining_s": round(deadline - now, 3),
                 "native_log_bytes": size, "last_cargo_status": status}
        with (self.output / "build-progress.jsonl").open("a") as stream:
            stream.write(json.dumps(entry) + "\n")
        print(f"iOS Carousel Home: waiting for Cargo, {entry['remaining_s']:.0f}s left, {size} log bytes"
              + (f" ({status})" if status else ""), flush=True)

    def archive(self, trial, *, finalize=True):
        self.wait("waiting for restored Carousel", 30, lambda: complete_png(trial.folder / "restored.png"),
                  live=(self.nsh, trial.recorder))
        held_difference(trial.before.read_bytes(), complete_png(trial.folder / "held.png"), trial.crop)
        os.kill(trial.pid, 0)
        touch = read_file(trial.touch, "original touch trace", trace=True)
        scene = read_file(trial.scene, "original scene trace", trace=True)
        for label, data in (("touch", touch), ("scene", scene)):
            publish_file(trial.folder / f"original-{label}.tsv", data)
        result = None
        if trial.mode == "lift":
            result = phases.extract(touch, "uikit-ended", trial.geometry[:4], trial.geometry[4], 4, "left")
            if result["pid"] != trial.pid:
                raise ValueError("Ordinary lift trace PID does not match the selected native host")
            scene_prefix(phases, scene, host_identity(result), "interrupt", result["ca_observed_s"][1])
        if trial.recorder.poll() is not None:
            raise ValueError("Recorder exited before the original trial ended")
        trial.recorder.send_signal(signal.SIGINT)
        trial.recorder.wait(timeout=15)
        total = original_timestamps(trial.movie, trial.folder / "original-pts.json")
        publish_file(trial.folder / "recording-status.json", json.dumps({
            "movie_frames": total, "recorder_exit": trial.recorder.returncode,
        }).encode())
        if finalize:
            publish_file(trial.finalize_marker, b"archived")
        self.milestone("trial-archived", trial=trial.mode, frames=total)
        return result

    def config(self, info, modes=MODES):
        root = self.project / ".nsh"
        run_id = info["run_id"]
        files = root / f"ios-carousel-home-{run_id}"
        files.mkdir()
        driver = files / "ios-carousel-touch.test.ts"
        shutil.copyfile(SOURCE / "NSHCarouselTouch.native.ts", driver)
        shutil.copyfile(SOURCE / "ios-carousel-pilot-fixture.tsx", files / "ios-carousel-pilot-fixture.tsx")
        entries = []
        for mode in modes:
            folder = self.output / mode
            folder.mkdir()
            record = root / f"ios-carousel-record-{run_id}-{mode}.txt"
            finalize = root / f"ios-carousel-finalize-{run_id}-{mode}.txt"
            self.trials[mode] = Trial(mode, folder, record, finalize)
            entries.append({"mode": mode, "output": str(folder), "recordMarker": record.name,
                            "finalizeMarker": finalize.name, "resumeMarker": info["marker_name"]})
        (files / "ios-carousel-touch-case.ts").write_text("export const trials = " + json.dumps(entries) + " as const;\n")
        return driver.relative_to(self.project)

    def start_native(self, driver, *, env=None, startup_limit=FIRST_BOOT_LIMIT):
        first_boot_deadline = time.monotonic() + startup_limit
        self.nsh = capture_command([
            "bash", "scripts/docs-web.sh", "test", str(driver), "--target", "ios",
            "--device", self.udid, "--junit", str(self.junit), "-v",
        ], self.native_log, cwd=self.project, env=env)
        self.milestone("native-command-started", first_boot_limit_s=startup_limit)
        self.wait_for_first_build(first_boot_deadline)
        return first_boot_deadline

    def announce(self, info):
        self.coordinator = Path(info["run_dir"])
        first_boot_deadline = self.start_native(self.config(info))
        lift, interruption = (self.trials[mode] for mode in MODES)
        self.ready_recorder(lift, min(FIRST_GEOMETRY_LIMIT, first_boot_deadline - time.monotonic()))
        publish_file(lift.record_marker, b"recording")
        self.lift = self.archive(lift)
        self.ready_recorder(interruption, 30)
        if lift.geometry != interruption.geometry or lift.crop != interruption.crop:
            raise ValueError("The paired fixture changed native geometry")
        self.evidence = FileEvidence(
            phases, before=interruption.before, held=interruption.folder / "held.png",
            touch=interruption.touch, scene=interruption.scene, crop=interruption.crop,
            rect=interruption.geometry[:4], half_page=interruption.geometry[4],
            recorder_active=lambda: interruption.recorder.poll() is None,
        )
        env = dict(os.environ, TEST_RUNNER_NSH_HOME_PILOT_RUN_ID=info["run_id"],
                   TEST_RUNNER_NSH_HOME_PILOT_PORT=str(info["port"]))
        env.pop("TEST_RUNNER_NSH_HOME_PILOT_REACHABILITY", None)
        self.sidecar = capture_command(
            test_command(self.xctestrun, self.udid, self.output / "Home.xcresult"),
            self.output / "sidecar.log", env=env,
        )
        self.milestone("home-sidecar-started")

    def observe(self, step):
        trial = self.trials["interruption"]
        if self.nsh.poll() is not None or trial.recorder.poll() is not None:
            raise ValueError("A required NSH or recorder process ended during interruption")
        sidecar_exit = self.sidecar.poll()
        if sidecar_exit not in (None, 0) or (sidecar_exit == 0 and step != "foreground-observed"):
            raise ValueError(f"Home sidecar exited before its foreground observation: {sidecar_exit}")
        os.kill(trial.pid, 0)
        if step == "armed" and not self.sidecar_armed:
            publish_file(trial.record_marker, b"recording")
            self.sidecar_armed = True
            self.milestone("home-sidecar-armed")

    def verify(self, stage, host, root):
        trial = self.trials["interruption"]
        os.kill(trial.pid, 0)
        evidence = self.evidence(stage, host, root)
        if evidence.host["pid"] != trial.pid:
            raise ValueError("Coordinator evidence changed the scoped NSH process PID")
        return evidence

    def collect(self):
        if run(self.project / ".nsh", self.output, self.verify, self.announce, on_poll=self.observe) != 0:
            raise ValueError("Home coordinator could not corroborate its lifecycle handshake")
        trial = self.trials["interruption"]
        self.archive(trial)
        if self.sidecar.wait(timeout=30) != 0 or self.nsh.wait(timeout=30) != 0:
            raise ValueError("A captured sidecar or native process did not pass")
        check_junit(self.junit)
        raw = (trial.folder / "original-touch.tsv").read_bytes()
        scene = (trial.folder / "original-scene.tsv").read_bytes()
        cancelled = phases.extract(raw, "uikit-cancelled", trial.geometry[:4], trial.geometry[4], 4, "left")
        if cancelled["pid"] != trial.pid or cancelled["pid"] == self.lift["pid"]:
            raise ValueError("Interruption and ordinary lift must use proven distinct original PIDs")
        lifecycle = phases.verify_scene(scene, cancelled)
        events = [json.loads(line) for line in (self.coordinator / "events.jsonl").read_text().splitlines()]
        observers = {event["observerPID"] for event in events if event["kind"] == "observer"}
        if len(observers) != 1 or observers & self.seen:
            raise ValueError("The sidecar observer PID was not independent of both NSH hosts")
        return {"lift": self.lift, "interruption": cancelled, "lifecycle": lifecycle}

    def cleanup(self):
        errors = []

        def try_cleanup(action, *args):
            try:
                action(*args)
            except (OSError, subprocess.SubprocessError) as error:
                errors.append(str(error))

        for trial in self.trials.values():
            for label, path in (("scene", trial.scene), ("touch", trial.touch)):
                if path is not None and path.is_file():
                    dest = trial.folder / f"original-{label}.tsv"
                    if not dest.exists():
                        try_cleanup(shutil.copyfile, path, dest)
            try_cleanup(signal_owned, trial.recorder, signal.SIGINT)
            for marker in (trial.record_marker, trial.finalize_marker):
                if not marker.exists():
                    try_cleanup(publish_file, marker, b"interruption-failed")
        try_cleanup(signal_owned, self.sidecar, signal.SIGTERM)
        try_cleanup(signal_owned, self.nsh, signal.SIGTERM)
        return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--xctestrun", type=Path, required=True)
    parser.add_argument("--reachability-report", type=Path, required=True)
    parser.add_argument("--udid", required=True)
    args = parser.parse_args()
    project, output, run_file = (path.resolve() for path in (args.project, args.output, args.xctestrun))
    output.mkdir()
    report = {"status": "unverified", "home_screen_and_visual_recovery": "unverified", "udid": args.udid}
    harness = None
    try:
        destination(args.udid)
        reachability = json.loads(args.reachability_report.read_text())
        audited = audit_xctestrun(run_file)
        if (reachability["status"] != "reachable" or reachability["authenticated_requests"] != 1
                or reachability["unexpected_gets"] != 0 or reachability["timeout"] is not False
                or reachability["nsh_host_installed_before_test"] is not False or reachability["test_exit"] != 0
                or reachability["test"] != f"{TESTS}/NSHHomeInterruptionTests/testLoopbackReachability"
                or reachability["simulator_udid"].casefold() != args.udid.casefold()
                or reachability["runner_info_plist"] != audited["runner_info_plist"]):
            raise ValueError("A successful real reachability report from this same built sidecar and UDID is required")
        if not booted_ios(args.udid):
            raise ValueError("The selected iOS simulator is not booted and available")
        if FOREIGN_ID.encode() in subprocess.check_output(["xcrun", "simctl", "listapps", args.udid], timeout=10):
            raise ValueError("Use the preflight simulator before the NSH development host is installed")
        cargo = os.environ.get("CARGO")
        if not cargo or not Path(cargo).is_absolute() or not Path(cargo).is_file() or (
            os.environ.get("SIMCTL_CHILD_NSH_IOS_TOUCH_TRACE_DIR") != "temp"
        ):
            raise ValueError("Launch this harness through the verified prepare_host.py shim")
        (project / ".nsh").mkdir(exist_ok=True)
        harness = Harness(project, output, args.udid, run_file)
        report["uikit"] = harness.collect()
        report["status"] = ALLOWED_STATUS
    except (OSError, ValueError, TypeError, KeyError, ArithmeticError, ET.ParseError,
            subprocess.SubprocessError, PendingEvidence, KeyboardInterrupt) as error:
        report["reason"] = str(error) or type(error).__name__
    finally:
        if harness is not None:
            report["last_milestone"] = harness.last_milestone
            errors = harness.cleanup()
            if errors:
                report["cleanup_errors"] = errors
                report["status"] = "unverified"
        publish_file(output / "report.json", json.dumps(report, indent=2).encode())
        print(json.dumps(report, indent=2))
    return 0 if report["status"] == ALLOWED_STATUS else 2


if __name__ == "__main__":
    raise SystemExit(main())
