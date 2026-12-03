"""Exercise causal WGC marker binding and raw timing evidence dispositions."""

import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from run import bind_press_receipt, bind_trial, parse_trace


def rejected(action, expected):
    try:
        action()
    except ValueError as error:
        assert expected in str(error), str(error)
    else:
        raise AssertionError(f"Expected rejection: {expected}")


with TemporaryDirectory(prefix="nsh-sheet-binding-") as room:
    trial = Path(room)
    archives = trial / "timing"
    archives.mkdir()
    phases = ("before", "open", "settled")
    (trial / "trial-status.json").write_text(json.dumps({"capture": "passed", "endpoints": dict.fromkeys(phases, 0)}))
    for phase, receipt in zip(phases, (180, 490, 880)):
        (trial / f"{phase}-frame.json").write_text(
            json.dumps({"pid": 14, "hwnd": 8, "qpc_hz": 10000000, "receive_qpc": receipt})
        )
    opening = ["ticker,220,225", "draw,226,237", "present,238,240"]
    closing = ["deadline,680,682", "swap-deferred,694,696", "draw,720,750", "present,751,761"]
    called = archives / "sheet-renderer-14-8-open.csv"
    settled = archives / "sheet-renderer-14-8-settled.csv"

    def trace(file, rows, *, end=0, truncated=0, footer=True, surface=2, hwnd=8, version=2):
        header = (f"# nsh-sheet-renderer/{version} pid=14 hwnd={hwnd} qpc_hz=10000000 before_qpc=100 "
                  f"open_qpc=500 settled_qpc={end} truncated={truncated}")
        if version == 2:
            header += f" surface_hwnd={surface} drawable=app-window"
        tail = [f"# rows={len(rows)}"] if footer else []
        file.write_text("\n".join([header, "event,begin_qpc,end_qpc", *rows, *tail]) + "\n")

    def boundaries(open_seen=51000, open_ack=60000, prior_ack=20000, open_status="captured", owners=()):
        records = (
            ("before", 11000, prior_ack, "captured"),
            ("open", open_seen, open_ack, open_status),
            ("settled", 91000, 100000, "captured"),
        )
        fields = ("phase", "marker_observed_qpc_ns", "acknowledgement_qpc_ns", "status")
        if owners:
            fields += ("owned_pid", "owned_hwnd")
            records = [(*row, *owner) for row, owner in zip(records, owners, strict=True)]
        with (trial / "wgc-boundaries.csv").open("w", newline="") as file:
            csv.writer(file).writerows((fields, *records))

    def bind():
        return bind_trial(archives, trial)

    def bind_owned():
        return bind_trial(archives, trial, owned_window=True)

    trace(called, opening)
    trace(settled, opening + closing, end=900)
    boundaries()
    result = bind()
    assert result["drawable"] == "app-window" and result["surface_hwnd"] == 2
    assert result["successful_present_calls"] == [1, 1]
    rejected(lambda: bind_trial(archives, trial, press_receipt=True), "Expected one native pointer")
    rejected(bind_owned, "same owned native test window")
    boundaries(owners=((14, 8), (14, 8), (14, 8)))
    assert bind_owned()["status"] == "same-window-timing"
    boundaries(owners=((14, 8), (15, 8), (14, 8)))
    rejected(bind_owned, "same owned native test window")

    for options in ({"open_seen": 49000}, {"open_ack": 50000}, {"prior_ack": 50000},
                    {"open_status": "failed"}):
        boundaries(**options)
        rejected(bind, "Noncausal native screenshot")
    boundaries()
    trace(settled, opening + closing, end=900, surface=3)
    rejected(bind, "same WGC owner")
    trace(settled, opening + closing, end=900, hwnd=7)
    rejected(bind, "same WGC owner")
    trace(settled, opening + closing, end=900, surface=8)
    rejected(bind, "consistent drawable and surface")
    trace(called, [], version=1)
    rejected(lambda: parse_trace(called), "zero rows")
    trace(called, opening, truncated=1)
    rejected(lambda: parse_trace(called), "marked truncated")
    trace(called, opening, footer=False)
    rejected(lambda: parse_trace(called), "valid row footer")

print("Causal WGC bindings, drawable scopes, and distinct empty/truncated/missing raw evidence passed.")


frequency = 10_000_000
open_ack_ns = 60_000
down_start = 8_000_600
up_start = down_start + 600_010
down = ("sheet-test-pointer-down", down_start, down_start + 10)
press = ("sheet-close-press", up_start + 2, up_start + 10)
up = ("sheet-test-pointer-up", up_start, up_start + 12)
settled = up_start + 1_000_000
receipt = bind_press_receipt([down, press, up], frequency, open_ack_ns, settled)
assert receipt["target"] == "sheet-corner-close" and receipt["press_qpc"] == list(press[1:])
assert receipt["phase_scheduling"] == "unverified"
for rows in ([down, up], [down, up, press, press]):
    rejected(lambda: bind_press_receipt(rows, frequency, open_ack_ns, settled), "Expected one native pointer")
early_press = ("sheet-close-press", up_start - 1, up_start)
rejected(lambda: bind_press_receipt([down, up, early_press], frequency, open_ack_ns, settled), "pointer Up")
rejected(lambda: bind_press_receipt([down, press, up], frequency, open_ack_ns + 1, settled), "800 ms open")
rejected(lambda: bind_press_receipt([down, press, up], frequency, open_ack_ns, up[-1]), "pointer Up")
short = ("sheet-test-pointer-down", down_start, down_start + 11)
rejected(lambda: bind_press_receipt([short, press, up], frequency, open_ack_ns, settled), "60 ms down")
print("Native Sheet close receipt rejects incomplete, duplicate, out-of-window and insufficient-hold input.")
