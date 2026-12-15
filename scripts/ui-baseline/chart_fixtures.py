"""Capture standalone Charts examples or complete category pages."""

import argparse
import asyncio
from hashlib import sha256
from io import BytesIO
import json
from math import floor
from pathlib import Path
from statistics import mean
from urllib.parse import urlencode

from PIL import Image, ImageChops, ImageStat
from playwright.async_api import async_playwright, expect

from blocks_fixtures import capture_gallery
from create_options import serve
from page_pixels import reference_position, reference_rgb, same_pixels, same_rounded_size


PROFILES = {"desktop": (1440, 1000), "phone": (390, 844)}


def reference_crop_origin(spec):
    if spec.get("strategy") != "category-page-crop":
        return (0, 0)

    # The page clip begins at the floored logical frame edge. Chromium places
    # the rendered iframe at the nearest device pixel, which may be inside it.
    return tuple(
        floor(frame + card + 0.5) - clip
        for frame, card, clip in zip(
            spec["frameBounds"][:2], spec["cardFrameBounds"][:2], spec["pageClip"][:2]
        )
    )


def compare(actual, reference, spec):
    expected = reference_rgb(reference, spec.get("capture", spec))
    x, y = reference_crop_origin(spec)
    if not (0 <= x < expected.width and 0 <= y < expected.height):
        raise ValueError(f"Chart render origin {(x, y)} leaves the reference image: {reference}")
    width = min(actual.width, expected.width - x)
    height = min(actual.height, expected.height - y)
    rendered = actual.crop((0, 0, width, height))
    baseline = expected.crop((x, y, x + width, y + height))
    difference = ImageChops.difference(rendered, baseline)
    return {
        "actual": actual.size,
        "samePixels": same_pixels(actual, expected),
        "reference": expected.size,
        "referenceCropOrigin": (x, y),
        "overlap": (width, height),
        "meanRgb": round(mean(ImageStat.Stat(difference).mean), 4),
    }


def capture_paths(args, name):
    relative = Path(name)
    target = (args.output / relative).resolve()
    expected = (args.reference / relative).resolve()
    if not target.is_relative_to(args.output) or not expected.is_relative_to(args.reference):
        raise ValueError(f"Chart capture path leaves its directory: {relative}")
    target.parent.mkdir(parents=True, exist_ok=True)
    return target, expected


async def capture_category(page, origin, path, shade, profile, args):
    response = await page.goto(origin + path, wait_until="domcontentloaded")
    assert response and response.ok, path
    gallery = page.get_by_test_id("charts-page")
    navigation = gallery.get_by_role("navigation", name="Chart categories")
    label = "Tooltips" if path == "/charts/tooltip" else profile["title"]
    await expect(navigation.get_by_role("link", name=label, exact=True)).to_have_attribute(
        "aria-current", "page", timeout=30000
    )
    await expect(gallery.get_by_test_id("chart-gallery-example")).to_have_count(
        len(profile["examples"]), timeout=30000
    )
    dark = page.locator(".nsh-scheme-dark").first
    if shade == "dark":
        if not await dark.count():
            await page.get_by_role("button", name="Theme", exact=True).click()
        await expect(dark).to_be_attached()
    else:
        await expect(dark).to_have_count(0)
    await page.mouse.move(0, 0)
    image = await capture_gallery(page, gallery, *profile["viewport"])
    record = profile["full"]
    target, expected = capture_paths(args, record["png"])
    result = compare(image, expected, record)
    image.save(target)
    # A standalone chart cannot detect a misplaced plot in a fractional grid track.
    result["cards"] = {}
    for name, spec in profile["examples"].items():
        if spec["strategy"] != "category-page-crop":
            continue
        card = spec["capture"]
        reference = (args.reference / card["png"]).resolve()
        if not reference.is_relative_to(args.reference):
            raise ValueError(f"Chart reference leaves its directory: {reference}")
        result["cards"][name] = reference_position(
            image, spec["pageClip"], reference_rgb(reference, card)
        )
    return result


async def capture_profile(browser, args, origin, coverage, profile, shade):
    width, height = PROFILES[profile]
    touch = profile == "phone"
    key = f"{profile}-{shade}"
    denied, errors = [], []
    async with await browser.new_context(
        viewport={"width": width, "height": height},
        device_scale_factor=1,
        is_mobile=touch,
        has_touch=touch,
        color_scheme=shade,
        locale="en-US",
        timezone_id="UTC",
        reduced_motion="reduce",
        service_workers="block",
    ) as context:
        async def route_local(route):
            request = route.request
            if request.method == "GET" and request.url.startswith(origin + "/"):
                await route.continue_()
            else:
                denied.append((request.method, request.url))
                await route.abort()

        await context.route("**/*", route_local)
        page = await context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        records = {}
        for category, profiles in coverage.items():
            path = f"/charts/{category}"
            if args.pages_only:
                records[category] = await capture_category(
                    page, origin, path, shade, profiles[key], args
                )
                continue
            for index, (example, spec) in enumerate(profiles[key]["examples"].items(), 1):
                frame_width, _ = spec["frameViewport"]
                query = urlencode({"preview": index, "width": frame_width, "theme": shade})
                url = f"{path}?{query}"
                if not records:
                    response = await page.goto(origin + url, wait_until="domcontentloaded")
                    assert response and response.ok, (url, response)
                else:
                    await page.evaluate("""url => {
                        history.replaceState(null, '', url);
                        window.dispatchEvent(new PopStateEvent('popstate'));
                    }""", url)

                fixture = page.get_by_test_id("chart-standalone-preview")
                name = spec["title"]
                if example == "chart-bar-interactive":
                    name = "Daily page views"
                plot = fixture.get_by_role("img", name=name, exact=category != "radial")
                await expect(plot).to_be_attached(timeout=20_000)
                await expect(fixture.get_by_role("img")).to_have_count(1)
                await expect(page.get_by_test_id("chart-examples")).to_have_count(0)
                dark = page.locator(".nsh-scheme-dark")
                if shade == "dark":
                    await expect(dark.first).to_be_attached()
                else:
                    await expect(dark).to_have_count(0)
                await page.evaluate("document.fonts.ready")
                await page.evaluate("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
                bounds = await fixture.bounding_box()
                assert bounds and bounds["x"] == bounds["y"] == 0, (key, example, bounds)
                assert abs(bounds["width"] - frame_width) < 1, (key, example, bounds)

                target, expected = capture_paths(args, spec["capture"]["png"])
                png = await fixture.screenshot(animations="disabled")
                target.write_bytes(png)
                with Image.open(BytesIO(png)) as image:
                    result = compare(image.convert("RGB"), expected, spec)
                # The outer page clip includes fractional iframe edges. Compare
                # the actual card to its logical size separately at DPR 1.
                actual = [bounds["width"], bounds["height"]]
                reference = spec["cardFrameBounds"][2:]
                result["cardLayout"] = {
                    "actual": actual,
                    "reference": reference,
                    "roundedSizeMatches": same_rounded_size(actual, reference),
                }
                records[example] = result
                if example == "chart-bar-active":
                    # The decorative outline must leave hit testing to the plot.
                    outline = fixture.get_by_test_id("chart-active-bar-outline")
                    await expect(outline).to_be_visible()
                    if not touch:
                        tooltip = page.get_by_test_id("chart-tooltip-content")
                        await plot.hover()
                        await expect(tooltip).to_contain_text("Firefox")
                        await expect(tooltip).to_contain_text("275")
                        await page.mouse.move(0, 0)
                        await expect(tooltip).not_to_be_visible()
        assert not errors and not denied, (key, errors, denied)
        scope = "chart category pages" if args.pages_only else "standalone chart captures"
        print(f"{key}: {len(records)} {scope}", flush=True)
        return key, records


async def run(args, origin):
    reference_manifest = (args.reference / "coverage.json").read_bytes()
    manifest = json.loads(reference_manifest)
    count = manifest["pageCount" if args.pages_only else "exampleCount"]
    results = {}
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(executable_path=args.chromium)
        chromium = browser.version
        try:
            for profile in PROFILES:
                for shade in ("light", "dark"):
                    key, records = await capture_profile(
                        browser, args, origin, manifest["categories"], profile, shade
                    )
                    assert len(records) == count, key
                    results[key] = records
        finally:
            await browser.close()
    (args.output / "report.json").write_text(json.dumps(results, indent=2) + "\n")
    provenance = {
        "chromium": chromium,
        "siteEntrySha256": sha256((args.site / "index.html").read_bytes()).hexdigest(),
        "referenceManifestSha256": sha256(reference_manifest).hexdigest(),
        "deviceScaleFactor": 1,
        "viewports": PROFILES,
    }
    (args.output / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, required=True, help="Packaged NSH documentation site")
    parser.add_argument("--reference", type=Path, required=True, help="shadcn Charts baseline directory")
    parser.add_argument("--output", type=Path, required=True, help="Directory for captures and report")
    parser.add_argument("--pages-only", action="store_true", help="Capture complete category pages")
    parser.add_argument("--chromium", default="/usr/bin/chromium", help="Chromium executable")
    args = parser.parse_args()
    args.reference = args.reference.resolve()
    args.output = args.output.resolve()
    if args.output.is_relative_to(args.reference) or args.reference.is_relative_to(args.output):
        parser.error("--output must be separate from --reference")
    with serve(args.site) as origin:
        asyncio.run(run(args, origin))


if __name__ == "__main__":
    main()
