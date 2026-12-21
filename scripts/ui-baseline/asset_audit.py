"""Inventory the packaged Web gallery and measure cold requests by route."""
import asyncio
from collections import Counter
import json
from pathlib import Path
from urllib.parse import urlsplit

from playwright.async_api import async_playwright, expect

from project_perf import PROFILES, ROUTES, serve
from create_options import PageAudit, choose
from web_chunks import measure_features


SITE = Path("dist/nsh-foundation").resolve()


def inventory():
    counts, sizes = Counter(), Counter()
    for path in SITE.rglob("*"):
        if not path.is_file() or path.suffix in (".gz", ".br"):
            continue
        rel = path.relative_to(SITE)
        group = rel.parts[0] if len(rel.parts) > 1 else "root"
        key = group + " " + path.suffix
        counts[key] += 1
        sizes[key] += path.stat().st_size
    return {key: [counts[key], sizes[key]] for key in sorted(counts)}


async def visit(browser, origin, name):
    page = await browser.new_page(viewport=PROFILES["desktop"], service_workers="block")
    url, ready = ROUTES[name]
    steps = {}
    pending = []

    def capture(response):
        if response.url.startswith(origin + "/") and response.status == 200:
            pending.append([urlsplit(response.url).path, int(response.headers["content-length"])])

    page.on("response", capture)  # Includes the TSX iframe and its subresources.

    async def record(step):
        await page.evaluate("document.fonts.ready")
        await page.wait_for_timeout(1200)
        steps[step] = pending.copy()
        pending.clear()

    try:
        await page.goto(origin + url)
        await expect(page.get_by_test_id(ready)).to_be_visible(timeout=30000)
        await record(name)
        if name == "create":
            audit = PageAudit(page, "nsh", "desktop", Path("."), origin)
            for field, family, index in [("Body font", "Lora", "13"), ("Heading font", "Roboto", "05")]:
                await choose(audit, field, family)
                await page.wait_for_function("""name => [...document.fonts].some(
                    f => f.family === name && f.status === 'loaded')""",
                    arg="Foundation Preview " + index)
                await record(family)
            await choose(audit, "Icon library", "Hugeicons")
            await record("Hugeicons")
        if name == "accordion":
            await page.get_by_text("TSX", exact=True).first.click()
            await record("TSX tab")
            await page.get_by_text("Run example", exact=True).first.click()
            heading = page.frame_locator("iframe").get_by_text("What are your shipping options?", exact=True)
            await expect(heading.first).to_be_visible(timeout=30000)
            await record("Run example")
        return steps
    finally:
        await page.close()


async def main():
    groups = inventory()
    print("Package (excluding .br/.gz):", sum(count for count, _ in groups.values()),
          "files,", sum(size for _, size in groups.values()), "bytes")
    assets = SITE / "assets"
    shared = []
    for path in assets.rglob("*"):
        copy = SITE / "examples/assets" / path.relative_to(assets)
        if (path.is_file() and path.suffix not in (".br", ".gz") and copy.is_file()
                and path.read_bytes() == copy.read_bytes()):
            shared.append(path.stat().st_size)
    print("Identical assets:", len(shared), "pairs,", sum(shared), "bytes per set")
    print(json.dumps(groups))
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(args=["--enable-unsafe-swiftshader"])
        with serve(SITE, "br") as origin:
            for name in ROUTES:
                for step, rows in (await visit(browser, origin, name)).items():
                    fonts = [size for path, size in rows if path.startswith("/preview-fonts/")]
                    wasm = sum(size for path, size in rows if path.endswith(".wasm"))
                    print(step, len(rows), "responses,", sum(size for _, size in rows),
                          "bytes including", wasm, "Wasm bytes,", len(fonts), "preview fonts,", sum(fonts), "font bytes")
                    print(json.dumps(rows), flush=True)
            await measure_features(browser, origin)
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
