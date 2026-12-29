"""Compare translucent menu accent transitions and the copied preset."""

import argparse
import asyncio
from io import BytesIO
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, urlsplit

from PIL import Image
from playwright.async_api import async_playwright, expect

from create_comparison import drag, expect_picker_value
from create_exports import clipboard, decode, open_export
from create_options import PROFILES, PageAudit, check_report, choose, serve, slug


async def check_touch_sheet(context, origin, out):
    # A wide touch screen opens Select's animated sheet. The phone dock
    # opens a popover instead and cannot exercise the sheet's exit.
    page = await context.new_page()
    try:
        await page.set_viewport_size({"width": 1024, "height": 768})
        worker = PageAudit(page, "nsh", "mobile", out, origin)
        await page.goto(origin + "/create?source=docs#settings", wait_until="domcontentloaded")
        await expect(page.get_by_test_id("create-theme-preview")).to_be_visible(timeout=45000)
        entry = await page.evaluate("navigation.currentEntry.key")
        await choose(worker, "Theme", "Blue")
        # The preset can briefly appear on the sheet's own history entry
        # and vanish on popstate. Wait for the original page entry.
        await page.wait_for_function("key => navigation.currentEntry.key === key", arg=entry, timeout=5000)
        await expect(page).to_have_url(re.compile(r"/create\?source=docs&preset=[^&#]+#settings$"))
        await page.reload(wait_until="domcontentloaded")
        await expect_picker_value(worker.picker("Theme"), "Blue")
        return {"theme_after_reload": "Blue"}
    finally:
        await page.close()


async def check_presets(worker):
    await choose(worker, "Theme", "Blue")
    await expect(worker.page).to_have_url(re.compile(r"[?&]preset="))
    launcher = worker.page.get_by_role("button", name="Open preset", exact=True)
    await worker.press(launcher)
    dialog = worker.page.get_by_role("dialog", name="Open preset", exact=True)
    await expect(dialog).to_be_visible()
    field = dialog.get_by_role("textbox", name="Preset code")
    apply = dialog.get_by_role("button", name="Apply preset", exact=True)

    async def submit(value):
        await worker.press(field)
        await field.press("ControlOrMeta+a")
        await worker.page.keyboard.insert_text(value)
        await worker.press(apply)

    await submit("https://example.com/create?preset=b0")
    await expect(dialog.get_by_text("Enter a supported shadcn preset code.", exact=True)).to_be_visible()
    await submit("--preset b0")
    await expect(dialog).not_to_be_visible()
    if not worker.mobile:
        await expect(launcher).to_be_focused()
    await expect_picker_value(worker.picker("Theme"), "Neutral")
    assert await clipboard(worker, "Copy preset") == "b0"
    await expect(worker.page).to_have_url(worker.origin + "/create")
    customized = worker.origin + "/create?base=radix&rtl=true&pointer=true&template=vite&item=preview"
    await worker.page.goto(customized + "&source=docs#settings", wait_until="domcontentloaded")
    async with worker.settings("Component library"):
        await expect_picker_value(worker.picker("Component library"), "Radix UI")
    await worker.press(launcher)
    await submit("https://ui.shadcn.com/create?preset=b0&base=base&rtl=false&pointer=false&template=next&item=preview-03")
    await expect(dialog).not_to_be_visible()
    preview = worker.page.get_by_test_id("create-theme-preview")
    await expect(preview.get_by_text("Preview 03", exact=True)).to_be_visible()
    await expect(worker.page).to_have_url(worker.origin + "/create?source=docs&item=preview-03#settings")
    await worker.page.reload(wait_until="domcontentloaded")
    await expect(preview.get_by_text("Preview 03", exact=True)).to_be_visible()
    async with worker.settings("Component library"):
        await expect_picker_value(worker.picker("Component library"), "Base UI")
        await expect_picker_value(worker.picker("Direction"), "Left to right")
    await choose(worker, "Preview", "Workspace")
    await expect(worker.page).to_have_url(worker.origin + "/create?source=docs&item=workspace#settings")
    await worker.press(worker.page.get_by_role("button", name="Preview 01", exact=True))
    await expect(preview.get_by_test_id("create-dashboard-preview")).to_be_attached()
    await expect(worker.page).to_have_url(worker.origin + "/create?source=docs#settings")
    # Changing a preset or preview must replace the page entry. Back should
    # skip both the transient dialog entries and every intermediate choice.
    await worker.page.go_back(wait_until="domcontentloaded")
    await expect(worker.page).to_have_url(worker.origin + "/create")
    await expect(preview.get_by_test_id("create-dashboard-preview")).to_be_attached()
    if not worker.mobile:
        await worker.page.goto(customized, wait_until="domcontentloaded")
        async with worker.settings("Component library"):
            await expect_picker_value(worker.picker("Component library"), "Radix UI")
        await worker.press(worker.page.get_by_role("button", name="Create menu", exact=True))
        menu = worker.page.get_by_role("dialog", name="Create menu", exact=True)
        await worker.press(menu.get_by_role("button", name="Reset", exact=True))
        await expect(worker.page).to_have_url(worker.origin + "/create")
        async with worker.settings("Component library"):
            await expect_picker_value(worker.picker("Component library"), "Base UI")
    return {"invalid_host": "rejected", "valid_preset": "b0", "preview_after_reload": "Preview 03",
            "query_and_fragment": "preserved", "back_to_previous_page": True}


async def check_dashboard(worker, preview):
    page = worker.page
    await worker.press(page.get_by_role("button", name="Preview 02", exact=True))
    await expect(preview.get_by_test_id("create-showcase-preview")).to_be_attached()
    await worker.press(page.get_by_role("button", name="Preview 01", exact=True))
    payout = preview.get_by_test_id("create-payout-card")
    heading = payout.get_by_text("Payout Threshold", exact=True)
    swipe_count = 0
    if worker.mobile:
        viewport = page.get_by_test_id("create-preview-viewport")
        box = await viewport.bounding_box()
        if box is None:
            raise AssertionError("Cannot find the touch preview viewport")
        left, right = box["x"] + 20, box["x"] + box["width"] - 20
        y = box["y"] + box["height"] * 0.30
        for _ in range(4):
            position = await heading.bounding_box()
            if position is None:
                raise AssertionError("Payout Threshold is missing from Preview 01")
            center = position["x"] + position["width"] / 2
            if left <= center <= right:
                break
            start, end = (right, left) if center > right else (left, right)
            await drag(page, (start, y), (end, y))
            await asyncio.sleep(0.3)
            swipe_count += 1
    await expect(heading).to_be_in_viewport()
    await choose(worker, "Preferred Currency", "EUR — Euro")
    amount = "2500.00"
    if not worker.mobile:
        slider = payout.get_by_role("slider", name="Minimum Payout Amount", exact=True)
        await slider.focus()
        await slider.press("ArrowRight")
        amount = "2550.00"
    await worker.press(payout.get_by_role("button", name="Save Threshold", exact=True))
    await expect(payout.get_by_test_id("create-payout-status")).to_have_text(f"Threshold saved: EUR {amount}")
    return {"currency": "EUR", "amount": amount, "touch_preview_swipes": swipe_count}


async def check_showcase_palette(worker, controls):
    page = worker.page
    theme = await worker.selected("Theme", worker.picker("Theme"))
    async with worker.settings("Appearance"):
        appearance = await worker.selected("Appearance", worker.picker("Appearance"))
    header = page.get_by_role("button", name="Theme", exact=True)
    if not worker.mobile:
        await header.hover()
    header_before = await header.screenshot(animations="disabled")
    await choose(worker, "Theme", "Blue")
    result = {}
    targets = {
        "slider": controls.get_by_test_id("slider-fill"),
        "switch": controls.get_by_test_id("switch-control"),
        "checkbox": controls.get_by_test_id("checkbox-mark").first,
    }
    field = controls.get_by_role("textbox", name="Name", exact=True)
    primary = controls.get_by_role("button", name="Button", exact=True)
    for mode in ("Light", "Dark"):
        await choose(worker, "Appearance", mode)
        await asyncio.sleep(0.25)
        surface = Image.open(BytesIO(await primary.screenshot(animations="disabled"))).convert("RGB")
        _, expected = max(surface.getcolors(surface.width * surface.height))
        assert expected[2] > expected[0] + 50, (mode, expected)
        matches = {}
        for name, locator in targets.items():
            image = Image.open(BytesIO(await locator.screenshot(animations="disabled"))).convert("RGB")
            matches[name] = sum(
                count for count, pixel in image.getcolors(image.width * image.height)
                if max(abs(actual - target) for actual, target in zip(pixel, expected)) <= 5
            )
            assert matches[name] >= 8, (mode, name, matches[name])
        image = Image.open(BytesIO(await field.screenshot(animations="disabled"))).convert("RGB")
        result[mode] = {
            "primary": expected,
            "primary_pixels": matches,
            "field_tone": sum(image.getpixel((image.width * 3 // 4, image.height // 2))),
        }
    assert result["Light"]["primary"] != result["Dark"]["primary"], result
    assert result["Light"]["field_tone"] > result["Dark"]["field_tone"] + 150, result
    if not worker.mobile:
        await header.hover()
    assert await header.screenshot(animations="disabled") == header_before, "Preview changed the global header"
    await choose(worker, "Appearance", appearance)
    await choose(worker, "Theme", theme)
    return result


async def check_showcase(worker, preview):
    page = worker.page
    switch = page.get_by_role("button", name="Preview 02", exact=True)
    await worker.press(switch)
    await expect(switch).to_have_attribute("aria-pressed", "true")
    overview = preview.get_by_test_id("create-showcase-preview")
    typography = overview.get_by_test_id("create-typography-specimen")
    await worker.press(typography.get_by_role("button", name="Share Feedback", exact=True))
    feedback = page.get_by_role("dialog", name="Share Feedback", exact=True)
    await expect(feedback).to_be_visible()
    submit = feedback.get_by_role("button", name="Submit", exact=True)
    await expect(submit).to_be_disabled()
    await choose(worker, "Category", "Bug Report")
    message = feedback.get_by_role("textbox", name="Message", exact=True)
    await worker.press(message)
    await page.keyboard.insert_text("Preview feedback")
    await worker.press(submit)
    await expect(feedback).not_to_be_visible()
    await expect(typography.get_by_text("Feedback preview saved.", exact=True)).to_be_visible()
    feedback_photo = await worker.capture.photo("showcase/feedback.webp")

    controls = overview.get_by_test_id("create-ui-elements")
    palette = await check_showcase_palette(worker, controls)
    enable = controls.get_by_role("button", name="Enable", exact=True)
    if worker.mobile:
        await expect(enable).to_have_count(0)
    else:
        await worker.press(enable)
        await expect(controls.get_by_role("button", name="Enabled", exact=True)).to_have_attribute("aria-pressed", "true")
    live = controls.get_by_role("switch", name="Live preview", exact=True)
    previous = await live.get_attribute("aria-checked")
    assert previous in {"true", "false"}, "Live preview has no checked state"
    await worker.press(live)
    await expect(live).to_have_attribute("aria-checked", "false" if previous == "true" else "true")
    await worker.press(controls.get_by_role("button", name="Alert Dialog", exact=True))
    alert = page.get_by_role("dialog", name="Allow accessory to connect?", exact=True)
    await expect(alert).to_be_visible()
    await worker.press(alert.get_by_role("button", name="Allow", exact=True))
    await expect(alert).not_to_be_visible()
    await expect(controls.get_by_text("Allow selected", exact=True)).to_be_visible()
    controls_photo = await worker.capture.photo("showcase/controls.webp")

    environment = overview.get_by_test_id("create-environment-variables")
    await worker.press(environment.get_by_role("button", name="Edit", exact=True))
    edit = page.get_by_role("dialog", name="Edit environment variables", exact=True)
    await expect(edit).to_be_visible()
    endpoint = edit.get_by_role("textbox", name="NEXT_PUBLIC_API", exact=True)
    await worker.press(endpoint)
    await endpoint.press("ControlOrMeta+a")
    await page.keyboard.insert_text("https://preview.example.com")
    await worker.press(edit.get_by_role("button", name="Done", exact=True))
    await expect(edit).not_to_be_visible()
    await expect(environment.get_by_text("https://preview.example.com", exact=True)).to_be_visible()
    await worker.press(environment.get_by_role("button", name="Deploy", exact=True))
    await expect(environment.get_by_text("Deployment preview ready.", exact=True)).to_be_visible()
    environment_photo = await worker.capture.photo("showcase/environment.webp")

    # The Native Shell web runtime positions accessibility nodes from engine
    # layout. Compare the order they render in, rather than inherited CSS.
    async def positions():
        first = await controls.get_by_role("button", name="Button", exact=True).bounding_box()
        second = await controls.get_by_role("button", name="Secondary", exact=True).bounding_box()
        header = await page.get_by_role("button", name="New", exact=True).bounding_box()
        return {"first": first["x"], "second": second["x"], "header": header["x"]}

    ltr = await positions()
    await choose(worker, "Direction", "Right to left")
    rtl = await positions()
    assert ltr["first"] < ltr["second"] and rtl["first"] > rtl["second"], (ltr, rtl)
    assert abs(ltr["header"] - rtl["header"]) < 1, (ltr, rtl)
    await choose(worker, "Direction", "Left to right")
    return {"feedback": feedback_photo, "controls": controls_photo, "environment": environment_photo,
            "palette": palette,
            "direction": {"ltr": ltr, "rtl": rtl}}


async def check_native_preview(worker):
    page = worker.page
    preview = page.get_by_test_id("create-theme-preview")
    title = preview.get_by_text("Workspace settings", exact=True)
    button = preview.get_by_role("button", name="Save changes", exact=True)
    gallery = {}
    preset = await clipboard(worker, "Copy preset")
    for name, item in [
        ("Charts", "charts"),
        ("Workspace", "workspace"),
        ("Components", "preview"),
        ("Examples", None),
    ]:
        await choose(worker, "Preview", name)
        if item:
            await expect(page).to_have_url(re.compile(rf"[?&]item={item}(?:&|$)"))
        else:
            await expect(page).not_to_have_url(re.compile(r"[?&]item="))
        query = parse_qs(urlsplit(page.url).query)
        assert query.get("preset", ["b0"]) == [preset], query
        if name == "Workspace":
            await expect(title).to_be_attached()
            await expect(button).to_be_attached()
        elif name == "Components":
            await expect(preview.get_by_test_id("create-showcase-preview")).to_be_attached()
        elif name == "Charts":
            await expect(preview.get_by_text("Contribution History", exact=True)).to_be_attached()
        else:
            await expect(preview.get_by_test_id("create-dashboard-preview")).to_be_attached()
            for card in ("contribution", "payout", "savings", "transactions", "distribute", "balance"):
                await expect(preview.get_by_test_id(f"create-{card}-card")).to_be_attached()
        gallery[name] = await worker.capture.photo(f"preview/{slug(name)}.webp")

    showcase = await check_showcase(worker, preview)
    dashboard = await check_dashboard(worker, preview)
    await choose(worker, "Preview", "Workspace")
    scales = {}
    for name in ["75%", "100%", "125%"]:
        await choose(worker, "Zoom", name)
        await title.scroll_into_view_if_needed()
        scales[name] = await title.bounding_box()
    assert scales["75%"]["height"] < scales["100%"]["height"] < scales["125%"]["height"], scales
    await choose(worker, "Zoom", "100%")

    await open_export(worker)
    await choose(worker, "Package manager", "Bun")
    command = await clipboard(worker, "Copy create command")
    assert command.startswith("bunx --bun shadcn@latest init "), command
    return {"preview": gallery, "dashboard": dashboard, "showcase": showcase, "zoom": scales, "bun": command}


async def verify(browser, origin, name, width, height, source, out, *, urls_only=False):
    mobile = name == "mobile"
    ctx = await browser.new_context(
        viewport={"width": width, "height": height},
        has_touch=mobile, is_mobile=mobile, device_scale_factor=1,
        service_workers="block" if source == "shadcn" else "allow",
    )
    if source == "nsh":
        await ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=origin)
    page = await ctx.new_page()
    worker = PageAudit(page, source, name, out / name / source, origin)
    result = {}
    try:
        if mobile and source == "nsh":
            result["tablet_sheet"] = await check_touch_sheet(ctx, origin, out / "tablet")
        await worker.enter()
        if source == "nsh":
            result["preset_import"] = await check_presets(worker)
            if urls_only:
                return name, source, result
        accent = worker.picker("Menu accent", "Menu Accent")
        menu = worker.picker("Menu color", "Menu")

        async def apply(picker, name, field):
            await worker.opened(picker)
            options = worker.choices(worker.menu())
            item = options.filter(has_text=re.compile(r"^\s*" + re.escape(name) + r"\s*$")).first
            await expect(item).to_be_enabled()
            async def selected():
                for _ in range(30):
                    actual = await worker.selected(field, picker)
                    if re.search(re.escape(name), actual, re.I):
                        return
                    await asyncio.sleep(0.10)
                raise AssertionError(f"{field} shows {actual!r}, expected {name!r}")
            frames = await worker.capture.action(slug(field) + "/" + slug(name), lambda: worker.press(item), selected)
            await worker.close_menu()
            return frames

        async def check_accent(value, disabled, key):
            for _ in range(30):
                actual = await worker.selected("Menu accent", accent)
                if value.lower() in actual.lower():
                    break
                await asyncio.sleep(0.10)
            else:
                raise AssertionError(f"Menu accent shows {actual!r}, expected {value!r}")
            await worker.opened(accent)
            if source == "nsh":
                bold = worker.menu().get_by_role("option", name="Bold", exact=True)
            else:
                bold = worker.menu().get_by_role("menuitemradio", name="Bold", exact=True)
            if disabled:
                await expect(bold).to_be_disabled()
            else:
                await expect(bold).to_be_enabled()
            evidence = {"menu": await worker.capture.photo(f"{key}-accent.webp"), "bold_disabled": disabled}
            await worker.close_menu()
            if source == "nsh":
                code = await clipboard(worker, "Copy preset")
                assert decode(code)["Menu accent"] == int(value == "Bold"), code
                evidence["preset"] = code
            return evidence

        result["initial_bold"] = await apply(accent, "Bold", "Menu accent")

        if source == "nsh":
            for key, label, value, disabled in [
                ("default-translucent", "Default translucent", "Subtle", True),
                ("inverted-translucent", "Inverted translucent", "Subtle", True),
                ("inverted-solid", "Inverted", "Bold", False),
                ("default-solid", "Default", "Bold", False),
            ]:
                result[key] = await apply(menu, label, "Menu color")
                result[key].update(await check_accent(value, disabled, key))
            try:
                result["preview_options"] = await check_native_preview(worker)
            except Exception as error:
                result["preview_options"] = {"error": str(error)}
        else:
            for key, label, combined, value, disabled in [
                ("default-translucent", "Translucent", "Default / Translucent", "Subtle", True),
                ("inverted-translucent", "Inverted", "Inverted / Translucent", "Subtle", True),
                ("inverted-solid", "Solid", "Inverted / Solid", "Bold", False),
                ("default-solid", "Default", "Default / Solid", "Bold", False),
            ]:
                await worker.opened(menu)
                options = worker.choices(worker.menu())
                item = options.filter(has_text=re.compile(r"^\s*" + label + r"\s*$")).first
                if not await item.count():
                    item = options.filter(has_text=re.compile(r"^\s*" + re.escape(combined) + r"\s*$")).first
                result[key] = await worker.capture.action(key, lambda: worker.press(item), lambda: asyncio.sleep(0.22))
                await worker.close_menu()
                result[key].update(await check_accent(value, disabled, key))
    except Exception as error:
        result["error"] = str(error) or repr(error)
    finally:
        if worker.capture.cdp:
            await worker.capture.end()
        await ctx.close()
    return name, source, result


async def run(args, origin):
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(executable_path=args.chromium, args=["--no-sandbox"])
        report = {}
        try:
            for name, width, height in PROFILES:
                report[name] = {}
                for source in args.source or ["nsh", "shadcn"]:
                    _, _, result = await verify(browser, origin, name, width, height, source, args.out,
                                                urls_only=args.urls_only)
                    report[name][source] = result
        finally:
            await browser.close()
    (args.out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({profile: {source: list(result) for source, result in sources.items()}
                      for profile, sources in report.items()}, indent=2))
    check_report(report)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--site", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--source", action="append", choices=["nsh", "shadcn"])
    mode.add_argument("--urls-only", action="store_true", help="Only check NSH presets and browser history")
    cli.add_argument("--chromium", default="/usr/bin/chromium")
    args = cli.parse_args()
    if args.urls_only:
        args.source = ["nsh"]
    args.out.mkdir(parents=True, exist_ok=True)
    with serve(args.site) as origin:
        asyncio.run(run(args, origin))
