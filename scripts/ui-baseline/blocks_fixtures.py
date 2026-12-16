"""Capture standalone Blocks and complete gallery pages against a pinned shadcn baseline."""

import argparse
import asyncio
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from statistics import mean
from urllib.parse import urlencode

from PIL import Image, ImageChops, ImageDraw, ImageOps, ImageStat
from playwright.async_api import async_playwright, expect

from create_options import serve
from page_pixels import reference_rgb, same_pixels


PROFILES = {"desktop": (1440, 1000), "phone": (390, 844)}
ROUTES = {"all": "Featured", "sidebar": "Sidebar", "login": "Login", "signup": "Signup"}
# Capture complete compositor frames, including asynchronously decoded avatars.
CHROMIUM_ARGS = [
    "--disable-partial-raster",
    "--disable-checker-imaging",
    "--disable-gpu-rasterization",
]
EXAMPLES = re.compile(r"(?:dashboard|sidebar|login|signup)-[0-9]{2}")


def gallery_path(section):
    return "/blocks" if section == "all" else f"/blocks/{section}"


def fixture_id(slug):
    family, _ = slug.split("-")
    if family in ("login", "signup"):
        return "blocks-auth-fixture"
    return {
        "dashboard-01": "blocks-native-dashboard",
        "sidebar-09": "blocks-inbox-fixture",
        "sidebar-13": "blocks-settings-fixture",
        "sidebar-10": "blocks-projects-fixture",
        "sidebar-12": "blocks-projects-fixture",
        "sidebar-15": "blocks-projects-fixture",
    }.get(slug, "blocks-native-sidebar")


async def ready(page):
    await page.evaluate("""async () => {
        await document.fonts.ready;
        const visible = [...document.images].filter(image => {
            const box = image.getBoundingClientRect();
            return box.height > 0 && box.bottom > 0 && box.top < innerHeight;
        });
        await Promise.all(visible.map(image => image.decode()));
        await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
    }""")


async def screenshot(page, clip=None):
    with Image.open(BytesIO(await page.screenshot(animations="disabled", clip=clip))) as png:
        return png.convert("RGB")


async def scroll_strips(page, scroll, rect, total):
    left, top, width, visible = rect
    bottom = top + visible
    for offset in range(visible, total, visible):
        actual = await scroll.evaluate("""(node, offset) => {
            node.scrollTop = offset;
            return Math.round(node.scrollTop);
        }""", offset)
        y = top + offset - actual
        if not top <= y < bottom:
            raise ValueError(f"Uncovered Blocks scroll offset: {offset}, {actual}")
        await ready(page)
        # The transient desktop thumb appears on scroll, even with reduced
        # motion. Let it fade naturally before stitching this strip.
        await page.wait_for_function(
            """node => [...node.querySelectorAll(':scope > .nsh-bar > div')]
                .every(thumb => getComputedStyle(thumb).opacity === '0')""",
            arg=await scroll.element_handle(), timeout=5000,
        )
        yield top + offset, await screenshot(
            page, {"x": left, "y": y, "width": width, "height": bottom - y}
        )


async def capture_gallery(page, gallery, width, height):
    scroll = gallery.locator(":scope > .nsh-scroll").first
    await expect(scroll).to_be_visible()
    top, total, visible = await scroll.evaluate("""node => [
        Math.round(node.getBoundingClientRect().top), node.scrollHeight, node.clientHeight
    ]""")
    if not (0 < top < height and top + visible == height and total >= visible):
        raise ValueError(f"Invalid Blocks scroll geometry: {top}, {total}, {visible}")
    await ready(page)
    output = Image.new("RGB", (width, top + total))
    output.paste(await screenshot(page), (0, 0))
    # Keep the header once, then capture only each newly exposed strip.
    async for y, strip in scroll_strips(page, scroll, (0, top, width, visible), total):
        output.paste(strip, (0, y))
    return output


async def capture_fixture_content(page, fixture):
    viewport = await screenshot(page)
    width, height = viewport.size
    scrolls = fixture.locator(".nsh-scroll")
    regions = await scrolls.evaluate_all("""nodes => nodes.map(node => {
        const bounds = node.getBoundingClientRect();
        return [Math.round(bounds.x), Math.round(bounds.y),
                Math.round(bounds.width), node.clientHeight, node.scrollHeight];
    })""")
    for index, (left, top, span, visible, total) in enumerate(regions):
        bottom = top + visible
        # The main pane reaches the fixture's lower edge. Menus, navigation
        # rails, and embedded panels keep their original viewport positions.
        if not (total > visible > 0 and span > width / 2 and 0 <= left <= width - span
                and 0 <= top and height - 8 <= bottom <= height):
            continue
        full_height = height + total - visible
        if span == width:
            output = Image.new("RGB", (width, full_height))
        else:
            # Expose the fixture's own backdrop below its fixed rails. Keep
            # .nsh-root at the original viewport size: resizing it relayouts
            # the rails and changes vh-based content. No styles persist into
            # the scroll captures. Reject any change to the original frame.
            test_id = await fixture.get_attribute("data-testid")
            if not re.fullmatch(r"blocks-[a-z-]+", test_id or ""):
                raise ValueError(f"Invalid Blocks fixture ID: {test_id}")
            style = f"""
                .nsh-root {{ overflow: visible !important }}
                html, body, [data-testid="{test_id}"] {{ min-height: {full_height}px !important }}
            """
            data = await page.screenshot(full_page=True, animations="disabled", style=style)
            with Image.open(BytesIO(data)) as png:
                output = png.convert("RGB")
            # Chromium can rasterize shadows in the scroll pane differently
            # during a full-page shot. Use that shot only below the fixed
            # rails. Check both rails and the entire restored viewport.
            if output.size != (width, full_height) or not same_pixels(
                await screenshot(page), viewport
            ):
                raise ValueError(f"Blocks full capture changed the viewport: {test_id}")
            for x0, x1 in ((0, left), (left + span, width)):
                bounds = (x0, 0, x1, height)
                if x0 < x1 and not same_pixels(output.crop(bounds), viewport.crop(bounds)):
                    raise ValueError(f"Blocks full capture changed a fixed rail: {test_id}")
        output.paste(viewport, (0, 0))
        async for y, strip in scroll_strips(
            page, scrolls.nth(index), (left, top, span, visible), total
        ):
            output.paste(strip, (left, y))
        if bottom < height:
            footer = viewport.crop((left, bottom, left + span, height))
            output.paste(footer, (left, top + total))
        return output
    return viewport


async def show_gallery(page, origin, section, shade):
    response = await page.goto(origin + gallery_path(section), wait_until="domcontentloaded")
    assert response and response.ok, section
    gallery = page.get_by_test_id("blocks-gallery")
    nav = gallery.get_by_role("navigation", name="Block categories")
    await expect(nav.get_by_role("button", name=ROUTES[section], exact=True)).to_have_attribute(
        "aria-current", "page", timeout=30000
    )
    if shade == "dark":
        dark = page.locator(".nsh-scheme-dark").first
        if not await dark.count():
            await gallery.get_by_role("button", name="Theme", exact=True).click()
        await expect(dark).to_be_attached()
    await page.mouse.move(0, 0)
    return gallery


async def push_route(page, route):
    await page.evaluate("""path => {
        history.pushState(history.state, "", path);
        dispatchEvent(new PopStateEvent("popstate", {state: history.state}));
    }""", route)


async def check_preview_history(page):
    fixture = page.get_by_test_id("blocks-auth-fixture")
    password = fixture.locator('input[aria-label="Password"]')
    email = fixture.locator('input[aria-label="Email"]')
    await email.fill("fixture@example.test")
    await password.fill("dummy-value")
    await push_route(page, "/blocks/signup?preview=signup-05")
    await expect(password).to_have_count(0)
    await expect(email).to_have_value("")
    await page.go_back()
    await expect(password).to_have_value("")
    await expect(email).to_have_value("")
    await page.go_forward()
    await expect(password).to_have_count(0)
    await expect(email).to_be_visible()
    await push_route(page, "/blocks/signup?preview=unknown")
    await expect(page.get_by_test_id("blocks-gallery")).to_be_visible()
    await expect(fixture).to_have_count(0)


async def capture_example(page, origin, slug, shade, *, complete=False):
    section = slug.split("-")[0]
    if section == "dashboard":
        section = "all"
    route = gallery_path(section) + "?" + urlencode({"preview": slug})
    if shade == "dark":
        await show_gallery(page, origin, section, shade)
        # Stay in the current category to exercise query-only navigation
        # and retain the selected color scheme.
        await push_route(page, route)
        await expect(page.get_by_test_id(fixture_id(slug))).to_be_visible(timeout=15000)
    else:
        response = await page.goto(origin + route, wait_until="domcontentloaded")
        assert response and response.ok, slug
        await expect(page.get_by_test_id(fixture_id(slug))).to_be_visible(timeout=30000)
    await expect(page.get_by_test_id("blocks-gallery")).to_have_count(0)
    fixture = page.get_by_test_id(fixture_id(slug))
    if complete and slug == "dashboard-01" and page.viewport_size["width"] >= 1024:
        # The pinned desktop standalone capture uses the seven-day chart.
        period = fixture.get_by_role("button", name="Last 7 days", exact=True)
        await period.click()
        await expect(period).to_have_attribute("aria-pressed", "true")
        await page.mouse.move(0, 0)
    await ready(page)
    if complete:
        return await capture_fixture_content(page, fixture)
    return await screenshot(page)


def contained(root, name):
    path = (root / name).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"Blocks capture path leaves its directory: {name}")
    return path


def save(image, args, record):
    if image.mode != "RGB":
        raise ValueError("Blocks captures must be opaque RGB")
    name = record["file"]
    expected = read_reference(args.reference, record)
    target = contained(args.output, name)
    target.parent.mkdir(parents=True, exist_ok=True)
    image.save(target)
    return {**compare(image, expected), "upstreamMissingImages": record.get("upstreamMissingImages", [])}


def read_reference(root, record):
    return reference_rgb(contained(root, record["file"]), {
        "sha256": record["sha256"], "pixels": [record["width"], record["height"]]
    })


def compare(image, expected):
    overlap = (min(image.width, expected.width), min(image.height, expected.height))
    box = (0, 0, *overlap)
    actual = image.crop(box)
    difference = ImageChops.difference(actual, expected.crop(box))
    compared_pixels = overlap[0] * overlap[1]
    return {
        "actual": image.size,
        "samePixels": same_pixels(image, expected),
        "reference": expected.size,
        "overlap": overlap,
        "comparedPixels": compared_pixels,
        "referenceCoverage": round(compared_pixels / (expected.width * expected.height), 6),
        "meanRgb": round(mean(ImageStat.Stat(difference).mean), 4),
    }


def signup_frames(page):
    """Locate the paired border rows in the upstream 390px phone listing."""
    if page.width != PROFILES["phone"][0]:
        raise ValueError("Unexpected Signup phone width")
    # 24px gallery gutters and a 1px border. Exclude rounded corners
    # when locating the horizontal rules. Dark borders vary over the page.
    rows = []
    for y in range(page.height):
        low, high = page.crop((40, y, page.width - 40, y + 1)).getextrema()[0]
        if high - low <= 2 and abs(page.getpixel((0, y))[0] - low) >= 16:
            rows.append(y)
    if len(rows) != 10:
        raise ValueError("Cannot identify five Signup thumbnail frames")
    boxes = []
    for top, bottom in zip(rows[::2], rows[1::2]):
        box = (25, top + 1, page.width - 25, bottom)
        if abs(bottom - top - 1 - (page.width - 50) * 5 / 8) > 1:
            raise ValueError("Unexpected Signup thumbnail aspect ratio")
        boxes.append(box)
    return boxes


def signup_reference(page, sources):
    """Build a supplemental reference exclusively from upstream pixels."""
    boxes = signup_frames(page)
    derived = page.copy()
    for box, source in zip(boxes, sources, strict=True):
        size = (box[2] - box[0], box[3] - box[1])
        # Match the gallery's 1440x900 object-cover and rounded-xl border.
        cover = ImageOps.fit(source, (1440, 900), method=Image.Resampling.LANCZOS)
        mask = Image.new("L", size)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), 11, fill=255)
        derived.paste(cover.resize(size, Image.Resampling.LANCZOS), box, mask)
    return derived, boxes


def signup_diagnostics(args, records):
    results = {}
    for shade in ("light", "dark"):
        name = f"gallery/signup/phone-{shade}.png"
        listing = records[name]
        failures = listing.get("upstreamMissingImages", [])
        if not failures:
            continue
        slugs = [f"signup-{index:02d}" for index in range(1, 6)]
        expected = {f"https://ui.shadcn.com/r/styles/new-york/{slug}-{shade}.png" for slug in slugs}
        if (len(failures) != len(slugs)
                or {item["url"] for item in failures if item["status"] == 404} != expected
                or [item["slug"] for item in listing["embeddedExamples"]] != slugs):
            raise ValueError("Unexpected missing Signup previews")
        inputs = [f"examples/{slug}/desktop-{shade}.png" for slug in slugs]
        derived, boxes = signup_reference(
            read_reference(args.reference, listing),
            (read_reference(args.reference, records[path]) for path in inputs),
        )
        target = contained(args.output, f"supplemental/signup/phone-{shade}.png")
        target.parent.mkdir(parents=True, exist_ok=True)
        derived.save(target)
        with Image.open(contained(args.output, name)) as png:
            actual = png.convert("RGB")
        results[name] = {
            "originalSha256": listing["sha256"],
            "supplementalSha256": sha256(target.read_bytes()).hexdigest(),
            "fit": "center cover 1440x900, Lanczos to inner frame, radius 11px",
            "sources": [{"file": path, "sha256": records[path]["sha256"], "box": box}
                        for path, box in zip(inputs, boxes)],
            **compare(actual, derived),
        }
    if results:
        contained(args.output, "supplemental/signup/report.json").write_text(
            json.dumps(results, indent=2) + "\n"
        )
    return results


async def capture_profile(browser, args, origin, profile, shade, tasks, records):
    width, height = PROFILES[profile]
    touch = profile == "phone"
    async with await browser.new_context(
        viewport={"width": width, "height": height}, device_scale_factor=1,
        has_touch=touch, is_mobile=touch, service_workers="block", reduced_motion="reduce",
        color_scheme=shade, locale="en-US", timezone_id="UTC",
    ) as context:
        denied = []

        async def local_get(route):
            request = route.request
            if request.url.startswith(origin + "/") and request.method == "GET":
                await route.continue_()
            else:
                denied.append((request.method, request.url))
                await route.abort()

        await context.route("**/*", local_get)
        results = {}
        for scope, item in tasks:
            errors = []
            page = await context.new_page()
            try:
                page.on("pageerror", lambda error: errors.append(str(error)))
                if scope == "gallery":
                    gallery = await show_gallery(page, origin, item, shade)
                    image = await capture_gallery(page, gallery, width, height)
                else:
                    image = await capture_example(page, origin, item, shade, complete=True)
                if scope == "examples" and item == "signup-01":
                    await check_preview_history(page)
                assert not errors and not denied, (scope, item, profile, shade, errors, denied)
                name = f"{scope}/{item}/{profile}-{shade}.png"
                results[name] = save(image, args, records[name])
                print(name, results[name]["meanRgb"], flush=True)
            finally:
                await page.close()
        return results


async def run(args, origin):
    manifest = (args.reference / "coverage.json").read_bytes()
    spec = json.loads(manifest)
    slugs = spec["uniqueListedExamples"]
    if len(set(slugs)) != len(slugs) or not all(EXAMPLES.fullmatch(slug) for slug in slugs):
        raise ValueError("Invalid Blocks fixture inventory")
    records = {record["file"]: record for record in spec["captures"]}
    tasks = [("gallery", section) for section in ROUTES] + [("examples", slug) for slug in slugs]
    expected = {f"{scope}/{item}/{profile}-{shade}.png"
                for scope, item in tasks for profile in PROFILES for shade in ("light", "dark")}
    if set(records) != expected or len(records) != len(spec["captures"]):
        raise ValueError("Blocks manifest does not cover every profile and theme")
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(
            executable_path=args.chromium, args=CHROMIUM_ARGS
        )
        try:
            reports = await asyncio.gather(*(
                capture_profile(browser, args, origin, profile, shade, tasks, records)
                for profile in PROFILES for shade in ("light", "dark")
            ))
            version = browser.version
        finally:
            await browser.close()
    report = {
        "chromium": version,
        "chromiumArgs": CHROMIUM_ARGS,
        "referenceManifestSha256": sha256(manifest).hexdigest(),
        "siteEntrySha256": sha256((args.site / "index.html").read_bytes()).hexdigest(),
        "deviceScaleFactor": 1,
        "viewports": PROFILES,
        "captures": {name: result for part in reports for name, result in part.items()},
    }
    report["supplementalSignup"] = signup_diagnostics(args, records)
    contained(args.output, "report.json").write_text(json.dumps(report, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, required=True, help="Packaged NSH documentation site")
    parser.add_argument("--reference", type=Path, required=True, help="Pinned shadcn Blocks baseline directory")
    parser.add_argument("--output", type=Path, required=True, help="Directory for captures and report")
    parser.add_argument("--chromium", default="/usr/bin/chromium", help="Chromium executable")
    args = parser.parse_args()
    args.site = args.site.resolve()
    args.reference = args.reference.resolve()
    args.output = args.output.resolve()
    if any(args.output.is_relative_to(root) or root.is_relative_to(args.output)
           for root in (args.reference, args.site)):
        parser.error("--output must be separate from the reference and packaged site")
    with serve(args.site) as origin:
        asyncio.run(run(args, origin))


if __name__ == "__main__":
    main()
