"""Save original Chart and Trace PNGs from one Windows window and a fresh launch."""

import argparse
import ctypes
from hashlib import sha256
import json
from pathlib import Path
import platform
import re
import subprocess
from xml.etree import ElementTree

from PIL import Image, ImageChops

from run import PLAN, ROOT, WINDOWS_GLYPH_CASES, Case, capture_native, cases, revision


VISITS = ("first", "reopened")
SIZE = (384, 480)
CAPTURE_STATES = ("first", "same-window", "reopened")
STATE_LOG = "Windows glyph diagnostic window "
BACKEND_LOG = re.compile(
    r"windows glyph screenshot: pid=(\d+) hwnd=(0x[0-9a-f]+) dpi=(\d+) backend=(print-window|offscreen)"
)


def font_smoothing():
    """Read settings only. These queries describe Windows, not the DirectWrite renderer."""
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    system_parameters = user32.SystemParametersInfoW
    system_parameters.argtypes = [ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
    system_parameters.restype = ctypes.c_int
    result = {}
    for name, action in (("enabled", 0x004A), ("type", 0x200A), ("contrast", 0x200C), ("orientation", 0x2012)):
        value = ctypes.c_uint()
        result[name] = value.value if system_parameters(action, 0, ctypes.byref(value), 0) else None
    return result


def capture_paths(output, case):
    name = f"{case}-desktop-light"
    return {
        "first": output / "first" / f"{name}.png",
        "same-window": output / "first" / f"{name}-same-window.png",
        "reopened": output / "reopened" / f"{name}.png",
    }


def require_receipts(junit, expected):
    root = ElementTree.parse(junit).getroot()
    suite = root[0] if len(root) == 1 else None
    counters = {"tests": str(len(expected)), "failures": "0", "errors": "0", "skipped": "0"}
    if (root.tag != "testsuites" or root.get("name") != "nsh test" or suite is None
            or suite.tag != "testsuite" or (suite.get("name") or "").replace("\\", "/") != ".nsh/ui-baseline-native.test.ts"
            or any(root.get(key) != value or suite.get(key) != value for key, value in counters.items())
            or [test.get("name") for test in suite] != expected
            or any(test.tag != "testcase" or test.get("classname") != suite.get("name") or len(test) for test in suite)):
        raise ValueError("Expected all four independent Windows window tests to pass in order")


def read_log(path):
    windows, backends = [], []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if STATE_LOG in line:
            marker = line.split(STATE_LOG, 1)[1]
            windows.append(json.JSONDecoder().raw_decode(marker)[0])
        match = BACKEND_LOG.search(line)
        if match:
            pid, hwnd, dpi, backend = match.groups()
            if int(dpi) != 96:
                raise ValueError(f"Expected a 96 DPI native screenshot, got {dpi}")
            backends.append({"pid": int(pid), "hwnd": hwnd, "dpi": int(dpi), "backend": backend})
    order = [(window["case"], window["visit"]) for window in windows]
    if order != [(case, visit) for case in WINDOWS_GLYPH_CASES for visit in VISITS]:
        raise ValueError("Missing or reordered platform window state receipts")
    if backends:
        if len(backends) != len(WINDOWS_GLYPH_CASES) * len(CAPTURE_STATES):
            raise ValueError("Incomplete native screenshot backend receipts")
        for first, repeated, reopened in zip(backends[::3], backends[1::3], backends[2::3], strict=True):
            if (first["pid"] != repeated["pid"] or first["hwnd"] != repeated["hwnd"]
                    or first["pid"] == reopened["pid"]):
                raise ValueError("Expected two captures of one HWND, then a fresh Windows host")
    return windows, backends


def picture(path):
    with Image.open(path) as image:
        if image.format != "PNG" or image.size != SIZE:
            raise ValueError(f"Expected an original {SIZE[0]}×{SIZE[1]} PNG at {path}")
        return image.convert("RGB")


def rgb_difference(left, right):
    red, green, blue = ImageChops.difference(left, right).split()
    maximum = ImageChops.lighter(red, ImageChops.lighter(green, blue))
    return {"changed_pixels": sum(maximum.histogram()[1:]), "max_channel_delta": maximum.getextrema()[1],
            "bounds": maximum.getbbox()}


def write_report(output, source, expected, system_settings, require_backend):
    junit = output / "native-test.xml"
    log = output / "capture.log"
    require_receipts(junit, expected)
    windows, backends = read_log(log)
    if require_backend and not backends:
        raise ValueError("The original screenshot backend was not reported by the Windows development host")
    rows = {}
    for index, case in enumerate(WINDOWS_GLYPH_CASES):
        paths = capture_paths(output, case)
        pictures = {stage: picture(path) for stage, path in paths.items()}
        native = backends[index * len(CAPTURE_STATES):(index + 1) * len(CAPTURE_STATES)]
        rows[case] = {
            "frames": {stage: {"path": path.relative_to(output).as_posix(),
                               "sha256": sha256(path.read_bytes()).hexdigest(),
                               "capture": native[i] if native else None}
                       for i, (stage, path) in enumerate(paths.items())},
            "windows": windows[index * len(VISITS):(index + 1) * len(VISITS)],
            "same_window_difference": rgb_difference(pictures["first"], pictures["same-window"]),
            "reopened_window_difference": rgb_difference(pictures["first"], pictures["reopened"]),
        }
        for image in pictures.values():
            image.close()
    (output / "diagnostic.json").write_text(
        json.dumps({"source": source, "diagnostic_only": True, "platform": platform.platform(),
                    "backend_receipts": bool(backends), "windows_font_smoothing": system_settings,
                    "native_test_sha256": sha256(junit.read_bytes()).hexdigest(),
                    "capture_log_sha256": sha256(log.read_bytes()).hexdigest(), "cases": rows}, indent=2) + "\n",
        encoding="utf-8",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, help="Full immutable source commit checked out on this host")
    parser.add_argument("--output", type=Path, required=True, help="New diagnostic output directory")
    parser.add_argument("--require-backend", action="store_true",
                        help="Require the opt-in native development host backend and HWND receipts")
    args = parser.parse_args()
    if (platform.system() != "Windows" or not re.fullmatch(r"[a-f0-9]{40}", args.source)
            or revision(ROOT) != args.source
            or subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT).strip()):
        parser.error("Use a clean, pinned source checkout on Windows")
    routes = {case.name: case for case in cases()}
    fixtures = {item["name"]: item for item in PLAN["alignment_cases"]}
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    for visit in VISITS:
        (output / visit).mkdir()
    captures = []
    for name in WINDOWS_GLYPH_CASES:
        route = routes[fixtures[name]["component"]]
        case = Case(name, route.path, route.label, route.ready, state=name)
        paths = capture_paths(output, name)
        captures.extend((case, "desktop", "light", paths[visit]) for visit in VISITS)
    expected = [f"{path.stem}-{path.parent.name}" for _, _, _, path in captures]
    before = font_smoothing()
    with (output / "capture.log").open("w", encoding="utf-8") as log:
        capture_native("windows", captures, None, diagnostics=log, junit=output / "native-test.xml",
                       windows_glyph_probe=True)
    write_report(output, args.source, expected, {"before": before, "after": font_smoothing()}, args.require_backend)
    print(output / "diagnostic.json")


if __name__ == "__main__":
    main()
