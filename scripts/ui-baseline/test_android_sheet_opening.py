"""Check Android Sheet opening pose selection without a simulator."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from PIL import Image, ImageDraw

from native_motion import (SHEET_FRAME_FAILURE, RecordedAndroidSheetOpening, android_sheet_opening_panel,
                           comparable, recapture_sheet, recorded_android_sheet_opening, sheet_follow_up,
                           sheet_opening_gap, sheet_transition)


WIDTH, HEIGHT = 400, 600


def pose(shade, panel=None, edge=None):
    image = Image.new("L", (WIDTH, HEIGHT), shade)
    if panel is not None:
        ImageDraw.Draw(image).rectangle((edge, 0, WIDTH - 1, HEIGHT - 1), fill=panel)
    return image


def detached_stripe(luma):
    image = pose(214, 216, 350)
    draw = ImageDraw.Draw(image)
    for percent in (24, 32, 53, 65):
        y = HEIGHT * percent // 100
        draw.rectangle((139, y, 143, y), fill=luma)
    return image


class SheetOpeningPose(unittest.TestCase):
    def select(self, first, second, *, order=((1, 1), (2, 2)), stable=3, require_connected=False):
        with TemporaryDirectory() as folder:
            names = []
            for index, image in enumerate((pose(254), first, second, pose(174, 254, 100))):
                path = Path(folder) / f"{index}.png"
                image.save(path)
                names.append(path)
            return android_sheet_opening_panel(names, 0, 3, order, 1, stable, require_connected=require_connected)

    def test_weak_motion_uses_capture_fade_to_choose_midpoint(self):
        self.assertEqual(self.select(pose(238, 240, 142), pose(222, 224, 139)), 2)
        self.assertEqual(self.select(pose(223, 225, 142), pose(214, 216, 139)), 2)
        self.assertEqual(self.select(pose(214, 216, 142), pose(214, 216, 139),
                                     order=((1, 2), (2, 1))), 2)

    def test_stronger_existing_pose_and_phase_gate_win(self):
        self.assertEqual(self.select(pose(237, 241, 142), pose(214, 216, 139)), 1)
        self.assertIsNone(self.select(pose(238, 240, 142), pose(214, 216, 139), stable=2))

    def test_weak_pose_without_clear_translated_edge_is_not_a_panel(self):
        early = pose(238, 240, 142)
        weak = pose(214, 216, 139)
        row = HEIGHT * 53 // 100
        ImageDraw.Draw(weak).rectangle((0, row, WIDTH - 1, row), fill=214)
        for inconsistent in (weak, pose(214), pose(214, 216, 100), pose(214, 216, 201)):
            with self.subTest(pose=inconsistent):
                self.assertIsNone(self.select(early, inconsistent))

    def test_bright_stripe_with_detached_fill_is_not_a_panel(self):
        early = pose(238, 240, 142)
        self.assertIsNone(self.select(early, detached_stripe(216)))

        # Global fill can still look sufficient with a large gap after the
        # initial stripe. The panel needs to be connected to the edge.
        interrupted = pose(214, 216, 139)
        ImageDraw.Draw(interrupted).rectangle((145, 0, 165, HEIGHT - 1), fill=214)
        self.assertIsNone(self.select(early, interrupted))

    def test_new_check_rejects_strong_detached_stripe_without_changing_old_selection(self):
        for luma in (218, 219, 222):
            with self.subTest(luma=luma):
                stripe = detached_stripe(luma)
                self.assertEqual(self.select(pose(238), stripe), 2)
                self.assertIsNone(self.select(pose(238), stripe, require_connected=True))
                self.assertEqual(self.select(pose(218, 224, 142), stripe, require_connected=True), 1)


def samples(*times):
    return [{"pts_time": point, "best_effort_timestamp_time": point} for point in times]


def recording(folder, poses, timeline):
    frames = folder / "frames"
    frames.mkdir(parents=True)
    names = []
    for index, image in enumerate(poses, 1):
        name = frames / f"{index:05d}.png"
        image.save(name)
        names.append(name)
    poses[0].save(folder / "before.png")
    poses[-1].save(folder / "settled.png")
    return sheet_transition(folder, names, [comparable(name) for name in names], timeline, "opening", True)


class RecordedSheetOpening(unittest.TestCase):
    def test_single_pose_cluster_can_trigger_strict_recovery(self):
        poses = [pose(254), pose(253), pose(246), pose(246), pose(246), pose(174, 254, 100)]
        timeline = samples("0.000000", "0.050000", "0.167111", "0.338955", "0.382933", "0.419000")
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            self.assertEqual(recording(folder, poses, timeline), 1)
            with patch("native_motion.original_video_samples", return_value=timeline):
                self.assertIsNone(sheet_opening_gap(folder))
                strict, reason = sheet_follow_up(folder, 1, [SHEET_FRAME_FAILURE])
                self.assertTrue(strict)
                self.assertIn("171.844 ms", reason)
                (folder / "opening.png").write_bytes((folder / "settled.png").read_bytes())
                self.assertIsNone(sheet_follow_up(folder, 1, [SHEET_FRAME_FAILURE]))

    def test_legacy_path_wins_and_other_failures_never_enter_panel_recovery(self):
        folder = Path("unused")
        lone_failure = [SHEET_FRAME_FAILURE]
        with (patch("native_motion.sheet_opening_gap", return_value=0.200) as legacy,
              patch("native_motion.recorded_android_sheet_opening") as opening):
            self.assertEqual(sheet_follow_up(folder, 1, lone_failure),
                             (False, "One opening pose was bracketed by endpoint frames with an adjacent original PTS gap of 200.000 ms."))
            legacy.assert_called_once_with(folder)
            opening.assert_not_called()
        with (patch("native_motion.sheet_opening_gap", return_value=None),
              patch("native_motion.recorded_android_sheet_opening") as opening):
            for evidence in (None, RecordedAndroidSheetOpening(None, False, 0.099),
                             RecordedAndroidSheetOpening(1, True, 0.250), RecordedAndroidSheetOpening(1, False, 0.250)):
                opening.return_value = evidence
                self.assertIsNone(sheet_follow_up(folder, 1, lone_failure))
            opening.return_value = RecordedAndroidSheetOpening(None, False, 0.200)
            self.assertEqual(sheet_follow_up(folder, 2, []),
                             (True, "No opening frame showed a verified moving panel, and adjacent original frames in the opening interval were 200.000 ms apart."))
            opening.reset_mock()
            for changes, failures in ((1, []), (1, [*lone_failure, "Carousel failed"]), (2, lone_failure), (0, lone_failure)):
                self.assertIsNone(sheet_follow_up(folder, changes, failures))
            opening.assert_not_called()

    def test_legacy_gap_uses_immediate_lone_pose_neighbors(self):
        timeline = samples("0.000000", "0.220000", "0.253000")
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            recording(folder, [pose(254), pose(214), pose(174, 254, 100)], timeline)
            with patch("native_motion.original_video_samples", return_value=timeline):
                self.assertEqual(sheet_opening_gap(folder), 0.220)
                self.assertEqual(recorded_android_sheet_opening(folder), (None, False, 0.033))

    def test_gap_uses_original_adjacent_opening_frames_and_selected_png(self):
        timeline = samples("0.000000", "0.200000", "0.300000", "0.319000")
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            poses = [pose(254), pose(240), pose(234), pose(174, 254, 100)]
            self.assertGreaterEqual(recording(folder, poses, timeline), 2)
            with patch("native_motion.original_video_samples", return_value=timeline):
                self.assertEqual(recorded_android_sheet_opening(folder), (None, False, 0.100))
                self.assertIsNone(sheet_opening_gap(folder))
                (folder / "opening.png").write_bytes((folder / "settled.png").read_bytes())
                self.assertIsNone(recorded_android_sheet_opening(folder))

    def test_mismatched_missing_and_non_monotonic_pts_are_ineligible(self):
        timeline = samples("0.000000", "0.200000", "0.300000", "0.319000")
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            recording(folder, [pose(254), pose(240), pose(234), pose(174, 254, 100)], timeline)
            wrong_pts = samples("0.000000", "0.200000", "0.300000", "0.319000")
            wrong_pts[1]["pts_time"] = "0.190000"
            duplicate = samples("0.000000", "0.200000", "0.200000", "0.319000")
            for invalid in (wrong_pts, duplicate, timeline[:-1]):
                with self.subTest(timeline=invalid), patch("native_motion.original_video_samples", return_value=invalid):
                    self.assertIsNone(recorded_android_sheet_opening(folder))

    def test_recapture_requires_physical_panel_only_for_new_reason(self):
        timeline = samples("0.000000", "0.200000", "0.300000", "0.319000")
        first_poses = [pose(254), pose(240), pose(234), pose(174, 254, 100)]
        physical_poses = [pose(254), pose(240), pose(218, 220, 140), pose(174, 254, 100)]
        different_connected_pose = [pose(254), pose(224, 226, 140), detached_stripe(222), pose(174, 254, 100)]
        for require_panel, repeat_poses, allowed in (
                (False, first_poses, True), (True, first_poses, False), (True, physical_poses, True),
                (True, different_connected_pose, False)):
            with self.subTest(require_panel=require_panel, allowed=allowed), TemporaryDirectory() as temp:
                output = Path(temp)
                evidence = output / "evidence"
                evidence.mkdir()
                recording(output / "sheet", first_poses, timeline)
                original = (output / "sheet/opening.png").read_bytes()
                (output / "native-test.xml").write_text("test result")
                (output / "report.md").write_text("report")
                runner = Mock()
                runner.wait.return_value = 0

                def capture(*args, **kwargs):
                    repeat = evidence / "repeat/android"
                    recording(repeat / "sheet", repeat_poses, timeline)
                    (repeat / "native-test.xml").write_text("retry result")
                    if repeat_poses is different_connected_pose:
                        observed = recorded_android_sheet_opening(repeat / "sheet")
                        self.assertEqual(observed.connected, 1)
                        self.assertFalse(observed.selected_is_connected)
                    return runner

                with (patch("native_motion.subprocess.Popen", side_effect=capture) as launch,
                      patch("native_motion.passing_motion_junit", return_value=True),
                      patch("native_motion.original_video_samples", return_value=timeline)):
                    if allowed:
                        recapture_sheet(output, "emulator", evidence, set(), require_panel=require_panel)
                    else:
                        with self.assertRaisesRegex(RuntimeError, "verified moving panel"):
                            recapture_sheet(output, "emulator", evidence, set(), require_panel=require_panel)
                launch.assert_called_once()
                runner.wait.assert_called_once_with(timeout=240)
                self.assertEqual((evidence / "first-attempt/sheet/opening.png").read_bytes(), original)
                retry = (evidence / "repeat/android/sheet/opening.png").read_bytes()
                self.assertEqual((output / "sheet/opening.png").read_bytes(), retry if allowed else original)


if __name__ == "__main__":
    unittest.main()
