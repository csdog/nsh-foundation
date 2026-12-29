"""Compare Web Context Menu Preview animation cadence on two packaged sites."""

import argparse
import asyncio
import json
import math
from contextlib import ExitStack
from pathlib import Path
from statistics import median

from playwright.async_api import async_playwright

from run import serve


# Sample the overlay copy. A touch hold and transparent layout pass precede
# animation and must not inflate the frame rate with idle rAF ticks.
SAMPLE = """() => {
    const trace = window.previewTrace = [];
    function frame(now) {
        if (trace !== window.previewTrace) return;
        const card = document.querySelector('[data-testid="note-preview"]');
        const width = card && +getComputedStyle(card).opacity ? card.getBoundingClientRect().width : 0;
        trace.push([now, width]);
        requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
}"""


async def prepare(browser, origin, width, height):
    touch = width < 500
    page = await browser.new_page(viewport={"width": width, "height": height},
                                  is_mobile=touch, has_touch=touch)
    await page.goto(f"{origin}/docs/components/context-menu")
    trigger = page.get_by_test_id("note-trigger")
    await trigger.evaluate("node => node.scrollIntoView({block: 'center'})")
    await page.wait_for_timeout(600)
    box = await trigger.bounding_box()
    return page, await page.context.new_cdp_session(page), box


async def gesture(page, session, box, opening):
    touch = page.viewport_size["width"] < 500
    if opening:
        point = dict(x=box["x"] + 40, y=box["y"] + 12)
        if touch:
            await session.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [point]})
            await page.wait_for_timeout(580)
            await session.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        else:
            await page.mouse.click(**point, button="right")
    elif touch:
        await page.touchscreen.tap(18, 95)
    else:
        await page.keyboard.press("Escape")


async def cycle(page, session, box):
    await page.bring_to_front()
    await page.wait_for_timeout(150)
    traces = {}
    for phase in ("open", "close"):
        opening = phase == "open"
        await page.evaluate(SAMPLE)
        await gesture(page, session, box, opening)
        await page.wait_for_timeout(700)
        frames = await page.evaluate("() => { const t = previewTrace; window.previewTrace = null; return t; }")
        first = next(i for i, (_, w) in enumerate(frames) if w > 0)
        if opening:
            assert frames[-1][1] > box["width"] + 1, frames
            assert await page.get_by_test_id("context-menu-preview-backdrop").evaluate(
                "node => getComputedStyle(node).backdropFilter === 'blur(6px)'")
        else:
            assert frames[-1][1] == 0 and await page.get_by_test_id("note-preview").count() == 0
        # Opening menu timing is 300 ms. Closing ends on the actual unmount.
        if opening:
            last = next(i for i, (t, _) in enumerate(frames) if t - frames[first][0] >= 299.5)
        else:
            last = next(i for i, (_, w) in enumerate(frames) if i > first and not w)
        traces[phase] = frames[first:last+1]
    return traces


def summarize(cycles, phase):
    intervals = [b[0] - a[0] for c in cycles for a, b in zip(c[phase], c[phase][1:])]
    n = len(intervals)
    return {
        "intervals": n, "raf_fps": round(1000 * n / sum(intervals), 2),
        "p50_ms": round(median(intervals), 2),
        "p95_ms": round(sorted(intervals)[math.ceil(.95 * n) - 1], 2),
        "over_25ms_pct": round(100 * sum(t > 25 for t in intervals) / n, 2),
    }


async def run(args):
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(executable_path=args.chromium)
        report = {"chromium": browser.version, "trials": args.trials, "viewports": {}}
        with ExitStack() as stack:
            sites = {"before": args.before, "after": args.after}
            origins = {k: stack.enter_context(serve(p.resolve())) for k, p in sites.items()}
            viewports = [(1280, 900)] if args.desktop_only else [(1280, 900), (390, 844)]
            for width, height in viewports:
                size = f"{width}x{height}"
                sessions, first_cycle = {}, {}
                for key, url in origins.items():
                    sessions[key] = await prepare(browser, url, width, height)
                    first_cycle[key] = await cycle(*sessions[key])
                samples = {k: [] for k in sessions}
                for trial in range(args.trials):
                    for key in reversed(sessions) if trial % 2 else sessions:
                        samples[key].append(await cycle(*sessions[key]))
                summary = {}
                for key, (page, _, _) in sessions.items():
                    await page.close()
                    summary[key] = {phase: summarize(samples[key], phase) for phase in ("open", "close")}
                report["viewports"][size] = {
                    "summary": summary, "samples": samples, "first_cycle": first_cycle,
                }
                print(size, summary, flush=True)
                args.out.write_text(json.dumps(report, indent=2))
        await browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--after", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--chromium")
    parser.add_argument("--trials", type=int, default=6)
    parser.add_argument("--desktop-only", action="store_true", help="Repeat only the desktop sample")
    options = parser.parse_args()
    if options.trials < 1:
        parser.error("--trials must be positive")
    asyncio.run(run(options))
