"""Source-format checks for the owned Android Drawer density diagnostic."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import unittest

PATH = Path(__file__).with_name("android-cancel") / "redraw" / "density-preflight.py"
SPEC = spec_from_file_location("density_preflight", PATH)
CANARY = module_from_spec(SPEC)
SPEC.loader.exec_module(CANARY)


def process(pid, density, *, cached=False, package=b"com.android.systemui"):
    # ProcessList supplies four spaces; WindowProcessController adds a fifth for this field.
    return (b"  *PERS* UID 1000 ProcessRecord{5b38290 " + pid + b":" + package + b"/1000}\n"
            b"     mLastReportedConfiguration=" + (b"(cached) " if cached else b"")
            + b"{1.0 en_US sw411dp " + density + b"dpi port finger}\n")


class ReportedDensityTest(unittest.TestCase):
    def test_android_15_process_dump_indent(self):
        self.assertTrue(CANARY.reported_density(process(b"4218", b"421"), b"4218", 421))

    def test_other_process_cannot_supply_the_density(self):
        actual = process(b"4218", b"420")
        other = process(b"7921", b"421", package=b"com.google.android.apps.nexuslauncher")
        self.assertFalse(CANARY.reported_density(actual + other, b"4218", 421))
        self.assertFalse(CANARY.reported_density(other, b"4218", 421))

    def test_duplicate_process_and_configuration_are_ambiguous(self):
        actual = process(b"4218", b"421")
        dupe_field = process(b"4218", b"420", cached=True).splitlines(keepends=True)[1]
        self.assertFalse(CANARY.reported_density(actual + actual, b"4218", 421))
        self.assertFalse(CANARY.reported_density(actual + dupe_field, b"4218", 421))

    def test_cached_configuration_is_not_current(self):
        self.assertFalse(CANARY.reported_density(process(b"4218", b"421", cached=True), b"4218", 421))


if __name__ == "__main__":
    unittest.main()
