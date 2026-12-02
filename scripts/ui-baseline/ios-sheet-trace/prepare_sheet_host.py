#!/usr/bin/env python3
"""Prepare the pinned iOS Sheet diagnostic host with P3 host-only Cargo scoping."""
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
from uuid import uuid4

CRATE = "nsh-platform-ios"
VERSION = "0.7.0"
SOURCE = f"{CRATE}-{VERSION}"
REVISION = "3f8ecd8b3c55ad6274c6babbf7ee55c4cd4ae359"
ARCHIVE_SHA = "a0753429c805d2f04fa826668702aadb484a4f4c77439f3ef6e90a62006fc6ff"
PATCH_SHA = "6b77c9d22524d8e8d551083770c657ef4bcaeb6e6f5be81b14659d3dec632268"
ORIGINALS = {
    "src/agent.rs": "892c8d87aa307225136630906b6feb46e1fada5e2e71b36a4f7c94876aef786d",
    "src/lib.rs": "de980b7cf103673a8ded24065b637139e1e987e63ad50d4dd70d948b55ccbdc7",
    "src/mount.rs": "23f2e5783503c459d994445a662800ab62cbf8a79c85a15d321fcfe798125e39",
    "src/target.rs": "b2f1c223ef95fc2802ac4b286cee8f0ef67879e91ce57aab7b8f8090fefd151c",
}
TARGET = "aarch64-apple-ios-sim"


def digest(content):
    return hashlib.sha256(content).hexdigest()


def check_digest(content, expected, description):
    if digest(content) != expected:
        raise ValueError(f"{description} SHA-256 mismatch")


def verified_inputs(archive_path, patch_path):
    archive = archive_path.read_bytes()
    patch = patch_path.read_bytes()
    check_digest(archive, ARCHIVE_SHA, "published crate archive")
    check_digest(patch, PATCH_SHA, "Sheet trace patch")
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
    return archive, (patch,)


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
    state = {
        "cargo": str(cargo), "config": str(config), "crate": str(crate),
        "workspace": str(project / ".nsh/rust/Cargo.toml"),
        "files": {name: digest((crate / name).read_bytes()) for name in (*ORIGINALS, "src/sheet_motion_trace.rs")},
        "archive_sha256": ARCHIVE_SHA, "patch_sha256": PATCH_SHA,
        "source_revision": REVISION,
    }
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
    print("Resolving the scoped iOS simulator host dependency graph", file=sys.stderr, flush=True)
    result = subprocess.check_output([
        *configured, "metadata", "--format-version", "1", "--manifest-path", str(workspace),
        "--filter-platform", target,
    ])
    metadata = json.loads(result)
    package_id = verify_resolution(metadata, crate, host_manifest.resolve())
    print(f"Building the verified iOS diagnostic host {host_name} ({target})", file=sys.stderr, flush=True)
    subprocess.run([*configured, *args, "--locked"], check=True)
    profile = flag(args, "--profile") or ("release" if "--release" in args else "debug")
    directory = "debug" if profile == "dev" else profile
    image = Path(metadata["target_directory"]) / target / directory / host_name
    with image.open("rb") as binary:
        binary_hash = hashlib.file_digest(binary, "sha256").hexdigest()
    receipt = {"host": host_name, "host_sha256": binary_hash, "target": target,
               "platform_package_id": package_id, "source_revision": REVISION,
               "archive_sha256": ARCHIVE_SHA, "patch_sha256": PATCH_SHA}
    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n")
    print(f"NSH iOS diagnostic host verified: {host_name} [{package_id}]", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--patch", type=Path, default=Path(__file__).with_name("nsh-0.7.0-sheet-motion-trace.patch"))
    parser.add_argument("--check", action="store_true", help="Check published inputs without extracting or running")
    parser.add_argument("--project", type=Path)
    parser.add_argument("--foundation-revision", default="cd93e8db94239b12fbe149dd4b7abeb26997562b",
                        help="Exact frozen descendant to use for an explicit diagnostic harness")
    parser.add_argument("--cargo", default="cargo")
    parser.add_argument("--receipt", type=Path, help="Create an attempt manifest even if the diagnostic test fails")
    parser.add_argument("--temp-root", type=Path, default=Path("/tmp"))
    parser.add_argument("command", nargs=argparse.REMAINDER)
    opts = parser.parse_args()
    archive, patches = verified_inputs(opts.archive, opts.patch)
    if opts.check:
        if opts.command:
            parser.error("--check accepts no command")
        print(f"Verified {SOURCE} {REVISION}, four original source files and the diagnostic patch")
        return
    command = opts.command[1:] if opts.command[:1] == ["--"] else opts.command
    if not opts.project or not opts.receipt or not command:
        parser.error("--project, --receipt and a command after -- are required")
    receipt_output = opts.receipt.absolute()
    project = opts.project.resolve(strict=True)
    if not (project / "nsh.json").is_file():
        parser.error("--project must name the app's NSH workspace")
    foundation = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=project, text=True).strip()
    base = "cd93e8db94239b12fbe149dd4b7abeb26997562b"
    if foundation != opts.foundation_revision or subprocess.run(
        ["git", "merge-base", "--is-ancestor", base, foundation], cwd=project,
    ).returncode:
        parser.error("--project must be a disposable checkout at the exact frozen Foundation revision")
    if subprocess.run(["git", "diff", "--quiet", "HEAD", "--"], cwd=project).returncode:
        parser.error("--project contains tracked changes to the pinned Foundation source")
    if receipt_output.exists() or not receipt_output.parent.is_dir():
        parser.error("--receipt needs an unused path in an existing directory")
    real_cargo = shutil.which(opts.cargo)
    if real_cargo is None:
        parser.error("real Cargo executable is unavailable")
    real_cargo = Path(real_cargo).absolute()
    if real_cargo.samefile(__file__):
        parser.error("--cargo must name the real Cargo executable")
    with tempfile.TemporaryDirectory(prefix="nsh-ios-sheet-host-", dir=opts.temp_root) as directory:
        session = Path(directory).resolve()
        prepare(session, project, real_cargo, archive, patches)
        print("Pinned native host patch staged; starting the single dual-codec test", file=sys.stderr, flush=True)
        nonce = uuid4().hex
        env = dict(os.environ, CARGO=str(session / "cargo"),
                   SIMCTL_CHILD_NSH_IOS_SHEET_TRACE=nonce)
        completed = subprocess.run(command, cwd=project, env=env)
        receipt = session / "host-build.json"
        build_verified = receipt.is_file()
        build = json.loads(receipt.read_text()) if build_verified else {
            "target": TARGET, "source_revision": REVISION,
            "archive_sha256": ARCHIVE_SHA, "patch_sha256": PATCH_SHA,
            "reason": "The scoped host build produced no verified executable receipt",
        }
        build["build_verified"] = build_verified
        build["foundation_revision"] = foundation
        build["trace_nonce"] = nonce
        build["diagnostic_exit_code"] = completed.returncode
        with receipt_output.open("x", encoding="utf-8") as file:
            json.dump(build, file, indent=2)
            file.write("\n")
        if not build_verified:
            raise ValueError("requested command never built the verified diagnostic host")
        completed.check_returncode()


if __name__ == "__main__":
    try:
        if Path(sys.argv[0]).name == "cargo":
            cargo_wrapper(sys.argv[1:])
        else:
            main()
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        print(f"NSH iOS diagnostic host: {error}", file=sys.stderr)
        sys.exit(1)
