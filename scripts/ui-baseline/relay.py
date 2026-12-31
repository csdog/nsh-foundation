"""Compare Relay to frozen, signed-out ChatGPT home screenshots without masking local features."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

from run import compare, serve

PROFILES = {"desktop": (1440, 900), "mobile": (390, 844)}


def capture(browser, origin, profile, destination):
    width, height = PROFILES[profile]
    page = browser.new_page(viewport={"width": width, "height": height},
                            color_scheme="light", locale="en-US", device_scale_factor=1)
    page.goto(origin + "/blocks/relay", wait_until="domcontentloaded")
    page.get_by_test_id("blocks-chat").wait_for()
    page.get_by_label("Message", exact=True).first.wait_for()
    page.evaluate("document.fonts.ready")
    page.wait_for_timeout(1200)
    page.screenshot(path=destination)
    prompt = page.get_by_test_id("relay-prompt")
    bounds = prompt.bounding_box() if prompt.count() else None
    page.close()
    return bounds


def check(pw, chromium, origin, reference, output, profile):
    width, height = PROFILES[profile]
    baseline = reference / f"chatgpt-{profile}.png"
    with Image.open(baseline) as image:
        if image.size != (width, height):
            raise ValueError(f"Wrong reference viewport for {baseline}")
    actual = output / f"relay-{profile}.png"
    repeat = output / f"repeat-{profile}.png"
    for destination in (actual, repeat):
        browser = pw.chromium.launch(executable_path=chromium)
        try:
            geometry = capture(browser, origin, profile, destination)
            if destination == actual:
                bounds = geometry
        finally:
            browser.close()
    return {
        "reference_sha256": sha256(baseline.read_bytes()).hexdigest(),
        "viewport": [width, height],
        "prompt": bounds,
        "repeat": compare(repeat, actual, output / f"unstable-{profile}.png", exact=True),
        "difference": compare(
            baseline, actual, output / f"diff-{profile}.png", exact=True, reference_label="ChatGPT"
        ),
        "standard_gate": compare(baseline, actual, output / f"gate-{profile}.png"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, required=True)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--chromium")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with serve(args.site) as origin, sync_playwright() as pw:
        results = {
            key: check(pw, args.chromium, origin, args.reference, args.output, key)
            for key in PROFILES
        }
    report = json.dumps(results, indent=2)
    print(report)
    (args.output / "report.json").write_text(report + "\n")
    if any(row["repeat"] or row["difference"] for row in results.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
