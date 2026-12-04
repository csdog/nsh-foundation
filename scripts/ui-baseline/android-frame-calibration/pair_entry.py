"""Run the reviewed Android calibration pair within one disposable callback."""
import json
import os
from pathlib import Path
import re
import stat
import sys

from installed_host import inspect_installed_host
from pair_driver import STARTUP_UNLOCK_COMMAND, Settings, callback_stage, run_pair
import preflight
from trace_lease import TraceLease, issued

HOME_CONTEXT = Path.home()
UID_RUNTIME_BASE = Path("/run/user")
CLI_SHA256 = "b61339bfc96e6dd2e6c8a684e2dc3f0af619a100a79e9622fe17e9435df89975"
SIGNER_SHA256 = "b47549e373b895ce6ca620d0c7887e674d9615ffa837a86ac601dcfd04adb0f0"
OWNER_SHA256 = "84f9c76d5f138369e490b8fc5677f4da3045aafa47de6394b5c5c55377ec3b66"
STARTUP_UNLOCK_TIMEOUT = 12
READY_NAME = re.compile(r"calibration-ready-[0-9a-f]{16}-[0-9a-f]{32}-[0-9]{1,4}-[0-9]{1,4}\.png")


def absolute_root(value):
    path = Path(value)
    if not path.is_absolute() or ".." in path.parts or "\x00" in value:
        raise ValueError("Invalid Android emulator discovery root")
    return path


def discovery(pid):
    if type(pid) is not int or pid < 1:
        raise ValueError("Expected a positive leased emulator PID")
    # The 37.3.10 Linux writer uses this UID directory or ConfigDirs' user directory.
    # XDG is a public discovery-client convention and never suppresses the stock UID scope.
    uid_runtime = UID_RUNTIME_BASE / str(os.getuid())
    roots = {"uid-runtime": uid_runtime, "account-home": absolute_root(str(HOME_CONTEXT)) / ".android"}
    for variable, scope in (("XDG_RUNTIME_DIR", "xdg-runtime"), ("ANDROID_EMULATOR_HOME", "emulator-home"),
                            ("ANDROID_AVD_HOME", "avd-home")):
        if value := os.environ.get(variable):
            roots[scope] = absolute_root(value)
    # For prefs and SDK home the emulator may use the configured root itself or its legacy .android child.
    for variable, scope in (("ANDROID_PREFS_ROOT", "prefs-root"), ("ANDROID_SDK_HOME", "sdk-home")):
        if value := os.environ.get(variable):
            root = absolute_root(value)
            roots[scope] = root
            roots[f"{scope}-legacy"] = root / ".android"
    candidates = set()
    matches = dict.fromkeys(roots, 0)
    for scope, root in roots.items():
        try:
            parent = (root / "avd/running").resolve(strict=True)
            path = parent / f"pid_{pid}.ini"
            path.lstat()  # Count a dangling final symlink as an ambiguous or rejected candidate.
        except (FileNotFoundError, NotADirectoryError):
            continue
        matches[scope] = 1
        candidates.add(path)
    print(json.dumps({"event": "android-calibration-discovery", "uid_runtime_available": uid_runtime.is_dir(),
                      "scope_matches": matches, "candidate_count": len(candidates)}), file=sys.stderr)
    if len(candidates) != 1:
        raise ValueError("Expected one existing protected discovery record for the owned emulator")
    return candidates.pop()


def archive_ready(work):
    for variant in ("stock", "tagged"):
        prep = work / "trials" / variant / "project" / ".nsh"
        candidates = sorted(path for path in prep.glob("calibration-ready-*.png") if READY_NAME.fullmatch(path.name))
        if len(candidates) == 1:
            raw, = candidates
            if raw.is_symlink() or not raw.is_file():
                continue
            with os.fdopen(os.open(raw, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as original:
                info = os.fstat(original.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or not 12 <= info.st_size <= 32 * 1024 * 1024:
                    continue
                contents = original.read(info.st_size + 1)
            if len(contents) == info.st_size and contents.endswith(b"\x00\x00\x00\x00IEND\xaeB`\x82"):
                output = work / "evidence" / f"{variant}-{raw.name}"
                with output.open("xb") as destination:
                    destination.write(contents)


def main(*, png_only=False):
    with callback_stage("callback-environment"):
        module = Path(__file__).resolve().parent
        work = Path(os.environ["NSH_ANDROID_CALIBRATION_WORK"])
        proof = work / "provision"
        sdk = Path(os.environ["ANDROID_HOME"])
    with callback_stage("issued-lease"):
        record = issued(proof, os.environ)
        pid = int(record["LAUNCHER_OWNER"].split()[0])
    with callback_stage("discovery-selection"):
        manifest = discovery(pid)
    with callback_stage("discovery-protection"):
        preflight.manifest(manifest, pid, stock=True)

    def installed_apk(lease):
        report = inspect_installed_host(lease)
        with (work / "evidence" / "installed-host.jsonl").open("a", encoding="utf-8") as output:
            output.write(json.dumps(report, sort_keys=True) + "\n")
        apk = report["apk"]
        return None if apk is None else apk["sha256"]

    display_prepared = False
    unlock_attempted = False

    def new_lease(nonce):
        nonlocal display_prepared, unlock_attempted
        if unlock_attempted and not display_prepared:
            raise ValueError("The one startup unlock was not verified")
        with callback_stage("startup-lease-create"):
            lease = TraceLease(sdk, proof, nonce)
        if not display_prepared:
            with callback_stage("startup-unlock-preverify"):
                owner = lease.owner
                lease.verify(owner)
            with callback_stage("startup-unlock-keyevent"):
                # The normal baseline also dismisses the stock lock screen with keyevent 82.
                # A timeout leaves delivery uncertain. Never issue a second copy on this boot.
                unlock_attempted = True
                lease._checked(lease._on_guest(STARTUP_UNLOCK_COMMAND, STARTUP_UNLOCK_TIMEOUT))
            with callback_stage("startup-unlock-postverify"):
                lease.verify(owner)
            display_prepared = True
        return lease

    with callback_stage("callback-settings"):
        settings = Settings(
            root=work / "trials",
            sdk=sdk,
            cli=work / "cli/nsh/bin/nsh",
            cli_sha256=CLI_SHA256,
            apksigner=sdk / "build-tools/35.0.1/apksigner",
            apksigner_sha256=SIGNER_SHA256,
            owner_script=module.parent / "boot-android.sh",
            owner_script_sha256=OWNER_SHA256,
            discovery_manifest=manifest,
            stock_proto=(sdk / "emulator/lib/emulator_controller.proto").resolve(strict=True),
            official_android_archive=work / "android.tar.gz",
            tagged_dex=module / "tagged-classes.dex",
            png_only=png_only,
        )
    try:
        run_pair(settings, preflight=preflight, installed_apk=installed_apk,
                 new_lease=new_lease)
    finally:
        archive_ready(work)


if __name__ == "__main__":
    try:
        if sys.argv[1:] not in ([], ["--stock-inline-png"]):
            raise ValueError("Expected one fixed calibration mode")
        main(png_only=bool(sys.argv[1:]))
    except (Exception, SystemExit):
        # Callback stage logs and trial receipts expose only fixed classifications.
        sys.exit("Android calibration remains incomplete")
