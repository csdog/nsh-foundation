"""Capture the standalone NSH Dropdown Menu fixture."""

import argparse
import asyncio
import json
from pathlib import Path

from playwright.async_api import async_playwright, expect

from run import FIXED_TIME, ROOT, revision, serve

CASE = "dropdown-menu-default-open"
FIXTURE = json.loads(Path(__file__).with_name("visual-fixtures.json").read_text(encoding="utf-8"))[CASE]
CANVAS = FIXTURE["canvas"]


async def capture(page, canvas, trigger, destination):
    await expect(canvas).to_be_visible()
    await expect(trigger).to_be_visible()
    await trigger.click()
    menu = page.get_by_role("menu")
    last_item = menu.get_by_text("Log out", exact=True)
    await expect(last_item).to_be_in_viewport(ratio=1)
    await page.mouse.move(CANVAS["width"] - 1, CANVAS["height"] - 1)
    await page.evaluate("""async () => {
        await document.fonts.ready;
        await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    }""")
    bounds = await canvas.bounding_box()
    anchor = await trigger.bounding_box()
    popup = await menu.bounding_box()
    if bounds is None or anchor is None or popup is None:
        raise ValueError("The fixture, trigger, and menu must have visible bounds")
    if any(abs(bounds[key] - value) > 0.01 for key, value in CANVAS.items()):
        raise ValueError(f"Fixture canvas must be {CANVAS}, got {bounds}")
    for name, box in (("trigger", anchor), ("menu", popup)):
        if any(box[axis] < bounds[axis] or box[axis] + box[size] > bounds[axis] + bounds[size]
               for axis, size in (("x", "width"), ("y", "height"))):
            raise ValueError(f"{name} extends outside fixture canvas: {box}")
    if popup["y"] < anchor["y"] + anchor["height"] - 0.5 or abs(popup["x"] - anchor["x"]) > 1:
        raise ValueError(f"Expected the complete menu below and aligned with the trigger: {anchor}, {popup}")
    # The canvas already fills the viewport, including space for the portaled overlay.
    await page.screenshot(path=destination, animations="disabled", caret="hide", scale="css")
    return {"trigger": anchor, "menu": popup}


async def run(args, origin):
    metadata = {
        "case": CASE, "platform": "web", "canvas": CANVAS, "scale": 1,
        "source": revision(ROOT), "shadcn": FIXTURE["shadcn"], "captures": [],
    }
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(executable_path=args.chromium_executable)
        metadata["renderer"] = f"Chromium {browser.version}"
        try:
            for theme in FIXTURE["themes"]:
                async with await browser.new_context(viewport=CANVAS, device_scale_factor=1,
                                                     color_scheme=theme, locale="en-US",
                                                     timezone_id="UTC", reduced_motion="reduce") as context:
                    page = await context.new_page()
                    await page.clock.set_fixed_time(FIXED_TIME)
                    await page.goto(origin, wait_until="load")
                    await expect(page.get_by_test_id(f"visual-fixture-viewport-{theme}")).to_be_visible()
                    name = f"nsh-{CASE}-{theme}.png"
                    geometry = await capture(page, page.get_by_test_id("visual-fixture-canvas"),
                                             page.get_by_test_id("dropdown-menu-demo-trigger"), args.output / name)
                    metadata["captures"].append({"theme": theme, "image": name, **geometry})
        finally:
            await browser.close()
            (args.output / "web-result.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, required=True, help="Packaged standalone NSH fixture")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--chromium-executable", help="Use an installed Chromium")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with serve(args.site) as origin:
        asyncio.run(run(args, origin))


if __name__ == "__main__":
    main()
