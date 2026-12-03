from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from android_host_webm_probe import (
    analyze, BOOT_PATH, GEOMETRY, HOME, luma_deltas, owned_setup_paths, PNG_HEADER, probe, renderer_receipt,
    SDK_SETUP, SETTINGS, skip_sdk_setup,
)
from android_input_snapshot import MANAGED


BOOT = b"00000000-0000-4000-8000-000000000001\n"
PNG = PNG_HEADER + struct.pack(">II", *GEOMETRY)


class AndroidHostWebmProbeTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.output = Path(temp.name) / "host-webm"
        self.calls = []
        self.warm = (0, b"Status: ok\nActivity: com.android.settings/.Settings\n", b"")
        self.settings = (0, b"Starting: stock settings\n", b"")
        self.focus = iter((SETTINGS, HOME, SETTINGS))
        self.stop = (0, b"OK\r\n", b"")
        self.geometry = GEOMETRY

    def invoke(self):
        def subprocess_run(command, *, cwd, capture_output, timeout):
            self.assertEqual(cwd, self.output)
            self.assertEqual(list(command[:3]), MANAGED)
            args = tuple(command[3:])
            self.calls.append(args)
            if args[:3] == ("emu", "screenrecord", "start"):
                self.assertEqual(args[3:], ("--size", "1080x2400", "--fps", "60", "--time-limit", "12",
                                            str(self.output / "original.webm")))
                response = (0, b"OK\r\n", b"")
            elif args == ("exec-out", "screencap", "-p"):
                response = (0, PNG_HEADER + struct.pack(">II", *self.geometry) + bytes([len(self.calls)]), b"")
            elif args == ("shell", "-T", "dumpsys", "-T", "1200", "window", "displays"):
                package = next(self.focus)
                response = (0, f"  mCurrentFocus=Window{{abcdef u0 {package}/.Activity}}\n".encode(), b"")
            else:
                response = {
                    ("emu", "avd", "name"): (0, b"nsh-baseline\r\nOK\r\n", b""),
                    ("shell", "getprop", "ro.build.version.sdk"): (0, b"35\n", b""),
                    ("shell", "cat", BOOT_PATH): (0, BOOT, b""),
                    ("emu", "help", "screenrecord", "start"): (0, b"--size --fps --time-limit .webm\r\nOK\r\n", b""),
                    ("shell", "input", "keyevent", "KEYCODE_HOME"): (0, b"", b""),
                    ("shell", "am", "start", "-W", "-a", "android.settings.SETTINGS", "-p", SETTINGS): self.warm,
                    ("shell", "am", "start", "-a", "android.settings.SETTINGS", "-p", SETTINGS): self.settings,
                    ("emu", "screenrecord", "stop"): self.stop,
                }[args]
            if isinstance(response, subprocess.TimeoutExpired):
                raise response
            return subprocess.CompletedProcess(command, *response)

        with (patch("android_host_webm_probe.subprocess.run", side_effect=subprocess_run),
              patch("android_host_webm_probe.managed_process", return_value={"pid": 125}),
              patch("android_host_webm_probe.time.sleep"),
              patch("android_host_webm_probe.analyze", return_value={"substantial_changes": 1})):
            return probe(self.output, self.output / "unused.pid", "test-source")

    def test_console_start_and_stop_bracket_stock_settings(self):
        receipt = self.invoke()
        self.assertEqual(receipt["status"], "host-webm-capability-verified")
        self.assertLess(self.calls.index(("shell", "input", "keyevent", "KEYCODE_HOME")),
                        next(i for i, args in enumerate(self.calls) if args[:3] == ("emu", "screenrecord", "start")))
        start = next(i for i, args in enumerate(self.calls) if args[:3] == ("emu", "screenrecord", "start"))
        warm = self.calls.index(("shell", "am", "start", "-W", "-a", "android.settings.SETTINGS", "-p", SETTINGS))
        trigger = self.calls.index(("shell", "am", "start", "-a", "android.settings.SETTINGS", "-p", SETTINGS))
        self.assertLess(warm, start)
        self.assertLess(start, trigger)
        self.assertEqual(self.calls[-3], ("emu", "screenrecord", "stop"))
        self.assertTrue((self.output / "before.png").read_bytes().startswith(PNG))
        self.assertNotEqual(receipt["after_png_sha256"], receipt["before_png_sha256"])

    def test_activity_timeout_keeps_video_evidence_and_original_failure(self):
        self.settings = subprocess.TimeoutExpired("adb shell am start", 5, b"Starting: stock settings\n", b"")
        receipt = self.invoke()
        self.assertEqual(receipt["status"], "unverified")
        self.assertEqual(receipt["reason"], receipt["activity_failure"])
        self.assertIn("settings failed or timed out", receipt["reason"])
        self.assertTrue(receipt["finalization_confirmed"])
        self.assertEqual(receipt["video"], {"substantial_changes": 1})
        self.assertEqual(self.calls[-3], ("emu", "screenrecord", "stop"))
        self.assertEqual((self.output / "settings.stdout").read_bytes(), b"Starting: stock settings\n")

    def test_already_stopped_is_not_an_explicit_finalization_receipt(self):
        self.stop = (0, b"OK: recording is already stopped.\r\nOK\r\n", b"")
        receipt = self.invoke()
        self.assertEqual(receipt["status"], "unverified")
        self.assertNotIn("video", receipt)

    def test_unfocused_settings_keeps_capture_unverified(self):
        self.focus = iter((SETTINGS, HOME, HOME))
        receipt = self.invoke()
        self.assertEqual(receipt["status"], "unverified")
        self.assertTrue(receipt["finalization_confirmed"])
        self.assertIn("after-focus", receipt["reason"])
        self.assertIn("video", receipt)

    def test_renderer_receipt_rejects_silent_fallback(self):
        stock = """Android emulator version 37.3.10.0 (build_id 16970787)
Graphics backend: gfxstream
vulkan_mode_selected:swiftshader gles_mode_selected:swiftshader
ICD set to 'swiftshader', using Swiftshader ICD
Setting ICD filenames for the loader = /sdk/emulator/lib64/vulkan/vk_swiftshader_icd.json
Selecting Vulkan device: SwiftShader Device (Subzero), Version: 1.3.0
Graphics Adapter Vendor Google (Google Inc.)
Graphics Adapter Android Emulator OpenGL ES Translator (Google SwiftShader)
Graphics API Version OpenGL ES 3.0
Setting display: 0 configuration to: 1080x2400, dpi: 420x420
"""
        self.assertIn("Subzero", renderer_receipt(stock, "swiftshader_indirect")["vulkan"])
        with self.assertRaises(ValueError):
            renderer_receipt(stock, "lavapipe")
        mesa = (stock.replace("vulkan_mode_selected:swiftshader gles_mode_selected:swiftshader",
                              "vulkan_mode_selected:lavapipe gles_mode_selected:swangle")
                .replace("'swiftshader'", "'lavapipe'").replace("vk_swiftshader_icd.json", "lvp_icd.json")
                .replace("SwiftShader Device (Subzero), Version: 1.3.0", "llvmpipe (LLVM 21.1.8, 256 bits), Version: 1.4.363")
                .replace("Google SwiftShader",
                         "ANGLE (Google, Vulkan 1.2.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver-5.0.0)"))
        receipt = renderer_receipt(mesa, "lavapipe")
        self.assertEqual(receipt["vulkan_mode"], "lavapipe")
        self.assertEqual(receipt["gles_mode"], "swangle")
        self.assertIn("SwiftShader", receipt["gles"])
        for broken in (
            mesa.replace("1080x2400", "660x1466"),
            mesa.replace("lvp_icd.json", "vk_swiftshader_icd.json"),
            mesa.replace("llvmpipe (LLVM 21.1.8, 256 bits)", "SwiftShader Device (Subzero)"),
            mesa.replace("SwiftShader driver-5.0.0", "LLVMpipe driver"),
        ):
            with self.subTest(log=broken), self.assertRaises(ValueError):
                renderer_receipt(broken, "lavapipe")

    def test_ffmpeg_luma_rows_accept_scientific_notation_and_reject_invalid_values(self):
        self.assertEqual(luma_deltas("frame:0 pts:0\nlavfi.signalstats.YDIF=3.9e-06\n"
                                     "frame:1 pts:17\nlavfi.signalstats.YDIF=1.25\n"), [3.9e-06, 1.25])
        for value in ("nan", "inf", "-1e-3", "bad", ""):
            with self.subTest(value=value), self.assertRaises(ValueError):
                luma_deltas(f"lavfi.signalstats.YDIF={value}\n")

    def test_wrong_display_geometry_never_starts(self):
        self.geometry = (660, 1466)
        self.assertEqual(self.invoke()["status"], "unverified")
        self.assertFalse(any(args[:3] == ("emu", "screenrecord", "start") for args in self.calls))


class AndroidOwnedSetupTest(unittest.TestCase):
    def test_package_skip_is_exactly_scoped_and_confirmed_by_independent_query(self):
        package = f"package:{SDK_SETUP}\n".encode()
        scheduled = [
            (("setup-shell-uid", "shell", "-T", "id", "-u"), b"2000\n"),
            (("setup-system-package", "shell", "-T", "cmd", "package", "list", "packages",
              "-s", "--user", "0", SDK_SETUP), package),
            (("setup-disable", "shell", "-T", "pm", "disable-user", "--user", "0", SDK_SETUP),
             f"Package {SDK_SETUP} new state: disabled-user\n".encode()),
            (("setup-disabled-package", "shell", "-T", "cmd", "package", "list", "packages",
              "-s", "--user", "0", "-d", SDK_SETUP), package),
        ]
        for keep, bad in ((4, None), (1, b"0\n"), (2, b""), (3, b"enabled\n"), (4, b"")):
            with self.subTest(keep=keep, bad=bad):
                invoked = []
                def adb(*args):
                    index = len(invoked)
                    self.assertEqual(args, scheduled[index][0])
                    invoked.append(args)
                    return bad if bad is not None and index + 1 == keep else scheduled[index][1]
                if bad is None:
                    skip_sdk_setup(adb)
                else:
                    with self.assertRaises(ValueError):
                        skip_sdk_setup(adb)
                self.assertEqual(len(invoked), keep)

    def test_workflow_paths_guard_disposable_avd(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            env = {"RUNNER_TEMP": temp, "ANDROID_AVD_HOME": str(root / "nsh-avd"), "GITHUB_ACTIONS": "true"}
            with patch.dict("os.environ", env):
                owned_setup_paths(root / "nsh-emulator.pid", root / "nsh-emulator.log")
                with self.assertRaises(ValueError):
                    owned_setup_paths(root / "other.pid", root / "nsh-emulator.log")
            with patch.dict("os.environ", dict(env, GITHUB_ACTIONS="false")), self.assertRaises(ValueError):
                owned_setup_paths(root / "nsh-emulator.pid", root / "nsh-emulator.log")


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg tools required")
class AndroidHostWebmAnalysisTest(unittest.TestCase):
    def test_original_full_size_pts_and_repeats_are_preserved(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            original = folder / "original.webm"
            result = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=black:s=1080x2400:r=10:d=0.4",
                                     "-f", "lavfi", "-i", "color=white:s=1080x2400:r=10:d=0.4",
                                     "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0",
                                     "-c:v", "libvpx-vp9", "-deadline", "realtime", str(original)],
                                    capture_output=True, timeout=15)
            if "Unknown encoder" in result.stderr.decode():
                self.skipTest("FFmpeg lacks the local synthetic VP9 fixture encoder")
            result.check_returncode()
            raw = original.read_bytes()

            def run(_name, *args, **options):
                return subprocess.check_output(args, cwd=folder, **options)

            fields = analyze(folder, run)
            self.assertEqual(original.read_bytes(), raw)
            self.assertEqual(fields["frames"], 8)
            self.assertEqual(fields["exact_repeats"], 6)
            self.assertEqual(fields["substantial_changes"], 1)
            self.assertEqual(fields["largest_pts_gap_ms"], 100)
            self.assertEqual(fields["median_pts_gap_ms"], 100)
            self.assertTrue((folder / "frames.csv").read_text().endswith(",exact-repeat\n"))


if __name__ == "__main__":
    unittest.main()
