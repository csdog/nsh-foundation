import contextlib
import io
import unittest

from impact import affected, matrix_for
from publish import PLATFORMS


class Impact(unittest.TestCase):
    def test_owners(self):
        self.assertEqual(affected([
            "crates/components/src/alert_dialog/alert_dialog.rs",
            "crates/components/src/avatar/avatar_tsx.rs",
            "apps/docs/src/examples/alert_dialog_examples/demo_rust.rs",
        ], {"alert-dialog", "avatar"}), {"alert-dialog", "avatar"})

    def test_shared_or_unknown_forces_full(self):
        for path in ("Cargo.lock", "nsh.json", "apps/docs/web/fonts/demo.woff2",
                     "apps/docs/src/docs.rs", "crates/foundation-core/src/theme.rs",
                     "crates/components/src/new_component/new_component.rs"):
            self.assertIsNone(affected(["crates/components/src/avatar/avatar.rs", path], {"avatar"}))
        self.assertEqual(affected(["README.md"], set()), set())

    def test_separate_read_only_suites(self):
        inventory = {p: [
            dict(name="accordion-standalone-expanded", component="accordion", scope="fixtures"),
            dict(name="accordion", component="accordion", scope="pages"),
            dict(name="button", component="button", scope="fixtures"),
        ] for p in PLATFORMS}
        jobs = matrix_for(inventory, {"accordion"})
        self.assertEqual(len(jobs), 10)
        self.assertEqual(len({(r["platform"], r["suffix"]) for r in jobs}), 10)
        self.assertTrue(all(r["mode"] == "verify" and "button" not in r["case"] for r in jobs))
        self.assertEqual(sum(len(r["case"].split(",")) for r in matrix_for(inventory, None)), 15)
        self.assertEqual(matrix_for(inventory, set()), [])

    def test_unavailable_mobile_coverage_is_explicit(self):
        inventory = {"web": [dict(name="tooltip", component="tooltip", scope="fixtures")],
                     "android": [], "ios": []}
        for owners in (None, {"tooltip"}):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                jobs = matrix_for(inventory, owners)
            self.assertEqual([job["platform"] for job in jobs], ["web"])
            for platform in ("android", "ios"):
                self.assertIn(f"No static coverage on {platform} for tooltip", output.getvalue())
