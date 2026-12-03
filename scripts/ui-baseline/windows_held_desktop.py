"""Verified temporary display mode for the opt-in Windows Sheet geometry experiment."""

from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
from tempfile import mkdtemp


CLIENT_SIZE = (1028, 749)


def verify_held_frame(info, desktop, original):
    geometry = info["geometry"]
    client = geometry["client"]
    x, y, right, bottom = client
    work = geometry["work_area"]
    monitor = geometry["monitor"]
    if (info["dpi"] != 96 or monitor != desktop["monitor"] or work != desktop["work_area"]
            or geometry["foreground"] != info["hwnd"] or not geometry["monitor_id"]
            or (right - x, bottom - y) != CLIENT_SIZE or tuple(info["crop"][2:]) != CLIENT_SIZE
            or not all(l <= x < right <= r and t <= y < bottom <= b for l, t, r, b in (work, monitor))):
        raise ValueError("Sheet client is not fully on the verified 96 DPI desktop at 1028×749")
    if original is not None and geometry != original:
        raise ValueError("The held Sheet window geometry changed between checkpoints")
    return geometry


def stage(probe, folder, verb):
    output = folder / f"{verb}.jsonl"
    with output.open("wb") as log, (folder / f"{verb}.log").open("wb") as errors:
        subprocess.run([str(probe), f"--{verb}-desktop", str(folder / "original-display.bin")],
                       stdout=log, stderr=errors, timeout=12, check=True)
    return [json.loads(line) for line in output.read_text(encoding="ascii").splitlines()]


@contextmanager
def held_desktop(probe, output):
    evidence = Path(mkdtemp(prefix="held-desktop-", dir=output))
    original = evidence / "original-display.bin"
    try:
        result = stage(probe, evidence, "hold")
        if (len(result) < 2 or result[0]["stage"] != "original" or result[-1]["stage"] != "held"
                or result[-1]["dpi"] != 96 or result[-1]["qpc_hz"] != result[0]["qpc_hz"]
                or result[-1]["qpc"] <= result[0]["qpc"]):
            raise ValueError("Missing original/held display mode provenance")
        yield result[-1]
    finally:
        if original.is_file():
            result = stage(probe, evidence, "restore")
            if len(result) != 1 or result[0]["stage"] != "restored":
                raise ValueError("Missing restored display mode provenance")
