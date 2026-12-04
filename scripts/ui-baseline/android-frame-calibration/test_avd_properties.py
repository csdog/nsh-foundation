"""Offline tests of the preboot Android descriptor gate, without SDK or emulator execution."""
from contextlib import redirect_stderr
from hashlib import sha256
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import json
import os

from android_motion_provision import (
    AVD, IMAGE, LOG_HINT_BYTES, STOCK_FLAGS, controller_log_hints, properties, stock_launch_arguments, verify_config,
)

# android-15/source.properties from the official Google build-tools 35.0.1
# Linux ZIP, archive SHA-1 e009a9b188cfeb1d2b4c318ab5cb4f1ddc368861.
OFFICIAL_BUILD_TOOLS = b"Pkg.UserSrc=false\nPkg.UserSrc=false\nPkg.Revision=35.0.1\n#Pkg.Revision=35.0.0 rc4\n"
OFFICIAL_NDK = (b"Pkg.Desc = Android NDK\nPkg.Revision = 27.3.13750724\n"
                b"Pkg.BaseRevision = 27.3.13750724\nPkg.ReleaseName = r27d\n")


class StockLaunchTests(TestCase):
    def test_only_the_unmodified_auto_port_arguments_pass(self):
        expected = [
            b"-avd", b"nsh-baseline", b"-no-window", b"-no-audio", b"-no-snapshot",
            b"-no-boot-anim", b"-gpu", b"swiftshader_indirect",
        ]
        self.assertEqual(list(map(os.fsencode, STOCK_FLAGS)), expected)
        program = b"/verified-sdk/emulator/qemu/linux-x86_64/qemu-system-x86_64-headless"

        def cmdline(arguments):
            return b"\0".join((program, *arguments, b""))

        self.assertTrue(stock_launch_arguments(cmdline(expected)))
        for extra in (
            (b"-port", b"5554"), (b"-ports", b"5554,5555"), (b"-grpc", b"8554"),
            (b"-grpc-use-token",), (b"-qemu", b"-android-ports", b"5554,5555"),
            (b"-no-snapshot",),
        ):
            with self.subTest(extra=extra):
                self.assertFalse(stock_launch_arguments(cmdline([*expected, *extra])))
        self.assertFalse(stock_launch_arguments(cmdline(expected[:-1])))
        self.assertFalse(stock_launch_arguments(cmdline(expected).rstrip(b"\0")))
        self.assertFalse(stock_launch_arguments(b""))


    def test_startup_hints_expose_only_fixed_booleans(self):
        with TemporaryDirectory() as scratch:
            path = Path(scratch) / "emulator.log"
            path.write_bytes(b"Started GRPC server at example-private-address\n"
                             b"Advertising in: /example/private/credential-path\n")
            path.chmod(0o600)
            self.assertEqual(controller_log_hints(path), {
                "event": "android-controller-startup", "readable": True,
                "grpc_start_logged": True, "advertisement_logged": True,
            })
            path.write_bytes(b" " * LOG_HINT_BYTES + b"Advertising in: /out-of-bound")
            self.assertFalse(controller_log_hints(path)["advertisement_logged"])
            path.chmod(0o644)
            self.assertFalse(controller_log_hints(path)["readable"])
            path.unlink()
            path.symlink_to(path.with_name("unowned-log"))
            self.assertFalse(controller_log_hints(path)["readable"])


class ConfigTests(TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.scratch = Path(scratch.name)
        self.source = self.scratch / "source.properties"
        self.stderr = StringIO()
        redirect = redirect_stderr(self.stderr)
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)

    def events(self):
        return [json.loads(line) for line in self.stderr.getvalue().splitlines()]

    def parse(self, source):
        self.source.write_bytes(source)
        return properties(self.source, "emulator/source.properties")

    def test_normalized_duplicates_identical_including_crlf_and_equals_in_value(self):
        source = (b" # Comment\r\n! Java-style comment\r\nPkg.Revision =\t37.3.10\r\n"
                  b" \tPkg.Revision=37.3.10\nPkg.Desc=literal=equals\n")
        self.assertEqual(self.parse(source), {"Pkg.Revision": "37.3.10", "Pkg.Desc": "literal=equals"})
        receipt, duplicate = self.events()
        self.assertEqual(receipt, {"event": "android-preboot-config", "descriptor": "emulator/source.properties",
                                   "sha256": sha256(source).hexdigest(), "bytes": len(source)})
        self.assertEqual(duplicate, {"event": "android-preboot-config", "descriptor": "emulator/source.properties",
                                     "repeated_key": "Pkg.Revision", "first_line": 3, "repeated_line": 4,
                                     "same_value": True})

    def test_official_sdk_build_tools_35_0_1_descriptor_has_an_identical_repeat(self):
        self.source.write_bytes(OFFICIAL_BUILD_TOOLS)
        path = "build-tools/35.0.1/source.properties"
        self.assertEqual(properties(self.source, path), {"Pkg.UserSrc": "false", "Pkg.Revision": "35.0.1"})
        receipt, duplicate = self.events()
        self.assertEqual(receipt["sha256"], "1ce878b52b027d9b7aba4dfb85d4be3c601e27849fc2b99b1db54b4c25d682a5")
        self.assertEqual(duplicate, {"event": "android-preboot-config", "descriptor": path,
                                     "repeated_key": "Pkg.UserSrc", "first_line": 1, "repeated_line": 2,
                                     "same_value": True})
        conflicting = OFFICIAL_BUILD_TOOLS.replace(b"Pkg.UserSrc=false\nPkg.UserSrc=false",
                                                   b"Pkg.UserSrc=false\nPkg.UserSrc = true")
        self.source.write_bytes(conflicting)
        with self.assertRaisesRegex(ValueError, "Ambiguous duplicate"):
            properties(self.source, path)
        self.assertIs(self.events()[-1]["same_value"], False)

    def test_official_ndk_descriptor_uses_whitespace_at_the_delimiter(self):
        self.source.write_bytes(OFFICIAL_NDK)
        path = "ndk/27.3.13750724/source.properties"
        self.assertEqual(properties(self.source, path)["Pkg.Revision"], "27.3.13750724")
        self.assertEqual(self.events()[0]["sha256"], "fb5eec1ca5dac09442109cf79e9ce49faecd8b312dbc997e88903a394e14994a")
        self.assertEqual(len(self.events()), 1)

    def test_required_conflict_and_unknown_conflict_fail_without_printing_values(self):
        for key, output in ((b"Pkg.Revision", "Pkg.Revision"), (b"unexpected.private.key", "<unlisted>")):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "Ambiguous duplicate"):
                self.parse(key + b"=private-value\n " + key + b" \t= other-private-value\n")
            self.assertEqual(self.events()[-1]["repeated_key"], output)
            self.assertFalse(self.events()[-1]["same_value"])
        self.assertNotIn("private", self.stderr.getvalue())

    def test_value_whitespace_or_alternate_assignment_does_not_hide_conflict(self):
        with self.assertRaisesRegex(ValueError, "Ambiguous duplicate"):
            self.parse(b"Pkg.Revision=37.3.10 \nPkg.Revision=37.3.10\n")
        for line in (b"Pkg.Revision:37.3.9", b"Pkg.Revision 37.3.9", b"Pkg\\.Revision=37.3.9", b"x=\\"):
            with self.subTest(line=line), self.assertRaisesRegex(ValueError, "Unsupported"):
                self.parse(b"Pkg.Revision=37.3.10\n" + line + b"\n")
            self.assertEqual(self.events()[-1]["line"], 2)

    def test_descriptor_symlink_is_rejected_before_it_can_supply_a_receipt(self):
        self.source.symlink_to(self.scratch / "other")
        with self.assertRaisesRegex(ValueError, "owner or symlink"):
            properties(self.source, "emulator/source.properties")
        self.assertEqual(self.events(), [])

    def test_host_sdk_and_avd_required_values_still_gate_launch(self):
        avd_home = self.scratch / "avd"
        avd_dir = avd_home / f"{AVD}.avd"
        avd_home.mkdir(mode=0o700)
        avd_dir.mkdir()
        sdk = self.scratch / "sdk"
        (sdk / IMAGE).mkdir(parents=True)
        for package, revision in (("emulator", "37.3.10"), ("build-tools/35.0.1", "35.0.1"), ("ndk/27.3.13750724", "27.3.13750724")):
            (sdk / package).mkdir(parents=True)
            (sdk / package / "source.properties").write_text(f"Pkg.Desc = Android Tool\nPkg.Revision = {revision}\n")
        (sdk / "build-tools/35.0.1/source.properties").write_bytes(OFFICIAL_BUILD_TOOLS)
        (sdk / "ndk/27.3.13750724/source.properties").write_bytes(OFFICIAL_NDK)
        ini = avd_home / f"{AVD}.ini"
        config = avd_dir / "config.ini"
        provenance = os.environ.get("NSH_AVD_LOCAL_PROVENANCE")
        if provenance:
            root = Path(provenance)
            original = root / "avd" / f"{AVD}.ini"
            entry = properties(original, f"{AVD}.ini")
            origin = root / "avd" / f"{AVD}.avd"
            self.assertEqual(entry["path"], str(origin))
            ini.write_bytes(original.read_bytes().replace(str(origin).encode(), str(avd_dir).encode()))
            config.write_bytes((origin / "config.ini").read_bytes())
            (sdk / "emulator/source.properties").write_bytes((root / "sdk/emulator/source.properties").read_bytes())
        else:
            ini.write_text(f"path={avd_dir}\n")
            config.write_text(f"image.sysdir.1={IMAGE}\nabi.type=x86_64\nhw.device.name=pixel_6\n")
        with (patch("android_motion_provision.Path.exists", autospec=True, side_effect=Path.exists) as exists,
              patch("android_motion_provision.os.access", return_value=True)):
            real_exists = exists.side_effect
            exists.side_effect = lambda path: path == Path("/dev/kvm") or real_exists(path)
            verify_config(sdk, avd_home)
            image = config.read_bytes()
            config.write_bytes(image + b"\nabi.type=wrong\n")
            with self.assertRaisesRegex(ValueError, "Ambiguous duplicate"):
                verify_config(sdk, avd_home)
            config.write_bytes(image)
            (sdk / "ndk/27.3.13750724/source.properties").write_text("Pkg.Revision = 1\n")
            with self.assertRaisesRegex(ValueError, "Unexpected revision"):
                verify_config(sdk, avd_home)
            (avd_dir / "hardware.lock").touch()
            with self.assertRaisesRegex(ValueError, "fresh and owned"):
                verify_config(sdk, avd_home)
