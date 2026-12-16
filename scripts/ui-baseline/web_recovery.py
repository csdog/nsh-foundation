"""Check the Web splash, app handoff, and real failed imports followed by retries."""

import argparse
import asyncio
from pathlib import Path

from playwright.async_api import async_playwright, expect

from run import serve


async def check(browser, origin, output):
    for width, theme in [(390, "dark"), (1280, "light")]:
        page = await browser.new_page(
            viewport={"width": width, "height": 844},
            color_scheme=theme, service_workers="block",
            reduced_motion="reduce" if width == 390 else "no-preference",
        )
        release = asyncio.Event()

        async def delay_runtime(route):
            await release.wait()
            await route.continue_()

        await page.route("**/nsh.*.wasm", delay_runtime)
        article = "**/article-Accordion.*.js"
        await page.route(article, lambda route: route.abort())
        await page.goto(origin + "/docs/components/accordion", wait_until="commit")
        splash = page.locator("#foundation-splash")
        try:
            await expect(splash).to_be_visible(timeout=30000)
            await page.wait_for_timeout(500)
            first = await page.screenshot(path=output / f"splash-{width}.png")
            await page.wait_for_timeout(600)
            second = await page.screenshot()
            assert (first == second) == (width == 390), "Unexpected splash motion"
        finally:
            release.set()
        error = page.get_by_test_id("load-error")
        await expect(error).to_be_visible(timeout=60000)
        await expect(splash).to_have_count(0)
        await page.screenshot(path=output / f"error-{width}.png")
        await page.evaluate("window.sameDocument = true")
        await page.unroute(article)
        await error.get_by_role("button", name="Try again").click()
        await expect(page.get_by_test_id("accordion-docs-scroll")).to_be_visible(timeout=30000)
        await expect(error).to_have_count(0)
        print(width, "page recovered", flush=True)
        chunks = "**/examples.generated.*.js"
        await page.route(chunks, lambda route: route.abort())
        await page.get_by_text("TSX", exact=True).first.click()
        await page.get_by_text("Run example", exact=True).first.click()
        await expect(error).to_be_visible(timeout=30000)
        await page.unroute(chunks)
        await error.get_by_role("button", name="Try again").click()
        await expect(page.get_by_text("What are your shipping options?", exact=True).first).to_be_visible(timeout=30000)
        await expect(error).to_have_count(0)
        assert await page.evaluate("window.sameDocument")
        print(width, "example recovered", flush=True)
        # Cached module failures can require a fresh document. The alternate
        # action must be explicit, and it must return to the same article.
        await page.route(article, lambda route: route.abort())
        await page.reload()
        await expect(error).to_be_visible(timeout=60000)
        await page.unroute(article)
        before = page.url
        async with page.expect_event("domcontentloaded", timeout=30000):
            await error.get_by_role("button", name="Reload page").click()
        await expect(page.get_by_test_id("accordion-docs-scroll")).to_be_visible(timeout=30000)
        assert page.url == before
        print(width, "reload recovered", flush=True)
        await page.close()


async def main(args):
    args.output.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(
            executable_path=args.chromium, args=["--enable-unsafe-swiftshader"]
        )
        with serve(args.site.resolve()) as origin:
            await check(browser, origin, args.output)
        await browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, default=Path("dist/nsh-foundation"))
    parser.add_argument("--chromium")
    parser.add_argument("--output", type=Path, required=True)
    asyncio.run(main(parser.parse_args()))
