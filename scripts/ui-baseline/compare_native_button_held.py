"""Compare the retained original Window PNGs from two clean Button captures."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from xml.etree import ElementTree

from PIL import Image

from native_button_hold_capture import atomic_json
from native_button_hold_verify import THEMES


def session(folder):
    attempts = sorted(path for path in folder.glob("button-held-*") if path.is_dir())
    if len(attempts) != 1:
        raise ValueError(f"{folder.name} needs exactly one independent native test session")
    return attempts[0]


def read_original(attempt, sample, expected_name, platform, origins):
    if sample["path"] != expected_name:
        raise ValueError(f"Unexpected original PNG path for {expected_name}")
    path = attempt / expected_name
    resolved = path.resolve(strict=True)
    stat = resolved.stat()
    identity = (stat.st_dev, stat.st_ino)
    if resolved.parent != attempt.resolve() or resolved.name != expected_name or identity in origins:
        raise ValueError(f"Native recordings share an original PNG source: {path}")
    origins.add(identity)
    data = path.read_bytes()
    with Image.open(BytesIO(data)) as image:
        if image.format != "PNG" or (platform == "android" and image.size != (1080, 2400)):
            raise ValueError(f"{path} is not an original PNG at the expected extent")
        image.verify()
    digest = sha256(data).hexdigest()
    if platform == "android" and digest != sample["sha256"]:
        raise ValueError(f"{path} no longer matches the native receipt hash")
    return data, digest


def originals(attempt, platform, origins):
    folder = attempt.parent
    prefix = "button-held-clean-android-" if platform == "android" else "button-held-clean-"
    junit = ElementTree.parse(attempt / "native-test.xml").getroot()
    testcases = junit.findall(".//testcase")
    if (junit.tag != "testsuites" or [junit.get(k) for k in ("tests", "failures", "errors", "skipped")]
            != ["2", "0", "0", "0"] or len(testcases) != 2
            or {case.get("name") for case in testcases} != {prefix + theme for theme in THEMES}
            or any(len(case) for case in testcases)):
        raise ValueError(f"{folder.name} lacks two passing native Button tests")

    measurements = json.loads((attempt / "measurements.json").read_text(encoding="utf-8"))
    if platform == "android":
        if measurements["status"] != "captured":
            raise ValueError(f"{folder.name} did not complete clean Android capture")
        measurements = measurements["themes"]
    if len(measurements) != len(THEMES) or {row["theme"] for row in measurements} != set(THEMES):
        raise ValueError(f"{folder.name} needs one measurement for each theme")
    pngs, provenance = {}, {}
    for theme in measurements:
        if platform == "windows" and theme["status"] != "captured":
            raise ValueError(f"{folder.name} did not complete clean Windows capture")
        if set(theme["contacts"]) != {"enabled", "disabled"}:
            raise ValueError(f"{folder.name} needs both Button contacts")
        for kind, contact in theme["contacts"].items():
            key_prefix = f"{theme['theme']}-{kind}"
            if platform == "windows":
                filename_prefix = f"{theme['theme']}-clean-{kind}"
                low, high = contact["proven_hold_qpc_ns"]
                held = min(contact["held"], key=lambda row: abs(row["start_ns"] + row["end_ns"] - low - high))
                held_name = held["path"]
                if not re.fullmatch(rf"{filename_prefix}-raw-[0-9]{{3}}\.png", held_name):
                    raise ValueError(f"Unexpected original Windows held PNG path for {key_prefix}")
            else:
                filename_prefix = f"{theme['theme']}-clean-android-{kind}"
                if len(contact["held"]) != 2:
                    raise ValueError(f"{folder.name} needs both original Android held PNGs for {key_prefix}")
                held, second = contact["held"]
                held_name = f"{filename_prefix}-held-1.png"
                read_original(attempt, second, f"{filename_prefix}-held-2.png", platform, origins)

            phases = (("before", contact["before"], f"{filename_prefix}-before.png"),
                      ("held", held, held_name),
                      ("released", contact["released"], f"{filename_prefix}-released.png"))
            for phase, sample, name in phases:
                key = f"{key_prefix}-{phase}"
                data, digest = read_original(attempt, sample, name, platform, origins)
                pngs[key] = data
                provenance[key] = {"path": (attempt / name).relative_to(folder.parent).as_posix(), "sha256": digest}
    return pngs, provenance


def compare(root, platform):
    first_attempt, repeat_attempt = (session(root / name) for name in ("first", "repeat"))
    if first_attempt.resolve() == repeat_attempt.resolve():
        raise ValueError("Native recordings share a session directory")
    origins = set()
    first, first_info = originals(first_attempt, platform, origins)
    repeat, repeat_info = originals(repeat_attempt, platform, origins)
    differences = sorted(key for key in first if first[key] != repeat[key])
    atomic_json(root / "repeat-comparison.json",
                {"platform": platform, "first": first_info, "repeat": repeat_info, "differences": differences})
    if differences:
        raise ValueError("Original Button PNGs differ across native captures: " + ", ".join(differences))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", choices=("android", "windows"), required=True)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    compare(args.root, args.platform)
