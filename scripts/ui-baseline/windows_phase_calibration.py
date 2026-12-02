"""Replay the no-app Windows phase calibration against the original probes."""

import argparse
import csv
import json
from pathlib import Path
from queue import SimpleQueue

from windows_desktop_output import controls_in_capture
from windows_sheet_desktop_evidence import PoseCrop, positive_int, require, verify_polls


POLICIES = ("1p", "1p-or-one-2p")
PREARM_POLICIES = ("1p", "isolated-2p-only")
PREARM_PERIODS = 8
WARMUP_MS = 60
IDENTITY = ("pid", "hwnd", "qpc_hz", "monitor_id", "monitor", "client", "adapter_luid")
MONITOR = [0, 0, 1440, 900]
MODE = [1440, 900, 32, 64, 0, 0, 0, 0]
CLIENT = [8, 31, 1036, 780]


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_waits(path, *, live=False):
    rows = path.read_bytes().splitlines(keepends=True)
    require(rows and rows[0].strip() == b"before_qpc,after_qpc,hresult", "Missing original DXGI wait header")
    require(live or rows[-1].endswith(b"\n"), "Original DXGI wait trace ended mid-row")
    return [tuple(map(int, line.split(b","))) for line in rows[1:] if line.endswith(b"\n")]


def poll_rows(folder):
    with (folder / "polls.csv").open(newline="", encoding="utf-8") as raw:
        return [{k: v if k == "kind" else int(v) for k, v in r.items()} for r in csv.DictReader(raw)]


def cadence(rows, period):
    require(type(period) is int and period >= 8, "Invalid original output period")
    require(0 < len(rows) <= 256 and all(len(row) == 3 and 0 < row[0] < row[1] for row in rows)
            and all(a[1] <= b[0] for a, b in zip(rows, rows[1:])), "Malformed original wait sequence")
    steps = [0]
    for (_, previous, hr), (begin, wake, current) in zip(rows, rows[1:]):
        span = wake - previous
        healthy = hr == current == 0 and (begin - previous) * 4 <= period and (wake - begin) * 2 >= period
        steps.append(next((n for n in (1, 2) if healthy and abs(span - n * period) * 4 <= period), 0))
    return steps


def first_candidate(rows, period, arm, policy):
    steps = cadence(rows, period)
    for i, step in enumerate(steps):
        if not arm <= rows[i][1] <= arm + 4 * period:
            continue
        if ((step == 1 and policy != PREARM_POLICIES[1])
                or (policy in (POLICIES[1], PREARM_POLICIES[1]) and step == 2 and steps[i-1] == 1)):
            return rows[i][1], step
    return None, None


def readiness_bounds(started, frequency, period):
    ready_after = started + (WARMUP_MS * frequency + 999) // 1000
    return ready_after, ready_after + PREARM_PERIODS * period


def first_readiness(rows, period, first, last):
    return next((row[1] for row, step in zip(rows, cadence(rows, period))
                 if step == 1 and first <= row[1] <= last), None)


def verify_readiness(receipt, rows, period, frequency):
    ready = receipt.get("readiness")
    require(isinstance(ready, dict), "Missing original pre-arm readiness receipt")
    arm, anchor, observed = (ready.get(key) for key in ("arm_qpc", "wake_qpc", "observed_qpc"))
    require(ready["status"] == "armed" and all(type(value) is int for value in (arm, anchor, observed)),
            "No live healthy wake before the bounded arm")
    first, last = readiness_bounds(positive_int(receipt["started_qpc"]), frequency, period)
    require((first, last) == (ready["first_qpc"], ready["last_qpc"])
            and anchor == first_readiness(rows, period, first, last)
            and anchor <= observed <= arm <= min(last, anchor + period // 8) and anchor < arm
            and all(max((end for _, end, _ in rows if end <= stamp), default=0) == anchor
                    for stamp in (observed, arm)),
            "Pre-arm wake was missing, stale, superseded or outside the original readiness bound")
    require(all(receipt["policies"].get(policy, {}).get("arm_qpc") == arm for policy in PREARM_POLICIES),
            "Dry callback policies do not share the original live arm")


def associations(rows, witnesses, period):
    """Match actual desktop colors to actual wait returns without a fitted offset."""
    steps = cadence(rows, period)
    found = []
    for witness in witnesses:
        stamp = witness["present_qpc"]
        nearby = [i for i, (_, wake, hr) in enumerate(rows)
                  if hr == 0 and abs(wake - stamp) * 4 <= period]
        if len(nearby) == 1:
            i = nearby[0]
            found.append({"wake_qpc": rows[i][1], "present_qpc": stamp, "periods": steps[i],
                          "previous_periods": steps[i-1] if i else 0, "residual_qpc": stamp - rows[i][1]})
    return found


class LiveCalibration:
    """Record software arm and a dry callback on the Win32 witness message thread."""

    def __init__(self, folder, counter, *, prearm=False):
        self.file = folder / "wait-vblank.csv"
        self.counter = counter
        self.frequency = self.period = self.started = self.arm = self.identity = None
        self.receipts = {}
        self.due = SimpleQueue()
        self.prearm = prearm
        self.policies = PREARM_POLICIES if prearm else POLICIES
        self.readiness = None

    def wait_for_readiness(self, first, last):
        if self.readiness is not None:
            return None
        rows = read_waits(self.file, live=True)
        observed = self.counter()
        anchor = first_readiness(rows, self.period, first, last) if rows else None
        if anchor is None and observed <= last:
            return None
        self.readiness = {"status": "no-healthy-wake-before-arm", "first_qpc": first, "last_qpc": last,
                          "observed_qpc": observed}
        if anchor is None:
            return None
        self.readiness["wake_qpc"] = anchor
        arm = self.counter()
        if (rows[-1][1] != anchor or not anchor <= observed <= arm <= min(last, anchor + self.period // 8)
                or anchor == arm):
            self.readiness["status"] = "pre-arm-wake-stale-or-replaced"
            return None
        self.readiness.update(status="armed", arm_qpc=arm)
        return arm

    def poll(self):
        now = self.counter()
        if self.started is None:
            self.started = now
        if self.arm is None:
            first, last = readiness_bounds(self.started, self.frequency, self.period)
            if now < first:
                return
            self.arm = self.wait_for_readiness(first, last) if self.prearm else now
            if self.arm is None:
                return
            self.receipts = {p: {"arm_qpc": self.arm, "reason": "awaiting-first-qualifying-wake"} for p in self.policies}
        active = ("awaiting-first-qualifying-wake", "waiting-for-dry-callback")
        if all(item["reason"] not in active for item in self.receipts.values()):
            return
        rows = read_waits(self.file, live=True)
        observed = self.counter()
        latest = rows[-1][1] if rows and rows[-1][2] == 0 else None
        for policy, item in self.receipts.items():
            if item["reason"] == "awaiting-first-qualifying-wake":
                wake, step = first_candidate(rows, self.period, self.arm, policy) if rows else (None, None)
                if wake is None:
                    if observed > self.arm + 4 * self.period:
                        item.update(reason="no-qualifying-wake-within-four-periods", latest_qpc=latest,
                                    observed_qpc=observed)
                    continue
                item.update(wake_qpc=wake, periods=step, observed_qpc=observed, latest_qpc=latest)
                if observed > self.arm + 4 * self.period:
                    item["reason"] = "arm-deadline-expired"
                elif latest != wake or not wake <= observed <= wake + self.period // 8:
                    item["reason"] = "wake-stale-or-replaced"
                else:
                    item["reason"] = "waiting-for-dry-callback"
            if item["reason"] == "waiting-for-dry-callback":
                target = item["wake_qpc"] + self.period // 2
                first, last = target - self.period // 8, target + self.period // 8
                if observed >= first:
                    item.update(post_qpc=self.counter(), first_qpc=first, last_qpc=last, reason="posted")
                    self.due.put(item)

    def pump(self):
        while not self.due.empty():
            item = self.due.get_nowait()
            item["callback_qpc"] = self.counter()
            latest = read_waits(self.file, live=True)[-1]
            item["callback_latest_qpc"] = latest[1] if latest[2] == 0 else None
            if item["callback_latest_qpc"] != item["wake_qpc"]:
                item["reason"] = "callback-wake-replaced"
            elif not item["first_qpc"] <= item["callback_qpc"] <= item["last_qpc"]:
                item["reason"] = "callback-outside-phase-window"
            else:
                item["reason"] = "dry-callback-observed"

    def receipt(self):
        pending = {"awaiting-first-qualifying-wake", "waiting-for-dry-callback", "posted"}
        for item in self.receipts.values():
            if item["reason"] in pending:
                item["reason"] = "control-ended-before-callback"
        receipt = {"output": self.identity, "started_qpc": self.started, "policies": self.receipts}
        if self.prearm:
            receipt["readiness"] = self.readiness or {"status": "control-ended-before-readiness"}
        return receipt


class SheetROI:
    def __init__(self, folder, layout):
        self.data = (folder / "sheet.rgb").read_bytes()
        self.stride = layout["sheet_stride"]
        require(0 < self.stride <= 65536 and 0 < len(self.data) <= self.stride * 96 and len(self.data) % self.stride == 0,
                "Malformed original Desktop Duplication ROI")

    def rgb(self, poll):
        start = poll["sheet_index"] * self.stride
        require(0 <= start <= len(self.data) - self.stride, "Missing original Desktop Duplication ROI sample")
        return self.data[start:start + self.stride]


def verify_attempt(item, policy, rows, period, witnesses, polls, roi, frequency):
    require(item["reason"] == "dry-callback-observed", item["reason"])
    arm, observed, wake, posted, callback = (item[k] for k in
        ("arm_qpc", "observed_qpc", "wake_qpc", "post_qpc", "callback_qpc"))
    require(all(type(v) is int and v > 0 for v in (arm, observed, wake, posted, callback)),
            "Missing live QPC receipts")
    require((wake, item["periods"]) == first_candidate(rows, period, arm, policy)
            and wake <= observed <= min(wake + period // 8, arm + 4 * period)
            and item["latest_qpc"] == item["callback_latest_qpc"] == wake
            and all(max((e for _, e, _ in rows if e <= t), default=0) == wake for t in (observed, callback)),
            "The first original wake was missing, stale or superseded")
    target = wake + period // 2
    first, last = target - period // 8, target + period // 8
    require([first, last] == [item["first_qpc"], item["last_qpc"]] and first <= posted <= callback <= last,
            "Dry callback did not occur inside the original half-period window")
    presents, count = verify_polls(polls, callback, callback, frequency, roi, guard_after=False)
    matched = [record for record in witnesses if record["wake_qpc"] == wake
               and any(record["present_qpc"] == stamp for stamp, _ in presents)]
    require(len(matched) == 1, "No unique independent Desktop Duplication color at the selected wake")
    return {**item, "status": "calibrated", "desktop_color": matched[0], "pre_callback_poll_count": count}


def replay(folder, desktop, *, phase_native=None, prearm=False):
    layout = read_json(desktop / "layout.json")
    observer = read_json(desktop / "observer.json")
    require(all(observer[key] == layout[key] for key in ("pid", "hwnd", "qpc_hz", "adapter_luid"))
            and observer["monitor"] == layout["monitor_id"] and observer["desktop_coordinates"] == layout["monitor"],
            "Desktop Duplication observer and layout are different outputs")
    raw_polls = poll_rows(desktop)
    require(raw_polls and all(p["hresult"] == (0x887A0027 if p["kind"] == "timeout" else 0)
                              for p in raw_polls if p["kind"] in ("desktop", "timeout", "pointer")),
            "Raw Desktop Duplication HRESULT does not match the recorded poll")
    control = controls_in_capture(desktop, layout, folder / "present-control.jsonl", raw_polls)
    require(len(control) >= 8, "Missing real alternating desktop colors")
    stamps = {c["present_qpc"] for c in control}
    require(all(p["accumulated_frames"] == 1 for p in raw_polls if p["present_qpc"] in stamps),
            "A real desktop color was accumulated")

    if phase_native is None:
        waiter = read_json(folder / "wait-layout.json")
        require(all(waiter[k] == layout[k] for k in IDENTITY), "Waiter and duplication output differ")
        period = layout["qpc_hz"] // waiter["refresh_hz"]
        rows = read_waits(folder / "wait-vblank.csv")
    else:
        phase = read_json(phase_native)
        require(all(phase[k] == layout[k] for k in ("pid", "hwnd", "qpc_hz")), "Sheet owner and duplication output differ")
        period = phase["period_qpc"]
        rows = phase["wakes"]

    found = associations(rows, control, period)
    result = {"status": "unverified", "period_qpc": period, "wait_steps": cadence(rows, period),
              "desktop_color_states": len(control), "color_matches": found, "policies": {}}
    receipt_path = folder / "phase-calibration-native.json"
    if phase_native is not None or not receipt_path.is_file():
        return {**result, "reason": "No original live arm and dry callback receipts"}
    receipt = read_json(receipt_path)
    held = list(folder.glob("held-desktop-*"))
    require(len(held) == 1, "Expected exactly one held desktop lifecycle")
    hold = [json.loads(line) for line in (held[0] / "hold.jsonl").read_text().splitlines()]
    restored, = [json.loads(line) for line in (held[0] / "restore.jsonl").read_text().splitlines()]
    wait_report = read_json(folder / "wait-vblank.json")
    require(receipt["output"] == {k: layout[k] for k in IDENTITY}
            and waiter["monitor"] == MONITOR and waiter["client"] == CLIENT and waiter["refresh_hz"] == 64
            and observer["status"] == "desktop-stream" and observer["hresult"] == "0x00000000"
            and wait_report["status"] == "vblank-wait" and wait_report["hresult"] == "0x00000000"
            and all(wait_report[k] == layout[k] for k in ("pid", "hwnd", "qpc_hz", "adapter_luid"))
            and wait_report["monitor"] == layout["monitor_id"] and wait_report["desktop_coordinates"] == MONITOR
            and hold[-1]["stage"] == "held" and hold[-1]["mode"] == MODE and hold[-1]["dpi"] == 96
            and restored["stage"] == "restored" and restored["mode"] == hold[0]["mode"]
            and hold[0]["stage"] == "original"
            and hold[0]["qpc"] < hold[-1]["qpc"] < raw_polls[0]["begin_qpc"]
            <= raw_polls[-1]["released_qpc"] < restored["qpc"]
            and all(r["qpc_hz"] == layout["qpc_hz"] for r in (hold[0], hold[-1], restored)),
            "Calibration did not retain the exact held Sheet display and clean restore")

    normalized = [{"start_qpc": p["begin_qpc"], "end_qpc": p["released_qpc"],
                   "kind": "pointer-only" if p["kind"] == "pointer" else p["kind"],
                   "present_qpc": p["present_qpc"], "accumulated_frames": p["accumulated_frames"],
                   "sheet_index": p["sheet_index"]} for p in raw_polls]
    expected_roi = PoseCrop({"client_screen": CLIENT, "output_screen": MONITOR})
    require(layout["sheet_rects"] == [list(box) for box in expected_roi.rects]
            and layout["sheet_stride"] == expected_roi.bytes, "Desktop raw ROI is not the held Sheet geometry")
    roi = SheetROI(desktop, layout)
    if prearm:
        try:
            verify_readiness(receipt, rows, period, layout["qpc_hz"])
        except (ValueError, KeyError, TypeError) as error:
            return {**result, "reason": str(error), "readiness": receipt.get("readiness")}
        result["readiness"] = receipt["readiness"]
    for policy in PREARM_POLICIES if prearm else POLICIES:
        data = receipt["policies"].get(policy, {})
        try:
            require(data and (data["arm_qpc"] - receipt["started_qpc"]) * 1000 >= WARMUP_MS * layout["qpc_hz"],
                    "No captured arm after the 60 ms dry warmup")
            result["policies"][policy] = verify_attempt(
                data, policy, rows, period, found, normalized, roi, layout["qpc_hz"])
        except (ValueError, KeyError, TypeError) as error:
            result["policies"][policy] = {**data, "status": "unverified", "reason": str(error)}
    if prearm:
        if result["policies"]["1p"]["status"] == "calibrated":
            result["status"] = "1p-prearm-calibration"
        else:
            result["reason"] = "No freshly armed and independently witnessed 1P dry callback"
        return result
    extended = result["policies"][POLICIES[1]]
    if extended["status"] == "calibrated" and extended["periods"] == 2:
        result["status"] = "2p-dry-calibration"
    else:
        result["reason"] = "No fresh, independently witnessed isolated 2P dry callback passed the original coverage gate"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Original waiter and color-control artifact directory")
    parser.add_argument("--desktop", type=Path, required=True, help="Original desktop-output directory")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--sheet-phase-native", type=Path, help="Inspect older Sheet wakes without attempting calibration")
    mode.add_argument("--prearm", action="store_true", help="Require the original bounded pre-arm readiness receipt")
    args = parser.parse_args()
    try:
        report = replay(args.folder, args.desktop, phase_native=args.sheet_phase_native, prearm=args.prearm)
    except (OSError, ValueError, KeyError, TypeError, IndexError, csv.Error) as error:
        report = {"status": "unverified", "reason": str(error)}
    print(json.dumps(report, indent=2))
    expected = "1p-prearm-calibration" if args.prearm else "2p-dry-calibration"
    return int(report["status"] != expected)


if __name__ == "__main__":
    raise SystemExit(main())
