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


def scroll_summary(actual, reference):
    """Check travel even at the top, where both offsets may still be zero."""
    if not reference or actual.keys() != reference.keys():
        raise ValueError("Create scroll scenarios must match the reference")
    differences = []
    count = 0
    for scene, states in reference.items():
        if not states or actual[scene].keys() != states.keys():
            raise ValueError(f"Create scroll states must match the reference for {scene}")
        for state, expected in states.items():
            current = actual[scene][state]
            for area in ("vertical", "horizontal", "customizer"):
                count += 1
                extent = current[area]["extent"] - expected[area]["extent"]
                offset = current[area]["offset"] - expected[area]["offset"]
                if extent or offset:
                    differences.append(
                        f"| {scene} | {state} | {area} | {extent:+} | {offset:+} |"
                    )
    lines = [f"Create scroll positions and ranges — {count - len(differences)} / {count} exact."]
    if differences:
        lines.extend(["", "| Scene | State | Area | Travel Δ (px) | Offset Δ (px) |",
                      "| --- | --- | --- | ---: | ---: |", *differences])
    return "\n".join(lines), not differences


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
        if name == "Blocks gallery":
            blocks = json.loads((root / "blocks/report.json").read_bytes())
            for listing, result in blocks.get("supplementalSignup", {}).items():
                original = blocks["captures"][listing]
                diagnostics.append(
                    f"Blocks {listing} — original mean RGB error {original['meanRgb']:.4f}, "
                    f"supplemental with {len(result['sources'])} standalone previews "
                    f"{result['meanRgb']:.4f} (diagnostic only)."
                )
        if name == "Charts pages":
            cards = [card for case in cases for card in case.get("cards", {}).values()]
            if cards:
                aligned = sum(card["referencePositionSamePixels"] for card in cards)
                errors = [card["referencePositionMeanRgb"] for card in cards]
                score = "N/A" if None in errors else f"{mean(errors):.4f}"
                diagnostics.append(
                    f"Charts at reference page coordinates (diagnostic only) — "
                    f"{aligned} / {len(cards)} exact, mean RGB error on overlap {score}."
                )
        if all("cardLayout" in c for c in cases):
            matches = [c for c in cases if c["cardLayout"]["roundedSizeMatches"]]
            different_clips = sum(c["actual"] != c["reference"] for c in matches)
            diagnostics.append(
                f"{name} at rounded card size (diagnostic only) — "
                f"{len(matches)} / {len(cases)} match, including {different_clips} with different crop sizes."
            )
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
        scroll, aligned = scroll_summary(
            json.loads((args.root / "create-scrollbars/report.json").read_bytes())["cases"],
            json.loads((args.reference / "create/scrollbars/report.json").read_bytes())["cases"],
        )
        print()
        print(scroll)
        complete &= aligned
    if args.require_exact and not complete:
        raise SystemExit("Page review found pixel, dimension or scroll differences")
