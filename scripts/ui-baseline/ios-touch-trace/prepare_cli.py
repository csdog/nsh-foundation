"""Build and verify the private Native Shell 0.7 foreground diagnostic CLI."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile

from prepare_host import binary_digest
from startup_xcrun import run_owned

ARCHIVE_SHA = "62de13e8363e9ad1a1427e415befea69b29e52d049b9d92a953f5c6bca8d4f8c"
PATCH_SHA = "56fbbcd244429c0e15a384ea4e5a247f462dcd4f76ce35723c56057705caee82"
REVISION = "3f8ecd8b3c55ad6274c6babbf7ee55c4cd4ae359"
PATCH = Path(__file__).with_name("nsh-cli-0.7.0-owned-simulator.patch")
PREFIX = "nsh-cli-0.7.0"
BUILD_LIMIT = 20 * 60


def expect(condition, reason):
    if not condition:
        raise ValueError(reason)


def verify_release(archive):
    expect(binary_digest(archive) == ARCHIVE_SHA and binary_digest(PATCH) == PATCH_SHA,
           "Unexpected Native Shell CLI archive or patch SHA-256")
    with tarfile.open(archive, "r:gz") as package:
        with package.extractfile(f"{PREFIX}/.cargo_vcs_info.json") as file:
            source = json.load(file)
    expect(source["git"]["sha1"] == REVISION and source["path_in_vcs"] == "crates/nsh-cli",
           "Unexpected Native Shell CLI crate provenance")


def stock_distribution():
    name = shutil.which("nsh")
    expect(name is not None, "The pinned Native Shell distribution is missing")
    binary = Path(name).resolve(strict=True)
    version = subprocess.check_output([binary, "--version"], timeout=10, text=True)
    expect(re.search(r"\b0\.7\.0 \(3f8ecd8\)", version), "Expected the stock Native Shell 0.7.0 CLI")
    runtime = (binary.parent.parent / "runtime").resolve(strict=True)
    expect(runtime.is_dir() and "NSH_RUNTIME" not in os.environ,
           "Expected the unchanged stock Native Shell distribution runtime")
    return binary, runtime


def build(archive, directory, output):
    verify_release(archive)
    stock, runtime = stock_distribution()
    with tarfile.open(archive, "r:gz") as package:
        package.extractall(directory, filter="data")
    source = directory / PREFIX
    with PATCH.open("rb") as patch:
        subprocess.run(["git", "apply", "--check", "-"], stdin=patch, cwd=source, check=True, timeout=10)
        patch.seek(0)
        subprocess.run(["git", "apply", "-"], stdin=patch, cwd=source, check=True, timeout=10)
    cargo = shutil.which("cargo")
    expect(cargo is not None, "Cargo with Rust 1.97 or newer is required")
    target = directory / "target"
    command = [cargo, "build", "--release", "--locked", "--bin", "nsh", "--target-dir", str(target)]
    env = dict(os.environ, NSH_BUILD_FOREGROUND_DIRECT="1")
    with (output / "direct-cli-build.log").open("wb") as log:
        status, timed_out = run_owned(command, BUILD_LIMIT, cwd=source, env=env,
                                      stdout=log, stderr=subprocess.STDOUT)
    build_receipt = output / "direct-cli-build.json"
    result = {"command": command, "timeout_seconds": BUILD_LIMIT, "exit": status, "timed_out": timed_out,
              "source_revision": REVISION, "archive_sha256": ARCHIVE_SHA, "patch_sha256": PATCH_SHA}
    build_receipt.write_text(json.dumps(result) + "\n")
    expect(not timed_out and status == 0, f"Private Native Shell CLI build failed ({status})")
    binary = (target / "release" / "nsh").resolve(strict=True)
    expect(binary.is_file() and not binary.samefile(stock), "The private CLI is not distinct from stock")
    result.update(cli=str(binary), cli_sha256=binary_digest(binary), stock_cli=str(stock),
                  stock_cli_sha256=binary_digest(stock), stock_runtime=str(runtime))
    build_receipt.write_text(json.dumps(result) + "\n")


def verified_environment(receipt):
    result = json.loads(receipt.read_bytes())
    stock, runtime = stock_distribution()
    binary = Path(result["cli"]).resolve(strict=True)
    expect(result["source_revision"] == REVISION and result["archive_sha256"] == ARCHIVE_SHA
           and result["patch_sha256"] == PATCH_SHA and result["timed_out"] is False and result["exit"] == 0
           and binary.name == "nsh" and not binary.samefile(stock)
           and result["cli"] == str(binary) and result["cli_sha256"] == binary_digest(binary)
           and result["stock_cli"] == str(stock) and result["stock_cli_sha256"] == binary_digest(stock)
           and result["stock_runtime"] == str(runtime), "Private CLI and stock runtime receipt mismatch")
    return binary.parent, runtime


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        build(args.archive, args.directory, args.output)
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Private Native Shell CLI: {error}\n")


if __name__ == "__main__":
    main()
