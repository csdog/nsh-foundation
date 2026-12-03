"""Buffer an original Android 15 InputDispatcher dump on the owned guest."""

from pathlib import Path
import re
import subprocess


PREFIX = "/data/local/tmp/nsh-drawer-input."
MANAGED = ["adb", "-s", "emulator-5554"]
MAX_BYTES = 512 * 1024


def read_complete_input_dump(path: Path):
    """Reject a truncated, timed out or otherwise incomplete original dump."""
    with path.open("rb") as source:
        raw = source.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Android 15 InputDispatcher snapshot is too large")
    dump = raw.decode()
    # Android 15 ends the Java dump with the mic-mute LED count and its rows.
    tail = re.search(r"(?m)^ +KeyboardLedController: (\d+) keyboard mic mute lights\n([\s\S]*)$", dump)
    if (not dump.startswith("INPUT MANAGER (dumpsys input)\n") or not dump.endswith("\n") or tail is None
            or "\nInput Manager Service (Java) State:\n" not in dump[:tail.start()]
            or int(tail[1]) != len(tail[2].strip().splitlines())
            or any(error in dump for error in ("DUMP TIMEOUT", "Failed to ", "Error in poll while dumping service",
                                                "Error with service 'input' while dumping"))):
        raise ValueError("Incomplete Android 15 InputDispatcher snapshot")
    return dump


def pull_guest_input_dump(adb, partial: Path, *, bound=lambda seconds: seconds):
    """Retain the raw file locally and release only the exact guest file allocated here."""
    if adb != MANAGED or partial.exists() or partial.is_symlink():
        raise ValueError("Expected a fresh snapshot on the managed Android emulator")
    lease = subprocess.check_output(
        [*adb, "shell", "-T", f"umask 077; mktemp {PREFIX}XXXXXXXX"], timeout=bound(2), text=True,
    )
    if not re.fullmatch(rf"{re.escape(PREFIX)}[A-Za-z0-9]{{8}}\n", lease):
        raise ValueError("Missing exact Android InputDispatcher guest file receipt")
    remote = lease.rstrip("\n")
    failed = False
    try:
        dump = subprocess.run(
            [*adb, "shell", "-T", f"test -f {remote} && test ! -L {remote} || exit 1; "
             f"dumpsys -T 1200 input > {remote} 2>&1"],
            timeout=bound(3), capture_output=True,
        )
        # A failed service call can still have useful original partial bytes.
        subprocess.run([*adb, "pull", remote, str(partial)], timeout=bound(3), check=True, capture_output=True)
        dump.check_returncode()
    except (OSError, ValueError, subprocess.SubprocessError):
        failed = True
        raise
    finally:
        try:
            subprocess.run([*adb, "shell", "-T", "rm", "-f", "--", remote],
                           timeout=bound(2), check=True, capture_output=True)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            name = partial.name.removesuffix(".log.partial")
            partial.with_name(f"{name}-guest-cleanup.log").write_text(f"{error}\n")
            if not failed:
                raise
