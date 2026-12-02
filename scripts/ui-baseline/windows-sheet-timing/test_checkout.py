"""Reproduce automatic CRLF checkout and verify both timing input pins."""

import argparse
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("archive", type=Path)
archive = parser.parse_args().archive.resolve(strict=True)
source = Path(__file__).resolve().parent
name = "nsh-0.7.0-sheet-timing.patch"
original = (source / name).read_bytes()

with TemporaryDirectory(prefix="nsh-windows-sheet-checkout-") as room:
    project = Path(room)
    patch = project / name
    patch.write_bytes(original)
    shutil.copyfile(source / "run.py", project / "run.py")

    def git(*args, convert=False):
        subprocess.run(["git", "-c", f"core.autocrlf={str(convert).lower()}", *args],
                       cwd=project, check=True)

    def checkout():
        patch.unlink()
        git("checkout-index", "--", name, convert=True)
        return patch.read_bytes()

    def verify(candidate):
        return subprocess.run([sys.executable, "-B", str(project / "run.py"),
                               "--archive", str(candidate), "--check"],
                              capture_output=True, text=True)

    git("init", "-q")
    git("add", name)
    converted = checkout()
    assert converted != original and converted == original.replace(b"\n", b"\r\n")
    failure = verify(archive)
    assert failure.returncode and "Windows Sheet renderer timing patch SHA-256 mismatch" in failure.stderr
    assert f"observed {sha256(converted).hexdigest()}" in failure.stderr

    shutil.copyfile(source / ".gitattributes", project / ".gitattributes")
    git("add", ".gitattributes")
    assert checkout() == original
    success = verify(archive)
    assert success.returncode == 0, success.stderr

    bad = project / "bad.crate"
    bad.write_bytes(b"not the published archive")
    failure = verify(bad)
    assert failure.returncode and "Published Windows 0.7 source archive SHA-256 mismatch" in failure.stderr
    assert f"observed {sha256(bad.read_bytes()).hexdigest()}" in failure.stderr

print("Autocrlf regression passed. The protected patch preserves its SHA-256 and the archive pin still fails closed.")
