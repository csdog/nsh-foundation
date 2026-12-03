"""Local transport checks for the manual Android Sheet recorder."""

import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import sqlite3
import struct
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, call, patch
from zlib import crc32

from PIL import Image, ImageDraw, ImageFont

import mobile_sheet_diagnostic as sheet
import android_frame_timeline as timeline
import android_sheet_close_present as presents
import android_sheet_launcher as launcher
import android_input_snapshot as input_snapshot


def launcher_snapshot(focus="alert", *, token="64805f0", pid=4615, wm_focus=None):
    target = f"{token} {launcher.ACTIVITY}"
    anr = f"c499ff3 {launcher.ANR}"
    names = {"target": target, "alert": anr}
    input_dump = (f"  FocusedWindows:\n    displayId=0, name='{names[focus]}'\n"
                  "  Windows:\n"
                  f"      7: name={anr}, id=118, displayId=0, alpha=1, ownerPid=557, ownerUid=1000,\n"
                  f"      8: name={target}, id=138, displayId=0, alpha=1, "
                  f"frame=[0,0][1080,2400], globalScale=1, ownerPid={pid}, ownerUid=10210,\n")
    focused_token, focused_title = names[wm_focus or focus].split(" ", 1)
    wm_dump = (
        f"  mCurrentFocus=Window{{{focused_token} u0 {focused_title}}}\n"
        f"  Window #0 Window{{c499ff3 u0 {launcher.ANR}}}:\n"
        "    mDisplayId=0 mSession=Session{123abcd 557:1000}\n"
        "    mOwnerUid=1000 showForAllUsers=true package=android appop=NONE\n"
        "    mAttrs={(0,0) ty=SYSTEM_ALERT  fmt=TRANSLUCENT}\n"
        "    mHasSurface=true\n"
        "    isVisible=true\n"
        f"  Window #1 Window{{{token} u0 {launcher.ACTIVITY}}}:\n"
        f"    mDisplayId=0 rootTaskId=8 mSession=Session{{abcd123 {pid}:u0a10210}}\n"
        f"    mOwnerUid=10210 showForAllUsers=false package={timeline.HOST_PACKAGE} appop=NONE\n"
        "    mAttrs={(0,0) ty=BASE_APPLICATION wanim=0x108035a}\n"
        "    mHasSurface=true\n"
        "    isVisible=true\n"
    )
    return input_dump, wm_dump


class SheetRecorder(unittest.TestCase):
    def test_launcher_guard_requires_both_services_and_a_real_base_activity(self):
        inputs, windows = launcher_snapshot()
        target, alert = launcher.confirmed_windows(inputs, windows)
        self.assertEqual((target.name.split()[0], target.input_id, target.pid), ("64805f0", 138, 4615))
        self.assertEqual((alert.name.split()[0], alert.uid, alert.pid), ("c499ff3", 1000, 557))
        for pair in (launcher_snapshot(wm_focus="target"), (inputs, windows.replace("BASE_APPLICATION", "APPLICATION")),
                     (inputs, windows.replace("4615:", "4972:")),
                     (inputs, windows.replace("package=android ", "package=android.foreign ")),
                     (inputs, windows.replace("mHasSurface=true\n    isVisible=true", "mHasSurface=false\n    isVisible=true"))):
            with self.assertRaises(ValueError):
                launcher.confirmed_windows(*pair)

    def test_managed_recovery_is_bounded_to_one_stop_and_original_window(self):
        def png(color):
            data = BytesIO()
            Image.new("RGB", (1080, 2400), color).save(data, "PNG")
            return data.getvalue()

        obscured, clear = png("black"), png("white")
        partial = launcher.INPUT_HEADER.ljust(4096, b"x")
        success = {"valid", "buffered", "buffered-empty"}
        for case, total_stops, guest_dumps in (
            ("valid", 1, 0), ("buffered", 1, 4), ("buffered-empty", 1, 4), ("buffered-incomplete", 0, 1),
            ("buffered-poll-error", 0, 1), ("buffered-service-error", 0, 1), ("buffered-offline", 0, 1),
            ("buffered-reboot", 0, 2), ("buffered-new-pid", 0, 2), ("buffered-refocus", 0, 2),
            ("buffered-input-started", 0, 1),
            ("wrong-guest-file", 0, 0), ("different-exit", 0, 0), ("different-truncation", 0, 0),
            ("adb-offline", 0, 0), ("refocus-other", 0, 0), ("replaced", 1, 0),
            ("still-obscured", 1, 0), ("input-started", 0, 0), ("wrong-device", 0, 0),
        ):
            with self.subTest(case=case), TemporaryDirectory() as temp:
                folder = Path(temp)
                poll = Mock(return_value=True)
                after = launcher_snapshot("target", token="64805f1" if case == "replaced" else "64805f0")
                states = iter((launcher_snapshot(),
                               launcher_snapshot(wm_focus="target" if case in {"refocus-other", "buffered-refocus"}
                                                 else "alert"), after, after))
                observed = iter(())
                stops, dumps, cleanup = [], [], []
                remote = input_snapshot.PREFIX + "X1y2Z3k4"
                guest_data = b""
                direct_bytes = b"" if case in {"buffered-empty", "buffered-offline", "different-exit",
                                               "wrong-guest-file"} else partial
                if case == "different-truncation":
                    direct_bytes = partial[:-1]
                if case == "adb-offline":
                    direct_bytes = b"error: device offline\n"

                def execute(args, **opts):
                    nonlocal observed
                    if args[-1] == "ro.build.version.sdk":
                        return b"35\n"
                    if args[-1] == "ro.kernel.qemu":
                        return b"1\n"
                    if args[-1] == "input":
                        if (case.startswith("buffered") or case in
                                {"wrong-guest-file", "different-exit", "different-truncation", "adb-offline"}):
                            raise subprocess.CalledProcessError(
                                1 if case == "different-exit" else 255, args, output=direct_bytes)
                        observed = iter(next(states))
                        return next(observed).encode()
                    if args[-1] == f"umask 077; mktemp {input_snapshot.PREFIX}XXXXXXXX":
                        return "/data/local/tmp/not-our-file\n" if case == "wrong-guest-file" else remote + "\n"
                    if args[-1] == "window":
                        if case == "input-started" and (folder / "launcher-recovery-before-wm.log").exists():
                            poll.return_value = False
                        return next(observed).encode()
                    if args[-2:] == ["force-stop", launcher.LAUNCHER]:
                        stops.append(args)
                        return b""
                    self.assertEqual(args[-3:], ["exec-out", "screencap", "-p"])
                    self.assertEqual(len(stops), 1)
                    return obscured if case == "still-obscured" else clear

                def guest_file(args, **opts):
                    nonlocal observed, guest_data
                    self.assertEqual(args[:3], launcher.MANAGED)
                    self.assertTrue(0 < opts["timeout"] <= 3)
                    if args[3] == "pull":
                        self.assertEqual(args[4], remote)
                        selected = Path(args[5])
                        self.assertEqual(selected.parent, folder)
                        self.assertTrue(selected.name.endswith("-input-buffered.log.partial"))
                        selected.write_bytes(guest_data)
                    elif args[-4:] == ["rm", "-f", "--", remote]:
                        cleanup.append(args)
                    else:
                        self.assertEqual(args[3:5], ["shell", "-T"])
                        self.assertEqual(args[-1], f"test -f {remote} && test ! -L {remote} || exit 1; "
                                                  f"dumpsys -T 1200 input > {remote} 2>&1")
                        dumps.append(args)
                        observed = iter(next(states))
                        trailer = b"\nInput Manager Service (Java) State:\n"
                        failures = {"buffered-poll-error": b"Error in poll while dumping service input\n",
                                    "buffered-service-error": b"Error with service 'input' while dumping: -1\n"}
                        trailer += failures.get(case, b"")
                        if case != "buffered-incomplete":
                            trailer += b"  KeyboardLedController: 0 keyboard mic mute lights\n"
                        guest_data = launcher.INPUT_HEADER + next(observed).encode() + trailer
                        if case == "buffered-input-started":
                            poll.return_value = False
                        if case == "buffered-offline":
                            guest_data = b""
                            return subprocess.CompletedProcess(args, 255)
                    return subprocess.CompletedProcess(args, 0)

                def check_visibility(image):
                    sheet.require_visible(sheet.comparable(BytesIO(clear)), [sheet.comparable(BytesIO(image))], "ready")

                host = {"boot_id": "original-boot", "pid": 4615}
                checked = [{"boot_id": "different-boot", "pid": 4615}] if case == "buffered-reboot" else (
                    [{"boot_id": "original-boot", "pid": 4972}] if case == "buffered-new-pid" else [host, host])
                adb = ["adb", "-s", "emulator-5556"] if case == "wrong-device" else launcher.MANAGED
                with (patch.object(launcher.subprocess, "check_output", side_effect=execute),
                      patch.object(launcher.subprocess, "run", side_effect=guest_file),
                      patch.object(launcher, "host_identity", side_effect=[host, *checked]),
                      patch.object(launcher.time, "sleep")):
                    if case in success:
                        self.assertEqual(launcher.recover_launcher(adb, folder, obscured, poll, check_visibility, BytesIO()), clear)
                    else:
                        with self.assertRaises((ValueError, RuntimeError, subprocess.CalledProcessError)):
                            launcher.recover_launcher(adb, folder, obscured, poll, check_visibility, BytesIO())
                self.assertEqual((len(stops), len(dumps), len(cleanup)),
                                 (total_stops, guest_dumps, 0 if case == "buffered-input-started" else guest_dumps))
                if case == "wrong-device":
                    self.assertFalse(list(folder.iterdir()))
                    continue
                self.assertEqual((folder / "launcher-recovery-before.png").read_bytes(), obscured)
                audit = json.loads((folder / "launcher-recovery-audit.json").read_text())
                self.assertEqual(audit["force_stop_attempted"], bool(total_stops))
                self.assertEqual(audit["status"], "recovered" if case in success else "unverified")
                if case.startswith("buffered") or case in {"wrong-guest-file", "different-exit",
                                                           "different-truncation", "adb-offline"}:
                    self.assertEqual((folder / "launcher-recovery-before-input.log").read_bytes(), direct_bytes)
                    if guest_dumps or case == "wrong-guest-file":
                        shape = "partial" if direct_bytes else "empty"
                        self.assertEqual(audit["input_transport"], f"guest-file-after-{shape}-direct-dump")
                    else:
                        self.assertEqual(audit["input_transport"], "direct")
                if case in {"buffered-incomplete", "buffered-poll-error", "buffered-service-error", "buffered-offline"}:
                    pending = folder / "launcher-recovery-before-input-buffered.log.partial"
                    self.assertEqual(pending.read_bytes(), guest_data)
                    self.assertFalse(pending.with_suffix("").exists())
                if case == "buffered-input-started":
                    self.assertIn("lost the live pre-input window", audit["reason"])
                    self.assertTrue((folder / "launcher-recovery-before-input-buffered-guest-cleanup.log").is_file())
                    self.assertFalse((folder / "launcher-recovery-before-input-buffered.log").exists())
                if case in success:
                    self.assertEqual(audit["focus_confirmations"], 2)
                    self.assertEqual((folder / "launcher-recovery-after.png").read_bytes(), clear)

    def test_recorder_never_starts_with_rejected_recovery_or_the_default_route(self):
        for device, sidecar, opted_in in (("emulator-5554", None, "1"), ("emulator-5556", Mock(), "1"),
                                         ("emulator-5554", Mock(), "0"), ("emulator-5554", Mock(), "1")):
            with TemporaryDirectory() as temp:
                folder = Path(temp)
                reference = folder / "ready.png"
                Image.new("RGB", (32, 64), "white").save(reference)
                packet = BytesIO()
                Image.new("RGB", (32, 64), "black").save(packet, format="PNG")
                child = Mock(poll=Mock(return_value=None))
                authorized = device == "emulator-5554" and sidecar is not None and opted_in == "1"
                with (patch.dict(os.environ, {"NSH_MANAGED_ANDROID_SHEET": opted_in}),
                      patch.object(sheet.subprocess, "check_output", return_value=packet.getvalue()),
                      patch.object(sheet.subprocess, "Popen") as recorder,
                      patch.object(sheet, "recover_launcher", side_effect=ValueError("target replaced")) as recover):
                    with self.assertRaisesRegex((ValueError, RuntimeError), "target replaced" if authorized else "obscured"):
                        sheet.record_android(device, folder, child, timeline=sidecar)
                    self.assertEqual(recover.call_count, int(authorized))
                    recorder.assert_not_called()
                    if sidecar is not None:
                        sidecar.start.assert_not_called()
                self.assertEqual((folder / "display.png").read_bytes(), packet.getvalue())

    def test_timeline_route_keeps_one_ordinary_case_when_sidecar_is_unavailable(self):
        with TemporaryDirectory() as temp:
            output = Path(temp)
            runner = Mock(poll=Mock(return_value=0), wait=Mock(return_value=0))
            observer = Mock(status=Mock(return_value="Unverified · provider unavailable"))
            def record(_device, trial, _runner, **options):
                self.assertEqual(options, {"timeline": observer})
                raw = trial / "gesture.mp4"
                raw.write_text("original")
                return raw

            with (patch.object(sheet.subprocess, "Popen", return_value=runner) as process,
                  patch.object(sheet, "wait_ready"),
                  patch.object(sheet, "ios_recorder_status", side_effect=lambda folder: folder / "status.txt"),
                  patch.object(sheet, "FrameTimelineCapture", return_value=observer),
                  patch.object(sheet, "record_android", side_effect=record) as record_case,
                  patch.object(sheet, "analyze_timestamps",
                               return_value={"frames": 3, "first_original_pts_seconds": "0.000000"}),
                  patch.object(sheet, "closed_before", return_value={"status": "observed"}),
                  patch.object(sheet, "closed_after", return_value={"status": "observed"}),
                  patch.object(sheet, "revision", return_value="a" * 40)):
                self.assertEqual(sheet.capture("android", "emulator-test", output, ordinary_frame_timeline=True), 0)
            process.assert_called_once()
            record_case.assert_called_once()
            self.assertIn("--ordinary-frame-timeline", process.call_args.args[0])
            observer.finish.assert_called_once_with(output / "sheet-diagnostic-ordinary" / "gesture.mp4")
            report = json.loads((output / "report.json").read_text())
            self.assertEqual(set(report["video"]), {"ordinary"})
            self.assertIn("provider unavailable", report["frame_timeline"])
            evidence = timeline.read_attempt_manifest(output / "sheet-diagnostic-ordinary")
            self.assertEqual(set(evidence["files"]), {"gesture.mp4"})
            self.assertEqual(len(sheet.native_cases(output)), 3)

    def test_frame_timeline_archive_binds_completed_bytes_and_only_retries_transport_loss(self):
        boot = "1723615f-d3b3-40c2-8ed8-555e92fdc648"
        raw = b"test frame timeline" + bytes(4_293_825 - len(b"test frame timeline"))
        digest = sha256(raw).hexdigest()

        for fault in ("none", "retry", "offline", "path-error", "guest-size", "guest-path", "guest-replaced",
                      "new-boot", "boot-after-pull", "short-transfer", "local-hash", "cleanup", "completion"):
            with self.subTest(fault=fault), TemporaryDirectory() as temp:
                folder = Path(temp)
                with patch.object(timeline, "frame_timeline_support", return_value=None):
                    capture = timeline.FrameTimelineCapture("emulator-5554", folder, render_stages=True, scheduling=True)
                capture.host = {"boot_id": boot, "pid": 4989}
                capture.process = Mock(poll=Mock(return_value=0), wait=Mock(return_value=0))
                (folder / timeline.LOG).write_text(
                    f"[907.017]    perfetto_cmd.cc:1263 Wrote {len(raw)} bytes into {capture.remote}\n"
                    + ("ambiguity Wrote 8 bytes into " + capture.remote + "\n" if fault == "completion" else "")
                )
                video = folder / "gesture.mp4"
                video.write_bytes(b"original video")
                seen = []

                def adb(command, *, capture_output, text, errors, timeout):
                    self.assertEqual(command[:3], ["adb", "-s", "emulator-5554"])
                    self.assertEqual((capture_output, text, errors), (True, True, "replace"))
                    self.assertLessEqual(timeout, 8)
                    args = command[3:]
                    stdout = stderr = ""
                    if args[0] == "wait-for-device":
                        seen.append("wait")
                    elif args[0] == "pull":
                        seen.append("pull")
                        self.assertEqual(args[1], capture.remote)
                        target = Path(args[2])
                        self.assertEqual(target.name, timeline.TRACE + (".retry.partial" if "wait" in seen else ".partial"))
                        payload = raw
                        if fault == "path-error":
                            stderr = "adb: error: failed to stat remote object: Permission denied"
                        elif fault == "offline" or (fault in ("retry", "guest-replaced") and seen.count("pull") == 1):
                            stderr = "adb: error: failed to get feature set: device offline"
                            payload = raw[:4096]
                        elif fault == "short-transfer":
                            payload = raw[:4096]
                        elif fault == "local-hash":
                            payload = b"x" + raw[1:]
                        if fault != "path-error":
                            target.write_bytes(payload)
                    else:
                        self.assertEqual(args[:2], ["shell", "-T"])
                        script = args[2]
                        self.assertIn(f'[ "$boot" = {boot} ]', script)
                        stdout = boot + "\n"
                        if "sha256sum" in script:
                            seen.append("inspect")
                            self.assertIn(f"[ -f {capture.remote} ] && [ ! -L {capture.remote} ]", script)
                            size = len(raw) - (fault == "guest-size")
                            path = capture.remote + ".other" if fault == "guest-path" else capture.remote
                            current_sha = "a" * 64 if fault == "guest-replaced" and "wait" in seen else digest
                            stdout += f"{size}\n{current_sha}  {path}\n"
                            if fault == "new-boot":
                                stdout = stdout.replace(boot, "other-boot")
                        elif "rm -f" in script:
                            seen.append("clean")
                            self.assertEqual((folder / timeline.TRACE).read_bytes(), raw)
                            if fault == "cleanup":
                                stderr = "adb: device offline"
                        else:
                            seen.append("boot")
                            if fault == "boot-after-pull":
                                stdout = "other-boot\n"
                    return subprocess.CompletedProcess(command, int(bool(stderr)), stdout, stderr)

                with (patch.object(timeline.subprocess, "run", side_effect=adb),
                      patch.object(timeline, "write_screenrecord_clock") as clock):
                    capture.finish(video)
                clock.assert_called_once_with(video, folder / timeline.CLOCK)
                accepted = fault in ("none", "retry", "cleanup")
                trace = folder / timeline.TRACE
                self.assertEqual(trace.is_file(), accepted)
                self.assertEqual("clean" in seen, accepted)
                self.assertEqual(seen.count("wait"), int(fault in ("retry", "offline", "guest-replaced")))
                self.assertEqual(seen.count("pull"), int(fault not in ("guest-size", "guest-path", "new-boot", "completion"))
                                 + int(fault in ("retry", "offline")))
                if accepted:
                    self.assertEqual(trace.read_bytes(), raw)
                self.assertEqual(video.read_bytes(), b"original video")
                if fault == "retry":
                    self.assertEqual((folder / (timeline.TRACE + ".partial")).read_bytes(), raw[:4096])
                if fault in ("retry", "offline", "path-error", "cleanup"):
                    transport = (folder / timeline.TRANSFER_LOG).read_text()
                    self.assertIn("returncode=1", transport)
                    self.assertIn("Permission denied" if fault == "path-error" else "device offline", transport)
                    timeline.write_attempt_manifest(folder, "attempt", "a" * 40)
                    self.assertIn(timeline.TRANSFER_LOG, timeline.read_attempt_manifest(folder)["files"])
                if fault == "cleanup":
                    self.assertIn("could not clean up", capture.status())
                if not accepted:
                    self.assertIn("no usable FrameTimeline", capture.status())

    def test_trace_window_rejects_wrong_host_and_cross_paired_bytes(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            pid = 4321
            boot = {"pid": pid, "boot_id": "aabbccdd-1234-4321-9876-aabbccdd1122"}
            for file in ("gesture.mp4", "settled.png", "before_1_2_3_4_5_6.png", timeline.TRACE):
                (folder / file).write_bytes(file.encode())
            (folder / timeline.TRACE_CONFIG).write_bytes(timeline.CONFIG)
            (folder / timeline.CLOCK).write_text("frame,video_pts,boot_time_ns\n1,0,100\n2,901,200\n")
            target = folder / timeline.HOST
            target.write_text(json.dumps({"serial": "emulator-5554", "before": boot, "after": boot}))
            timeline.write_attempt_manifest(folder, "trial", "a" * 40)
            with patch.object(presents, "read_frame_clock", return_value=(None, [(0, 100), (901, 200)])):
                self.assertEqual(presents.checked_window(folder)[1:], (pid, [100, 200]))
                (folder / "gesture.mp4").write_bytes(b"unexpected other raw take")
                with self.assertRaisesRegex(ValueError, "do not match"):
                    presents.checked_window(folder)
                target.write_text(json.dumps({"serial": "emulator-5554", "before": boot, "after": boot | {"pid": 4322}}))
                timeline.write_attempt_manifest(folder, "trial", "a" * 40)
                with self.assertRaisesRegex(ValueError, "single live"):
                    presents.checked_window(folder)

    def test_trace_rejects_loss_partial_coverage_and_wrong_layer(self):
        name = "TX - com.longbridge.nsh.host/com.longbridge.nsh.DevActivity#21"
        check = ("kind,token,pid,label,value\n"
                 f"trace-config,0,0,{timeline.CONFIG.hex()},0\n"
                 "trace-bounds,500,0,,4000\n"
                 f"present,7,4321,{name},1000\n"
                 f"present,8,4321,{name},3000\n")
        plans = ((check + "trace-health,0,0,traced_chunks_discarded,1\n", "data loss"),
                 (check.replace("500,0,,4000", "500,0,,3020"), "cover the original"),
                 (check.replace(timeline.CONFIG.hex(), b'name: "linux.ftrace"'.hex()), "single requested"))
        for rows, message in plans:
            with (patch.object(presents.subprocess, "check_output", return_value=rows),
                  self.assertRaisesRegex(ValueError, message)):
                presents.query("trace-processor", "trace", 1000, 3000, 50)
        with patch.object(presents.subprocess, "check_output", return_value=check):
            frames = presents.query("trace-processor", "trace", 1000, 3000, 50)
        presents.check_window_owner(frames, 4321)
        self.assertEqual(presents.attribute(frames, 1000, 3000, 50)["interior_presents"], [])
        with self.assertRaisesRegex(ValueError, "different host"):
            presents.check_window_owner(frames, 4322)
        other = presents.DisplayPresent(8, 4321, name.removesuffix("21") + "22", 3000)
        with self.assertRaisesRegex(ValueError, "one Native Shell"):
            presents.attribute([frames[0], other], 1000, 3000, 50)

    def test_timeline_dropped_surface_and_display_are_only_supporting_evidence(self):
        layer = "TX - com.longbridge.nsh.host/com.longbridge.nsh.DevActivity#21"
        with sqlite3.connect(":memory:") as data:
            data.executescript("""
                CREATE TABLE actual_frame_timeline_slice (
                    surface_frame_token, display_frame_token, upid, layer_name, ts, dur, present_type, jank_type
                );
                CREATE TABLE expected_frame_timeline_slice (surface_frame_token, upid, ts, dur);
                CREATE TABLE process (upid, pid);
                INSERT INTO process VALUES (1, 4321), (2, 1234);
                CREATE TABLE trace_bounds (start_ts, end_ts);
                INSERT INTO trace_bounds VALUES (500, 4000);
                CREATE TABLE metadata (name, str_value);
                CREATE TABLE stats (name, value, severity);
            """)
            data.execute("INSERT INTO metadata VALUES ('trace_config_pbtxt', ?)", (timeline.CONFIG.decode(),))
            for token, end, display_status, surface_status in (
                (7, 1000, "On-time Present", "Early Present"),
                (8, 1600, "Early Present", "Late Present"),
                (9, 1800, "Late Present", "Dropped Frame"),
                (10, 2000, "Dropped Frame", "On-time Present"),
                (11, 2500, "Late Present", "Unspecified Present"),
                (12, 3000, "Late Present", "On-time Present"),
            ):
                data.executemany("INSERT INTO actual_frame_timeline_slice VALUES (?,?,?,?,?,?,?,?)", (
                    (None, token, None, "Display", end - 10, 10, display_status, "None"),
                    (100 + token, token, 1, layer, end - 10, 5, surface_status, "None"),
                ))
            # Token 9 was presented for a different app although our layer was dropped.
            data.execute("INSERT INTO actual_frame_timeline_slice VALUES (209,9,2,'Other Window',1790,5,'Late Present','None')")

            def run_query(command, **_):
                cursor = data.execute(command[2])
                output = StringIO()
                writer = csv.writer(output)
                writer.writerow(column[0] for column in cursor.description)
                writer.writerows(("[NULL]" if value is None else value for value in row) for row in cursor)
                return output.getvalue()

            with patch.object(presents.subprocess, "check_output", side_effect=run_query):
                frames = presents.query("trace-processor", "trace", 1000, 3000, 50)
                self.assertEqual([row.token for row in frames], [7, 8, 12])
                verdict = presents.attribute(frames, 1000, 3000, 50)
                self.assertEqual([item["token"] for item in verdict["interior_presents"]], [8])
                evidence = presents.surface_activity("trace-processor", "trace", verdict["first"], 1000, 3000)
                self.assertIn((9, "Dropped Frame"),
                              [(item["display_frame_token"], item["present_type"]) for item in evidence])
                data.execute("DELETE FROM actual_frame_timeline_slice WHERE upid=1 AND display_frame_token IN (7,8,12)")
                frames = presents.query("trace-processor", "trace", 1000, 3000, 50)
                self.assertEqual(frames, [])
                with self.assertRaisesRegex(ValueError, "one Native Shell"):
                    presents.attribute(frames, 1000, 3000, 50)

    def test_ready_waits_for_the_complete_screenshot(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            path = folder / "ready.png"
            path.write_bytes(b"unfinished")
            with patch.object(sheet.time, "sleep",
                              side_effect=lambda _: Image.new("RGB", (10, 10)).save(path)) as pause:
                sheet.wait_ready(folder, Mock(poll=Mock(return_value=None)), 5)
                pause.assert_called_once()

    def test_tail_waits_for_a_complete_png_and_live_processes(self):
        class Clock:
            now = 0.0

            def sleep(self, delay):
                self.now += delay
                if self.now >= 0.10 and not sheet.complete_png(path):
                    Image.new("RGB", (10, 10)).save(path)

        with TemporaryDirectory() as temp:
            path = Path(temp) / "settled.png"
            path.write_bytes(b"unfinished")
            recorder = Mock(poll=Mock(return_value=None))
            capture = Mock(poll=Mock(return_value=None))
            clock = Clock()
            with (patch.object(sheet.time, "monotonic", side_effect=lambda: clock.now),
                  patch.object(sheet.time, "sleep", side_effect=clock.sleep)):
                sheet.wait_for_sheet_tail(recorder, capture, path, 3)
                self.assertGreaterEqual(clock.now, 0.10 + sheet.ANDROID_TAIL_SECONDS)
                self.assertLess(clock.now, 1.7)
                with self.assertRaisesRegex(RuntimeError, "complete settled tail"):
                    sheet.wait_for_sheet_tail(recorder, capture, path, 0.20)
                capture.poll.return_value = 0
                before_exit = clock.now
                with self.assertRaisesRegex(RuntimeError, "complete settled tail"):
                    sheet.wait_for_sheet_tail(recorder, capture, path, 3)
                self.assertEqual(clock.now, before_exit)

    def test_pid_requires_a_complete_bounded_line(self):
        read, write = os.pipe()
        with open(read, "rb", buffering=0) as stream, open(write, "wb", buffering=0) as sender:
            sender.write(b"32")
            with patch.object(sheet.select, "select", side_effect=[([stream], [], []), ([], [], [])]):
                with self.assertRaisesRegex(RuntimeError, "complete PID"):
                    sheet.read_pid(stream)
            sender.write(b"321\r\n")
            self.assertEqual(sheet.read_pid(stream), 321)

    def test_guard_refuses_a_reused_pid_for_a_different_guest_path(self):
        command = ["screenrecord", "--time-limit", "40", "/sdcard/owned.mp4"]
        with TemporaryDirectory() as temp:
            entry = Path(temp) / "cmdline"
            script = sheet.stop_command(321, command).replace("/proc/321/cmdline", str(entry))
            script = script.replace("kill -2 321", "echo signaled")
            for tail, status in ((command[-1], 0), ("/sdcard/foreign.mp4", 1)):
                entry.write_bytes(b"\x00".join(arg.encode() for arg in [*command[:-1], tail]) + b"\x00")
                result = subprocess.run(["sh", "-c", script], capture_output=True)
                self.assertEqual(result.returncode, status)
                self.assertEqual(b"signaled" in result.stdout, status == 0)

    def test_handshake_requires_exact_live_recorder_before_acknowledgement(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            status = folder / "status.txt"
            recorder = Mock(poll=Mock(return_value=None))
            child = Mock(poll=Mock(return_value=None))
            owned = ["screenrecord", "--time-limit", "40", "/sdcard/owned.mp4"]
            calls = []

            def check(args, **options):
                self.assertFalse(status.exists())
                self.assertIn("/proc/321/cmdline", args[-1])
                self.assertIn(owned[-1], args[-1])
                self.assertNotIn("kill", args[-1])
                self.assertTrue(0 < options["timeout"] <= 2)
                calls.append(args)
                return Mock(returncode=1 if len(calls) == 1 else 0)

            with (patch.object(sheet, "ios_recorder_status", return_value=status),
                  patch.object(sheet.subprocess, "run", side_effect=check),
                  patch.object(sheet.time, "sleep")):
                sheet.acknowledge_android_recorder(["adb", "-s", "emulator-test"], folder, recorder, child,
                                                   321, owned, BytesIO())
                self.assertEqual(status.read_text(), "transport-ready")
                receipt = json.loads((folder / "recorder-handshake.json").read_text())
                self.assertEqual(receipt["guest_pid"], 321)
                self.assertIn("pending", receipt["first_original_frame"])
                status.unlink()
                child.poll.return_value = 1
                with self.assertRaisesRegex(RuntimeError, "verified live process"):
                    sheet.acknowledge_android_recorder(["adb", "-s", "emulator-test"], folder, recorder, child,
                                                       321, owned, BytesIO())
                self.assertFalse(status.exists())
                self.assertEqual(len(calls), 2)

    def test_archive_ack_is_bound_to_the_current_case(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            ordinary, reverse = (root / f"sheet-diagnostic-{mode}" for mode in ("ordinary", "reverse"))
            with patch.object(sheet, "ios_recorder_status", side_effect=lambda folder: root / f"{folder.name}.txt"):
                for case in (ordinary, reverse):
                    sheet.write_recorder_status(case, "transport-ready")
                sheet.write_recorder_status(ordinary, "recording-archived")
                self.assertEqual(sheet.ios_recorder_status(ordinary).read_text(), "recording-archived")
                self.assertEqual(sheet.ios_recorder_status(reverse).read_text(), "transport-ready")
                self.assertFalse(list(root.glob("*.tmp")))

    def test_marker_free_original_first_frame_must_precede_input(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            raw = folder / "gesture.mp4"
            blank = Image.new("RGB", (400, 800), "#f5f5f5")
            trigger = blank.copy()
            trigger_draw = ImageDraw.Draw(trigger)
            trigger_draw.rounded_rectangle((133, 365, 267, 397), radius=10, outline="#777777")
            trigger_draw.text((200, 380), "Open Sheet", fill="#222222", anchor="mm",
                              font=ImageFont.load_default(size=18))
            before, settled = trigger.copy(), trigger.copy()
            draw = ImageDraw.Draw(before)
            font = ImageFont.load_default(size=24)
            ready_area = draw.textbbox((200, 426), "Ready", font=font, anchor="mm")
            draw.text((200, 426), "Ready", fill="#222222", font=font, anchor="mm")
            ImageDraw.Draw(settled).text((200, 426), "Cycle completed after panel layout",
                                         fill="#222222", font=font, anchor="mm")
            left, top, right, bottom = ready_area
            points = (left, top, right - left, bottom - top, before.width, before.height)
            before_path = folder / ("before_" + "_".join(str(p * 1000) for p in points) + ".png")
            before.save(before_path)
            settled.save(folder / "settled.png")
            # Recorder activity at the left is ignored.
            frame = before.copy()
            ImageDraw.Draw(frame).rectangle((0, 20, 36, 330), fill="#111111")
            for image, codec, expected in ((frame, "JPEG", "observed"), (settled, "PNG", "unverified"),
                                           (blank, "PNG", "unverified"), (trigger, "PNG", "unverified")):
                packet = BytesIO()
                image.save(packet, format=codec, quality=55)
                with patch.object(sheet.subprocess, "check_output", return_value=packet.getvalue()):
                    with self.subTest(image=expected, codec=codec):
                        outcome = sheet.closed_before(raw)
                        self.assertEqual(outcome["status"], expected)
                        if image in (blank, trigger):
                            self.assertEqual(outcome["retained_ready_ink_fraction"], 0.0)
            trigger.save(before_path)
            packet = BytesIO()
            before.save(packet, format="PNG")
            with patch.object(sheet.subprocess, "check_output", return_value=packet.getvalue()):
                with self.assertRaisesRegex(ValueError, "lacks positive Ready"):
                    sheet.closed_before(raw)
                before.save(before_path)
                before_path.rename(folder / "before_0_0_1_1_400000_800000.png")
                with self.assertRaisesRegex(ValueError, "outside the central closed fixture"):
                    sheet.closed_before(raw)

    def test_last_original_needs_completed_closed_content_outside_green_marker(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            raw = root / "gesture.mp4"
            before = Image.new("RGB", (400, 800), "#f5f5f5")
            font = ImageFont.load_default(size=24)
            ImageDraw.Draw(before).text((200, 426), "Ready", fill="#222222", font=font, anchor="mm")
            before.save(root / "before_170000_411000_60000_30000_400000_800000.png")
            settled = Image.new("RGB", before.size, "#f5f5f5")
            ImageDraw.Draw(settled).text((200, 426), "Cycle completed after panel layout",
                                         fill="#222222", font=font, anchor="mm")
            settled.save(root / "settled.png")
            green_only = before.copy()
            ImageDraw.Draw(green_only).rectangle((12, 56, 36, 80), fill="#15803d")
            still_open = settled.copy()
            ImageDraw.Draw(still_open).rectangle((120, 0, 399, 799), fill="white")
            residual = settled.copy()
            ImageDraw.Draw(residual).rectangle((322, 67, 399, 425), fill="#fbfbfb")
            for frame, status in ((settled, "observed"), (green_only, "unverified"),
                                  (still_open, "unverified"), (residual, "unverified")):
                packet = BytesIO()
                frame.save(packet, format="JPEG", quality=55)
                with patch.object(sheet.subprocess, "check_output", return_value=packet.getvalue()) as decode:
                    self.assertEqual(sheet.closed_after(raw, 15)["status"], status)
                    self.assertIn(r"select=eq(n\,14)", decode.call_args.args[0])

    def test_archive_retains_bytes_on_transport_failure(self):
        for failure in (None, "pid", "tail", "stop", "finalize", "pull", "native-exited"):
            with self.subTest(failure=failure), TemporaryDirectory() as temp:
                root = Path(temp)
                ready = root / "ready.png"
                Image.new("RGB", (32, 64), "#eeeeee").save(ready)
                recorder = Mock(stdout=BytesIO(b"321\n"), poll=Mock(return_value=None), wait=Mock(return_value=0))
                capture = Mock(poll=Mock(return_value=0 if failure == "native-exited" else None))
                if failure == "finalize":
                    recorder.wait.side_effect = (subprocess.TimeoutExpired("recorder", 12), 0)
                commands = []

                def command(args, *, timeout, stdout, stderr, check):
                    if args[3] == "pull":
                        commands.append("pull")
                        self.assertEqual(timeout, 10)
                        Path(args[-1]).write_bytes(b"raw recording")
                        if failure == "pull":
                            raise subprocess.TimeoutExpired(args, timeout)
                    elif args[3:5] == ["shell", "rm"]:
                        commands.append("rm")
                        self.assertEqual(timeout, 2)
                    else:
                        commands.append("guarded stop")
                        self.assertEqual(timeout, 5)
                        if failure == "stop":
                            raise subprocess.TimeoutExpired(args, timeout)

                def settle(proc, capture, marker, timeout):
                    self.assertEqual(timeout, 40)
                    if failure == "tail":
                        raise RuntimeError("no settled tail")
                    marker.touch()

                def acknowledge(folder, phase):
                    self.assertEqual(phase, "recording-archived")
                    self.assertEqual((folder / "gesture.mp4").read_bytes(), b"raw recording")
                    self.assertEqual(commands, ["guarded stop", "pull", "rm"])

                with (patch.object(sheet.subprocess, "check_output", return_value=ready.read_bytes()),
                      patch.object(sheet.subprocess, "Popen", return_value=recorder),
                      patch.object(sheet.subprocess, "run", side_effect=command),
                      patch.object(sheet, "read_pid", side_effect=RuntimeError("incomplete PID") if failure == "pid" else None,
                                   return_value=321),
                      patch.object(sheet, "acknowledge_android_recorder"),
                      patch.object(sheet, "write_recorder_status", side_effect=acknowledge) as ack,
                      patch.object(sheet, "wait_for_sheet_tail", side_effect=settle)):
                    if failure:
                        with self.assertRaises(RuntimeError):
                            sheet.record_android("emulator-test", root, capture)
                    else:
                        self.assertEqual(sheet.record_android("emulator-test", root, capture), root / "gesture.mp4")
                    self.assertEqual(ack.call_count, int(failure is None))
                archive = root / ("gesture.mp4.partial" if failure == "pull" else "gesture.mp4")
                self.assertEqual(archive.read_bytes(), b"raw recording")
                self.assertTrue((root / "display.png").is_file())
                self.assertTrue((root / "recorder-adb.log").is_file())
                self.assertTrue(recorder.stdout.closed)
                waits = [call(timeout=12), call(timeout=2)] if failure == "finalize" else [call(timeout=12)]
                self.assertEqual(recorder.wait.call_args_list, waits)
                self.assertEqual(recorder.kill.call_count, int(failure == "finalize"))
                if failure == "pid":
                    recorder.terminate.assert_called_once()
                    self.assertEqual(commands, ["pull"])
                else:
                    self.assertEqual(commands, ["guarded stop", "pull"] + (["rm"] if failure in (None, "native-exited") else []))

    def test_failed_capture_still_reports_retained_original(self):
        with TemporaryDirectory() as temp:
            output = Path(temp)
            runner = Mock(pid=730, poll=Mock(return_value=None), wait=Mock(return_value=0))

            def fail(_device, folder, _runner):
                (folder / "gesture.mp4").write_bytes(b"original recording")
                raise RuntimeError("recorder failed after original pull")

            with (patch.object(sheet.subprocess, "Popen", return_value=runner),
                  patch.object(sheet, "wait_ready"), patch.object(sheet, "record_android", side_effect=fail),
                  patch.object(sheet, "analyze_timestamps", return_value={"frames": 3}) as analyze,
                  patch.object(sheet, "revision", return_value="source"), patch.object(sheet.os, "killpg") as kill):
                self.assertEqual(sheet.capture("android", "emulator-test", output), 1)
            analyze.assert_called_once()
            kill.assert_called_once_with(730, sheet.signal.SIGTERM)
            report = json.loads((output / "report.json").read_text())
            self.assertEqual(report["video"], {"ordinary": {"frames": 3}})
            self.assertEqual((report["capture_status"], report["motion_status"]), ("failed", "unverified"))

    def test_bad_ordinary_analysis_preserves_later_trials_and_fails_report(self):
        for error in (ValueError("duplicate original PTS"), Image.DecompressionBombError("unsafe frame"),
                      Image.DecompressionBombWarning("unsafe native PNG dimensions")):
            with self.subTest(error=error):
                self.assert_later_trials_retained(error)

    def test_real_late_malformed_png_preserves_later_trials(self):
        packet = BytesIO()
        Image.new("RGB", (32, 64), "white").save(packet, format="PNG")
        valid = packet.getvalue()
        # Insert an invalid iCCP transform after IDAT, with a valid chunk CRC.
        tag, payload = b"iCCP", b"profile\x00\x01"
        chunk = struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc32(tag + payload))
        end = valid.rindex(b"IEND") - 4
        damaged = valid[:end] + chunk + valid[end:]
        with Image.open(BytesIO(damaged)) as image:
            self.assertEqual(image.size, (32, 64))
            with self.assertRaisesRegex(SyntaxError, "Unknown compression method"):
                image.crop((0, 0, 12, 12))
        error = ValueError("Malformed native pre-input PNG: Unknown compression method 1 in iCCP chunk")
        self.assert_later_trials_retained(error, damaged=damaged, frame=valid)

    def assert_later_trials_retained(self, error, *, damaged=None, frame=None):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            runner = Mock(poll=Mock(side_effect=(0,)), wait=Mock(return_value=0))
            events = []
            verify_original = sheet.closed_before

            def record(_device, trial, _runner):
                events.append(("record", trial.name))
                raw = trial / "gesture.mp4"
                raw.write_bytes(trial.name.encode())
                if damaged is not None and trial.name.endswith("ordinary"):
                    (trial / "before_14000_34000_4000_3000_32000_64000.png").write_bytes(damaged)
                    (trial / "settled.png").write_bytes(frame)
                return raw

            def analyze(raw):
                events.append(("analyze", raw.parent.name))
                if raw.parent.name.endswith("ordinary") and damaged is None and isinstance(error, ValueError):
                    raise error
                return {"frames": 3, "first_original_pts_seconds": "0.000000"}

            def verify(raw):
                if raw.parent.name.endswith("ordinary"):
                    if damaged is not None:
                        return verify_original(raw)
                    raise error
                return {"status": "observed"}

            with (patch.object(sheet.subprocess, "Popen", return_value=runner) as processes,
                  patch.object(sheet, "wait_ready"),
                  patch.object(sheet, "ios_recorder_status", side_effect=lambda trial: trial / "status.txt"),
                  patch.object(sheet, "record_android", side_effect=record),
                  patch.object(sheet, "analyze_timestamps", side_effect=analyze),
                  patch.object(sheet, "closed_before", side_effect=verify),
                  patch.object(sheet, "closed_after", return_value={"status": "observed"}),
                  patch.object(sheet.subprocess, "check_output", return_value=frame),
                  patch.object(sheet, "revision", return_value="source")):
                self.assertEqual(sheet.capture("android", "emulator-test", folder), 1)
                processes.assert_called_once()
            ordered = [f"sheet-diagnostic-{mode}" for mode in sheet.MODES]
            self.assertEqual(events, [("record", trial) for trial in ordered]
                             + [("analyze", trial) for trial in ordered])
            report = json.loads((folder / "report.json").read_text())
            self.assertEqual((report["capture_status"], report["motion_status"]), ("failed", "unverified"))
            self.assertEqual(report["video"]["ordinary"]["analysis_error"], str(error))
            self.assertEqual(report["video"]["reverse"]["closed_before"]["status"], "observed")
            self.assertEqual(report["video"]["reduced"]["closed_before"]["status"], "observed")
            for trial in ordered:
                self.assertEqual((folder / trial / "gesture.mp4").read_bytes(), trial.encode())


if __name__ == "__main__":
    unittest.main()
