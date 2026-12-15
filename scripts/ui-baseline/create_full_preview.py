"""Audit Create cards, scroll endpoints, and the direct preview against shadcn."""

import argparse
import asyncio
from datetime import datetime
import hashlib
from io import BytesIO
import json
from math import ceil, floor
from pathlib import Path
import re

from PIL import Image, ImageChops, ImageStat
from playwright.async_api import async_playwright, expect

from create_comparison import drag, expect_picker_value
from create_options import serve
from page_pixels import reference_rgb, same_pixels

PROFILES = {"desktop": (1440, 1000), "phone": (390, 844)}
PREVIEWS = {"preview-01": 33, "preview-02": 31, "preview-03": 0}
NATIVE_IDS = {
    "contribution-history": "contribution-card",
    "payout-threshold": "payout-card",
    "savings-targets": "savings-targets-group",
    "recent-transactions": "transactions-card",
    "empty-distribute-track": "distribute-card",
    "claimable-balance": "balance-card",
    "icon-preview-grid": "icon-grid",
    "loading-card": "loading-card",
}


def reference_canvas(root, record, scene, profile, theme):
    name = Path(scene) / f"full-{profile}-{theme}.png"
    path = (root / name).resolve()
    if not path.is_relative_to(root) or record["file"] != name.as_posix():
        raise ValueError(f"Invalid reference path for {scene}/{profile}/{theme}")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != record["sha256"]:
        raise ValueError(f"Reference PNG has changed: {name}")
    with Image.open(BytesIO(data)) as source:
        if (source.format != "PNG" or list(source.size) != record["pixels"]
                or not (0 < source.width <= 4096 and 0 < source.height <= 4096)):
            raise ValueError(f"Invalid reference PNG: {name}")
        return source.convert("RGB")


async def bounds(node):
    await expect(node).to_have_count(1)
    rect = await node.bounding_box()
    if rect is None or rect["width"] <= 0 or rect["height"] <= 0:
        raise AssertionError(f"Missing layout bounds for {node}")
    return rect


def pixel_diff(actual, expected):
    same_dimensions = actual.size == expected.size
    width, height = (min(a, b) for a, b in zip(actual.size, expected.size))
    overlap = (0, 0, width, height)
    diff = ImageChops.difference(actual.crop(overlap), expected.crop(overlap))
    result = {
        "meanRgbDifference": round(sum(ImageStat.Stat(diff).mean) / 3, 3),
        "comparedPixels": width * height,
        "samePixels": same_dimensions and not diff.getbbox(),
    }
    if not same_dimensions:
        result["dimensionMismatch"] = [list(actual.size), list(expected.size)]
    return result


def offsets(total, viewport):
    return sorted({min(step, total - viewport) for step in range(0, total, viewport - 24)})


async def capture_canvas(page, viewport, grid, gallery_id):
    clip = {key: round(value) for key, value in viewport.items()}
    width, height = clip["width"], clip["height"]
    start = await bounds(grid)
    total_width, total_height = ceil(start["width"]), ceil(start["height"])
    if not (width < total_width <= 4096 and height < total_height <= 4096):
        raise AssertionError(f"Unexpected scrollable canvas dimensions: {start}")
    xs, ys = offsets(total_width, width), offsets(total_height, height)
    image = Image.new("RGB", (total_width, total_height))
    coverage = Image.new("L", image.size)
    await page.mouse.move(0, 0)
    for target_y in ys:
        for target_x in xs:
            # Input scrolling is exercised by scroll_to_end on the embedded
            # preview. Position each screenshot tile directly on the canvas.
            await page.evaluate("""([id, x, y]) => {
                document.querySelector(`[data-testid="${id}"]`).scrollLeft = x;
                document.querySelector('[data-testid="create-preview-vertical-scroll"]').scrollTop = y;
                return new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
            }""", [gallery_id, target_x, target_y])
            actual = await bounds(grid)
            actual_x = round(start["x"] - actual["x"])
            actual_y = round(start["y"] - actual["y"])
            if (actual_x, actual_y) != (target_x, target_y):
                raise AssertionError(
                    f"Canvas tile requested {(target_x, target_y)} but reached {(actual_x, actual_y)}"
                )
            screenshot = await page.screenshot(clip=clip, animations="disabled", caret="hide")
            with Image.open(BytesIO(screenshot)) as tile:
                assert tile.size == (width, height), tile.size
                image.paste(tile.convert("RGB"), (actual_x, actual_y))
                coverage.paste(255, (actual_x, actual_y, actual_x + width, actual_y + height))
    if coverage.getextrema() != (255, 255):
        raise AssertionError("Preview screenshots did not cover every canvas pixel")
    return image


async def scroll_to_end(page, viewport, grid, axis, touch):
    x, y = viewport["x"], viewport["y"]
    w, h = viewport["width"], viewport["height"]
    original = (await bounds(grid))[axis]
    last = original
    for _ in range(13):
        if touch:
            if axis == "x":
                await drag(page, (x + w - 25, y + 9), (x + 20, y + 9))
            else:
                await drag(page, (x + w - 9, y + h - 80), (x + w - 9, y + 55))
        else:
            await page.mouse.move(x + 10, y + 10)
            await page.mouse.wheel(2800 * (axis == "x"), 2800 * (axis == "y"))
        await asyncio.sleep(0.5)
        current = (await bounds(grid))[axis]
        if abs(current - last) < 0.5:
            if original - current <= 1:
                raise AssertionError(f"Create preview did not scroll along {axis}")
            return round(original - current, 2)
        last = current
    raise AssertionError(f"Create preview did not reach a stable {axis} scroll boundary")


async def set_dark(page):
    appearance = page.get_by_role("combobox", name="Appearance", exact=True)
    if (await appearance.inner_text()).strip() != "Dark":
        await page.get_by_role("button", name="Theme", exact=True).click()
    await expect_picker_value(appearance, "Dark")


async def check_placeholder(page, origin, root, out, scene, profile, theme, expected):
    if expected["cards"]:
        raise ValueError(f"Unexpected cards in {scene}")
    await page.goto(f"{origin}/create?item={scene}&display=canvas", wait_until="domcontentloaded")
    preview = page.get_by_test_id("create-theme-preview")
    await expect(preview.get_by_text("Preview 03", exact=True)).to_be_visible(timeout=30000)
    await expect(page.get_by_test_id("create-preview-grid")).to_have_count(0)
    await expect(page.get_by_test_id("create-preview-switch")).to_have_count(0)
    if theme == "dark":
        await set_dark(page)
    clip = {key: round(value) for key, value in (await bounds(preview)).items()}
    screenshot = await page.screenshot(clip=clip, animations="disabled", caret="hide")
    reference = reference_canvas(root, expected["full"], scene, profile, theme)
    with Image.open(BytesIO(screenshot)) as image:
        canvas = image.convert("RGB")
    canvas.save(out / f"{scene}-{profile}-{theme}-full.png")
    return {"referencePixels": list(reference.size), "nativePixels": list(canvas.size),
            "cards": {}, "geometryMismatches": 0, "full": pixel_diff(canvas, reference)}


async def check(page, origin, root, out, scene, profile, theme, expected):
    if scene == "preview-03":
        return await check_placeholder(page, origin, root, out, scene, profile, theme, expected)
    await page.goto(origin + "/create", wait_until="domcontentloaded")
    if theme == "dark":
        await set_dark(page)
    button = page.get_by_role("button", name=f"Preview {scene[-2:]}", exact=True)
    await button.click()
    await expect(button).to_have_attribute("aria-pressed", "true")
    if scene == "preview-02":
        await expect(page).to_have_url(re.compile(r"[?&]item=preview(?:&|$)"))
    grid = page.get_by_test_id("create-preview-grid")
    viewport = await bounds(page.get_by_test_id("create-theme-preview"))
    box = await bounds(grid)
    reference = reference_canvas(root, expected["full"], scene, profile, theme)
    report = {"referencePixels": list(reference.size), "nativePixels": [box["width"], box["height"]],
              "cards": {}, "geometryMismatches": 0}
    if len(expected["cards"]) != PREVIEWS[scene]:
        raise ValueError(f"Wrong baseline inventory for {scene}")
    for record in expected["cards"]:
        slug = record["id"]
        if not re.fullmatch(r"[a-z0-9-]+", slug) or slug in report["cards"]:
            raise ValueError(f"Invalid or repeated card {slug!r}")
        default_id = f"{slug}-card" if scene == "preview-01" else slug
        card = await bounds(grid.get_by_test_id(f"create-{NATIVE_IDS.get(slug, default_id)}"))
        left, top, right, bottom = record["bounds"]
        if (not all(type(value) is int for value in (left, top, right, bottom))
                or not (0 <= left < right <= reference.width and 0 <= top < bottom <= reference.height)):
            raise ValueError(f"Reference card is outside the canvas: {slug}")
        actual = [card["x"] - box["x"], card["y"] - box["y"], card["width"], card["height"]]
        delta = [round(a - b, 2) for a, b in zip(actual, (left, top, right - left, bottom - top))]
        x, y, width, height = actual
        # The reference encloses fractional bounds with floor and ceil.
        # Allow one pixel per edge even when the width differs by two pixels.
        edges = (x, y, x + width, y + height)
        edge_delta = [round(a - b, 2) for a, b in zip(edges, (left, top, right, bottom))]
        report["cards"][slug] = {"native": actual, "delta": delta, "edgeDelta": edge_delta}
        report["geometryMismatches"] += any(abs(d) > 1 for d in edge_delta)
    name = f"{scene}-{profile}-{theme}"
    touch = profile == "phone"
    report["horizontalTravel"] = await scroll_to_end(page, viewport, grid, "x", touch)
    report["verticalTravel"] = await scroll_to_end(page, viewport, grid, "y", touch)
    gallery_id = "create-dashboard-preview" if scene == "preview-01" else "create-showcase-preview"
    horizontal = page.get_by_test_id(gallery_id)
    vertical = page.get_by_test_id("create-preview-vertical-scroll")
    horizontal_extent = await horizontal.evaluate("el => el.scrollWidth - el.clientWidth")
    vertical_extent = await vertical.evaluate("el => el.scrollHeight - el.clientHeight")
    for axis, travel, extent in (("x", report["horizontalTravel"], horizontal_extent),
                                 ("y", report["verticalTravel"], vertical_extent)):
        if abs(travel - extent) > 2:
            raise AssertionError(f"{scene} stopped early on {axis}: {travel} vs {extent}")

    # Capture the same canvas in isolation so the fixed preview buttons and
    # rounded frame do not cover pixels at the scroll edges.
    item = "preview-02" if scene == "preview-01" else "preview"
    await page.goto(f"{origin}/create?item={item}&display=canvas", wait_until="domcontentloaded")
    await expect(page.get_by_test_id(gallery_id)).to_be_attached(timeout=30000)
    await expect(page.get_by_test_id("create-preview-switch")).to_have_count(0)
    if theme == "dark":
        await set_dark(page)
    viewport = await bounds(page.get_by_test_id("create-theme-preview"))
    canvas = await capture_canvas(page, viewport, grid, gallery_id)
    canvas.save(out / f"{name}-full.png")
    report["full"] = pixel_diff(canvas, reference)
    for record in expected["cards"]:
        slug = record["id"]
        actual = report["cards"][slug]["native"]
        left, top, width, height = actual
        coords = (floor(left), floor(top), ceil(left + width), ceil(top + height))
        sample = canvas.crop(coords)
        card_png = Path(scene) / "cards" / slug / f"{profile}-{theme}.png"
        path = (root / card_png).resolve()
        if not path.is_relative_to(root) or record["file"] != card_png.as_posix():
            raise ValueError(f"Invalid reference card path: {slug}")
        reference_box = tuple(record["bounds"])
        target = reference_rgb(path, record)
        if not same_pixels(reference.crop(reference_box), target):
            raise ValueError(f"Reference card does not match its canvas: {slug}")
        (out / card_png).parent.mkdir(parents=True, exist_ok=True)
        sample.save(out / card_png)
        card = report["cards"][slug]
        card["png"] = str(card_png)
        card["pixels"] = pixel_diff(sample, target)
        # Compare both canvases at the same coordinates so layout rounding
        # cannot shift one sample relative to the other.
        if reference_box[2] <= canvas.width and reference_box[3] <= canvas.height:
            card["canvasPixels"] = pixel_diff(canvas.crop(reference_box), target)
    return report


async def run(args, origin):
    root = args.reference.resolve()
    manifest = json.loads((root / "coverage.json").read_text())
    coverage = manifest["captures"]
    captured_at = datetime.fromisoformat(manifest["capturedAt"])
    report = {}
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(executable_path=args.chromium)
        try:
            for profile, (width, height) in PROFILES.items():
                if args.profile and profile != args.profile:
                    continue
                phone = profile == "phone"
                for theme in ("light", "dark"):
                    for scene in PREVIEWS:
                        if args.preview and scene != args.preview:
                            continue
                        context = await browser.new_context(
                            viewport={"width": width, "height": height},
                            device_scale_factor=1,
                            has_touch=phone,
                            is_mobile=phone,
                            reduced_motion="reduce",
                            service_workers="block",
                            timezone_id="UTC",
                        )
                        try:
                            async def local_request(route):
                                if route.request.url.startswith(origin + "/"):
                                    await route.continue_()
                                else:
                                    await route.abort()
                            await context.route("**/*", local_request)
                            page = await context.new_page()
                            await page.clock.set_fixed_time(captured_at)
                            result = await check(
                                page, origin, root, args.out, scene, profile, theme,
                                coverage[scene][f"{profile}-{theme}"],
                            )
                            key = f"{scene}-{profile}-{theme}"
                            report[key] = result
                            print(key, len(result["cards"]), "cards", result["geometryMismatches"], "geometry mismatches", result["full"], flush=True)
                            (args.out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
                        finally:
                            await context.close()
        finally:
            await browser.close()
    if args.require_exact and any(result["geometryMismatches"] or not result["full"]["samePixels"]
                                  or any(not card["pixels"]["samePixels"] for card in result["cards"].values()) for result in report.values()):
        raise SystemExit("Create differs from the complete upstream baseline")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, required=True)
    parser.add_argument("--reference", type=Path, required=True, help="Pinned shadcn-baselines/create directory")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--profile", choices=PROFILES)
    parser.add_argument("--preview", choices=PREVIEWS)
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    parser.add_argument("--require-exact", action="store_true")
    args = parser.parse_args()
    args.out = args.out.resolve()
    if any(args.out.is_relative_to(root) or root.is_relative_to(args.out)
           for root in (args.site.resolve(), args.reference.resolve())):
        parser.error("Output must be separate from the site and references")
    args.out.mkdir(parents=True, exist_ok=True)
    with serve(args.site) as origin:
        asyncio.run(run(args, origin))
