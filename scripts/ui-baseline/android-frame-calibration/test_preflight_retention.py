"""Exercise the checked preflight and sidecar with a fake local transport."""
from contextlib import nullcontext, redirect_stderr
from hashlib import sha256
import importlib.util
from io import StringIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from rendezvous import FRAME_BYTES, HEIGHT, WIDTH, Rendezvous, prepare


CHECKED_PREFLIGHT = os.environ.get("NSH_CHECKED_PREFLIGHT")
HERE = Path(__file__).parent


class ImageFormat:
    RGB888 = 2

    def __init__(self, *, format, display):
        self.format = format
        self.display = display


def fake_transport(frames, cancel):
    stream = Mock()
    stream.__iter__ = Mock(return_value=iter(frames))
    stream.cancel = cancel
    open_stream = Mock(return_value=stream)
    channel = Mock(return_value=nullcontext(object()))
    grpc = SimpleNamespace(
        local_channel_credentials=Mock(),
        access_token_call_credentials=Mock(),
        composite_channel_credentials=Mock(),
        LocalConnectionType=SimpleNamespace(LOCAL_TCP=1),
        secure_channel=channel,
        channel_ready_future=Mock(return_value=SimpleNamespace(result=Mock())),
        FutureTimeoutError=type("Timeout", (Exception,), {}),
        RpcError=type("RpcError", (Exception,), {}),
    )
    modules = {
        "grpc": grpc,
        "aemu": SimpleNamespace(),
        "aemu.proto": SimpleNamespace(),
        "aemu.proto.emulator_controller_pb2": SimpleNamespace(DESCRIPTOR=object(), ImageFormat=ImageFormat),
        "aemu.proto.emulator_controller_pb2_grpc": SimpleNamespace(
            EmulatorControllerStub=Mock(return_value=SimpleNamespace(streamScreenshot=open_stream))
        ),
    }
    return modules, channel, open_stream


class FakeIdentityLease:
    serial = "emulator-5554"
    boot = "38cbc08c-dcbb-4427-a8a3-649ece29eebc"

    def __init__(self):
        self.run = Mock(side_effect=self.guest)
        self.verify = Mock()

    def guest(self, argv, *, timeout, input):
        if argv == ("emu", "avd", "name"):
            data = b"nsh-baseline\nOK\n"
        elif argv[0] == "shell" and len(argv) == 2 and "ro.build.fingerprint" in argv[1]:
            data = f"{self.boot}\n35\n1\nmanaged-api35-fingerprint\n".encode()
        else:
            raise AssertionError(f"Unexpected probe on nondefault lease: {argv}")
        return subprocess.CompletedProcess(argv, 0, data, b"")


@unittest.skipUnless(CHECKED_PREFLIGHT, "set NSH_CHECKED_PREFLIGHT to the original checked preflight")
class RetentionTest(unittest.TestCase):
    def load_checked(self, path):
        original = Path(CHECKED_PREFLIGHT)
        self.assertEqual(sha256(original.read_bytes()).hexdigest(),
                         "7d20c61377dc03430b5af898c4b818947c802ac09df83364d624c3bba23ce07c")
        shutil.copyfile(original, path / "preflight.py")
        subprocess.run(["patch", "-p1", "-i", str(HERE / "preflight-rendezvous.patch")],
                       cwd=path, check=True, capture_output=True)
        spec = importlib.util.spec_from_file_location("checked_preflight", path / "preflight.py")
        preflight = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(preflight)
        return preflight

    def run_scenario(self, scratch, *, owner_changes=False, invalid_stamp=False, leased=False):
        path = Path(scratch)
        preflight = self.load_checked(path)

        project = path / "control"
        output = path / "originals"
        nonce = prepare(project)
        pixels = [b"a" * FRAME_BYTES, b"b" * FRAME_BYTES]
        format = SimpleNamespace(width=WIDTH, height=HEIGHT, format=2, display=0,
                                 transport=SimpleNamespace(channel=0))
        frames = [
            SimpleNamespace(seq=idx, timestampUs=0 if idx == 1 and invalid_stamp else 100 + idx,
                            format=format, image=image)
            for idx, image in enumerate(pixels)
        ]
        owner = {"pid": 101, "boot": "original-boot"}
        checked_twice = [owner, owner | {"boot": "changed"} if owner_changes else owner]
        cancel = Mock()
        modules, channel, rpc = fake_transport(frames, cancel)
        argv = ["preflight.py", "--owner-script", str(path / "owner"), "--manifest", str(path / "manifest"),
                "--authorized-capture-output", str(output), "--calibration-project", str(project),
                "--calibration-nonce", nonce, "--stock-proto", str(path / "proto")]
        if leased:
            lease = FakeIdentityLease()
            argv += ["--trace-output", str(path / "trace")]
            owner = {"pid": os.getpid(), "launcher_start_ticks": 123, "boot": lease.boot,
                     "fingerprint": "managed-api35-fingerprint"}
            identity_mock = patch.object(preflight, "identity", wraps=preflight.identity)
            ambient_binary = patch.object(preflight.shutil, "which", side_effect=AssertionError("ambient ADB lookup"))
        else:
            lease = None
            identity_mock = patch.object(preflight, "identity", side_effect=checked_twice)
            ambient_binary = patch.object(preflight.shutil, "which", return_value="adb")

        def owner_only(*args):
            if args != ("bash", str(path / "owner"), "--owner"):
                raise AssertionError(f"Ambient command used by leased capture: {args}")
            return f"{os.getpid()} 123"

        trace = Mock(finished=True, **{"finish.return_value": True})
        with patch.dict(sys.modules, modules), patch.object(sys, "argv", argv), redirect_stderr(StringIO()):
            with ambient_binary, patch.object(preflight, "run", side_effect=owner_only) as host_command, patch.object(
                preflight.shutil, "disk_usage", return_value=SimpleNamespace(free=2_000_000_000)
            ), identity_mock as identity, patch("trace_capture.TraceCapture", return_value=trace) as trace_capture, patch.object(
                preflight, "manifest", return_value={"grpc.token": "example-local-test-token"}
            ), patch.object(preflight, "endpoint", return_value="127.0.0.1:12345"), patch(
                "rendezvous.verify_stock_proto"
            ), patch.object(Rendezvous, "wait_ready"), patch.object(
                Rendezvous, "frame", autospec=True, side_effect=ValueError("late rendezvous")
            ) as coordination:
                with self.assertRaises(SystemExit) as failed:
                    preflight.main(trace_lease=lease)
        self.assertEqual(failed.exception.code, 2)
        if leased:
            self.assertEqual(host_command.call_count, 2)
            self.assertEqual(lease.run.call_count, 4)
            self.assertEqual(lease.verify.call_count, 2)
            for invocation in lease.verify.call_args_list:
                self.assertEqual(invocation.args, (owner,))
            trace_capture.assert_called_once_with(path / "trace", lease, owner, nonce)
        self.assertEqual(identity.call_count, 1 if invalid_stamp else 2)
        coordination.assert_called_once()
        channel.assert_called_once()
        rpc.assert_called_once()
        self.assertEqual(rpc.call_args.kwargs, {"timeout": 1.2})
        cancel.assert_called_once()
        if owner_changes or invalid_stamp:
            self.assertFalse(output.exists())
            return

        receipt = json.loads((output / "receipt.json").read_text())
        self.assertEqual([sample["seq"] for sample in receipt["samples"]], [0, 1])
        for sample, image in zip(receipt["samples"], pixels, strict=True):
            self.assertEqual((output / sample["file"]).read_bytes(), image)
            self.assertEqual(sample["sha256"], sha256(image).hexdigest())
        self.assertEqual(json.loads((output / "rendezvous.json").read_text())["failure"],
                         {"stage": "frame", "reason": "late rendezvous"})

    def test_sidecar_failure_retains_all_validated_originals(self):
        with tempfile.TemporaryDirectory() as scratch:
            self.run_scenario(scratch)

    def test_invalid_raw_stamp_or_changed_owner_still_rejects_archive(self):
        for overrides in ({"invalid_stamp": True}, {"owner_changes": True}):
            with self.subTest(overrides=overrides), tempfile.TemporaryDirectory() as scratch:
                self.run_scenario(scratch, **overrides)

    def test_leased_trace_uses_nondefault_adb_for_both_original_identity_checks(self):
        with tempfile.TemporaryDirectory() as scratch:
            self.run_scenario(scratch, leased=True)
