import json
import os
import subprocess
from pathlib import Path
from shlex import quote
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from PIL import Image

import native_slider_interior_android as slider
from native_button_hold_android import ACTIVITY


class ContactTest(TestCase):
    nonce = "a" * 32
    marker = f"slider-interior-{nonce}.release"
    boot = "a0000000-0000-0000-0000-000000000000"
    prefix = "slider-touch-dragged-phone-light"

    def run_contact(self, fault=None, *, recheck=None):
        def bounds(x, y, w, h):
            return dict(x=x, y=y, width=w, height=h, hidden=False, clipped=False)

        def geometry(stage, offset):
            return dict(stage=stage, nonce=self.nonce, theme="light",
                viewport=bounds(0, 0, 1080 / slider.SCALE, 2400 / slider.SCALE),
                track=bounds(120 / slider.SCALE, 455.238, 320, 3.81),
                thumb=bounds(120 / slider.SCALE + offset, 1200 / slider.SCALE - 8, 16, 16))

        def event(action, phase, x, timestamp, identifier=51):
            return "NSH_SLIDER_INPUT " + json.dumps(dict(nonce=self.nonce, theme="light", action=action,
                phase=phase, pageX=x / slider.SCALE, pageY=1200 / slider.SCALE, timestamp=timestamp,
                identifier=identifier, target=9)) + "\n"

        def bundle(prefix, delimiter, fields):
            return "".join(f"{prefix}{key}={value}\n" for key, value in fields.items()) + delimiter + "\n"

        with TemporaryDirectory() as tmp:
            output = Path(tmp)
            artifact = lambda suffix: output / f"{self.prefix}{suffix}"
            log = output / "capture.log"
            png = Image.new("RGB", slider.SIZE, "white")
            png.save(artifact("-before.png"))
            png.save(artifact(".png"))
            slider.atomic_json(artifact("-request.json"), geometry("request", 228.19))
            log.write_text(event("start", "down", 740, 1100 if fault == "late-start" else 1002), encoding="utf-8")
            status = lambda **fields: bundle(slider.STAGE_PREFIX, "INSTRUMENTATION_STATUS_CODE: 1", fields)
            raw = status(downAccepted=self.marker, downMs=1000, downReturnedMs=1002)
            stamp = 1024
            for index, move in enumerate(slider.DX):
                raw += status(moveContact=self.marker, moveMs=stamp, moveX=740 + move, moveY=1200)
                if index < len(slider.DX) - 1:
                    stamp += 24 if index < 7 else 32
            raw += status(endpointAccepted=self.marker, endpointMs=stamp)
            release = []
            recheck_calls = []
            marker_calls = []
            original_publish = slider.atomic_json
            original_window = slider.owned_window
            name = f"a {ACTIVITY}"
            owner = {"pid": 101, "window_id": 7, "name": name}

            def publish(path, payload):
                original_publish(path, payload)
                if payload.get("stage") == "endpoint":
                    original_publish(artifact("-held.json"),
                        dict(geometry("held", 270.476 if fault == "tick-89" else 273.524), endpointMs=stamp))
                if payload.get("stage") == "up":
                    original_publish(artifact("-released.json"), geometry("released", 273.524))

            def adb(*cmd, **kwargs):
                if recheck is not None and cmd == ("shell", "cat", slider.BOOT):
                    return self.boot
                if recheck is not None and cmd == ("shell", "dumpsys", "input"):
                    raise subprocess.CalledProcessError(255, cmd, output=b"other error" if recheck == "nonempty" else b"")
                if recheck is not None and cmd[:2] == ("shell", "-T"):
                    if "NSH_SLIDER_MARKER_CREATED" in cmd[-1]:
                        marker_calls.append(cmd[-1])
                        if recheck == "marker-denied":
                            raise subprocess.CalledProcessError(1, cmd, output=b"")
                        release.append(f"/data/user/0/{slider.PACKAGE}/files/{self.marker}")
                        with log.open("a", encoding="utf-8") as stream:
                            stream.write(event("end", "up", 862, 1605))
                        return "" if recheck == "marker-unconfirmed" else "NSH_SLIDER_MARKER_CREATED\n"
                    recheck_calls.append(cmd[-1])
                    if recheck == "terminal":
                        with artifact("-input.log").open("a", encoding="utf-8") as stream:
                            stream.write("INSTRUMENTATION_CODE: 0\n")
                    before, after = ("3.30", "3.35") if recheck == "late" else ("1.40", "1.45")
                    pid = 102 if recheck == "other-window" else 101
                    return (
                        f"NSH_SLIDER_UPTIME {before}\n"
                        "INPUT MANAGER (dumpsys input)\nInput Dispatcher State:\n"
                        f"  FocusedWindows:\n    displayId=0, name='{name}'\n"
                        f"      0: name={name}, id=7, displayId=0, frame=[0,0][1080,2400], globalScale=1, "
                        f"touchableRegion=[0,0][1080,2400], ownerPid={pid}, ownerUid=10123,\n"
                        "Input Manager Service (Java) State:\n  KeyboardLedController: 0 keyboard mic mute lights\n"
                        f"NSH_SLIDER_UPTIME {after}\n"
                    ).encode()
                if cmd[:2] == ("shell", "touch"):
                    release.append(cmd[-1])
                    with log.open("a", encoding="utf-8") as stream:
                        stream.write(event("end", "up", 862, 1605, 52 if fault == "wrong-up" else 51))
                return ""

            class Probe:
                ended = False

                def __init__(self, command, stdout, stderr):
                    if self_marker not in command:
                        raise AssertionError("Probe command lost its per-contact marker")
                    self.stream = stdout
                    self.stream.write(raw.encode())
                    self.stream.flush()

                def poll(self):
                    return 0 if self.ended else None

                def wait(self, timeout):
                    if fault != "no-terminal" and recheck != "terminal":
                        evidence = dict(release=self_marker, downMs=1000, downReturnedMs=1002,
                            releaseSeenMs=1330, upMs=1603, terminalReturnedMs=1607,
                            terminalAction=1 if release else 3, terminalX=862, terminalY=1200)
                        if fault == "wrong-final-down":
                            evidence["downReturnedMs"] = 1003
                        if fault == "duplicate-terminal":
                            self.stream.write(b"INSTRUMENTATION_RESULT: downMs=999\n")
                        self.stream.write(bundle(slider.RESULT_PREFIX,
                            f"INSTRUMENTATION_CODE: {-1 if release else 0}", evidence).encode())
                        self.stream.flush()
                    self.ended = True
                    return 0

            class App:
                def poll(self):
                    return 0 if fault == "exited-app" and artifact("-held.json").exists() else None

            class Lease:
                boot = self.boot
                owner = "1 2"
                pending = False
                latch = output / "outstanding.json"

                def verify(self):
                    pass

                def begin(self, nonce):
                    if f"slider-interior-{nonce}.release" != self_marker or self.pending:
                        raise AssertionError("Invalid or duplicate latch")
                    self.pending = True
                    original_publish(self.latch, {"boot": self.boot, "owner": self.owner, "nonce": nonce})

                def finish(self, nonce):
                    if not self.pending:
                        raise AssertionError("Cleared non-existent latch")
                    self.pending = False
                    self.latch.unlink()

            self_marker = self.marker
            owners = iter([owner, {"pid": 102} if fault == "wrong-owner" else owner, owner])

            def owned(device, boot, path):
                if recheck is not None and path == artifact("-focus-held.log"):
                    return original_window(device, boot, path)
                return next(owners)

            launcher_values = iter(("1 2", "9 9" if recheck == "other-launcher" else "1 2"))
            lease = Lease()
            with (patch.object(slider, "owned_window", side_effect=owned),
                  patch.object(slider, "launcher_owner", side_effect=lambda **_: next(launcher_values)),
                  patch.object(slider.subprocess, "Popen", Probe),
                  patch.object(slider, "atomic_json", side_effect=publish)):
                if fault or recheck not in (None, "same-window"):
                    expected_error = (subprocess.CalledProcessError if recheck in {"nonempty", "marker-denied"}
                                      else slider.Unverified)
                    with self.assertRaises(expected_error):
                        slider.capture_contact(adb, output, App(), log, lease, "light", self.nonce, ready_seconds=0.1)
                    self.assertEqual(bool(release), recheck == "marker-unconfirmed" or fault in {
                        "wrong-up", "no-terminal", "wrong-final-down", "duplicate-terminal",
                    })
                    self.assertEqual(lease.pending, recheck in {"terminal", "marker-unconfirmed"} or fault in {
                        "wrong-up", "no-terminal", "wrong-final-down", "duplicate-terminal",
                    })
                    self.assertFalse(artifact("-captured.json").exists())
                else:
                    result = slider.capture_contact(adb, output, App(), log, lease, "light", self.nonce, ready_seconds=0.1)
                    self.assertEqual(result["owner"], owner)
                    self.assertTrue(artifact("-captured.json").exists())
                    self.assertEqual(release, [f"/data/user/0/{slider.PACKAGE}/files/{self.marker}"])
                    self.assertFalse(lease.pending)

            if recheck is not None:
                first = artifact("-focus-held.raw.log")
                self.assertEqual(first.read_bytes(), b"other error" if recheck == "nonempty" else b"")
                self.assertEqual(json.loads(artifact("-focus-held.status.json").read_bytes())["returncode"], 255)
                self.assertEqual(len(recheck_calls), 0 if recheck == "nonempty" else 1)
                self.assertEqual(len(marker_calls), int(recheck in {"same-window", "marker-denied", "marker-unconfirmed"}))
                if recheck in {"marker-denied", "marker-unconfirmed"}:
                    self.assertEqual(json.loads(artifact("-unverified.json").read_bytes())["stage"], "release unconfirmed")
                if marker_calls:
                    self.assertIn("set -C", marker_calls[0])
                    self.assertIn("/proc/uptime", marker_calls[0])
                if recheck_calls:
                    command = recheck_calls[0]
                    self.assertEqual(command.count("/proc/uptime"), 2)
                    remote = f"/data/user/0/{slider.PACKAGE}/files/{self.marker}"
                    self.assertEqual(command.count(f"! -e {remote}"), 2)
                    self.assertEqual(command.count(f"! -L {remote}"), 2)
                    self.assertNotIn("touch", command)
                    self.assertTrue(artifact("-focus-held-recheck.raw.log").is_file())

    def test_held_empty_transport_failure_rechecks_same_window_once(self):
        self.run_contact(recheck="same-window")

    def test_held_recheck_cannot_release_late_terminal_or_foreign_contact(self):
        for reason in ("late", "terminal", "other-window", "other-launcher"):
            with self.subTest(reason=reason):
                self.run_contact(recheck=reason)

    def test_rechecked_marker_is_attempted_only_once_and_requires_receipt(self):
        for reason in ("marker-denied", "marker-unconfirmed"):
            with self.subTest(reason=reason):
                self.run_contact(recheck=reason)

    def test_nonempty_held_transport_failure_cannot_recheck(self):
        self.run_contact(recheck="nonempty")

    def test_full_contact(self):
        self.run_contact()

    def test_tick_89_cannot_release(self):
        self.run_contact("tick-89")

    def test_other_window_cannot_release(self):
        self.run_contact("wrong-owner")

    def test_other_native_up_cannot_pass(self):
        self.run_contact("wrong-up")

    def test_missing_termination_quarantines_boot(self):
        self.run_contact("no-terminal")

    def test_live_down_must_own_fixture_start(self):
        self.run_contact("late-start")

    def test_host_child_must_be_alive_at_marker_write(self):
        self.run_contact("exited-app")

    def test_final_must_echo_live_down(self):
        self.run_contact("wrong-final-down")

    def test_duplicate_terminal_field_quarantines_boot(self):
        self.run_contact("duplicate-terminal")


class HeldMarkerTest(TestCase):
    def test_guest_guard_refuses_changed_lease_and_late_or_existing_marker(self):
        cases = (
            ("same guest before cutoff", "boot-id", 0, 35, "3.29", False, True),
            ("centiseconds at cutoff", "boot-id", 0, 35, "3.30", False, False),
            ("leading zero fraction", "boot-id", 0, 35, "3.08", False, True),
            ("after cutoff", "boot-id", 0, 35, "4.00", False, False),
            ("wrong boot", "foreign", 0, 35, "3.15", False, False),
            ("nonroot shell", "boot-id", 2000, 35, "3.15", False, False),
            ("wrong API", "boot-id", 0, 34, "3.15", False, False),
            ("malformed uptime", "boot-id", 0, 35, "3.1.5", False, False),
            ("existing marker", "boot-id", 0, 35, "3.15", True, False),
        )
        for label, boot, uid, api, uptime, existing, allowed in cases:
            with self.subTest(label=label), TemporaryDirectory() as folder:
                root = Path(folder)
                boot_file, uptime_file, marker = (root / kind for kind in ("boot", "uptime", "marker"))
                boot_file.write_text(boot + "\n")
                uptime_file.write_text(uptime + " 1.00\n")
                if existing:
                    marker.write_bytes(b"do not replace")
                calls = []

                def adb(*args, timeout):
                    self.assertEqual(args[:2], ("shell", "-T"))
                    calls.append(args[-1])
                    command = args[-1].replace(slider.BOOT, quote(str(boot_file))).replace("/proc/uptime", quote(str(uptime_file)))
                    setup = f"id() {{ echo {uid}; }}\ngetprop() {{ echo {api}; }}\n"
                    return subprocess.check_output(["sh", "-c", setup + command], timeout=timeout, text=True)

                lease = SimpleNamespace(boot="boot-id")
                if allowed:
                    slider.release_rechecked_contact(adb, lease, str(marker), 1000, 0.5)
                    self.assertEqual(marker.read_bytes(), b"")
                else:
                    with self.assertRaises(subprocess.CalledProcessError):
                        slider.release_rechecked_contact(adb, lease, str(marker), 1000, 0.5)
                    self.assertEqual(marker.exists(), existing)
                    if existing:
                        self.assertEqual(marker.read_bytes(), b"do not replace")
                self.assertEqual(len(calls), 1)


class ManagedBootTest(TestCase):
    boot = "b0000000-0000-0000-0000-000000000000"

    def adb(self, *arguments):
        return {("shell", "id", "-u"): "0", ("shell", "cat", slider.BOOT): self.boot,
                ("shell", "getprop", "ro.build.version.sdk"): "35"}[arguments]

    def test_exclusive_and_quarantine_live_under_launcher_temp(self):
        with TemporaryDirectory() as runner, patch.dict(os.environ, RUNNER_TEMP=runner), patch.object(slider, "launcher_owner", return_value="123 456"):
            with slider.managed_boot(self.adb, self.boot) as lease:
                self.assertTrue(lease.latch.is_relative_to(Path(runner)))
                with self.assertRaisesRegex(slider.Unverified, "already owns"):
                    with slider.managed_boot(self.adb, self.boot):
                        self.fail("Concurrent capture acquired same boot")
                lease.begin("a" * 32)
                self.assertTrue(lease.latch.is_file())
                with self.assertRaises(slider.Unverified):
                    lease.finish("b" * 32)
            with TemporaryDirectory() as unrelated_output:
                self.assertTrue(Path(unrelated_output).is_dir())
                with self.assertRaisesRegex(slider.Unverified, "pending or quarantined"):
                    with slider.managed_boot(self.adb, self.boot):
                        self.fail("Independent output location bypassed quarantine")

    def test_api_mismatch_and_owner_replacement(self):
        with TemporaryDirectory() as runner, patch.dict(os.environ, RUNNER_TEMP=runner), patch.object(slider, "launcher_owner", return_value="123 456"):
            def wrong_api(*args):
                return "34" if args[-1] == "ro.build.version.sdk" else self.adb(*args)
            with self.assertRaisesRegex(slider.Unverified, "API 35"):
                with slider.managed_boot(wrong_api, self.boot):
                    self.fail("An unexpected Android API reached the capture")
            with slider.managed_boot(self.adb, self.boot) as lease:
                with patch.object(slider, "launcher_owner", return_value="123 457"):
                    with self.assertRaisesRegex(slider.Unverified, "launcher"):
                        lease.verify()
