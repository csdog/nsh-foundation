"""Capture native desktop animation checkpoints using the NSH manual clock."""

import argparse
from dataclasses import replace

from PIL import Image, ImageChops

from animation import DESKTOP_CASES
from index import write
from run import ROOT, capture_native, cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", choices=("linux", "windows"), required=True)
    parser.add_argument("--case", choices=tuple(DESKTOP_CASES))
    args = parser.parse_args()
    output = ROOT / "target" / "ui-motion" / args.platform
    captures = []
    for route in cases():
        if route.name in DESKTOP_CASES and args.case in (None, route.name):
            folder = output / route.name
            folder.mkdir(parents=True, exist_ok=True)
            for phase in DESKTOP_CASES[route.name]:
                (folder / f"{phase}.png").unlink(missing_ok=True)
            captures.append((replace(route, state=f"{route.name}-desktop-motion"),
                             "desktop", "light", folder / "settled.png"))
    capture_native(args.platform, captures, None, motion=True)

    transitions = {
        "drawer": (("before", "opening", "open"), ("open", "closing", "settled")),
        "switch": (("before", "toggling-on", "on"), ("on", "toggling-off", "settled")),
        "carousel": (("before", "moving", "settled"),),
    }
    report = [f"# {args.platform} animation checkpoints", ""]
    for case, _, _, settled in captures:
        report.extend([f"## {case.name}", ""])
        images = {}
        for phase in DESKTOP_CASES[case.name]:
            with Image.open(settled.with_name(f"{phase}.png")) as image:
                images[phase] = image.convert("RGB")
            report.append(f"- [{phase}]({case.name}/{phase}.png)")
        for start, middle, end in transitions[case.name]:
            for endpoint in (start, end):
                if images[endpoint].size != images[middle].size:
                    raise SystemExit(f"{case.name}: window size changed during capture")
                if not ImageChops.difference(images[endpoint], images[middle]).getbbox():
                    raise SystemExit(f"{case.name}: {middle} matches {endpoint}")
        report.append("")
    write(output / "report.md", report)


if __name__ == "__main__":
    main()
