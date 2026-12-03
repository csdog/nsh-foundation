from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from animation import index, selection


class AnimationIndexTest(TestCase):
    def test_published_standalone_checkpoints_keep_their_index_entries(self):
        standalone = {
            "windows": {"sheet-close": ("open", "closing", "settled")},
            "android": {
                "drawer-cancel": ("before", "held-display", "settled"),
                "drawer-cancel-up": ("before", "held-display", "settled"),
                "drawer-cancel-no-move": ("before", "held-display", "settled"),
            },
        }
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            for platform, cases in standalone.items():
                for case, phases in cases.items():
                    folder = root / "animations" / platform / case
                    folder.mkdir(parents=True)
                    for phase in phases:
                        (folder / f"{phase}.png").touch()
                    self.assertNotIn(case, selection(platform, ""))

            index(root)
            first_index = (root / "animations" / "Index.md").read_text()
            index(root)
            self.assertEqual(first_index, (root / "animations" / "Index.md").read_text())

            for platform, cases in standalone.items():
                for case, phases in cases.items():
                    link = f"[{case}](./{platform}/{case}/Index.md)"
                    self.assertIn(f"{link} | {len(phases)} |", first_index)
                    case_index = (root / "animations" / platform / case / "Index.md").read_text()
                    for phase in phases:
                        self.assertIn(f"![{phase}](./{phase}.png)", case_index)
