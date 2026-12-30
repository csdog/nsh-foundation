"""Mount every documented TSX entry from its real gallery card."""

import argparse
import asyncio
from pathlib import Path
import re

from playwright.async_api import async_playwright, expect

from run import serve


def entries():
    docs = Path(__file__).resolve().parents[2] / "apps/docs/src"
    rows = re.findall(r'(\w+) => "([^"]+)", (\w+);', (docs / "tsx_examples.in").read_text())
    ids = [name for name, _, _ in rows]
    assert ids and len(ids) == len(set(ids))
    for name, path, export in rows:
        source = (docs / path).read_text()
        assert f"export function {export}(" in source, name
        assert not re.search(r"<(?:GalleryVariant|\w+Example)\b", source), name
    return {name: (path, export) for name, path, export in rows}


async def interact(page, name):
    player = page.get_by_test_id("tsx-example-" + name)

    def label(text):
        return player.get_by_text(text, exact=True)

    if name == "ContextMenuPreviewExample":
        await label("Meeting notes").click(button="right")
        await expect(page.get_by_text("Design review", exact=True).last).to_be_visible()
        await page.get_by_text("Pin note", exact=True).last.click()
        await expect(label("Pinned note")).to_be_visible()
    elif name == "variant_context_menu_submenu":
        await label("Right click or long press here").click(button="right")
        await page.get_by_text("More Tools", exact=True).last.click()
        await page.get_by_text("Save Page...", exact=True).last.click()
        await expect(page.get_by_text("More Tools", exact=True).last).to_be_hidden()
        await expect(page.get_by_text("Save Page...", exact=True).last).to_be_visible()
    elif name == "variant_questionnaire_custom_validation":
        await label("Concise summary").first.click()
        await label("Next").first.click()
        await label("Public audience").first.click()
        await label("Validate answers").first.click()
        await expect(label("Public answers need enough context. Choose a complete answer.").first).to_be_visible()
        await label("Complete answer").first.click()
        await label("Next").first.click()
        await label("Validate answers").first.click()
        await expect(player.get_by_text("Submitted:", exact=False).first).to_contain_text("detail: complete")
    elif name == "NavigationMenuExample":
        await label("Getting started").first.click()
        await expect(page.get_by_text("Installation", exact=True).last).to_be_visible()
        await page.keyboard.press("Escape")
    elif name == "QuestionnaireExample":
        await label("Tool call timeline").first.click()
        await label("Next").first.click()
        await label("Progress").first.click()
        await label("Risks").first.click()
        await label("Next").first.click()
        await label("Start now").first.click()
        await label("Save plan").first.click()
        await expect(player).to_contain_text(
            "signals: progress, risks"
        )
    elif name == "variant_message_scroller_jumping_to_messages":
        first = player.get_by_text("We're seeing activation dip", exact=False).first
        await label("Activation").first.click()
        await expect(first).to_be_in_viewport()
        await label("Risk").first.click()
        await expect(first).not_to_be_in_viewport()
        await expect(player.get_by_text("What's the risk", exact=False).first).to_be_in_viewport()
    elif name == "SelectExample":
        await label("Select a fruit").click()
        await page.get_by_text("Pear", exact=True).last.click()
        await expect(label("Select a fruit")).to_be_hidden()
        await expect(label("Pear")).to_be_visible()
    elif name == "DatePickerExample":
        await label("Pick a date").click()
        await expect(page.get_by_text("15", exact=True).last).to_be_visible()
        await page.get_by_text("15", exact=True).last.click()
        await expect(label("Pick a date")).to_be_hidden()
    elif name == "drawer":
        await label("Open Drawer").click()
        done = page.get_by_role("button", name="Done", exact=True)
        await done.click()
        await expect(done).to_be_hidden()
    elif name == "CheckboxExample":
        checkbox = player.get_by_role("checkbox")
        await checkbox.click()
        await expect(checkbox).to_be_checked()
    elif name == "variant_item_size":
        await expect(label("Extra Small Size")).to_be_visible()
        icons = player.locator("img")
        await expect(icons).to_have_count(3)
        for icon in await icons.all():
            await expect(icon).to_have_js_property("complete", True)
            await expect(icon).to_have_css("width", "16px")
            await expect(icon).to_have_css("height", "16px")
            assert await icon.evaluate("""img => img.naturalWidth > 0 &&
                decodeURIComponent(img.src).includes("22 12 16 12 14 15 10 15 8 12 2 12")"""), "Expected Lucide Inbox"
    elif name == "InputOtpExample":
        await player.get_by_test_id("input-otp-slot").first.click()
        field = player.locator("input")
        await expect(field).to_have_js_property("selectionStart", 0)
        await expect(field).to_have_js_property("selectionEnd", 1)
        await page.keyboard.type("9")
        await expect(field).to_have_value("923456")


async def exercise(browser, origin, names, width):
    page = await browser.new_page(viewport={"width": width, "height": 844}, reduced_motion="reduce")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    rows = entries()
    # Multiple registry IDs may identify the same source export.
    wanted = {rows[name] for name in names}
    routes = sorted({Path(path).parent.name.removesuffix("_examples").replace("_", "-")
                     for path, _ in wanted})
    mounted = set()
    for slug in routes:
        path = "/docs/components/" + slug
        if page.url == "about:blank":
            await page.goto(origin + path)
        else:
            old = await page.locator('[role=tablist][aria-label$=" views"]').first.element_handle()
            await page.evaluate("""path => {
                history.pushState(history.state, "", path);
                dispatchEvent(new PopStateEvent("popstate", {state: history.state}));
            }""", path)
            await page.wait_for_function("old => !old.isConnected", arg=old)
            await old.dispose()
        tabs = page.locator('[role=tablist][aria-label$=" views"]')
        await tabs.first.wait_for()
        for tab in await tabs.all():
            card = tab.locator("xpath=ancestor::*[@role='region'][1]")
            async def click(name):
                await card.locator('[aria-label="' + name + '"]').first.evaluate("el => el.click()")
            await click("TSX")
            await click("Run example")
            slot = card.locator('[data-testid^="tsx-example-"]')
            name = (await slot.get_attribute("data-testid")).removeprefix("tsx-example-")
            await slot.evaluate("el => el.scrollIntoView({block:'center', behavior:'instant'})")
            await page.wait_for_function("""el => {
                if (el.innerText.includes("Loading example…")) return false;
                if (el.innerText.includes("Could not load this example")) throw Error(el.dataset.testid);
                return [...el.querySelectorAll("*")].some(c => c.offsetWidth && c.offsetHeight &&
                    (c.matches("input,textarea,canvas,svg,img,[role],button") ||
                     !c.childElementCount && (c.textContent || getComputedStyle(c).backgroundColor !== "rgba(0, 0, 0, 0)")));
            }""", arg=await slot.element_handle(), timeout=10000)
            if rows[name] in wanted:
                await interact(page, name)
                mounted.add(rows[name])
            await click("Hide example")
            await slot.wait_for(state="detached")
            await click("Preview")
            assert not errors, (name, errors)
        print(slug, len(mounted), flush=True)
    await page.close()
    assert mounted == wanted, wanted - mounted
    print(f"{len(mounted)} distinct examples passed at {width}px")


async def run(args):
    names = list(entries())
    if args.only:
        assert set(args.only) <= set(names)
        names = args.only
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(executable_path=args.chromium)
        with serve(args.site.resolve()) as origin:
            await exercise(browser, origin, names, args.width)
        await browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, default=Path("dist/nsh-foundation"))
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    parser.add_argument("--width", type=int, default=960)
    parser.add_argument("--only", nargs="+")
    asyncio.run(run(parser.parse_args()))
