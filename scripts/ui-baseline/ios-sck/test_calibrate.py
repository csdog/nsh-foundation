from contextlib import redirect_stderr
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import plistlib
import tempfile
import unittest
from unittest.mock import Mock, patch

from PIL import Image, ImageDraw

from threading import Event

from calibrate import (build_guest, calibrate, canvas_grid, capture, cleanup_device, close_draw_directory, draw_observation,
                       guest_documents, launch_guest, read_bounded_file, release_guest, retain_draw_directory,
                       snapshot_device_set, DEVICE_TYPE, DRAW_CHANNEL, GUEST_BUNDLE, GUEST_RECEIPT, RUNTIME, RunBudget)
from verify_calibration import fresh_created_uuid
from preflight import inspect


class CalibrationWorkflow(unittest.TestCase):
    def test_guest_swift_deadline_preserves_command_labels_and_arguments(self):
        for timing, seconds in (({}, 35), ({"swift_seconds": 75}, 75)):
            with self.subTest(seconds=seconds), tempfile.TemporaryDirectory() as directory:
                folder = Path(directory)
                sdk = folder / "SDK"
                sdk.mkdir()
                app = folder / "CalibrationGuest.app"
                executable = app / "CalibrationGuest"
                swift = ["/usr/bin/xcrun", "--sdk", "iphonesimulator"]
                source = Path(__file__).with_name("CalibrationGuest.swift")
                observed = []

                def command(_, __, label, argv, seconds=10):
                    observed.append((label, argv, seconds))
                    if label == "guest-sdk":
                        return str(sdk) + "\n"
                    if label == "guest-build":
                        executable.write_bytes(b"compiled guest")
                    return ""

                with patch("calibrate.command", side_effect=command), patch("calibrate.os.uname", return_value=Mock(machine="arm64")):
                    self.assertEqual(build_guest(Mock(), folder, folder, **timing), app)
                self.assertEqual(observed, [
                    ("guest-sdk", [*swift, "--show-sdk-path"], 10),
                    ("guest-build", [*swift, "swiftc", "-swift-version", "5", "-parse-as-library", "-O", "-target",
                                     "arm64-apple-ios18.0-simulator", "-sdk", str(sdk), source, "-o", executable], seconds),
                    ("guest-sign", ["/usr/bin/codesign", "--force", "--sign", "-", app], 10),
                ])

    def test_display_stills_timeout_or_digest_mismatch_cannot_release_guest(self):
        for bad in ("stalled", "digest", "recorder"):
            with self.subTest(bad=bad), tempfile.TemporaryDirectory() as directory:
                folder = Path(directory)
                documents = folder / "Documents"
                documents.mkdir()
                (documents / "ready").write_text("123456ab")
                original = folder / "original"
                frame = [362, 29, 300, 668]
                first = {"raw_sha256": "a" * 64}
                admission = {
                    "mode": "main-display-inclusion", "display_id": 1, "display_bounds_points": [0, 0, 1024, 768],
                    "source_rect_points": frame, "point_pixel_scale": 1, "independent_sha256": "a" * 64,
                    "included_sha256": "b" * 64 if bad == "digest" else first["raw_sha256"],
                }

                def start(args, *, stdout, stderr, start_new_session):
                    self.assertEqual(args[1], "--warm-stock-display-inclusion")
                    self.assertTrue(start_new_session)
                    original.mkdir()
                    for name in ("frames.bgra", "frames.jsonl"):
                        (original / name).write_bytes(b"provisional original")
                    (original / "display-inclusion-admission.json").write_text(json.dumps(admission))
                    stderr.write(b"capture-stage display-admission-start\n")
                    if bad != "stalled":
                        stderr.write(b"capture-stage display-admission-matched\n")
                    stderr.flush()
                    return Mock(poll=Mock(return_value=None))

                budget = Mock(wait_for_exit=Mock(return_value=1))
                message = {"stalled": "still admission exceeded", "digest": "does not match the first",
                           "recorder": "did not finish successfully"}[bad]
                with patch("calibrate.subprocess.Popen", side_effect=start), patch("calibrate.stop"), (
                    patch("calibrate.first_frame", return_value=first)
                ), patch("calibrate.guides", return_value=((), ())), patch("calibrate.release_guest") as release, (
                    patch("calibrate.monotonic", side_effect=iter((0, 1, 1, 1, 11, 11)))
                ), self.assertRaisesRegex(RuntimeError, message):
                    capture(budget, folder, "/capture", "udid", "123456ab", {"id": 1, "pid": 2, "title": "iPhone",
                                                                          "frame": frame}, documents,
                            warm_stock=True, display_inclusion=True)
                self.assertEqual(release.call_count, int(bad == "recorder"))
                self.assertFalse((original / "frames.bgra").exists())
                self.assertFalse((original / "frames.jsonl").exists())

    def test_display_never_touches_prior_originals(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            original = folder / "original"
            original.mkdir()
            raw = original / "frames.bgra"
            raw.write_bytes(b"prior original")
            with patch("calibrate.subprocess.Popen") as spawn, self.assertRaisesRegex(RuntimeError, "fresh original"):
                capture(Mock(), folder, "/recorder", "udid", "123456ab", {}, folder,
                        warm_stock=True, display_inclusion=True)
            spawn.assert_not_called()
            self.assertEqual(raw.read_bytes(), b"prior original")

    def test_post_capture_draw_observation_binds_unchanged_callbacks_and_exact_pid(self):
        nonce = "123456ab"
        callback_original = b'{"original-guest-receipt":true}'
        for mismatch in (None, "pid", "directory"):
            with self.subTest(mismatch=mismatch), tempfile.TemporaryDirectory() as directory:
                folder = Path(directory).resolve()
                documents = folder / "Documents"
                channel = documents / DRAW_CHANNEL
                documents.mkdir()
                fd = retain_draw_directory(folder, documents)
                self.assertIsNotNone(fd)
                identity = os.fstat(fd)
                (folder / "guest-launch.json").write_text(json.dumps(dict(
                    documents=str(documents), nonce=nonce, udid="device", bundle=GUEST_BUNDLE, pid=42,
                )))
                (folder / "guest-launch.stdout").write_text(f"{GUEST_BUNDLE}: 42\n")
                (folder / GUEST_RECEIPT).write_bytes(callback_original)
                boot = "01234567-0123-0123-0123-0123456789AB"
                (folder / "original").mkdir()
                (folder / "original" / "capture.json").write_text(
                    json.dumps(dict(mach_timebase_numer=125, mach_timebase_denom=3)),
                )

                def wait_for(condition, _, __):
                    request = (channel / "request").read_bytes()
                    self.assertRegex(request, rb"^123456ab\n[0-9a-f]{32}\n$")
                    self.assertEqual(request, (folder / "draw-request.txt").read_bytes())
                    (channel / "reply").write_text(json.dumps(dict(
                        run=nonce, request_sha256=sha256(request).hexdigest(),
                        callback_sha256=sha256(callback_original).hexdigest(), bundle=GUEST_BUNDLE,
                        pid=847 if mismatch == "pid" else 42,
                        draws=[dict(ordinal=0, mach_ticks=123), dict(ordinal=2, mach_ticks=456)],
                        directory_device=identity.st_dev,
                        directory_inode=identity.st_ino + (mismatch == "directory"),
                        kernel_boot_uuid=boot, mach_timebase_numer=125, mach_timebase_denom=3,
                    )))
                    self.assertTrue(condition())

                try:
                    with patch("calibrate.subprocess.check_output", return_value=boot+"\n") as sysctl:
                        draw_observation(Mock(wait_for=wait_for), folder, documents, fd, "device", nonce, callback_original)
                finally:
                    close_draw_directory(fd)
                outcome = json.loads((folder / "draw-observation-outcome.json").read_bytes())
                self.assertEqual((folder / GUEST_RECEIPT).read_bytes(), callback_original)
                self.assertTrue((folder / "guest-draw-observations.json").is_file(), outcome)
                self.assertEqual((folder / "guest-draw-observations.json").read_bytes(), (channel / "reply").read_bytes())
                if mismatch is None:
                    self.assertEqual(outcome["status"], "guest-draw-observed")
                    self.assertEqual(outcome["clock_capability"]["status"], "post-capture-match")
                    sysctl.assert_called_once()
                else:
                    self.assertEqual(outcome["status"], "unverified")
                    self.assertIn("not from the original" if mismatch == "pid" else "different private directory",
                                  outcome["reason"])
                    sysctl.assert_not_called()

    def test_draw_channel_never_follows_replaced_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory).resolve()
            documents = folder / "Documents"
            documents.mkdir()
            channel = documents / DRAW_CHANNEL
            original = folder / "original-channel"
            outside = folder / "outside-channel"
            outside.mkdir()
            fd = retain_draw_directory(folder, documents)
            self.assertIsNotNone(fd)
            (folder / "guest-launch.json").write_text(json.dumps(dict(
                documents=str(documents), nonce="123456ab", udid="device", bundle=GUEST_BUNDLE, pid=42,
            )))
            (folder / "guest-launch.stdout").write_text(f"{GUEST_BUNDLE}: 42\n")
            channel.rename(original)
            channel.symlink_to(outside, target_is_directory=True)
            (outside / "reply").write_bytes(b"old and unrelated")

            def wait_for(condition, _, message):
                self.assertTrue((original / "request").is_file())
                self.assertFalse((outside / "request").exists())
                self.assertFalse(condition())
                raise RuntimeError(message)

            try:
                draw_observation(Mock(wait_for=wait_for), folder, documents, fd, "device", "123456ab", b"callback")
            finally:
                close_draw_directory(fd)
            outcome = json.loads((folder / "draw-observation-outcome.json").read_bytes())
            self.assertEqual(outcome["status"], "unverified")
            self.assertEqual((outside / "reply").read_bytes(), b"old and unrelated")
            self.assertFalse((folder / "guest-draw-observations.json").exists())

    def test_draw_open_rejects_intermediate_symlink_and_optional_report_does_not_raise(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory).resolve()
            real = folder / "real"
            (real / "Documents").mkdir(parents=True)
            alias = folder / "alias"
            alias.symlink_to(real, target_is_directory=True)
            with patch("calibrate.write_json", side_effect=OSError("report unavailable")), redirect_stderr(io.StringIO()):
                self.assertIsNone(retain_draw_directory(folder, alias / "Documents"))
            self.assertFalse((real / "Documents" / DRAW_CHANNEL).exists())

    def test_draw_open_closes_a_channel_with_a_nonprivate_mode_or_wrong_owner(self):
        real_mkdir, real_open = os.mkdir, os.open
        runner = os.geteuid()
        for replacement_mode, owner in ((0o755, runner), (0o700, runner + 1)):
            with self.subTest(mode=replacement_mode, owner=owner), tempfile.TemporaryDirectory() as directory:
                folder = Path(directory).resolve()
                documents = folder / "Documents"
                documents.mkdir()
                channel = []

                def mkdir(name, mode, *, dir_fd=None):
                    self.assertEqual(name, DRAW_CHANNEL)
                    self.assertEqual(mode, 0o700)
                    real_mkdir(name, mode, dir_fd=dir_fd)
                    os.chmod(name, replacement_mode, dir_fd=dir_fd)

                def open_file(path, flags, *args, **kwargs):
                    fd = real_open(path, flags, *args, **kwargs)
                    if path == DRAW_CHANNEL:
                        channel.append(fd)
                    return fd

                with patch("calibrate.os.mkdir", side_effect=mkdir), patch("calibrate.os.open", side_effect=open_file), (
                    patch("calibrate.os.geteuid", return_value=owner)
                ):
                    self.assertIsNone(retain_draw_directory(folder, documents))
                self.assertEqual(len(channel), 1)
                with self.assertRaises(OSError):
                    os.fstat(channel[0])
                outcome = json.loads((folder / "draw-observation-outcome.json").read_bytes())
                self.assertEqual(outcome["status"], "unverified")
                self.assertIn("not private and owned", outcome["reason"])

    def test_opt_in_draw_observation_follows_recorder_exit_even_when_cadence_fails(self):
        for remaining in (20, 12):
            with self.subTest(remaining=remaining), tempfile.TemporaryDirectory() as directory:
                folder = Path(directory)
                documents = folder / "Documents"
                documents.mkdir()
                (documents / "ready").write_bytes(b"123456ab")
                (documents / GUEST_RECEIPT).write_bytes(b"callback")
                process = Mock()
                process.poll.return_value = None
                budget = Mock()
                budget.deadline = 100 + remaining
                budget.wait_for.side_effect = lambda condition, *_: self.assertTrue(condition())
                budget.wait_for_exit.return_value = 0
                window = {"id": 27, "pid": 100, "title": "iPhone 16 Pro Max"}

                def observe(*_):
                    budget.wait_for_exit.assert_called_once_with(process, 35, "Managed recorder exceeded its deadline")
                    self.assertEqual((folder / GUEST_RECEIPT).read_bytes(), b"callback")

                with patch("calibrate.subprocess.Popen", return_value=process), (
                    patch("calibrate.first_frame", return_value={"raw_sha256": "original"})
                ), patch("calibrate.monotonic", return_value=100), patch("calibrate.guides", return_value=((0, 0, 16, 6), (0, 0, 16, 6))), patch("calibrate.stop"), (
                    patch("calibrate.draw_observation", side_effect=observe)
                ) as post, patch("calibrate.verify", side_effect=ValueError("Original stream lacks 16 consecutive numbered frames")):
                    with self.assertRaisesRegex(ValueError, "lacks 16 consecutive"):
                        capture(budget, folder, "/binary", "device", "123456ab", window, documents, draw_directory_fd=41)
                if remaining == 20:
                    post.assert_called_once()
                else:
                    post.assert_not_called()
                    outcome = json.loads((folder / "draw-observation-outcome.json").read_bytes())
                    self.assertIn("Reserved time", outcome["reason"])

    def test_native_guest_uses_only_new_owned_bundle_container(self):
        udid = "01234567-0123-0123-0123-0123456789AB"
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory).resolve()
            data = home / "Containers/Data/Application" / udid
            data.mkdir(parents=True)
            app = home / "CalibrationGuest.app"
            with patch("calibrate.simctl", side_effect=["", str(data), f"{GUEST_BUNDLE}: 42\n"]) as simctl:
                documents = launch_guest(RunBudget(Event()), home, udid, home, app, "123456ab")
            self.assertEqual(documents, data / "Documents")
            self.assertEqual([call.args[3] for call in simctl.call_args_list], [
                ["install", udid, app],
                ["get_app_container", udid, GUEST_BUNDLE, "data"],
                ["launch", udid, GUEST_BUNDLE, "--calibration-nonce", "123456ab"],
            ])
            self.assertEqual(json.loads((home / "guest-launch.json").read_bytes())["pid"], 42)
            with self.assertRaisesRegex(RuntimeError, "outside the owned Simulator"):
                guest_documents(str(data), home / "somewhere-else")
            (documents / "ready").write_bytes(b"oldnonce")
            with self.assertRaisesRegex(RuntimeError, "prior calibration witness"):
                guest_documents(str(data), home)

    def test_native_guest_release_and_receipts_never_replace_or_follow_files(self):
        with tempfile.TemporaryDirectory() as directory:
            documents = Path(directory)
            self.assertIsNone(read_bounded_file(documents / "ready", 8))
            release_guest(documents, "123456ab")
            self.assertEqual(read_bounded_file(documents / "release", 8), b"123456ab")
            with self.assertRaises(FileExistsError):
                release_guest(documents, "another!")
            self.assertEqual(read_bounded_file(documents / "release", 8), b"123456ab")
            self.assertFalse((documents / "host-release.pending").exists())
            (documents / "ready").symlink_to(documents / "release")
            with self.assertRaises(OSError):
                read_bounded_file(documents / "ready", 8)
            with self.assertRaisesRegex(RuntimeError, "Unexpected bounded file"):
                read_bounded_file(documents / "release", 7)

    def test_bad_original_window_witness_never_releases_the_guest(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            documents = folder / "Documents"
            documents.mkdir()
            (documents / "ready").write_bytes(b"123456ab")
            window = {"id": 27, "pid": 100, "title": "NSH SCK Calibration 123456ab"}
            process = Mock()
            process.poll.return_value = None
            with patch("calibrate.subprocess.Popen", return_value=process), (
                patch("calibrate.first_frame", return_value={"raw_sha256": "original"})
            ), patch("calibrate.guides", side_effect=ValueError("Wrong original nonce")), patch("calibrate.stop") as stop:
                with self.assertRaisesRegex(ValueError, "Wrong original nonce"):
                    capture(RunBudget(Event()), folder, "/binary", "uuid", "123456ab", window, documents)
            stop.assert_called_once_with(process)
            self.assertFalse((documents / "release").exists())
            self.assertFalse((folder / "release.json").exists())

    def test_guide_reads_full_pixels_and_rejects_transparency(self):
        image = Image.new("RGBA", (400, 180), (51, 51, 51, 255))
        draw = ImageDraw.Draw(image)
        draw.rectangle((25, 15, 356, 146), fill=(235, 12, 237, 255))
        draw.rectangle((31, 21, 350, 140), fill=(0, 0, 0, 255))
        self.assertEqual(canvas_grid(image), (31, 21, 320, 120))
        draw.rectangle((25, 15, 356, 146), fill=(235, 12, 237, 0))
        with self.assertRaisesRegex(RuntimeError, "no opaque"):
            canvas_grid(image)

    def test_prior_paths_refuse_existing_uuid_without_global_inventory(self):
        udid = "01234567-0123-0123-0123-0123456789AB"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            device_set = root / "Devices"
            self.assertEqual(snapshot_device_set(device_set), [])
            device_set.mkdir()
            (device_set / udid.lower()).mkdir()
            (device_set / "device_set.plist").touch()
            prior = snapshot_device_set(device_set)
            self.assertEqual(prior, [sha256(udid.encode()).hexdigest()])
            with self.assertRaisesRegex(ValueError, "unique new UUID"):
                fresh_created_uuid(udid + "\n", prior)
            with self.assertRaisesRegex(ValueError, "unique new UUID"):
                fresh_created_uuid(udid.lower() + "\n", [])
            alias = root / "alternative-device-set"
            alias.symlink_to(device_set, target_is_directory=True)
            with self.assertRaisesRegex(RuntimeError, "not canonical"):
                snapshot_device_set(alias)

    def test_the_first_simulator_command_is_exact_create_and_cleanup_stays_scoped(self):
        udid = "01234567-0123-0123-0123-0123456789AB"
        title = "NSH SCK Calibration 123456ab"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            device_set = root / "Library/Developer/CoreSimulator/Devices"
            keep = device_set / "AFBC4567-0123-0123-0123-0123456789AB"
            keep.mkdir(parents=True)
            device = device_set / udid
            developer = root / "Developer"
            executable = developer / "Applications/Simulator.app/Contents/MacOS/Simulator"
            executable.parent.mkdir(parents=True)
            executable.touch()
            calls = []

            def command(_, __, stage, ___):
                return str(developer) if stage == "developer-dir" else '{"applications": [], "windows": []}'

            def simctl(_, folder, stage, args, timeout):
                calls.append((args, timeout))
                if stage == "create":
                    (device / "data").mkdir(parents=True)
                    (device / "device.plist").write_bytes(plistlib.dumps(dict(UDID=udid, name=title,
                        deviceType=DEVICE_TYPE, runtime=RUNTIME, isDeleted=False, state=1)))
                    (folder / "create.stdout").write_text(udid + "\n")
                    return udid + "\n"
                if stage == "bootstatus":
                    raise RuntimeError("simulated boot failure")
                if stage == "delete":
                    (device / "data").rmdir()
                    (device / "device.plist").unlink()
                    device.rmdir()
                    return ""
                self.fail(f"Unexpected simulator command: {args}")

            with patch("calibrate.Path.home", return_value=root), patch("calibrate.command", side_effect=command), (
                patch("calibrate.simctl", side_effect=simctl)
            ), patch("calibrate.build_guest", return_value=root / "guest"), (
                patch("calibrate.secrets.token_hex", return_value="123456ab")
            ):
                with self.assertRaisesRegex(RuntimeError, "simulated boot failure"):
                    calibrate(root, "/recorder", root, RunBudget(Event()))
            self.assertEqual(calls, [(["create", title, DEVICE_TYPE, RUNTIME], 30),
                                     (["bootstatus", udid, "-b"], 140), (["delete", udid], 12)])
            self.assertTrue(keep.is_dir())
            self.assertFalse(device.exists())

    def test_denied_process_never_runs_calibration(self):
        from contextlib import redirect_stdout
        from subprocess import CompletedProcess

        seen = []

        def run(args, seconds):
            seen.append(args)
            if "-o" in args:
                Path(args[-1]).write_bytes(b"test")
            if args[-1] == "--preflight-only":
                return CompletedProcess(args, 3, "denied\n", "")
            return CompletedProcess(args, 0, "", "")

        with tempfile.TemporaryDirectory() as directory, redirect_stdout(io.StringIO()), (
            patch("preflight.platform.system", return_value="Darwin")
        ), patch("preflight.platform.machine", return_value="arm64"), (
            patch("preflight.version", return_value="15.8.2")
        ), patch("preflight.run", side_effect=run):
            self.assertEqual(inspect(Path(directory), "c" * 40, calibrate=True), 1)
            proof = json.loads((Path(directory) / "preflight.json").read_text())
            self.assertEqual(proof["status"], "existing-permission-denied")
            self.assertNotIn("calibration", proof)
            self.assertEqual(len(seen), 2)

    def test_cleanup_only_shuts_down_and_deletes_the_proved_uuid_even_after_cancel(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            cancelled = Event()
            budget = RunBudget(cancelled)
            cancelled.set()
            with self.assertRaisesRegex(RuntimeError, "cancelled"):
                budget.check()
            budget.begin_cleanup()
            udid = "01234567-0123-0123-0123-0123456789AB"
            name = "NSH SCK Calibration 123456ab"
            device = folder / udid
            home = device / "data"
            home.mkdir(parents=True)

            def state(value):
                (device / "device.plist").write_bytes(plistlib.dumps(dict(UDID=udid, name=name, state=value,
                    deviceType=DEVICE_TYPE, runtime=RUNTIME, isDeleted=False)))

            state(3)
            calls = []

            def simctl(_, __, ___, args, seconds):
                calls.append(args)
                if args[0] == "shutdown":
                    state(1)
                    raise RuntimeError("The scoped shutdown can race a state transition")
                home.rmdir()
                (device / "device.plist").unlink()
                device.rmdir()

            with patch("calibrate.simctl", side_effect=simctl):
                cleanup_device(budget, folder, udid, name, home, 1)
            self.assertEqual(calls, [["shutdown", udid], ["delete", udid]])
            self.assertEqual(plistlib.loads((folder / "cleanup-before.plist").read_bytes())["state"], 3)
            self.assertEqual(plistlib.loads((folder / "cleanup-shutdown.plist").read_bytes())["state"], 1)
            self.assertEqual(json.loads((folder / "cleanup-deleted.json").read_bytes())["udid"], udid)

    def test_cleanup_refuses_to_mutate_a_substituted_device(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            home = folder / "owned" / "data"
            home.mkdir(parents=True)
            (home.parent / "device.plist").write_bytes(plistlib.dumps(dict(UDID="substituted", name="name",
                state=3, deviceType=DEVICE_TYPE, runtime=RUNTIME, isDeleted=False)))
            with patch("calibrate.simctl") as simctl:
                with self.assertRaisesRegex(ValueError, "no longer belongs"):
                    cleanup_device(RunBudget(Event()), folder, "owned", "name", home, 1)
            simctl.assert_not_called()

    def test_gui_termination_uses_owned_child_handle(self):
        from calibrate import stop
        process = Mock()
        process.poll.return_value = None
        with patch("calibrate.os.killpg") as group_signal:
            stop(process, group=False)
        process.send_signal.assert_called_once()
        group_signal.assert_not_called()


if __name__ == "__main__":
    unittest.main()
