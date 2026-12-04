"""Coordinate only owned native capability children and verify their original records."""
import csv
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import time

SIZE = 160 * 120 * 4
COLORS = ((32, 64, 224), (192, 48, 96), (48, 192, 112),
          (224, 128, 48), (80, 160, 240), (128, 216, 56))


def need(test, explanation):
    if not test:
        raise ValueError(explanation)


def bounded(path, limit):
    with path.open("rb") as source:
        result = source.read(limit + 1)
    need(len(result) <= limit, "Original exceeds the diagnostic bound")
    return result


def records(path, names, limit):
    raw = bounded(path, 160_000).decode("ascii")
    reader = csv.DictReader(raw.splitlines())
    need(reader.fieldnames == names, "Invalid native receipt columns")
    rows = [{key: int(value) for key, value in row.items()} for row in reader]
    need(0 < len(rows) <= limit, "Unexpected native receipt count")
    return rows


def wait_ticket(path, process):
    expires = time.monotonic() + 8
    while time.monotonic() < expires:
        need(process.poll() is None, "Native capability painter exited before its ticket")
        if path.is_file():
            return json.loads(bounded(path, 4096))
        time.sleep(.025)
    raise TimeoutError("The native capability window did not become ready")


def run_owned(executable, directory):
    children = []
    try:
        with (directory / "painter.log").open("xb") as log:
            painter = subprocess.Popen([executable, "paint", directory], stdout=log, stderr=subprocess.STDOUT)
            children.append(painter)
        credible = wait_ticket(directory / "target.json", painter)
        need(credible["pid"] == painter.pid and type(credible["hwnd"]) is int and credible["hwnd"] > 0,
             "Ticket does not identify the launched painter")
        need(painter.poll() is None, "Owned painter exited before collector launch")
        with (directory / "capture.log").open("xb") as log:
            capture = subprocess.Popen([executable, "capture", directory, str(credible["hwnd"]), str(painter.pid)],
                                       stdout=log, stderr=subprocess.STDOUT)
            children.append(capture)
        need(painter.poll() is None and capture.poll() is None, "Owned native children did not overlap on startup")
        need(painter.wait(timeout=13) == 0, "Native painter did not finish its statistics sequence")
        need(capture.wait(timeout=2) == 0, "Independent acquisition did not finish")
    finally:
        for child in reversed(children):
            if child.poll() is None:
                child.kill()
                child.wait(timeout=2)


def verify(directory):
    layout = json.loads(bounded(directory / "target.json", 4096))
    observed = json.loads(bounded(directory / "capture.json", 4096))
    need(layout == observed and all(type(layout[key]) is int and layout[key] > 0
         for key in ("pid", "hwnd", "qpf", "monitor", "dpi")), "Independent window/output/clock receipts differ")
    need(type(layout["adapter_flags"]) is int and 0 <= layout["adapter_flags"] <= 0xffffffff
         and not layout["adapter_flags"] & 2, "DXGI software or invalid adapter flags")
    adapter_high, adapter_low = layout["adapter"]
    need(type(adapter_high) is int and -2**31 <= adapter_high < 2**31
         and type(adapter_low) is int and 0 <= adapter_low <= 0xffffffff, "Invalid hardware adapter LUID")
    left, top, right, bottom = layout["client"]
    desk_left, desk_top, desk_right, desk_bottom = layout["desktop"]
    need(all(type(value) is int for value in (*layout["client"], *layout["desktop"]))
         and desk_left <= left < right <= desk_right and desk_top <= top < bottom <= desk_bottom
         and (right - left, bottom - top) == (160, 120), "Capture does not cover the full native client")
    qpf = layout["qpf"]
    rows = records(directory / "statistics.csv",
                   "sample,before_qpc,after_qpc,present_hr,count_hr,present_id,stats_before_qpc,stats_after_qpc,"
                   "stats_hr,observed_id,present_refresh,sampled_refresh,sampled_qpc".split(","), 480)
    captures = records(directory / "original-client.csv",
                       "index,desktop_qpc,acquired_qpc,released_qpc,accumulated".split(","), 96)
    originals = bounded(directory / "original-client.bgra", 96 * SIZE)
    need(len(originals) == len(captures) * SIZE, "Full native raw byte count differs")
    chunks = []
    previous = 0
    for slot, row in enumerate(captures):
        desktop, acquired, released = (row[key] for key in ("desktop_qpc", "acquired_qpc", "released_qpc"))
        need(row["index"] == slot and 0 < desktop <= acquired <= released and desktop > previous
             and row["accumulated"] > 0, "Invalid Desktop Duplication clocks")
        previous = desktop
        chunks.append((desktop, acquired, row["accumulated"], originals[slot * SIZE:(slot + 1) * SIZE]))

    matches = []
    previous_stats, previous_refresh, previous_submit, previous_qpc, previous_observed = 0, 0, 0, 0, 0
    need({row["sample"] for row in rows} == set(range(len(COLORS))), "Missing a native paint sample")
    need([row["sample"] for row in rows] == sorted(row["sample"] for row in rows), "Reordered sample")
    for sample, (red, green, blue) in enumerate(COLORS):
        entries = [row for row in rows if row["sample"] == sample]
        first = entries[0]
        before, after, present_id = (first[key] for key in ("before_qpc", "after_qpc", "present_id"))
        need(0 < before <= after and before > previous_stats and 0 < present_id <= 0xffffffff
             and (not previous_submit or present_id == previous_submit + 1), "Invalid successful submit lineage")
        previous_submit = present_id
        for row in entries:
            s0, s1 = row["stats_before_qpc"], row["stats_after_qpc"]
            need((row["before_qpc"], row["after_qpc"], row["present_id"]) == (before, after, present_id)
                 and row["present_hr"] == row["count_hr"] == row["stats_hr"] == 0
                 and max(previous_stats, after) <= s0 <= s1 and s1 - after <= qpf // 2,
                 "Invalid or disjoint statistics read")
            previous_stats = s1
            observed_id = row["observed_id"]
            need(previous_observed <= observed_id <= present_id, "DXGI observed ID regressed or exceeds submission")
            previous_observed = observed_id
        exact = [row for row in entries if row["observed_id"] == present_id]
        if not exact:
            continue
        need(exact == entries[-1:], "Unexpected duplicate or nonterminal exact result")
        row, = exact
        refresh, sampled, anchor = (row[key] for key in ("present_refresh", "sampled_refresh", "sampled_qpc"))
        need(refresh > previous_refresh and sampled > 0 and previous_qpc < anchor <= row["stats_after_qpc"],
             "Invalid refresh counter or QPC sample")
        previous_refresh, previous_qpc = refresh, anchor
        next_submit = next((entry["before_qpc"] for entry in rows if entry["sample"] > sample), after + qpf // 2)
        matching = [
            (desktop, pixels) for desktop, acquired, accumulation, pixels in chunks
            if before <= desktop <= acquired < next_submit and accumulation == 1
            and all(pixels[offset:offset + 3] == bytes((blue, green, red))
                    for offset in range(0, len(pixels), 4))
        ]
        if not matching:
            continue
        desktop, pixels = matching[0]
        matches.append({"sample": sample, "present_id": present_id, "present_refresh": refresh,
                        "stats_sampled_refresh": sampled, "stats_sampled_qpc": anchor,
                        "dxgi_observation_qpc_interval": [before, row["stats_after_qpc"]],
                        "independent_dd_desktop_qpc": desktop, "original_client_sha256": sha256(pixels).hexdigest()})
    need(len(matches) >= 3, "Fewer than three exact present IDs matched independent full-client colors")
    return {"status": "control-capability-observed", "native_control": layout, "matches": matches,
            "same_stock_runtime": False, "sheet_verified": False, "dwm_attributed": False, "scanout_verified": False}


def main():
    executable, output = map(lambda value: Path(value).resolve(), sys.argv[1:])
    output.mkdir(exist_ok=False)
    began = time.monotonic()
    try:
        run_owned(executable, output)
        result = verify(output)
        code = 0
    except (ValueError, OSError, TimeoutError, subprocess.SubprocessError, KeyError, TypeError) as error:
        result = {"status": "control-capability-unverified", "reason": str(error), "sheet_verified": False,
                  "dwm_attributed": False, "scanout_verified": False}
        code = 1
    result["elapsed_seconds"] = round(time.monotonic() - began, 3)
    (output / "capability.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(result["status"])
    return code


if __name__ == "__main__":
    sys.exit(main())
