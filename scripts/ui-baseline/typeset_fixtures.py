"""Capture Typeset designer pages, standalone previews, and rendered blocks."""

import argparse
import asyncio
from hashlib import sha256
from io import BytesIO
import json
from math import ceil, floor
from pathlib import Path
from statistics import mean
from urllib.parse import urlencode

from PIL import Image, ImageChops, ImageStat
from playwright.async_api import async_playwright, expect

from create_options import serve
from page_pixels import reference_position, reference_rgb, same_pixels


def contained_path(root, name):
    path = (root / name).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"Typeset capture path leaves its directory: {name}")
    return path


def pixel_bounds(box):
    return (
        floor(box["x"]), floor(box["y"]),
        ceil(box["x"] + box["width"]), ceil(box["y"] + box["height"]),
    )


def score(actual, expected):
    width = min(actual.width, expected.width)
    height = min(actual.height, expected.height)
    if width <= 0 or height <= 0:
        raise ValueError("Typeset capture and reference need a nonempty overlap")
    box = (0, 0, width, height)
    difference = ImageChops.difference(actual.crop(box), expected.crop(box))
    return round(mean(ImageStat.Stat(difference).mean), 4)


def save_capture(image, output, reference, metadata, scene=None, region=None):
    expected = reference_rgb(reference, metadata)
    output.parent.mkdir(parents=True, exist_ok=True)
    image.save(output)
    record = {
        "actual": image.size,
        "samePixels": same_pixels(image, expected),
        "reference": expected.size,
        "meanRgb": score(image, expected),
    }
    if region is not None:
        record.update(reference_position(scene, region, expected))
    return record


async def capture(browser, args, origin, scene, profile, spec):
    width, height = spec["page" if args.pages_only else "preview"]["pixels"]
    if not args.pages_only:
        height += 900
    device, theme = profile.split("-")
    touch = device == "phone"
    async with await browser.new_context(
        viewport={"width": width, "height": height},
        device_scale_factor=1, is_mobile=touch, has_touch=touch,
        locale="en-US", timezone_id="UTC", color_scheme=theme,
        service_workers="block", reduced_motion="reduce",
    ) as context:
        errors, denied = [], []

        async def local_only(route):
            request = route.request
            if request.method == "GET" and request.url.startswith(origin + "/"):
                await route.continue_()
            else:
                denied.append((request.method, request.url))
                await route.abort()

        await context.route("**/*", local_only)
        page = await context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        params = {"item": scene}
        if not args.pages_only:
            params["display"] = "preview"
        query = urlencode(params)
        response = await page.goto(f"{origin}/typeset?{query}", wait_until="domcontentloaded")
        assert response and response.ok, (scene, profile)
        preview = page.get_by_test_id("typeset-preview")
        await expect(preview).to_be_visible(timeout=25000)
        controls = preview.get_by_test_id("typeset-scene-controls")
        open_button = preview.get_by_role("button", name="Open in New Tab", exact=True)
        if args.pages_only:
            await expect(open_button).to_be_enabled()
            await expect(open_button).to_have_text("" if touch else "Open in New Tab")
            await expect(open_button.locator("canvas, svg, img")).to_have_count(1 if touch else 0)
            await expect(controls.get_by_role("button", name=scene.title(), exact=True)).to_have_attribute(
                "aria-pressed", "true"
            )
        else:
            await expect(controls).to_have_count(0)
            await expect(open_button).to_have_count(0)
        dark = page.locator(".nsh-scheme-dark").first
        if theme == "dark":
            if not await dark.count():
                await page.get_by_role("button", name="Theme", exact=True).click()
            await expect(dark).to_be_attached()
        else:
            await expect(dark).to_have_count(0)
        scroller = preview.get_by_test_id("typeset-preview-scroll")
        affected = scroller.locator('[data-testid^="typeset-block-"]')
        await expect(affected).to_have_count(len(spec["components"]))
        # Validate the document outline on both the designer and standalone route.
        article = scroller.locator("article")
        await expect(article).to_have_count(1)
        tags = [component["id"].split("-", 1)[1] for component in spec["components"]]
        for tag in ("h1", "h2", "h3", "p", "blockquote", "figure"):
            await expect(article.locator(tag)).to_have_count(tags.count(tag))
        await expect(article.locator("figure > figcaption")).to_have_count(tags.count("figure"))
        # A paragraph owns its text. NSH also inserts separate canvas hosts
        # for inline math and background layers behind inline code.
        await expect(article.locator("p > div.nsh-autoselect")).to_have_count(0)
        if scene == "docs":
            await expect(article.get_by_role(
                "img", name="e to the power of i pi plus one equals zero", exact=True
            )).to_have_count(1)
        await page.evaluate("document.fonts.ready")
        await scroller.locator("img").evaluate_all("imgs => Promise.all(imgs.map(img => img.decode()))")
        await page.evaluate("new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")

        if scene == "article" and touch and spec["preview"]["pixels"][0] == 358:
            # This 310 px line fits in Chromium even though measuring its
            # words and spaces separately adds a fraction of a CSS pixel.
            paragraph = scroller.get_by_test_id("typeset-block-2-p")
            await expect(paragraph.get_by_text(
                "working, because, as the docent told me", exact=True
            )).to_be_visible()

        with Image.open(BytesIO(await page.screenshot(animations="disabled"))) as png:
            shot = png.convert("RGB")
        if args.pages_only:
            record = spec["page"]
            path = record["file"]
            expected = contained_path(args.reference, path)
            result = save_capture(shot, contained_path(args.output, path), expected, record)
            assert not errors and not denied, (scene, profile, errors, denied)
            print(f"{scene}-{profile}: designer page", flush=True)
            return result

        frame = await preview.bounding_box()
        assert frame, (scene, profile)
        content_bottom = await scroller.evaluate(
            "el => el.firstElementChild.getBoundingClientRect().bottom"
        )
        left, top, right, _ = pixel_bounds(frame)
        bottom = ceil(content_bottom)
        assert 0 <= left < right <= width and 0 <= top < bottom <= height, (scene, profile, frame)
        preview_image = shot.crop((left, top, right, bottom))
        path = spec["preview"]["file"]
        record = {
            "preview": save_capture(
                preview_image, contained_path(args.output, path), contained_path(args.reference, path), spec["preview"]
            ),
            "components": {},
        }
        for component in spec["components"]:
            index, tag = component["id"].split("-", 1)
            node = scroller.get_by_test_id(f"typeset-block-{int(index)}-{tag}")
            frame = await node.bounding_box()
            assert frame, (scene, profile, component["id"])
            x, y, end_x, end_y = pixel_bounds(frame)
            assert left <= x < end_x <= right and top <= y < end_y <= bottom, (component, frame)
            path = component["file"]
            record["components"][component["id"]] = save_capture(
                shot.crop((x, y, end_x, end_y)),
                contained_path(args.output, path), contained_path(args.reference, path),
                component, preview_image, component["bounds"],
            )
        assert not errors and not denied, (scene, profile, errors, denied)
        print(f"{scene}-{profile}: {len(record['components'])} blocks", flush=True)
        return record


async def run(args, origin):
    manifest = (args.reference / "coverage.json").read_bytes()
    results = {}
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(executable_path=args.chromium)
        version = browser.version
        try:
            for scene, profiles in json.loads(manifest)["captures"].items():
                for profile, spec in profiles.items():
                    results[f"{scene}-{profile}"] = await capture(
                        browser, args, origin, scene, profile, spec
                    )
        finally:
            await browser.close()
    (args.output / "report.json").write_text(json.dumps(results, indent=2) + "\n")
    provenance = {
        "chromium": version,
        "referenceManifestSha256": sha256(manifest).hexdigest(),
        "siteEntrySha256": sha256((args.site / "index.html").read_bytes()).hexdigest(),
        "devicePixelRatio": 1,
    }
    (args.output / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, required=True, help="Packaged NSH documentation site")
    parser.add_argument("--reference", type=Path, required=True, help="shadcn Typeset baseline directory")
    parser.add_argument("--output", type=Path, required=True, help="Directory for captures and report")
    parser.add_argument("--pages-only", action="store_true", help="Capture complete designer pages")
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
