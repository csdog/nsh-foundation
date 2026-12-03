"""Receipt guards for the isolated CLI binary and unchanged stock runtime."""
import json
import os
from pathlib import Path
from subprocess import TimeoutExpired
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from prepare_cli import (
    ARCHIVE_SHA, BUILD_LIMIT, BUILD_OPT_LEVEL, BUILD_PROFILE, OPT_LEVEL_ENV, PATCH_SHA,
    REVISION, binary_digest, build, build_command, verified_environment,
)


class PrivateCLI(unittest.TestCase):
    cargo = "/toolchain/bin/cargo"
    rustc = "/toolchain/bin/rustc"
    version = "nsh 0.7.0 (3f8ecd8)"

    def compiler_output(self, tool):
        return f"{tool} 1.97.0\nhost: aarch64-apple-darwin"

    def test_checks_both_binaries_and_original_runtime(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            stock = root / "distribution" / "bin" / "nsh"
            target = root / "candidate"
            cli = target / "release" / "nsh"
            runtime = stock.parent.parent / "runtime"
            for path in (stock.parent, cli.parent, runtime):
                path.mkdir(parents=True, exist_ok=True)
            stock.write_bytes(b"stock CLI")
            cli.write_bytes(b"separate CLI")
            receipt = root / "direct-cli-build.json"
            toolchain = {name: {"path": path, "version": self.compiler_output(name)}
                         for name, path in (("cargo", self.cargo), ("rustc", self.rustc))}
            proof = dict(source_revision=REVISION, archive_sha256=ARCHIVE_SHA, patch_sha256=PATCH_SHA,
                         exit=0, timed_out=False, cleanup_timed_out=False, timeout_seconds=BUILD_LIMIT,
                         profile=BUILD_PROFILE, profile_environment={OPT_LEVEL_ENV: BUILD_OPT_LEVEL},
                         command=build_command(self.cargo, target), toolchain=toolchain,
                         cli=str(cli), cli_sha256=binary_digest(cli), cli_version=self.version,
                         stock_cli=str(stock), stock_cli_sha256=binary_digest(stock), stock_runtime=str(runtime))
            receipt.write_text(json.dumps(proof))
            with patch("prepare_cli.stock_distribution", return_value=(stock, runtime)):
                self.assertEqual(verified_environment(receipt), (cli.parent, runtime))
                for change in (dict(cli=str(stock), cli_sha256=binary_digest(stock)),
                               dict(stock_runtime=str(root / "foreign")), dict(patch_sha256="incorrect"),
                               dict(timed_out=True), dict(cleanup_timed_out=True), dict(profile="dev"),
                               dict(profile_environment={OPT_LEVEL_ENV: "3"}), dict(command=["cargo", "build"]),
                               dict(cli_version="nsh 0.8.0"), dict(toolchain={"cargo": {"path": self.cargo,
                                                                                       "version": "unknown"}})):
                    receipt.write_text(json.dumps(dict(proof, **change)))
                    with self.subTest(change=change), self.assertRaises(ValueError):
                        verified_environment(receipt)
                receipt.write_text(json.dumps(proof))
                cli.write_bytes(b"replaced CLI")
                with self.assertRaises(ValueError):
                    verified_environment(receipt)

    def test_release_build_adjustment_is_private_and_receipted(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve(strict=True)
            build_path = root / "private-build-alias"
            build_path.symlink_to(root, target_is_directory=True)
            stock = root / "stock" / "nsh"
            stock.parent.mkdir()
            stock.write_bytes(b"stock binary")
            output = root / "output"
            output.mkdir()
            target = root / "target"
            cli = target / "release" / "nsh"
            archive = root / "archive.crate"
            runtime = root / "stock-runtime"

            def version(command, **kwargs):
                if command == [cli, "--version"]:
                    self.assertNotIn("env", kwargs)
                    return self.version
                self.assertEqual(command[1:], ["-vV"])
                self.assertEqual(kwargs["env"]["RUSTC"], self.rustc)
                self.assertEqual(kwargs["env"][OPT_LEVEL_ENV], "ambient-value")
                return self.compiler_output(Path(command[0]).name)

            def compile(command, limit, **kwargs):
                self.assertEqual(command, [self.cargo, "build", "--release", "--locked", "--bin", "nsh",
                                           "--target-dir", str(target)])
                self.assertEqual(limit, 33 * 60)
                self.assertEqual(kwargs["cwd"], root / "nsh-cli-0.7.0")
                self.assertEqual(kwargs["env"][OPT_LEVEL_ENV], "1")
                self.assertEqual(kwargs["env"]["NSH_BUILD_FOREGROUND_DIRECT"], "1")
                self.assertEqual(kwargs["env"]["RUSTC"], self.rustc)
                self.assertEqual(kwargs["env"]["CARGO_PROFILE_DEV_DEBUG"], "0")
                self.assertEqual(os.environ[OPT_LEVEL_ENV], "ambient-value")
                cli.parent.mkdir(parents=True)
                cli.write_bytes(b"private binary")
                kwargs["stdout"].write(b"genuine command stream")
                return 0, False

            with (patch.dict(os.environ, {OPT_LEVEL_ENV: "ambient-value", "CARGO_PROFILE_DEV_DEBUG": "0"}),
                  patch("prepare_cli.verify_release") as verify,
                  patch("prepare_cli.stock_distribution", return_value=(stock, runtime)),
                  patch("prepare_cli.tarfile.open"), patch("prepare_cli.subprocess.run") as patch_commands,
                  patch("prepare_cli.shutil.which", side_effect={"cargo": self.cargo, "rustc": self.rustc}.get),
                  patch("prepare_cli.subprocess.check_output", side_effect=version),
                  patch("prepare_cli.run_owned", side_effect=compile) as run):
                build(archive, build_path, output)
                receipt_path = output / "direct-cli-build.json"
                self.assertEqual(verified_environment(receipt_path), (cli.parent, runtime))

            verify.assert_called_once_with(archive)
            self.assertEqual(patch_commands.call_count, 2)
            run.assert_called_once()
            receipt = json.loads(receipt_path.read_text())
            self.assertEqual(receipt["profile"], "release")
            self.assertEqual(receipt["profile_environment"], {OPT_LEVEL_ENV: "1"})
            self.assertEqual(receipt["toolchain"]["rustc"], {"path": self.rustc, "version": self.compiler_output("rustc")})
            self.assertEqual(receipt["cli_version"], self.version)
            self.assertEqual((output / "direct-cli-build.log").read_bytes(), b"genuine command stream")

    def test_cleanup_timeout_keeps_failed_receipt_and_never_admits_a_binary(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "output"
            output.mkdir()
            version = Mock(side_effect=[self.compiler_output("cargo"), self.compiler_output("rustc")])
            with (patch("prepare_cli.verify_release"),
                  patch("prepare_cli.stock_distribution", return_value=(root / "stock", root / "runtime")),
                  patch("prepare_cli.tarfile.open"), patch("prepare_cli.subprocess.run"),
                  patch("prepare_cli.shutil.which", side_effect={"cargo": self.cargo, "rustc": self.rustc}.get),
                  patch("prepare_cli.subprocess.check_output", version),
                  patch("prepare_cli.run_owned", side_effect=TimeoutExpired([self.cargo], 5))):
                with self.assertRaisesRegex(ValueError, "CLI build failed"):
                    build(root / "archive.crate", root, output)
            receipt = json.loads((output / "direct-cli-build.json").read_text())
            self.assertIsNone(receipt["exit"])
            self.assertTrue(receipt["timed_out"])
            self.assertTrue(receipt["cleanup_timed_out"])
            self.assertNotIn("cli", receipt)
            self.assertEqual(version.call_count, 2)
