"""Exercise sanitized discovery and global callback admission without guest commands."""
from contextlib import redirect_stderr
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

import pair_driver
import pair_entry


SECRET = "never-output-this-private-runner-value"
PID = 37


class DiscoveryTests(TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.base = Path(scratch.name)
        self.logs = StringIO()
        logging = redirect_stderr(self.logs)
        logging.__enter__()
        self.addCleanup(logging.__exit__, None, None, None)

    def candidate(self, where, text="pid=37\n"):
        path = where / f"avd/running/pid_{PID}.ini"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(0o600)
        return path

    def discover(self, **env):
        with (patch.dict(os.environ, env, clear=True), patch.object(pair_entry, "HOME_CONTEXT", self.base / "home"),
              patch.object(pair_entry, "UID_RUNTIME_BASE", self.base / "run/user")):
            with pair_driver.callback_stage("discovery-selection"):
                selected = pair_entry.discovery(PID)
            with pair_driver.callback_stage("discovery-protection"):
                pair_entry.preflight.manifest(selected, PID)
            return selected

    def events(self):
        return [json.loads(line) for line in self.logs.getvalue().splitlines()]

    def test_sdk_home_and_canonical_alias_dedup_work_without_manifest_bytes(self):
        sdk_home = self.base / "sdk"
        manifest = self.candidate(sdk_home / ".android", f"pid={PID}\ngrpc.token={SECRET}\n")
        alias = self.base / "logical-avd-home"
        alias.symlink_to(sdk_home / ".android")
        self.assertEqual(self.discover(ANDROID_SDK_HOME=str(sdk_home), ANDROID_AVD_HOME=str(alias)), manifest)
        inventory = self.events()[1]
        self.assertEqual(inventory, {"event": "android-calibration-discovery", "uid_runtime_available": False,
                                     "scope_matches": {"uid-runtime": 0, "account-home": 0, "avd-home": 1,
                                                       "sdk-home": 0, "sdk-home-legacy": 1}, "candidate_count": 1})
        self.assertNotIn(SECRET, self.logs.getvalue())
        self.assertNotIn(str(self.base), self.logs.getvalue())

    def test_xdg_counts_conflicting_distinct_candidate_and_refuses(self):
        xdg = self.base / "xdg"
        self.candidate(xdg)
        self.candidate(self.base / "home/.android")
        with self.assertRaises(ValueError):
            self.discover(XDG_RUNTIME_DIR=str(xdg))
        self.assertEqual(self.events()[1]["scope_matches"], {"uid-runtime": 0, "account-home": 1, "xdg-runtime": 1})
        self.assertEqual(self.events()[1]["candidate_count"], 2)
        self.assertEqual(self.events()[-1], {"event": "android-calibration-callback", "phase": "discovery-selection",
                                             "status": "failed", "classification": "value"})

    def test_live_shaped_empty_xdg_does_not_suppress_the_stock_uid_manifest(self):
        xdg = self.base / "xdg"
        xdg.mkdir()
        uid = self.base / "run/user" / str(os.getuid())
        manifest = self.candidate(uid, f"pid={PID}\ngrpc.token={SECRET}\n")
        self.assertEqual(self.discover(XDG_RUNTIME_DIR=str(xdg), ANDROID_AVD_HOME=str(self.base / "avd")), manifest)
        self.assertEqual(self.events()[1], {"event": "android-calibration-discovery", "uid_runtime_available": True,
                                           "scope_matches": {"uid-runtime": 1, "account-home": 0,
                                                             "xdg-runtime": 0, "avd-home": 0}, "candidate_count": 1})
        self.candidate(xdg, f"pid={PID + 1}\ngrpc.token={SECRET}\n")
        with self.assertRaisesRegex(ValueError, "Expected one"):
            self.discover(XDG_RUNTIME_DIR=str(xdg))
        self.assertEqual(self.events()[-2]["candidate_count"], 2)
        self.assertNotIn(SECRET, self.logs.getvalue())

    def test_stock_user_directory_fallbacks_when_uid_root_is_absent(self):
        for name, scope in (("ANDROID_PREFS_ROOT", "prefs-root"), ("ANDROID_SDK_HOME", "sdk-home")):
            for suffix in ("", ".android"):
                root = self.base / scope
                with self.subTest(scope=scope, suffix=suffix):
                    candidate = self.candidate(root / suffix, f"pid={PID}\n")
                    self.assertEqual(self.discover(**{name: str(root)}), candidate)
                    event = self.events()[-4]
                    self.assertFalse(event["uid_runtime_available"])
                    self.assertEqual(event["scope_matches"][scope + ("-legacy" if suffix else "")], 1)
                    candidate.unlink()
        home = self.candidate(self.base / "home/.android", f"pid={PID}\n")
        self.assertEqual(self.discover(), home)
        self.assertFalse(self.events()[-4]["uid_runtime_available"])

    def test_relative_unsafe_or_missing_roots_fail_with_sanitized_stages(self):
        for value in (SECRET, str(self.base / ".." / SECRET)):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.discover(ANDROID_SDK_HOME=value)
        with self.assertRaises(ValueError):
            pair_entry.absolute_root(str(self.base / ("\0" + SECRET)))
        with self.assertRaises(ValueError):
            self.discover(XDG_RUNTIME_DIR=str(self.base / "missing"))
        self.assertEqual(self.events()[-2]["scope_matches"]["uid-runtime"], 0)
        self.assertEqual(self.events()[-2]["candidate_count"], 0)
        self.assertNotIn(SECRET, self.logs.getvalue())

    def test_foreign_pid_or_dangling_final_symlink_fail_protection(self):
        xdg = self.base / "xdg"
        candidate = self.candidate(xdg, f"pid=999\ngrpc.token={SECRET}\n")
        with self.assertRaises(pair_entry.preflight.Unavailable):
            self.discover(XDG_RUNTIME_DIR=str(xdg))
        self.assertEqual(self.events()[-1]["phase"], "discovery-protection")
        candidate.unlink()
        candidate.symlink_to(self.base / SECRET)
        with self.assertRaises(OSError):
            self.discover(XDG_RUNTIME_DIR=str(xdg))
        self.assertEqual(self.events()[-1]["classification"], "filesystem")
        self.assertNotIn(SECRET, self.logs.getvalue())


class AdmissionTests(TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.sdk = self.root / "sdk"
        self.settings = pair_driver.Settings(
            root=self.root, sdk=self.sdk, cli=self.root / "nsh", cli_sha256="a" * 64,
            apksigner=self.sdk / "build-tools/35.0.1/apksigner", apksigner_sha256="b" * 64,
            owner_script=self.root / "boot-android.sh", owner_script_sha256="c" * 64,
            discovery_manifest=self.root / "pid.ini", stock_proto=self.root / "emulator_controller.proto",
            official_android_archive=self.root / "official.tar.gz", tagged_dex=self.root / "tagged.dex",
        )
        self.env = {**{name: "present" for name in pair_driver.CALLBACK_FIELDS},
                    "HOME": str(self.root), "ANDROID_HOME": str(self.sdk), "ANDROID_SDK_ROOT": str(self.sdk)}
        self.logs = StringIO()
        redirect = redirect_stderr(self.logs)
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)

    def events(self):
        return [json.loads(line) for line in self.logs.getvalue().splitlines()]

    def run_pair(self, **kwargs):
        with patch.dict(os.environ, self.env, clear=True):
            pair_driver.run_pair(self.settings, preflight=pair_entry.preflight, installed_apk=Mock(return_value=None), **kwargs)

    def test_home_failure_records_fixed_stage_and_never_logs_exception(self):
        self.env["HOME"] = "/tmp/" + SECRET
        new_lease = Mock()
        with self.assertRaises(ValueError):
            self.run_pair(new_lease=new_lease)
        new_lease.assert_not_called()
        self.assertEqual(self.events()[-1], {"event": "android-calibration-callback", "phase": "callback-home",
                                             "status": "failed", "classification": "value"})
        with self.assertRaises(OSError):
            with pair_driver.callback_stage("issued-lease"):
                raise OSError(SECRET)
        self.assertNotIn(SECRET, self.logs.getvalue())

    def test_all_global_stages_pass_before_sanitized_stock_identity_failure(self):
        trial_info = {variant: {"runtime": f"{variant}/runtime", "fresh_project": f"{variant}/project"}
                      for variant in ("stock", "tagged")}
        stage = {"trials": trial_info}
        proto = ModuleType("aemu.proto.emulator_controller_pb2")
        proto.DESCRIPTOR = object()
        inputs = SimpleNamespace(receipt=lambda: stage, files=lambda _: {"member": b"exact-runtime-member"})
        lease = SimpleNamespace(serial="emulator-5554", owner={"boot": self.env["BOOT_ID"]}, verify=Mock())
        new_lease = Mock(return_value=lease)
        preflight = pair_entry.preflight
        failure = preflight.Unavailable(SECRET, reason=preflight.AdmissionReason.BOOT_RESPONSE)
        spawn = Mock(side_effect=AssertionError("Real guest startup prohibited in offline test"))
        (self.root / "stock").mkdir()
        regular_bytes = pair_driver.runtime.regular_bytes
        with (patch.object(pair_driver.pwd, "getpwuid", return_value=SimpleNamespace(pw_dir=str(self.root))),
              patch.object(pair_driver, "checked_file") as pinned,
              patch.object(pair_driver.rendezvous, "verify_stock_proto") as descriptor,
              patch.dict("sys.modules", {proto.__name__: proto}),
              patch.object(pair_driver.runtime, "read_inputs", return_value=inputs),
              patch.object(pair_driver, "read_json", return_value=stage),
              patch.object(pair_driver.runtime, "owned_path", return_value=self.root / "member"),
              patch.object(pair_driver.runtime, "regular_bytes") as read,
              patch.object(pair_driver.rendezvous, "prepare", side_effect=["a" * 16, "b" * 16]),
              patch.object(preflight, "identity", side_effect=failure)):
            read.side_effect = lambda path, limit: b"exact-runtime-member" if path.name == "member" else regular_bytes(path, limit)
            with self.assertRaises(preflight.Unavailable):
                self.run_pair(new_lease=new_lease, spawn=spawn)
        new_lease.assert_called_once_with("a" * 16)
        contents = (self.root / "stock" / "trial-receipt.json").read_text()
        self.assertNotIn(SECRET, contents)
        self.assertEqual(json.loads(contents), {
            "status": "incomplete", "variant": "stock", "phase": "admission-observer-identity",
            "error_kind": "Unavailable", "admission_reason": "boot-response",
            "physical_presentation_verified": False,
        })
        spawn.assert_not_called()
        descriptor.assert_called_once_with(self.settings.stock_proto, proto.DESCRIPTOR)
        self.assertEqual(pinned.call_count, 4)
        self.assertEqual([e["phase"] for e in self.events() if e["status"] == "passed"],
                         ["callback-scope", "callback-home", "trial-root", "sdk-binding", "reviewed-helpers",
                          "cli-pin", "signer-pin", "owner-script-pin", "proto-pin", "stock-descriptor",
                          "staged-runtime-receipt", "stock-runtime-bytes", "stock-project-prepare",
                          "tagged-runtime-bytes", "tagged-project-prepare", "project-nonce-pair"])
        self.assertNotIn(SECRET, self.logs.getvalue())
