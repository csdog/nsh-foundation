"""Compare translucent menu accent transitions and the copied preset."""

import argparse
import asyncio
import json
from pathlib import Path
import re

from playwright.async_api import async_playwright, expect

from create_exports import choose, clipboard, decode, open_export
from create_options import PROFILES, PageAudit, serve, slug



async def check_native_preview(worker):
    page = worker.page
    preview = page.get_by_test_id("create-theme-preview")
    title = preview.get_by_text("Workspace settings", exact=True)
    button = preview.get_by_role("button", name="Save changes", exact=True)
    gallery = {}
    for name in ["Charts", "Components", "Examples"]:
        await choose(worker, "Preview", name)
        if name == "Charts":
            await expect(button).to_have_count(0)
        else:
            await expect(button).to_be_attached()
        if name == "Components":
            await expect(preview.get_by_text("Components", exact=True)).to_be_attached()
            await expect(preview.get_by_text("Activity", exact=True)).to_have_count(0)
        else:
            await expect(preview.get_by_text("Activity", exact=True)).to_be_attached()
        gallery[name] = await worker.capture.photo(f"preview/{slug(name)}.webp")

    scales = {}
    for name in ["75%", "100%", "125%"]:
        await choose(worker, "Zoom", name)
        await title.scroll_into_view_if_needed()
        scales[name] = await title.bounding_box()
    assert scales["75%"]["height"] < scales["100%"]["height"] < scales["125%"]["height"], scales
    await choose(worker, "Zoom", "100%")
    direction = {}
    for name in ["Left to right", "Right to left"]:
        await choose(worker, "Direction", name)
        direction[name] = await title.bounding_box()
    assert direction["Left to right"]["x"] < direction["Right to left"]["x"], direction
    await choose(worker, "Direction", "Left to right")

    await open_export(worker)
    await choose(worker, "Package manager", "Bun")
    command = await clipboard(worker, "Copy create command")
    assert command.startswith("bunx --bun shadcn@latest init "), command
    return {"preview": gallery, "zoom": scales, "direction": direction, "bun": command}


async def verify(browser, origin, name, width, height, source, out):
    mobile = name == "mobile"
    ctx = await browser.new_context(
        viewport={"width": width, "height": height},
        has_touch=mobile, is_mobile=mobile, device_scale_factor=1,
        permissions=["clipboard-read", "clipboard-write"],
    )
    page = await ctx.new_page()
    worker = PageAudit(page, source, name, out / name / source, origin)
    result = {}
    try:
        await worker.enter()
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
                    _, _, result = await verify(browser, origin, name, width, height, source, args.out)
                    report[name][source] = result
        finally:
            await browser.close()
    (args.out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({profile: {source: list(result) for source, result in sources.items()}
                      for profile, sources in report.items()}, indent=2))
    failures = {f"{profile}/{source}": result["error"] for profile, sources in report.items()
                for source, result in sources.items() if "error" in result}
    if failures:
        print(json.dumps(failures, indent=2))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--site", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--source", action="append", choices=["nsh", "shadcn"])
    cli.add_argument("--chromium", default="/usr/bin/chromium")
    args = cli.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with serve(args.site) as origin:
        asyncio.run(run(args, origin))
