"""Verify Create choices against the real clipboard and packaged registry."""

import argparse
import asyncio
from io import BytesIO
import json
from pathlib import Path
import re
import tomllib
from urllib.parse import parse_qs, urlsplit
from zipfile import ZipFile

from playwright.async_api import async_playwright, expect

from create_options import BASE_FAMILIES, DESIGN, PROJECT, PageAudit, PROFILES, check_report, choose, serve, slug
from create_comparison import allowed_reference_url, fetch_public, expect_picker_value


PACKED = [
    ("Menu color", 3), ("Menu accent", 3), ("Radius", 4), ("Body font", 6),
    ("Icon library", 6), ("Theme", 6), ("Base color", 6), ("Style", 6),
    ("Chart color", 6), ("Heading font", 5),
]
COLORS = "Neutral Stone Zinc Gray Amber Blue Cyan Emerald Fuchsia Green Indigo Lime Orange Pink Purple Red Rose Sky Teal Violet Yellow Mauve Olive Mist Taupe".split()
BASES = dict(zip(["Base UI", "Radix UI", "React Aria", "UI SDK"], ["base", "radix", "aria", "ui-sdk"]))
FRAMEWORKS = dict(zip(["Next.js", "Vite", "TanStack Start", "React Router", "Astro", "Laravel"],
                      ["next", "vite", "start", "react-router", "astro", "laravel"]))
MANAGERS = {"pnpm": "pnpm dlx", "npm": "npx", "Yarn": "yarn dlx", "Bun": "bunx --bun"}
ICON_LIBRARIES = {
    "Lucide": ("lucide", "nsh-icon-lucide"),
    "Hugeicons": ("hugeicons", "nsh-icon-hugeicons"),
    "Tabler": ("tabler", "nsh-icon-tabler"),
    "Phosphor": ("phosphor", "nsh-icon-phosphor"),
    "Remix Icon": ("remixicon", "nsh-icon-remix"),
}
BASE62 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
FONT_ORDER = ["Inter", "Noto Sans", "Nunito Sans", "Figtree", "Roboto", "Raleway", "DM Sans",
              "Public Sans", "Outfit", "JetBrains Mono", "Geist", "Geist Mono", "Lora",
              "Merriweather", "Playfair Display", "Noto Serif", "Roboto Slab", "Oxanium",
              "Manrope", "Space Grotesk", "Montserrat", "IBM Plex Sans", "Source Sans 3",
              "Instrument Sans", "EB Garamond", "Instrument Serif"]
EXACT_ORDERS = {
    "Icon library": list(ICON_LIBRARIES),
    "Body font": FONT_ORDER,
    "Heading font": ["Inherit", *FONT_ORDER],
    "Menu color": ["Default", "Inverted", "Default translucent", "Inverted translucent"],
    "Base color": "Neutral Stone Zinc Gray Mauve Olive Mist Taupe".split(),
    "Theme": COLORS,
    "Chart color": COLORS,
}


def decode(code):
    assert re.fullmatch(r"b[0-9A-Za-z]+", code), code
    number = 0
    for character in code[1:]:
        number = 62 * number + BASE62.index(character)
    result = {}
    for field, bits in PACKED:
        result[field] = number & ((1 << bits) - 1)
        number >>= bits
    assert number == 0, code
    return result


async def clipboard(worker, label):
    await worker.page.evaluate("navigator.clipboard.writeText('create-audit-sentinel')")
    await worker.press(worker.page.get_by_role("button", name=label, exact=True))
    for _ in range(30):
        value = await worker.page.evaluate("navigator.clipboard.readText()")
        if value != "create-audit-sentinel":
            assert value, f"{label} copied an empty clipboard value"
            return value
        await asyncio.sleep(0.05)
    raise AssertionError(f"{label} did not update clipboard")


async def field_options(worker, field):
    async with worker.settings(field):
        options = await worker.options(worker.picker(field), field)
        await worker.close_menu()
    assert options, field
    return [key for _, key in options]


async def open_export(worker):
    button = worker.page.get_by_role("button", name="Get code", exact=True)
    await worker.press(button)
    await expect(worker.page.get_by_role("dialog", name="Get code")).to_be_visible()


async def close_export(worker):
    dialog = worker.page.get_by_role("dialog", name="Get code")
    button = dialog.get_by_role("button", name="Close", exact=True)
    if await button.is_visible():
        await worker.press(button)
    else:
        await worker.page.keyboard.press("Escape")
    await expect(dialog).not_to_be_visible()


async def verify_route(context, origin, path):
    if not re.fullmatch(r"/(?:r/[a-z0-9-]+[.]json|starters/[a-z0-9-]+[.]zip)", path):
        raise AssertionError(f"Unexpected local export route: {path!r}")
    url = origin + path
    response = await context.request.get(url, max_redirects=0)
    assert response.ok, (url, response.status)
    return response


async def native_starter(worker, context, origin, icon_library):
    config = json.loads(await clipboard(worker, "Copy nsh.json"))
    preset = json.loads(await clipboard(worker, "Copy Native Shell registry preset"))
    command = await clipboard(worker, "Copy Native Shell install command")
    starter = config["name"].removeprefix("nsh-foundation-")
    key, icon_crate = ICON_LIBRARIES[icon_library]
    item_name = starter if key == "lucide" else f"{starter}-{key}"
    path = f"/r/{item_name}.json"
    link = worker.page.get_by_role("link", name="Open Native Shell registry item", exact=True)
    await expect(link).to_be_visible()
    href = await link.get_attribute("href")
    if href:
        parts = urlsplit(href)
        local = urlsplit(origin)
        assert not (parts.scheme or parts.netloc) or (parts.scheme, parts.netloc) == (local.scheme, local.netloc)
        assert parts.path == path, href
    assert f"add ./{item_name}.json" in command, command
    assert json.loads(preset["files"][0]["content"]) == config
    assert preset["files"][0]["target"] == f"~/{config['name']}/nsh.json"
    registry = await (await verify_route(context, origin, path)).json()
    assert registry["name"] == item_name
    files = {entry["path"]: entry["content"] for entry in registry["files"]}
    deps = tomllib.loads(files["app/Cargo.toml"])["dependencies"]
    assert {name for name in deps if name.startswith("nsh-icon")} == {"nsh-icon", icon_crate}, deps
    assert "<StarterIcon />" in files["App.tsx"]
    assert f'nsh_icon::icon({icon_crate.replace("-", "_")}::' in files["app/src/lib.rs"]
    zip_path = f"/starters/{item_name}.zip"
    response = await verify_route(context, origin, zip_path)
    with ZipFile(BytesIO(await response.body())) as archive:
        for filename in ("app/Cargo.toml", "app/src/lib.rs", "App.tsx"):
            assert archive.read(f"{config['name']}/{filename}").decode() == files[filename]
    return {"starter": starter, "command": command, "registry": path, "zip": zip_path, "icon_crate": icon_crate}

def registry_parameters(url):
    if not allowed_reference_url(url):
        raise AssertionError("Copied registry URL must use approved HTTPS without credentials or a port")
    parts = urlsplit(url)
    if parts.netloc != "ui.shadcn.com" or parts.path != "/init":
        raise AssertionError("Copied registry URL must point to https://ui.shadcn.com/init")
    return parse_qs(parts.query)


async def check_initial_create_url(worker):
    query = "preset=b0&base=radix&rtl=true&pointer=true&template=vite-monorepo"
    page = worker.page
    await page.goto(f"{worker.origin}/create?{query}", wait_until="domcontentloaded")
    await expect(page.get_by_test_id("create-theme-preview")).to_be_visible(timeout=45000)
    async with worker.settings("Component library"):
        for field, value in {"Component library": "Radix UI", "Direction": "Right to left",
                             "Button cursor": "Pointer"}.items():
            await expect_picker_value(worker.picker(field), value)
    await open_export(worker)
    try:
        await expect_picker_value(worker.picker("Framework"), "Vite")
        await expect_picker_value(worker.picker("Project layout"), "Monorepo")
        command = await clipboard(worker, "Copy create command")
        assert command == "pnpm dlx shadcn@latest init --preset b0 --base radix --rtl --pointer --template vite --monorepo"
    finally:
        await close_export(worker)
    return {"command": command}


async def run_profile(browser, origin, profile, width, height, out, capture_previews, scope):
    mobile = profile == "mobile"
    context = await browser.new_context(
        viewport={"width": width, "height": height}, device_scale_factor=1,
        has_touch=mobile, is_mobile=mobile,
    )
    await context.grant_permissions(["clipboard-read", "clipboard-write"], origin=origin)
    page = await context.new_page()
    page.set_default_timeout(8500)
    result = {}
    worker = PageAudit(page, "nsh", profile, out / profile / "nsh", origin)
    await page.goto(origin + "/create", wait_until="domcontentloaded")
    preview = page.get_by_test_id("create-theme-preview")
    await expect(preview).to_be_visible(timeout=45000)

    async def check(field, name, task):
        try:
            await choose(worker, field, name)
            result.setdefault(field, {})[name] = await task()
        except Exception as error:
            result.setdefault(field, {})[name] = {"error": str(error).splitlines()[0]}
            try:
                await worker.close_menu()
            except Exception:
                pass
        print(profile, field, name, result[field][name], flush=True)

    async def preset(field, name, order, prefix=None):
        code = await clipboard(worker, "Copy preset")
        index = decode(code)[field]
        assert index == order.index(name), (field, name, code, index)
        data = {"preset": code, "packed_index": index}
        if field == "Icon library":
            await open_export(worker)
            try:
                await worker.scroll_export()
                data.update(await native_starter(worker, context, origin, name))
            finally:
                await close_export(worker)
        if capture_previews:
            await choose(worker, "Preview", "Charts" if field == "Chart color" else "Workspace")
            specimen = preview.get_by_test_id(
                {"Chart color": "create-contribution-card", "Icon library": "create-preview-settings-icon"}
                .get(field, "create-preview-card")
            )
            await specimen.scroll_into_view_if_needed()
            data["preview"] = await worker.capture.photo(f"visual/{prefix or slug(field)}/{slug(name)}.webp")
        return data

    try:
        for field, _ in DESIGN if scope != "project" else []:
            options = await field_options(worker, field)
            initial = await worker.selected(field, worker.picker(field))
            for name in options:
                await check(field, name, lambda: preset(field, name, EXACT_ORDERS.get(field, options)))
            await choose(worker, field, initial)

        for base in sorted(BASE_FAMILIES) if scope != "project" else []:
            await choose(worker, "Base color", base.title())
            for field in ("Theme", "Chart color"):
                options = await field_options(worker, field)
                assert base.title() in options and "Neutral" not in options, (base, field, options)
                await choose(worker, field, "Blue")
                await choose(worker, field, base.title())
                variant = f"{field} / {base.title()}"
                result[variant] = {base.title(): await preset(field, base.title(), COLORS, slug(variant))}
                print(profile, variant, result[variant], flush=True)
        await choose(worker, "Base color", "Neutral")
        if scope == "design":
            return

        async def url_check(parameter, expected):
            await open_export(worker)
            try:
                url = await clipboard(worker, "Copy registry URL")
                query = registry_parameters(url)
                assert query[parameter] == [expected], (parameter, expected, url)
                return {"url": url}
            finally:
                await close_export(worker)

        for field, parameter, choices in [
            ("Component library", "base", BASES),
            ("Direction", "rtl", {"Left to right": "false", "Right to left": "true"}),
            ("Button cursor", "pointer", {"Default": "false", "Pointer": "true"}),
        ]:
            for name, expected in choices.items():
                await check(field, name, lambda: url_check(parameter, expected))
            await choose(worker, field, next(iter(choices)))

        async def appearance_check(name):
            await open_export(worker)
            try:
                await worker.scroll_export()
                config = json.loads(await clipboard(worker, "Copy nsh.json"))
                assert config["appearance"] == name.lower(), config["appearance"]
                return {"appearance": config["appearance"]}
            finally:
                await close_export(worker)

        for name in await field_options(worker, "Appearance"):
            await check("Appearance", name, lambda: appearance_check(name))
        await choose(worker, "Appearance", "Light")
        await open_export(worker)

        async def project_check(field, name):
            if field == "Starter":
                picker = worker.picker("Icon library")
                icon_library = await worker.selected("Icon library", picker)
                return await native_starter(worker, context, origin, icon_library)
            command = await clipboard(worker, "Copy create command")
            if field == "Framework":
                assert command.split("--template ")[1].split()[0] == FRAMEWORKS[name], command
                if name == "Laravel":
                    assert "--monorepo" not in command and not await worker.picker("Project layout").count()
            elif field == "Project layout":
                assert (" --monorepo" in command) == (name == "Monorepo"), command
            elif field == "Package manager":
                assert command.startswith(MANAGERS[name] + " shadcn@latest "), command
            return {"command": command}

        for field in PROJECT:
            if field == "Starter":
                await worker.scroll_export()
            options = await field_options(worker, field)
            initial = await worker.selected(field, worker.picker(field))
            for name in options:
                await check(field, name, lambda: project_check(field, name))
            await choose(worker, field, initial)

        await close_export(worker)
        await open_export(worker)
        url = await clipboard(worker, "Copy registry URL")
        registry_parameters(url)
        for label, flag in [("Copy apply command", ""), ("Copy theme command", " --only theme"),
                            ("Copy font command", " --only font")]:
            command = await clipboard(worker, label)
            assert command == f"pnpm dlx shadcn@latest apply --preset '{url}'{flag}", (label, command)
            result[label] = command
        if not mobile:
            status, media, payload = await asyncio.to_thread(fetch_public, url)
            assert status == 200 and "json" in media, (url, status, media)
            result["Public registry"] = {"status": status, "name": json.loads(payload).get("name")}
        result["Initial Create URL"] = await check_initial_create_url(worker)
    except Exception as error:
        result["error"] = str(error).splitlines()[0]
        print(profile, "ERROR", str(error), flush=True)
    finally:
        (out / f"exports-{profile}.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
        await context.close()
    return result


async def run(args, origin):
    report = {}
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(executable_path=args.chromium, args=["--no-sandbox"])
        try:
            # Chromium clipboard is shared across BrowserContexts.
            for profile, width, height in PROFILES:
                if not args.profile or profile in args.profile:
                    report[profile] = await run_profile(browser, origin, profile, width, height, args.out, args.capture_previews, args.scope)
        finally:
            await browser.close()
    check_report(report)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--site", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--chromium", default="/usr/bin/chromium")
    cli.add_argument("--profile", action="append", choices=["desktop", "mobile"])
    cli.add_argument("--capture-previews", action="store_true")
    cli.add_argument("--scope", choices=["all", "design", "project"], default="all")
    args = cli.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with serve(args.site) as origin:
        asyncio.run(run(args, origin))
