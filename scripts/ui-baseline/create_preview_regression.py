"""Verify Create picker behavior, rendered styles and bundled icon glyphs."""

import argparse
import asyncio
from datetime import datetime, timezone
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import io
import json
import re

from PIL import Image, ImageChops, ImageDraw, ImageStat
from playwright.async_api import async_playwright, expect

from create_exports import clipboard, decode
from create_options import PROFILES, PageAudit, choose, serve, slug, swipe


STYLES = {"Nova": 32, "Vega": 36, "Maia": 36, "Lyra": 32,
          "Mira": 28, "Luma": 36, "Sera": 40, "Rhea": 32}
ICONS = ["Lucide", "Hugeicons", "Tabler", "Phosphor", "Remix Icon"]


async def specimen(worker, node, path, padding=0):
    await expect(node).to_be_attached()
    await node.scroll_into_view_if_needed()
    box = await node.bounding_box()
    viewport = worker.page.viewport_size

    # The docs page is a Native Shell scroll surface. Native input can bring
    # the entire mobile card into view after the picker scrolled down to itself.
    if box["y"] < 1 and worker.mobile:
        await swipe(worker.page, 8, 155, 785)
        await asyncio.sleep(0.7)
        box = await node.bounding_box()
    left, top = round(box["x"]), round(box["y"])
    right = round(box["x"] + box["width"])
    bottom = round(box["y"] + box["height"])
    assert 0 <= left < right <= viewport["width"] and 0 <= top < bottom <= viewport["height"], box

    data = await worker.page.screenshot(type="png", timeout=15000)
    image = Image.open(io.BytesIO(data)).convert("RGB").crop((
        max(0, left - padding), max(0, top - padding),
        min(viewport["width"], right + padding), min(viewport["height"], bottom + padding),
    ))
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, lossless=True)
    return image, box


def icon_mask(image, dark=False, minimum_ink=20):
    data = bytes(255 if (sum(pixel) > 500 if dark else sum(pixel) < 440) else 0
                 for pixel in image.getdata())
    assert min(data) == 0 and data.count(255) >= minimum_ink, "The icon is blank or clipped"
    return sha256(data).hexdigest(), data.count(255)


def surface_inset(image):
    ink = image.getpixel((image.width // 2, 1))
    return next(x for x in range(24)
                if sum(abs(a-b) for a, b in zip(image.getpixel((x, 1)), ink)) < 105)


async def verify_contribution_report(worker):
    card = worker.page.get_by_test_id("create-contribution-card")
    button = card.get_by_role("button", name="View Full Report", exact=True)
    details = card.get_by_text("6 contributions scheduled over the last 6 months.", exact=True)
    await expect(button).to_have_attribute("aria-expanded", "false")
    await expect(button.locator("img")).to_have_count(0)
    await worker.press(button)
    await expect(button).to_have_attribute("aria-expanded", "true")
    await expect(details).to_be_visible()
    await worker.press(button)
    await expect(button).to_have_attribute("aria-expanded", "false")
    await expect(details).to_have_count(0)


async def verify_default_preview_icons(worker, out):
    dashboard = worker.page.get_by_test_id("create-dashboard-preview")
    swatch = worker.page.get_by_test_id("create-icon-library-swatch")
    transaction = dashboard.get_by_test_id("create-transaction-icon").first
    swatches, transactions = {}, {}
    for name in ICONS:
        await choose(worker, "Icon library", name)
        await expect(dashboard).to_be_visible()
        folder = out / "default-preview-icons" / slug(name)
        swatch_image, _ = await specimen(worker, swatch, folder / "swatch.webp")
        transaction_image, _ = await specimen(worker, transaction, folder / "transaction.webp")
        swatches[name] = icon_mask(swatch_image, dark=True)[0]
        transactions[name] = icon_mask(transaction_image, minimum_ink=6)[0]
    assert len(set(swatches.values())) == len(ICONS), swatches
    assert len(set(transactions.values())) > 1, transactions
    await choose(worker, "Icon library", "Lucide")
    return {"swatches": swatches, "transaction_icons": transactions}


async def verify_card_icons(worker):
    previews = {
        "Preview 01": {"create-transaction-icon": 5, "create-sidebar-item-icon": 18},
        "Preview 02": {"create-invite-copy-icon": 1, "create-upload-icon": 1},
    }
    results = {}
    for preview, cases in previews.items():
        await worker.press(worker.page.get_by_role("button", name=preview, exact=True))
        results[preview] = {}
        for library in ICONS:
            await choose(worker, "Icon library", library)
            for test_id, count in cases.items():
                images = worker.page.get_by_test_id(test_id).locator("img")
                await expect(images).to_have_count(count)
                await expect(images.first).to_have_attribute("src", re.compile(r"^data:image/svg\+xml,"))
                sources = await images.evaluate_all("(nodes) => nodes.map((node) => node.src)")
                results[preview].setdefault(test_id, {})[library] = tuple(
                    sha256(source.encode()).hexdigest() for source in sources
                )
        for test_id, libraries in results[preview].items():
            assert len(set(libraries.values())) == len(ICONS), (preview, test_id)
            assert all(len(set(sources)) > 1 for sources in zip(*libraries.values())), (preview, test_id)
    await choose(worker, "Icon library", "Lucide")
    return results


async def verify_picker_placement(worker):
    dock = worker.page.get_by_test_id("create-dock")
    fields = ("Style", "Icon library") if worker.mobile else ("Style",)
    for field in fields:
        picker = worker.picker(field)
        selected = await worker.selected(field, picker)
        await worker.opened(picker)
        menu = worker.menu()
        await menu.evaluate("(node) => Promise.all(node.getAnimations().map(a => a.finished))")
        popup = await menu.bounding_box()
        if worker.mobile:
            anchor = await dock.bounding_box()
            popup_center = popup["x"] + popup["width"] / 2
            dock_center = anchor["x"] + anchor["width"] / 2
            assert abs(popup_center - dock_center) <= 2, (field, popup, anchor)
            assert popup["y"] + popup["height"] <= anchor["y"] - 8, (field, popup, anchor)
        else:
            anchor = await picker.bounding_box()
            assert 18 <= popup["x"] - anchor["x"] - anchor["width"] <= 30, (field, popup, anchor)
            assert abs(popup["y"] - anchor["y"]) <= 10, (field, popup, anchor)
        await worker.close_menu()
        assert await worker.selected(field, picker) == selected

    if worker.mobile:
        field = "Body font"
        picker = worker.picker(field)
        selected = await worker.selected(field, picker)
        await choose(worker, field, "Instrument Serif")
        await choose(worker, field, selected)


async def verify_picker_hover(worker):
    page = worker.page
    icon = page.get_by_test_id("create-transaction-icon").first.locator("img")
    selected_icon = await icon.get_attribute("src")
    selected_url = page.url
    library = worker.picker("Icon library")
    await worker.opened(library)
    hugeicons = await worker.row("Icon library", "Hugeicons")
    await hugeicons.hover(position={"x": 2, "y": 2})
    await expect(icon).not_to_have_attribute("src", selected_icon)
    await expect(hugeicons).not_to_have_attribute("aria-selected", "true")
    assert await worker.selected("Icon library", library) == "Lucide"
    assert page.url == selected_url
    hovered_icon = await icon.get_attribute("src")
    await hugeicons.hover()
    await expect(icon).to_have_attribute("src", hovered_icon)

    await page.mouse.move(2, 2)
    await expect(worker.menu()).to_be_visible()
    await expect(icon).to_have_attribute("src", selected_icon)
    await hugeicons.hover()
    await expect(icon).to_have_attribute("src", hovered_icon)
    await worker.close_menu()
    await expect(icon).to_have_attribute("src", selected_icon)
    assert page.url == selected_url

    await choose(worker, "Icon library", "Hugeicons")
    await expect(icon).to_have_attribute("src", hovered_icon)
    assert await worker.selected("Icon library", library) == "Hugeicons"
    await choose(worker, "Icon library", "Lucide")

    radius = worker.picker("Radius")
    card = page.get_by_test_id("create-contribution-card")
    selected_radius = await card.evaluate("(node) => getComputedStyle(node).borderTopLeftRadius")
    await worker.opened(radius)
    none = await worker.row("Radius", "None")
    await none.hover()
    await expect(card).to_have_css("border-top-left-radius", "0px")
    await expect(none).not_to_have_attribute("aria-selected", "true")
    await page.mouse.click(2, 2)
    await expect(worker.menu()).not_to_be_visible()
    await expect(card).to_have_css("border-top-left-radius", selected_radius)
    assert await worker.selected("Radius", radius) == "Default"


async def verify_payment_calendar(browser, origin, profile, width, height):
    """A sixth calendar week must push the payment list down without clipping it."""
    mobile = profile == "mobile"
    context = await browser.new_context(
        viewport={"width": width, "height": height}, timezone_id="UTC",
        is_mobile=mobile, has_touch=mobile, reduced_motion="reduce",
    )
    try:
        page = await context.new_page()
        # December 2026 has five rows. January 2027 has six.
        await page.clock.set_fixed_time(datetime(2026, 12, 8, 12, tzinfo=timezone.utc))
        await page.goto(origin + "/create?item=preview-02&display=canvas")
        card = page.get_by_test_id("create-upcoming-payments-card")
        await expect(card).to_be_visible(timeout=30000)

        async def measure(month):
            await expect(card.get_by_text(month, exact=True)).to_be_visible()
            box = await card.bounding_box()
            last = await card.get_by_text("Apr 22, 2024", exact=True).bounding_box()
            assert box and last, f"Missing payment details in {month}"
            inset = box["y"] + box["height"] - last["y"] - last["height"]
            assert inset > 0, f"Last payment clipped in {month}"
            return box["height"], inset

        height_before, inset_before = await measure("December")
        await card.get_by_role("button", name="Next month", exact=True).press("Enter")
        expanded, inset = await measure("January")
        assert expanded > height_before and abs(inset - inset_before) <= 1, (expanded, inset)
        await card.get_by_role("button", name="Previous month", exact=True).press("Enter")
        assert await measure("December") == (height_before, inset_before)
    finally:
        await context.close()


async def verify_compact_keyboard(browser, origin, out):
    context = await browser.new_context(viewport={"width": 720, "height": 900})
    worker = PageAudit(await context.new_page(), "nsh", "desktop", out, origin)
    page = worker.page
    try:
        await worker.enter()
        style = worker.picker("Style")
        await style.press("Enter")
        await expect(worker.menu()).to_be_visible()
        await expect(style).to_have_attribute("aria-activedescendant", re.compile(".+"))
        await style.press("ArrowDown")
        await style.press("Enter")
        await expect(worker.menu()).not_to_be_visible()
        assert await worker.selected("Style", style) == "Maia"
        await expect(style).to_be_focused()

        font = worker.picker("Body font")
        await font.press("ArrowDown")
        await expect(worker.menu()).to_be_visible()
        await font.press("End")
        last = await worker.row("Body font", "Instrument Serif")
        menu_bounds = await worker.menu().bounding_box()
        last_bounds = await last.bounding_box()
        assert menu_bounds["y"] <= last_bounds["y"] <= menu_bounds["y"] + menu_bounds["height"]
        await font.press("i")
        await font.press("i")
        await font.press("Enter")
        await expect(worker.menu()).not_to_be_visible()
        assert await worker.selected("Body font", font) == "IBM Plex Sans"
        await font.press("ArrowDown")
        await expect(worker.menu()).to_be_visible()
        await font.press("Shift+J")
        await font.press("e")
        await font.press("Enter")
        await expect(worker.menu()).not_to_be_visible()
        assert await worker.selected("Body font", font) == "JetBrains Mono"
        await font.press("Space")
        await expect(worker.menu()).to_be_visible()
        await font.press("Tab")
        await expect(worker.menu()).not_to_be_visible()
        assert await worker.selected("Body font", font) == "JetBrains Mono"
    finally:
        if worker.capture.cdp:
            await worker.capture.end()
        await context.close()


async def verify(browser, origin, profile, width, height, out):
    mobile = profile == "mobile"
    context = await browser.new_context(
        viewport={"width": width, "height": height}, has_touch=mobile, is_mobile=mobile,
        device_scale_factor=1,
    )
    await context.grant_permissions(["clipboard-read", "clipboard-write"], origin=origin)
    worker = PageAudit(await context.new_page(), "nsh", profile, out / profile, origin)
    page = worker.page
    card = page.get_by_test_id("create-preview-card")
    settings = page.get_by_test_id("create-preview-settings-icon")
    surface = page.get_by_test_id("create-preview-save-surface")
    target = page.get_by_role("button", name="Save changes", exact=True)
    result = {"styles": {}, "icons": {}}

    async def select(field, option, index):
        picker = worker.picker(field)
        await worker.opened(picker)
        if index == 0:
            count = len(STYLES) if field == "Style" else len(ICONS)
            await expect(worker.choices(worker.menu())).to_have_count(count)
        menu = await worker.capture.photo(f"{slug(field)}/{slug(option)}/menu.webp")
        row = await worker.row(field, option)

        async def check_selection():
            for _ in range(15):
                if await worker.selected(field, picker) == option:
                    return
                await asyncio.sleep(0.08)
            raise AssertionError(f"{field} did not select {option}")

        frames = await worker.capture.action(
            f"{slug(field)}/{slug(option)}", lambda: worker.press(row), check_selection,
        )
        await worker.close_menu()
        code = await clipboard(worker, "Copy preset")
        assert decode(code)[field] == index, (field, option, code)
        frames.update(menu=menu, preset=code)
        return frames

    try:
        await worker.enter()
        await verify_picker_placement(worker)
        result["picker_placement"] = "above_dock" if mobile else "right_of_trigger"
        if not mobile:
            await verify_picker_hover(worker)
            result["hover_preview"] = True
        await verify_contribution_report(worker)
        result["default_preview_icons"] = await verify_default_preview_icons(worker, out / profile)
        result["card_icons"] = await verify_card_icons(worker)
        await choose(worker, "Preview", "Workspace")
        images = {}
        for index, (name, height) in enumerate(STYLES.items()):
            data = await select("Style", name, index)
            filename = f"style/{slug(name)}/card.webp"
            image, box = await specimen(worker, card, out / profile / filename, padding=10)
            button_box = await surface.bounding_box()
            hit_box = await target.bounding_box()
            assert round(button_box["height"]) == height, (name, button_box)
            assert hit_box["height"] >= 44, (name, hit_box)
            data.update(card=filename, size=[round(box["width"]), round(box["height"])],
                        button_height=height, hit_height=hit_box["height"])
            result["styles"][name] = data
            images[name] = image.resize((160, 140), Image.Resampling.LANCZOS)
            print(profile, "Style", name, data["size"], data["preset"], flush=True)

        differences = {}
        for a, b in combinations(images, 2):
            diff = ImageChops.difference(images[a], images[b])
            summary = ImageStat.Stat(diff)
            mean = round(sum(summary.mean) / 3, 3)
            peak = max(high for _, high in summary.extrema)
            differences[f"{a}/{b}"] = {"mean_rgb": mean, "peak_rgb": peak}
            assert mean >= 0.05 and peak >= 12, (a, b, differences[f"{a}/{b}"])
        result["style_pixel_differences"] = differences
        await choose(worker, "Style", "Nova")

        for index, name in enumerate(ICONS):
            data = await select("Icon library", name, index)
            filename = f"icon-library/{slug(name)}/glyph.webp"
            image, _ = await specimen(worker, settings, out / profile / filename)
            digest, ink = icon_mask(image)
            data.update(glyph=filename, mask_sha256=digest, dark_pixels=ink)
            result["icons"][name] = data
            print(profile, "Icon library", name, ink, data["preset"], flush=True)

        assert len({entry["mask_sha256"] for entry in result["icons"].values()}) == len(ICONS)
        await choose(worker, "Appearance", "Dark")
        dark, _ = await specimen(worker, settings, out / profile / "dark-glyph.webp")
        result["dark_glyph_pixels"] = icon_mask(dark, dark=True)[1]
        await choose(worker, "Appearance", "Light")

        for style, radius, square in [("Maia", "None", True), ("Lyra", "Large", False)]:
            await choose(worker, "Style", style)
            await choose(worker, "Radius", radius)
            filename = f"{slug(style)}-radius-{slug(radius)}.webp"
            image, _ = await specimen(worker, surface, out / profile / filename)
            inset = surface_inset(image)
            assert (inset <= 1 if square else inset >= 5), (style, radius, inset)
            result.setdefault("radius_overrides", {})[style] = {"value": radius, "inset_px": inset, "surface": filename}

        await worker.press(target)
        await expect(card.get_by_text("Settings saved.")).to_be_attached()
        result["save_click"] = True
        if not mobile:
            for label, expected in [("Default", "auto"), ("Pointer", "pointer")]:
                await choose(worker, "Button cursor", label)
                box = await surface.bounding_box()
                point = (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
                await page.mouse.move(2, 2)
                await page.mouse.move(*point)
                await page.wait_for_function(
                    "([x,y,expected]) => getComputedStyle(document.elementFromPoint(x,y)).cursor === expected",
                    arg=[*point, expected], timeout=2500,
                )
                result.setdefault("cursor", {})[label] = expected
    except Exception as error:
        result["error"] = str(error) or repr(error)
        print(profile, "FAIL", result["error"], flush=True)
        if worker.capture.cdp:
            await worker.capture.photo("failure.webp")
    finally:
        if worker.capture.cdp:
            await worker.capture.end()
        await context.close()
    return result


def contact_sheet(out, reference, report):
    for profile, state in report.items():
        sheet = Image.new("RGB", (980, 558), "#edf0f3")
        draw = ImageDraw.Draw(sheet)
        for row, (name, case) in enumerate(state["styles"].items()):
            x, y = row % 4 * 245 + 8, row // 4 * 222 + 9
            draw.text((x, y), name, fill="#151515")
            draw.text((x, y + 17), "NSH", fill="#414141")
            draw.text((x + 119, y + 17), "shadcn", fill="#414141")
            new = Image.open(out / profile / case["card"])
            new.thumbnail((116, 175))
            sheet.paste(new, (x, y + 34))
            ref = reference / profile / "shadcn" / "style" / slug(name) / "settled.webp" if reference else None
            if ref and ref.is_file():
                with Image.open(ref) as screenshot:
                    w, h = screenshot.size
                    bounds = (0.54, 0.09, 0.83, 0.78) if profile == "desktop" else (0.08, 0.08, 0.92, 0.78)
                    old = screenshot.crop(tuple(round(ratio * span) for ratio, span in zip(bounds, (w, h, w, h))))
                old.thumbnail((111, 175))
                sheet.paste(old, (x + 119, y + 34))
        for index, (name, case) in enumerate(state["icons"].items()):
            x = index * 188 + 12
            glyph = Image.open(out / profile / case["glyph"]).resize((64, 64), Image.Resampling.NEAREST)
            sheet.paste(glyph, (x, 456))
            draw.text((x, 528), name, fill="#151515")
        sheet.save(out / f"{profile}-comparison.webp", quality=81)

        # Keep component crops lossless, and make the full-page timeline small
        # enough to share with both viewports in the same archive.
        for frame in (out / profile).rglob("*.webp"):
            if frame.name in {"card.webp", "glyph.webp"} or frame.parent == out / profile:
                continue
            with Image.open(frame) as image:
                thumbnail = image.convert("RGB")
            thumbnail.thumbnail((350, 460))
            thumbnail.save(frame, quality=49, method=2)


async def run(args, origin):
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(executable_path=args.chromium, args=["--no-sandbox"])
        try:
            report = {}
            await verify_compact_keyboard(browser, origin, args.out / "compact-keyboard")
            for profile, width, height in PROFILES:
                await verify_payment_calendar(browser, origin, profile, width, height)
                report[profile] = await verify(browser, origin, profile, width, height, args.out)
        finally:
            await browser.close()
    (args.out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    contact_sheet(args.out, args.reference, report)
    if any("error" in line for line in report.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--site", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--reference", type=Path)
    cli.add_argument("--chromium", default="/usr/bin/chromium")
    args = cli.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with serve(args.site) as origin:
        asyncio.run(run(args, origin))
