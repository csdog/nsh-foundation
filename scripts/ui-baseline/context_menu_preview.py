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
        if (frames !== window.previewFrames) return; // closing supersedes the opening trace
        const card = document.querySelector('[data-testid="note-preview"]');
        if (card && Number(getComputedStyle(card).opacity) > 0) {
            original ??= card;
            const {x, y, width, height} = card.getBoundingClientRect();
            const menu = document.querySelector('[data-testid="context-menu-actions"]');
            const trigger = document.querySelector('[data-testid="note-trigger"]');
            const face = card.querySelector('[data-testid="context-menu-preview-face"]');
            const detail = card.querySelector('[data-testid="context-menu-preview-detail"]');
            const backdrop = getComputedStyle(document.querySelector('[data-testid="context-menu-preview-backdrop"]'));
            const lifted = face.getBoundingClientRect();
            const actions = menu.getBoundingClientRect();
            const source = trigger.getBoundingClientRect();
            const items = Array.from(menu.querySelectorAll('[role="menuitem"]'));
            const rowOpacity = node => {
                let opacity = 1;
                for (; node && node !== menu; node = node.parentElement)
                    opacity *= Number(getComputedStyle(node).opacity);
                return opacity;
            };
            frames.push({blur: backdrop.backdropFilter, dim: Number(backdrop.opacity),
                menuWidth: actions.width, menuY: actions.y,
                menuX: actions.x, menuHeight: actions.height, menuOpacity: Number(getComputedStyle(menu).opacity),
                faceY: lifted.y, faceWidth: lifted.width, faceHeight: lifted.height,
                faceOpacity: Number(getComputedStyle(face).opacity),
                triggerCenterY: source.y + source.height / 2,
                triggerOpacity: Number(getComputedStyle(trigger).opacity),
                rows: items.map(rowOpacity), ms: Math.round(now - start), x, y, width, height,
                same: original === card, opacity: Number(getComputedStyle(detail).opacity), content: !!detail.textContent});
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
        await trigger.click(button="right", position={"x": 40, "y": 12})
    await expect(preview).to_be_in_viewport()
    await page.wait_for_timeout(1400)
    await expect(preview).to_have_css("opacity", "1")
    rows = page.get_by_test_id("context-menu-actions").get_by_role("menuitem")
    await expect(rows).to_have_count(2)
    for row in await rows.all():
        await expect(row).not_to_be_focused()
        await expect(row).to_have_css("background-color", "rgba(0, 0, 0, 0)")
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
    # The input is deliberately off-center. The stack should balance
    # around the measured trigger unless it reaches a viewport edge.
    actions = await page.get_by_test_id("context-menu-actions").bounding_box()
    bottom = actions["y"] + actions["height"]
    assert end["y"] >= 23 and bottom <= height - 23
    assert abs(end["x"] + end["width"] / 2 - start["x"] - start["width"] / 2) <= 1
    stack = bottom - end["y"]
    preferred = start["y"] + start["height"] / 2 - stack / 2
    assert abs(end["y"] - max(24, min(preferred, height - 24 - stack))) <= 1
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
    await expect(trigger).to_have_css("opacity", "1")
    restored = await trigger.bounding_box()
    assert abs(restored["y"] - start["y"]) < 1, (width, "trigger did not return")
    if not touch:
        # A short click or moving before the hold threshold must not open it.
        await trigger.click()
        await page.wait_for_timeout(450)
        await expect(preview).to_have_count(0)
        await page.mouse.down()
        await page.mouse.move(start["x"] + 10, start["y"] + 12)
        await page.wait_for_timeout(500)
        await page.mouse.up()
        await expect(preview).to_have_count(0)
        await page.mouse.down()
        await expect(preview).to_have_css("opacity", "1")
        await page.mouse.up()
        await expect(rows.first).to_have_css("background-color", "rgba(0, 0, 0, 0)")
        await page.keyboard.press("ArrowDown")
        await expect(rows.first).to_be_focused()
        await page.keyboard.press("Escape")
        await expect(preview).to_have_count(0)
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
        await expect(backdrop).to_have_css("opacity", "1")
        await page.wait_for_timeout(600)
        reopened = await preview.bounding_box()
        reverse = await page.evaluate("previewFrames")
        for axis in ("x", "y"):
            assert abs(first[axis] - end[axis]) <= 1, (first, end)
            assert abs(reopened[axis] - end[axis]) <= 1, (reopened, end)
        assert reverse and abs(reverse[-1]["x"] - reopened["x"]) < 3, (reverse, reopened)
        assert reverse[-1]["blur"] != "none" and reverse[-1]["dim"] == 1
        await page.mouse.click(18, 95)
        await expect(preview).to_have_count(0)
        await expect(backdrop).to_have_count(0)
    if touch and not reduced:
        # Do not lift between long press and selecting an action.
        async def finger(kind, x=0, y=0):
            await session.send("Input.dispatchTouchEvent", {
                "type": kind, "touchPoints": [] if kind == "touchEnd" else [{"x": x, "y": y}],
            })
        await finger("touchStart", start["x"] + 40, start["y"] + 12)
        await expect(preview).to_have_css("opacity", "1")
        await page.wait_for_timeout(400)
        row = page.get_by_test_id("context-menu-actions").get_by_text("Archive note", exact=True)
        box = await row.bounding_box()
        await finger("touchMove", box["x"] + 8, box["y"] + box["height"] / 2)
        await page.wait_for_timeout(90)
        await finger("touchEnd")
        await expect(page.get_by_text("Archived note", exact=True)).to_be_visible()
        await expect(preview).to_have_count(0)
    await page.close()
    return dict(trigger=start, preview=end, reduced=reduced, enter=enter, leave=leave)


def check(width, result):
    for direction in ("enter", "leave"):
        frames = result[direction]
        center = result["trigger"]["y"] + result["trigger"]["height"] / 2
        if result["reduced"]:
            assert all(f["blur"] == "none" for f in frames), (width, "unexpected blur")
            assert all(abs(f["triggerCenterY"] - center) < 1 for f in frames)
            assert all(f["opacity"] == 1 and abs(f["width"] - result["preview"]["width"]) < 1 for f in frames), (width, direction, "unexpected motion")
            continue
        if direction == "enter":
            # Ignore the transparent measurement pass. The first expanding
            # frame must already be fading in the filtered background.
            moving = next(f for f in frames if f["width"] > result["trigger"]["width"] + 1)
            assert moving["blur"] != "none" and moving["dim"] > 0, (width, moving)
            assert any(0 < f["dim"] < 1 and f["blur"] != "none" for f in frames)
        assert all(f["same"] for f in frames), (width, direction, "card remounted")
        if direction == "leave":
            frames = frames[::-1]
        card = result["preview"]
        lift = center - (card["y"] + card["height"] / 2)
        offsets = [center - (f["y"] + f["height"] / 2) for f in frames]
        assert lift > 0 and abs(offsets[0]) < lift * .2 and abs(offsets[-1] - lift) < 2
        assert any(.2 * lift < d < .8 * lift for d in offsets)
        assert all(-2 <= d <= lift + 2 for d in offsets), (direction, offsets)
        assert frames[-1]["triggerOpacity"] == 0, (width, direction, "duplicate trigger")
        # The original anchor stays put. Its overlay copy rides the card's
        # top edge and crossfades without stretching its text.
        assert all(abs(f["triggerCenterY"] - center) < 1 for f in frames)
        fading = [f for f in frames if 0 < f["faceOpacity"] < 1]
        assert fading and all(f["triggerOpacity"] == 0 for f in fading)
        assert all(abs(f["faceY"] - f["y"]) < 3 for f in fading)
        for axis in ("width", "height"):
            assert all(abs(f["face" + axis.title()] - result["trigger"][axis]) < 2
                       for f in fading), (width, direction, axis, "stretched trigger")
        assert frames[-1]["faceOpacity"] == 0
        assert min(f["menuWidth"] for f in frames) < frames[-1]["menuWidth"] * .8
        assert abs(frames[0]["menuY"] - frames[-1]["menuY"]) > 10
        assert any(len(f["rows"]) == 2 and f["rows"][0] > f["rows"][1]
                   for f in frames), (width, direction, "rows not staggered")
        for axis in ("width", "height", "y"):
            low = result["trigger"][axis]
            high = result["preview"][axis]
            progress = [(frame[axis] - low) / (high - low) for frame in frames]
            assert progress and progress[0] < .2 and progress[-1] > .8, (width, direction, axis, progress)
            assert len({round(t, 2) for t in progress if .05 < t < .95}) >= 3, (width, direction, axis, progress)
        assert any(f["content"] and .1 < f["opacity"] < .9 for f in frames), (width, direction, "no crossfade")


async def check_pointer_menu(browser, origin):
    # A menu without a preview should still follow the right-click position.
    page = await browser.new_page(viewport={"width": 1280, "height": 900})
    await page.goto(f"{origin}/docs/components/context-menu")
    trigger = page.get_by_test_id("context-menu-demo")
    await trigger.evaluate("node => node.scrollIntoView({block: 'center'})")
    await page.wait_for_timeout(500)
    width = (await trigger.bounding_box())["width"]
    item = page.get_by_role("menuitem", name="More Tools")
    positions = []
    for x in (16, width - 16):
        await trigger.click(button="right", position={"x": x, "y": 32})
        await expect(item).to_be_visible()
        await page.wait_for_timeout(400)
        await expect(page.get_by_test_id("context-menu-preview-layer")).to_have_count(0)
        positions.append((await item.bounding_box())["x"])
        await page.keyboard.press("Escape")
        await expect(item).to_have_count(0)
    assert abs(positions[1] - positions[0] - (width - 32)) < 2, positions
    await page.close()


EDGES = ("top", "bottom", "left", "right", "top-left", "top-right", "bottom-left", "bottom-right")


async def capture_edge(page, origin, edge, touch):
    await page.goto(f"{origin}/docs/components/context-menu?fixture=preview-{edge}")
    trigger = page.get_by_test_id("note-trigger")
    card = page.get_by_test_id("note-preview")
    await expect(trigger).to_be_in_viewport()
    await page.wait_for_timeout(350)
    start = await trigger.bounding_box()
    await page.evaluate(RECORD)
    if touch:
        session = await page.context.new_cdp_session(page)
        await session.send("Input.dispatchTouchEvent", {
            "type": "touchStart", "touchPoints": [{"x": start["x"] + 40, "y": start["y"] + 12}],
        })
        await page.wait_for_timeout(600)
        await session.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        await session.detach()
    else:
        await trigger.click(button="right", position={"x": 40, "y": 12})
    await expect(card).to_be_visible()
    await page.wait_for_timeout(750)
    result = dict(trigger=start, preview=await card.bounding_box(),
                  menu=await page.get_by_test_id("context-menu-actions").bounding_box(),
                  enter=await page.evaluate("previewFrames"))
    await page.evaluate(RECORD)
    if touch:
        await page.touchscreen.tap(8, 100)
    else:
        await page.keyboard.press("Escape")
    await expect(card).to_have_count(0)
    await expect(trigger).to_have_css("opacity", "1")
    await page.wait_for_timeout(350)
    result.update(leave=await page.evaluate("previewFrames"), restored=await trigger.bounding_box())
    return result


def check_edge(width, height, edge, result):
    start, card, menu = (result[k] for k in ("trigger", "preview", "menu"))
    stack = menu["y"] + menu["height"] - card["y"]
    assert menu["y"] >= card["y"] + card["height"]
    for axis, size, limit, low, high, extent in (
        ("x", "width", width, "left", "right", card["width"]),
        ("y", "height", height, "top", "bottom", stack),
    ):
        available = limit - start[size]
        expected = 0 if low in edge else available if high in edge else available / 2
        assert abs(start[axis] - expected) <= 1, (width, edge, start)
        assert abs(result["restored"][axis] - start[axis]) <= 1, (edge, result["restored"])
        preferred = start[axis] + (start[size] - extent) / 2
        assert abs(card[axis] - max(24, min(preferred, limit - extent - 24))) <= 1, (edge, card)
        for node in (card, menu):
            assert 23 <= node[axis] <= limit - node[size] - 23, (edge, node)
    for direction in ("enter", "leave"):
        frames = result[direction]
        assert frames and all(f["same"] for f in frames), (edge, direction)
        source = frames[0] if direction == "enter" else frames[-1]
        for key in ("x", "y", "width", "height"):
            assert abs(source[key] - start[key]) < 3, (edge, direction, key, source[key], start[key])
        for f in frames:
            assert f["x"] >= -1 and f["y"] >= -1, (edge, direction, f)
            assert f["x"] + f["width"] <= width + 1 and f["y"] + f["height"] <= height + 1, (edge, direction, f)
            if f["menuOpacity"] > 0:
                assert f["menuX"] >= -1 and f["menuY"] >= -1, (edge, direction, f)
                assert f["menuX"] + f["menuWidth"] <= width + 1, (edge, direction, f)
                assert f["menuY"] + f["menuHeight"] <= height + 1, (edge, direction, f)
        assert any(start["width"] + 1 < f["width"] < card["width"] - 1 for f in frames), (edge, direction)


async def run(url, args):
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(executable_path=args.chromium)
        results = {}
        for width, height, reduced in [(1280, 900, False), (390, 844, False), (320, 568, True)]:
            results[width] = await capture(browser, url, width, height, reduced)
        await check_pointer_menu(browser, url)
        if args.edges:
            corners = ("top-left", "bottom-right")
            for width, height, touch, positions in (
                (1280, 900, False, EDGES), (390, 844, True, EDGES),
                (320, 568, True, corners), (844, 390, True, corners),
            ):
                page = await browser.new_page(viewport={"width": width, "height": height},
                                              is_mobile=touch, has_touch=touch)
                cases = results.setdefault("edges", {})[width] = {}
                for edge in positions:
                    cases[edge] = await capture_edge(page, url, edge, touch)
                    check_edge(width, height, edge, cases[edge])
                await page.close()
        await browser.close()
    args.output.write_text(json.dumps(results, indent=2))
    for width, result in results.items():
        if width != "edges":
            check(width, result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, default=Path("dist/nsh-foundation"))
    parser.add_argument("--chromium")
    parser.add_argument("--edges", action="store_true", help="Also test all four edges and corners")
    parser.add_argument("--output", type=Path, required=True)
    options = parser.parse_args()
    with serve(options.site.resolve()) as origin:
        asyncio.run(run(origin, options))
