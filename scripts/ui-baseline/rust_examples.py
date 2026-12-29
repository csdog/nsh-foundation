"""Exercise the Rust and RSX code tabs on every packaged component page."""

import argparse
import asyncio
from pathlib import Path
import re

from playwright.async_api import async_playwright

from run import serve


def component_pages():
    source = Path(__file__).resolve().parents[2] / "apps/docs/src/docs_routes.in"
    routes = re.findall(r'"(/docs/components/[a-z0-9-]+)"', source.read_text())
    assert routes and len(routes) == len(set(routes))
    return routes


# Check the actual card, including off-screen variants. Keep the example
# mounted only until its Run button changes, then release it before moving on.
EXERCISE = r"""async () => {
    const lists = document.querySelectorAll('[role=tablist][aria-label$=" views"]');
    const waitFor = async (condition, message) => {
        const until = performance.now() + 8000;
        while (!condition()) {
            if (performance.now() >= until) throw Error(message);
            await new Promise(resolve => setTimeout(resolve, 25));
        }
    };
    for (const list of lists) {
        const card = list.closest('[role=region]');
        const name = card.getAttribute("aria-label");
        const tab = label => list.querySelector('[role=tab][aria-label="' + label + '"]');
        const button = label => card.querySelector('[role=button][aria-label="' + label + '"]');
        for (const language of ["Rust", "RSX"]) {
            const label = name + " / " + language;
            if (!tab(language)) throw Error(label + " tab missing");
            tab(language).click();
            await waitFor(() => button("Run example") && button("Copy"), label + " controls missing");
            const text = card.innerText;
            if (!/pub fn (example|preview)\(/.test(text) ||
                /mod sample|sample::|use docs::|< Div >/.test(text) ||
                language === "RSX" && !text.includes("rsx!")) {
                throw Error(label + " does not show standalone code");
            }
            button("Run example").click();
            await waitFor(() => button("Hide example"), label + " did not start");
            if (location.pathname.endsWith("/item") && name === "Size") {
                await waitFor(() => {
                    const icons = [...card.querySelectorAll("img")].filter(img => img.offsetWidth);
                    return icons.length === 3 && icons.every(img =>
                        img.complete && img.naturalWidth && img.width === 16 && img.height === 16 &&
                        decodeURIComponent(img.src).includes("22 12 16 12 14 15 10 15 8 12 2 12"));
                }, label + " expected three Lucide Inbox icons");
            }
            button("Hide example").click();
            await waitFor(() => button("Run example"), label + " did not stop");
            tab("Preview").click();
            await waitFor(() => !button("Run example"), label + " did not return to Preview");
        }
    }
    return lists.length;
}"""


async def check(browser, origin, route, width):
    page = await browser.new_page(viewport={"width": width, "height": 840})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        await page.goto(origin + route)
        await page.locator('[role=tablist][aria-label$=" views"]').first.wait_for()
        count = await page.evaluate(EXERCISE)
        assert count and not errors, errors
        return count
    finally:
        await page.close()


async def run(args):
    routes = component_pages()
    if args.only:
        routes = [f"/docs/components/{name}" for name in args.only]
        assert set(routes) <= set(component_pages())
    total = 0
    failures = []
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(executable_path=args.chromium)
        with serve(args.site.resolve()) as origin:
            for route in routes:
                try:
                    count = await check(browser, origin, route, args.width)
                    print(route, count, "examples passed", flush=True)
                    total += count
                except Exception as exc:
                    print(route, exc, flush=True)
                    failures.append(route)
        await browser.close()
    assert not failures, failures
    print(f"{total} cards, {total * 2} code tabs passed at {args.width}px")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, default=Path("dist/nsh-foundation"))
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--only", nargs="+")
    asyncio.run(run(parser.parse_args()))
