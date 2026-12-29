"""Check keyboard and touch interactions on the actual component pages."""

import argparse
import asyncio
from pathlib import Path

from playwright.async_api import async_playwright, expect

from input_otp import check as check_otp
from run import serve


async def check_controls(browser, origin, width, touch):
    page = await browser.new_page(
        viewport={"width": width, "height": 844}, has_touch=touch, is_mobile=touch,
    )

    async def press(target):
        if touch:
            await target.tap()
        else:
            await target.click()

    try:
        await page.goto(f"{origin}/docs/components/select")
        fruit = page.get_by_role("combobox", name="Fruit", exact=True).first
        await expect(fruit).to_contain_text("Select a fruit", timeout=15000)
        await press(fruit)
        options = page.get_by_role("listbox")
        banana = options.get_by_role("option", name="Banana", exact=True)
        await expect(banana).to_be_visible()
        await expect(fruit).to_have_attribute("aria-expanded", "true")
        if touch:
            await press(banana)
        else:
            await page.keyboard.press("Escape")
            await expect(options).to_be_hidden()
            await expect(fruit).to_be_focused()
            await page.keyboard.press("ArrowDown")
            await expect(banana).to_be_visible()
            await page.keyboard.press("b")
            await page.keyboard.press("Enter")
        await expect(fruit).to_contain_text("Banana")
        await expect(options).to_be_hidden()

        await page.goto(f"{origin}/docs/components/combobox")
        field = page.get_by_role("combobox", name="Framework", exact=True).first
        await press(field)
        await page.keyboard.type("Nu")
        await expect(options.get_by_role("option")).to_have_count(1)
        nuxt = options.get_by_role("option", name="Nuxt.js", exact=True)
        await expect(nuxt).to_be_visible()
        if touch:
            await press(nuxt)
        else:
            await page.keyboard.press("Enter")
        await expect(options).to_be_hidden()
        await expect(field).to_have_value("Nuxt.js")

        # Verify that filtering and clearing retain the active sort order.
        await page.goto(f"{origin}/docs/components/data-table")
        table = page.get_by_role("table", name="Payments", exact=True).first
        emails = table.get_by_text("@example.com")
        sort = table.get_by_role("button", name="Email", exact=True)
        await press(sort)
        await expect(emails.first).to_have_text("abe45@example.com")
        await press(sort)
        await expect(emails.first).to_have_text("silas22@example.com")
        query = page.get_by_placeholder("Filter emails...", exact=True).first
        await press(query)
        await page.keyboard.type("KEN")
        await expect(emails).to_have_text(["ken99@example.com"])
        await query.fill("")
        await expect(emails).to_have_count(5)
        await expect(emails.first).to_have_text("silas22@example.com")
    finally:
        await page.close()


async def run(origin, chromium):
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(executable_path=chromium)
        try:
            for width, touch in [(1280, False), (390, True)]:
                await check_controls(browser, origin, width, touch)
                await check_otp(browser, origin, width, touch)
                print(f"{width}px Select, Combobox, Data Table and Input OTP passed", flush=True)
        finally:
            await browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, default=Path("dist/nsh-foundation"))
    parser.add_argument("--chromium")
    args = parser.parse_args()
    with serve(args.site.resolve()) as origin:
        asyncio.run(run(origin, args.chromium))
