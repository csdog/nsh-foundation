"""Review two captures of standalone Web Checkbox, Input, and Select states."""

import argparse
import asyncio
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path

from PIL import Image, ImageChops
from playwright.async_api import async_playwright, expect

from run import FIXED_TIME, PHONE, ROOT, revision, serve
from visual_fixture_dropdown_motion import package_fingerprint

FORM_CASE = "web-form-interactions"
SELECT_CASE = "web-form-select-recheck"
SELECT_STATES = ("select-focused", "select-open", "select-selected")
CANVAS = {"desktop": (384, 480), "phone": PHONE}
STOCK_SCOPE = "stock"
SELECT_SCOPE = "desktop-select"
BROWSER_SCOPES = {
    STOCK_SCOPE: {
        "chromium_args": [],
        "profiles": {
            "desktop": ("checkbox", "input-basic", "input-disabled", "input-error", "input-value"),
            "phone": ("checkbox", "input-disabled", "input-error", "input-value", "select", "narrow-form"),
        },
    },
    SELECT_SCOPE: {
        "chromium_args": ["--disable-partial-raster"],
        "profiles": {"desktop": ("select",)},
    },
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


async def select_evidence(surface):
    trigger = surface.get_by_role("combobox", name="Fruit", exact=True)
    return await trigger.evaluate("""element => {
        const style = getComputedStyle(element);
        return {
            assertion: {
                text: element.innerText,
                expanded: element.getAttribute("aria-expanded"),
                focused: element === document.activeElement,
                focus_visible: element.matches(":focus-visible"),
            },
            trigger_bounds: element.getBoundingClientRect().toJSON(),
            before_screenshot: {
                transition: {
                    property: style.transitionProperty,
                    duration: style.transitionDuration,
                    delay: style.transitionDelay,
                    timing: style.transitionTimingFunction,
                    border_color: style.borderColor,
                    box_shadow: style.boxShadow,
                },
                active_animations: document.getAnimations()
                    .filter(animation => animation.pending || animation.playState === "running")
                    .map(animation => ({
                        type: animation.constructor.name,
                        target: animation.effect?.target === element ? "trigger"
                            : element.contains(animation.effect?.target ?? null) ? "trigger-descendant" : "other",
                        name: animation.transitionProperty ?? animation.animationName ?? null,
                        state: animation.playState,
                        pending: animation.pending,
                        current_time: animation.currentTime,
                        duration: animation.effect?.getComputedTiming().duration ?? null,
                    })),
            },
        };
    }""")


async def collect(browser, output, origin, records, scope):
    for profile, scenarios in BROWSER_SCOPES[scope]["profiles"].items():
        width, height = CANVAS[profile]
        for theme in ("light", "dark"):
            for scenario in scenarios:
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
                        evidence = await select_evidence(surface) if scope == SELECT_SCOPE else {}
                        raw = await page.screenshot(path=output / name, animations="disabled", caret="hide", scale="css")
                        with Image.open(BytesIO(raw)) as png:
                            if png.format != "PNG" or png.size != (width, height):
                                raise ValueError(f"{name} is not an original full viewport PNG")
                        records[name] = {"fixture": scenario, "state": state, "profile": profile, "theme": theme,
                                         "size": [width, height], "bounds": bounds, "sha256": sha256(raw).hexdigest(),
                                         "browser_scope": scope, **evidence}

                    await operate(page, surface, scenario, profile, capture)


def repeat_report(first, repeat, folders, select_only=False):
    states_by_profile = {"desktop": SELECT_STATES} if select_only else STATES
    expected = {
        f"{state}-{profile}-{theme}.png": SELECT_SCOPE if profile == "desktop" and state in SELECT_STATES else STOCK_SCOPE
        for profile, states in states_by_profile.items() for state in states for theme in ("light", "dark")
    }
    if first.keys() != expected.keys() or repeat.keys() != expected.keys():
        raise ValueError("The form capture is missing a planned theme, profile or state")
    report = {}
    for name, scope in sorted(expected.items()):
        old, new = first[name], repeat[name]
        volatile = {"sha256", "before_screenshot"}
        if {k: v for k, v in old.items() if k not in volatile} != {k: v for k, v in new.items() if k not in volatile}:
            raise ValueError(f"Capture state or geometry changed for {name}")
        if old.get("browser_scope") != scope:
            raise ValueError(f"Wrong browser scope for {name}")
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
        if scope == SELECT_SCOPE:
            if not {"assertion", "trigger_bounds", "before_screenshot"} <= old.keys() or "before_screenshot" not in new:
                raise ValueError(f"Missing Select capture evidence for {name}")
            report[name]["repeat_before_screenshot"] = new["before_screenshot"]
    return report


def github_attempt():
    if os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch":
        return {"run_id": os.environ.get("GITHUB_RUN_ID"), "attempt": os.environ.get("GITHUB_RUN_ATTEMPT")}
    return None


async def review(args, origin):
    scopes = (SELECT_SCOPE,) if args.select_only else (STOCK_SCOPE, SELECT_SCOPE)
    browser_scopes = {scope: BROWSER_SCOPES[scope]["chromium_args"] for scope in scopes}
    manifest = {"case": SELECT_CASE if args.select_only else FORM_CASE, "status": "unverified", "checkout_revision": revision(ROOT),
                "package": package_fingerprint(args.site), "scale": 1, "locale": "en-US", "timezone": "UTC",
                "reduced_motion": True, "input": {"desktop": "keyboard", "phone": "Chromium touch and typing"},
                "browser_scopes": browser_scopes}
    if args.select_only:
        manifest["github_attempt"] = github_attempt()
        manifest["capture_errors"] = {}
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
                try:
                    for scope, chromium_args in browser_scopes.items():
                        browser = await playwright.chromium.launch(args=chromium_args)
                        try:
                            renderer = f"Chromium {browser.version}"
                            if manifest.setdefault("renderer", renderer) != renderer:
                                raise ValueError("Chromium version changed between scopes or passes")
                            await collect(browser, folder, origin, records, scope)
                        finally:
                            await browser.close()
                except Exception as error:
                    if not args.select_only:
                        raise
                    manifest["capture_errors"][name] = str(error)
                finally:
                    (folder / "result.json").write_text(json.dumps(records, indent=2) + "\n")
        if args.select_only and manifest["capture_errors"]:
            raise ValueError("At least one desktop Select capture failed its assertions")
        manifest["captures"] = repeat_report(*passes, folders, args.select_only)
        package_stable = manifest["package"] == package_fingerprint(args.site)
        manifest["package_stable"] = package_stable
        if not package_stable:
            raise ValueError("The served package changed between passes")
        if not all(frame["same_rgb_pixels"] for frame in manifest["captures"].values()):
            raise ValueError("At least one original form image differs between passes")
        manifest["status"] = "review"
    except Exception as error:
        manifest["error"] = str(error)
        raise
    finally:
        (args.output / "web-form-review.json").write_text(json.dumps(manifest, indent=2) + "\n")


def compare_first(directories, output):
    """Check first against first in independent manual jobs and report both phases."""
    result = {"case": SELECT_CASE, "comparison": "first-to-first", "status": "unverified", "phases": {}}
    try:
        reports = [json.loads((directory / "web-form-review.json").read_text()) for directory in directories]
        attempts = result["runs"] = [report.get("github_attempt") for report in reports]
        if any(report.get("case") != SELECT_CASE or report.get("capture_errors") != {}
               or report.get("package_stable") is not True for report in reports):
            raise ValueError("Need two complete desktop Select rechecks with stable packages")
        if (not all(attempt and all(attempt.get(key) for key in ("run_id", "attempt")) for attempt in attempts)
                or attempts[0] == attempts[1]):
            raise ValueError("Need two independent manual workflow attempts")

        provenance = ("checkout_revision", "package", "renderer", "scale", "locale", "timezone", "reduced_motion",
                      "input", "browser_scopes")
        for key in provenance:
            if key not in reports[0] or reports[0][key] != reports[1].get(key):
                raise ValueError(f"Desktop Select provenance differs: {key}")
            result[key] = reports[0][key]
        if result["browser_scopes"] != {SELECT_SCOPE: BROWSER_SCOPES[SELECT_SCOPE]["chromium_args"]}:
            raise ValueError("Desktop Select browser scope is invalid")
        # Keep both same-phase results. The first phase is fixed in advance.
        for phase in ("first", "repeat"):
            folders = [directory / phase for directory in directories]
            records = [json.loads((folder / "result.json").read_text()) for folder in folders]
            hash_key = "sha256" if phase == "first" else "repeat_sha256"
            for run, receipt in zip(reports, records, strict=True):
                if ({name: frame["sha256"] for name, frame in receipt.items()}
                        != {name: frame[hash_key] for name, frame in run["captures"].items()}):
                    raise ValueError(f"Desktop Select {phase} has inconsistent image receipts")
            result["phases"][phase] = repeat_report(*records, folders, select_only=True)
        if not all(frame["same_rgb_pixels"] for frame in result["phases"]["first"].values()):
            raise ValueError("Desktop Select first-phase original pixels differ")
        result["status"] = "review"
    except Exception as error:
        result["error"] = str(error)
        raise
    finally:
        (output / "web-select-first-phase-review.json").write_text(json.dumps(result, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--site", type=Path)
    mode.add_argument("--compare-first", type=Path, nargs=2, metavar=("FIRST_REPORT", "SECOND_REPORT"))
    parser.add_argument("--select-only", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.compare_first and args.select_only:
        parser.error("--select-only applies to capture only")
    args.output.mkdir(parents=True, exist_ok=True)
    if args.compare_first:
        compare_first(args.compare_first, args.output)
    else:
        with serve(args.site) as origin:
            asyncio.run(review(args, origin))


if __name__ == "__main__":
    main()
