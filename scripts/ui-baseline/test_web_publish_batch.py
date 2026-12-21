import unittest
from unittest.mock import patch
from pathlib import Path

from publish import merged_labels, web_manifest


class WebBatch(unittest.TestCase):
    def test_only_merged_main_labels_at_pushed_sha(self):
        pr = dict(merged_at="today", base={"ref": "main"}, merge_commit_sha="abc",
                  labels=[{"name": "publish:web:all-components"}, {"name": "bug"}])
        pulls = [pr, dict(pr, merged_at=None), dict(pr, base={"ref": "other"}),
                 dict(pr, merge_commit_sha="def")]
        self.assertEqual(merged_labels(pulls, "abc"), ["publish:web:all-components"])
        self.assertEqual(merged_labels(pulls, "unknown"), [])

    def test_interaction_has_owning_component(self):
        manifest = web_manifest(Path(__file__).with_name("run.py"))
        self.assertEqual(manifest["carousel-next-phone-dark.png"], "carousel")
        self.assertEqual(manifest["blocks-desktop-dark.png"], "blocks")

    @patch("publish.subprocess.check_output")
    def test_duplicate_case_fails(self, output):
        output.return_value = """[{"name":"a","component":"a","profiles":["phone","phone"],
                                   "themes":["light"]}]"""
        with self.assertRaises(SystemExit):
            web_manifest("run.py")

    @patch("index.subprocess.check_output")
    def test_page_inventory_stays_separate(self, output):
        from tempfile import TemporaryDirectory
        from index import generate

        with TemporaryDirectory() as folder:
            root = Path(folder)
            page = root / "web/page-review"
            page.mkdir(parents=True)
            (page / "Index.md").write_text("original")
            (page / "example.png").touch()
            output.side_effect = ["160000 commit abc", "", "[]"] * 2
            generate(root, ["web"])
            self.assertEqual((page / "Index.md").read_text(), "original")
            for index in [root / "Index.md", root / "web/Index.md"]:
                self.assertIn("page-review/Index.md", index.read_text())
            (root / "web/unknown.png").touch()
            with self.assertRaisesRegex(ValueError, "Unindexed web screenshots"):
                generate(root, ["web"])
