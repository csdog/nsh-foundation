"""Run the existing held Windows Sheet probe with a pinned renderer timing sidecar."""

import argparse
from contextlib import contextmanager
import csv
from hashlib import sha256
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
import tomllib


CRATE = "nsh-platform-windows"
VERSION = "0.7.0"
PACKAGE = f"{CRATE}-{VERSION}"
NSH_REV = "3f8ecd8b3c55ad6274c6babbf7ee55c4cd4ae359"
BASE = "b48883a979431b4b9bf23f1b936e39a362e3bffb"
ARCHIVE_SHA = "021898e353b95ab66c13664bea74fe9e0de40af2bced920d5ccebc5902880cba"
PATCH_SHA = "71f7bea4bfb59b3b47f04c72622c8f5a74b919108d25d713e42785993eff93fd"
TARGET = "x86_64-pc-windows-msvc"
PATCH = Path(__file__).with_name("nsh-0.7.0-sheet-timing.patch")


def source(archive_path, directory):
    archive = archive_path.read_bytes()
    patch = PATCH.read_bytes()
    for label, content, expected in (
        ("Published Windows 0.7 source archive", archive, ARCHIVE_SHA),
        ("Windows Sheet renderer timing patch", patch, PATCH_SHA),
    ):
        observed = sha256(content).hexdigest()
        if observed != expected:
            raise ValueError(f"{label} SHA-256 mismatch (expected {expected}, observed {observed})")
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        for entry in tar.getmembers():
            name = PurePosixPath(entry.name)
            if name.parts[:1] != (PACKAGE,) or ".." in name.parts or not (entry.isreg() or entry.isdir()):
                raise ValueError("Unexpected published source archive member")
        tar.extractall(directory, filter="data")
    crate = directory / PACKAGE
    origin = json.loads((crate / ".cargo_vcs_info.json").read_text(encoding="utf-8"))
    manifest = tomllib.loads((crate / "Cargo.toml").read_text(encoding="utf-8"))["package"]
    if ((origin["git"]["sha1"], origin["path_in_vcs"]) != (NSH_REV, f"crates/{CRATE}")
            or (manifest["name"], manifest["version"]) != (CRATE, VERSION)):
        raise ValueError("Published Windows renderer has unexpected source provenance")
    for flags in (("--check",), (), ("--reverse", "--check")):
        subprocess.run(["git", "apply", "--whitespace=error", *flags, "-"], cwd=crate, input=patch, check=True)
    return crate


@contextmanager
def renderer_config(project, crate):
    directory = project / ".cargo"
    directory.mkdir(exist_ok=True)
    config = directory / "config.toml"
    if config.exists() or (directory / "config").exists():
        raise ValueError("Use a disposable checkout without an existing Cargo configuration")
    with config.open("x", encoding="utf-8") as file:
        file.write(f"[patch.crates-io]\n{CRATE} = {{ path = {json.dumps(crate.as_posix(), ensure_ascii=False)} }}\n")
    try:
        yield
    finally:
        config.unlink()


def resolved_renderer(metadata, host_path, crate):
    packages = metadata["packages"]
    host, = [item for item in packages if Path(item["manifest_path"]).resolve() == host_path]
    nodes = {item["id"]: item for item in metadata["resolve"]["nodes"]}
    reachable = set()
    pending = [host["id"]]
    while pending:
        node = pending.pop()
        if node not in reachable:
            reachable.add(node)
            pending.extend(nodes[node]["dependencies"])
    renderer, = [item for item in packages if item["id"] in reachable and item["name"] == CRATE]
    if (renderer["source"] is not None or renderer["version"] != VERSION
            or Path(renderer["manifest_path"]).resolve() != crate / "Cargo.toml"
            or "dev" not in nodes[renderer["id"]]["features"]):
        raise ValueError("Generated Windows development host did not resolve the staged renderer")
    return renderer["id"]


HEADER = re.compile(
    r"# nsh-sheet-renderer/(1|2) pid=(\d+) hwnd=(\d+) qpc_hz=(\d+) before_qpc=(\d+) open_qpc=(\d+) "
    r"settled_qpc=(\d+) truncated=([01])(?: surface_hwnd=(\d+) drawable=(app-window|surface))?(?: tid=(\d+))?"
)
PRESS_STAGES = ("sheet-test-pointer-down", "sheet-test-pointer-up", "sheet-close-press")
KINDS = {"ticker", "deadline", "swap-ready", "swap-deferred", "draw", "draw-error", "present", "present-error",
         *PRESS_STAGES}


def parse_trace(path):
    if not 0 < path.stat().st_size <= 256 * 1024:
        raise ValueError("Original renderer trace exceeds its byte budget")
    lines = path.read_text(encoding="ascii").splitlines()
    header = HEADER.fullmatch(lines[0]) if lines else None
    if header is None or len(lines) < 2 or lines[1] != "event,begin_qpc,end_qpc":
        raise ValueError("Original renderer trace header is missing")
    version, pid, hwnd, hz, before, opened, settled, truncated = map(int, header.groups()[:8])
    surface, drawable = header.groups()[8:10]
    count = len(lines) - 3
    if truncated or count > 2048:
        raise ValueError("Original renderer trace was marked truncated or exceeds its row budget")
    if count < 0 or lines[-1] != f"# rows={count}":
        raise ValueError("Original renderer trace is missing its valid row footer")
    if count == 0:
        raise ValueError("Original renderer trace has zero rows for the bound screenshot target")
    end = settled or opened
    if not (0 < pid and 0 < hwnd and 0 < hz and 0 < before < opened <= end and (not settled or opened < settled)):
        raise ValueError("Original renderer trace has invalid identity or checkpoint ordering")
    if version != 2 or surface is None or not int(surface) or (hwnd == int(surface)) != (drawable == "surface"):
        raise ValueError("Original renderer trace lacks consistent drawable and surface identity")
    rows = []
    for line in lines[2:-1]:
        name, begin, last = line.split(",")
        begin, last = int(begin), int(last)
        if name not in KINDS or not before <= begin <= last <= end:
            raise ValueError("Original renderer stage or timing falls outside its checkpoints")
        rows.append((name, begin, last))
    return (pid, hwnd, hz, before, opened, settled, int(surface), drawable), rows


def capture_boundaries(folder, frequency, checkpoints):
    with (folder / "wgc-boundaries.csv").open(newline="", encoding="utf-8") as file:
        boundaries = list(csv.DictReader(file))
    if [row["phase"] for row in boundaries] != ["before", "open", "settled"]:
        raise ValueError("WGC did not retain exactly three ordered host phase markers")
    previous = 0
    for native, phase in zip(checkpoints, boundaries):
        observed = int(phase["marker_observed_qpc_ns"])
        ack = int(phase["acknowledgement_qpc_ns"])
        native_scaled = native * 1_000_000_000
        if (phase["status"] != "captured"
                or not previous * frequency < native_scaled <= observed * frequency <= ack * frequency):
            raise ValueError(f"Noncausal native screenshot, observed marker or WGC acknowledgement at {phase['phase']}")
        previous = ack
    return boundaries


def bind_press_receipt(rows, frequency, open_ack_ns, native_settled):
    events = {stage: [(start, end) for name, start, end in rows if name == stage] for stage in PRESS_STAGES}
    if any(len(stamps) != 1 for stamps in events.values()):
        raise ValueError("Expected one native pointer Down, Up and Sheet close Press on the bound window")
    (down_start, down_end), (up_start, up_end), (press_start, press_end) = (
        events[stage][0] for stage in PRESS_STAGES)
    if not ((open_ack_ns + 800_000_000) * frequency <= down_start * 1_000_000_000
            and 60 * frequency <= (up_start - down_end) * 1000
            and down_start <= down_end < up_start <= press_start <= press_end <= up_end < native_settled):
        raise ValueError("Native close Press must fall inside one pointer Up after the 800 ms open and 60 ms down holds")
    return {"status": "native-press-observed", "target": "sheet-corner-close",
            "down_qpc": [down_start, down_end], "up_qpc": [up_start, up_end], "press_qpc": [press_start, press_end],
            "phase_scheduling": "unverified"}


def bind_trial(archives, folder, *, press_receipt=False, owned_window=False):
    trial = json.loads((folder / "trial-status.json").read_text(encoding="utf-8"))
    if trial["capture"] != "passed" or set(trial["endpoints"]) != {"before", "open", "settled"}:
        raise ValueError("WGC did not accept the native checkpoint pixels and held window")
    before, opened, settled = [json.loads((folder / f"{phase}-frame.json").read_text(encoding="utf-8"))
                               for phase in ("before", "open", "settled")]
    pid, hwnd, frequency = (before[key] for key in ("pid", "hwnd", "qpc_hz"))
    key = (pid, hwnd, frequency)
    if any(tuple(frame[name] for name in ("pid", "hwnd", "qpc_hz")) != key for frame in (opened, settled)):
        raise ValueError("Accepted WGC checkpoints disagree on window, process or clock")
    names = {phase: f"sheet-renderer-{pid}-{hwnd}-{phase}.csv" for phase in ("open", "settled")}
    first, opening = parse_trace(archives / names["open"])
    both, complete = parse_trace(archives / names["settled"])
    if (first[:3] != key or both[:3] != key or first[3:5] != both[3:5]
            or first[5] != 0 or first[6:] != both[6:] or not both[5]):
        raise ValueError("Renderer traces do not bind to the same WGC owner and checkpoints")
    _, _, _, a, b, c, surface, drawable = both
    boundaries = capture_boundaries(folder, frequency, [a, b, c])
    if owned_window and any((row.get("owned_pid"), row.get("owned_hwnd")) != (str(pid), str(hwnd))
                            for row in boundaries):
        raise ValueError("WGC acknowledgements do not prove the same owned native test window")
    if complete[:len(opening)] != opening:
        raise ValueError("The settled trace does not keep the original opening rows")
    closes = complete[len(opening):]
    if any(start < b for _, start, _ in closes):
        raise ValueError("Closing renderer intervals precede the native open checkpoint")
    count_presents = [sum(row[0] == "present" for row in samples) for samples in (opening, closes)]
    if not all(count_presents):
        raise ValueError("Expected original successful target-window presents in both phases")
    result = {"status": "same-window-timing", "pid": pid, "hwnd": hwnd, "qpc_hz": frequency, "traces": names,
              "native_checkpoint_qpc": [a, b, c], "wgc_host_boundaries": boundaries,
              "drawable": drawable, "surface_hwnd": surface, "successful_present_calls": count_presents}
    if press_receipt:
        result["close_input"] = bind_press_receipt(complete, frequency, int(boundaries[1]["acknowledgement_qpc_ns"]), c)
    return result


def bind_scheduler(archives, folder, trial):
    path = folder / "scheduler.json"
    if not path.is_file():
        preflight = archives.parent / "scheduler-preflight" / path.name
        if preflight.is_file():
            report = json.loads(preflight.read_text(encoding="utf-8"))
            if report["status"] == "unverified":
                return report
        raise ValueError("No scheduler receipt was produced for the measured trial")
    report = json.loads(path.read_text(encoding="utf-8"))
    if report["status"] != "etl-retained-pending-offline-verification":
        return report
    if trial["status"] != "same-window-timing":
        raise ValueError("Scheduling ETL has no validated renderer and WGC window")
    for key in ("pid", "hwnd", "qpc_hz"):
        if report[key] != trial[key]:
            raise ValueError(f"Scheduling ETL disagrees with validated renderer {key}")
    for name in trial["traces"].values():
        with (archives / name).open(encoding="ascii") as file:
            native = HEADER.fullmatch(file.readline(512).rstrip())
        if native is None or int(native.group(11) or 0) != report["tid"] or report["tid"] <= 0:
            raise ValueError("Native thread-local renderer trace and live HWND have different TIDs")
    hz = report["qpc_hz"]
    boundaries = trial["wgc_host_boundaries"]
    if not (int(boundaries[0]["marker_observed_qpc_ns"]) <= report["start_ack_qpc_ns"]
            <= int(boundaries[0]["acknowledgement_qpc_ns"])
            < int(boundaries[-1]["marker_observed_qpc_ns"]) <= report["settled_seen_qpc_ns"]
            <= int(boundaries[-1]["acknowledgement_qpc_ns"])
            and report["settled_seen_qpc_ns"] * hz >= trial["native_checkpoint_qpc"][-1] * 1_000_000_000):
        raise ValueError("Scheduling ETL does not bracket the same causal WGC cycle")
    return {**report, "binding": "native TLS and live WGC HWND",
            "etl": (folder / "scheduler.etl").relative_to(archives.parent).as_posix()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--sheet-scheduler", action="store_true")
    parser.add_argument("--sheet-press-receipt", action="store_true",
                        help="Observe native Sheet close input on the held window without scheduling it")
    parser.add_argument("--require-sheet-display-mode", action="store_true",
                        help="Require the original 1440×900, 64 Hz display mode for passive close evidence")
    parser.add_argument("--sheet-press-ownership", action="store_true",
                        help="Require the captured close pointer to own its queued release")
    parser.add_argument("--sheet-phase-close", action="store_true",
                        help="Observe one close targeted from the actual held output DXGI wake")
    parser.add_argument("--owned-native-deadline", type=int, metavar="SECONDS")
    parser.add_argument("--foundation-revision")
    for name in ("probe", "presentmon", "desktop-duplication-stream"):
        parser.add_argument(f"--{name}", type=Path)
    args = parser.parse_args()
    if args.sheet_phase_close and args.sheet_scheduler:
        parser.error("--sheet-phase-close uses its own single held trial")
    own_press = args.sheet_press_ownership or args.sheet_phase_close
    if args.require_sheet_display_mode and (not args.sheet_press_receipt or not args.sheet_scheduler or own_press):
        parser.error("The exact display mode requires a passive close receipt and scheduler trace")
    if args.require_sheet_display_mode and args.owned_native_deadline != 3120:
        parser.error("The passive Sheet capture requires --owned-native-deadline 3120")
    if own_press and not args.check and (args.owned_native_deadline or 0) <= 0:
        parser.error("The owned Sheet press requires --owned-native-deadline")
    with TemporaryDirectory(prefix="nsh-sheet-renderer-") as private:
        crate = source(args.archive, Path(private).resolve())
        if args.check:
            print("Verified published Windows 0.7 renderer and exact diagnostic patch")
            return 0
        if sys.platform != "win32" or not all((args.foundation_revision, args.probe, args.presentmon,
                                              args.desktop_duplication_stream)):
            parser.error("Run the diagnostic on Windows with a frozen Foundation revision and all three probes")
        project = Path(__file__).resolve().parents[3]
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=project, text=True).strip()
        if (head != args.foundation_revision or subprocess.run(
                ["git", "merge-base", "--is-ancestor", BASE, head], cwd=project).returncode
                or subprocess.run(["git", "diff", "--quiet", "HEAD", "--"], cwd=project).returncode):
            raise ValueError("This diagnostic requires a disposable clean checkout of the exact Windows Sheet revision")

        folder = project / "target/ui-motion/windows/sheet"
        artifacts = folder / "renderer-timing"
        artifacts.mkdir(parents=True)
        env = {**os.environ, "NSH_WINDOWS_SHEET_TIMING_DIR": str(artifacts)}
        for key in ("NSH_WINDOWS_SHEET_PRESS_RECEIPT", "NSH_WINDOWS_SHEET_PRESS_OWNERSHIP", "NSH_WINDOWS_SHEET_PHASE_DIR"):
            env.pop(key, None)
        observe_press = args.sheet_press_receipt or own_press
        if observe_press:
            env["NSH_WINDOWS_SHEET_PRESS_RECEIPT"] = "1"
        if own_press:
            env["NSH_WINDOWS_SHEET_PRESS_OWNERSHIP"] = "1"
        if args.sheet_phase_close:
            env["NSH_WINDOWS_SHEET_PHASE_DIR"] = str(artifacts)
        command = [sys.executable, str(Path(__file__).resolve().parents[1] / "wgc_sheet_probe.py"),
                   "--probe", str(args.probe.resolve(strict=True)), "--presentmon", str(args.presentmon.resolve(strict=True)),
                   "--desktop-duplication-stream", str(args.desktop_duplication_stream.resolve(strict=True)),
                   "--motion", "--held-desktop"]
        if args.sheet_scheduler:
            command.append("--sheet-scheduler")
        if args.require_sheet_display_mode:
            command.append("--require-sheet-display-mode")
        if args.sheet_phase_close:
            command.append("--sheet-phase-close")
        if args.owned_native_deadline is not None:
            command.extend(["--owned-native-deadline", str(args.owned_native_deadline)])
        state = {"source": head, "archive_sha256": ARCHIVE_SHA, "patch_sha256": PATCH_SHA, "trials": {}}
        with renderer_config(project, crate):
            result = subprocess.run(command, cwd=project, env=env)
            workspace = project / ".nsh/rust"
            try:
                metadata = json.loads(subprocess.check_output(
                    [os.environ.get("CARGO", "cargo"), "metadata", "--locked", "--format-version", "1", "--filter-platform", TARGET,
                     "--manifest-path", str(workspace / "Cargo.toml")], cwd=project, timeout=60,
                ))
                state["resolved_renderer"] = resolved_renderer(metadata, workspace / "windows-host/Cargo.toml", crate)
            except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
                state["build_provenance_failure"] = str(error)

        for trial in (("800ms",) if args.sheet_scheduler or args.sheet_phase_close else ("800ms", "800-repeat")):
            attempt = folder / "presentmon-trials" / trial / "sheet"
            try:
                state["trials"][trial] = bind_trial(artifacts, attempt, press_receipt=observe_press,
                                                   owned_window=args.require_sheet_display_mode)
            except (OSError, ValueError, KeyError) as error:
                state["trials"][trial] = {"status": "unverified", "reason": str(error)}
        if args.sheet_scheduler:
            try:
                state["scheduler"] = bind_scheduler(artifacts, attempt, state["trials"]["800ms"])
            except (OSError, ValueError, KeyError) as error:
                state["scheduler"] = {"status": "unverified", "reason": str(error)}
        if args.require_sheet_display_mode:
            trial = state["trials"]["800ms"]
            desktop_report = attempt / "desktop-duplication-stream.json"
            try:
                desktop = json.loads(desktop_report.read_text(encoding="utf-8"))
                if desktop["status"] != "endpoint-matched-raw-roi" or not desktop["brackets_wgc_settle_receipt"]:
                    raise ValueError(f"Desktop Duplication observer status: {desktop['status']}")
                if any(desktop["observer"][key] != trial[key] for key in ("pid", "hwnd", "qpc_hz")):
                    raise ValueError("Desktop Duplication and the native close receipt disagree on window or timebase")
                state["desktop_output"] = {"status": desktop["status"],
                                           "report": desktop_report.relative_to(folder).as_posix()}
            except (OSError, ValueError, KeyError) as error:
                state["desktop_output"] = {"status": "unverified", "reason": str(error)}
            presentmon_report = attempt / "presentmon-correlation.json"
            try:
                presentmon = json.loads(presentmon_report.read_text(encoding="utf-8"))
                if presentmon["mode"] != "submit" or any(
                        presentmon[key] != trial[key] for key in ("pid", "hwnd", "qpc_hz")):
                    raise ValueError("PresentMon submits do not bind to the native close receipt")
                state["presentmon_submissions"] = {
                    phase: presentmon["phases"][phase]["status"] for phase in ("opening", "closing")
                }
            except (OSError, ValueError, KeyError) as error:
                state["presentmon_submissions"] = {"closing": "unverified", "reason": str(error)}
        state["capture_exit"] = result.returncode
        if args.sheet_phase_close:
            state["phase_close"] = {"status": "unverified", "reason": "Independent raw display matching required",
                                    "input": "phase-input.json", "native": "phase-native.json"}
        (artifacts / "report.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        if args.sheet_phase_close:
            from phase_evidence import INVALID_EVIDENCE, seal

            try:
                seal(folder, head)
            except INVALID_EVIDENCE as error:
                print(f"Unsealed Windows Sheet phase evidence: {error}", file=sys.stderr)
                return result.returncode or 1
            return result.returncode or 2
        passive_incomplete = args.require_sheet_display_mode and (
            state["desktop_output"]["status"] != "endpoint-matched-raw-roi"
            or state["scheduler"]["status"] != "etl-retained-pending-offline-verification"
            or state["presentmon_submissions"]["closing"] != "submissions-observed"
        )
        return result.returncode or int(passive_incomplete or "resolved_renderer" not in state or any(
            row["status"] != "same-window-timing" for row in state["trials"].values()))


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(f"Windows Sheet renderer diagnostic: {error}", file=sys.stderr)
        raise SystemExit(1)
