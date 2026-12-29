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

from animation import SHA, TOLERANCE, WINDOWS_SHEET_CLOSE, WINDOWS_SHEET_CLOSE_REVIEW_BASELINE, compare
from desktop_motion import select_middle
from wgc_sheet_close import require_junit
from windows_owned_desktop import (CONTROL_SIZE, PHASES, SIZE, bind_checkpoint_poll, desktop_acknowledgements,
                                   desktop_phase_frames, difference, images, read_json, sha, validate_control,
                                   verified_polls, verify_copy_timing)


REVIEW_RUNTIMES = {"nsh 0.7.0 (3f8ecd8)", "nsh 0.8.0 (9a8afff)", "nsh 0.9.0 (24aaed6)", "nsh 0.10.0 (138a434)", "nsh 0.11.1 (9b9260c)"}

FIRST_REVIEW_FRAMES = {
    "open": "eae3d3ad82153561215a3bd7811e5f05bcebee6fc248f929acd9d7035b1d9d90",
    "closing": "130b7881b04d4f4789124073baf03ea1c0ea44e98cc8f4c0c525666051525393",
    "settled": "e75f68d0c043b8b5fdf469497f9adf0e23d56a5a54c957331e506de7b76fa1d6",
}


def need(condition, message):
    if not condition:
        raise ValueError(message)


def published_manifest(reference):
    folder = reference / "sheet-close"
    path = folder / "fixture.json"
    need(not folder.is_symlink() and not path.is_symlink() and path.is_file() and path.stat().st_size <= 4096,
         "Missing or invalid published Windows Sheet fixture manifest")
    def unique_keys(pairs):
        fields = dict(pairs)
        need(len(fields) == len(pairs), "Ambiguous field in published Windows Sheet fixture manifest")
        return fields

    manifest = json.loads(path.read_bytes(), object_pairs_hook=unique_keys)
    expected = {
        "schema": 1, "fixture": "sheet-motion", "platform": "windows", "theme": "light", "client_size": list(SIZE),
        "display": {"width": 1440, "height": 900, "refresh_hz": 64, "dpi": 96},
        "recorder": "owned-client-dxgi-output-duplication", "source": "1c385d51a086a771cef00a88a98a3bd9447327be",
        "review": {"run": 47265096469, "attempt": 1,
                   "artifacts": {"first": 15810070267, "repeat": 15810195736, "compare": 15810190926}},
        "frames": FIRST_REVIEW_FRAMES,
    }
    need(json.dumps(manifest, sort_keys=True) == json.dumps(expected, sort_keys=True),
         "Invalid published Windows Sheet fixture or reviewed origin")
    for phase, digest in FIRST_REVIEW_FRAMES.items():
        frame = folder / f"{phase}.png"
        need(not frame.is_symlink() and frame.is_file() and frame.stat().st_size <= 8 * 1024 * 1024
             and sha(frame) == digest, f"Published Windows Sheet {phase} differs from its reviewed original")
        png(frame)
    return sha(path)


def run_identity(reference=None):
    identity = {key: os.environ[env] for key, env in (
        ("source", "REVIEW_SOURCE"), ("baseline", "REVIEW_BASELINE"),
        ("run", "GITHUB_RUN_ID"), ("attempt", "GITHUB_RUN_ATTEMPT"),
    )}
    if reference is None:
        need(identity["baseline"] == WINDOWS_SHEET_CLOSE_REVIEW_BASELINE,
             "Windows Sheet close review requires its fixed published baseline revision")
    else:
        need(SHA.fullmatch(identity["baseline"]), "A published Windows Sheet verification baseline SHA is required")
        identity["fixture_manifest_sha256"] = published_manifest(reference)
    return identity


def record(folder, reference=None):
    identity = run_identity(reference) | {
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


def exact_identity(root, common, slot):
    identity = read_json(root / "standalone-sheet" / "review-identity.json")
    need(all(identity.get(key) == value for key, value in common.items()) and identity["slot"] == slot
         and identity["runner_environment"] == "github-hosted"
         and all(isinstance(identity.get(key), str) and identity[key].strip()
                 for key in ("runner", "image", "image_version", "rust"))
         and identity["nsh"] in REVIEW_RUNTIMES, "Invalid source, workflow, runtime or review slot")
    return identity


def verify_pair(first, repeat, output):
    common = run_identity()
    identities = [exact_identity(root, common, slot) for root, slot in ((first, "first"), (repeat, "repeat"))]
    a, b = identities
    need(a["runner"] != b["runner"] and all(a[key] and a[key] == b[key] for key in ("image", "image_version", "rust", "nsh")),
         "Windows Sheet close needs distinct runners with the same image, toolchain and runtime")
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


def verify_published(first, reference, output):
    common = run_identity(reference)
    identity = exact_identity(first, common, "first")
    with TemporaryDirectory() as directory:
        projection = Path(directory)
        expected = projection / "published" / "sheet-close"
        expected.mkdir(parents=True)
        for phase in WINDOWS_SHEET_CLOSE["sheet-close"]:
            name = f"{phase}.png"
            shutil.copyfile(reference / "sheet-close" / name, expected / name)
        slot = verify_slot(first, "first", identity, projection / "first" / "sheet-close")
        code = compare("windows", "sheet-close", expected.parent, projection / "first", output)
    (output / "windows-sheet-close-verify.json").write_text(json.dumps({
        "status": "failed" if code else "passed", "published_reference": common,
        "capture": slot, "identity": identity,
    }, indent=2) + "\n", encoding="utf-8")
    return code


if __name__ == "__main__":
    if len(sys.argv) in (3, 4) and sys.argv[1] == "record":
        record(*map(Path, sys.argv[2:]))
    elif len(sys.argv) == 5 and sys.argv[1] in ("compare", "verify"):
        published = sys.argv[1] == "verify"
        first, other, output = map(Path, sys.argv[2:])
        report = "windows-sheet-close-verify.json" if published else "windows-sheet-close-review.json"
        try:
            code = (verify_published if published else verify_pair)(first, other, output)
        except (ValueError, RuntimeError, KeyError, TypeError, OSError, ParseError) as error:
            output.mkdir(parents=True, exist_ok=True)
            (output / report).write_text(json.dumps({
                "status": "unverified", "reason": str(error),
            }, indent=2) + "\n", encoding="utf-8")
            raise SystemExit(f"Windows Sheet close could not be verified: {error}") from None
        sys.exit(code)
    else:
        raise SystemExit("Expected record <slot-folder> [reference], compare <first> <repeat> <report>, "
                         "or verify <first> <reference> <report>")
