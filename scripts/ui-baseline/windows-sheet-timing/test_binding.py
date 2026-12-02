"""Exercise causal WGC marker binding and raw timing evidence dispositions."""

import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from run import bind_trial, parse_trace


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

    def boundaries(open_seen=51000, open_ack=60000, prior_ack=20000, open_status="captured"):
        with (trial / "wgc-boundaries.csv").open("w", newline="") as file:
            csv.writer(file).writerows([
                ("phase", "marker_observed_qpc_ns", "acknowledgement_qpc_ns", "status"),
                ("before", 11000, prior_ack, "captured"),
                ("open", open_seen, open_ack, open_status),
                ("settled", 91000, 100000, "captured"),
            ])

    def bind():
        return bind_trial(archives, trial)

    trace(called, opening)
    trace(settled, opening + closing, end=900)
    boundaries()
    result = bind()
    assert result["drawable"] == "app-window" and result["surface_hwnd"] == 2
    assert result["successful_present_calls"] == [1, 1]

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
