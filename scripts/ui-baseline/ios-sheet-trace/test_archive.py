"""Contract of original-file, per-ready-window iOS sidecar binding."""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ios_sheet_archive as probe

NONCE = "f" * 32


def rejected(action, message, kind=ValueError):
    try:
        action()
    except kind as error:
        assert message in str(error), str(error)
    else:
        raise AssertionError(f"Expected rejection: {message}")


with TemporaryDirectory(dir=os.environ.get("TEST_TMPDIR")) as directory:
    root = Path(directory)
    temp = root / "tmp"
    temp.mkdir()
    h264 = root / "h264"
    hevc = root / "hevc"
    h264.mkdir()
    hevc.mkdir()

    def marker(folder, name, data, modification):
        path = folder / name
        path.write_bytes(data)
        os.utime(path, ns=(modification, modification))
        return path

    def receipt(pid, ns, nonce=NONCE):
        return marker(temp, f"nsh-ios-sheet-trace-{nonce}-{pid}.ready",
                      f"nsh-ios-sheet-trace/1 {nonce} {pid} 11 12 123.1\n".encode(), ns)

    def frame(pid, status="Complete", window="11"):
        text = (f"# nsh-ios-sheet-trace/1 pid={pid} window={window} scene=12 modal=13 panel=2:23 overlay=3:24\n"
                f"# status={status} close_release_ca=124.1 finished_ca=125.1\n"
                "last_display_ca,target_ca,callback_ca,read_ca,applied_ca,changed,presentation_x,"
                "presentation_panel_alpha,presentation_overlay_alpha,model_x,model_panel_alpha,model_overlay_alpha\n"
                "124,124.5,124.4,124.41,124.42,1,,,,2,0.9,0.7\n")
        raw = text.encode()
        marker(temp, f"nsh-ios-sheet-trace-{NONCE}-{pid}.csv", raw, 5000)
        return raw

    def live(pid, unused):
        if pid == 101:
            raise ProcessLookupError(pid)

    def process(command, **kwargs):
        if command[0] == "xcrun":
            return f"{root}\n"
        if "-p" in command and command[command.index("-p") + 1] == "106":
            return "arbitrary-process\n"
        return f"{root}/NshDev.app/nsh-ios-host\n"

    with patch.object(probe.os, "kill", side_effect=live), patch.object(probe.subprocess, "check_output", side_effect=process):
        marker(h264, "ready.png", b"first", 1800)
        marker(hevc, "ready.png", b"second", 2800)
        receipt(101, 1100)  # Dead same-nonce host.
        receipt(102, 1101, nonce="e" * 32)  # Wrong invocation, even if alive.
        receipt(106, 1102)  # PID reused by a different executable.
        first = receipt(103, 1200)
        receipt(104, 2200)  # Already visible in fs, but after first native ready.
        receipt(105, 900)  # Existing marker retained from before run.
        attempt = probe.SheetArchive("udid", NONCE, 1000)
        state = attempt.attempt("sheet-close-h264")
        locked = attempt.bind(h264, state)
        assert state["pid"] == 103 and (h264 / "presentation.ready").read_bytes() == first.read_bytes()
        raw = frame(103)
        frame(104)
        attempt.archive(h264, state, locked)
        probe.SheetArchive.write(attempt, h264, state)
        assert json.loads((h264 / probe.REPORT).read_text())["status"] == "archived"
        assert (h264 / "presentation.csv").read_bytes() == raw
        rejected(lambda: probe.original_header(raw.rsplit(b"\n", 2)[0] + b"\n", 103, 11, 12, 123.1),
                 "no sample rows")
        state = attempt.attempt("sheet-close-hevc")
        locked = attempt.bind(hevc, state)
        assert state["pid"] == 104, "second codec reused H.264 PID"
        raw = frame(104, window="999")
        rejected(lambda: attempt.archive(hevc, state, locked), "does not match")
        assert state["status"] == "unverified"
        assert (hevc / "presentation.csv").read_bytes() == raw, "rejected evidence was lost"

        # A duplicate ready checkpoint and two simultaneous matching PIDs fail closed.
        rejected(lambda: attempt.bind(hevc, state), "did not advance")
        receipt(107, 1400)
        fresh = probe.SheetArchive("udid", NONCE, 1000)
        rejected(lambda: fresh.bind(h264, {}), "found 2")
        (temp / f"nsh-ios-sheet-trace-{NONCE}-107.ready").unlink()

        # Directory identity and original filename stay locked despite path replacement.
        h264_alt = root / "h264-fresh"
        h264_alt.mkdir()
        marker(h264_alt, "ready.png", b"first new", 1800)
        state = fresh.attempt("sheet-close-h264")
        fresh = probe.SheetArchive("udid", NONCE, 1000)
        locked = fresh.bind(h264_alt, state)
        old_temp = root / "original-tmp"
        temp.rename(old_temp)
        temp.mkdir()
        frame(103, window="777")
        fresh.archive(h264_alt, state, locked)
        assert state["status"] == "archived"

        # Lost/late file and symlink do not borrow from another codec.
        lost = root / "lost"
        lost.mkdir()
        marker(lost, "ready.png", b"late", 2400)
        receipt(108, 2000)
        fresh = probe.SheetArchive("udid", NONCE, 1000)
        state = fresh.attempt("sheet-close-hevc")
        lock = fresh.bind(lost, state)
        rejected(lambda: fresh.archive(lost, state, lock), "No such file", FileNotFoundError)
        assert state["status"] == "unverified" and (lost / "presentation.ready").is_file()
        linked = root / "linked"
        linked.mkdir()
        marker(linked, "ready.png", b"symlink", 3200)
        (temp / f"nsh-ios-sheet-trace-{NONCE}-109.ready").symlink_to(old_temp / first.name)
        rejected(lambda: fresh.bind(linked, {}), "Too many levels", OSError)

print("Passed raw file, two-codec isolation, stale/PID/geometry, inode scope and failure contracts")
