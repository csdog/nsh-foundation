"""Record shadcn Create controls outside the main design picker matrix."""

import argparse
import asyncio
import json
from pathlib import Path
import re

from playwright.async_api import async_playwright, expect

from create_exports import BASES, FRAMEWORKS, MANAGERS
from create_options import BASE_FAMILIES, PROFILES, PageAudit, slug


async def reference(browser, profile, width, height, destination, project_only):
    mobile = profile == "mobile"
    context = await browser.new_context(
        viewport={"width": width, "height": height}, has_touch=mobile, is_mobile=mobile,
        service_workers="block",
    )
    page = await context.new_page()
    page.set_default_timeout(6500)
    worker = PageAudit(page, "shadcn", profile, destination / profile / "shadcn", "")
    results = {}

    async def record(field, name, action, settle=None):
        try:
            result = await worker.capture.action(
                f"{slug(field)}/{slug(name)}", action, settle or (lambda: asyncio.sleep(0.18)),
            )
        except Exception as error:
            result = {"error": str(error).splitlines()[0]}
        results.setdefault(field, {})[name] = result
        print(profile, field, name, result.get("error", "ok"), flush=True)

    async def select_design(title, name):
        picker = worker.picker(title)
        await worker.opened(picker)
        await worker.press(await worker.row(title, name))
        await worker.close_menu()

    try:
        await worker.enter()
        if not project_only:
            for base in sorted(BASE_FAMILIES):
                name = base.title()
                await select_design("Base Color", name)
                for field in ("Theme", "Chart Color"):
                    await select_design(field, "Blue")
                    await record(field + " / " + name, name, lambda: select_design(field, name))
            await select_design("Base Color", "Neutral")

            heading = worker.picker("Heading font", "Heading")
            await worker.opened(heading)
            inherit = worker.menu().get_by_role("menuitemradio").first
            await record("Heading font", "Inherit", lambda: worker.press(inherit))
            await worker.close_menu()
            for name, button_label in (("Examples 01", "01"), ("Examples 02", "02")):
                button = page.get_by_role("button", name=button_label, exact=True)
                await record("Preview", name, lambda: worker.press(button),
                             lambda: expect(button).to_have_attribute("data-active", "true"))
            theme = page.get_by_role("button", name="Toggle theme", exact=True)
            for label in ["Dark", "Light"]:
                await record("Appearance", label, lambda: worker.press(theme),
                             lambda: expect(page.locator("html")).to_have_class(re.compile(r"\b" + label.lower() + r"\b")))
        if mobile:
            picker = worker.picker("Component library", "Base")
            for name in BASES:
                await worker.opened(picker)
                items = worker.menu().get_by_role("menuitemradio")
                item = items.filter(has_text=re.compile(re.escape(name), re.I)).first
                if not await item.count() and name == "UI SDK":
                    item = items.last
                await record("Component library", name, lambda: worker.press(item))
                await worker.close_menu()
        else:
            get_code = page.get_by_role("button", name="Get Code", exact=True).last
            await worker.press(get_code)
            dialog = page.get_by_role("dialog").last
            await expect(dialog).to_be_visible()

            async def labeled_radio(id):
                radio = dialog.locator(f"#{id}")
                await worker.press(dialog.locator(f'label[for="{id}"]'))
                await expect(radio).to_be_checked()

            for name, key in BASES.items():
                await record("Component library", name, lambda: labeled_radio(f"base-{key}"))
            for name, key in FRAMEWORKS.items():
                await record("Framework", name, lambda: labeled_radio(f"template-{key}"))
            await labeled_radio("template-next")
            for field, id, names in [
                ("Project layout", "monorepo", ["Monorepo", "Single project"]),
                ("Direction", "rtl", ["Right to left", "Left to right"]),
                ("Button cursor", "pointer", ["Pointer", "Default"]),
            ]:
                label = dialog.locator(f'label[for="{id}"]')
                switch = dialog.get_by_role("switch").filter(visible=True)
                switch = switch.nth({"pointer": 0, "monorepo": 1, "rtl": 2}[id])
                for count, name in enumerate(names):
                    await record(
                        field, name, lambda: worker.press(label),
                        lambda: expect(switch).to_have_attribute("aria-checked", "true" if count == 0 else "false"),
                    )

            await worker.press(dialog.get_by_text("Command", exact=True).first)
            for name in MANAGERS:
                tab = dialog.get_by_role("tab", name=re.compile(r"^" + name + r"$", re.I)).first
                await record("Package manager", name, lambda: worker.press(tab),
                             lambda: expect(tab).to_have_attribute("aria-selected", "true"))
    except Exception as error:
        results["error"] = str(error)
        print(profile, "ERROR", str(error), flush=True)
    finally:
        if worker.capture.cdp:
            await worker.capture.end()
        await context.close()
    return profile, results


async def run(out, chromium, project_only):
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(executable_path=chromium, args=["--no-sandbox"])
        try:
            result = dict(await asyncio.gather(*(reference(browser, *profile, out, project_only) for profile in PROFILES if not project_only or profile[0] == "desktop")))
            (out / "reference.json").write_text(json.dumps(result, indent=2) + "\n")
        finally:
            await browser.close()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--chromium", default="/usr/bin/chromium")
    cli.add_argument("--project-only", action="store_true")
    args = cli.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    asyncio.run(run(args.out, args.chromium, args.project_only))
