"""Capture repeatable, state-checked shadcn examples for native review only."""
import argparse
import asyncio
import hashlib
import json
from pathlib import Path

from playwright.async_api import async_playwright, expect

EXAMPLES = {
    "accordion-standalone-disabled": "accordion-disabled",
    "collapsible-open": "collapsible-demo",
    "message-header-footer": "message-header-footer",
    "dropdown-menu-edge": "dropdown-menu-basic",
    "carousel-swipe-next": "carousel-demo",
    "dialog-close-focused": "dialog-demo",
    "tabs-focused": "tabs-demo",
    "drawer-open": "drawer-demo",
    "carousel-next": "carousel-demo",
    "select-selected": "select-demo",
    "select-aligned": "select-align-item",
    "tabs": "tabs-demo",
    "chart-mobile-series": "chart-demo",
    "date-picker-input-selected": "date-picker-input",
    "questionnaire-multiple-selected": "questionnaire-multiple",
    "accordion-standalone-expanded": "accordion-disabled",
    "accordion-standalone-collapsed": "accordion-disabled",
    "navigation-menu-getting-started-open": "navigation-menu-demo",
    "message-scroller-opening-start": "message-scroller-opening-position",
    "popover-edge": "popover-alignments",
    "switch-on": "switch-demo",
    "bubble-opposite-alignment": "bubble-alignment",
}


async def prepare(page, case):
    def button(label):
        return page.get_by_role("button", name=label, exact=True)

    if case == "drawer-open":
        await button("Open Drawer").click()
        panel = page.get_by_role("dialog")
        await expect(panel).to_be_visible()
        await expect(panel).to_contain_text("Pick a delivery time")
        await expect(panel).to_have_attribute("data-swipe-direction", "right")
    elif case == "tabs-focused":
        overview = page.get_by_role("tab", name="Overview")
        await overview.click()
        await page.keyboard.press("ArrowRight")
        await expect(page.get_by_role("tab", name="Analytics")).to_be_focused()
        await expect(overview).to_have_attribute("aria-selected", "true")
    elif case == "dialog-close-focused":
        await button("Open Dialog").click()
        dialog = page.get_by_role("dialog", name="Edit profile")
        await expect(dialog.get_by_label("Name", exact=True)).to_have_value("Pedro Duarte")
        await expect(dialog.get_by_label("Username", exact=True)).to_have_value("@peduarte")
        await page.keyboard.press("Shift+Tab")
        await expect(button("Close")).to_be_focused()
    elif case == "carousel-swipe-next":
        slide = page.get_by_text("1", exact=True)
        await expect(slide).to_be_in_viewport(ratio=0.95)
        bounds = await slide.bounding_box()
        session = await page.context.new_cdp_session(page)
        for i in range(17):
            point = dict(x=bounds["x"] + bounds["width"] / 2 + 70 - i * 11, y=bounds["y"] + bounds["height"] / 2)
            await session.send("Input.dispatchTouchEvent", dict(
                type="touchMove" if i else "touchStart", touchPoints=[point]))
            await page.wait_for_timeout(30)
        await session.send("Input.dispatchTouchEvent", dict(type="touchEnd", touchPoints=[]))
        await expect(button("Previous slide")).to_be_enabled()
        await expect(page.get_by_text("2", exact=True)).to_be_in_viewport(ratio=0.95)
    elif case == "carousel-next":
        await button("Next slide").click()
        await expect(button("Previous slide")).to_be_enabled()
        await expect(page.get_by_text("2", exact=True)).to_be_in_viewport(ratio=0.95)
    elif case in ("select-selected", "select-aligned"):
        trigger = page.get_by_role("combobox")
        await trigger.click()
        option = page.get_by_role("option", name="Banana", exact=True)
        if case == "select-selected":
            await option.click()
            await expect(trigger).to_contain_text("Banana")
            await expect(trigger).to_have_attribute("aria-expanded", "false")
        else:
            await expect(option).to_have_attribute("aria-selected", "true")
    elif case == "tabs":
        await expect(page.get_by_role("tabpanel")).to_contain_text("key metrics")
    elif case == "chart-mobile-series":
        mobile = page.get_by_role("button", name="Mobile")
        await mobile.click()
        await expect(mobile).to_have_attribute("data-active", "true")
    elif case == "date-picker-input-selected":
        await expect(page.get_by_label("Subscription Date")).to_have_value("June 01, 2025")
        await expect(button("Select date")).to_have_attribute("aria-expanded", "false")
    elif case == "questionnaire-multiple-selected":
        for label in ("Existing tests", "Architecture documentation"):
            choice = page.get_by_role("checkbox", name=label, exact=True)
            await choice.click()
            await expect(choice).to_be_checked()
        await expect(page.get_by_role("checkbox", checked=True)).to_have_count(2)
    elif case.startswith("accordion-"):
        first = button("Can I access my account history?")
        if case.endswith("disabled"):
            disabled = button("Premium feature information")
            await expect(disabled).to_be_disabled()
            last = button("How do I update my email address?")
            await last.click()
            await disabled.dispatch_event("click")
            await expect(last).to_have_attribute("aria-expanded", "true")
            await expect(disabled).to_have_attribute("aria-expanded", "false")
        elif case.endswith("expanded"):
            await first.click()
            await expect(first).to_have_attribute("aria-expanded", "true")
        else:
            await expect(page.locator('[aria-expanded=true]')).to_have_count(0)
            await expect(first).to_be_visible()
    elif case == "navigation-menu-getting-started-open":
        item = button("Getting started")
        await item.hover()
        await expect(item).to_have_attribute("aria-expanded", "true")
    elif case == "message-scroller-opening-start":
        start = page.get_by_role("tab", name="start", exact=True)
        await start.click()
        await expect(start).to_have_attribute("aria-selected", "true")
        await expect(page.get_by_text("This is the first message", exact=False)).to_be_in_viewport()
    elif case == "collapsible-open":
        trigger = button("Toggle details")
        await trigger.click()
        await expect(trigger).to_have_attribute("aria-expanded", "true")
        for detail in ("100 Market St, San Francisco", "2x Studio Headphones"):
            await expect(page.get_by_text(detail, exact=True)).to_be_in_viewport()
    elif case == "message-header-footer":
        for text in ("Olivia", "I already checked the logs.", "Yesterday"):
            await expect(page.get_by_text(text, exact=True)).to_be_in_viewport()
    elif case == "dropdown-menu-edge":
        trigger = button("Open")
        await trigger.evaluate("""el => Object.assign(el.style, {
            position:'fixed', bottom:'8px', right:'8px'
        })""")
        await trigger.focus()
        await page.keyboard.press("ArrowDown")
        menu = page.get_by_role("menu")
        await expect(menu.get_by_role("menuitem", name="Profile")).to_be_visible()
        await page.wait_for_timeout(800)
        a, b = await trigger.bounding_box(), await menu.bounding_box()
        if (b["y"] < 0 or b["y"] + b["height"] > a["y"]
                or b["x"] < 0 or b["x"] + b["width"] > page.viewport_size["width"]):
            raise ValueError("Dropdown failed to flip inside viewport")
    elif case == "popover-edge":
        end = button("End")
        # Anchor the real example at the viewport edge, as in the native fixture.
        await end.evaluate("""el => {
            const group = el.parentElement;
            Object.assign(group.style, { position:'fixed', bottom:'8px', left:'50%', transform:'translateX(-50%)' });
        }""")
        await end.click()
        popup = page.get_by_role("dialog")
        await expect(popup).to_be_visible()
        await page.wait_for_timeout(800)
        a, b = await end.bounding_box(), await popup.bounding_box()
        if b["y"] < 0 or b["y"] + b["height"] > a["y"]:
            raise ValueError("Popover did not flip above End")
    elif case == "switch-on":
        control = page.get_by_role("switch", name="Airplane Mode")
        await control.click()
        await expect(control).to_have_attribute("aria-checked", "true")
    elif case == "bubble-opposite-alignment":
        await expect(page.get_by_text("This bubble is aligned to the end.", exact=False)).to_be_visible()
    else:
        raise ValueError(case)


async def main(args):
    args.output.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(executable_path=args.browser)
        lock = asyncio.Semaphore(4)
        results = {}

        async def capture(case, theme):
            name = f"{case}-{theme}.png"
            url = "https://ui.shadcn.com/examples/base/" + EXAMPLES[case]
            size = dict(width=1280, height=900) if case == "drawer-open" else dict(width=384, height=480)
            if case in ("tabs", "tabs-focused"):
                size["width"] = 480  # The demo card is 400px wide.
            async with lock:
                context = await browser.new_context(viewport=size, color_scheme=theme,
                    has_touch=case == "carousel-swipe-next",
                    reduced_motion="reduce", timezone_id="UTC", locale="en-US")
                try:
                    pair = []
                    for _ in range(2):
                        page = await context.new_page()
                        page.set_default_timeout(6000)
                        response = await page.goto(url, wait_until="load", timeout=65000)
                        if not response.ok:
                            raise ValueError(response.status)
                        await page.wait_for_timeout(2800)
                        await page.evaluate("""async theme => {
                            document.documentElement.classList.toggle('dark', theme === 'dark');
                            await document.fonts.ready;
                        }""", theme)
                        await prepare(page, case)
                        if case != "navigation-menu-getting-started-open":
                            await page.mouse.move(1, size["height"] - 1)
                        await page.wait_for_timeout(1600)
                        pair.append(await page.screenshot(animations="disabled", caret="hide"))
                        await page.close()
                    if pair[0] != pair[1]:
                        raise ValueError("repeat mismatch")
                    (args.output / name).write_bytes(pair[0])
                    results[name] = dict(url=url, viewport=size, theme=theme, sha256=hashlib.sha256(pair[0]).hexdigest())
                    print(name, "ok", flush=True)
                except Exception as exc:
                    print(name, str(exc)[:360], flush=True)
                finally:
                    await context.close()

        cases = args.cases or list(EXAMPLES)
        await asyncio.gather(*(capture(c, t) for c in cases for t in ("light", "dark")))
        (args.output / "manifest.json").write_text(json.dumps(dict(browser=browser.version,
            captures=results), indent=2, sort_keys=True))
        if len(results) != 2 * len(cases):
            raise SystemExit("Missing references. See capture log.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--browser")
    parser.add_argument("--cases", nargs="+", choices=EXAMPLES)
    asyncio.run(main(parser.parse_args()))
