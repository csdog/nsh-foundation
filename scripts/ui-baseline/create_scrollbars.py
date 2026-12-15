"""Capture Create's actual scrollbars in the normal designer viewport."""

import argparse
import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path

from PIL import Image
from playwright.async_api import async_playwright, expect

from create_comparison import REFERENCE, drag, forward_reference
from create_full_preview import PROFILES, pixel_diff, set_dark
from run import FIXED_TIME, serve

PREVIEWS = {
    "preview-01": ("preview-02", "create-dashboard-preview", "Contribution History"),
    "preview-02": ("preview", "create-showcase-preview", "Environment Variables"),
}
STATES = {
    "top": (0, 0, 0),
    "vertical-middle": (0, 0.5, 0),
    "bottom": (0, 1, 0),
    "horizontal-middle": (0.5, 1, 0),
    "horizontal-end": (1, 1, 0),
    "customizer-end": (0, 0, 1),
}


async def open_scrollers(page, origin, source, scene, theme, phone):
    item, gallery, heading = PREVIEWS[scene]
    if source == "nsh":
        await page.goto(f"{origin}/create?item={item}", wait_until="domcontentloaded")
        horizontal = page.get_by_test_id(gallery)
        await expect(horizontal).to_be_visible(timeout=20000)
        if theme == "dark":
            await set_dark(page)
        return horizontal, page.get_by_test_id("create-preview-vertical-scroll"), page.get_by_test_id("create-customizer")

    await page.route("**/*", forward_reference)
    await page.goto(f"{REFERENCE}&item={item}", wait_until="domcontentloaded")
    welcome = page.get_by_role("button", name="Get Started", exact=True)
    iframe = page.locator('iframe[title="Preview"]')
    frame = iframe.content_frame
    ready = frame.get_by_text(heading, exact=True).first
    await expect(welcome.or_(iframe).first).to_be_visible(timeout=45000)
    if await welcome.is_visible():
        await (welcome.tap() if phone else welcome.click())
    await expect(ready).to_be_visible(timeout=45000)
    horizontal = frame.locator(".overflow-x-auto.overflow-y-hidden.contain-\\[paint\\]").filter(has_text=heading)
    return horizontal, frame.locator("html"), page.locator(".no-scrollbar.min-h-0.flex-1")


async def position(node, horizontal, fraction):
    return await node.evaluate("""async (el, [horizontal, fraction]) => {
        const extent = horizontal ? el.scrollWidth - el.clientWidth : el.scrollHeight - el.clientHeight;
        const key = horizontal ? "scrollLeft" : "scrollTop";
        const target = Math.round(fraction * extent);
        el[key] = target;
        await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
        const style = getComputedStyle(el);
        const bar = el.querySelector(":scope > .nsh-bar > div");
        const custom = el.closest('[data-testid="create-theme-preview"]')
            ?.querySelector('[data-testid="create-preview-horizontal-bar"]');
        return {
            target, offset: el[key], extent,
            gutter: horizontal ? el.offsetHeight - el.clientHeight : el.offsetWidth - el.clientWidth,
            scrollbarWidth: style.scrollbarWidth,
            scrollbarDisplay: getComputedStyle(el, "::-webkit-scrollbar").display,
            runtimeIndicator: !!el._indicator,
            thumbOpacity: bar ? Number(getComputedStyle(bar).opacity) : null,
            customBar: !!custom?.getClientRects().length,
        };
    }""", [horizontal, fraction])



async def verify_input(page, horizontal, vertical, phone):
    if phone:
        box = await horizontal.bounding_box()
        x = box["x"] + box["width"] / 2
        y = box["y"] + box["height"] / 2
        await vertical.evaluate("el => el.scrollTop = 0")
        await drag(page, (x, y + 120), (x, y - 120))
        await expect(vertical).not_to_have_js_property("scrollTop", 0)
        await drag(page, (x + 120, y), (x - 120, y))
        await expect(horizontal).not_to_have_js_property("scrollLeft", 0)
        return

    bar = page.get_by_test_id("create-preview-horizontal-bar")
    # Move away from the right stop first so the pointer can drag either way.
    await position(vertical, False, 1)
    await position(horizontal, True, 0.5)
    thumb = bar.locator(":scope > div > div > div")
    await expect(thumb).to_be_visible()
    bounds = await thumb.bounding_box()
    start = await horizontal.evaluate("el => el.scrollLeft")
    x = bounds["x"] + bounds["width"] / 2
    y = bounds["y"] + bounds["height"] / 2
    await page.mouse.move(x, y)
    await page.mouse.down()
    await page.mouse.move(x + 60, y, steps=8)
    await page.mouse.up()
    await expect(horizontal).not_to_have_js_property("scrollLeft", start)
    assert await horizontal.evaluate("el => el.scrollLeft") > start


async def verify_rtl(browser, origin):
    width, height = PROFILES["desktop"]
    page = await browser.new_page(viewport={"width": width, "height": height})
    try:
        await page.goto(f"{origin}/create?item=preview-02&rtl=true", wait_until="domcontentloaded")
        horizontal = page.get_by_test_id("create-dashboard-preview")
        vertical = page.get_by_test_id("create-preview-vertical-scroll")
        await expect(horizontal).to_be_visible(timeout=20000)
        await verify_input(page, horizontal, vertical, phone=False)
        bar = page.get_by_test_id("create-preview-horizontal-bar")
        thumb = bar.locator(":scope > div > div > div")
        for offset in (0, 1):
            await position(horizontal, True, offset)
            track_bounds, thumb_bounds = await bar.bounding_box(), await thumb.bounding_box()
            if not (track_bounds["x"] <= thumb_bounds["x"]
                    and thumb_bounds["x"] + thumb_bounds["width"] <= track_bounds["x"] + track_bounds["width"] + 1):
                raise AssertionError(f"RTL thumb outside its track at {offset}: {thumb_bounds}")
    finally:
        await page.close()


async def capture(browser, args, origin, profile, theme, scene):
    width, height = PROFILES[profile]
    phone = profile == "phone"
    context = await browser.new_context(
        viewport={"width": width, "height": height},
        device_scale_factor=1, has_touch=phone, is_mobile=phone,
        color_scheme=theme, reduced_motion="reduce", service_workers="block", timezone_id="UTC",
    )
    try:
        page = await context.new_page()
        page.set_default_timeout(20000)
        await page.clock.set_fixed_time(FIXED_TIME)
        horizontal, vertical, customizer = await open_scrollers(page, origin, args.source, scene, theme, phone)
        await page.evaluate("document.fonts.ready")
        if args.source == "shadcn":
            await horizontal.evaluate("el => el.ownerDocument.fonts.ready.then(() => true)")
        directory = args.output / scene / f"{profile}-{theme}"
        directory.mkdir(parents=True, exist_ok=True)
        results = {}
        for state, (x, y, controls) in STATES.items():
            metrics = {
                "vertical": await position(vertical, False, y),
                "horizontal": await position(horizontal, True, x),
                "customizer": await position(customizer, phone, controls),
            }
            for area, values in metrics.items():
                if values["extent"] <= 0 or abs(values["offset"] - values["target"]) > 1:
                    raise AssertionError(f"{state}/{area}: scroll target not reached: {values}")
            if args.verify:
                bar = page.get_by_test_id("create-preview-horizontal-bar")
                shows_bar = not phone and y == 1
                await expect(bar).to_have_count(int(shows_bar))
                if shows_bar:
                    await expect(bar).to_be_visible()
                for area in ("vertical", "customizer"):
                    if metrics[area]["scrollbarWidth"] != "none":
                        raise AssertionError(f"{state}/{area}: unexpected scrollbar")
            filename = f"{state}.png"
            screenshot = directory / filename
            await page.screenshot(path=screenshot, animations="disabled", caret="hide")
            if args.reference:
                reference = args.reference / scene / f"{profile}-{theme}" / filename
                with Image.open(screenshot) as actual, Image.open(reference) as expected:
                    if actual.size != expected.size:
                        raise AssertionError(f"{reference}: viewport size does not match {actual.size}")
                    metrics["viewportDiff"] = pixel_diff(actual.convert("RGB"), expected.convert("RGB"))
            results[state] = metrics
        if args.verify:
            await verify_input(page, horizontal, vertical, phone)
        print(f"{args.source}: {scene} {profile} {theme}: {len(results)} viewport states", flush=True)
        return results
    finally:
        await context.close()


async def run(args, origin):
    report = {"source": args.source, "capturedAt": datetime.now(timezone.utc).isoformat(), "cases": {}}
    async with async_playwright() as playwright:
        # Playwright hides Chromium's native bars by default, including the
        # horizontal bar at the bottom of shadcn's iframe.
        browser = await playwright.chromium.launch(
            executable_path=args.chromium, ignore_default_args=["--hide-scrollbars"],
        )
        report["chromium"] = browser.version
        try:
            if args.verify and args.profile != "phone":
                await verify_rtl(browser, origin)
                report["rtlScrollbar"] = "passed"
            for profile in (args.profile,) if args.profile else PROFILES:
                for theme in ("light", "dark"):
                    for scene in (args.preview,) if args.preview else PREVIEWS:
                        report["cases"][f"{scene}/{profile}-{theme}"] = await capture(
                            browser, args, origin, profile, theme, scene,
                        )
                        (args.output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
        finally:
            await browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=("nsh", "shadcn"), required=True)
    parser.add_argument("--site", type=Path, default=Path("dist/nsh-foundation"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--reference", type=Path, help="Saved shadcn scrollbar viewport captures")
    parser.add_argument("--chromium")
    parser.add_argument("--verify", action="store_true", help="Check NSH scrollbar visibility and pointer input")
    parser.add_argument("--profile", choices=PROFILES)
    parser.add_argument("--preview", choices=PREVIEWS)
    args = parser.parse_args()
    if (args.verify or args.reference) and args.source != "nsh":
        parser.error("--verify and --reference apply to --source nsh")
    args.output = args.output.resolve()
    if any(args.output.is_relative_to(root.resolve()) or root.resolve().is_relative_to(args.output)
           for root in (args.site, args.reference) if root):
        parser.error("Output must be separate from the site and references")
    args.output.mkdir(parents=True, exist_ok=True)
    if args.source == "shadcn":
        asyncio.run(run(args, None))
    else:
        with serve(args.site) as origin:
            asyncio.run(run(args, origin))
