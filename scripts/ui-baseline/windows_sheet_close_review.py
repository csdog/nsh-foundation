"""Compare only the preregistered closing originals from two independent Windows jobs."""

import gzip
from hashlib import file_digest
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from xml.etree.ElementTree import ParseError

from PIL import Image, ImageChops

from animation import TOLERANCE, WINDOWS_SHEET_CLOSE, WINDOWS_SHEET_CLOSE_REVIEW_BASELINE, compare
from desktop_motion import select_middle
from wgc_sheet_close import require_junit
from windows_owned_desktop import (CONTROL_SIZE, PHASES, SIZE, bind_checkpoint_poll, desktop_acknowledgements,
                                   desktop_phase_frames, difference, images, read_json, sha, validate_control,
                                   verified_polls, verify_copy_timing)


def need(condition, message):
    if not condition:
        raise ValueError(message)


def run_identity():
    identity = {key: os.environ[env] for key, env in (
        ("source", "REVIEW_SOURCE"), ("baseline", "REVIEW_BASELINE"),
        ("run", "GITHUB_RUN_ID"), ("attempt", "GITHUB_RUN_ATTEMPT"),
    )}
    need(identity["baseline"] == WINDOWS_SHEET_CLOSE_REVIEW_BASELINE,
         "Windows Sheet close review requires its fixed published baseline revision")
    return identity


def record(folder):
    identity = run_identity() | {
        "slot": os.environ["REVIEW_SLOT"],
        "runner": os.environ["REVIEW_RUNNER"],
        "runner_environment": os.environ["RUNNER_ENVIRONMENT"],
        "image": os.environ["ImageOS"],
        "image_version": os.environ["ImageVersion"],
        "nsh": subprocess.check_output(["nsh", "--version"], text=True, timeout=10).strip(),
        # On a fresh hosted runner rustup can synchronize the repository toolchain here.
        "rust": subprocess.check_output(["rustc", "-Vv"], text=True, timeout=120).strip(),
    }
    with (folder / "review-identity.json").open("x", encoding="utf-8") as output:
        json.dump(identity, output, indent=2)


def png(path):
    with Image.open(path) as original:
        need(original.format == "PNG" and original.size == SIZE, "Expected a full-client Windows PNG")
        return original.convert("RGB")


def verify_slot(root, slot, identity, selected):
    root = root / "standalone-sheet"
    folder = root / "sheet-close"
    desktop = folder / "desktop-duplication"
    trial = f"sheet-close-{slot}"
    state = "sheet-standalone-desktop-wgc-probe-800" + ("-repeat" if slot == "repeat" else "")
    plan = read_json(root / "capture-plan.json")
    need(plan == {"source": identity["source"], "fixture": "sheet-motion", "platform": "windows",
                  "theme": "light", "client_size": list(SIZE), "cases": {trial: state},
                  "independent_desktop": "owned-client-dxgi-output-duplication", "recorder": "desktop-duplication-only"},
         "Wrong preregistered Windows Sheet fixture or slot")
    require_junit(root / "native-test.xml", {f"{trial}-light-motion"})
    layout = read_json(desktop / "layout.json")
    observer = read_json(desktop / "observer.json")
    report = read_json(desktop / "report.json")
    owner = [layout["pid"], layout["hwnd"]]
    qpf = layout["qpc_hz"]
    left, top, right, bottom = layout["client"]
    need(all(type(value) is int and value > 0 for value in (*owner, qpf))
         and layout["monitor"] == [0, 0, 1440, 900] and layout.get("copy_completion") == "gpu-event-before-release"
         and (right - left, bottom - top) == SIZE and layout["poll_timeout_ms"] == 5
         and 0 <= left < right <= 1440 and 0 <= top < bottom <= 900,
         "Wrong full-client Windows Sheet geometry or capture mode")
    need(observer == {"status": "desktop-stream"} and report["status"] == "verified-independent-originals"
         and report["owner"] == owner and report["qpc_hz"] == qpf,
         "Invalid Windows Sheet owner, display or DD receipt")
    handoff = read_json(folder / "window-handoff.json")
    need([handoff["pid"], handoff["hwnd"]] == owner and handoff["title"] == "" and handoff["dpi"] == 96
         and handoff["class"] == "NshWindow" and handoff["client_size"] == list(SIZE)
         and handoff["native_before_sha256"] == sha(folder / "before.png"), "Missing owned window handoff")
    held_dir, = root.glob("held-desktop-*")
    original, *_, held = [json.loads(line) for line in (held_dir / "hold.jsonl").read_text().splitlines()]
    restored = read_json(held_dir / "restore.jsonl")
    need((original["stage"], held["stage"], restored["stage"]) == ("original", "held", "restored")
         and held["monitor"] == layout["monitor"] and held["mode"][:4] == [1440, 900, 32, 64]
         and held["dpi"] == 96 and all(original[key] == restored[key] for key in ("monitor", "mode", "qpc_hz", "dpi"))
         and held["qpc_hz"] == qpf and original["qpc"] < held["qpc"] < restored["qpc"],
         "Missing held and restored display provenance")
    packed = desktop / "client.bgra.gz"
    need(sha(packed) == report["packed_client_sha256"], "The original packed BGRA receipt changed")
    polls, count, controls = verified_polls(desktop / "polls.csv")
    need(verify_copy_timing(desktop / "copy-timing.csv", polls, qpf) == report["copy_timing"],
         "The recorded DD copy timing changed")
    frames = list(images(packed, count, SIZE))
    endpoints = report["endpoints"]
    destroyed, colors = validate_control(desktop / "present-control.jsonl", layout, polls,
                                         list(images(desktop / "control.bgra", controls, CONTROL_SIZE)),
                                         endpoints["before"]["request_seen_qpc"])
    need(report["calibration"] == {"destroyed_qpc": destroyed,
                                   "observed_colors": [{**row, "rgb": list(row["rgb"])} for row in colors]},
         "The independent calibration differs")
    with gzip.open(packed, "rb") as raw:
        need(file_digest(raw, "sha256").hexdigest() == report["original_client_sha256"],
             "The original BGRA receipt changed")
        for phase in PHASES:
            receipt = endpoints[phase]
            checkpoint = read_json(desktop / f"{phase}-checkpoint.json")
            need(receipt == checkpoint | {"fraction_changed_vs_native": receipt["fraction_changed_vs_native"]}
                 and (receipt["phase"], receipt["pid"], receipt["hwnd"], receipt["qpc_hz"]) == (phase, *owner, qpf),
                 "An archived checkpoint does not match its owner and adopted receipt")
            index = receipt["raw_index"]
            need(type(index) is int and 0 <= index < count and 0 < receipt["poll_count"] <= len(polls),
                 "Missing original endpoint in the DD polls")
            bind_checkpoint_poll(polls[:receipt["poll_count"]], receipt, qpf)
            stride = SIZE[0] * SIZE[1] * 4
            raw.seek(stride * index)
            need(raw.read(stride) == (desktop / f"{phase}-snapshot.bgra").read_bytes()
                 and ImageChops.difference(frames[index], png(folder / f"dd-{phase}.png")).getbbox() is None
                 and difference(frames[index], png(folder / f"{phase}.png")) <= TOLERANCE["windows"][1],
                 "The full-client endpoint is missing or differs from the native endpoint")
    acks = desktop_acknowledgements(folder, owner, endpoints, qpf)
    need(held["qpc"] <= handoff["selected_qpc_ns"] * qpf // 1_000_000_000 <= acks["before"]
         < acks["open"] < acks["settled"] <= restored["qpc"], "Owned test did not run on the held display")
    closing = report["phases"]["closing"]
    start, stop = endpoints["open"], endpoints["settled"]
    pending, _, indices, stamps = desktop_phase_frames(polls, start, stop, acks["open"])
    original = closing["selected_raw_index"]
    need(pending and closing["status"] == "qualified-physical-original" and original in indices[1:-1]
         and closing["original_indices"] == indices and closing["original_present_qpc"] == stamps
         and indices[-1] == stop["raw_index"] and start["present_qpc"] <= acks["open"] < stop["present_qpc"],
         "Missing or unmatched preregistered close frame")
    candidate = png(folder / "closing.png")
    need(ImageChops.difference(frames[original], candidate).getbbox() is None, "Selected closing PNG is not its original")
    with TemporaryDirectory() as directory:
        replay = Path(directory) / "sheet-close" / "closing.png"
        replay.parent.mkdir()
        select_middle([frames[index] for index in indices], [(value - stamps[0]) / qpf for value in stamps],
                      replay, None, "windows")
        selected_frame = png(replay)
        need(ImageChops.difference(candidate, selected_frame).getbbox() is None,
             "Closing PNG differs from the preregistered physical selector")
        first_original = next((index for index in indices[1:-1]
                               if ImageChops.difference(frames[index], selected_frame).getbbox() is None), None)
        need(original == first_original, "Closing receipt does not name the first original matching the selector")
    selected.mkdir(parents=True)
    for phase in WINDOWS_SHEET_CLOSE["sheet-close"]:
        name = "closing.png" if phase == "closing" else f"dd-{phase}.png"
        shutil.copyfile(folder / name, selected / f"{phase}.png")
    return {
        "owner": owner, "selected_raw_index": original, "selected_png_sha256": sha(folder / "closing.png"),
        "packed_bgra_sha256": report["packed_client_sha256"], "client": layout["client"],
        "opening": {"status": "outside-close-review", "original": report["phases"]["opening"]},
    }


def verify_pair(first, repeat, output):
    common = run_identity()
    identities = [read_json(root / "standalone-sheet" / "review-identity.json") for root in (first, repeat)]
    for identity, slot in zip(identities, ("first", "repeat")):
        need(all(identity[key] == value for key, value in common.items()) and identity["slot"] == slot
             and identity["runner_environment"] == "github-hosted" and identity["runner"].strip()
             and identity["nsh"] == "nsh 0.7.0 (3f8ecd8)", "Invalid source, workflow, runtime or review slot")
    a, b = identities
    need(a["runner"] != b["runner"] and all(a[key] and a[key] == b[key] for key in ("image", "image_version", "rust")),
         "Windows Sheet close needs distinct runners with the same image and toolchain")
    with TemporaryDirectory() as directory:
        projection = Path(directory)
        slots = {slot: verify_slot(root, slot, identity, projection / slot / "sheet-close")
                 for slot, root, identity in zip(("first", "repeat"), (first, repeat), identities)}
        need(slots["first"]["client"] == slots["repeat"]["client"], "Windows Sheet close client changed between runners")
        code = compare("windows", "sheet-close", projection / "first", projection / "repeat", output)
    (output / "windows-sheet-close-review.json").write_text(json.dumps({
        "status": "failed" if code else "passed", "slots": slots, "identities": identities,
    }, indent=2) + "\n", encoding="utf-8")
    return code


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "record":
        record(Path(sys.argv[2]))
    elif len(sys.argv) == 5 and sys.argv[1] == "compare":
        first, repeat, output = map(Path, sys.argv[2:])
        try:
            code = verify_pair(first, repeat, output)
        except (ValueError, RuntimeError, KeyError, TypeError, OSError, ParseError) as error:
            output.mkdir(parents=True, exist_ok=True)
            (output / "windows-sheet-close-review.json").write_text(json.dumps({
                "status": "unverified", "reason": str(error),
            }, indent=2) + "\n", encoding="utf-8")
            raise SystemExit(f"Windows Sheet close review could not be verified: {error}") from None
        sys.exit(code)
    else:
        raise SystemExit("Expected record <slot-folder> or compare <first> <repeat> <report>")
