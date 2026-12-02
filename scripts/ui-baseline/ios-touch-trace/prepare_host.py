#!/usr/bin/env python3
"""Run an opt-in NSH 0.7 iOS test with a scoped Cargo host patch."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib

CRATE = "nsh-platform-ios"
VERSION = "0.7.0"
SOURCE = f"{CRATE}-{VERSION}"
REVISION = "3f8ecd8b3c55ad6274c6babbf7ee55c4cd4ae359"
ARCHIVE_SHA = "a0753429c805d2f04fa826668702aadb484a4f4c77439f3ef6e90a62006fc6ff"
PATCH_SHA = "a7114e174ad3460dbf276400bcf66a729d40af89d5776166c2b7e262af7e0d1f"
FOREGROUND_PATCH_SHA = "752e22b0bf2d29f798106e1262d9b8ca709fc5f36011e2a51a9933cade054fbe"
LIFECYCLE_PATCH_SHA = "d95cf45cf6c3addc56dcbd0272319796669f39deb7ed390c90a0de3519c51112"
ORIGINALS = {
    "src/app.rs": "e13e35a3a044e6b5e4ed3528dbbe177c501a014cad80e132a790e64c40f1fbae",
    "src/synth.rs": "19a61fde1c3bea9ea23b350c0b1bd625101b96fb3108aad088817072589959cf",
    "src/touch.rs": "2e59034ec3d98fcb07cb62711512a88d35768c5fb9a6cacc5a1b37b752e9022d",
    "src/mount.rs": "23f2e5783503c459d994445a662800ab62cbf8a79c85a15d321fcfe798125e39",
}
TARGET = "aarch64-apple-ios-sim"


def digest(content):
    return hashlib.sha256(content).hexdigest()


def binary_digest(path):
    with path.open("rb") as binary:
        return hashlib.file_digest(binary, "sha256").hexdigest()


def check_digest(content, expected, description):
    if digest(content) != expected:
        raise ValueError(f"{description} SHA-256 mismatch")


def verified_inputs(archive_path, patch_path, lifecycle_path):
    archive = archive_path.read_bytes()
    patch = patch_path.read_bytes()
    lifecycle = lifecycle_path.read_bytes()
    check_digest(archive, ARCHIVE_SHA, "published crate archive")
    check_digest(patch, PATCH_SHA, "UIKit touch patch")
    check_digest(lifecycle, LIFECYCLE_PATCH_SHA, "UIKit lifecycle patch")
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as release:
        def read(name):
            entry = release.extractfile(f"{SOURCE}/{name}")
            if entry is None:
                raise ValueError(f"missing original {name}")
            return entry.read()

        provenance = json.loads(read(".cargo_vcs_info.json"))
        if provenance["git"]["sha1"] != REVISION or provenance["path_in_vcs"] != f"crates/{CRATE}":
            raise ValueError("published crate has unexpected source provenance")
        package = tomllib.loads(read("Cargo.toml").decode())["package"]
        if (package["name"], package["version"]) != (CRATE, VERSION):
            raise ValueError("published crate has unexpected name or version")
        for name, expected in ORIGINALS.items():
            check_digest(read(name), expected, name)
    return archive, (patch, lifecycle)


def prepare(session, project, cargo, archive, patches):
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as release:
        members = release.getmembers()
        for member in members:
            parts = PurePosixPath(member.name).parts
            if not parts or parts[0] != SOURCE or ".." in parts or not (member.isreg() or member.isdir()):
                raise ValueError(f"unexpected archive member {member.name!r}")
        if shutil.disk_usage(session).free < sum(member.size for member in members) + 262144:
            raise ValueError("insufficient temporary space to stage a private crate copy")
        release.extractall(path=session, members=members, filter="data")
    crate = session / SOURCE
    for name, expected in ORIGINALS.items():
        check_digest((crate / name).read_bytes(), expected, name)
    for patch in patches:
        for action in (("--check",), (), ("--reverse", "--check")):
            subprocess.run(["git", "apply", "--whitespace=error", *action, "-"],
                           input=patch, cwd=crate, check=True)
    config = session / "patch.toml"
    config.write_text(f"[patch.crates-io]\n{CRATE} = {{ path = {json.dumps(str(crate), ensure_ascii=False)} }}\n")
    witnessed = ("src/agent.rs", "src/foreground_pan.rs") if len(patches) == 3 else ()
    state = {
        "cargo": str(cargo), "config": str(config), "crate": str(crate),
        "workspace": str(project / ".nsh/rust/Cargo.toml"),
        "files": {name: digest((crate / name).read_bytes()) for name in (*ORIGINALS, *witnessed)},
        "archive_sha256": ARCHIVE_SHA, "patch_sha256": PATCH_SHA, "lifecycle_patch_sha256": LIFECYCLE_PATCH_SHA,
        "source_revision": REVISION,
    }
    if witnessed:
        state["foreground_patch_sha256"] = FOREGROUND_PATCH_SHA
    (session / "state.json").write_text(json.dumps(state) + "\n")
    (session / "cargo").symlink_to(Path(__file__).resolve())


def flag(args, *names):
    values = []
    for index, argument in enumerate(args):
        name, equal, value = argument.partition("=")
        if name in names:
            if not equal:
                if index + 1 == len(args) or args[index + 1].startswith("-"):
                    raise ValueError(f"missing {name} value")
                value = args[index + 1]
            values.append(value)
    if len(values) > 1:
        raise ValueError(f"ambiguous {names[0]} values")
    return values[0] if values else None


def verify_resolution(metadata, crate, host_manifest):
    packages = metadata["packages"]
    host = next((item for item in packages if Path(item["manifest_path"]).resolve() == host_manifest), None)
    if host is None:
        raise ValueError("generated iOS host is missing from Cargo metadata")
    nodes = {node["id"]: node["dependencies"] for node in metadata["resolve"]["nodes"]}
    reachable = set()
    pending = [host["id"]]
    while pending:
        node = pending.pop()
        if node not in reachable:
            reachable.add(node)
            pending.extend(nodes[node])
    platform = [item for item in packages if item["name"] == CRATE and item["id"] in reachable]
    if len(platform) != 1:
        raise ValueError("generated host must resolve exactly one iOS platform crate")
    selected = platform[0]
    if (selected["source"] is not None or selected["version"] != VERSION
            or Path(selected["manifest_path"]).resolve() != crate / "Cargo.toml"):
        raise ValueError("generated host did not resolve the staged diagnostic platform crate")
    return selected["id"]


def cargo_wrapper(args):
    session = Path(sys.argv[0]).absolute().parent
    state = json.loads((session / "state.json").read_text())
    cargo = state["cargo"]
    workspace = Path(state["workspace"]).resolve()
    if args[:1] != ["build"]:
        os.execv(cargo, [cargo, *args])
    manifest = flag(args, "--manifest-path")
    target = flag(args, "--target")
    if manifest is None or Path(manifest).resolve() != workspace or target != TARGET:
        os.execv(cargo, [cargo, *args])
    requested = flag(args, "-p", "--package")
    host_manifest = workspace.parent / "ios-host/Cargo.toml"
    with host_manifest.open("rb") as file:
        host_name = tomllib.load(file)["package"]["name"]
    if requested != host_name:
        os.execv(cargo, [cargo, *args])
    receipt_path = session / "host-build.json"
    receipt_path.unlink(missing_ok=True)
    if flag(args, "--config") is not None:
        raise ValueError("the diagnostic host build already has an explicit --config")
    crate = Path(state["crate"]).resolve()
    for name, expected in state["files"].items():
        check_digest((crate / name).read_bytes(), expected, f"staged {name}")
    configured = [cargo, "--config", state["config"]]
    result = subprocess.check_output([
        *configured, "metadata", "--format-version", "1", "--manifest-path", str(workspace),
        "--filter-platform", target,
    ])
    package_id = verify_resolution(json.loads(result), crate, host_manifest.resolve())
    subprocess.run([*configured, *args, "--locked"], check=True)
    receipt = {"host": host_name, "target": target, "platform_package_id": package_id,
               "source_revision": REVISION, "archive_sha256": ARCHIVE_SHA, "patch_sha256": PATCH_SHA,
               "lifecycle_patch_sha256": LIFECYCLE_PATCH_SHA}
    if "foreground_patch_sha256" in state:
        receipt["foreground_patch_sha256"] = state["foreground_patch_sha256"]
        profile = flag(args, "--profile") or ("release" if "--release" in args else "debug")
        binary = Path(os.environ["CARGO_TARGET_DIR"]) / target / profile / host_name
        if not binary.is_absolute() or not binary.is_file():
            raise ValueError("Could not locate the exact scoped iOS host binary")
        receipt.update(host_binary=str(binary), host_binary_sha256=binary_digest(binary))
    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n")
    print(f"NSH iOS diagnostic host verified: {host_name} [{package_id}]", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--patch", type=Path, default=Path(__file__).with_name("nsh-0.7.0-window-touch.patch"))
    parser.add_argument("--lifecycle-patch", type=Path, default=Path(__file__).with_name("nsh-0.7.0-scene-lifecycle.patch"))
    parser.add_argument("--foreground-pan", action="store_true", help="Stage the optional simulator pan witness")
    parser.add_argument("--check", action="store_true", help="Check published inputs without extracting or running")
    parser.add_argument("--project", type=Path)
    parser.add_argument("--cargo", default="cargo")
    parser.add_argument("--temp-root", type=Path, default=Path("/tmp"))
    parser.add_argument("command", nargs=argparse.REMAINDER)
    opts = parser.parse_args()
    archive, patches = verified_inputs(opts.archive, opts.patch, opts.lifecycle_patch)
    if opts.foreground_pan:
        foreground = Path(__file__).with_name("nsh-0.7.0-foreground-pan.patch").read_bytes()
        check_digest(foreground, FOREGROUND_PATCH_SHA, "UIKit foreground pan patch")
        patches += (foreground,)
    if opts.check:
        if opts.command:
            parser.error("--check accepts no command")
        suffix = ", plus the foreground pan witness patch" if opts.foreground_pan else ""
        print(f"Verified {SOURCE} {REVISION}, four source files and both diagnostic patches{suffix}")
        return
    command = opts.command[1:] if opts.command[:1] == ["--"] else opts.command
    if not opts.project or not command:
        parser.error("--project and a command after -- are required")
    project = opts.project.resolve(strict=True)
    if not (project / "nsh.json").is_file():
        parser.error("--project must name the app's NSH workspace")
    real_cargo = shutil.which(opts.cargo)
    if real_cargo is None:
        parser.error("real Cargo executable is unavailable")
    real_cargo = Path(real_cargo).absolute()
    if real_cargo.samefile(__file__):
        parser.error("--cargo must name the real Cargo executable")
    with tempfile.TemporaryDirectory(prefix="nsh-ios-touch-host-", dir=opts.temp_root) as directory:
        session = Path(directory).resolve()
        prepare(session, project, real_cargo, archive, patches)
        env = dict(os.environ, CARGO=str(session / "cargo"), SIMCTL_CHILD_NSH_IOS_TOUCH_TRACE_DIR="temp")
        if opts.foreground_pan:
            env["SIMCTL_CHILD_NSH_IOS_FOREGROUND_PAN"] = "1"
        subprocess.run(command, cwd=project, env=env, check=True)
        receipt = session / "host-build.json"
        if not receipt.is_file():
            raise ValueError("requested command never built the verified diagnostic host")
        print(receipt.read_text(), end="")


if __name__ == "__main__":
    try:
        if Path(sys.argv[0]).name == "cargo":
            cargo_wrapper(sys.argv[1:])
        else:
            main()
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        print(f"NSH iOS diagnostic host: {error}", file=sys.stderr)
        sys.exit(1)
