"""Exercise lazy Web routes, example slots and chunk reuse without a page reload."""

import argparse
import asyncio
from pathlib import Path
import re
from urllib.parse import urlsplit

from playwright.async_api import async_playwright, expect

from create_options import PageAudit, choose
from project_perf import PROFILES, ROUTES, serve


def is_entry(path, name):
    # A shared part can end with the same name as a route, e.g. Blocks~Charts.
    return "~" not in path and f"--{name}." in path and path.endswith(".wasm")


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

    def entries(name):
        return sum(is_entry(path, name) for path in requests)

    # Keep Installation's Usage snippet (y ~940) offscreen for the cold-start
    # assertions. A 1000px viewport correctly starts the highlighter on load.
    await page.set_viewport_size({**PROFILES["desktop"], "height": 730})
    await page.goto(origin + "/")
    await ready("home")
    assert count(".wasm") == 1 and count(".woff2") == 2, requests
    await page.wait_for_timeout(450)
    assert not count("nsh-syntaxes."), requests
    assert not entries("CodeBlockHighlighter") and not entries("WebSearch"), requests
    await page.evaluate("window.sameDocument = true")
    await page.get_by_test_id("docs-sidebar").get_by_text("Accordion", exact=True).click()
    await ready("accordion")
    await page.set_viewport_size(PROFILES["desktop"])
    assert entries("WebArticleAccordion") == 1 and not count("examples.generated."), requests
    assert not count("/article-") and not count("/examples/"), requests
    assert not entries("WebArticleCarousel"), requests
    await page.get_by_text("TSX", exact=True).first.click()
    await page.wait_for_function("""() => performance.getEntriesByType('resource')
        .some(r => r.name.includes('/nsh-syntaxes.'))""")
    assert entries("CodeBlockHighlighter") == 1, requests
    runner = page.frame_locator("iframe")
    heading = runner.get_by_text("What are your shipping options?", exact=True).first
    await expect(page.locator("iframe")).to_have_count(0)
    sizes = []
    def record(response):
        sizes.append((urlsplit(response.url).path, int(response.headers["content-length"])))
    page.on("response", record)
    theme = page.get_by_role("button", name="Theme", exact=True)
    dark_runner = runner.locator(".nsh-root.nsh-dark")
    await theme.click()
    await page.get_by_text("Run example", exact=True).first.click()
    await expect(heading).to_be_visible(timeout=30000)
    await expect(dark_runner).to_have_count(1)
    await theme.click()
    await expect(dark_runner).to_have_count(0)
    page.remove_listener("response", record)
    print("Accordion first run", sum(size for _, size in sizes), "encoded bytes", sizes)
    assert count("examples.generated.") == 1, requests
    # NSH derives chunk filenames from the source basenames (demo, basic, …).
    # Match against the runner manifest so collisions and hashes need no special cases.
    chunks = await runner.locator("#nsh-app").evaluate("el => JSON.parse(el.textContent).chunks")
    example_paths = {urlsplit(path).path for key, path in chunks.items() if key != "examples.generated.js"}

    def downloaded():
        return example_paths.intersection(requests)

    first = downloaded()
    assert len(first) == 1 and not count("variants.generated."), requests
    assert not count("--GalleryVariant"), requests
    frame = page.locator("iframe")
    reuse = await page.evaluate("typeof Element.prototype.moveBefore === 'function'")
    await frame.evaluate("f => { f.contentWindow.__runnerMarker = 1; }")
    await page.get_by_text("Hide example", exact=True).first.click()
    await expect(frame).to_be_hidden()
    await expect(frame).to_have_count(1 if reuse else 0)
    if reuse:
        await expect(heading).to_have_count(0)
    await theme.click()
    await page.get_by_text("Run example", exact=True).first.click()
    await expect(heading).to_be_visible(timeout=30000)
    await expect(dark_runner).to_have_count(1)
    await theme.click()
    await expect(dark_runner).to_have_count(0)
    if reuse:
        assert await frame.evaluate("f => f.contentWindow.__runnerMarker === 1")
        assert sum(bool(re.fullmatch(r"/examples/nsh\.[^.]+\.wasm", path)) for path in requests) == 1, requests
    assert downloaded() == first, requests
    await page.get_by_text("Hide example", exact=True).first.click()
    basic = page.get_by_role("region", name="Basic", exact=True)
    await basic.get_by_text("TSX", exact=True).click()
    await basic.get_by_text("Run example", exact=True).click()
    await expect(runner.get_by_text("How do I reset my password?", exact=True)).to_be_visible(timeout=15000)
    assert len(downloaded() - first) == 1 and not count("variants.generated."), requests
    if reuse:
        assert await frame.evaluate("f => f.contentWindow.__runnerMarker === 1")
        assert count("/examples/index.html") == 1, requests
    await page.get_by_text("Typeset", exact=True).first.click()
    await ready("typeset")
    assert entries("WebTypeset") == 1 and not entries("WebDesigner"), requests
    await page.get_by_text("New", exact=True).first.click()
    await ready("create")
    assert entries("WebDesigner") == 1, requests
    assert sum(".woff2" in p and not p.startswith("/examples/") for p in requests) == 27, requests
    await page.go_back()
    await ready("typeset")
    await page.go_back()
    await ready("accordion")
    assert await page.evaluate("window.sameDocument")
    assert entries("WebArticleAccordion") == entries("WebTypeset") == 1, requests
    assert not errors, errors
    await page.close()


async def check_search(browser, origin, case):
    page = await browser.new_page(viewport=PROFILES["desktop"], service_workers="block")
    requests = []
    page.on("request", lambda request: requests.append(urlsplit(request.url).path))
    await page.goto(origin + ROUTES[case][0])
    await expect(page.get_by_test_id(ROUTES[case][1])).to_be_visible(timeout=30000)
    field = page.get_by_role("textbox", name="Search components")
    # The palette may also fetch a shared chunk with the Command article.
    def search_parts():
        return [path for path in requests if "--WebSearch" in path and path.endswith(".wasm")]

    assert not search_parts(), requests
    await page.keyboard.press("Control+k")
    await expect(field).to_be_focused(timeout=10000)
    first = search_parts()
    assert first and len(first) == len(set(first)), requests
    await page.keyboard.press("Escape")
    await expect(field).to_be_hidden()
    await page.get_by_role("button", name="Search components").click()
    await expect(field).to_be_focused()
    await field.fill("Accordion")
    await expect(page.get_by_role("dialog").get_by_text("Accordion", exact=True)).to_be_visible()
    await field.press("Enter")
    await expect(page).to_have_url(origin + ROUTES["accordion"][0])
    await expect(page.get_by_test_id(ROUTES["accordion"][1])).to_be_visible(timeout=15000)
    assert search_parts() == first, requests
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
    await expect_highlight(page)
    await page.close()


async def expect_highlight(page):
    await page.wait_for_function("""() => [...document.querySelectorAll('[aria-label=Code] span')]
        .some(node => node.textContent === "use" && getComputedStyle(node).color === "rgb(167, 29, 93)")""",
        timeout=10000)


async def measure_features(browser, origin):
    """Compare old and new sites without assuming a particular chunk layout."""
    page = await browser.new_page(viewport=PROFILES["desktop"], service_workers="block")

    async def report(step):
        sizes = await page.evaluate("""() => {
            const sizes = performance.getEntriesByType('resource')
                .filter(r => r.name.endsWith('.wasm') || r.name.includes('/nsh-syntaxes.'))
                .map(r => r.encodedBodySize);
            performance.clearResourceTimings();
            return sizes;
        }""")
        print(f"{step}: {sum(sizes)} encoded bytes {sizes}", flush=True)

    await page.goto(origin + "/")
    home = page.get_by_test_id(ROUTES["home"][1])
    await expect(home).to_be_visible(timeout=30000)
    await page.evaluate("document.fonts.ready")
    # The visible snippet can request its syntax data after fonts are ready.
    # Let cold requests settle before attributing new bytes to search.
    await page.wait_for_load_state("networkidle")
    await report("Home")
    await page.keyboard.press("Control+k")
    field = page.get_by_role("textbox", name="Search components")
    await expect(field).to_be_focused(timeout=15000)
    await report("Search")
    await page.keyboard.press("Escape")
    await expect(field).to_be_hidden()
    await home.locator('[aria-label=Code]').filter(has_text="use ").first.scroll_into_view_if_needed()
    await expect_highlight(page)
    await report("Highlight")
    for label, test_id in (("Bubble", "bubble-docs-scroll"), ("Code Block", "code-block-docs-scroll")):
        await page.get_by_test_id("docs-sidebar").get_by_text(label, exact=True).click()
        await expect(page.get_by_test_id(test_id)).to_be_visible(timeout=15000)
        await report(label)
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
    requests = []
    page.on("request", lambda request: requests.append(urlsplit(request.url).path))
    for name, label, path, test_id in routes:
        await sidebar.get_by_text(label, exact=True).click()
        await expect(page.get_by_test_id(test_id)).to_be_visible(timeout=15000)
        await expect(page).to_have_url(origin + path)
        assert any(is_entry(p, f"WebArticle{name}") for p in requests), name
        assert not any(p.startswith(("/article-", "/examples/")) for p in requests), name
        assert not errors, (name, errors)
    print(f"Verified {len(routes)} article routes")
    await page.close()


async def check_player_lifecycle(browser, origin, legacy):
    page = await browser.new_page(viewport=PROFILES["phone"], service_workers="block")
    if legacy:
        await page.add_init_script("Element.prototype.moveBefore = undefined")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    await page.goto(origin + "/docs/components/accordion")
    await page.get_by_text("TSX", exact=True).first.click(timeout=45000)
    frame = page.locator("iframe")
    heading = page.frame_locator("iframe").get_by_text("What are your shipping options?", exact=True).first
    for wait in (True, False, True):
        await page.get_by_text("Run example", exact=True).first.click()
        if wait:
            await expect(heading).to_be_visible(timeout=30000)
        await page.get_by_text("Hide example", exact=True).first.click()
        await expect(frame).to_be_hidden()
        if legacy:
            await expect(frame).to_have_count(0)
    assert not errors, errors
    await page.close()


async def check_collections(browser, origin, profile):
    page = await browser.new_page(viewport=PROFILES[profile], service_workers="block")
    requests, errors = [], []
    page.on("request", lambda req: requests.append(urlsplit(req.url).path))
    page.on("pageerror", lambda error: errors.append(str(error)))
    await page.goto(origin + "/")
    await expect(page.get_by_test_id("drawer-docs-scroll")).to_be_visible(timeout=30000)

    def parts():
        return [part for path in requests for part in ("WebBlocks", "WebCharts")
                if is_entry(path, part)]

    assert not parts(), requests
    for route, target, expected in [
        ("/blocks", "blocks-gallery", ["WebBlocks"]),
        ("/blocks/signup?preview=signup-05", "blocks-auth-fixture", ["WebBlocks"]),
        ("/charts/bar", "charts-page", ["WebBlocks", "WebCharts"]),
        ("/charts/bar?preview=1", "chart-standalone-preview", ["WebBlocks", "WebCharts"]),
        ("/charts/bar?preview=2", "chart-standalone-preview", ["WebBlocks", "WebCharts"]),
        ("/charts/bar?preview=2&width=300", "chart-standalone-preview", ["WebBlocks", "WebCharts"]),
        ("/blocks/signup", "blocks-gallery", ["WebBlocks", "WebCharts"]),
    ]:
        await page.evaluate("""path => {
            history.pushState(history.state, "", path);
            dispatchEvent(new PopStateEvent("popstate", {state: history.state}));
        }""", route)
        await expect(page.get_by_test_id(target)).to_be_visible(timeout=20000)
        if target == "chart-standalone-preview":
            name = "Daily page views" if route.endswith("=1") else "Bar Chart"
            await expect(page.get_by_test_id(target).get_by_role("img", name=name, exact=True)).to_be_attached()
            if route.endswith("&width=300"):
                await expect(page.get_by_test_id(target)).to_have_css("width", "300px")
        assert parts() == expected and not errors, (route, parts(), errors)
        modules = [path for path in requests if path.endswith(".wasm")]
        assert len(modules) == len(set(modules)), modules
    await page.close()


async def main(args):
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(executable_path=args.chromium, args=["--no-sandbox"])
        try:
            with serve(args.site, args.encoding) as origin:
                if args.measure_features:
                    await measure_features(browser, origin)
                    return
                for profile in ("desktop", "phone"):
                    await check_collections(browser, origin, profile)
                await check(browser, origin)
                for case in ("home", "blocks"):
                    await check_search(browser, origin, case)
                for legacy in (False, True):
                    await check_player_lifecycle(browser, origin, legacy)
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
    parser.add_argument("--encoding", choices=("br", "gzip", "identity"), default="gzip")
    parser.add_argument("--all-articles", action="store_true")
    parser.add_argument("--measure-features", action="store_true",
                        help="Only measure incremental Wasm and syntax data for five interactions")
    asyncio.run(main(parser.parse_args()))
