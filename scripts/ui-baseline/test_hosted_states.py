from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from PIL import Image

from report import attach_hosted_states
from run import native_fixture_size, reference_image


class HostedStates(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        captures = {}
        for theme, color in (("dark", "black"), ("light", "white")):
            image = self.root / f"drawer-open-{theme}.png"
            Image.new("RGB", (8, 4), color).save(image)
            captures[image.name] = dict(sha256=sha256(image.read_bytes()).hexdigest(),
                                        theme=theme, viewport=dict(width=8, height=4))
        (self.root / "manifest.json").write_text(json.dumps(dict(captures=captures)))
        self.row = dict(name="drawer-open-desktop-light", theme="light", profile="desktop",
                        platform="windows", status="failed", files={})

    def test_diagnostic_only(self):
        attach_hosted_states(self.root, [self.row], self.root)
        self.assertEqual(self.row["status"], "failed")
        self.assertTrue((self.root / self.row["files"]["hosted"]).is_file())

    def test_pinned_reference_and_provenance_survive(self):
        pinned = dict(shadcn="pinned/image.png", source="pinned/coverage.json")
        self.row["files"].update(pinned)
        attach_hosted_states(self.root, [self.row], self.root)
        for key, value in pinned.items():
            self.assertEqual(self.row["files"][key], value)
        self.assertTrue((self.root / self.row["files"]["hosted_source"]).is_file())

    def test_reject_broken_other_theme(self):
        (self.root / "drawer-open-dark.png").write_bytes(b"bad")
        with self.assertRaises(ValueError):
            attach_hosted_states(self.root, [self.row], self.root)

    def test_skip_mobile_drawer(self):
        with self.assertRaises(ValueError):
            attach_hosted_states(self.root, [dict(self.row, platform="ios")], self.root)
        self.assertIsNone(reference_image(SimpleNamespace(name="drawer-open"), "dark", "linux"))

    def test_tabs_uses_content_demo(self):
        case = SimpleNamespace(name="tabs", component="tabs", variant="default", screenshot_state="initial")
        self.assertEqual(reference_image(case, "light", "android"), "tabs/tabs-demo-initial-light.png")

    def test_native_popover_canvas(self):
        self.assertEqual(native_fixture_size("windows", "popover-edge"), (1022, 688))
        self.assertEqual(native_fixture_size("linux", "popover-edge"), (1280, 900))
        self.assertEqual(native_fixture_size("windows", "switch-on"), (384, 480))
