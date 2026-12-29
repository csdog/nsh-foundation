"""Mount every documented TSX entry using the packaged, reusable example player."""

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
    return ids


async def interact(page, name):
    player = page.frame_locator("iframe")

    def label(text):
        return player.get_by_text(text, exact=True)

    if name == "ContextMenuPreviewExample":
        await label("Meeting notes").click(button="right")
        await expect(label("Design review")).to_be_visible()
        await label("Pin note").click()
        await expect(label("Pinned note")).to_be_visible()
    elif name == "variant_context_menu_submenu":
        await label("Right click or long press here").click(button="right")
        await label("More Tools").click()
        await label("Save Page...").click()
        await expect(label("More Tools")).to_be_hidden()
        await expect(label("Save Page...")).to_be_visible()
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
        await expect(label("Installation").first).to_be_visible()
        await page.keyboard.press("Escape")
    elif name == "QuestionnaireExample":
        await label("Tool call timeline").first.click()
        await label("Next").first.click()
        await label("Progress").first.click()
        await label("Risks").first.click()
        await label("Next").first.click()
        await label("Start now").first.click()
        await label("Save plan").first.click()
        await expect(player.locator("body")).to_contain_text(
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
        await label("Pear").click()
        await expect(label("Select a fruit")).to_be_hidden()
        await expect(label("Pear")).to_be_visible()
    elif name == "DatePickerExample":
        await label("Pick a date").click()
        await expect(label("15").first).to_be_visible()
        await label("15").first.click()
        await expect(label("Pick a date")).to_be_hidden()
    elif name == "drawer":
        await label("Open Drawer").click()
        done = player.get_by_role("button", name="Done", exact=True)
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
    page = await browser.new_page(viewport={"width": width, "height": 760})
    page.set_default_timeout(5000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    await page.route("**/tsx-test", lambda route: route.fulfill(
        content_type="text/html", body='<iframe style="width:100%;height:680px"></iframe>'
    ))
    await page.goto(origin + "/tsx-test")
    failures = []
    for i, name in enumerate(names):
        errors.clear()
        await page.evaluate("""name => {
            const frame = document.querySelector("iframe");
            const player = frame.contentWindow;
            if (frame.dataset.ready) player.dispatchEvent(new Event("example-stop"));
            frame.dataset.example = name;
            if (frame.dataset.ready) {
                delete frame.dataset.ready;
                player.dispatchEvent(new Event("example-run"));
            } else frame.src = "/examples/index.html";
        }""", name)
        try:
            await page.wait_for_function("""() => {
                const frame = document.querySelector("iframe");
                const doc = frame.contentDocument;
                if (!frame.dataset.ready || !doc || doc.body.innerText.includes("Loading example…")) return false;
                return Array.from(doc.querySelectorAll(".nsh-root *")).some(el =>
                    el.getBoundingClientRect().height > 0 && el.getBoundingClientRect().width > 0 &&
                    (el.matches("input, textarea, canvas, svg, img, [role], button") ||
                     el.childElementCount === 0 && (el.textContent || getComputedStyle(el).backgroundColor !== "rgba(0, 0, 0, 0)")));
            }""", timeout=12000 if i == 0 else 3000)
            body = await page.frames[-1].locator("body").inner_text(timeout=2000)
            assert "Could not load this example" not in body, body
            await interact(page, name)
            assert not errors, errors
        except Exception as exc:
            failures.append(name)
            print(name, str(exc)[:180], errors[:1], flush=True)
        if (i + 1) % 50 == 0:
            print(f"{i + 1}/{len(names)} mounted, {len(failures)} failures", flush=True)
    await page.close()
    assert not failures, failures
    print(f"{len(names)} entries passed at {width}px")


async def run(args):
    names = entries()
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
