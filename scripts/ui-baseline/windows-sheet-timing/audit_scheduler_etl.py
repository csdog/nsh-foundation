"""Independently inspect the NSH one-cycle Windows Sheet scheduler artifact ZIP."""
import argparse
import csv
from importlib.metadata import version
import io
import json
import struct
from pathlib import Path
from zipfile import ZipFile

from dissect.etl import ETL

THREAD = "3d6fa8d1-fe05-11d0-9dda-00c04fd7ba7c"
STACK = "def2fe46-7bd6-4b80-bd94-f57fe20d0ce3"
IMAGE = "2cb15d1d-5fc1-11d2-abe1-00a0c911f518"
MAX_ETL_BYTES = 64 * 1024 * 1024
PARSER_VERSION = "3.14"


def checked_read(archive, name, limit):
    matches = [info for info in archive.infolist() if info.filename == name]
    if len(matches) != 1 or not 0 < matches[0].file_size <= limit:
        raise ValueError(f"Invalid archived entry {name}")
    return archive.read(matches[0])


def identity_and_interval(archive):
    def read(path):
        return checked_read(archive, path, 262144)
    base = "sheet/renderer-timing/"
    report = json.loads(read(base + "report.json"))
    trial = report["trials"]["800ms"]
    scheduler = report["scheduler"]
    keys = ("pid", "hwnd", "qpc_hz")
    if (trial["status"] != "same-window-timing"
            or scheduler["status"] != "etl-retained-pending-offline-verification"
            or scheduler["binding"] != "native TLS and live WGC HWND"
            or any(scheduler[key] != trial[key] for key in keys)
            or not scheduler.get("collector_status_retained")):
        raise ValueError("Missing original WGC/native/scheduler processor binding")
    pid, hwnd, rate = (trial[key] for key in keys)
    tid = scheduler["tid"]
    first, opened, settled = trial["native_checkpoint_qpc"]
    for name in trial["traces"].values():
        if Path(name).name != name:
            raise ValueError("Unexpected renderer trace path")
        native = read(base + name).decode("ascii").splitlines()
        if not all(token in native[0].split() for token in (
            f"pid={pid}", f"hwnd={hwnd}", f"tid={tid}", f"qpc_hz={rate}", "truncated=0",
        )):
            raise ValueError("Original renderer and bound HWND thread mismatch")
    # Re-read the explicitly named settled CSV without relying on the JSON key order.
    rows = csv.DictReader(read(base + trial["traces"]["settled"]).decode("ascii").splitlines()[1:-1])
    opening = []
    for row in rows:
        a, b = map(int, (row["begin_qpc"], row["end_qpc"]))
        if row["event"] == "present" and first < a < b < opened:
            opening.append((a, b))
    a, b = max(opening, key=lambda pair: pair[1] - pair[0])
    if not (scheduler["start_ack_qpc_ns"] * rate <= a * 10**9 < b * 10**9
            < settled * 10**9 <= scheduler["settled_seen_qpc_ns"] * rate):
        raise ValueError("Present falls outside proven scheduler observation")
    return report["source"], pid, hwnd, tid, rate, a, b


def inspect_etl(data, pid, tid, rate, begin, end):
    etl = ETL(io.BytesIO(data))
    header = etl.logfile_header.header
    if (header.ReservedFlags != 1 or header.PerfFreq != rate
            or header.EventsLost != 0 or header.BufferLost != 0
            or not etl.logfile_header.system_header.time_delta < begin):
        raise ValueError("ETL clock or loss counters do not qualify")
    states, stacks, modules = [], {}, []
    thread_owners = set()
    for record in etl:
        event = record.header
        key = (str(event.provider_id), getattr(event, "opcode", None), getattr(event, "version", None))
        ts = event.time_delta
        body = event.payload
        if key == (THREAD, 36, 5):
            if len(body) != 28:
                raise ValueError("Unexpected CSwitch V5 size")
            current, previous = struct.unpack_from("<II", body)
            if current == tid:
                states.append((ts, "running"))
            elif previous == tid:
                # OldThreadState field within the shared CSwitch event prefix.
                status = {1: "ready", 3: "standby", 5: "waiting"}.get(body[14], f"unknown:{body[14]}")
                states.append((ts, status))
        elif key == (THREAD, 50, 2) and len(body) == 8 and struct.unpack_from("<I", body)[0] == tid:
            states.append((ts, "became-ready"))
        elif key[0] == THREAD and key[1] in (1, 2, 3, 4) and key[2] == 3 and len(body) > 8:
            process, thread = struct.unpack_from("<II", body)
            if thread == tid and ts >= begin:
                thread_owners.add(process)
        elif key == (STACK, 32, 2) and len(body) >= 16 and len(body) % 8 == 0:
            timestamp, process, thread = struct.unpack_from("<QII", body)
            if process == pid and thread == tid and begin <= timestamp <= end:
                stacks.setdefault(timestamp, []).append([i[0] for i in struct.iter_unpack("<Q", body[16:])])
        elif key[0] == IMAGE and key[1] in (2, 3, 4, 10) and key[2] == 3 and len(body) > 56:
            addr, size, owner = struct.unpack_from("<QQI", body)
            if owner in (0, 4, pid):
                name = bytes(body[56:]).decode("utf-16le").rstrip("\x00").rsplit("\\", 1)[-1]
                modules.append((owner, addr, addr + size, name))
    if thread_owners != {pid}:
        raise ValueError("ETL process/thread lifecycle records do not bind the window owner")
    states.sort()
    prior = [(ts, state) for ts, state in states if ts < begin and state != "became-ready"]
    following = [ts for ts, _ in states if ts > end]
    if not prior or prior[-1][1] != "running" or not following:
        raise ValueError("Missing switch bracket around Present")
    state, last = "running", begin
    totals = {"running": 0, "ready": 0, "waiting": 0}
    transitions = []
    for ts, next_state in states:
        if not begin <= ts <= end:
            continue
        if ts < last or next_state not in (
            {"waiting", "ready"} if state == "running"
            else {"became-ready"} if state == "waiting" else {"running"}
        ):
            raise ValueError(f"Ambiguous UI thread schedule near {ts}")
        totals[state] += ts - last
        state = "ready" if next_state == "became-ready" else next_state
        transitions.append([ts, next_state])
        last = ts
    totals[state] += end - last
    if not transitions or state != "running":
        raise ValueError("Missing target wait/run sequence")
    by_module = {}
    for ts, samples in sorted(stacks.items()):
        def resolved(addr):
            exact = {name for owner, lo, hi, name in modules if owner == pid and lo <= addr < hi}
            shared = {name for owner, lo, hi, name in modules if owner != pid and lo <= addr < hi}
            match = exact or shared
            return next(iter(match)) if len(match) == 1 else hex(addr)
        by_module[ts] = [[resolved(addr) for addr in sample] for sample in samples]
    return {
        "present_ms": (end - begin) * 1000 / rate,
        "guest_ms": {state: ticks * 1000 / rate for state, ticks in totals.items()},
        "switches_and_ready_qpc": transitions,
        "target_stackwalk_modules": by_module,
        "events_lost": header.EventsLost,
        "buffers_lost": header.BufferLost,
        "etl_qpc_hz": rate,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact_zip", type=Path)
    args = parser.parse_args()
    if version("dissect.etl") != PARSER_VERSION:
        parser.error(f"Install dissect.etl=={PARSER_VERSION} for this decoder")
    with ZipFile(args.artifact_zip) as archive:
        source, pid, hwnd, tid, rate, begin, end = identity_and_interval(archive)
        data = checked_read(archive, "sheet/presentmon-trials/800ms/sheet/scheduler.etl", MAX_ETL_BYTES)
        result = inspect_etl(data, pid, tid, rate, begin, end)
    print(json.dumps({
        "source": source, "pid": pid, "hwnd": hwnd, "tid": tid,
        "longest_opening_present_qpc": [begin, end], **result,
    }, indent=2))


if __name__ == "__main__":
    main()
