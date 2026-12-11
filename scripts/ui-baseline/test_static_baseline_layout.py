"""Replay static baselines across the component directory migration."""

from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import run
from baseline_layout import static_baseline_paths
from run import snapshot_baselines


class StaticBaselineLayoutTest(unittest.TestCase):
    def test_page_reviews_are_outside_the_regular_web_inventory(self):
        regular = "web/create/create-desktop-light.png"
        standalone = "web/blocks/blocks-phone-dark.png"
        page_review = "web/page-review/create/scrollbars/preview-01/desktop-light/top.png"
        paths = (regular, standalone, page_review)
        args = SimpleNamespace(platform="web", baselines=Path("baselines"))

        with patch.object(run, "git", return_value="\n".join(paths)):
            self.assertEqual(run.baseline_files(args, "approved"), {regular, standalone})

        with TemporaryDirectory() as scratch:
            for name in paths:
                path = Path(scratch) / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
            with patch.object(run, "GOLDENS", Path(scratch)):
                self.assertEqual(run.baseline_files(args, None), {regular, standalone})

    def test_android_replays_originals_from_the_requested_git_revision(self):
        filename = "dropdown-menu-open-phone-dark.png"
        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            repo = root / "baselines"

            def git(*args):
                return subprocess.check_output(
                    ["git", "-C", repo, *args], stderr=subprocess.PIPE, text=True,
                ).strip()

            repo.mkdir()
            git("init", "--quiet")
            git("config", "user.name", "Baseline test")
            git("config", "user.email", "baseline@example.invalid")
            grouped, flat = static_baseline_paths("android", "dropdown-menu", filename)
            self.assertEqual(grouped.as_posix(), f"android/dropdown-menu/{filename}")
            self.assertEqual(flat.as_posix(), f"android/{filename}")
            (repo / flat).parent.mkdir()
            (repo / flat).write_bytes(b"original")
            git("add", ".")
            git("commit", "--quiet", "-m", "Flat Android baseline")
            old = git("rev-parse", "HEAD")
            (repo / grouped).parent.mkdir()
            git("mv", str(flat), str(grouped))
            git("commit", "--quiet", "-m", "Group Android baseline")
            new = git("rev-parse", "HEAD")
            # The worktree is intentionally different from both pinned commits.
            (repo / grouped).write_bytes(b"uncommitted")

            args = SimpleNamespace(platform="android", baselines=repo)
            case = SimpleNamespace(component="dropdown-menu")
            captures = [(case, "phone", "dark", Path(filename))]
            for revision, source in ((old, flat), (new, grouped)):
                output = root / revision
                self.assertEqual(snapshot_baselines(args, captures, output, revision), (revision, {str(source)}))
                self.assertEqual((output / "expected" / filename).read_bytes(), b"original")
            (repo / flat).write_bytes(b"duplicate")
            git("add", str(flat))
            git("commit", "--quiet", "-m", "Conflicting layout")
            with self.assertRaisesRegex(ValueError, "Duplicate stored screenshots"):
                snapshot_baselines(args, captures, root / "duplicate", git("rev-parse", "HEAD"))

    def test_all_platforms_have_grouped_and_legacy_paths(self):
        for platform in ("web", "linux", "windows", "android", "ios"):
            self.assertEqual(
                tuple(str(path) for path in static_baseline_paths(platform, "button", "button.png")),
                (f"{platform}/button/button.png", f"{platform}/button.png"),
            )

    def test_only_approved_standalone_cases_join_default_native_verification(self):
        class SnapshotReached(Exception):
            pass

        approved = {"linux/slider/slider-disabled-desktop-light.png"}
        with TemporaryDirectory() as scratch:
            argv = ["run.py", "verify", "--platform", "linux", "--output", scratch]
            with patch.object(sys, "argv", argv), patch.object(run, "baseline_files", return_value=approved):
                with patch.object(run, "snapshot_baselines", side_effect=SnapshotReached) as snapshot:
                    with self.assertRaises(SnapshotReached):
                        run.main()

        captures = snapshot.call_args.args[1]
        names = {case.name for case, _, _, _ in captures}
        self.assertIn("slider-disabled", names)
        self.assertNotIn("slider-keyboard-value-changed", names)


if __name__ == "__main__":
    unittest.main()
