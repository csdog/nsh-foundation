"""Guard a four-case Windows post-publication report before optional DD capture."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
from xml.etree import ElementTree

CASES = {
    "chart-mobile-series": "chart/default/mobile-series-selected",
    "trace-disclosure-open": "trace/collapsible/open",
}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(data):
    return sha256(data).hexdigest()


def read_member(root, relative, maximum=4 * 1024 * 1024):
    path = root / relative
    require(path.is_file() and path.resolve() == path, f"Missing, linked or displaced report file {relative}")
    with path.open("rb") as stream:
        data = stream.read(maximum + 1)
    require(0 < len(data) <= maximum, f"Empty or oversized report file {relative}")
    return data


def png_geometry(data):
    return (
        len(data) >= 45 and data[:16] == b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR"
        and struct.unpack(">II", data[16:24]) == (384, 480)
        and data.endswith(b"\x00\x00\x00\x00IEND\xaeB`\x82")
    )


def git(baselines, *args):
    return subprocess.check_output(["git", "-C", str(baselines), "--no-replace-objects", *args], timeout=15)


def check_report(root, baselines, source, approved):
    root = root.resolve(strict=True)
    require(all(re.fullmatch(r"[0-9a-f]{40}", pin) for pin in (source, approved)), "Explicit full SHA pins required")
    require(git(baselines, "rev-parse", "HEAD").decode().strip() == approved, "Baseline checkout differs from approved SHA")
    report_bytes = read_member(root, "result.json")
    report = json.loads(report_bytes)
    run = report["run"]
    require(
        (run["platform"], run["mode"], run["checkout"], run["baseline"])
        == ("windows", "verify", source, approved),
        "The report does not identify the official Windows verify source and baseline",
    )
    names = {f"{case}-desktop-{theme}": (case, theme) for case in CASES for theme in ("light", "dark")}
    rows = report["cases"]
    require(not report["issues"] and report["counts"] == {"passed": 4}, "Official verification has a failed or missing result")
    require(len(rows) == 4 and {row["name"] for row in rows} == names.keys(), "Official verification scope differs")

    junit_bytes = read_member(root, "native-interactions-actual.xml")
    junit = ElementTree.fromstring(junit_bytes)
    require(junit.tag == "testsuites" and junit.get("name") == "nsh test" and len(junit) == 1, "Unexpected JUnit root")
    suite = junit[0]
    suite_name = suite.attrib["name"]
    require(suite.tag == "testsuite" and suite_name.replace("\\", "/") == ".nsh/ui-baseline-native.test.ts", "Unexpected native suite")
    for summary in (junit, suite):
        require(all(summary.get(k) == v for k, v in
                    {"tests": "4", "failures": "0", "errors": "0", "skipped": "0"}.items()),
                "Native suite did not pass all four cases")
    require(len(suite) == 4 and {case.get("name") for case in suite} == names.keys()
            and all(case.tag == "testcase" and case.get("classname") == suite_name and not len(case)
                    and not (case.text or "").strip() for case in suite), "Invalid native case identities")

    proof = {}
    for row in rows:
        name = row["name"]
        case, theme = names[name]
        require((row["case"], row["profile"], row["theme"], row["platform"], row["status"])
                == (CASES[case], "desktop", theme, "windows", "passed"), f"Unexpected official case report for {name}")
        actual_path, expected_path = f"actual/{name}.png", f"expected/{name}.png"
        require((row["files"]["actual"], row["files"]["expected"]) == (actual_path, expected_path),
                f"Unexpected official report links for {name}")
        actual = read_member(root, actual_path)
        expected = read_member(root, expected_path)
        require(png_geometry(actual) and png_geometry(expected), f"Invalid full screenshot geometry for {name}")
        approved_path = f"windows/{case.split('-')[0]}/{name}.png"
        require(expected == git(baselines, "show", f"{approved}:{approved_path}"),
                f"Expected screenshot is not the approved Git object for {name}")
        proof[name] = {"actual_sha256": digest(actual), "approved_sha256": digest(expected)}
    return {"source_sha": source, "baseline_sha": approved, "report_sha256": digest(report_bytes),
            "native_junit_sha256": digest(junit_bytes), "cases": proof}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report_root", type=Path)
    parser.add_argument("baselines", type=Path)
    parser.add_argument("source_sha")
    parser.add_argument("baseline_sha")
    args = parser.parse_args()
    try:
        proof = check_report(args.report_root, args.baselines, args.source_sha, args.baseline_sha)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError, ElementTree.ParseError) as exc:
        print(f"Official Windows report guard failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(proof, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
