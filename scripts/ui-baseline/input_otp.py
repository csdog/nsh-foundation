"""Check Web slot targeting against the actual selection of the OTP input."""

import argparse
import asyncio
from pathlib import Path

from playwright.async_api import async_playwright, expect

from run import serve


async def check(browser, origin, width, touch):
    page = await browser.new_page(
        viewport={"width": width, "height": 844}, has_touch=touch, is_mobile=touch,
    )
    await page.goto(f"{origin}/docs/components/input-otp")

    async def select(group, index, start, end):
        slot = group.get_by_test_id("input-otp-slot").nth(index)
        if touch:
            await slot.tap()
        else:
            await slot.click()
        field = group.locator("input")
        await expect(field).to_be_focused()
        await expect(field).to_have_js_property("selectionStart", start)
        await expect(field).to_have_js_property("selectionEnd", end)

    demo = page.get_by_test_id("input-otp").first
    await expect(demo.locator("input")).to_have_value("123456")
    for i in range(6):
        await select(demo, i, i, i + 1)
    await select(demo, 0, 0, 1)
    await page.keyboard.type("9")
    await expect(demo.locator("input")).to_have_value("923456")

    grouped = page.get_by_test_id("input-otp").filter(
        has=page.get_by_label("Grouped verification code", exact=True)
    )
    separator = grouped.get_by_test_id("input-otp-separator").first
    if touch:
        await separator.tap()
    else:
        await separator.click()
    await expect(grouped.locator("input")).to_be_focused()
    await select(grouped, 5, 0, 0)
    await page.keyboard.type("1234")
    await select(grouped, 2, 2, 3)
    await page.keyboard.type("8")
    await expect(grouped.locator("input")).to_have_value("1284")
    await page.close()


async def run(origin, chromium):
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(executable_path=chromium)
        for width, touch in [(1280, False), (390, True)]:
            await check(browser, origin, width, touch)
        await browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, default=Path("dist/nsh-foundation"))
    parser.add_argument("--chromium")
    args = parser.parse_args()
    with serve(args.site.resolve()) as url:
        asyncio.run(run(url, args.chromium))
