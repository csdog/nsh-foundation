"""Run the ownership state tests from the exact patched Windows crate without Windows."""

import argparse
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from run import source


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="nsh-sheet-owner-") as temporary:
        folder = Path(temporary).resolve()
        crate = source(args.archive, folder)
        runner = folder / ("ownership.exe" if os.name == "nt" else "ownership")
        for name in ("sheet_press_owner", "sheet_phase_math"):
            subprocess.run([os.environ.get("RUSTC", "rustc"), "--edition=2024", "--test",
                            str(crate / "src" / f"{name}.rs"), "-o", str(runner)], check=True)
            subprocess.run([str(runner)], check=True)
