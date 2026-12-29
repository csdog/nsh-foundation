"""Native interaction order and the receipts produced by each host."""

from contextlib import nullcontext
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

import run


def junit_entry(suite, name):
    return ET.SubElement(suite, "testcase", name=name, classname=r".nsh\ui-baseline-native.test.ts")


class NativeReceipts(unittest.TestCase):
    def test_software_keyboard_precedes_hardware_keys_only_on_ios(self):
        search, otp, combo = "input-group-search-submitted", "input-otp-controlled-edited", "combobox-filtered"
        captures = [
            (SimpleNamespace(component=name, label=name, ready=name, state=name, preview=name),
             "phone", theme, Path(f"{name}-{theme}.png"))
            for name in (search, otp, combo) for theme in ("light", "dark")
        ]
        with TemporaryDirectory() as tmp, patch.object(run, "ROOT", Path(tmp)), patch.object(run.shutil, "copyfile"):
            for platform, states in (("ios", (search, combo, otp)), ("android", (search, otp, combo))):
                run.capture_native(platform, captures, None, command_runner=lambda *args, **kwargs: None)
                config = (Path(tmp) / ".nsh/ui-baseline-cases.ts").read_text()
                fixtures = json.loads(config.splitlines()[0].removeprefix("export const cases = ").removesuffix(";"))
                self.assertEqual([f["name"] for f in fixtures],
                                 [f"{state}-{theme}" for state in states for theme in ("light", "dark")])

    def test_status_text_and_duplicates_do_not_count_as_passing(self):
        with TemporaryDirectory() as tmp:
            receipt = Path(tmp) / "host.xml"
            names = ["valid", "skipped", "failed", "error", "message", "duplicate"]
            captures = [(None, None, None, Path(name + ".png")) for name in names]
            suite = ET.Element("testsuite")
            for name in names:
                node = junit_entry(suite, name)
                if name in ("skipped", "failed"):
                    node.set("status", name)
                if name == "error":
                    ET.SubElement(node, "failure")
                if name == "message":
                    node.text = "failure"
                if name == "duplicate":
                    junit_entry(suite, name)
            ET.ElementTree(suite).write(receipt)
            self.assertEqual(run.passing_native_interaction_cases(receipt, captures), {"valid"})

    def test_regular_failure_blocks_batch_but_does_not_suppress_or_supply_focus(self):
        def capture(platform, captures, device, *, diagnostics, junit):
            suite = ET.Element("testsuite")
            focus = captures[0][0].state == "input-focused"
            # Both reports include a stray entry for the other host. Only
            # a matching successful row from the expected host counts.
            other = "dropdown-menu-open" if focus else "input-focused"
            junit_entry(suite, other + "-desktop-dark")
            for _, _, theme, path in captures:
                node = junit_entry(suite, path.stem)
                if theme == "dark":
                    ET.SubElement(node, "failure")
            ET.ElementTree(suite).write(junit)
            raise subprocess.CalledProcessError(1, platform)

        with (
            TemporaryDirectory() as tmp,
            patch.object(sys, "argv", ["run.py", "verify", "--platform", "windows", "--case", "input-focused",
                                      "--case", "dropdown-menu-open", "--output", tmp]),
            patch.object(run, "capture_native", side_effect=capture),
            patch.object(run, "steady_windows_caret", return_value=nullcontext(500)),
            patch.object(run, "snapshot_baselines", return_value=("", set())),
            patch.object(run, "snapshot_shadcn", return_value=({}, "")),
            patch.object(run, "evaluate", return_value=[]) as evaluate,
            patch.object(run, "write_report", return_value=True) as report,
        ):
            self.assertEqual(run.main(), 1)
            self.assertEqual(len(report.call_args.args[-1]), 2)
            self.assertEqual(evaluate.call_args.kwargs["native_interaction_passes"], {
                "actual": {"input-focused-desktop-light", "dropdown-menu-open-desktop-light"},
            })
