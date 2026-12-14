"""Exercise lazy Web routes, example slots and chunk reuse without a page reload."""

import argparse
import asyncio
from pathlib import Path
import re
from urllib.parse import urlsplit

from playwright.async_api import async_playwright, expect

from create_options import PageAudit, choose
from project_perf import PROFILES, ROUTES, serve


async def check(browser, origin):
    page = await browser.new_page(viewport=PROFILES["desktop"], service_workers="block")
    requests = []
    errors = []
    page.on("request", lambda request: requests.append(urlsplit(request.url).path))
    page.on("pageerror", lambda error: errors.append(str(error)))

    async def ready(case):
        await expect(page.get_by_test_id(ROUTES[case][1])).to_be_visible(timeout=30000)
        await page.evaluate("document.fonts.ready")

    def count(fragment):
        return sum(fragment in path for path in requests)

    await page.goto(origin + "/")
    await ready("home")
    assert count(".wasm") == 1 and count(".woff2") == 2, requests
    await page.wait_for_timeout(450)
    assert not count("nsh-syntaxes."), requests
    await page.evaluate("window.sameDocument = true")
    await page.get_by_test_id("docs-sidebar").get_by_text("Accordion", exact=True).click()
    await ready("accordion")
    assert count("/article-Accordion.") == 1 and not count("examples.generated."), requests
    assert not count("/article-Carousel."), requests
    assert not any("WebArticleCarousel." in path for path in requests), requests
    await page.get_by_text("TSX", exact=True).first.click()
    await page.wait_for_function("""() => performance.getEntriesByType('resource')
        .some(r => r.name.includes('/nsh-syntaxes.'))""")
    heading = page.get_by_text("What are your shipping options?", exact=True).first
    await expect(heading).not_to_be_visible()
    sizes = []
    def record(response):
        sizes.append((urlsplit(response.url).path, int(response.headers["content-length"])))
    page.on("response", record)
    await page.get_by_text("Run example", exact=True).first.click()
    await expect(heading).to_be_visible(timeout=15000)
    page.remove_listener("response", record)
    print("Accordion first run", sum(size for _, size in sizes), "encoded bytes", sizes)
    assert count("examples.generated.") == 1, requests
    assert count("/AccordionExample.") == 1 and not count("variants.generated."), requests
    assert not count("--GalleryVariant") and not count("/CarouselExample."), requests
    await page.get_by_text("Hide example", exact=True).first.click()
    await expect(heading).not_to_be_visible()
    await page.get_by_text("Run example", exact=True).first.click()
    await expect(heading).to_be_visible()
    assert count("/AccordionExample.") == 1, requests
    await page.get_by_text("Hide example", exact=True).first.click()
    basic = page.get_by_role("region", name="Basic", exact=True)
    await basic.get_by_text("TSX", exact=True).click()
    await basic.get_by_text("Run example", exact=True).click()
    await expect(basic.get_by_text("How do I reset my password?", exact=True)).to_be_visible(timeout=15000)
    assert count("variants.generated.") == 1, requests
    await page.get_by_text("Typeset", exact=True).first.click()
    await ready("typeset")
    assert count("--WebTypeset.") == 1 and not count("--WebDesigner."), requests
    await page.get_by_text("New", exact=True).first.click()
    await ready("create")
    assert count("--WebDesigner.") == 1 and count(".woff2") == 27, requests
    await page.go_back()
    await ready("typeset")
    await page.go_back()
    await ready("accordion")
    assert await page.evaluate("window.sameDocument")
    assert count("/article-Accordion.") == count("--WebTypeset.") == 1, requests
    assert not errors, errors
    await page.close()


async def check_highlighting(browser, origin, *, resize=False):
    page = await browser.new_page(viewport=PROFILES["phone"], is_mobile=True, has_touch=True)
    await page.goto(origin + "/")
    root = page.get_by_test_id(ROUTES["home"][1])
    await expect(root).to_be_visible(timeout=30000)
    await page.wait_for_timeout(450)
    grammar = """() => performance.getEntriesByType('resource')
        .some(r => r.name.includes('/nsh-syntaxes.'))"""
    assert not await page.evaluate(grammar)
    if resize:
        # Reveal Usage by changing the viewport alone. No scroll event is required.
        await page.set_viewport_size({"width": PROFILES["phone"]["width"], "height": 2400})
    else:
        await root.get_by_text("Usage", exact=True).first.scroll_into_view_if_needed()
    await page.wait_for_function(grammar, timeout=10000)
    await page.wait_for_function("""() => [...document.querySelectorAll('[aria-label=Code] span')]
        .some(node => node.textContent === "use" && getComputedStyle(node).color === "rgb(167, 29, 93)")""",
        timeout=10000)
    await page.close()


async def check_fonts(browser, origin):
    page = await browser.new_page(viewport=PROFILES["desktop"])
    await page.goto(origin + "/create")
    await expect(page.get_by_test_id(ROUTES["create"][1])).to_be_visible(timeout=30000)

    async def loaded(name):
        await page.wait_for_function("""name => [...document.fonts].some(
            font => font.family === name && font.status === 'loaded')""", arg=name, timeout=10000)

    await loaded("Foundation Preview 01")
    assert await page.evaluate("document.fonts.size") == 3
    audit = PageAudit(page, "nsh", "desktop", Path("."), origin)
    await choose(audit, "Body font", "Lora")
    await loaded("Foundation Preview 13")
    await choose(audit, "Heading font", "Roboto")
    await loaded("Foundation Preview 05")
    assert await page.evaluate("document.fonts.size") < 10
    await page.close()


async def check_articles(browser, origin):
    table = (Path(__file__).resolve().parents[2] / "apps/docs/src/docs_routes.in").read_text()
    routes = re.findall(r'DocsPage::(\w+),\s*"([^"]+)",\s*"([^"]+)",\s*"([^"]+)"', table)
    assert routes and len(routes) == table.count("DocsPage::"), "Unable to parse article table"
    page = await browser.new_page(viewport=PROFILES["desktop"], service_workers="block")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    await page.goto(origin + "/")
    sidebar = page.get_by_test_id("docs-sidebar")
    for name, label, path, test_id in routes:
        await sidebar.get_by_text(label, exact=True).click()
        await expect(page.get_by_test_id(test_id)).to_be_visible(timeout=15000)
        await expect(page).to_have_url(origin + path)
        assert not errors, (name, errors)
    print(f"Verified {len(routes)} article routes")
    await page.close()


async def main(args):
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(executable_path=args.chromium, args=["--no-sandbox"])
        try:
            with serve(args.site, "gzip") as origin:
                await check(browser, origin)
                await check_fonts(browser, origin)
                await check_highlighting(browser, origin)
                await check_highlighting(browser, origin, resize=True)
                if args.all_articles:
                    await check_articles(browser, origin)
        finally:
            await browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, required=True)
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    parser.add_argument("--all-articles", action="store_true")
    asyncio.run(main(parser.parse_args()))
