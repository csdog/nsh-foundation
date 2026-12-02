"""Capture deterministic Web motion checkpoints from the docs gallery."""

import argparse
import asyncio
import json
import os
from pathlib import Path
from time import monotonic

from playwright.async_api import async_playwright

from animation import WEB_CASES, component_list, selected_cases
from report import write_report
from run import DESKTOP, FIXED_TIME, HERE, PHONE, ROOT, revision, serve

COMPONENTS = ("drawer", "switch", "carousel", "sheet")
CAROUSEL_SETTLE_MS = 750


async def press(target):
    # Mouse input still reaches NSH with requestAnimationFrame paused.
    box = await target.bounding_box()
    await target.page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)


async def drawer(page, capture, reduced):
    trigger = page.get_by_test_id("delivery-trigger")
    panel = page.get_by_test_id("drawer-panel")
    await trigger.scroll_into_view_if_needed()
    await page.clock.pause_at(await page.evaluate("Date.now()") + 40)
    await capture("before", 0, {"open": await trigger.get_attribute("aria-expanded")})
    await press(trigger)
    await page.clock.run_for(16)
    start = (await panel.bounding_box())["x"]
    await capture("opening-first", 16, {"x": start})
    await page.clock.run_for(96)
    middle = (await panel.bounding_box())["x"]
    await capture("opening-middle", 112, {"x": middle})
    if reduced:
        if abs(start - middle) > 1 or middle >= DESKTOP[0] - 32:
            raise AssertionError("Reduced motion must open without a slide")
    elif not DESKTOP[0] - 384 < middle < start:
        raise AssertionError("Drawer must move inward from the right edge")
    await page.keyboard.press("Escape")
    await page.clock.run_for(64)
    closing = (await panel.bounding_box())["x"] if await panel.count() else None
    await capture("reversing", 176, {"x": closing})
    if not reduced and (closing is None or not middle < closing):
        raise AssertionError("Closing during entry must reverse the panel's position")
    await page.clock.run_for(520)
    await capture("closed", 696, {"panels": await panel.count()})
    if await panel.count():
        raise AssertionError("The closing panel must unmount")
    await press(trigger)
    await page.clock.run_for(560)
    final = (await panel.bounding_box())["x"]
    await capture("settled-open", 1256, {"x": final})
    if abs(final - (DESKTOP[0] - 392)) > 1:
        raise AssertionError(f"Drawer settled at the wrong edge: {final}")
    return None


async def switch(page, capture, reduced):
    control = page.get_by_role("switch", name="Notifications", exact=True).first
    await control.scroll_into_view_if_needed()
    await page.clock.pause_at(await page.evaluate("Date.now()") + 40)
    cdp = await page.context.new_cdp_session(page)
    await cdp.send("Animation.setPlaybackRate", {"playbackRate": 0})

    async def sample(phase, ms):
        values = await control.evaluate("""(node, ms) => {
            const animations = node.getAnimations({subtree: true});
            for (const animation of animations) {
                animation.pause();
                animation.currentTime = Math.min(ms, animation.effect.getTiming().duration);
            }
            const thumb = node.querySelector('[data-testid="switch-thumb"]');
            return {color: getComputedStyle(node).backgroundColor,
                x: thumb.getBoundingClientRect().x, checked: node.getAttribute('aria-checked'),
                transitions: animations.length};
        }""", ms)
        await capture(phase, ms, values)
        return values

    off = await sample("off", 0)
    await press(control)
    await page.clock.run_for(32)
    if reduced:
        on = await sample("on", 0)
        if on["checked"] != "true" or on["x"] <= off["x"] or on["transitions"]:
            raise AssertionError("Reduced motion must toggle without CSS transitions")
        return None
    first = await sample("on-first", 0)
    middle = await sample("on-middle", 48)
    if first["checked"] != "true" or middle["color"] == off["color"] or middle["x"] <= off["x"]:
        raise AssertionError("The switch track and thumb must interpolate toward on")
    await press(control)
    await page.clock.run_for(32)
    reverse = await sample("reverse-first", 0)
    returning = await sample("reverse-middle", 24)
    final = await sample("settled-off", 150)
    if reverse["checked"] != "false" or abs(reverse["x"] - middle["x"]) > 1:
        raise AssertionError("A rapid second toggle must reverse from the current position")
    if not off["x"] < returning["x"] < reverse["x"] or final["color"] != off["color"] or abs(final["x"] - off["x"]) > 1:
        raise AssertionError("The switch must interpolate back to its original state")
    await press(control)
    await page.clock.run_for(32)
    on = await sample("settled-on", 150)
    if not middle["x"] < on["x"] or on["color"] in (middle["color"], off["color"]):
        raise AssertionError("The intermediate switch sample must differ from both endpoints")
    return None


async def wait_for_carousel_slide(page, slide, x):
    await page.wait_for_function("""({ slide, x }) => {
        const node = document.querySelector(`[aria-label="Featured places"] [aria-label="${slide}"]`);
        if (!node || Math.abs(node.getBoundingClientRect().x - x) >= 2) {
            delete window.nshCarouselStableSince;
            return false;
        }
        const now = performance.now();
        window.nshCarouselStableSince ??= now;
        return now - window.nshCarouselStableSince >= 50;
    }""", arg={"slide": slide, "x": x}, timeout=CAROUSEL_SETTLE_MS)


async def carousel(page, capture, reduced):
    region = page.get_by_role("region", name="Featured places")
    first = region.get_by_role("group", name="Slide 1 of 3", exact=True)
    second = region.get_by_role("group", name="Slide 2 of 3", exact=True)
    await first.scroll_into_view_if_needed()
    start = await first.bounding_box()
    x, y = start["x"] + start["width"] / 2, start["y"] + start["height"] / 2
    distance = start["width"] * 0.7
    cdp = await page.context.new_cdp_session(page)
    await capture("before", None, {"x": start["x"]})
    await cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
    for step in range(1, 11):
        await cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x - step * distance / 10, "y": y}]})
        if step == 5:
            await page.evaluate("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
            early = (await first.bounding_box())["x"]
            await capture("held-first", None, {"x": early})
    await page.evaluate("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
    held = (await first.bounding_box())["x"]
    await capture("held-later", None, {"x": held})
    released_at = monotonic()
    await cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    await wait_for_carousel_slide(page, "Slide 2 of 3", start["x"])
    release_to_settle_ms = round((monotonic() - released_at) * 1000)
    await capture("settled", None, {"x": (await second.bounding_box())["x"],
                                   "release_to_settle_ms": release_to_settle_ms})
    if release_to_settle_ms > CAROUSEL_SETTLE_MS:
        raise AssertionError(f"Carousel took {release_to_settle_ms} ms to settle after release")
    if not (start["x"] - early >= 4 and early - held >= 4):
        raise AssertionError(f"Carousel must follow the finger before release: {start['x']}, {early}, {held}")

    previous = region.get_by_role("button", name="Previous slide")
    await page.evaluate("delete window.nshCarouselStableSince")
    await press(previous)
    await wait_for_carousel_slide(page, "Slide 1 of 3", start["x"])
    await page.evaluate("""() => {
        delete window.nshCarouselStableSince;
        document.addEventListener("touchcancel", event => {
            window.nshCarouselTouchCancelled = event.isTrusted;
        }, { capture: true, once: true });
    }""")
    await cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
    # Move the native touch viewport less than half a slide before cancelling it.
    for delta in (12, 24, 36, 48):
        await cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x - delta, "y": y}]})
    await page.evaluate("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
    moved = (await first.bounding_box())["x"]
    await cdp.send("Input.dispatchTouchEvent", {"type": "touchCancel", "touchPoints": []})
    if start["x"] - moved < 4 or not await page.evaluate("window.nshCarouselTouchCancelled === true"):
        raise AssertionError("Carousel cancellation did not reach Chromium during an active swipe")
    await wait_for_carousel_slide(page, "Slide 1 of 3", start["x"])
    if not await previous.is_disabled():
        raise AssertionError("A cancelled Carousel swipe changed the selected slide")
    return None


async def sheet_values(panel, overlay):
    values = {"panels": await panel.count()}
    if values["panels"]:
        box = await panel.bounding_box()
        values.update(x=box["x"], right=box["x"] + box["width"],
                      panel_opacity=float(await panel.evaluate("node => getComputedStyle(node).opacity")),
                      overlay_opacity=float(await overlay.evaluate("node => getComputedStyle(node).opacity")))
    return values


async def sheet(page, capture, reduced):
    trigger = page.get_by_test_id("sheet-profile-trigger").first
    panel = page.get_by_test_id("sheet-panel")
    overlay = page.get_by_test_id("sheet-overlay")
    await trigger.scroll_into_view_if_needed()
    await page.clock.pause_at(await page.evaluate("Date.now()") + 40)
    elapsed = 0

    async def sample(phase, delta=0):
        nonlocal elapsed
        if delta:
            await page.clock.run_for(delta)
            elapsed += delta
        values = await sheet_values(panel, overlay)
        await capture(phase, elapsed, values)
        return values

    await sample("before")
    await press(trigger)
    first = await sample("open" if reduced else "opening-first", 32)
    if reduced:
        if abs(first["right"] - DESKTOP[0]) > 1 or min(first["panel_opacity"], first["overlay_opacity"]) < 0.99:
            raise AssertionError("Reduced motion must show the sheet without sliding or fading")
        await page.keyboard.press("Escape")
        if (await sample("settled", 32))["panels"]:
            raise AssertionError("Reduced motion must close the sheet without a slide")
        return
    middle = await sample("opening-middle", 64)
    opened = await sample("open", 224)
    if not opened["x"] + 1 < middle["x"] < first["x"] - 1 or abs(opened["right"] - DESKTOP[0]) > 1:
        raise AssertionError(f"Sheet must slide inward and settle at the right edge: {first}, {middle}, {opened}")
    if not (0 <= first["panel_opacity"] < middle["panel_opacity"] < opened["panel_opacity"]
            and 0 <= first["overlay_opacity"] < middle["overlay_opacity"] <= opened["overlay_opacity"]
            and min(opened["panel_opacity"], opened["overlay_opacity"]) >= 0.99):
        raise AssertionError("Sheet and backdrop must fade in during entry")
    await page.keyboard.press("Escape")
    closing = await sample("closing", 80)
    if closing["x"] <= opened["x"] + 1 or not 0 < closing["overlay_opacity"] < opened["overlay_opacity"]:
        raise AssertionError(f"Sheet must slide outward and fade during closing: {closing}")
    if (await sample("settled", 240))["panels"]:
        raise AssertionError("The closing sheet must unmount")
    await press(trigger)
    await page.clock.run_for(96)
    elapsed += 96
    interrupted = (await panel.bounding_box())["x"]
    await page.keyboard.press("Escape")
    reversing = await sample("reversing", 80)
    if reversing["x"] <= interrupted + 1:
        raise AssertionError("Closing during entry must reverse the sheet's movement")
    await page.clock.run_for(240)
    if await panel.count():
        raise AssertionError("The interrupted sheet must unmount")


async def verify_sheet_lifecycle(page, reduced, measurements):
    trigger = page.get_by_test_id("sheet-profile-trigger").first
    panel = page.get_by_test_id("sheet-panel")
    overlay = page.get_by_test_id("sheet-overlay")

    async def record(phase):
        samples = measurements[phase] = []
        previous = 0
        for ms in (32,) if reduced else (32, *range(96, 273, 16)):
            await page.clock.run_for(ms - previous)
            samples.append({"ms": ms, **await sheet_values(panel, overlay)})
            previous = ms
        return samples

    def panel_open(sample):
        return (sample["panels"] == 1 and abs(sample["right"] - DESKTOP[0]) <= 1
                and sample["panel_opacity"] == 1)

    def fully_open(sample):
        return panel_open(sample) and sample["overlay_opacity"] == 1

    def panel_hidden(sample):
        return not sample["panels"] or sample["panel_opacity"] == 0

    await press(trigger)
    opening = await record("opening")
    if not fully_open(opening[-1]):
        raise AssertionError("Sheet opening did not reach the opaque right-edge endpoint")
    opened = opening[-1]

    # Click the real backdrop outside the panel.
    backdrop = await overlay.bounding_box()
    if not backdrop or backdrop["x"] >= opened["x"]:
        raise AssertionError("No visible backdrop beside the Sheet panel")
    await page.mouse.click((backdrop["x"] + opened["x"]) / 2, backdrop["y"] + backdrop["height"] / 2)
    closing = await record("backdrop_closing")
    if closing[-1]["panels"] or await overlay.count():
        raise AssertionError("Backdrop dismissal must unmount the Sheet and its overlay")

    if not reduced:
        # Window sizes account for the next animation frame after input and
        # endpoint sampling. The 150 ms backdrop must finish before the 200 ms panel.
        for phase, samples, opacity, panel_finished in (
            ("opening", opening, 1, panel_open), ("closing", closing, 0, panel_hidden),
        ):
            backdrop_ms = next((s["ms"] for s in samples if s.get("overlay_opacity") == opacity), None)
            panel_ms = next((s["ms"] for s in samples if panel_finished(s)), None)
            measurements[f"{phase}_endpoints_ms"] = {"backdrop": backdrop_ms, "panel": panel_ms}
            if (backdrop_ms is None or panel_ms is None or not 144 <= backdrop_ms <= 192
                    or not 192 <= panel_ms <= 272 or backdrop_ms >= panel_ms):
                raise AssertionError(f"Unexpected Sheet {phase} endpoints: backdrop={backdrop_ms}, panel={panel_ms}")
        if not any(s["panels"] and s["x"] > opened["x"] + 1 and 0 < s["panel_opacity"] < 1 for s in closing):
            raise AssertionError("Backdrop dismissal must slide and fade the Sheet panel")

    await page.clock.run_for(32)
    measurements["focus_restored"] = await trigger.evaluate("(node) => node === document.activeElement")
    if not measurements["focus_restored"]:
        raise AssertionError("Backdrop dismissal must return focus to the Sheet trigger")
    await page.keyboard.press("Enter")
    await page.clock.run_for(32 if reduced else 272)
    measurements["keyboard_reopened"] = await sheet_values(panel, overlay)
    if not fully_open(measurements["keyboard_reopened"]):
        raise AssertionError("Enter on the restored trigger must reopen one Sheet at its right-edge endpoint")


async def run(args):
    rows = []
    sheet_measurements = {}
    requested = set(selected_cases(WEB_CASES, args.case))
    async with async_playwright() as playwright:
        with serve(args.site.resolve()) as origin:
            browser = await playwright.chromium.launch(env={**os.environ, "FONTCONFIG_FILE": str(HERE / "fonts.conf")})
            for component in COMPONENTS:
                for reduced in ((False,) if component == "carousel" else (False, True)):
                    name = f"{component}-{'reduced' if reduced else 'normal'}"
                    if name not in requested:
                        continue
                    dimensions = PHONE if component == "carousel" else DESKTOP
                    page = await browser.new_page(viewport=dict(zip(("width", "height"), dimensions)),
                        has_touch=component == "carousel", locale="en-US", timezone_id="UTC",
                        reduced_motion="reduce" if reduced else "no-preference")
                    page.set_default_timeout(7000)
                    profile = "phone" if component == "carousel" else "desktop"
                    folder = args.output / name
                    folder.mkdir(parents=True, exist_ok=True)
                    samples = []

                    async def capture(phase, ms, values):
                        path = folder / f"{phase}.png"
                        await page.screenshot(path=path, caret="hide")
                        samples.append({"phase": phase, "ms": ms, **values,
                                        "image": path.relative_to(args.output).as_posix()})

                    status, detail = "passed", "动画断言通过"
                    try:
                        await page.clock.install(time=FIXED_TIME)
                        await page.goto(f"{origin}/docs/components/{component}")
                        await page.get_by_test_id(f"{component}-docs-scroll").wait_for()
                        await page.evaluate("document.fonts.ready")
                        pending = await SCENARIOS[component](page, capture, reduced)
                        if component == "sheet":
                            sheet_measurements[name] = {}
                            await verify_sheet_lifecycle(page, reduced, sheet_measurements[name])
                        if pending:
                            status, detail = "pending", pending
                    except Exception as error:
                        status, detail = "failed", str(error)
                    finally:
                        await page.close()
                    for sample in samples or [{}]:
                        phase = sample.get("phase", "capture")
                        rows.append({"name": f"{name}-{phase}", "case": f"{component}/motion/{phase}",
                                     "profile": profile, "platform": "web", "theme": "light",
                                     "status": status, "detail": detail, "motion": name, "sample": sample,
                                     "files": {"actual": sample["image"]} if sample else {}})
                    print(f"{name}: {status} · {detail}", flush=True)
            renderer = browser.version
            await browser.close()
    return write_report(args.output, {"platform": "web", "mode": "motion", "checkout": revision(ROOT),
        "baseline": "逐帧行为断言", "shadcn": "—", "renderer": renderer, "build": "",
        **({"sheet_measurements": sheet_measurements} if sheet_measurements else {})}, rows, [])


SCENARIOS = {"drawer": drawer, "switch": switch, "carousel": carousel, "sheet": sheet}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, default=ROOT / "dist/nsh-foundation")
    parser.add_argument("--output", type=Path, default=ROOT / "target/ui-motion/web")
    parser.add_argument("--case", action="extend",
                        type=lambda value: component_list(value, (*COMPONENTS, *WEB_CASES)))
    return asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
