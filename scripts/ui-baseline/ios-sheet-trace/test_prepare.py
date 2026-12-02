"""Local P3 path-scoping and exact archive staging checks."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import sys

import prepare_sheet_host as module

archive = Path(sys.argv[1])
patch = Path(__file__).with_name("nsh-0.7.0-sheet-motion-trace.patch")
inputs = module.verified_inputs(archive, patch)
def rejected(callback, note):
    try:
        callback()
    except ValueError as error:
        assert note in str(error), (note, error)
    else:
        raise AssertionError("expected rejection")

with TemporaryDirectory(prefix="nsh-ios-sheet-source-", dir=os.environ.get("TEST_TMPDIR")) as tmp:
    private = Path(tmp)
    module.prepare(private, private / "project", Path("/mock/cargo"), *inputs)
    state = json.loads((private / "state.json").read_text())
    original = Path(state["crate"])
    manifest = private / "project" / ".nsh" / "rust" / "ios-host" / "Cargo.toml"
    assert Path(state["workspace"]) == manifest.parent.parent / "Cargo.toml"
    assert (private / "cargo").resolve() == Path(module.__file__)
    assert "src/sheet_motion_trace.rs" in state["files"]
    assert "SIMCTL_CHILD_NSH_IOS_TOUCH_TRACE_DIR" not in Path(module.__file__).read_text()
    assert module.TARGET == "aarch64-apple-ios-sim"
    cargo = {
        "packages": [{"id": "host", "name": "fake-ios-host", "manifest_path": str(manifest)},
                     {"name": "nsh-platform-ios", "id": "renderer", "version": "0.7.0", "source": None,
                      "manifest_path": str(original / "Cargo.toml")}],
        "resolve": {"nodes": [{"id": "host", "dependencies": ["renderer"]}, {"id": "renderer", "dependencies": []}]},
    }
    assert module.verify_resolution(cargo, original, manifest) == "renderer"
    cargo["packages"][1]["source"] = "registry+https://index.example/"
    rejected(lambda: module.verify_resolution(cargo, original, manifest), "did not resolve")
    cargo["packages"][1]["source"] = None
    cargo["packages"][1]["manifest_path"] = str(private / "other" / "Cargo.toml")
    rejected(lambda: module.verify_resolution(cargo, original, manifest), "did not resolve")
    cargo["resolve"]["nodes"][0]["dependencies"].clear()
    rejected(lambda: module.verify_resolution(cargo, original, manifest), "exactly one iOS")
    wrong_patch = private / "bad.patch"
    wrong_patch.write_bytes(patch.read_bytes() + b"x")
    rejected(lambda: module.verified_inputs(archive, wrong_patch), "SHA-256 mismatch")
print("Verified exact pinned private archive staging, added-source hash and P3 resolver rejection paths")
