"""Focused archive-structure and bounded-decoder checks for the offline verifier."""

from io import BytesIO
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess
import sys
import unittest
from unittest.mock import patch
import warnings
from xml.etree import ElementTree
from zipfile import ZIP_DEFLATED, ZipFile
from zlib import crc32

from PIL import Image

from android_drawer_input_trace import ACTIVITY, Window
import verify_android_drawer_cancel as verifier


SOURCE = "0" * 40
SESSION = "drawer-cancel-probe/run-test"
COUNTERS = {"tests": "3", "failures": "0", "errors": "0", "skipped": "0"}


def packed(entries):
    output = BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for name, data in entries:
            archive.writestr(name, data)
    return output


def native_junit():
    root = ElementTree.Element("testsuites", COUNTERS)
    suite = ElementTree.SubElement(root, "testsuite", COUNTERS)
    for name in verifier.TRIALS:
        ElementTree.SubElement(suite, "testcase", {"name": f"{name}-light-motion"})
    return root


class VerifyDrawerCancelTest(unittest.TestCase):
    def test_late_window_uses_original_activity_and_both_clock_brackets(self):
        drawer = Window(f"a {ACTIVITY}", 141, 301, 10)
        activity = Window(f"b {ACTIVITY}", 131, 301, 10)
        restart = Window(f"c {ACTIVITY}", 131, 302, 10)
        renamed = Window(f"d {ACTIVITY}", 141, 301, 10)
        foreign_id = Window("renamed foreign window", 141, 400, 11)
        foreign = Window("unrelated foreign window", 142, 400, 11)
        files = {"settled.png": b"original PNG", "gesture.mp4": b"original video"}

        def window_dump(focused, windows):
            snapshot = "  FocusedWindows: <none>\n" if focused is None else (
                f"  FocusedWindows:\n    displayId=0, name='{focused.name}'\n")
            snapshot += "  Display: 0\n    logicalSize=1080x2400\n    Windows:\n"
            for index, window in enumerate(windows):
                snapshot += (f"      {index}: name={window.name}, id={window.window_id}, displayId=0, inputConfig=0x0, "
                             f"ownerPid={window.pid}, ownerUid={window.uid},\n"
                             "    transform (ROT_0) (IDENTITY)\n")
            return snapshot

        def check(focused=activity, windows=(activity,), mode="up", terminal=10_999_999_999,
                  start=5_000_000_000, source=SOURCE, hash_value=None, history=None, current=True):
            snapshot = "NSH_DRAWER_WINDOW_BEGIN 11.00 234.56\nInput Reader State:\n"
            if current:
                snapshot += "\nInput Dispatcher State:\n" + window_dump(focused, windows)
            if history is not None:
                snapshot += "\nInput Dispatcher State at time of last ANR:\n" + window_dump(*history)
            snapshot = (snapshot + "NSH_DRAWER_WINDOW_END 11.42 234.56\n").encode()
            case = {key: name for name, key in verifier.TRIALS.items()}[mode]
            recorder = json.dumps({
                "remote_path": f"/sdcard/nsh-baseline-756-{case}.mp4",
                "recorder_exit_status": 0, "failures": [], "original_mp4_bytes": len(files["gesture.mp4"]),
                "host_settled_observed_monotonic_ns": 1_000_000_000,
                "host_sigint_requested_monotonic_ns": 4_000_000_000,
                "host_archive_deadline_monotonic_s": 27,
            }).encode()
            receipt = json.dumps({
                "source": source, "session": "run-test", "case": case, "runner_pid": 756,
                "settled_png_sha256": hash_value or sha256(files["settled.png"]).hexdigest(),
                "snapshot_sha256": sha256(snapshot).hexdigest(), "recorder_sha256": sha256(recorder).hexdigest(),
                "host_capture_monotonic_ns": [start, 5_420_000_000],
            }).encode()
            return verifier.verify_settled_window(
                files, dict(zip(verifier.SETTLED_WINDOW_FILES, (snapshot, receipt, recorder))),
                SOURCE, "run-test", case, mode, drawer, [drawer, activity], {"acknowledged_boot_ns": terminal},
            )

        self.assertEqual(check(windows=(activity, foreign))["window"]["window_id"], 131)
        self.assertEqual(check()["device_boottime_bounds_ns"], [11_000_000_000, 11_430_000_000])
        for mode in ("cancel", "no-move"):
            self.assertEqual(check(drawer, (drawer, activity), mode)["window"]["window_id"], 141)
            with self.assertRaisesRegex(ValueError, "same focused Drawer window"):
                check(mode=mode)
        for focused, remaining in ((restart, (restart,)), (activity, (activity, drawer)),
                                   (activity, (activity, renamed)), (activity, (activity, foreign_id))):
            with self.assertRaisesRegex(ValueError, "retire the original Drawer"):
                check(focused, remaining)
        self.assertEqual(check(history=(drawer, (drawer, activity)))["window"]["window_id"], 131)
        with self.assertRaisesRegex(ValueError, "retire the original Drawer"):
            check(windows=(activity, foreign_id), history=(activity, (activity,)))
        with self.assertRaisesRegex(ValueError, "current InputDispatcher state"):
            check(current=False, history=(activity, (activity,)))
        with self.assertRaisesRegex(ValueError, "exactly one focused"):
            check(focused=None, history=(activity, (activity,)))
        with self.assertRaisesRegex(ValueError, "terminal receipt"):
            check(terminal=11_000_000_000)
        with self.assertRaisesRegex(ValueError, "owned host archive interval"):
            check(start=3_000_000_000)
        for mismatch in ({"source": "a" * 40}, {"hash_value": "0" * 64}):
            with self.assertRaisesRegex(ValueError, "original Drawer recording"):
                check(**mismatch)

    def test_trial_snapshots_ignore_historical_anr_windows(self):
        drawer = f"a {ACTIVITY}"
        activity = f"b {ACTIVITY}"

        def window(name, window_id):
            return f"      0: name={name}, id={window_id}, displayId=0, ownerPid=301, ownerUid=10,\n"

        def dispatcher(focus, windows):
            return f"  FocusedWindows:\n    displayId=0, name='{focus}'\n  Display: 0\n    Windows:\n{windows}"

        old = dispatcher(drawer, window(drawer, 141))
        current = {
            "windows-before.log": ("Input Dispatcher State:\n" + old).encode(),
            "windows-after.log": ("Input Dispatcher State:\n" + dispatcher(activity, window(activity, 131))).encode(),
            "held-display.json": b"{}",
            "instrumentation.log": b"",
        }
        stale = ("Input Dispatcher State at time of last ANR:\n" + old).encode()
        with patch.object(verifier, "injector_events", side_effect=RuntimeError("Reached actual input verification")):
            for snapshots in (("windows-before.log",), ("windows-after.log",), ("windows-before.log", "windows-after.log")):
                files = current | {name: current[name] + stale for name in snapshots}
                with self.assertRaisesRegex(RuntimeError, "Reached actual input verification"):
                    verifier.verify_trial(files, {"touch_pixels": [1, 2], "delta_y_pixels": 472},
                                          "up", "run-test", {})

    def test_advisory_requires_one_original_packet_across_both_shutters_and_terminal(self):
        start = 1_000_000_000
        scale = Fraction(1, 1_000_000)
        plateau = {"status": "observed", "grip_y": 1779,
                   "primary_capture_boot_ns": (start + 200_000_000, start + 250_000_000),
                   "supplemental_capture_boot_ns": (start + 350_000_000, start + 400_000_000)}
        events = [{"finished_boot_ns": start + 50_000_000}, {"dispatch_monotonic_ns": start + 450_000_000}]

        def frame(index, pts, grip):
            return {"frame": index, "pts": pts, "boot_ns": start + pts * 1000, "grip_y": grip,
                    "roi_mean_gray_delta": {"held-display": 0.725}}

        before, held, following = frame(1, 0, 1307), frame(2, 100_000, 1779), frame(3, 700_000, 1703)

        def packets(duration):
            return json.dumps({"packets": [{"pts": 0, "duration": 100_000},
                                           {"pts": 100_000} | ({"duration": duration} if duration else {}),
                                           {"pts": 700_000, "duration": 10_000}]})

        def inspect(frames=(before, held, following), evidence=plateau):
            return verifier.encoded_hold_advisory(Path("original.mp4"), frames, scale, evidence, events, (-200, -100))

        with patch.object(verifier.subprocess, "check_output", return_value=packets(600_000)) as probe:
            observed = inspect()
            self.assertEqual(observed["scope"], "encoded-mp4-playback-only")
            self.assertEqual(observed["sample"], held)
            self.assertEqual(observed["next_sample"], following)
            self.assertEqual(observed["packet_duration_pts"], 600_000)
            self.assertIsNone(inspect((before, held, frame(3, 280_000, 1779), following)))
            self.assertIsNone(inspect(evidence={}))
            probe.assert_called_once()
        for duration in (599_999, 600_001, None):
            with self.subTest(duration=duration), patch.object(verifier.subprocess, "check_output", return_value=packets(duration)):
                with self.assertRaises((ValueError, TypeError)):
                    inspect()

    def test_valid_archive_member_with_oversized_png_does_not_change_core_verdict(self):
        for extent, error in ((100_000, Image.DecompressionBombError), (10_000, Image.DecompressionBombWarning)):
            with self.subTest(extent=extent), warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                self.check_oversized_png_does_not_change_core_verdict(extent, error)

    def check_oversized_png_does_not_change_core_verdict(self, extent, error):
        original = BytesIO()
        Image.new("RGB", (2, 3)).save(original, "PNG")
        header = bytearray(original.getvalue())
        # Keep a valid PNG header CRC without allocating the claimed pixel data.
        struct.pack_into(">II", header, 16, extent, extent)
        struct.pack_into(">I", header, 29, crc32(header[12:29]))
        archive_bytes = bytes(header)
        with self.assertRaises(error):
            Image.open(BytesIO(archive_bytes))

        png, receipt = verifier.PLATEAU_FILES
        with ZipFile(packed([(png, archive_bytes)])) as archive:
            companion = verifier.read_member(archive, verifier.archive_members(archive), png)
        dump = b"Input Dispatcher State:\nwindow"
        core = {"windows-before.log": dump, "windows-after.log": dump,
                "held-display.json": b'{"capture_start_ns":1600000000,"capture_end_ns":1680000000}',
                "input.pftrace": b"trace", "instrumentation.log": (
                    b"INSTRUMENTATION_RESULT: plateauFile=run-probe-cancel-plateau.png\n"
                    b"INSTRUMENTATION_RESULT: plateauCaptureStartBootNs=1800000000\n"
                    b"INSTRUMENTATION_RESULT: plateauCaptureEndBootNs=1900000000\n")}
        trial = {"hold_plateau": {"quiet_dwell_ms": 600, "capture_gap_ms": 120},
                 "display_pixels": (2, 3), "touch_pixels": (1, 1), "delta_y_pixels": 1}
        plateau = {png: companion, receipt: json.dumps({"clock": "CLOCK_BOOTTIME", "image": png,
                   "capture_start_ns": 1_800_000_000, "capture_end_ns": 1_900_000_000}).encode()}
        events = [{"finished_boot_ns": 1_000_000_000}, {"dispatch_monotonic_ns": 2_000_000_000}]
        video = {"clock": {"status": "verified"}}
        core_hashes = {name: sha256(raw).hexdigest() for name, raw in core.items()}
        report = {"sha256": core_hashes}
        with (patch.object(verifier, "window_snapshot", return_value=(Window("window", 1, 2, 3), [])),
              patch.object(verifier, "injector_events"),
              patch.object(verifier, "verify_input", return_value=(events, (0, 0))),
              patch.object(verifier, "original_poses", return_value=({}, (0, 0, 2, 3), 100, 101)),
              patch.object(verifier, "inspect_video", return_value=video) as inspect_video):
            verifier.verify_trial(core, trial, "cancel", "run-probe", report, plateau=plateau)
        inspect_video.assert_called_once()
        self.assertEqual(report["status"], "verified")
        self.assertEqual(report["sha256"], core_hashes)
        self.assertEqual(report["hold_plateau"]["status"], "unverified")
        self.assertIn("pixels", report["hold_plateau"]["reason"])
        self.assertEqual(report["hold_plateau"]["sha256"][png], sha256(archive_bytes).hexdigest())

    def test_supplemental_hold_requires_independent_clocks_and_same_original_pose(self):
        roi = (0, 1, 2, 3)
        expected = Image.new("RGB", (2, 3), "white")
        events = [{"finished_boot_ns": 1_000_000_000}, {"dispatch_monotonic_ns": 2_000_000_000}]
        trial = {"hold_plateau": {"quiet_dwell_ms": 600, "capture_gap_ms": 120}, "display_pixels": (2, 3),
                 "handle_display_mapping": {"display_mark_pixels": [0, 100, 10, 106]}, "delta_y_pixels": 300}

        def inspect(start=1_800_000_000, end=1_900_000_000, primary=(1_600_000_000, 1_680_000_000),
                    change=False, mode="cancel", missing=False, grip=400):
            output = BytesIO()
            second = expected.copy()
            if change:
                second.putpixel((0, 2), (0, 0, 0))
            second.save(output, "PNG")
            png, meta = verifier.PLATEAU_FILES
            files = {"instrumentation.log": (f"INSTRUMENTATION_RESULT: plateauFile=run-probe-{mode}-plateau.png\n"
                                             f"INSTRUMENTATION_RESULT: plateauCaptureStartBootNs={start}\n"
                                             f"INSTRUMENTATION_RESULT: plateauCaptureEndBootNs={end}\n").encode()}
            if not missing:
                files.update({png: output.getvalue(), meta: json.dumps({"clock": "CLOCK_BOOTTIME", "image": png,
                             "capture_start_ns": start, "capture_end_ns": end}).encode()})
            with patch.object(verifier, "grip_band", return_value=[[grip, grip + 6]]):
                return verifier.inspect_hold_plateau(files, trial, mode, "run-probe", events, (0, 0), primary,
                                                    {"held-display": expected}, roi, grip)

        self.assertEqual(inspect()["status"], "observed")
        self.assertEqual(inspect(mode="up")["gap_ns"], 120_000_000)
        with self.assertRaisesRegex(ValueError, "same fully displaced Drawer"):
            inspect(change=True)
        with self.assertRaisesRegex(ValueError, "same fully displaced Drawer"):
            inspect(grip=399)
        with self.assertRaisesRegex(ValueError, "declared dwell and gap"):
            inspect(start=1_799_999_999)
        with self.assertRaisesRegex(ValueError, "between the last finished input and terminal dispatch"):
            inspect(end=2_000_000_000)
        with self.assertRaisesRegex(ValueError, "Unexpected moving Drawer"):
            inspect(mode="no-move")
        with self.assertRaisesRegex(ValueError, "Missing original supplemental"):
            inspect(missing=True)

    def test_archive_limits_and_duplicate_member(self):
        with patch.object(verifier, "MAX_ARCHIVE_BYTES", 1):
            with self.assertRaisesRegex(ValueError, "compressed byte limit"):
                verifier.verify_archive(packed([("entry", b"payload")]), SOURCE)
        for constant, limit, message in (("MAX_MEMBERS", 1, "number of Drawer archive"),
                                         ("MAX_UNCOMPRESSED_BYTES", 2, "total uncompressed")):
            with patch.object(verifier, constant, limit):
                with self.assertRaisesRegex(ValueError, message):
                    verifier.verify_archive(packed([("first", b"ab"), ("second", b"cd")]), SOURCE)
        with patch.dict(verifier.MEMBER_LIMITS, {".png": 1}):
            with self.assertRaisesRegex(ValueError, "member exceeds"):
                verifier.verify_archive(packed([("image.png", b"ab")]), SOURCE)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            duplicate = packed([("image.png", b"a"), ("image.png", b"b")])
        with self.assertRaisesRegex(ValueError, "Duplicate raw files"):
            verifier.verify_archive(duplicate, SOURCE)

    def test_junit_requires_direct_named_cases_and_suite_counters(self):
        root = native_junit()
        verifier.verify_junit(ElementTree.tostring(root))
        root[0].set("failures", "1")
        with self.assertRaisesRegex(ValueError, "one direct native JUnit suite"):
            verifier.verify_junit(ElementTree.tostring(root))
        root = native_junit()
        case = root[0][0]
        root[0].remove(case)
        ElementTree.SubElement(root[0], "wrapper").append(case)
        with self.assertRaisesRegex(ValueError, "three exact passing native trials"):
            verifier.verify_junit(ElementTree.tostring(root))

    def test_missing_member_and_different_control_geometry_fail_before_decode(self):
        entries = [(f"{SESSION}/report.md", f"Source `{SOURCE}`"),
                   (f"{SESSION}/native-test.xml", ElementTree.tostring(native_junit()))]
        for name, mode in verifier.TRIALS.items():
            prefix = f"{SESSION}/{name}"
            entries.extend((f"{prefix}/{file}", b"raw") for file in verifier.FILES if file != "trial.json")
            details = {key: "same" for key in verifier.GEOMETRY}
            if mode == "up":
                details["touch_pixels"] = "different"
            entries.extend([(f"{prefix}/region_1_2_3_4_5_6.png", b"raw"),
                            (f"{prefix}/trial.json", json.dumps(details | {"mode": mode}))])
        with self.assertRaisesRegex(ValueError, "same geometry"):
            verifier.verify_archive(packed(entries), SOURCE)
        missing = [(name, raw) for name, raw in entries if not name.endswith("drawer-cancel/held-display.png")]
        with self.assertRaisesRegex(ValueError, "Missing original Drawer archive file"):
            verifier.verify_archive(packed(missing), SOURCE)

    def test_standalone_requires_exact_fixture_and_all_original_late_receipts(self):
        entries = [(f"{SESSION}/report.md", f"Source `{SOURCE}`\n{verifier.STANDALONE_FIXTURE}\n"),
                   (f"{SESSION}/native-test.xml", ElementTree.tostring(native_junit()))]
        for name, mode in verifier.TRIALS.items():
            prefix = f"{SESSION}/{name}"
            originals = (*verifier.FILES, *verifier.SETTLED_WINDOW_FILES, "region_1_2_3_4_5_6.png")
            entries.extend((f"{prefix}/{filename}", b"raw") for filename in originals if filename != "trial.json")
            details = dict.fromkeys(verifier.GEOMETRY, "same")
            entries.append((f"{prefix}/trial.json", json.dumps(details | {"mode": mode})))

        def accept_trial(_files, _trial, _mode, _session, report, **_kwargs):
            report["status"] = "verified"

        with patch.object(verifier, "verify_trial", side_effect=accept_trial):
            self.assertEqual(verifier.verify_archive(packed(entries), SOURCE, standalone=True)["status"], "verified")
            for missing in (verifier.SETTLED_WINDOW_FILES, verifier.SETTLED_WINDOW_FILES[:2],
                            ("recorder-process.json",)):
                omitted = {f"{SESSION}/drawer-cancel/{filename}" for filename in missing}
                partial = [(name, raw) for name, raw in entries if name not in omitted]
                report = verifier.verify_archive(packed(partial), SOURCE, standalone=True)
                self.assertEqual(report["status"], "unverified")
                self.assertIn("Missing original Drawer archive file", report["trials"]["drawer-cancel"]["reason"])
            without_windows = [(name, raw) for name, raw in entries if "/windows-settled." not in name]
            self.assertEqual(verifier.verify_archive(packed(without_windows), SOURCE)["status"], "verified")

        for marker in ("", verifier.STANDALONE_FIXTURE + " suffix", (verifier.STANDALONE_FIXTURE + "\n") * 2):
            bad_header = [(entries[0][0], f"Source `{SOURCE}`\n{marker}"), *entries[1:]]
            with self.assertRaisesRegex(ValueError, "exact standalone Drawer fixture"):
                verifier.verify_archive(packed(bad_header), SOURCE, standalone=True)

    def test_streaming_decodes_only_expected_frames(self):
        popen = subprocess.Popen

        def ffmpeg(_command, **options):
            return popen([sys.executable, "-c", "print('abcdef', end='')"], **options)

        with patch.object(verifier.subprocess, "Popen", ffmpeg):
            result = list(verifier.video_frames(Path("unused.mp4"), 2, (1, 1)))
        self.assertEqual([im.tobytes() for im in result], [b"abc", b"def"])

    def test_timeout_kills_and_reaps_our_direct_decoder(self):
        popen = subprocess.Popen
        started = []

        def ffmpeg(_command, **options):
            process = popen([sys.executable, "-c", "import time; print('x', end='', flush=True); time.sleep(20)"], **options)
            started.append(process)
            return process

        with patch.object(verifier.subprocess, "Popen", ffmpeg):
            with self.assertRaisesRegex(ValueError, r"decoder exceeded 0\.2s"):
                list(verifier.video_frames(Path("unused.mp4"), 1, (1, 1), seconds=0.2))
        self.assertIsNotNone(started[0].returncode)
        self.assertTrue(started[0].stdout.closed)


if __name__ == "__main__":
    unittest.main()
