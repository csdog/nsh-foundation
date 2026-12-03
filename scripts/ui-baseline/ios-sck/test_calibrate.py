import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from PIL import Image, ImageDraw

from threading import Event

from calibrate import calibration_page, canvas_grid, cleanup_device, owned_device, RUNTIME, DEVICE_TYPE, RunBudget
from preflight import inspect


class CalibrationWorkflow(unittest.TestCase):
    def test_loopback_leaves_page_idle_until_granted_exact_release(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            with calibration_page(folder, "123456ab") as (url, ready, release, receipt):
                address = urlsplit(url)
                root = f"{address.scheme}://{address.netloc}"
                self.assertIn(b"32-frame calibration", urlopen(url, timeout=2).read())
                with self.assertRaises(HTTPError):
                    urlopen(root + "/release?run=other", timeout=2)
                self.assertFalse(ready.is_set())
                release_url = root + "/release?run=123456ab"
                receipt_url = root + "/receipt?run=123456ab"
                self.assertEqual(urlopen(release_url, timeout=2).status, 204)
                self.assertTrue(ready.is_set())
                with self.assertRaises(HTTPError):
                    urlopen(Request(receipt_url, b"test"), timeout=2)
                release.set()
                self.assertEqual(urlopen(release_url, timeout=2).status, 200)
                self.assertEqual(urlopen(Request(receipt_url, b"first-original"), timeout=2).status, 200)
                self.assertTrue(receipt.is_set())
                with self.assertRaises(HTTPError):
                    urlopen(Request(receipt_url, b"second"), timeout=2)
                self.assertEqual((folder / "guest-callbacks.json").read_bytes(), b"first-original")

    def test_guide_reads_full_pixels_and_rejects_transparency(self):
        image = Image.new("RGBA", (400, 180), (51, 51, 51, 255))
        draw = ImageDraw.Draw(image)
        draw.rectangle((25, 15, 356, 146), fill=(235, 12, 237, 255))
        draw.rectangle((31, 21, 350, 140), fill=(0, 0, 0, 255))
        self.assertEqual(canvas_grid(image), (31, 21, 320, 120))
        draw.rectangle((25, 15, 356, 146), fill=(235, 12, 237, 0))
        with self.assertRaisesRegex(RuntimeError, "no opaque"):
            canvas_grid(image)

    def test_only_owned_uuid_name_device_and_home(self):
        udid, name = "01234567-0123-0123-0123-0123456789AB", "NSH SCK Calibration 123456ab"
        data = Path.home().resolve() / "Library/Developer/CoreSimulator/Devices" / udid / "data"
        device = dict(udid=udid, name=name, deviceTypeIdentifier=DEVICE_TYPE, dataPath=str(data),
                      isAvailable=True, state="Booted")
        other = dict(device, udid="another", name="another", state="Booted")
        with patch("calibrate.simctl", return_value=json.dumps({"devices": {RUNTIME: [device]}})):
            self.assertEqual(owned_device(RunBudget(Event()), Path("."), "test", udid, name), device)
        for records in ([device, other], [dict(device, deviceTypeIdentifier="other")],
                        [dict(device, dataPath="/tmp/wrong")], [dict(device, name="other")]):
            with patch("calibrate.simctl", return_value=json.dumps({"devices": {RUNTIME: records}})):
                with self.assertRaises(RuntimeError):
                    owned_device(RunBudget(Event()), Path("."), "test", udid, name)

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

    def test_cleanup_rechecks_booting_device_even_after_cancel(self):
        cancelled = Event()
        budget = RunBudget(cancelled)
        cancelled.set()
        with self.assertRaisesRegex(RuntimeError, "cancelled"):
            budget.check()
        budget.begin_cleanup()
        name = "NSH SCK Calibration 123456ab"
        udid = "01234567-0123-0123-0123-0123456789AB"
        devices = [{"state": "Booting"}, {"state": "Shutting Down"}, {"state": "Shutdown"}]
        calls = []
        with patch("calibrate.owned_device", side_effect=devices) as owned, (
            patch("calibrate.simctl", side_effect=lambda _, __, ___, args, seconds: (calls.append(args) or '{"devices":{}}'))
        ), patch("calibrate.sleep"):
            cleanup_device(budget, Path("."), udid, name)
        self.assertEqual(calls, [["shutdown", udid], ["delete", udid], ["list", "-j", "devices"]])
        self.assertTrue(all(call.kwargs == {"exclusive": False} for call in owned.call_args_list))

    def test_gui_termination_uses_owned_child_handle(self):
        from unittest.mock import Mock
        from calibrate import stop
        process = Mock()
        process.poll.return_value = None
        with patch("calibrate.os.killpg") as group_signal:
            stop(process, group=False)
        process.send_signal.assert_called_once()
        group_signal.assert_not_called()


if __name__ == "__main__":
    unittest.main()
