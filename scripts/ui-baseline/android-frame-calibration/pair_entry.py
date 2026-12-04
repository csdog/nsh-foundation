"""Run the reviewed Android calibration pair within one disposable callback."""
import json
import os
from pathlib import Path
import re
import stat
import sys

from installed_host import inspect_installed_host
from pair_driver import Settings, run_pair
import preflight
from trace_lease import TraceLease, issued

HOME_CONTEXT = Path.home()
CLI_SHA256 = "b61339bfc96e6dd2e6c8a684e2dc3f0af619a100a79e9622fe17e9435df89975"
SIGNER_SHA256 = "b47549e373b895ce6ca620d0c7887e674d9615ffa837a86ac601dcfd04adb0f0"
OWNER_SHA256 = "84f9c76d5f138369e490b8fc5677f4da3045aafa47de6394b5c5c55377ec3b66"
READY_NAME = re.compile(r"calibration-ready-[0-9a-f]{16}-[0-9a-f]{32}-[0-9]{1,4}-[0-9]{1,4}\.png")


def discovery(pid):
    roots = [
        Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")),
        Path(os.environ["ANDROID_AVD_HOME"]),
        HOME_CONTEXT / ".android",
    ]
    candidates = {
        root / "avd" / "running" / f"pid_{pid}.ini" for root in roots if root.is_absolute()
    }
    found = sorted(path for path in candidates if path.exists())
    if len(found) != 1:
        raise ValueError("Expected one existing protected discovery record for the owned emulator")
    return found[0]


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


def main():
    module = Path(__file__).resolve().parent
    work = Path(os.environ["NSH_ANDROID_CALIBRATION_WORK"])
    proof = work / "provision"
    sdk = Path(os.environ["ANDROID_HOME"])
    record = issued(proof, os.environ)
    pid = int(record["LAUNCHER_OWNER"].split()[0])
    manifest = discovery(pid)

    def installed_apk(lease):
        report = inspect_installed_host(lease)
        with (work / "evidence" / "installed-host.jsonl").open("a", encoding="utf-8") as output:
            output.write(json.dumps(report, sort_keys=True) + "\n")
        apk = report["apk"]
        return None if apk is None else apk["sha256"]

    display_prepared = False

    def new_lease(nonce):
        nonlocal display_prepared
        lease = TraceLease(sdk, proof, nonce)
        if not display_prepared:
            owner = lease.owner
            lease.verify(owner)
            # The normal baseline boot dismisses the stock lock screen before running its fixture.
            lease._checked(lease._on_guest(("shell", "-T", "input", "keyevent", "82"), 5))
            lease.verify(owner)
            display_prepared = True
        return lease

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
    )
    try:
        run_pair(settings, preflight=preflight, installed_apk=installed_apk,
                 new_lease=new_lease)
    finally:
        archive_ready(work)


if __name__ == "__main__":
    try:
        main()
    except (Exception, SystemExit) as error:
        # The diagnostic artifacts preserve structured status without ADB or gRPC credentials.
        sys.exit(f"Android calibration remains incomplete ({type(error).__name__})")
