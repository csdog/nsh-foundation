"""Compare the retained original Window PNGs from two clean Button captures."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from xml.etree import ElementTree

from PIL import Image

from native_button_hold_capture import atomic_json
from native_button_hold_verify import THEMES


def originals(folder, platform):
    attempts = sorted(path for path in folder.glob("button-held-*") if path.is_dir())
    if len(attempts) != 1:
        raise ValueError(f"{folder.name} needs exactly one independent native test session")
    attempt = attempts[0]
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
            held = contact["held"][0]
            if platform == "windows":
                low, high = contact["proven_hold_qpc_ns"]
                held = min(contact["held"], key=lambda row: abs(row["start_ns"] + row["end_ns"] - low - high))
            for phase, sample in (("before", contact["before"]), ("held", held), ("released", contact["released"])):
                key = f"{theme['theme']}-{kind}-{phase}"
                name = sample["path"]
                if Path(name).name != name or not name.endswith(".png"):
                    raise ValueError(f"{folder.name} has an invalid original PNG path for {key}")
                path = attempt / name
                data = path.read_bytes()
                with Image.open(BytesIO(data)) as image:
                    if image.format != "PNG":
                        raise ValueError(f"{path} is not an original PNG")
                    image.verify()
                digest = sha256(data).hexdigest()
                if platform == "android" and digest != sample["sha256"]:
                    raise ValueError(f"{path} no longer matches the native receipt hash")
                pngs[key] = data
                provenance[key] = {"path": path.relative_to(folder.parent).as_posix(), "sha256": digest}
    return pngs, provenance


def compare(root, platform):
    first, first_info = originals(root / "first", platform)
    repeat, repeat_info = originals(root / "repeat", platform)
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
