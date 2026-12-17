"""Verify both directions of preview motion in the packaged Web renderer."""

import argparse
import asyncio
import json
from pathlib import Path

from playwright.async_api import async_playwright, expect

from run import serve


# Layout trees expose only the destination. Sample the rendered card itself.
RECORD = """() => {
    const start = performance.now();
    const frames = window.previewFrames = [];
    let original;

    function sample(now) {
        const card = document.querySelector('[data-testid="note-preview"]');
        if (card && Number(getComputedStyle(card).opacity) > 0) {
            original ??= card;
            const {x, y, width, height} = card.getBoundingClientRect();
            frames.push({ms: Math.round(now - start), x, y, width, height,
                same: original === card, opacity: Number(getComputedStyle(card).opacity), content: !!card.textContent});
        }
        if (now - start < 1300) requestAnimationFrame(sample);
    }
    requestAnimationFrame(sample);
}"""


async def capture(browser, origin, width, height, reduced):
    touch = width < 500
    page = await browser.new_page(
        viewport={"width": width, "height": height}, has_touch=touch, is_mobile=touch,
        reduced_motion="reduce" if reduced else "no-preference",
    )
    await page.goto(f"{origin}/docs/components/context-menu")
    trigger = page.get_by_test_id("note-trigger")
    preview = page.get_by_test_id("note-preview")
    await trigger.evaluate("node => node.scrollIntoView({block: 'center'})")
    await page.wait_for_timeout(500)
    start = await trigger.bounding_box()
    await page.evaluate(RECORD)
    if touch:
        session = await page.context.new_cdp_session(page)
        await session.send("Input.dispatchTouchEvent", {
            "type": "touchStart", "touchPoints": [{"x": start["x"] + 40, "y": start["y"] + 12}],
        })
        await page.wait_for_timeout(580)
        await session.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    else:
        await trigger.click(button="right")
    await expect(preview).to_be_in_viewport()
    await page.wait_for_timeout(1400)
    await expect(preview).to_have_css("opacity", "1")
    end = await preview.bounding_box()
    layer = page.get_by_test_id("context-menu-preview-layer")
    backdrop = page.get_by_test_id("context-menu-preview-backdrop")
    await expect(layer).to_have_count(1)
    await expect(preview).to_have_count(1)
    assert await backdrop.bounding_box() == dict(x=0, y=0, width=width, height=height)
    assert await layer.evaluate("""layer => {
        const part = name => layer.querySelector('[data-testid="' + name + '"]');
        const card = part("note-preview"), menu = part("context-menu-actions");
        const scroll = part("context-menu-scroll");
        if (!card || !menu || !scroll || !menu.contains(scroll)
            || card.parentElement !== menu.parentElement) return false;
        for (let p = card.parentElement; p !== layer; p = p.parentElement)
            if (getComputedStyle(p).overflow !== 'visible') return false;
        return menu.getBoundingClientRect().top >= card.getBoundingClientRect().bottom;
    }""")
    enter = await page.evaluate("previewFrames")
    await page.evaluate(RECORD)
    if touch:
        await page.touchscreen.tap(18, 95)
    else:
        await page.keyboard.press("Escape")
    await expect(preview).to_have_count(0)
    await page.wait_for_timeout(600)
    await expect(page.get_by_test_id("note-preview")).to_have_count(0)
    await expect(backdrop).to_have_count(0)
    leave = await page.evaluate("previewFrames")
    if not touch:
        # Reverse a closing flight from a different point on the same trigger.
        await trigger.click(button="right", position={"x": 10, "y": 12})
        await expect(preview).to_be_visible()
        await page.wait_for_timeout(500)
        first = await preview.bounding_box()
        await page.keyboard.press("Escape")
        motion = page.get_by_test_id("note-preview")
        await expect(motion).to_be_attached(timeout=1000)
        await page.evaluate(RECORD)
        await page.mouse.click(start["x"] + start["width"] - 10, start["y"] + 12, button="right")
        await expect(preview).to_be_visible()
        await page.wait_for_timeout(600)
        reopened = await preview.bounding_box()
        reverse = await page.evaluate("previewFrames")
        assert abs(first["x"] - reopened["x"]) > 30, (first, reopened)
        assert reverse and abs(reverse[-1]["x"] - reopened["x"]) < 3, (reverse, reopened)
        await page.mouse.click(18, 95)
        await expect(preview).to_have_count(0)
        await expect(backdrop).to_have_count(0)
    await page.close()
    return dict(trigger=start, preview=end, reduced=reduced, enter=enter, leave=leave)


def check(width, result):
    for direction in ("enter", "leave"):
        frames = result[direction]
        if result["reduced"]:
            assert all(f["opacity"] == 1 and abs(f["width"] - result["preview"]["width"]) < 1 for f in frames), (width, direction, "unexpected motion")
            continue
        assert all(f["same"] for f in frames), (width, direction, "card remounted")
        if direction == "leave":
            frames = frames[::-1]
        for axis in ("width", "height", "y"):
            low = result["trigger"][axis]
            high = result["preview"][axis]
            progress = [(frame[axis] - low) / (high - low) for frame in frames]
            assert progress and progress[0] < .2 and progress[-1] > .8, (width, direction, axis, progress)
            assert len({round(t, 2) for t in progress if .05 < t < .95}) >= 3, (width, direction, axis, progress)
        assert any(f["content"] and .1 < f["opacity"] < .9 for f in frames), (width, direction, "no crossfade")


async def run(url, args):
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(executable_path=args.chromium)
        results = {}
        for width, height, reduced in [(1280, 900, False), (390, 844, False), (320, 568, True)]:
            results[width] = await capture(browser, url, width, height, reduced)
        await browser.close()
    args.output.write_text(json.dumps(results, indent=2))
    for width, result in results.items():
        check(width, result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, default=Path("dist/nsh-foundation"))
    parser.add_argument("--chromium")
    parser.add_argument("--output", type=Path, required=True)
    options = parser.parse_args()
    with serve(options.site.resolve()) as origin:
        asyncio.run(run(origin, options))
