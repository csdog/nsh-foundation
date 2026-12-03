from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from android_host_webm_probe import (
    analyze, BOOT_PATH, GEOMETRY, HOME, luma_deltas, PNG_HEADER, probe, renderer_receipt, SETTINGS,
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
                              "vulkan_mode_selected:lavapipe gles_mode_selected:llvmpipe")
                .replace("'swiftshader'", "'lavapipe'").replace("SwiftShader Device (Subzero)", "llvmpipe (LLVM)")
                .replace("Google SwiftShader", "Mesa llvmpipe"))
        self.assertIn("llvmpipe", renderer_receipt(mesa, "lavapipe")["gles"])
        with self.assertRaises(ValueError):
            renderer_receipt(mesa.replace("1080x2400", "660x1466"), "lavapipe")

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
