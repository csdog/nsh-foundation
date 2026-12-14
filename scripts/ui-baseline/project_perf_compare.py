"""Render a Markdown comparison from two project_perf.py JSON reports."""

import argparse
import json
import statistics
from pathlib import Path


def route_metrics(case):
    # Compute the sum per navigation before taking the median. A page may
    # request a shared side module as well as its own route module.
    totals = [
        sum(module["encoded_body_bytes"] for module in trial["client"]["page"]["wasm"])
        for trial in case["trials"]
    ]
    return {**case["summary"], "loaded_wasm_bytes": statistics.median(totals)}


def compare(before, after):
    for key in ("browser", "os", "encoding", "network"):
        if before.get(key) != after.get(key):
            raise ValueError(f"Benchmark runs used different {key}")
    if before["profiles"].keys() != after["profiles"].keys():
        raise ValueError("Benchmark runs cover different profiles")

    network = after.get("network")
    network_label = (f"{network['download_mbps']:g} Mbps · {network['latency_ms']:g} ms"
                     if network else "unthrottled")
    lines = [
        "# Web benchmark comparison",
        "",
        f"Chromium {after['browser']} · {after['encoding']} · {network_label} · {after['os']}",
        "",
        "| Artifact | Before | After |",
        "| --- | ---: | ---: |",
    ]
    a, b = before["artifact"], after["artifact"]
    lines.append(f"| Static directory | {a['directory_bytes']:,} B | {b['directory_bytes']:,} B |")
    for encoding in ("identity", "gzip", "br"):
        lines.append(f"| Main Wasm ({encoding}) | {a['wasm_bytes'][encoding]:,} B | {b['wasm_bytes'][encoding]:,} B |")
    lines.extend([
        "",
        "| Profile | Route | Activity | First view ms | Client MB | Loaded Wasm MB | Fonts MB |"
        " V8 heap MB | Wasm linear MB | FPS | p95 frame ms |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    metrics = (
        ("ready_ms", 1, 0),
        ("encoded_body_bytes", 1_000_000, 2),
        ("loaded_wasm_bytes", 1_000_000, 2),
        ("font_bytes", 1_000_000, 2),
        ("v8_used_bytes", 1_000_000, 2),
        ("wasm_linear_bytes", 1_000_000, 2),
        ("fps", 1, 2),
        ("p95_ms", 1, 1),
    )
    for profile, cases in before["profiles"].items():
        if cases.keys() != after["profiles"][profile].keys():
            raise ValueError(f"Benchmark runs cover different cases for {profile}")
        for case, previous in cases.items():
            current = after["profiles"][profile][case]
            if len(previous["trials"]) != len(current["trials"]):
                raise ValueError(f"Benchmark runs use different trial counts for {profile}/{case}")
            a, b = route_metrics(previous), route_metrics(current)
            if a["activity"] != b["activity"]:
                raise ValueError(f"Benchmark runs use different activities for {profile}/{case}")
            values = [f"{a[key] / scale:.{places}f} → {b[key] / scale:.{places}f}"
                      for key, scale, places in metrics]
            lines.append("| " + " | ".join((profile, case, b["activity"], *values)) + " |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    print(compare(json.loads(args.before.read_text()), json.loads(args.after.read_text())), end="")
