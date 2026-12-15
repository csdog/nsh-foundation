"""Summarize all four page-review suites without treating a crop score as exact."""

import argparse
import json
from pathlib import Path
from statistics import mean


def rows(root):
    def report(suite):
        return json.loads((root / suite / "report.json").read_bytes())

    # Both Create runners write partial reports during capture and support
    # filtering. Never count an interrupted or filtered run as full coverage.
    create = report("create")
    scroll = report("create-scrollbars")["cases"]
    if len(create) != 12 or len(scroll) != 8 or any(len(case) != 6 for case in scroll.values()):
        raise ValueError("Incomplete Create canvas or scrollbar matrix")
    yield "Create canvases", [case["full"] for case in create.values()]
    yield "Create cards", [card["pixels"] for case in create.values() for card in case["cards"].values()]
    yield "Create scrollbars", [
        state["viewportDiff"]
        for case in scroll.values() for state in case.values()
    ]
    blocks = report("blocks")["captures"]
    for group in ("gallery", "examples"):
        yield f"Blocks {group}", [v for k, v in blocks.items() if k.startswith(group + "/")]
    for mode in ("pages", "fixtures"):
        yield f"Charts {mode}", [
            item for profile in report(f"charts-{mode}").values() for item in profile.values()
        ]
    yield "Typeset pages", list(report("typeset-pages").values())
    scenes = report("typeset-fixtures")
    yield "Typeset previews", [case["preview"] for case in scenes.values()]
    yield "Typeset blocks", [block for case in scenes.values() for block in case["components"].values()]


def summarize(root):
    lines = [
        "| Suite | Exact / total | Size mismatches | Mean RGB error on overlap |",
        "| --- | ---: | ---: | ---: |",
    ]
    diagnostics = []
    complete = True
    for name, cases in rows(root):
        if not cases:
            raise ValueError(f"No captures for {name}")
        exact = sum(c["samePixels"] for c in cases)
        mismatch = sum(
            c["actual"] != c["reference"] if "actual" in c else "dimensionMismatch" in c
            for c in cases
        )
        error = mean(c["meanRgb"] if "meanRgb" in c else c["meanRgbDifference"] for c in cases)
        lines.append(f"| {name} | {exact} / {len(cases)} | {mismatch} | {error:.4f} |")
        complete &= exact == len(cases)
        if all("referencePositionSamePixels" in c for c in cases):
            aligned = sum(c["referencePositionSamePixels"] for c in cases)
            different_sizes = sum(
                c["referencePositionSamePixels"] and c["actual"] != c["reference"] for c in cases
            )
            diagnostics.append(
                f"{name} at reference coordinates (diagnostic only) — "
                f"{aligned} / {len(cases)} exact, including {different_sizes} with different crop sizes."
            )
    return "\n".join(lines + ["", *diagnostics] if diagnostics else lines), complete


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--require-exact", action="store_true")
    parser.add_argument("--reference", type=Path, help="shadcn reference root for header and body diagnostics")
    args = parser.parse_args()
    table, complete = summarize(args.root)
    print(table)
    if args.reference:
        from page_regions import region_summary

        print()
        print(region_summary(args.root, args.reference))
    if args.require_exact and not complete:
        raise SystemExit("Page review found pixel or dimension differences")
