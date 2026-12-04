"""Offline checks for the published standalone Windows Sheet close migration."""

from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import shutil
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch
from zipfile import ZipFile

from windows_sheet_close_review import FIRST_REVIEW_FRAMES, published_manifest, verify_published


ARCHIVE = os.environ.get("NSH_PUBLISHED_CLOSE_SOURCE_ZIP")


def fixture():
    return {
        "schema": 1, "fixture": "sheet-motion", "platform": "windows", "theme": "light", "client_size": [1028, 749],
        "display": {"width": 1440, "height": 900, "refresh_hz": 64, "dpi": 96},
        "recorder": "owned-client-dxgi-output-duplication", "source": "1c385d51a086a771cef00a88a98a3bd9447327be",
        "review": {"run": 47265096469, "attempt": 1,
                   "artifacts": {"first": 15810070267, "repeat": 15810195736, "compare": 15810190926}},
        "frames": FIRST_REVIEW_FRAMES,
    }


class FixtureReference:
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.reference = self.root / "baseline"
        self.manifest = self.reference / "sheet-close" / "fixture.json"
        self.manifest.parent.mkdir(parents=True)


class PublishedManifestTest(FixtureReference, TestCase):
    def test_absence_or_symlink_cannot_enter_published_comparison(self):
        with self.assertRaisesRegex(ValueError, "fixture manifest"):
            published_manifest(self.reference)
        self.manifest.symlink_to(self.root / "missing")
        with self.assertRaisesRegex(ValueError, "fixture manifest"):
            published_manifest(self.reference)

    def test_manifest_checks_strict_schema_and_review_extraction(self):
        for field, value in (("schema", True), ("source", "f" * 40), ("theme", "dark"),
                             ("review", {"run": 42, "attempt": 1, "artifacts": {}})):
            with self.subTest(field=field):
                data = fixture() | {field: value}
                self.manifest.write_text(json.dumps(data))
                with self.assertRaisesRegex(ValueError, "reviewed origin"):
                    published_manifest(self.reference)
        self.manifest.write_text(json.dumps(fixture()).replace('{"schema":', '{"schema": 1, "schema":'))
        with self.assertRaisesRegex(ValueError, "Ambiguous field"):
            published_manifest(self.reference)


@skipUnless(ARCHIVE, "supply the checked 47265096469 first original archive for offline replay")
class PublishedOriginalReplayTest(FixtureReference, TestCase):
    # The archive is real. The future publication pin and comparison receipt are only offline test inputs.
    def prepare(self):
        zip_path = Path(ARCHIVE)
        self.assertEqual(sha256(zip_path.read_bytes()).hexdigest(),
                         "da4958c3ebd8dbe6f25c136c7f8ef55ed4a83ca15b660c3eb53f6b9d02be7eed")
        direct = self.root / "first"
        with ZipFile(zip_path) as source:
            for member in source.infolist():
                parts = PurePosixPath(member.filename).parts
                self.assertEqual(parts[0], "standalone-sheet")
                self.assertNotIn("..", parts)
                if not member.is_dir():
                    output = direct.joinpath(*parts)
                    output.parent.mkdir(parents=True, exist_ok=True)
                    with source.open(member) as original, output.open("xb") as destination:
                        shutil.copyfileobj(original, destination)
        folder = direct / "standalone-sheet/sheet-close"
        self.manifest.write_text(json.dumps(fixture()), encoding="utf-8")
        for phase in FIRST_REVIEW_FRAMES:
            name = f"{phase if phase == 'closing' else 'dd-' + phase}.png"
            shutil.copyfile(folder / name, self.manifest.parent / f"{phase}.png")
        receipt = direct / "standalone-sheet/review-identity.json"
        runner = json.loads(receipt.read_bytes())
        self.env = {"REVIEW_SOURCE": runner["source"], "REVIEW_BASELINE": "e" * 40,
                    "GITHUB_RUN_ID": runner["run"], "GITHUB_RUN_ATTEMPT": runner["attempt"]}
        runner["baseline"] = self.env["REVIEW_BASELINE"]
        runner["fixture_manifest_sha256"] = sha256(self.manifest.read_bytes()).hexdigest()
        receipt.write_text(json.dumps(runner), encoding="utf-8")
        return direct, receipt

    def test_fixed_originals_replay_in_published_verification(self):
        direct, _ = self.prepare()
        with patch.dict(os.environ, self.env):
            self.assertEqual(verify_published(direct, self.reference, self.root / "comparison"), 0)
        data = json.loads((self.root / "comparison/windows-sheet-close-verify.json").read_bytes())
        self.assertEqual(data["status"], "passed")
        self.assertEqual(data["capture"]["selected_raw_index"], 8)
        self.assertEqual(data["capture"]["opening"]["original"]["status"], "unverified")

    def test_reference_bytes_are_bound_to_the_published_proof(self):
        self.prepare()
        original = self.manifest.parent / "closing.png"
        other = self.manifest.parent / "open.png"
        original.write_bytes(other.read_bytes())
        with self.assertRaisesRegex(ValueError, "closing differs from its reviewed original"):
            published_manifest(self.reference)

    def test_capture_must_bind_exact_same_manifest_hash(self):
        direct, receipt = self.prepare()
        mismatched = json.loads(receipt.read_bytes()) | {"fixture_manifest_sha256": "f" * 64}
        receipt.write_text(json.dumps(mismatched))
        with patch.dict(os.environ, self.env), self.assertRaisesRegex(ValueError, "Invalid source"):
            verify_published(direct, self.reference, self.root / "comparison")
