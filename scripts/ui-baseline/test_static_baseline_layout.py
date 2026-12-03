"""Replay static baselines across the component directory migration."""

from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from baseline_layout import static_baseline_paths
from run import snapshot_baselines


class StaticBaselineLayoutTest(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
