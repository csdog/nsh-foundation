"""Compare cold gallery render, in-document navigation and retained memory."""

import argparse
import asyncio
from contextlib import ExitStack
import json
from pathlib import Path
from statistics import median

from playwright.async_api import async_playwright

from project_perf import PROFILES, ROUTES, TRACK_WASM_MEMORY, serve


# FCP may be the splash. Also time the first frame after visible content
# and the splash handoff, and use the same criterion for route transitions.
WATCH = """() => {
    if (window !== window.top) return;
    window.measureRoute = (id, start) => new Promise((resolve, reject) => {
        const tick = () => {
            const node = document.querySelector('[data-testid="' + id + '"]');
            if (performance.now() - start > 45000) return reject(new Error(id));
            if (!node?.clientHeight || !node.textContent || document.querySelector('#foundation-splash')) {
                return requestAnimationFrame(tick);
            }
            requestAnimationFrame(() => resolve(performance.now() - start));
        };
        requestAnimationFrame(tick);
    });
    window.homeReady = measureRoute('drawer-docs-scroll', 0);
}"""


async def navigate(page, route):
    await page.evaluate("""id => {
        window.routeTime = null;
        document.addEventListener('pointerdown', () => {
            window.routeTime = measureRoute(id, performance.now());
        }, {once: true, capture: true});
    }""", ROUTES[route][1])
    link = page.get_by_test_id("docs-sidebar").get_by_text(route.title(), exact=True)
    await link.click()
    elapsed = await page.evaluate("window.routeTime")
    assert elapsed and page.url.endswith(ROUTES[route][0]), (page.url, route)
    return round(elapsed, 1)


async def memory(page, cdp, cycle):
    await page.wait_for_timeout(500)
    await cdp.send("HeapProfiler.collectGarbage")
    heap = await cdp.send("Runtime.getHeapUsage")
    return dict(cycle=cycle, seconds=round(await page.evaluate("performance.now()/1000"), 1),
                js_bytes=heap["usedSize"], wasm_bytes=await page.evaluate("createWasmBytes()"),
                **await cdp.send("Memory.getDOMCounters"))


async def sample(browser, url, cycles):
    ctx = await browser.new_context(viewport=PROFILES["desktop"], locale="en-US",
                                    service_workers="block", color_scheme="light")
    try:
        await ctx.add_init_script(TRACK_WASM_MEMORY)
        await ctx.add_init_script(f"({WATCH})();")
        page = await ctx.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        await page.goto(url + "/", wait_until="domcontentloaded", timeout=45000)
        result = {"home_ms": round(await page.evaluate("homeReady"), 1)}
        result["fcp_ms"] = await page.evaluate(
            "performance.getEntriesByName('first-contentful-paint')[0]?.startTime")
        for route in ("accordion", "carousel"):
            result[route + "_ms"] = await navigate(page, route)
        if cycles:
            cdp = await ctx.new_cdp_session(page)
            result["memory"] = [await memory(page, cdp, 0)]
            result["warm"] = []
            for cycle in range(1, cycles + 1):
                result["warm"].append([await navigate(page, r) for r in ("accordion", "carousel")])
                if cycle % 10 == 0 or cycle == cycles:
                    result["memory"].append(await memory(page, cdp, cycle))
            await page.wait_for_timeout(15000)
            result["idle_15s"] = await memory(page, cdp, cycles)
            print(url, result["memory"], flush=True)
        assert not errors, errors
        return result
    finally:
        await ctx.close()


async def run(args):
    with ExitStack() as stack:
        urls = {key: stack.enter_context(serve(site.resolve(), args.encoding))
                for key, site in [("before", args.before), ("after", args.after)]}
        async with async_playwright() as p:
            browser = await p.chromium.launch(executable_path=args.chromium)
            data = dict(browser=browser.version, encoding=args.encoding, before=[], after=[])
            for i in range(args.trials):
                for key in (list(urls) if i % 2 == 0 else list(reversed(urls))):
                    row = await sample(browser, urls[key], 0)
                    print(key, row, flush=True)
                    data[key].append(row)
                    args.out.write_text(json.dumps(data, indent=2))
            for key in urls:
                # Chromium can omit the paint entry when the content frame is already visible.
                # Keep incomplete metrics null without losing navigation and memory samples.
                data[key + "_median"] = {
                    k: median(x[k] for x in data[key]) if all(x[k] is not None for x in data[key]) else None
                    for k in data[key][0]
                }
                data[key + "_loop"] = await sample(browser, urls[key], args.cycles)
                args.out.write_text(json.dumps(data, indent=2))
            await browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--after", type=Path, required=True)
    parser.add_argument("--encoding", choices=["gzip", "br", "identity"], default="gzip")
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    parser.add_argument("--trials", type=int, default=5)
    parser.add_argument("--cycles", type=int, default=50)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if min(args.trials, args.cycles) < 1:
        parser.error("trials and cycles must be positive")
    asyncio.run(run(args))
