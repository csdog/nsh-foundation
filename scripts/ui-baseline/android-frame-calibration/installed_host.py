"""Read an APK receipt for the calibration package on an already admitted lease."""
import re

from trace_lease import TraceLease


PACKAGE = "com.longbridge.nsh.host"
PACKAGE_PATH = ("shell", "-T", "/system/bin/pm", "path", "--user", "0", PACKAGE)
BASE = re.compile(rb"package:(/data/app/~~[A-Za-z0-9_-]{22}==/com\.longbridge\.nsh\.host-[A-Za-z0-9_-]{22}==/base\.apk)\n")
FILE_STAT = re.compile(rb"regular file:([1-9][0-9]{0,9}):[0-9]{1,20}:[1-9][0-9]{0,19}:[0-9]{1,12}:[0-9]{1,12}\n")
MAX_APK_SIZE = 256 * 1024 * 1024


def _path(lease):
    result = lease._on_guest(PACKAGE_PATH, 4)
    if result.returncode == 1 and result.stdout == b"" and result.stderr == b"":
        # Android 15's exact-package path command returns 1 with no output when
        # getApplicationInfo returns null. Successful snapshots independently
        # prove the same Package Manager accepts `pm path` on the original boot.
        return None
    output = lease._checked(result)
    match = BASE.fullmatch(output)
    if match is None:
        raise ValueError("Expected one canonical base APK for the calibration package on Android user 0")
    return match[1].decode("ascii")


def _file_info(lease, path):
    resolved = lease._checked(lease._on_guest(("shell", "-T", "/system/bin/toybox", "readlink", "-f", path), 4))
    if resolved != (path + "\n").encode("ascii"):
        raise ValueError("Calibration base APK resolves outside its Package Manager path")
    metadata = lease._checked(lease._on_guest(
        ("shell", "-T", "/system/bin/toybox", "stat", "-c", "%F:%s:%d:%i:%Y:%Z", path), 4,
    ))
    match = FILE_STAT.fullmatch(metadata)
    if match is None or int(match[1]) > MAX_APK_SIZE:
        raise ValueError("Calibration base APK is outside the regular-file size bound")
    return metadata, int(match[1])


def inspect_installed_host(lease: TraceLease) -> dict:
    """Return JSON-compatible proof for precisely this package and leased boot."""
    if type(lease) is not TraceLease:
        raise TypeError("Expected an already admitted calibration TraceLease")
    owner = lease.owner
    lease.verify(owner)
    path = _path(lease)
    evidence = {"package": PACKAGE, "user": 0, "owner": owner, "serial": lease.serial,
                "status": "absent", "apk": None}
    if path is not None:
        metadata, size = _file_info(lease, path)
        result = lease._on_guest(("shell", "-T", "/system/bin/toybox", "sha256sum", path), 8)
        output = lease._checked(result)
        digest = re.fullmatch(rb"([a-f0-9]{64})  " + re.escape(path.encode("ascii")) + rb"\n", output)
        if digest is None:
            raise ValueError("Malformed SHA-256 receipt for the calibration base APK")
        if _file_info(lease, path) != (metadata, size):
            raise ValueError("Calibration base APK changed during hashing")
        evidence.update(status="present", apk={"path": path, "size": size, "sha256": digest[1].decode("ascii")})
    if _path(lease) != path:
        raise ValueError("Calibration package changed during APK inspection")
    lease.verify(owner)
    return evidence


def installed_calibration_apk_sha256(lease: TraceLease) -> str | None:
    """Callable for drivers that only need authoritative absence or the exact installed APK digest."""
    apk = inspect_installed_host(lease)["apk"]
    return None if apk is None else apk["sha256"]
