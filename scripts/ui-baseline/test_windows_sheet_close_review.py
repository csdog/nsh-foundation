"""Offline checks for close-only routing and the immutable selected checkpoints."""

from contextlib import redirect_stderr
import gzip
from hashlib import sha256
import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import call, patch
from xml.etree import ElementTree
from zipfile import ZipFile

from PIL import Image

from animation import compare, plan
from windows_sheet_close_review import record, run_identity, verify_pair
from wgc_sheet_close import main as capture


SOURCE = "d04c307ce409c0ebdf29740871e702e561cddc96"
BASELINE = "f8ae856f9215bd02ba9e4115f83e674db2ccdb0b"
REVIEW = "refs/heads/baseline-windows-sheet-close-review"
PILOT = os.environ.get("NSH_REVIEW_NEW_DD_ZIP")
PRIOR = os.environ.get("NSH_REVIEW_OLD_DD_ZIP")


class RoutingTests(unittest.TestCase):
    def invoke(self, **overrides):
        with TemporaryDirectory() as scratch:
            output = Path(scratch) / "outputs"
            env = {"MODE": "review", "PLATFORM": "windows", "COMPONENT": "sheet-close",
                   "GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_REF": REVIEW,
                   "BASELINE_REVISION": BASELINE, "GITHUB_OUTPUT": str(output)}
            with patch.dict(os.environ, env | overrides, clear=True):
                plan()
            return dict(line.split("=", 1) for line in output.read_text().splitlines())

    def test_review_creates_only_the_original_pair_slots(self):
        plan_output = self.invoke()
        slots = json.loads(plan_output["matrix"])["include"]
        self.assertEqual([(one["selection"], one["capture"], one["windows_close_review"]) for one in slots],
                         [("sheet-close", "first", True), ("sheet-close", "repeat", True)])

    def test_published_verify_uses_legacy_path(self):
        plan_output = self.invoke(MODE="verify", GITHUB_REF="refs/heads/main", BASELINE_REVISION="1" * 40)
        slot, = json.loads(plan_output["matrix"])["include"]
        self.assertEqual((slot["selection"], slot["capture"]), ("sheet-close", "first"))
        self.assertNotIn("windows_close_review", slot)

    def test_review_rejects_a_full_but_unapproved_sha_on_both_refs(self):
        for ref in (REVIEW, "refs/heads/main"):
            with self.subTest(ref=ref), self.assertRaisesRegex(SystemExit, "fixed published baseline"):
                self.invoke(GITHUB_REF=ref, BASELINE_REVISION="1" * 40)

    def test_recorder_and_comparator_identity_require_the_approved_baseline(self):
        env = {"REVIEW_SOURCE": SOURCE, "REVIEW_BASELINE": "1" * 40,
               "GITHUB_RUN_ID": "1", "GITHUB_RUN_ATTEMPT": "1"}
        with patch.dict(os.environ, env), self.assertRaisesRegex(ValueError, "fixed published baseline"):
            run_identity()

    def test_record_waits_for_bounded_exact_repository_rust_identity(self):
        version = "rustc 1.99.0 (test)\ncommit-hash: full-test-compiler-id\n"
        env = {"REVIEW_SOURCE": SOURCE, "REVIEW_BASELINE": BASELINE, "GITHUB_RUN_ID": "1",
               "GITHUB_RUN_ATTEMPT": "1", "REVIEW_SLOT": "first", "REVIEW_RUNNER": "runner",
               "RUNNER_ENVIRONMENT": "github-hosted", "ImageOS": "windows-2025", "ImageVersion": "image"}
        with (TemporaryDirectory() as scratch, patch.dict(os.environ, env, clear=True),
              patch("windows_sheet_close_review.subprocess.check_output",
                    side_effect=["nsh 0.7.0 (3f8ecd8)\n", version]) as command):
            folder = Path(scratch)
            record(folder)
            self.assertEqual(json.loads((folder / "review-identity.json").read_bytes())["rust"], version.strip())
        self.assertEqual(command.call_args_list, [call(["nsh", "--version"], text=True, timeout=10),
                                                 call(["rustc", "-Vv"], text=True, timeout=120)])

    def test_review_needs_one_explicit_case_approved_ref_and_pinned_baseline(self):
        for settings in ({"COMPONENT": "sheet,sheet-close"}, {"GITHUB_EVENT_NAME": "pull_request"},
                         {"BASELINE_REVISION": "main"}, {"GITHUB_REF": "refs/heads/untrusted"},
                         {"MODE": "publish", "GITHUB_REF": "refs/heads/main"}):
            with self.subTest(settings=settings), self.assertRaises(SystemExit):
                self.invoke(**settings)

    def test_capture_never_combines_slots_or_falls_back(self):
        base = ["wgc_sheet_close.py", "--probe", "unused", "--review-slot", "first"]
        for flags in ([], ["--standalone-sheet"], ["--standalone-sheet", "--owned-desktop-only"],
                      ["--standalone-sheet", "--owned-desktop-only", "--owned-desktop-probe", "unused", "--repeat"]):
            with self.subTest(flags=flags), patch("sys.argv", base + flags), redirect_stderr(io.StringIO()):
                with self.assertRaisesRegex(SystemExit, "2"):
                    capture()


@unittest.skipUnless(PILOT, "supply the checked newer raw DD ZIP for offline contract replay")
class OriginalReplayTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {"REVIEW_SOURCE": SOURCE, "REVIEW_BASELINE": BASELINE,
                                                 "GITHUB_RUN_ID": "1", "GITHUB_RUN_ATTEMPT": "1"}))

    def prepare(self, archive, slot, *, runner=None):
        dest = self.root / slot / "standalone-sheet"
        dest.mkdir(parents=True)
        with ZipFile(archive) as original:
            plan_member = next(name for name in original.namelist() if name.endswith("/capture-plan.json"))
            prefix = plan_member.removesuffix("capture-plan.json")
            for member in original.namelist():
                if not member.startswith(prefix):
                    continue
                name = member.removeprefix(prefix)
                if (name.startswith((f"{slot}/sheet-close/", "held-desktop-")) and not name.endswith("/")
                        or name in ("capture-plan.json", "native-test.xml")):
                    path = dest / name.removeprefix(slot + "/")
                    self.assertTrue(path.resolve().is_relative_to(dest))
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(original.read(member))
        plan_file = dest / "capture-plan.json"
        plan_data = json.loads(plan_file.read_bytes())
        plan_data["cases"] = {f"sheet-close-{slot}": plan_data["cases"][f"sheet-close-{slot}"]}
        plan_file.write_text(json.dumps(plan_data))
        junit = ElementTree.parse(dest / "native-test.xml")
        suite = junit.getroot()[0]
        for case in list(suite):
            if case.get("name") != f"sheet-close-{slot}-light-motion":
                suite.remove(case)
        junit.getroot().set("tests", "1")
        suite.set("tests", "1")
        junit.write(dest / "native-test.xml")
        # Synthetic split-slot metadata tests the file contract only. It is never release evidence.
        (dest / "review-identity.json").write_text(json.dumps(run_identity() | {
            "slot": slot, "runner": runner or f"offline-{slot}", "runner_environment": "github-hosted",
            "image": "offline", "image_version": "offline", "rust": "offline", "nsh": "nsh 0.7.0 (3f8ecd8)",
        }))
        return dest

    def compare(self):
        return verify_pair(self.root / "first", self.root / "repeat", self.root / "comparison")

    def test_unverified_opening_is_explicit_in_close_only_success(self):
        for slot in ("first", "repeat"):
            self.prepare(PILOT, slot)
        alternate = self.root / "repeat/standalone-sheet/sheet-close/samples/closing/alternate.png"
        alternate.parent.mkdir(parents=True, exist_ok=True)
        alternate.write_bytes((self.root / "first/standalone-sheet/sheet-close/closing.png").read_bytes())

        def compare_selected(platform, component, first, repeat, output):
            for root in (first, repeat):
                only_case, = root.iterdir()
                self.assertEqual({path.name for path in only_case.iterdir()}, {"open.png", "closing.png", "settled.png"})
            return compare(platform, component, first, repeat, output)

        with patch("windows_sheet_close_review.compare", side_effect=compare_selected):
            self.assertEqual(self.compare(), 0)
        checked = json.loads((self.root / "comparison/windows-sheet-close-review.json").read_bytes())
        self.assertEqual([r["selected_raw_index"] for r in checked["slots"].values()], [8, 8])
        self.assertEqual([r["opening"]["original"]["status"] for r in checked["slots"].values()],
                         ["unverified", "unverified"])

    def test_same_runner_rejected_before_admission(self):
        for slot in ("first", "repeat"):
            self.prepare(PILOT, slot, runner="same")
        with self.assertRaisesRegex(ValueError, "distinct runners"):
            self.compare()

    def test_wrong_source_rejected(self):
        for slot in ("first", "repeat"):
            self.prepare(PILOT, slot)
        with patch.dict(os.environ, {"REVIEW_SOURCE": "1" * 40}), self.assertRaisesRegex(ValueError, "Invalid source"):
            self.compare()

    def test_altered_selected_png_rejected_even_with_its_original_still_archived(self):
        for slot in ("first", "repeat"):
            self.prepare(PILOT, slot)
        repeat = self.root / "repeat/standalone-sheet/sheet-close"
        (repeat / "closing.png").write_bytes((repeat / "open.png").read_bytes())
        with self.assertRaisesRegex(ValueError, "not its original"):
            self.compare()

    def test_duplicate_original_rgb_cannot_replace_the_first_matching_index(self):
        self.prepare(PILOT, "first")
        desktop = self.prepare(PILOT, "repeat") / "sheet-close/desktop-duplication"
        report_path = desktop / "report.json"
        report = json.loads(report_path.read_bytes())
        close = report["phases"]["closing"]
        original = close["selected_raw_index"]
        later = max(index for index in close["original_indices"][1:-1] if index > original)
        packed = desktop / "client.bgra.gz"
        frames = bytearray(gzip.decompress(packed.read_bytes()))
        stride = 1028 * 749 * 4
        frames[later * stride:(later + 1) * stride] = frames[original * stride:(original + 1) * stride]
        updated = gzip.compress(frames)
        packed.write_bytes(updated)
        report["original_client_sha256"] = sha256(frames).hexdigest()
        report["packed_client_sha256"] = sha256(updated).hexdigest()
        close["selected_raw_index"] = later
        report_path.write_text(json.dumps(report))
        with self.assertRaisesRegex(ValueError, "first original matching the selector"):
            self.compare()

    @unittest.skipUnless(PRIOR, "supply the checked previous raw DD ZIP")
    def test_ineligible_pair_keeps_preselected_repeat_and_cannot_pick_alternative(self):
        prior_source = "1ffc896d8081292c60869354bdbade1e33a65115"
        with patch.dict(os.environ, {"REVIEW_SOURCE": prior_source}):
            self.prepare(PRIOR, "first")
            repeat = self.prepare(PRIOR, "repeat") / "sheet-close"
            alternate = repeat / "samples/closing/offline-perfect-match.png"
            alternate.parent.mkdir(parents=True, exist_ok=True)
            alternate.write_bytes((self.root / "first/standalone-sheet/sheet-close/closing.png").read_bytes())
            # The earlier recorder did not yet emit d04c307's copy receipt. Assert the failure
            # cannot be waived as part of a normal review, regardless of an attractive PNG.
            with self.assertRaisesRegex(ValueError, "capture mode"):
                self.compare()

    def test_one_close_difference_fails_the_whole_pair(self):
        for slot in ("first", "repeat"):
            self.prepare(PILOT, slot)

        def compare_stages(_root, slot, _identity, selected):
            selected.mkdir(parents=True)
            for phase in ("open", "closing", "settled"):
                color = "black" if phase == "closing" and slot == "repeat" else "white"
                Image.new("RGB", (1028, 749), color).save(selected / f"{phase}.png")
            return {"client": [8, 31, 1036, 780]}

        with patch("windows_sheet_close_review.verify_slot", side_effect=compare_stages):
            self.assertEqual(self.compare(), 1)
        checked = json.loads((self.root / "comparison/windows-sheet-close-review.json").read_bytes())
        self.assertEqual(checked["status"], "failed")
