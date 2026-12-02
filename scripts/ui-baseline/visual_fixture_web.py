"""Capture the standalone Dropdown Menu fixture and an optional local shadcn build."""

import argparse
import asyncio
import json
from pathlib import Path
from urllib.parse import urlsplit

from playwright.async_api import async_playwright, expect

from run import FIXED_TIME, ROOT, git, revision, serve

CASE = "dropdown-menu-default-open"
FIXTURE = json.loads(Path(__file__).with_name("visual-fixtures.json").read_text(encoding="utf-8"))[CASE]
CANVAS = FIXTURE["canvas"]
SHADCN_REVISION = FIXTURE["shadcn"]["revision"]
SHADCN_PATH = FIXTURE["shadcn"]["path"]


async def capture(page, canvas, trigger, destination):
    await expect(canvas).to_be_visible()
    await expect(trigger).to_be_visible()
    await trigger.click()
    menu = page.get_by_role("menu")
    last_item = menu.get_by_text("Log out", exact=True)
    await expect(last_item).to_be_in_viewport(ratio=1)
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
    # Capture the canvas from the viewport so the portaled overlay is included.
    await page.screenshot(path=destination, clip=bounds, animations="disabled", caret="hide", scale="css")
    return {"trigger": anchor, "menu": popup}


async def run(args, origin):
    metadata = {
        "case": CASE, "platform": "web", "canvas": CANVAS, "scale": 1,
        "source": revision(ROOT), "references": [], "captures": [],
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
                    if args.shadcn_origin:
                        await page.goto(args.shadcn_origin + SHADCN_PATH, wait_until="load")
                        # Apply the matching Nova theme to the isolated upstream example.
                        await page.evaluate("(dark) => document.documentElement.classList.toggle('dark', dark)",
                                            theme == "dark")
                        name = f"shadcn-{CASE}-{theme}.png"
                        geometry = await capture(page, page.locator("body"),
                                                 page.get_by_role("button", name="Open", exact=True), args.output / name)
                        metadata["references"].append({"theme": theme, "image": name, **geometry})
        finally:
            await browser.close()
    if args.shadcn_origin:
        metadata["shadcn"] = {"revision": SHADCN_REVISION, "path": SHADCN_PATH,
                              "origin": args.shadcn_origin, "build": "caller-supplied local build"}
    else:
        metadata["shadcn"] = {"status": "matching-canvas reference unavailable", "revision": SHADCN_REVISION}
    (args.output / "web-result.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, required=True, help="Packaged standalone NSH fixture")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--chromium-executable", help="Use an installed Chromium")
    parser.add_argument("--shadcn-origin", help="Loopback origin for a local build of the pinned shadcn example")
    parser.add_argument("--shadcn-checkout", type=Path, help="Clean source checkout used to build that reference")
    args = parser.parse_args()
    if bool(args.shadcn_origin) != bool(args.shadcn_checkout):
        parser.error("--shadcn-origin and --shadcn-checkout must be supplied together")
    if args.shadcn_origin:
        origin = urlsplit(args.shadcn_origin)
        if (origin.scheme != "http" or origin.hostname not in ("127.0.0.1", "localhost", "::1")
                or origin.username or origin.password or origin.path not in ("", "/") or origin.query or origin.fragment):
            parser.error("shadcn must be served from a loopback HTTP origin")
        args.shadcn_origin = args.shadcn_origin.rstrip("/")
        if revision(args.shadcn_checkout) != SHADCN_REVISION or git(args.shadcn_checkout, "status", "--porcelain"):
            parser.error(f"shadcn checkout must be clean and pinned to {SHADCN_REVISION}")
    args.output.mkdir(parents=True, exist_ok=True)
    with serve(args.site) as origin:
        asyncio.run(run(args, origin))


if __name__ == "__main__":
    main()
