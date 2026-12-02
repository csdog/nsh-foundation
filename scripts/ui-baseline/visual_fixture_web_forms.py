"""Review two captures of standalone Web Checkbox, Input, and Select states."""

import argparse
import asyncio
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

from PIL import Image, ImageChops
from playwright.async_api import async_playwright, expect

from run import FIXED_TIME, PHONE, ROOT, revision, serve
from visual_fixture_dropdown_motion import package_fingerprint

CANVAS = {"desktop": (384, 480), "phone": PHONE}
SCENARIOS = {
    "desktop": ("checkbox", "input-basic", "input-disabled", "input-error", "input-value", "select"),
    "phone": ("checkbox", "input-disabled", "input-error", "input-value", "select", "narrow-form"),
}
STATES = {
    "desktop": ("checkbox-focused", "checkbox-checked", "input-focused", "input-disabled",
                "input-error", "input-value", "select-focused", "select-open", "select-selected"),
    "phone": ("checkbox-checked", "input-disabled", "input-error", "input-value",
              "select-open", "select-selected", "narrow-form"),
}


async def use_fixture(context, origin, scenario, theme):
    async def document(route):
        response = await route.fetch()
        html = await response.text()
        if "</head>" not in html or 'id="nsh-params"' in html:
            raise ValueError("Expected a packaged NSH page without custom host parameters")
        params = json.dumps({"scenario": scenario, "theme": theme})
        html = html.replace("</head>", f'<script type="application/json" id="nsh-params">{params}</script></head>', 1)
        await route.fulfill(response=response, body=html)

    root = origin + "/"
    await context.route(root, document, times=1)
    page = await context.new_page()
    page.set_default_timeout(15000)
    await page.clock.set_fixed_time(FIXED_TIME)
    response = await page.goto(root, wait_until="load")
    if response is None or not response.ok:
        raise ValueError("Could not load the standalone Web form")
    surface = page.get_by_test_id(f"visual-form-{scenario}-{theme}")
    await expect(surface).to_be_visible(timeout=15000)
    return page, surface


async def operate(page, surface, scenario, profile, capture):
    touch = profile == "phone"

    async def press(control):
        if touch:
            await control.tap()
        else:
            await control.click()

    async def point_press(control):
        await expect(control).to_be_in_viewport(ratio=1)
        box = await control.bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        if touch:
            await page.touchscreen.tap(x, y)
        else:
            await page.mouse.click(x, y)

    if scenario == "checkbox":
        terms = surface.get_by_test_id("terms-checkbox")
        disabled = surface.get_by_role("checkbox", name="Enable notifications", exact=True).first
        await expect(terms).not_to_be_checked()
        await expect(disabled).to_be_disabled()
        await expect(disabled).not_to_be_checked()
        if touch:
            await press(terms)
        else:
            await page.keyboard.press("Tab")
            await expect(terms).to_be_focused()
            await capture("checkbox-focused", terms, disabled)
            await page.keyboard.press("Space")
        await expect(terms).to_be_checked()
        await point_press(disabled)
        await expect(disabled).not_to_be_checked()
        await expect(terms).to_be_checked()
        await capture("checkbox-checked", terms, disabled)
    elif scenario in ("input-basic", "narrow-form"):
        entry = surface.get_by_role("textbox", name="Text", exact=True)
        await expect(entry).to_have_value("")
        if scenario == "narrow-form":
            terms = surface.get_by_test_id("terms-checkbox")
            disabled = surface.get_by_role("checkbox", name="Enable notifications", exact=True).first
            await expect(terms).not_to_be_checked()
            await press(terms)
            await expect(terms).to_be_checked()
            await expect(disabled).to_be_disabled()
        if touch:
            await press(entry)
        else:
            await page.keyboard.press("Tab")
        await expect(entry).to_be_focused()
        if not touch:
            await capture("input-focused", entry)
        await page.keyboard.press("7")
        await expect(entry).to_have_value("7")
        if scenario == "narrow-form":
            await expect(terms).to_be_checked()
            await expect(disabled).not_to_be_checked()
            await capture("narrow-form", entry, terms, disabled)
    elif scenario == "input-disabled":
        entry = surface.get_by_role("textbox", name="Email", exact=True)
        help_text = surface.get_by_text("This field is currently disabled.", exact=True)
        await expect(entry).to_be_disabled()
        await point_press(entry)
        await page.keyboard.press("x")
        await expect(entry).not_to_be_focused()
        await expect(entry).to_have_value("")
        await capture("input-disabled", entry, help_text)
    elif scenario in ("input-error", "input-value"):
        entry = surface.get_by_role("textbox", name="Email", exact=True)
        submit = surface.get_by_role("button", name="Submit", exact=True)
        value, message = (("invalid", "Enter a valid email address.") if scenario == "input-error"
                          else ("sam@example.com", "Sample form validated."))
        await expect(entry).to_have_value("")
        if touch:
            await press(entry)
        else:
            await page.keyboard.press("Tab")
            await expect(surface.get_by_role("textbox", name="Name", exact=True)).to_be_focused()
            await page.keyboard.press("Tab")
        await expect(entry).to_be_focused()
        await page.keyboard.type(value)
        if touch:
            await press(submit)
        else:
            await page.keyboard.press("Enter")
        feedback = surface.get_by_text(message, exact=True)
        await expect(feedback).to_be_visible()
        await expect(entry).to_have_value(value)
        await capture(scenario, entry, submit, feedback)
    elif scenario == "select":
        trigger = surface.get_by_role("combobox", name="Fruit", exact=True)
        await expect(trigger).to_contain_text("Select a fruit")
        await expect(trigger).to_have_attribute("aria-expanded", "false")
        if touch:
            await press(trigger)
        else:
            await page.keyboard.press("Tab")
            await expect(trigger).to_be_focused()
            await capture("select-focused", trigger)
            await page.keyboard.press("ArrowDown")
        options = page.get_by_role("listbox")
        banana = options.get_by_role("option", name="Banana", exact=True)
        await expect(banana).to_be_visible()
        await expect(trigger).to_have_attribute("aria-expanded", "true")
        await capture("select-open", options, banana)
        if touch:
            await press(banana)
        else:
            await page.keyboard.press("Escape")
            await expect(options).to_be_hidden()
            await expect(trigger).to_be_focused()
            await page.keyboard.press("ArrowDown")
            await expect(options).to_be_visible()
            await page.keyboard.press("b")
            await page.keyboard.press("Enter")
        await expect(options).to_be_hidden()
        await expect(trigger).to_have_attribute("aria-expanded", "false")
        await expect(trigger).to_contain_text("Banana")
        await capture("select-selected", trigger)


async def collect(browser, output, origin, records):
    for profile, (width, height) in CANVAS.items():
        for theme in ("light", "dark"):
            for scenario in SCENARIOS[profile]:
                async with await browser.new_context(
                    viewport={"width": width, "height": height}, device_scale_factor=1,
                    color_scheme=theme, locale="en-US", timezone_id="UTC", reduced_motion="reduce",
                    has_touch=profile == "phone", is_mobile=profile == "phone",
                ) as context:
                    page, surface = await use_fixture(context, origin, scenario, theme)
                    if await surface.bounding_box() != {"x": 0, "y": 0, "width": width, "height": height}:
                        raise ValueError("Expected a full fixture viewport")

                    async def capture(state, *controls):
                        await page.evaluate("""async () => {
                            await document.fonts.ready;
                            await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
                        }""")
                        bounds = []
                        for control in controls:
                            await expect(control).to_be_in_viewport(ratio=1)
                            bounds.append(await control.bounding_box())
                        name = f"{state}-{profile}-{theme}.png"
                        if name in records:
                            raise ValueError(f"Duplicate capture {name}")
                        raw = await page.screenshot(path=output / name, animations="disabled", caret="hide", scale="css")
                        with Image.open(BytesIO(raw)) as png:
                            if png.format != "PNG" or png.size != (width, height):
                                raise ValueError(f"{name} is not an original full viewport PNG")
                        records[name] = {"fixture": scenario, "state": state, "profile": profile, "theme": theme,
                                         "size": [width, height], "bounds": bounds, "sha256": sha256(raw).hexdigest()}

                    await operate(page, surface, scenario, profile, capture)


def repeat_report(first, repeat, folders):
    expected = {f"{state}-{profile}-{theme}.png" for profile, states in STATES.items() for state in states
                for theme in ("light", "dark")}
    if first.keys() != expected or repeat.keys() != expected:
        raise ValueError("The form capture is missing a planned theme, profile or state")
    report = {}
    for name in sorted(expected):
        old, new = first[name], repeat[name]
        if {k: v for k, v in old.items() if k != "sha256"} != {k: v for k, v in new.items() if k != "sha256"}:
            raise ValueError(f"Capture state or geometry changed for {name}")
        images = []
        for folder, receipt in zip(folders, (old, new), strict=True):
            raw = (folder / name).read_bytes()
            if sha256(raw).hexdigest() != receipt["sha256"]:
                raise ValueError(f"Image bytes changed after capture: {name}")
            with Image.open(BytesIO(raw)) as png:
                if png.format != "PNG" or png.size != tuple(receipt["size"]):
                    raise ValueError(f"Image size or format changed after capture: {name}")
                images.append(png.convert("RGB"))
        same_pixels = ImageChops.difference(*images).getbbox() is None
        report[name] = {**old, "repeat_sha256": new["sha256"], "same_rgb_pixels": same_pixels}
    return report


async def review(args, origin):
    manifest = {"case": "web-form-interactions", "status": "unverified", "checkout_revision": revision(ROOT),
                "package": package_fingerprint(args.site), "scale": 1, "locale": "en-US", "timezone": "UTC",
                "reduced_motion": True, "input": {"desktop": "keyboard", "phone": "Chromium touch and typing"}}
    try:
        passes = []
        folders = []
        async with async_playwright() as playwright:
            for name in ("first", "repeat"):
                folder = args.output / name
                folder.mkdir()
                folders.append(folder)
                records = {}
                passes.append(records)
                browser = await playwright.chromium.launch()
                try:
                    renderer = f"Chromium {browser.version}"
                    if manifest.setdefault("renderer", renderer) != renderer:
                        raise ValueError("Chromium version changed between passes")
                    await collect(browser, folder, origin, records)
                finally:
                    await browser.close()
                    (folder / "result.json").write_text(json.dumps(records, indent=2) + "\n")
        manifest["captures"] = repeat_report(*passes, folders)
        if manifest["package"] != package_fingerprint(args.site):
            raise ValueError("The served package changed between passes")
        if not all(frame["same_rgb_pixels"] for frame in manifest["captures"].values()):
            raise ValueError("At least one original form image differs between passes")
        manifest["status"] = "review"
    except Exception as error:
        manifest["error"] = str(error)
        raise
    finally:
        (args.output / "web-form-review.json").write_text(json.dumps(manifest, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with serve(args.site) as origin:
        asyncio.run(review(args, origin))


if __name__ == "__main__":
    main()
