"""Stage private NSH Android calibration bytes and verify the resulting test APK offline."""
from argparse import ArgumentParser
from dataclasses import dataclass
from hashlib import sha1, sha256
from io import BytesIO
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import struct
import tarfile
import zipfile
from zlib import adler32, error as ZlibError


SDK_COMMIT = "3f8ecd8b3c55ad6274c6babbf7ee55c4cd4ae359"
TAGGED_JAVA_COMMIT = "5a8e6fa47464dd3e87f0f1744289c1d9fdfe665d"
CONTROL_COMMIT = "ae0f83bc57a80868ffae30f6c758065668bec082"
OFFICIAL_SHA = "8503e4d4ee853dfeadf0e5dc984811767da8bc2e9309031870b9309375b754fb"
TAGGED_SHA = "26417c3185ba7267f3f52bf8d58171394d6ca52aab45f2d4e40a461c6e4f65ff"
RUNTIME = Path("android/dev")
DEX = "classes.dex"
JNI = "lib/x86_64/libnsh.so"
TAR_PREFIX = f"nsh/runtime/{RUNTIME.as_posix()}"
COMPONENT_RECORD = "nsh/components/android.json"
APK = Path("project/.nsh/test/android/NshDev.apk")
VARIANTS = ("stock", "tagged")
MIB = 1024 * 1024


def digest(data):
    return sha256(data).hexdigest()


def regular_bytes(path, limit):
    # No path supplied as an archive, staged payload, receipt, or APK may redirect the read.
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= limit:
            raise ValueError(f"Expected a bounded regular file: {path.name}")
        data = source.read(limit + 1)
        if len(data) != info.st_size:
            raise ValueError(f"File size changed while reading: {path.name}")
        return data


def check_dex(data):
    if len(data) < 112 or not re.fullmatch(rb"dex\n(?:035|037|038|039|040)\x00", data[:8]):
        raise ValueError("Expected one standard Android DEX file")
    if (struct.unpack_from("<III", data, 32) != (len(data), 112, 0x12345678)
            or sha1(data[32:]).digest() != data[12:32]
            or adler32(data[12:]) != struct.unpack_from("<I", data, 8)[0]):
        raise ValueError("Android DEX header or checksums do not match its bytes")


def check_jni(data):
    if (len(data) < 64 or data[:7] != b"\x7fELF\x02\x01\x01"
            or struct.unpack_from("<HHI", data, 16) != (3, 62, 1)):
        raise ValueError("Expected an ELF64 little-endian x86_64 JNI shared library")


@dataclass(frozen=True)
class RuntimeInputs:
    stock_dex: bytes
    tagged_dex: bytes
    jni: bytes

    def files(self, variant):
        dex = {"stock": self.stock_dex, "tagged": self.tagged_dex}[variant]
        return {DEX: dex, JNI: self.jni}

    def receipt(self):
        return {
            "format": 1,
            "kind": "private-android-runtime-stage",
            "sdk_commit": SDK_COMMIT,
            "tagged_java_commit": TAGGED_JAVA_COMMIT,
            "control_commit": CONTROL_COMMIT,
            "official_android_archive_sha256": OFFICIAL_SHA,
            "abi": "x86_64",
            "trials": {
                variant: {
                    "runtime": f"{variant}/runtime",
                    "fresh_project": f"{variant}/project",
                    "apk": f"{variant}/{APK.as_posix()}",
                    "members_sha256": {name: digest(data) for name, data in self.files(variant).items()},
                }
                for variant in VARIANTS
            },
        }


def read_inputs(official, tagged):
    tagged_dex = regular_bytes(tagged, 16 * MIB)
    if digest(tagged_dex) != TAGGED_SHA:
        raise ValueError("Tagged DEX does not match the reviewed build SHA-256")
    check_dex(tagged_dex)

    original = regular_bytes(official, 256 * MIB)
    if digest(original) != OFFICIAL_SHA:
        raise ValueError("Android tar does not match the pinned official v0.7.0 SHA-256")
    limits = {COMPONENT_RECORD: 4096, f"{TAR_PREFIX}/{DEX}": 16 * MIB, f"{TAR_PREFIX}/{JNI}": 192 * MIB}
    selected = {}
    # Only read named bytes, without extracting archive paths, links, or modes.
    with tarfile.open(fileobj=BytesIO(original), mode="r:gz") as archive:
        for item in archive:
            if item.name not in limits:
                continue
            if item.name in selected or not item.isreg() or not 0 < item.size <= limits[item.name]:
                raise ValueError(f"Duplicate or invalid Android tar member: {item.name}")
            with archive.extractfile(item) as member:
                selected[item.name] = member.read()
    if selected.keys() != limits.keys():
        raise ValueError("Official Android tar lacks the component record or x86_64 dev runtime")
    if json.loads(selected[COMPONENT_RECORD]) != {"version": "0.7.0", "commit": SDK_COMMIT[:7]}:
        raise ValueError("Android tar component record does not match the pinned SDK build")
    stock_dex = selected[f"{TAR_PREFIX}/{DEX}"]
    jni = selected[f"{TAR_PREFIX}/{JNI}"]
    check_dex(stock_dex)
    check_jni(jni)
    if stock_dex == tagged_dex:
        raise ValueError("Stock and tagged trials must use different DEX bytes")
    return RuntimeInputs(stock_dex, tagged_dex, jni)


def write_new(path, data):
    with path.open("xb") as output:
        os.fchmod(output.fileno(), 0o600)
        output.write(data)


def write_receipt(path, receipt):
    write_new(path, (json.dumps(receipt, indent=2) + "\n").encode())


def stage(root, inputs):
    root.mkdir(mode=0o700, exist_ok=False)
    for variant in VARIANTS:
        directory = root / variant / "runtime" / RUNTIME
        (directory / "lib/x86_64").mkdir(mode=0o700, parents=True)
        for name, data in inputs.files(variant).items():
            write_new(directory / name, data)
    write_receipt(root / "stage.json", inputs.receipt())


def owned_path(root, relative):
    for path in (root, *(root / parent for parent in reversed(relative.parents) if parent != Path("."))):
        info = path.lstat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o022 or (path == root and info.st_mode & 0o077)):
            raise ValueError("Expected the private, owned, non-symlink trial directory")
    return root / relative


def apk_members(data, wanted):
    with zipfile.ZipFile(BytesIO(data)) as archive:
        files = {}
        for item in archive.infolist():
            name = item.filename
            if item.is_dir():
                continue
            if (name in files or name != item.orig_filename or name != PurePosixPath(name).as_posix()
                    or name.startswith("/") or "\\" in name or ".." in PurePosixPath(name).parts):
                raise ValueError("Ambiguous APK file member")
            files[name] = item
        dex_and_native = {name for name in files if re.fullmatch(r"classes[0-9]*\.dex", name) or name.startswith("lib/")}
        if dex_and_native != wanted.keys() or "AndroidManifest.xml" not in files:
            raise ValueError("APK must contain the expected sole DEX, x86_64 JNI and manifest")
        manifest = files["AndroidManifest.xml"]
        if (stat.S_IFMT(manifest.external_attr >> 16) not in (0, stat.S_IFREG)
                or manifest.flag_bits & 1 or manifest.file_size <= 0):
            raise ValueError("APK manifest must be a nonempty regular member")
        actual = {}
        for name, expected in wanted.items():
            member = files[name]
            kind = stat.S_IFMT(member.external_attr >> 16)
            if (kind not in (0, stat.S_IFREG) or member.flag_bits & 1 or member.file_size != len(expected)
                    or archive.read(member) != expected):
                raise ValueError(f"APK member bytes do not match the staged trial: {name}")
            actual[name] = digest(expected)
        return actual


def verify(root, variant, inputs):
    expected_stage = inputs.receipt()
    staged = owned_path(root, Path("stage.json"))
    stage_bytes = regular_bytes(staged, 64 * 1024)
    if json.loads(stage_bytes) != expected_stage:
        raise ValueError("Stage receipt does not match the authenticated inputs")
    wanted = inputs.files(variant)
    for name, expected in wanted.items():
        path = owned_path(root, Path(variant) / "runtime" / RUNTIME / name)
        if regular_bytes(path, len(expected)) != expected:
            raise ValueError(f"Staged runtime member changed: {name}")
    apk = owned_path(root, Path(variant) / APK)
    data = regular_bytes(apk, 256 * MIB)
    return {
        "format": 1,
        "kind": "private-android-apk-member-verification",
        **expected_stage["trials"][variant],
        "variant": variant,
        "sdk_commit": SDK_COMMIT,
        "tagged_java_commit": TAGGED_JAVA_COMMIT,
        "control_commit": CONTROL_COMMIT,
        "stage_sha256": digest(stage_bytes),
        "apk_sha256": digest(data),
        "members_sha256": apk_members(data, wanted),
        "device_installation_verified": False,
        "physical_presentation_verified": False,
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("stage", "verify"))
    parser.add_argument("--official-archive", required=True, type=Path)
    parser.add_argument("--tagged-dex", required=True, type=Path)
    parser.add_argument("--scratch", required=True, type=Path)
    parser.add_argument("--variant", choices=VARIANTS)
    args = parser.parse_args()
    if (args.mode == "verify") != (args.variant is not None):
        parser.error("Specify --variant only for APK verification")
    try:
        inputs = read_inputs(args.official_archive, args.tagged_dex)
        if args.mode == "stage":
            stage(args.scratch, inputs)
            print(args.scratch / "stage.json")
        else:
            print(json.dumps(verify(args.scratch, args.variant, inputs), indent=2))
    except (EOFError, OSError, ValueError, RuntimeError, ZlibError, tarfile.TarError, zipfile.BadZipFile) as error:
        parser.exit(2, f"Runtime evidence rejected: {error}\n")


if __name__ == "__main__":
    main()
