"""Exercise warm adoption guards with local receipts and no Simulator."""

from hashlib import sha256
import json
from pathlib import Path
import plistlib
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

from calibrate import GUEST_BUNDLE, GUEST_RECEIPT, RunBudget
from verify_calibration import verify
from warm_stock import (CANONICAL, DEVICE, DEVICE_TYPE, GUI_BEFORE, RUNTIME, SELECTED, VERDICT,
                        adopt_stock, primary_proof, scoped_uninstall, stock_window, verify_warm_capture,
                        warm_guest_callbacks)


UDID = "FD02B600-5405-4EAA-A0CC-D4380BE71419"
HOME = f"/Users/runner/Library/Developer/CoreSimulator/Devices/{UDID}/data"
APP = Path("/Applications/Xcode_16.4.app/Contents/Developer/Applications/Simulator.app")
WINDOW = {"id": 27, "pid": 2616, "title": DEVICE, "frame": [362, 29, 300, 668]}
UPLOAD = {"artifact_id": "321", "artifact_sha256": "a" * 64, "source": "b" * 40, "baseline": "c" * 40,
          "workflow_sha": "d" * 40, "run_id": "12", "attempt": "1", "job": "capture", "runner_name": "mac-1"}
BUNDLE = f"{GUEST_BUNDLE}.r12.n" + "a" * 32
APP_FILES = {"Info.plist": b"exact plist", "CalibrationGuest": b"exact executable"}
FINGERPRINT = {"plist_sha256": sha256(APP_FILES["Info.plist"]).hexdigest(),
               "executable_sha256": sha256(APP_FILES["CalibrationGuest"]).hexdigest()}


def write_json(path, data):
    path.write_text(json.dumps(data))


def primary(folder):
    from datetime import datetime
    when = datetime.fromisoformat("2026-12-03T20:21:02")
    record = {"uuid": UDID, "home": HOME, "device": DEVICE, "runtime": RUNTIME}
    native = {"UDID": UDID, "name": DEVICE, "runtime": RUNTIME, "deviceType": DEVICE_TYPE, "isDeleted": False}
    for label, state, boot in ((SELECTED, 1, None), (CANONICAL, 3, when)):
        write_json(folder / (label + ".json"), dict(record, state=state, last_booted_at=boot.isoformat() if boot else None))
        props = dict(native, state=state)
        if boot:
            props["lastBootedAt"] = boot
        (folder / (label + ".plist")).write_bytes(plistlib.dumps(props))
    write_json(folder / GUI_BEFORE, {"applications": [], "windows": []})
    result = {"run": {"platform": "ios", "mode": "verify", "checkout": UPLOAD["source"], "baseline": UPLOAD["baseline"],
                       "renderer": "Darwin · " + UDID},
              "cases": [{"name": "exact-fixture-phone-light", "status": "passed"}],
              "counts": {"passed": 1}, "issues": []}
    path = folder / "result.json"
    write_json(path, result)
    verdict = dict(UPLOAD, uuid=UDID, passed=1, result_sha256=sha256(path.read_bytes()).hexdigest())
    write_json(folder / VERDICT, verdict)


def admit(folder, apps=None):
    write_json(folder / "warm-stock-session.json", {"upload": UPLOAD, "window": WINDOW, "uuid": UDID, "bundle": BUNDLE})
    write_json(folder / "apps-before-json.stdout", {} if apps is None else apps)


def installed_bundle(home):
    path = home / "Containers/Bundle/Application" / UDID / "CalibrationGuest.app"
    path.mkdir(parents=True)
    for name, body in APP_FILES.items():
        (path / name).write_bytes(body)
    return path, {BUNDLE: {"CFBundleIdentifier": BUNDLE, "Path": str(path), "Bundle": path.as_uri() + "/"}}


def build_receipt(_, folder, root, bundle):
    write_json(folder / "guest-build.json", {"bundle": bundle, **FINGERPRINT})
    return root / "CalibrationGuest.app"


class WarmStock(unittest.TestCase):
    def test_primary_must_be_exact_passing_uploaded_job_and_boot(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            primary(folder)
            data, _ = primary_proof(folder, UPLOAD)
            self.assertEqual(data["uuid"], UDID)
            for bad in (dict(UPLOAD, artifact_id=""), dict(UPLOAD, artifact_sha256="bad"), dict(UPLOAD, job="another")):
                with self.subTest(bad=bad), self.assertRaises(RuntimeError):
                    primary_proof(folder, bad)
            write_json(folder / GUI_BEFORE, {"applications": [{"pid": 123}], "windows": []})
            with self.assertRaisesRegex(RuntimeError, "unrelated"):
                primary_proof(folder, UPLOAD)
            primary(folder)
            path = folder / "result.json"
            path.write_bytes(path.read_bytes() + b" ")
            with self.assertRaisesRegex(RuntimeError, "canonical result"):
                primary_proof(folder, UPLOAD)

    def test_window_must_already_be_the_unique_xcode_simulator(self):
        budget = RunBudget(Event())
        candidate = {"applications": [{"bundle": str(APP), "pid": WINDOW["pid"]}], "windows": [WINDOW]}
        with patch("warm_stock.command", return_value=json.dumps(candidate)):
            self.assertEqual(stock_window(budget, Path("."), "/binary", "observation", APP), WINDOW)
        for value in (dict(candidate, windows=[]),
                      dict(candidate, windows=[WINDOW, WINDOW]),
                      dict(candidate, windows=[dict(WINDOW, pid=88)]),
                      dict(candidate, applications=[{"bundle": "/other/Simulator.app", "pid": WINDOW["pid"]}])):
            with self.subTest(value=value), patch("warm_stock.command", return_value=json.dumps(value)):
                with self.assertRaises(RuntimeError):
                    stock_window(budget, Path("."), "/binary", "observation", APP)

    def test_existing_bundle_stops_before_install_or_launch(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            canonical = root / "primary"
            canonical.mkdir()
            primary(canonical)
            output = root / "output"
            output.mkdir()
            developer = root / "Developer"
            (developer / "Applications/Simulator.app").mkdir(parents=True)
            bundle = "com.nshfoundation.sckcalibration.r12.n" + "a" * 32
            with patch("warm_stock.stock_boot", return_value=Path(HOME)), patch("warm_stock.command", return_value=str(developer)), (
                patch("warm_stock.stock_window", return_value=WINDOW)
            ), patch("warm_stock.simctl", return_value=HOME + "\n"), (
                patch("warm_stock.build_guest", side_effect=build_receipt)
            ), (
                patch("warm_stock.secrets.token_hex", side_effect=["123456ab", "a" * 32])
            ), patch("warm_stock.installed_apps", return_value={bundle: {}}), patch("warm_stock.install_guest") as install:
                with self.assertRaisesRegex(RuntimeError, "already exists"):
                    adopt_stock(output, "/binary", root, RunBudget(Event()), canonical, UPLOAD)
            install.assert_not_called()

    def test_only_display_inclusion_extends_guest_build(self):
        for display_inclusion, timing in ((False, {}), (True, {"swift_seconds": 75})):
            with self.subTest(display_inclusion=display_inclusion), TemporaryDirectory() as directory:
                root = Path(directory)
                canonical, output = root / "primary", root / "output"
                canonical.mkdir()
                output.mkdir()
                primary(canonical)
                developer = root / "Developer"
                (developer / "Applications/Simulator.app").mkdir(parents=True)
                budget = RunBudget(Event())
                with (
                    patch("warm_stock.stock_boot", return_value=Path(HOME)),
                    patch("warm_stock.command", return_value=str(developer)),
                    patch("warm_stock.stock_window", return_value=WINDOW),
                    patch("warm_stock.simctl", return_value=HOME + "\n"),
                    patch("warm_stock.secrets.token_hex", side_effect=["123456ab", "a" * 32]),
                    patch("warm_stock.build_guest", side_effect=RuntimeError("guest-build exceeded its deadline")) as build,
                    patch("warm_stock.install_guest") as install,
                    self.assertRaisesRegex(RuntimeError, "guest-build exceeded"),
                ):
                    adopt_stock(output, "/binary", root, budget, canonical, UPLOAD, display_inclusion=display_inclusion)
                build.assert_called_once_with(budget, output, root, BUNDLE, **timing)
                install.assert_not_called()

    def test_raw_identity_rejects_another_mac_window_or_guest_boot(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            canonical, originals = root / "canonical", root / "original"
            canonical.mkdir()
            originals.mkdir()
            primary(canonical)
            bundle = "com.nshfoundation.sckcalibration.r12.n" + "a" * 32
            admit(root)
            documents = str(Path(HOME) / "Containers/Data/Application" / UDID / "Documents")
            write_json(root / "guest-launch.json", {"pid": 71, "udid": UDID, "bundle": bundle, "nonce": "123456ab",
                                                  "documents": documents})
            (root / "guest-launch.stdout").write_text(f"{bundle}: 71\n")
            write_json(root / "guest-build.json", {"bundle": bundle})
            props = (canonical / (CANONICAL + ".plist")).read_bytes()
            for stage in ("before", "after"):
                (originals / f"{stage}-home.stdout").write_text(HOME + "\n")
                (originals / f"{stage}-device.plist").write_bytes(props)
            capture = {"udid": UDID, "runtime": RUNTIME, "guest_home": HOME, "title": DEVICE, "run": "123456ab",
                       "window_id": WINDOW["id"], "owner_pid": WINDOW["pid"], "window_frame_points": WINDOW["frame"]}
            verify_warm_capture(originals, capture)
            with self.assertRaisesRegex(RuntimeError, "admitted stock window"):
                verify_warm_capture(originals, dict(capture, owner_pid=999))
            (originals / "after-home.stdout").write_text("/another/Devices/data\n")
            with self.assertRaisesRegex(RuntimeError, "boot changed"):
                verify_warm_capture(originals, capture)

    def test_uninstall_requires_current_admitted_uuid_and_original_container(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            home = folder / "data"
            container = home / "Containers/Data/Application" / UDID
            documents = container / "Documents"
            documents.mkdir(parents=True)
            info = {"uuid": UDID}
            admit(folder)
            _, apps = installed_bundle(home)
            budget = RunBudget(Event())

            def commands(_, __, ___, args, *timeout):
                if args == ["get_app_container", UDID, BUNDLE, "data"]:
                    return str(container) + "\n"
                if args == ["uninstall", UDID, BUNDLE]:
                    return ""
                self.fail(f"Unexpected simulator command: {args}")

            with (patch("warm_stock.stock_boot", return_value=home),
                  patch("warm_stock.simctl", side_effect=commands) as command,
                  patch("warm_stock.installed_apps", side_effect=[apps, {}])):
                scoped_uninstall(budget, folder, info, BUNDLE, documents, FINGERPRINT)
                self.assertEqual([call.args[3] for call in command.call_args_list], [
                    ["get_app_container", UDID, BUNDLE, "data"], ["uninstall", UDID, BUNDLE],
                ])

            with (patch("warm_stock.stock_boot", return_value=home),
                  patch("warm_stock.installed_apps", return_value=apps),
                  patch("warm_stock.simctl", return_value=str(folder / "foreign")) as command):
                with self.assertRaisesRegex(RuntimeError, "container changed"):
                    scoped_uninstall(budget, folder, info, BUNDLE, documents, FINGERPRINT)
                self.assertEqual(command.call_count, 1)

    def test_container_transport_failure_cleans_only_the_fingerprinted_app(self):
        for replaced in (False, True):
            with self.subTest(replaced=replaced), TemporaryDirectory() as directory:
                root = Path(directory)
                canonical = root / "primary"
                canonical.mkdir()
                primary(canonical)
                output = root / "output"
                output.mkdir()
                developer = root / "Developer"
                (developer / "Applications/Simulator.app").mkdir(parents=True)
                home = root / "data"
                apps = {}
                calls = []

                def transport(_, __, ___, args, *timeout):
                    if args[0] == "install":
                        self.assertEqual(args[1], UDID)
                        path, record = installed_bundle(home)
                        apps.update(record)
                        if replaced:
                            (path / "CalibrationGuest").write_bytes(b"replacement")
                        return ""
                    self.assertEqual(args, ["get_app_container", UDID, BUNDLE, "data"])
                    raise RuntimeError("get_app_container exceeded its deadline")

                def live(_, __, ___, args, *timeout):
                    calls.append(args)
                    if args == ["getenv", UDID, "HOME"]:
                        return str(home) + "\n"
                    self.assertEqual(args, ["uninstall", UDID, BUNDLE])
                    apps.pop(BUNDLE)
                    return ""

                def inventory(_, folder, udid, stage):
                    self.assertEqual(udid, UDID)
                    if stage == "apps-before":
                        write_json(folder / "apps-before-json.stdout", apps)
                    return apps.copy()

                with (patch("warm_stock.stock_boot", return_value=home),
                      patch("warm_stock.command", return_value=str(developer)),
                      patch("warm_stock.stock_window", return_value=WINDOW),
                      patch("warm_stock.simctl", side_effect=live),
                      patch("calibrate.simctl", side_effect=transport),
                      patch("warm_stock.build_guest", side_effect=build_receipt),
                      patch("warm_stock.secrets.token_hex", side_effect=["123456ab", "a" * 32]),
                      patch("warm_stock.installed_apps", side_effect=inventory)):
                    result = "original build" if replaced else "get_app_container exceeded"
                    with self.assertRaisesRegex(RuntimeError, result):
                        adopt_stock(output, "/binary", root, RunBudget(Event()), canonical, UPLOAD)
                self.assertTrue((output / "capture-failure.json").is_file())
                if replaced:
                    self.assertTrue((output / "cleanup-failure.json").is_file())
                    self.assertEqual(calls, [["getenv", UDID, "HOME"]])
                else:
                    self.assertEqual(json.loads((output / "cleanup-receipt.json").read_bytes())["status"], "uninstalled")
                    self.assertEqual(calls, [["getenv", UDID, "HOME"], ["uninstall", UDID, BUNDLE]])

    def test_ambiguous_inventory_and_prior_bundle_never_uninstall(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            home = folder / "data"
            path, apps = installed_bundle(home)
            info = {"uuid": UDID}
            admit(folder, apps)
            budget = RunBudget(Event())
            with patch("warm_stock.simctl") as command:
                with self.assertRaisesRegex(RuntimeError, "not newly admitted"):
                    scoped_uninstall(budget, folder, info, BUNDLE, None, FINGERPRINT)
                command.assert_not_called()
            admit(folder)
            apps[BUNDLE]["Path"] = str(path.with_name("Different.app"))
            with (patch("warm_stock.stock_boot", return_value=home),
                  patch("warm_stock.installed_apps", return_value=apps),
                  patch("warm_stock.simctl") as command):
                with self.assertRaisesRegex(RuntimeError, "unique application bundle"):
                    scoped_uninstall(budget, folder, info, BUNDLE, None, FINGERPRINT)
                command.assert_not_called()

    def test_offline_warm_proof_rejects_missing_or_external_guest_callbacks(self):
        with TemporaryDirectory() as directory:
            archive = Path(directory)
            folder = archive / "original"
            folder.mkdir()
            write_json(folder / "capture.json", {"ownership": "warm-stock"})
            external = archive / "external.json"
            write_json(external, {"run": "123456ab", "frameCount": 32, "callbacks": [
                {"frame": i, "callback_ms": 16 * i, "observed_ms": 16 * i + 1} for i in range(1, 33)
            ]})
            inputs = (folder, (0, 0, 0, 0), (0, 0, 0, 0), UDID, 27, 2616, "123456ab")
            with self.assertRaisesRegex(RuntimeError, "canonical archived guest callback receipt"):
                verify(*inputs, external)
            with self.assertRaisesRegex(RuntimeError, "guest-callbacks.json"):
                verify(*inputs)
            expected = archive / GUEST_RECEIPT
            expected.symlink_to(external)
            with self.assertRaises(OSError):
                verify(*inputs, expected)

    def test_warm_guest_callback_hash_must_match_the_archived_proof(self):
        with TemporaryDirectory() as directory:
            archive = Path(directory)
            folder = archive / "original"
            folder.mkdir()
            expected = archive / GUEST_RECEIPT
            payload = b'{"run":"123456ab"}'
            expected.write_bytes(payload)
            self.assertEqual(warm_guest_callbacks(folder, "123456ab", expected), payload)
            write_json(archive / "calibration-proof.json", {
                "status": "calibration-only", "nonce": "123456ab",
                "guest_callback_receipt": {"sha256": sha256(payload).hexdigest()},
            })
            self.assertEqual(warm_guest_callbacks(folder, "123456ab"), payload)
            expected.write_bytes(payload + b" ")
            with self.assertRaisesRegex(RuntimeError, "recorded calibration proof"):
                warm_guest_callbacks(folder, "123456ab")


if __name__ == "__main__":
    unittest.main()
