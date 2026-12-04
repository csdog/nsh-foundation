"""Run the private Android calibration pair inside an admitted worker callback."""
from contextlib import contextmanager
from dataclasses import dataclass
import json
import os
from pathlib import Path
import pwd
import re
from shutil import disk_usage
import signal
import stat
import subprocess
import sys
from time import monotonic, sleep
from xml.etree import ElementTree

import calibration_runtime as runtime
import inline_png
import rendezvous
import trace_capture


SERIAL = "emulator-5554"
CALLBACK_FIELDS = ("HOME", "LAUNCHER_OWNER", "ADB_SERVER_OWNER", "BOOT_ID", "TRANSPORT_ID", "RUNNER_TEMP")
SHAS = {
    "inline-png": "c979eb37b71b1b8e41c4acf0fc51f81fa62686dbcda3b9e5340b9cb7578647a8",
    "preflight": "cf483aeb109a3ae167095413bfe38973f70270a5927b1fb4e9d57ff0acb6f3ce",
    "runtime": "3c185aa38d511c181957b0246abc9621a7dc7ad10a819be969564da74175ec0e",
    "rendezvous": "410576aeced7f92bb31e7abaf508001e628f123c03342945958baf1167341e4e",
    "trace": "4a777a692c8b61e79fc963903626d9faa3fa5aadc053fa2907f422329244b8a0",
}
SHA256 = re.compile(r"[a-f0-9]{64}")
FILE = "calibration.test.ts"
CASE = "frame calibration real input"
SESSION = "calibration-session.ts"
FIXTURE_SHA256 = {
    "FrameCadence.tsx": "2843c82462db52488ade27a8eeaf3af3a67e5562742d507925aa5cb25d9f4052",
    FILE: "93f10b3314c2bc944d4c7731550314548662ab1fc8cb21c8b84311a5834dcf1e",
    "nsh.json": "53a3a14dbfe40452b413bd6ee20f8a4d2a42f9d8b768aa4cd386f0ed72d9278e",
    "status.ts": "08181901c4816b4312d5e6932a7bb103ba8817244b47cf1d9c5c09d5003153cb",
}
MIB = 1024 * 1024
STARTUP_UNLOCK_COMMAND = ("shell", "-T", "input", "keyevent", "82")
CALLBACK_PHASES = frozenset({
    "callback-environment", "issued-lease", "discovery-selection", "discovery-protection", "callback-settings",
    "callback-scope", "callback-home", "trial-root", "sdk-binding", "reviewed-helpers", "cli-pin", "signer-pin",
    "owner-script-pin", "proto-pin", "stock-descriptor", "staged-runtime-receipt", "stock-runtime-bytes",
    "tagged-runtime-bytes", "stock-project-prepare", "tagged-project-prepare", "project-nonce-pair",
    "startup-lease-create", "startup-unlock-preverify", "startup-unlock-keyevent", "startup-unlock-postverify",
})


@contextmanager
def callback_stage(phase):
    if phase not in CALLBACK_PHASES:
        raise ValueError("Unknown calibration callback phase")
    event = {"event": "android-calibration-callback", "phase": phase}
    print(json.dumps(dict(event, status="begin")), file=sys.stderr)
    try:
        yield
    except (Exception, SystemExit) as error:
        classification = next((kind for kind, cls in (("timeout", subprocess.TimeoutExpired), ("import", ImportError),
                                                      ("filesystem", OSError), ("value", ValueError), ("exit", SystemExit))
                               if isinstance(error, cls)), "other")
        if phase == "startup-unlock-keyevent" and isinstance(error, subprocess.TimeoutExpired):
            # _on_guest includes route checks. Classify the exact input subprocess
            # separately without reporting its arguments or captured output.
            cmd = error.cmd
            if isinstance(cmd, (tuple, list)) and tuple(cmd[-len(STARTUP_UNLOCK_COMMAND):]) == STARTUP_UNLOCK_COMMAND:
                classification = "unlock-input-timeout"
        print(json.dumps(dict(event, status="failed", classification=classification)), file=sys.stderr)
        raise
    print(json.dumps(dict(event, status="passed")), file=sys.stderr)


@dataclass(frozen=True)
class Settings:
    root: Path
    sdk: Path
    cli: Path
    cli_sha256: str
    apksigner: Path
    apksigner_sha256: str
    owner_script: Path
    owner_script_sha256: str
    discovery_manifest: Path
    stock_proto: Path
    official_android_archive: Path
    tagged_dex: Path
    png_only: bool = False


def need(condition, message):
    if not condition:
        raise ValueError(message)


def check_source(module, digest):
    need(runtime.digest(runtime.regular_bytes(Path(module.__file__), MIB)) == digest,
         "Expected the exact reviewed Android calibration helper")


def checked_file(path, digest, limit):
    need(path.is_absolute() and path.resolve(strict=True) == path
         and SHA256.fullmatch(digest) and runtime.digest(runtime.regular_bytes(path, limit)) == digest,
         f"Unexpected pinned file: {path.name}")


def read_json(path):
    return json.loads(runtime.regular_bytes(path, MIB))


def verify_prepared_project(project, nonce):
    rendezvous.require_private(project)
    state = project / ".nsh"
    rendezvous.require_private(state)
    need({entry.name for entry in project.iterdir()} == {*FIXTURE_SHA256, SESSION, ".nsh"}
         and not any(state.iterdir()), "Unexpected file or state in the prepared calibration project")
    for name, digest in FIXTURE_SHA256.items():
        need(runtime.digest(runtime.regular_bytes(project / name, MIB)) == digest,
             f"Prepared fixture differs from the approved original: {name}")
    session = runtime.regular_bytes(project / SESSION, 128)
    need(re.fullmatch(r"[a-f0-9]{16}", nonce) and nonce != "0" * 16
         and session == rendezvous.session_source(nonce).encode(),
         "Prepared calibration session does not match the generated nonce and timing budget")
    return runtime.digest(session)


class NativeReadyError(ValueError):
    def __init__(self, reason, *, child_exit=None):
        super().__init__("The native calibration ready file was unavailable")
        self.reason = reason
        self.child_exit = child_exit


def native_failure_hints(log):
    markers = {
        "app-entry": (b"no App.tsx", b"no app entry", b"nsh.json's entry"),
        "android-sdk": (b"Android SDK not found", b"no SDK build-tools", b"no NDK in the SDK"),
        "android-device": (b"no Android device or emulator", b"runs none of"),
        "runtime": (b"Android runtime is not at", b"runtime classes.dex missing", b"has no libnsh.so for"),
        "android-build": (b"aapt2 failed:", b"zipalign failed:", b"apksigner failed:",
                          b"create the debug keystore"),
        "android-install": (b"INSTALL_FAILED_", b"Failure [INSTALL_", b"adb install failed"),
        "app-connect": (b"the development host did not connect",),
        "fixture": (b"Expected the full portrait control", b"Missing native layout", b"Invalid session nonce"),
    }
    try:
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        with os.fdopen(os.open(log, flags), "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                return []
            prefix = stream.read(128 * 1024)
    except OSError:
        return []
    return [name for name, strings in markers.items() if any(item in prefix for item in strings)]


def original_ready(project, nonce, child):
    namespace = project / ".nsh"
    pattern = re.compile(rf"calibration-ready-{nonce}-([a-f0-9]{{32}})-[0-9]{{1,4}}-[0-9]{{1,4}}\.png")
    deadline = monotonic() + 120
    while monotonic() < deadline:
        result = child.poll()
        if result is not None:
            raise NativeReadyError("child-exit", child_exit=result)
        files = list(namespace.glob(f"calibration-ready-{nonce}-*.png"))
        if len(files) > 1:
            raise NativeReadyError("multiple-candidates")
        if files:
            path, = files
            match = pattern.fullmatch(path.name)
            if match is None:
                raise NativeReadyError("candidate-name")
            with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as source:
                info = os.fstat(source.fileno())
                if not (stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
                        and 0 <= info.st_size <= 32 * MIB):
                    raise NativeReadyError("candidate-file")
                if info.st_size >= 12:
                    source.seek(-12, os.SEEK_END)
                    if source.read(12) == b"\x00\x00\x00\x00IEND\xaeB\x60\x82":
                        return path, match[1]
        sleep(0.02)
    raise TimeoutError("The native ready file did not arrive before the startup deadline")


class ObserverTimeout(RuntimeError):
    pass


def observe(preflight, lease, argv):
    def expired(*_):
        raise ObserverTimeout("The Android observer exceeded its callback deadline")

    need(signal.getitimer(signal.ITIMER_REAL) == (0, 0), "The callback already has an active observer timer")
    previous = signal.signal(signal.SIGALRM, expired)
    previous_argv = sys.argv
    try:
        sys.argv = argv
        signal.setitimer(signal.ITIMER_REAL, 80)
        preflight.main(trace_lease=lease)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
        sys.argv = previous_argv


def stop_child(child):
    if child.poll() is not None:
        return
    child.terminate()
    try:
        child.wait(timeout=3)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait(timeout=3)


def junit_sha(path):
    raw = runtime.regular_bytes(path, MIB)
    root = ElementTree.fromstring(raw)
    need(root.tag == "testsuites" and len(root) == 1 and root[0].tag == "testsuite"
         and root[0].get("name") == FILE and len(root[0]) == 1, "Expected one native calibration test suite")
    suite, = root
    test, = suite
    need(test.tag == "testcase" and test.get("classname") == FILE and test.get("name") == CASE
         and len(test) == 0
         and all(root.get(key) == suite.get(key) == value
                 for key, value in {"tests": "1", "errors": "0", "failures": "0", "skipped": "0"}.items()),
         "The native real-input JUnit did not pass")
    return runtime.digest(raw)


def owned_directory(path):
    info = path.lstat()
    need(path.is_absolute() and path.resolve(strict=True) == path and stat.S_ISDIR(info.st_mode)
         and info.st_uid == os.getuid() and not info.st_mode & 0o022, "Expected a canonical owned runner directory")
    return info


def keystore_fingerprint(home):
    directory = home / ".android"
    directory_info = owned_directory(directory)
    key = directory / "debug.keystore"
    with os.fdopen(os.open(key, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as file:
        info = os.fstat(file.fileno())
        need(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o022
             and (not info.st_mode & 0o077 or not directory_info.st_mode & 0o077)
             and 0 < info.st_size <= MIB, "Expected the runner's private debug keystore")
        contents = file.read(MIB + 1)
        need(len(contents) == info.st_size, "Debug keystore changed during verification")
    return (info.st_dev, info.st_ino, runtime.digest(contents))


def signing_receipt(settings, apk, env, run):
    signed = run([str(settings.apksigner), "verify", "--print-certs", str(apk)],
                 capture_output=True, check=True, timeout=10, env=env)
    matches = re.findall(rb"^Signer #(\d+) certificate SHA-256 digest: ([a-fA-F0-9]{64})\r?$",
                         signed.stdout, re.MULTILINE)
    need(len(matches) == 1 and matches[0][0] == b"1", "Expected one verified APK signer")
    return matches[0][1].decode().lower()


def original_receipts(trial, owner, nonce, ready_path, attempt, *, png_only=False):
    extension, image_format = ("png", "PNG") if png_only else ("rgb", "RGB888")
    images, trace = trial / extension, trial / "trace"
    raw = read_json(images / "receipt.json")
    rv = read_json(images / "rendezvous.json")
    cap = read_json(trace / "capability.json")
    started = read_json(trace / "ready.json")
    finished = read_json(trace / "trace-receipt.json")
    need(raw["owner"] == cap["owner"] == owner and raw["physical_timeline"] == "unverified"
         and cap["guest"] == {"shell_uid": "2000", "boot": owner["boot"], "api": "35", "build_type": "userdebug"}
         and (raw["format"], raw["width"], raw["height"]) == (image_format, rendezvous.WIDTH, rendezvous.HEIGHT)
         and rv["status"] == "observed" and rv["failure"] is None and finished["status"] == "trace observed"
         and rv["physical_presentation_verified"] is False and finished["physical_presentation_verified"] is False
         and all((item["nonce"], item["attempt"]) == (nonce, attempt) for item in (rv, cap, started, finished)),
         "Originals and Perfetto do not prove the same successful native calibration rendezvous")
    ready = runtime.regular_bytes(ready_path, 32 * MIB)
    need((rv["ready_png"], rv["ready_png_sha256"]) == (ready_path.name, runtime.digest(ready)),
         "Native ready PNG no longer matches its original receipt")
    samples = raw["samples"]
    need(0 < len(samples) <= 48, "Unexpected number of original frames")
    publication = rv["publication"]
    first = publication["first_received_monotonic_ns"]
    start = publication["stream_started_monotonic_ns"]
    published = publication["published_monotonic_ns"]
    need(start == finished["raw_stream_started_monotonic_ns"]
         and first == samples[0]["host_received_monotonic_ns"]
         and started["start_command_monotonic_ns"] <= started["background_return_monotonic_ns"] <= start
         and start + rendezvous.STREAM_NS <= started["start_command_monotonic_ns"] + trace_capture.DURATION_MS * 1_000_000
         and 0 <= first - start <= published - start <= rendezvous.FIRST_BUDGET_NS
         and publication["stream_started_wall_ms"] <= publication["first_received_wall_ms"]
         <= publication["published_wall_ms"] <= publication["launch_by_wall_ms"]
         == publication["stream_started_wall_ms"] + rendezvous.FIRST_BUDGET_MS
         and 0 < rv["first_yellow_index"] < len(samples)
         and rv["observed_postmark_us"] >= 100_000 and rv["observed_postmark_receive_ns"] >= 100_000_000,
         "Missing the measured first-frame handoff or postmark coverage")
    for index, frame in enumerate(samples):
        name = f"{index:03d}.{extension}"
        receive = frame["host_received_monotonic_ns"]
        need(frame["file"] == name and start <= receive <= start + rendezvous.STREAM_NS,
             "Unexpected original frame identity or receive clock")
        limit = inline_png.PNG_MAX_BYTES if png_only else rendezvous.FRAME_BYTES
        data = runtime.regular_bytes(images / name, limit)
        need(runtime.digest(data) == frame["sha256"], "Original frame changed")
        if png_only:
            wall = frame["host_received_wall_ms"]
            decoded = frame["host_png_decoded_monotonic_ns"]
            need(len(data) == frame["bytes"] and receive <= decoded
                 and publication["stream_started_wall_ms"] * 1000 <= frame["host_before_copy_unix_us"] <= (wall + 1) * 1000
                 and (index != 0 or (decoded <= published and wall == publication["first_received_wall_ms"])),
                 "Missing original PNG receipt or its bounded first decode")
        else:
            need(len(data) == rendezvous.FRAME_BYTES, "Original RGB frame changed")
    need(started["capability_sha256"] == runtime.digest(runtime.regular_bytes(trace / "capability.json", MIB))
         and cap["config_sha256"] == runtime.digest(trace_capture.CONFIG)
         and runtime.regular_bytes(trace / "perfetto-config.pbtxt", MIB) == trace_capture.CONFIG,
         "The original Perfetto configuration or capability receipt changed")
    saved = runtime.regular_bytes(trace / "calibration.pftrace", trace_capture.MAX_TRACE_BYTES)
    counts = trace_capture.packet_inventory(saved)
    need(finished["trace_bytes"] == len(saved) and finished["trace_sha256"] == runtime.digest(saved)
         and finished["packet_counts"] == counts and all(counts.values()), "Unexpected original Perfetto bytes")
    runtime.write_new(trial / "native-ready.png", ready)
    result = {"trace_sha256": finished["trace_sha256"], "native_ready_sha256": runtime.digest(ready)}
    if png_only:
        need(raw["frame_limit_reached"] is (len(samples) == 48), "Unexpected PNG frame limit receipt")
        result.update(
            png_frames=len(samples),
            png_frame_limit_reached=raw["frame_limit_reached"],
            png_wire_bytes=sum(frame["bytes"] for frame in samples),
            png_first_receive_ns=first - start,
            png_first_decode_ns=samples[0]["host_png_decoded_monotonic_ns"] - first,
            png_received_gaps_ns=[b["host_received_monotonic_ns"] - a["host_received_monotonic_ns"]
                                  for a, b in zip(samples, samples[1:])],
            png_before_copy_gaps_us=[b["host_before_copy_unix_us"] - a["host_before_copy_unix_us"]
                                     for a, b in zip(samples, samples[1:])],
        )
    else:
        result["rgb_frames"] = len(samples)
    return result


def run_pair(settings, *, preflight, new_lease, installed_apk, spawn=subprocess.Popen, run=subprocess.run):
    """Run once under the provisioner's callback; its PID-aware cleanup remains the outer boundary."""
    with callback_stage("callback-scope"):
        need(callable(new_lease) and callable(installed_apk),
             "A live lease and scoped installed-APK checker are required")
        frozen = {key: os.environ.get(key) for key in CALLBACK_FIELDS}
        need(all(frozen.values()), "Launch only from the exclusive owned Android callback")
    with callback_stage("callback-home"):
        home = Path(frozen["HOME"])
        need(home == Path(pwd.getpwuid(os.getuid()).pw_dir).resolve(strict=True),
             "The callback must keep the runner account's original HOME")
        owned_directory(home)
    with callback_stage("trial-root"):
        owned_directory(settings.root)
        rendezvous.require_private(settings.root)
    with callback_stage("sdk-binding"):
        need(settings.sdk.is_absolute()
             and all(os.environ.get(key) == str(settings.sdk) for key in ("ANDROID_HOME", "ANDROID_SDK_ROOT"))
             and settings.apksigner.is_relative_to(settings.sdk / "build-tools"),
             "Expected the admitted SDK and its pinned Android build-tools")
    with callback_stage("reviewed-helpers"):
        for name, module in (("preflight", preflight), ("runtime", runtime), ("rendezvous", rendezvous),
                             ("trace", trace_capture), ("inline-png", inline_png)):
            check_source(module, SHAS[name])
    with callback_stage("cli-pin"):
        checked_file(settings.cli, settings.cli_sha256, 256 * MIB)
    with callback_stage("signer-pin"):
        checked_file(settings.apksigner, settings.apksigner_sha256, MIB)
    with callback_stage("owner-script-pin"):
        checked_file(settings.owner_script, settings.owner_script_sha256, MIB)
    with callback_stage("proto-pin"):
        checked_file(settings.stock_proto, rendezvous.STOCK_PROTO, MIB)
    with callback_stage("stock-descriptor"):
        from aemu.proto.emulator_controller_pb2 import DESCRIPTOR

        rendezvous.verify_stock_proto(settings.stock_proto, DESCRIPTOR)
        if settings.png_only:
            from aemu.proto.emulator_controller_pb2 import ImageFormat

            inline_png.request(ImageFormat)
    with callback_stage("staged-runtime-receipt"):
        inputs = runtime.read_inputs(settings.official_android_archive, settings.tagged_dex)
        stage = inputs.receipt()
        need(read_json(settings.root / "stage.json") == stage, "Unexpected authenticated staged-runtime receipt")
    variants = ("stock",) if settings.png_only else runtime.VARIANTS
    projects, nonces = {}, {}
    for variant in variants:
        with callback_stage(f"{variant}-runtime-bytes"):
            item = stage["trials"][variant]
            for member, content in inputs.files(variant).items():
                path = runtime.owned_path(settings.root, Path(item["runtime"]) / runtime.RUNTIME / member)
                need(runtime.regular_bytes(path, len(content)) == content, "Staged runtime bytes changed before trial")
        with callback_stage(f"{variant}-project-prepare"):
            projects[variant] = settings.root / item["fresh_project"]
            nonces[variant] = rendezvous.prepare(projects[variant])
    if not settings.png_only:
        with callback_stage("project-nonce-pair"):
            need(len(set(nonces.values())) == 2, "Stock and tagged require distinct session nonces")

    owner = None
    installed = None
    prior_signer = None
    trial_records = {}
    for variant in variants:
        trial = settings.root / variant
        project, nonce = projects[variant], nonces[variant]
        phase = "admission-lease"
        try:
            need({key: os.environ.get(key) for key in CALLBACK_FIELDS} == frozen, "The exclusive callback identity changed")
            lease = new_lease(nonce)
            current = lease.owner
            need(lease.serial == SERIAL and current["boot"] == frozen["BOOT_ID"] and (owner is None or current == owner),
                 "The Android lease changed between trials")
            owner = current
            lease.verify(owner)
            phase = "admission-installed-apk"
            need(installed_apk(lease) == installed, "The expected stock absence or verified first APK no longer holds")
            if prior_signer is not None:
                need(keystore_fingerprint(home) == prior_signer[0],
                     "The runner's debug keystore changed before the tagged trial")
            phase = "admission-observer-identity"
            need(preflight.identity(settings.owner_script, lease) == owner, "Observer did not resolve the admitted owner")
            phase = "admission-manifest"
            manifest = preflight.manifest(settings.discovery_manifest, owner["pid"], stock=True)
            phase = "admission-controller"
            preflight.endpoint(manifest, owner["pid"])
            phase = "admission-capture-storage"
            need(disk_usage(trial).free >= 2 * 48 * rendezvous.FRAME_BYTES,
                 "The trial requires raw capture headroom")
            cache = trial / "cache"
            cache.mkdir(mode=0o700)
            env = dict(os.environ)
            env.pop("NSH_FRAME_CALIBRATION_NONCE", None)
            env.update(ADB_SERVER_SOCKET="tcp:127.0.0.1:5037",
                       NSH_RUNTIME=str(trial / "runtime"), NSH_CACHE=str(cache))
            if variant == "tagged":
                env["NSH_FRAME_CALIBRATION_NONCE"] = nonce
            args = [str(settings.cli), "test", FILE, "--target", "android", "--device", SERIAL,
                    "--junit", str(trial / "native.xml")]
            phase = "fixture"
            session_hash = verify_prepared_project(project, nonce)
            runtime.write_receipt(trial / "invocation.json", {
                "variant": variant, "argv": args, "cwd": str(project), "nonce": nonce,
                "fixture_sha256": FIXTURE_SHA256, "generated_session_sha256": session_hash,
                "environment": {key: env[key] for key in (
                    "HOME", "ANDROID_HOME", "ADB_SERVER_SOCKET", "NSH_RUNTIME", "NSH_CACHE",
                    "NSH_FRAME_CALIBRATION_NONCE") if key in env},
            })
            phase = "native-start"
            log = trial / "host.log"
            with os.fdopen(os.open(log, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as output:
                child = spawn(args, cwd=project, env=env, stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT)
                try:
                    phase = "native-ready"
                    ready, attempt = original_ready(project, nonce, child)
                    phase = "observer"
                    image_extension = "png" if settings.png_only else "rgb"
                    observer_mode = ["--stock-inline-png"] if settings.png_only else []
                    observe(preflight, lease, [
                        "preflight.py", "--owner-script", str(settings.owner_script), "--manifest", str(settings.discovery_manifest),
                        "--calibration-project", str(project), "--calibration-nonce", nonce,
                        "--stock-proto", str(settings.stock_proto), "--authorized-capture-output", str(trial / image_extension),
                        "--trace-output", str(trial / "trace"), *observer_mode,
                    ])
                    phase = "native-exit"
                    need(child.wait(timeout=30) == 0, "The native calibration test failed")
                finally:
                    stop_child(child)
            phase = "verify-trial"
            lease.verify(owner)
            native = junit_sha(trial / "native.xml")
            apk = runtime.verify(settings.root, variant, inputs)
            runtime.write_receipt(trial / "apk-members.json", apk)
            signer = (keystore_fingerprint(home), signing_receipt(settings, settings.root / apk["apk"], env, run))
            need(prior_signer is None or prior_signer == signer, "The paired APK signer or private debug keystore changed")
            prior_signer = signer
            installed = installed_apk(lease)
            need(isinstance(installed, str) and SHA256.fullmatch(installed) and installed == apk["apk_sha256"],
                 "The device APK does not match the verified native trial build")
            observations = original_receipts(trial, owner, nonce, ready, attempt, png_only=settings.png_only)
            trial_records[variant] = {
                "status": "observed", "variant": variant, "nonce": nonce, "attempt": attempt,
                "owner": owner, "native_junit_sha256": native, "apk_sha256": installed,
                "signer_certificate_sha256": signer[1], **observations, "physical_presentation_verified": False,
            }
            runtime.write_receipt(trial / "trial-receipt.json", trial_records[variant])
        except (Exception, SystemExit) as error:
            receipt = {"status": "incomplete", "variant": variant, "phase": phase,
                       "error_kind": type(error).__name__, "physical_presentation_verified": False}
            if (phase.startswith("admission-") and isinstance(error, preflight.Unavailable)
                    and isinstance(error.reason, preflight.AdmissionReason)):
                receipt["admission_reason"] = error.reason.value
            if phase == "native-ready":
                receipt["host_log_hints"] = native_failure_hints(log)
                if isinstance(error, NativeReadyError):
                    receipt["native_ready_reason"] = error.reason
                    if error.child_exit is not None:
                        receipt["native_exit"] = error.child_exit
            runtime.write_receipt(trial / "trial-receipt.json", receipt)
            raise
    receipt_name, status = (("png-control-receipt.json", "stock-inline-png-control-observed") if settings.png_only
                            else ("pair-receipt.json", "paired-calibration-observed"))
    result = {"status": status, "trials": trial_records, "physical_presentation_verified": False}
    runtime.write_receipt(settings.root / receipt_name, result)
    return result
