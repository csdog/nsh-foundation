"""Capture and compare the real NSH gallery on Web and native hosts."""

import argparse
import asyncio
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from fnmatch import fnmatch
from functools import partial
from hashlib import sha256
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from itertools import groupby
import json
from math import ceil, isfinite
import os
from pathlib import Path
import platform as host
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory, mkdtemp
import tarfile
from threading import Thread
import traceback
from xml.etree import ElementTree

from PIL import Image, ImageChops, ImageDraw, ImageFont
from playwright.async_api import async_playwright, expect
from android_launcher_prebuild import managed_launch_arguments
from baseline_layout import BASELINE_REMOTE, static_baseline_paths
from card_clip_proof import require_card_original_frame
from collapsible_clip_trace import require_original_frame_regions
from combobox_clip_trace import require_original_frame as require_combobox_original_frame
from ios_combobox_caret import SAMPLE_DELAYS_MS, sample_paths as ios_combobox_sample_paths, select_original_sample
from windows_input_caret import SAMPLE_DELAYS_MS as WINDOWS_INPUT_DELAYS, empty_caret, select_focus_samples
from report import write_report
from trace_clip_proof import require_original_frame as require_trace_original_frame

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
GOLDENS = ROOT / "apps/docs/tests/baselines"
OUTPUT = ROOT / "target/ui-baseline"
PLAN = json.loads((HERE / "plan.json").read_text(encoding="utf-8"))
PLATFORMS = tuple(PLAN["platforms"])
DESKTOP = (1280, 900)
# A 1024×720 work area at 96 DPI leaves this client size on the Windows
# runner. Request it directly so larger displays produce the same layout.
WINDOWS_CLIENT = (1022, 688)
# Pinned hosted shadcn examples in each component’s coverage.json.
WEB_FIXTURE = (720, 520)
# These components switch to a mobile sheet below 768 CSS pixels.
DESKTOP_FIXTURES = {"sidebar": (800, 560), "drawer": (800, 680)}
PHONE = (390, 844)
FIXED_TIME = datetime(2026, 5, 12, 12, tzinfo=timezone.utc)


@dataclass(frozen=True)
class Case:
    name: str
    path: str
    label: str
    ready: str
    state: str = ""
    full_page: bool = False
    variant: str = "default"
    preview: str = ""
    required: bool = True
    reference_state: str = ""

    @property
    def component(self):
        if self.path == "/blocks/relay":
            return "blocks"
        return self.path.rsplit("/", 1)[1]

    @property
    def screenshot_state(self):
        return self.reference_state or self.state.removeprefix(f"{self.component}-") or "initial"


def cases():
    routes = (ROOT / "apps/docs/src/docs_routes.in").read_text(encoding="utf-8")
    components = [
        Case(path.rsplit("/", 1)[1], path, label, ready)
        for label, path, ready in re.findall(
            r'DocsPage::\w+,\s+"([^"]+)",\s+"(/docs/components/[^"]+)",\s+"([^"]+)"', routes
        )
    ]
    if not components:
        raise ValueError("No component routes found")
    components.append(Case("drawer", "/docs/components/drawer", "Drawer", "drawer-docs-scroll"))
    for name, state in (("drawer", "drawer-open"), ("switch", "switch-on"), ("carousel", "carousel-next")):
        route = next(case for case in components if case.name == name)
        components.append(Case(state, route.path, route.label, route.ready, state,
                               preview="Switch demo" if state == "switch-on" else ""))
    return sorted(components + [
        Case("blocks", "/blocks/relay", "", "blocks-chat", full_page=True),
        Case("create", "/create", "", "create-scroll", full_page=True),
        Case("installation", "/docs/installation", "", "installation-scroll", full_page=True),
    ], key=lambda case: case.name)


class LocalGallery(SimpleHTTPRequestHandler):
    def translate_path(self, path):
        candidate = Path(super().translate_path(path))
        html = candidate.with_suffix(".html")
        return str(html if not candidate.is_file() and html.is_file() else candidate)

    def log_message(self, *_):
        pass


@contextmanager
def serve(site):
    if not (site / "index.html").is_file():
        raise ValueError(f"Build the gallery with scripts/docs-web.sh first: {site}")
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(LocalGallery, directory=site)) as server:
        worker = Thread(target=server.serve_forever)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            worker.join()


async def wait_for_button_translation(node, offset):
    frame = await node.owner_frame()
    if frame is None:
        raise AssertionError("Button frame detached")
    await frame.wait_for_function("""({ node, offset }) => {
        const transform = getComputedStyle(node).transform;
        const translated = transform === "none" ? 0 : new DOMMatrixReadOnly(transform).m42;
        return Math.abs(translated - offset) <= 0.125;
    }""", arg={"node": node, "offset": offset})


async def check_button_press(page, button, feedback, *, touch, disabled=False, while_held=None):
    if disabled:
        await expect(button).to_be_disabled()
    else:
        await expect(button).to_be_enabled()
    if feedback is not None:
        await expect(feedback).not_to_be_visible()
    await button.scroll_into_view_if_needed()
    bounds = await button.bounding_box()
    if bounds is None:
        raise AssertionError("The Button must be visible")
    node = await button.element_handle()
    await wait_for_button_translation(node, 0)
    x, y = bounds["x"] + bounds["width"] / 2, bounds["y"] + bounds["height"] / 2
    cdp = await page.context.new_cdp_session(page) if touch else None
    if cdp:
        await cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
    else:
        await page.mouse.move(x, y)
        await page.mouse.down()
    try:
        offset = 0 if disabled else 1
        await page.evaluate("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
        await wait_for_button_translation(node, offset)
        held = await button.bounding_box()
        if held is None or abs(held["y"] - bounds["y"] - offset) > 0.125:
            raise AssertionError(f"A held Button must move by {offset} CSS pixels: {bounds}, {held}")
        if feedback is not None:
            await expect(feedback).not_to_be_visible()
        if while_held is not None:
            await while_held()
    finally:
        if cdp:
            await cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
            await cdp.detach()
        else:
            await page.mouse.up()
    if feedback is not None:
        if disabled:
            await page.evaluate("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
            await expect(feedback).not_to_be_visible()
        else:
            await expect(feedback).to_be_visible()
    await wait_for_button_translation(node, 0)


async def check_button_link(page, *, touch):
    card = page.get_by_role("region", name="As Link", exact=True)
    link = card.get_by_role("link", name="Login", exact=True)
    probe = await page.evaluate_handle("""() => {
        const calls = [];
        const original = window.open;
        window.open = (url, target) => {
            calls.push([url, target]);
            return null;
        };
        return { calls, restore: () => { window.open = original; } };
    }""")

    async def check_held():
        if await probe.evaluate("probe => probe.calls.length"):
            raise AssertionError("The Login link opened before pointer release")

    try:
        await check_button_press(page, link, None, touch=touch, while_held=check_held)
        await page.wait_for_function("probe => probe.calls.length > 0", arg=probe)
        calls = await probe.evaluate("probe => probe.calls")
        href = "https://ui.shadcn.com/docs/components/base/button#as-link"
        if calls != [[href, "_blank"]]:
            raise AssertionError(f"The Login link must open its documented URL once: {calls}")
    finally:
        await probe.evaluate("probe => probe.restore()")
        await probe.dispose()


async def web_case(page, origin, case, theme, destination, *, touch=False):
    component = not case.full_page
    desktop = DESKTOP_FIXTURES.get(case.component, WEB_FIXTURE)
    width, height = PHONE if touch else (desktop if component else DESKTOP)
    viewport = {"width": width, "height": height}
    if page.viewport_size != viewport:
        await page.set_viewport_size(viewport)
    url = origin + case.path
    if component:
        name = re.sub("[^a-z0-9]", "", case.preview.lower()) or "first"
        url += f"?fixture={name}&theme={theme}"
    response = await page.goto(url, wait_until="load")
    if response is None or not response.ok:
        raise RuntimeError(f"Could not load {url}: {response}")
    card = page.get_by_test_id("component-fixture" if component else case.ready)
    await card.wait_for()
    if component:
        await expect(page.get_by_test_id("docs-header")).to_have_count(0)
        if case.preview:
            await expect(card).to_have_accessible_name(case.preview)
    if theme == "dark":
        if not component:
            if case.name == "blocks":
                await page.get_by_role("button", name="Chat options", exact=True).click()
            await page.get_by_role("button", name="Theme", exact=True).click()
        await page.locator(".nsh-scheme-dark").first.wait_for(state="attached")

    async def activate(control):
        if touch:
            await control.tap()
        else:
            await control.click()

    async def disclosure(region, label, content, initially_open, expanded):
        trigger = region.get_by_role("button", name=label, exact=True)
        await expect(trigger).to_have_attribute("aria-expanded", str(initially_open).lower())
        await activate(trigger)
        if initially_open == expanded:
            await expect(trigger).to_have_attribute("aria-expanded", str(not initially_open).lower())
            await activate(trigger)
        await expect(trigger).to_have_attribute("aria-expanded", str(expanded).lower())
        await (expect(content).to_be_visible() if expanded else expect(content).to_be_hidden())

    if case.state == "drawer-open":
        await card.get_by_role("button", name="Open Drawer", exact=True).click()
        await page.get_by_role("dialog", name="Pick a delivery time").wait_for()
    elif case.state == "switch-on":
        toggle = card.get_by_role("switch", name="Airplane Mode", exact=True)
        await toggle.click()
        await expect(toggle).to_have_attribute("aria-checked", "true")
    elif case.state == "carousel-next":
        await card.get_by_role("button", name="Next slide").click()
        await card.get_by_role("group", name="Slide 2 of 3", exact=True).wait_for()
    elif case.state.startswith("carousel-vertical-"):
        previous = card.get_by_role("button", name="Previous slide", exact=True)
        next_slide = card.get_by_role("button", name="Next slide", exact=True)
        await expect(previous).to_be_disabled()
        if case.state != "carousel-vertical-first":
            first_slide = card.get_by_role("group", name="Slide 1 of 5", exact=True)
            first = await first_slide.element_handle()
            anchor = await previous.element_handle()
            start = await first.evaluate("(node, anchor) => node.getBoundingClientRect().y - anchor.getBoundingClientRect().y", anchor)
            await activate(next_slide)
            await expect(previous).to_be_enabled()
            await page.wait_for_function(
                "({first, anchor, start}) => first.getBoundingClientRect().y - anchor.getBoundingClientRect().y < start - 4",
                arg={"first": first, "anchor": anchor, "start": start},
            )
            if case.state == "carousel-vertical-previous":
                await activate(previous)
                await expect(previous).to_be_disabled()
                await page.wait_for_function(
                    "({first, anchor, start}) => Math.abs(first.getBoundingClientRect().y - anchor.getBoundingClientRect().y - start) < 2",
                    arg={"first": first, "anchor": anchor, "start": start},
                )
        await expect(next_slide).to_be_enabled()
        # The baseline records the slide and arrow states without the click's
        # transient hover and focus styles.
        await page.mouse.move(0, 0)
        await card.evaluate("(panel) => { if (panel.contains(document.activeElement)) document.activeElement.blur(); }")
    elif case.state in ("date-picker-open", "date-picker-next-month"):
        await card.scroll_into_view_if_needed()
        await activate(card.get_by_role("button", name="Pick a date", exact=True))
        overlay = page.get_by_role("dialog", name="Calendar", exact=True)
        await expect(overlay).to_be_visible()
        initial = FIXED_TIME.replace(day=15)
        initial_day = overlay.get_by_role("button", name=initial.date().isoformat(), exact=True)
        await expect(initial_day).to_be_visible()
        if case.state == "date-picker-next-month":
            following = initial.replace(year=initial.year + (initial.month == 12),
                                        month=initial.month % 12 + 1)
            await activate(overlay.get_by_role("button", name="Next month", exact=True))
            await expect(overlay.get_by_role("button", name=following.date().isoformat(), exact=True)).to_be_visible()
            await expect(initial_day).to_be_hidden()
    elif case.state in ("accordion-expanded", "accordion-collapsed"):
        await disclosure(card, "What are your shipping options?",
                         card.get_by_text("We offer standard", exact=False),
                         True, case.state == "accordion-expanded")
    elif case.state.startswith("collapsible-demo-"):
        await disclosure(card, "Toggle details", card.get_by_text("Shipping address", exact=True),
                         False, case.state == "collapsible-demo-expanded")
    elif case.state in ("bubble-expanded", "bubble-collapsed"):
        more = card.get_by_role("button", name="Show more", exact=True)
        less = card.get_by_role("button", name="Show less", exact=True)
        details = card.get_by_text("The dialog and drawer are fine.", exact=False)
        await expect(more).to_have_attribute("aria-expanded", "false")
        await activate(more)
        await expect(less).to_have_attribute("aria-expanded", "true")
        if case.state == "bubble-collapsed":
            await activate(less)
            await expect(more).to_have_attribute("aria-expanded", "false")
            await expect(details).to_be_hidden()
        else:
            await expect(details).to_be_visible()
    elif case.state.startswith("sidebar-group-"):
        sidebar = page.get_by_role("navigation", name="Workspace sidebar", exact=True)
        if touch:
            await activate(card.get_by_role("button", name="Toggle Sidebar", exact=True))
        else:
            sidebar = card.get_by_role("navigation", name="Workspace sidebar", exact=True)
        await disclosure(sidebar, "Playground", sidebar.get_by_text("History", exact=True),
                         True, case.state == "sidebar-group-expanded")
    elif case.state.startswith("data-table-sort-"):
        sort = card.get_by_role("button", name="Email", exact=True)
        rows = card.get_by_text(re.compile(r"^[a-z0-9]+@example\.com$"))
        initial = ["ken99", "abe45", "monserrat44", "silas22", "carmella"]
        await expect(rows).to_have_text([f"{entry}@example.com" for entry in initial])
        if case.state != "data-table-sort-initial":
            await activate(sort)
            await expect(rows).to_have_text([f"{entry}@example.com" for entry in sorted(initial)])
        if case.state == "data-table-sort-descending":
            await activate(sort)
            await expect(rows).to_have_text([f"{entry}@example.com" for entry in sorted(initial, reverse=True)])
    elif case.state == "drawer-nested":
        await page.get_by_test_id("nested-trigger").click()
        await page.get_by_role("button", name="Open Nested Drawer", exact=True).click()
        await expect(page.get_by_test_id("drawer-panel")).to_have_count(2)
    elif case.state in ("carousel-first", "carousel-last", "carousel-rtl"):
        if case.state == "carousel-last":
            next_slide = card.get_by_role("button", name="Next slide", exact=True)
            for _ in range(4):
                await next_slide.click()
            await expect(next_slide).to_be_disabled()
        else:
            label = "الشريحة السابقة" if case.state == "carousel-rtl" else "Previous slide"
            await expect(card.get_by_role("button", name=label, exact=True)).to_be_disabled()
    elif case.state == "switch-focus":
        control = card.get_by_role("switch", name="Airplane Mode", exact=True)
        await page.keyboard.press("Tab")
        await control.focus()
        await expect(control).to_be_focused()
        if not await control.evaluate("node => node.matches(':focus-visible')"):
            raise AssertionError("The switch must show keyboard focus")
    elif case.state == "switch-disabled":
        await expect(card.get_by_role("switch", name="Disabled", exact=True)).to_be_disabled()
    elif case.state == "button-activated":
        button = card.get_by_role("button", name="Save", exact=True)
        await button.click()
        await expect(card.get_by_text("Saved.", exact=True)).to_be_visible()
        await wait_for_button_translation(await button.element_handle(), 0)
    elif case.state == "button-disabled":
        await expect(card.get_by_role("button", name="Unavailable", exact=True)).to_be_disabled()
    elif case.state in ("tabs-analytics", "tabs-focused"):
        analytics = card.get_by_role("tab", name="Analytics", exact=True)
        if case.state == "tabs-analytics":
            await analytics.click()
            await expect(card.get_by_text("Page views are up 25% compared to last month.", exact=True)).to_be_visible()
        else:
            await page.keyboard.press("Tab")
            await card.get_by_role("tab", name="Overview", exact=True).focus()
            await page.keyboard.press("ArrowRight")
            await expect(analytics).to_be_focused()
            if not await analytics.evaluate("node => node.matches(':focus-visible')"):
                raise AssertionError("The Analytics tab must show keyboard focus")
            await expect(card.get_by_text("You have 12 active projects and 3 pending tasks.", exact=True)).to_be_visible()
    elif case.state == "popover-open":
        await card.get_by_role("button", name="Open popover", exact=True).click()
        await expect(page.get_by_role("dialog", name="Dimensions", exact=True)).to_be_visible()
    elif case.state == "popover-edge":
        trigger = card.get_by_role("button", name="End", exact=True)
        await trigger.click()
        popup = page.get_by_role("dialog", name="Aligned to end", exact=True)
        await expect(popup).to_be_visible()
        anchor = await trigger.bounding_box()
        panel = await popup.bounding_box()
        if panel["y"] + panel["height"] > anchor["y"] or panel["y"] < 0:
            raise AssertionError("The bottom-edge popover must flip above its trigger")
    if case.state != "button-held":
        await page.mouse.move(0, 0)
    if case.name == "progress":
        # The demo updates from 13 to 66 after a timer, even in reduced motion.
        await expect(card.get_by_role("progressbar")).to_have_attribute("aria-valuenow", "66")
    if case.name in ("installation", "code-block"):
        # The lazy syntax engine can finish after the plain-text fallback paints.
        await page.wait_for_function("""() => [...document.querySelectorAll('[aria-label=Code] span')]
            .some(node => node.textContent === "import" && node.getClientRects().length)""")
    if case.name == "create":
        # fonts.ready may resolve before a lazy preview face has been registered.
        await page.wait_for_function("""() => [...document.fonts].some(
            font => font.family === 'Foundation Preview 01' && font.status === 'loaded')""")
    await page.evaluate("""async () => {
        await document.fonts.ready;
        const images = [...document.images].filter(image => image.getBoundingClientRect().top < innerHeight);
        await Promise.allSettled(images.map(image => image.decode()));
        await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    }""")
    if case.name == "blocks":
        # Let the transient scrollbar fade after the theme menu closes.
        await page.mouse.move(0, 0)
        await page.wait_for_timeout(1500)
    options = dict(path=destination, animations="disabled", caret="hide", scale="css", timeout=20000)

    async def capture():
        if component:
            # Grow tall examples before capture. Never trim to the visible
            # article fragment or omit portals by screenshotting a child.
            box = await card.bounding_box()
            if box["height"] > height:
                await page.set_viewport_size({"width": width, "height": ceil(box["height"])})
                await page.wait_for_function("node => node.getBoundingClientRect().bottom <= innerHeight + 1",
                                             arg=await card.element_handle())
            await expect(card).to_be_in_viewport(ratio=1)
        await page.screenshot(**options)

    if case.state == "button-held":
        button = card.get_by_role("button", name="Save", exact=True)
        feedback = button.locator("xpath=..").get_by_text("Saved.", exact=True)
        await check_button_press(page, button, feedback, touch=touch, while_held=capture)
        # Exercise the code tabs separately after recording the standalone example.
        await page.goto(origin + case.path)
        if theme == "dark":
            await page.get_by_role("button", name="Theme", exact=True).click()
        card = page.get_by_role("region", name=case.preview, exact=True)
        if not touch:
            for language in ("Rust", "TSX"):
                await card.get_by_role("tab", name=language, exact=True).click()
                await card.get_by_role("button", name="Run example", exact=True).click()
                runner = card.locator('[data-testid^="tsx-example-"]') if language == "TSX" else card
                example = runner.get_by_role("button", name="Save", exact=True)
                saved = example.locator("xpath=..").get_by_text("Saved.", exact=True)
                await check_button_press(page, example, saved, touch=False)
        await check_button_link(page, touch=touch)
    else:
        await capture()
        if case.state == "button-disabled":
            button = card.get_by_role("button", name="Unavailable", exact=True)
            feedback = card.get_by_text(re.compile(r"^Pressed \d+$"))
            await check_button_press(page, button, feedback, touch=touch, disabled=True)


async def capture_web(site, captures, cache):
    if not Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf").is_file():
        raise ValueError("Install the DejaVu core and extra font packages before recording Web baselines")
    async with async_playwright() as playwright:
        with serve(site) as origin:
            async def worker(browser, profile, theme, selected):
                width, height = DESKTOP if profile == "desktop" else PHONE
                context = await browser.new_context(
                    viewport={"width": width, "height": height},
                    device_scale_factor=1,
                    has_touch=profile == "phone",
                    reduced_motion="reduce",
                    timezone_id="UTC",
                    locale="en-US",
                )

                async def local_only(route):
                    if route.request.url.startswith(origin + "/"):
                        await route.continue_()
                    else:
                        await route.abort()

                await context.route("**/*", local_only)
                page = await context.new_page()
                page.set_default_timeout(15000)
                await page.clock.set_fixed_time(FIXED_TIME)
                try:
                    for case, destination in selected:
                        try:
                            await web_case(page, origin, case, theme, destination, touch=profile == "phone")
                        except Exception as error:
                            raise RuntimeError(f"{destination.stem}: {error}") from error
                finally:
                    await context.close()
                print(f"Captured {len(selected)} Web {profile} {theme} images", flush=True)

            # Repaint the full surface on each frame. Incremental rasterization
            # varies by a few RGB levels at text, icon and shadow edges.
            browser = await playwright.chromium.launch(
                args=["--disable-lcd-text", "--font-render-hinting=none", "--disable-partial-raster"],
                env={**os.environ, "FONTCONFIG_FILE": str(HERE / "fonts.conf"), "XDG_CACHE_HOME": str(cache)},
            )
            renderer = (f"Chromium {browser.version} · DejaVu · UTC · 1×"
                        " · fixtures 720×520 (Drawer 800×680, Sidebar 800×560) / 390×844, expand for tall content")
            try:
                async with asyncio.TaskGroup() as tasks:
                    for profile, theme in sorted({(item[1], item[2]) for item in captures}):
                        selected = [(case, path) for case, p, t, path in captures if (p, t) == (profile, theme)]
                        tasks.create_task(worker(browser, profile, theme, selected))
            finally:
                await browser.close()
            return renderer + " · partial raster disabled"



@contextmanager
def steady_windows_caret():
    import ctypes
    from ctypes.wintypes import BOOL, UINT

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetCaretBlinkTime.argtypes = ()
    user32.GetCaretBlinkTime.restype = UINT
    user32.SetCaretBlinkTime.argtypes = (UINT,)
    user32.SetCaretBlinkTime.restype = BOOL

    def set_blink(value):
        if not user32.SetCaretBlinkTime(value):
            raise ctypes.WinError(ctypes.get_last_error())
        if user32.GetCaretBlinkTime() != value:
            raise RuntimeError("Windows caret blink setting did not match readback")

    previous = user32.GetCaretBlinkTime()
    if not previous:
        raise RuntimeError("Could not read the active Windows caret blink setting")
    steady = 0xFFFFFFFF
    if previous == steady:
        yield previous
        return
    try:
        set_blink(steady)
        yield previous
    finally:
        set_blink(previous)


def native_batches(platform, passes):
    # iOS remembers synthetic hardware input even across a host restart.
    # Finish *both* soft keyboard passes before sending OTP Backspace.
    if platform == "ios":
        soft = {"input-group-search-submitted", "combobox-filtered"}
        for keyboard in (True, False):
            for phase, items in passes:
                batch = [item for item in items if (item[0].state in soft) == keyboard]
                if batch:
                    yield phase, batch, "keyboard" if keyboard else None
    else:
        for phase, items in passes:
            yield phase, items, None


def capture_native(platform, captures, device, *, motion=False, diagnostics=None, junit=None,
                   window_size=None, command_runner=None, trace_android_combobox=False, android_trace_mode=None,
                   resizable_probe=None):
    folder = ROOT / ".nsh"
    folder.mkdir(exist_ok=True)
    mobile = platform in ("android", "ios")
    fixtures = [
        {
            "name": f"{case.name}-{theme}-motion" if motion else path.stem,
            "output": path.as_posix(), "theme": theme, "mobile": mobile,
            "platform": platform,
            "motion": motion,
            "page": case.component, "label": case.label,
            "ready": case.ready, "state": case.state, "preview": case.preview,
        }
        for case, _, theme, path in captures
    ]
    trace_android_mount_states = []
    if platform == "android" and not motion:
        selected_fixture_states = {fixture["state"] for fixture in fixtures}
        if "collapsible-open" in selected_fixture_states:
            trace_android_mount_states.append("collapsible-open")
        if "card-small" in selected_fixture_states:
            trace_android_mount_states.append("card-small")
        if trace_android_combobox and "combobox-filtered" in selected_fixture_states:
            trace_android_mount_states.append("combobox-filtered")
        if android_trace_mode in ("verify", "review") and ANDROID_TRACE_OPEN in selected_fixture_states:
            trace_android_mount_states.append(ANDROID_TRACE_OPEN)
    config = folder / "ui-baseline-cases.ts"
    if window_size is None:
        desktop = WINDOWS_CLIENT if platform == "windows" and not motion else DESKTOP
        window_size = {} if mobile else dict(zip(("width", "height"), desktop))
    config.write_text(
        f"export const cases = {json.dumps(fixtures)};\n"
        f"export const windowSize = {json.dumps(window_size)};\n"
        f"export const clockTime = {int(FIXED_TIME.timestamp() * 1000)};\n"
        f"export const settleMs = {3000 if platform == 'android' else 1200};\n"
        f"export const iosComboboxCaretDelays = {json.dumps(SAMPLE_DELAYS_MS)};\n"
        f"export const windowsInputCaretDelays = {json.dumps(WINDOWS_INPUT_DELAYS)};\n"
        f"export const traceAndroidMountStates = {json.dumps(trace_android_mount_states)};\n"
        f"export const androidTraceMode = {json.dumps(android_trace_mode)};\n"
        f"export const resizableProbe: {{ directory: string; id: string }} | null = {json.dumps(resizable_probe)};\n",
        encoding="utf-8",
    )
    entry = folder / "ui-baseline-native.test.ts"
    shutil.copyfile(ROOT / "apps/docs/tests/ui-baseline.native.ts", entry)
    for visibility in ("ui-baseline-detail-visibility.ts", "ui-baseline-ios-responsive-visibility.ts"):
        shutil.copyfile(ROOT / "apps/docs/tests" / visibility, folder / visibility)
    bash = os.environ.get("NSH_BASELINE_BASH", "bash")
    command = [bash, "scripts/docs-web.sh", "test", entry.as_posix(), "--target", platform]
    if device:
        command += ["--device", device]
    if junit is not None:
        command += ["--junit", str(junit)]
    if trace_android_mount_states:
        command.append("--trace")
    environment = os.environ.copy()
    if platform == "linux":
        environment.update(
            GSK_RENDERER="cairo", GDK_SCALE="1", GDK_DPI_SCALE="1",
            FONTCONFIG_FILE=str(HERE / "fonts.conf"),
            XDG_CONFIG_HOME=str(HERE / "linux-config"),
        )
    options = {"cwd": ROOT, "env": environment, "stdout": diagnostics,
               "stderr": subprocess.STDOUT if diagnostics is not None else None}
    if command_runner is None:
        subprocess.run(command, check=True, **options)
    else:
        command_runner(command, **options)


def compare(reference, actual, destination, *, exact=False, reference_label=None):
    with Image.open(reference) as before, Image.open(actual) as after:
        before, after = before.convert("RGB"), after.convert("RGB")
    # Compare only real pixels. Padding in the report never contributes to the gate.
    w, h = min(before.width, after.width), min(before.height, after.height)
    overlap = (0, 0, w, h)
    channels = ImageChops.difference(before.crop(overlap), after.crop(overlap)).split()
    changed = ImageChops.lighter(ImageChops.lighter(channels[0], channels[1]), channels[2])
    threshold = 0 if exact else 8
    mask = changed.point(lambda delta: 255 if delta > threshold else 0)
    pixels = mask.histogram()[255]
    if before.size == after.size and pixels <= (0 if exact else 0.01 * w * h):
        return None

    width, height = max(before.width, after.width), max(before.height, after.height)
    added, missing, modified = "#008765", "#dc5600", "#ff00bd"
    delta = Image.new("RGB", (width, height), "#e6e9ef")
    delta.paste(missing, (0, 0, *before.size))
    delta.paste(added, (0, 0, *after.size))
    delta.paste(after.crop(overlap), (0, 0))
    delta.paste(modified, overlap, mask)

    # All panels have the same origin and scale, even for mixed growth/shrinkage.
    gap, header, column = 12, 62, max(width, 248)
    strip = Image.new("RGB", (3 * column + 4 * gap, header + height + gap), "#f8fafc")
    draw = ImageDraw.Draw(strip)
    font = ImageFont.load_default(size=14)
    dx, dy = after.width - before.width, after.height - before.height
    for i, (title, image) in enumerate((
        (reference_label or ("Repeat" if exact else "Baseline"), before), ("Actual", after), ("Diff", delta)
    )):
        x = gap + i * (column + gap)
        size = f"{image.width} x {image.height} px" if i < 2 else f"W {dx:+d}  H {dy:+d} px"
        draw.text((x, 8), f"{title}    {size}", fill="#0f172a", font=font)
        draw.rectangle((x, header, x + column - 1, header + height - 1), fill="#e6e9ef")
        strip.paste(image, (x, header))
        color, label, count = (
            (missing, "Missing", before.width * before.height - w * h),
            (added, "Added", after.width * after.height - w * h),
            (modified, "Changed", pixels),
        )[i]
        draw.rectangle((x, 35, x + 12, 47), fill=color)
        draw.text((x + 19, 33), f"{label}  {count:,} px", fill="#334155", font=font)
    strip.save(destination)
    if before.size != after.size:
        return f"size {after.size} differs from {before.size}"
    ratio = pixels / (w * h)
    if exact and ratio < 0.0001:
        return f"<0.01% changed pixels ({pixels:,} / {w * h:,})"
    return f"{ratio:.2%} changed pixels"


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args], stderr=subprocess.PIPE).decode().strip()


def revision(repo, requested=None):
    return git(repo, "rev-parse", "--verify", f"{requested or 'HEAD'}^{{commit}}")


def baseline_files(args, baseline_commit):
    platform = args.platform
    if baseline_commit:
        paths = git(args.baselines, "ls-tree", "-r", "--name-only", baseline_commit, "--", platform).splitlines()
    else:
        paths = (path.relative_to(GOLDENS).as_posix() for path in (GOLDENS / platform).rglob("*.png"))
    # The page-review workflow captures this separate inventory with its own browser and reports.
    return {path for path in paths if not path.startswith("web/page-review/")}


def copy_git_files(repo, commit, files, output):
    tracked = set(git(repo, "ls-tree", "-r", "--name-only", commit).splitlines())
    chosen = sorted(tracked.intersection(files))
    if not chosen:
        return
    raw = subprocess.check_output(["git", "-C", str(repo), "archive", commit, "--", *chosen])
    with tarfile.open(fileobj=BytesIO(raw)) as archive:
        for name in chosen:
            destination = output / files[name]
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(archive.extractfile(name).read())


def snapshot_baselines(args, captures, output, baseline_commit):
    stored = baseline_files(args, baseline_commit)
    files = {}
    for case, _, _, actual in captures:
        aliases = static_baseline_paths(args.platform, case.component, actual.name)
        sources = [path.as_posix() for path in aliases if path.as_posix() in stored]
        if len(sources) > 1:
            raise ValueError(f"Duplicate stored screenshots: {', '.join(sources)}")
        if sources:
            files[sources[0]] = f"expected/{actual.name}"
    if baseline_commit:
        copy_git_files(args.baselines, baseline_commit, files, output)
        return baseline_commit, set(files)
    digest = sha256()
    for source, expected in sorted(files.items(), key=lambda item: item[1]):
        destination = output / expected
        data = (GOLDENS / source).read_bytes()
        destination.write_bytes(data)
        digest.update(destination.name.encode())
        digest.update(sha256(data).digest())
    return (f"local · sha256:{digest.hexdigest()}" if files else "缺基准"), set(files)


def reference_image(case, theme, platform):
    # Hosted examples in the pinned tree use a 720px viewport. Drawer
    # changes edge at 768px, so a desktop comparison needs a separate capture.
    if case.name == "drawer-open" and platform in ("linux", "windows"):
        return None
    variant, state = {
        "tabs": ("demo", "initial"),
        "message-header-footer": ("header-footer", "initial"),
        "navigation-menu-getting-started-open": ("default", "open"),
        "accordion-standalone-collapsed": ("disabled", "initial"),
        "drawer-swipe-dismissed": ("swipe-handle", "initial"),
    }.get(case.name, (case.variant, case.screenshot_state))
    return f"{case.component}/{case.component}-{variant}-{state}-{theme}.png"


def snapshot_shadcn(args, captures, output, baseline_commit):
    upstream = args.shadcn_references
    commit = None
    if upstream is None and baseline_commit:
        entry = git(args.baselines, "ls-tree", baseline_commit, "--", "shadcn-baselines").split()
        if entry and entry[0] == "160000":
            upstream = args.baselines / "shadcn-baselines"
            commit = entry[2]
    if upstream is None:
        return {}, "未配置"
    if not (upstream / ".git").exists():
        raise ValueError(f"Initialize the shadcn-baselines checkout at {upstream}")
    commit = revision(upstream, commit)
    references = {}
    files = {}
    for case, _, theme, path in captures:
        if not case.label:
            continue
        screenshot = reference_image(case, theme, args.platform)
        if screenshot is None:
            continue
        component = case.component
        source = f"{component}/coverage.json"
        files[screenshot] = f"shadcn/{screenshot}"
        files[source] = f"shadcn/{source}"
        references[path.name] = (files[screenshot], files[source])
    copy_git_files(upstream, commit, files, output)
    return references, commit


def require_windows_input_focus(raw, theme, paths, before, focused, typed, bounds):
    tab_path = raw.with_name(f"{raw.stem}-tab-selection.png")
    paths[f"{raw.parent.name}-tab-selection"] = tab_path
    if not tab_path.is_file():
        raise ValueError("Missing original Windows Tab selection witness")
    with Image.open(tab_path) as tab:
        if tab.format != "PNG" or tab.size != focused.size:
            raise ValueError("Expected a Windows Tab selection PNG from the fixture client")
        tabbed = tab.convert("RGB")

    x, y, width, height = bounds
    right, bottom = x + width, y + height
    interior = (x + 8, y + 6, right - 8, bottom - 6)
    difference = ImageChops.difference(before, focused)
    extent = difference.getbbox()
    if (extent is None or extent[0] < x - 4 or extent[1] < y - 4
            or extent[2] > right + 4 or extent[3] > bottom + 4 or difference.crop(interior).getbbox()):
        raise ValueError("Windows empty focus must change only the measured Input outline")
    neutral_luma, focused_luma = before.convert("L"), focused.convert("L")
    outline = (ImageChops.subtract(neutral_luma, focused_luma) if theme == "light"
               else ImageChops.subtract(focused_luma, neutral_luma))
    left_center, right_center = x + width // 4, right - width // 4
    top_center, bottom_center = y + height // 4, bottom - height // 4
    borders = ((left_center, y - 1, right_center, y), (left_center, bottom, right_center, bottom + 1),
               (x - 1, top_center, x, bottom_center), (right, top_center, right + 1, bottom_center))
    if any(outline.crop(side).getextrema()[0] <= 8 for side in borders):
        raise ValueError("Missing continuous painted Windows Input focus outline")

    # Older RichEdit hosts select a hidden final paragraph on Tab. Newer
    # hosts put the caret directly at the beginning of the empty field.
    selection = ImageChops.difference(tabbed, focused).getbbox()
    selected_on_tab = selection is not None and selection[2] - selection[0] > 1
    if selected_on_tab:
        if (selection is None or not x + 8 <= selection[0] < selection[2] <= x + 18
                or not y + 3 <= selection[1] < selection[3] <= bottom - 3):
            raise ValueError("Windows Home did not remove an isolated Tab selection")
        selected = tabbed.crop(selection)
        blue = sum(b - r >= 32 and b - g >= 16 for r, g, b in selected.get_flattened_data())
        if selected.width < 2 or selected.height < height // 2 or blue * 2 < selected.width * selected.height:
            raise ValueError("Missing visible Windows Tab selection before Home")
    else:
        empty_caret(tabbed, focused, bounds, theme)

    # The typed digit is left of the isolated, theme-colored insertion line.
    background = before.getpixel((x + width // 2, y + height // 2))
    text = typed.crop((x + 8, top_center, x + 36, bottom_center))
    carets = []
    for column in range(7, text.width - 1):
        tint = text.getpixel((column, 0))
        contrast = background[0] - tint[0] if theme == "light" else tint[0] - background[0]
        if (contrast >= 24 and tint[0] == tint[1] == tint[2]
                and text.crop((column, 0, column + 1, text.height)).getcolors(1) == [(text.height, tint)]
                and all(text.crop((neighbor, 0, neighbor + 1, text.height)).getcolors(1)
                        == [(text.height, background)] for neighbor in (column - 1, column + 1))
                and tint in text.crop((0, 0, column - 1, text.height)).get_flattened_data()):
            carets.append(x + 8 + column)
    if len(carets) != 1:
        raise ValueError("No isolated Windows insertion caret after native typing")
    return {"empty_focus_outline": True, "empty_insertion_caret_visible": False,
            "tab_selection_removed": selected_on_tab, "typed_insertion_caret_x": carets[0]}


def require_input_caret(raw, theme, paths, *, platform=None):
    neutrals = list(raw.parent.glob(f"{raw.stem}-neutral_*.png"))
    if len(neutrals) != 1:
        raise ValueError("Expected one original neutral Input frame with measured bounds")
    neutral = neutrals[0]
    held = raw.with_name(f"{raw.stem}-held.png")
    typed = raw.with_name(f"{raw.stem}-typed.png")
    paths.update({f"{raw.parent.name}-neutral": neutral, f"{raw.parent.name}-held": held,
                  f"{raw.parent.name}-typed": typed})
    match = re.fullmatch(r"(\d+)_(\d+)_(\d+)_(\d+)", neutral.stem.removeprefix(f"{raw.stem}-neutral_"))
    if not match:
        raise ValueError("Input caret proof has no valid field bounds")
    x, y, width, height = map(int, match.groups())
    if width < 24 or height < 24 or x + width > 384 or y + height > 480:
        raise ValueError("Input caret proof is outside the fixture client")
    if not typed.is_file():
        raise ValueError("The focused Input did not complete its native typing proof")
    with Image.open(typed) as confirmation:
        if confirmation.format != "PNG" or confirmation.size != (384, 480):
            raise ValueError("Expected a native Input typing confirmation PNG from the fixture client")
        confirmation.verify()
    if platform == "windows":
        originals = select_focus_samples(raw, held, neutral, (x, y, width, height), theme, paths)
    with Image.open(raw) as first, Image.open(held) as delayed, Image.open(neutral) as reference:
        if any(image.size != (384, 480) for image in (first, delayed, reference)):
            raise ValueError("Expected originals from the 384×480 Input client")
        if first.convert("RGBA").tobytes() != delayed.convert("RGBA").tobytes():
            raise ValueError("The raw focused Input changed while held")
        if platform == "windows":
            if any(image.format != "PNG" for image in (first, delayed, reference)):
                raise ValueError("Expected Windows empty Input originals as PNGs")
            with Image.open(typed) as confirmation:
                proof = require_windows_input_focus(raw, theme, paths, reference.convert("RGB"), first.convert("RGB"),
                                                    confirmation.convert("RGB"), (x, y, width, height))
                return {**proof, **originals}
        # Basic Input has 10pt horizontal padding. Exclude the focus ring and border.
        roi = (x + 6, y + 7, x + 17, y + height - 7)
        before = reference.crop(roi).convert("L")
        after = first.crop(roi).convert("L")
        delta = ImageChops.subtract(before, after) if theme == "light" else ImageChops.subtract(after, before)
        columns = [[row for row in range(delta.height) if delta.getpixel((column, row)) >= 24]
                   for column in range(delta.width)]
        ink = [column for column, rows in enumerate(columns) if rows]
        if not ink or ink[-1] - ink[0] >= 4 or not any(
            len(list(run)) >= 8 for rows in columns for _, run in groupby(enumerate(rows), lambda item: item[1] - item[0])
        ):
            raise ValueError("No narrow painted Input caret in the focused original")


def require_mobile_input_focus_ring(raw, paths, *, platform):
    neutrals = list(raw.parent.glob(f"{raw.stem}-neutral_*.png"))
    if len(neutrals) != 1:
        raise ValueError("Expected one original neutral mobile Input frame with measured bounds")
    neutral, = neutrals
    held = raw.with_name(f"{raw.stem}-held.png")
    typed = raw.with_name(f"{raw.stem}-typed.png")
    paths.update({f"{raw.parent.name}-neutral": neutral, f"{raw.parent.name}-held": held,
                  f"{raw.parent.name}-typed": typed})
    geometry = neutral.stem.removeprefix(f"{raw.stem}-neutral_").split("_")
    if len(geometry) != 8 or any(not re.fullmatch(r"-?\d+\.\d{4}", value) for value in geometry):
        raise ValueError("Mobile Input focus proof has no valid measured geometry")
    origin_x, origin_y, x, y, w, h, viewport_w, viewport_h = map(float, geometry)
    if abs(origin_x) > 0.01 or abs(origin_y) > 0.01:
        raise ValueError("Expected the mobile fixture viewport to start at the app window origin")
    if min(w, h, viewport_w, viewport_h) <= 0 or x + w > viewport_w or y + h > viewport_h:
        raise ValueError("Mobile Input focus proof is outside the measured viewport")

    with Image.open(neutral) as reference, Image.open(raw) as focus, Image.open(held) as delayed, Image.open(typed) as confirm:
        if any(image.format != "PNG" or image.size != focus.size for image in (reference, focus, delayed, confirm)):
            raise ValueError("Expected native mobile Input originals with one geometry")
        if focus.convert("RGBA").tobytes() != delayed.convert("RGBA").tobytes():
            raise ValueError("The raw mobile Input focus image changed while held")
        sx, sy = focus.width / viewport_w, focus.height / viewport_h
        if abs(sx - sy) > 0.02 or (platform == "ios" and abs(sx - round(sx)) > 0.02):
            raise ValueError("The measured mobile viewport does not match the original PNG")
        left, top, right, bottom = round(x * sx), round(y * sy), round((x + w) * sx), round((y + h) * sy)
        band = max(1, round(4 * sx))
        if not (band <= left < right <= focus.width - band and band <= top < bottom <= focus.height - band):
            raise ValueError("Measured Input focus ring does not fit inside the original PNG")

        delta = ImageChops.difference(reference.convert("RGB"), focus.convert("RGB"))
        extent = delta.getbbox()
        inner_x, inner_y = round(8 * sx), round(6 * sy)
        inner = (left + inner_x, top + inner_y, right - inner_x, bottom - inner_y)
        if inner[0] >= inner[2] or inner[1] >= inner[3]:
            raise ValueError("Measured mobile Input has no content area")
        if (not extent or extent[0] < left - band or extent[1] < top - band
                or extent[2] > right + band or extent[3] > bottom + band
                or delta.crop(inner).getbbox()):
            raise ValueError("Expected mobile focus to change the Input outline without moving content or painting a caret")
        x0, x1 = left + (right - left) // 4, right - (right - left) // 4
        y0, y1 = top + (bottom - top) // 4, bottom - (bottom - top) // 4
        sides = ((x0, top - band, x1, top), (x0, bottom, x1, bottom + band),
                 (left - band, y0, left, y1), (right, y0, right + band, y1))
        luma = ImageChops.difference(reference.convert("L"), focus.convert("L"))
        for side in sides:
            strip = luma.crop(side)
            if sum(strip.histogram()[9:]) < max(strip.width, strip.height):
                raise ValueError("No visible focus ring along all four sides of the mobile Input")
        typed_extent = ImageChops.difference(focus.convert("RGB"), confirm.convert("RGB")).getbbox()
        if (not typed_extent or typed_extent[0] < inner[0] or typed_extent[1] < inner[1]
                or typed_extent[2] > inner[2] or typed_extent[3] > inner[3]):
            raise ValueError("Expected typed content to appear only inside the focused mobile Input")
    return {"focus_outline": True, "empty_insertion_caret_visible": False, "typed_content_visible": True}


def require_collapsible_title_foreground(frame, log, theme, *, trace_regions=None):
    """Require legible glyphs inside the two measured title boxes of an original PNG."""
    prefix = "Standalone Collapsible title geometry "
    frame_key = f"{frame.parent.name}/{frame.name}"
    rows = (json.loads(line.split(prefix, 1)[1]) for line in log.read_text(encoding="utf-8").splitlines()
            if prefix in line)
    matches = [row for row in rows if row["frame"] == frame_key]
    if len(matches) != 1 or set(matches[0]["titles"]) != {"Shipping address", "Items"}:
        raise ValueError("Missing unique native Collapsible title geometry for " + frame_key)
    if theme not in ("light", "dark") or matches[0].get("theme") != theme:
        raise ValueError("Unexpected native Collapsible title theme for " + frame_key)
    viewport = matches[0]["viewport"]
    if viewport["x"] != 0 or viewport["y"] != 0 or min(viewport["width"], viewport["height"]) <= 0:
        raise ValueError("Expected the Collapsible viewport at the original PNG origin")
    if trace_regions is not None and (trace_regions["viewport"] != viewport or any(
        trace_regions[title] != bounds for title, bounds in matches[0]["titles"].items()
    )):
        raise ValueError("The title geometry disagrees with the verified native clip trace")

    def luminance(color):
        channels = [component / 255 for component in color]
        linear = [component / 12.92 if component <= 0.04045 else ((component + 0.055) / 1.055) ** 2.4
                  for component in channels]
        return sum(value * weight for value, weight in zip(linear, (0.2126, 0.7152, 0.0722)))

    with Image.open(frame) as original:
        image = original.convert("RGB")
        sx, sy = image.width / viewport["width"], image.height / viewport["height"]
        if not (isfinite(sx) and isfinite(sy)) or abs(sx - sy) > 0.02:
            raise ValueError("The native Collapsible viewport does not match the original PNG")
        rim_x, rim_y = max(1, round(sx)), max(1, round(sy))
        for title, bounds in matches[0]["titles"].items():
            x, y, w, h = (bounds[key] for key in ("x", "y", "width", "height"))
            if (bounds["hidden"] or (bounds["clipped"] and trace_regions is None)
                    or not all(map(isfinite, (x, y, w, h))) or min(w, h) <= 0):
                raise ValueError(f"Invalid native Collapsible title bounds for {title}")
            box = (round(sx * x), round(sy * y), round(sx * (x + w)), round(sy * (y + h)))
            if not (0 <= box[0] < box[2] <= image.width and 0 <= box[1] < box[3] <= image.height):
                raise ValueError(f"Native Collapsible title {title} is outside the original PNG")
            left, top, right, bottom = box
            if right - left <= 2 * rim_x or bottom - top <= 2 * rim_y:
                raise ValueError(f"No native Collapsible title interior for {title}")
            interior = image.crop((left + rim_x, top + rim_y, right - rim_x, bottom - rim_y))
            pixels = interior.get_flattened_data()
            colors = Counter(pixels)
            background = luminance(colors.most_common(1)[0][0]) + 0.05
            foregrounds = set()
            for color in colors:
                foreground = luminance(color) + 0.05
                contrast = foreground / background if theme == "dark" else background / foreground
                if contrast >= 4.5:
                    foregrounds.add(color)
            positions = [divmod(index, interior.width) for index, color in enumerate(pixels) if color in foregrounds]
            rows = {int(y / sy) for y, _ in positions}
            columns = {int(x / sx) for _, x in positions}
            if len(positions) < max(12, round(12 * sx * sy)) or min(len(rows), len(columns)) < 3:
                raise ValueError(f"Native Collapsible title {title} lacks contrasting glyph pixels: {frame_key}")


NATIVE_STANDALONE_STATES = {
    "switch-on", "popover-edge",
    "aspect-ratio-landscape", "avatar-initials", "empty-projects",
    "spinner-payment-reduced", "table-footer-initial", "typography-heading-two",
    "navigation-menu-getting-started-open", "resizable-handle-dragged",
    "sidebar-icon-rail-collapsed", "sidebar-mobile-sheet-open",
    "button-group-compact", "item-outline-initial", "label-terms-unchecked",
    "native-select-status-placeholder", "pagination-page-two", "skeleton-person-static",
    "chart-mobile-series", "direction-arabic-rtl", "message-scroller-opening-start", "questionnaire-multiple-selected",
    "attachment-upload-cancelled", "bubble-opposite-alignment", "marker-variants",
    "message-header-footer", "trace-disclosure-open",
    "field-input-initial", "code-block-line-numbers", "data-table-page-two",
    "calendar-booked-date", "date-picker-input-selected",
    "alert-destructive", "badge-variants", "breadcrumb-basic", "card-small", "kbd-demo", "separator-demo",
    "radio-group-compact", "radio-group-disabled",
    "slider-keyboard-value-changed", "slider-touch-dragged", "slider-disabled",
    "textarea-disabled", "textarea-invalid", "toggle-pressed",
    "tooltip-standalone-hover-open", "tooltip-standalone-keyboard-open",
    "alert-dialog-standalone-open", "context-menu-standalone-open", "hover-card-standalone-open",
    "dialog-standalone-open", "dialog-standalone-focus-restored", "dropdown-menu-standalone-submenu",
    "accordion-standalone-expanded", "accordion-standalone-collapsed", "accordion-standalone-disabled",
    "collapsible-open", "toggle-group-bold", "progress-label",
    "input-group-search-submitted", "input-otp-controlled-edited", "combobox-filtered", "command-filtered",
    "command-touch-filtered",
    "sheet-no-close-button-open", "scroll-area-keyboard-scrolled", "menubar-keyboard-open", "toast-visible",
    "scroll-area-touch-scrolled", "context-menu-touch-open", "menubar-touch-open", "hover-card-touch-open",
}
ANDROID_SLIDER_DRAG = "slider-touch-dragged"
ANDROID_RESIZABLE_DRAG = "resizable-handle-dragged"
ANDROID_TRACE_OPEN = "trace-disclosure-open"
NATIVE_STANDALONE_PNG_SIZES = {"linux": (384, 480), "windows": (384, 480), "android": (1080, 2400), "ios": (1320, 2868)}
SIDEBAR_RAIL_DESKTOP_SIZE = (800, 560)


def verify_android_slider_contact(probe, boot, captures, output, diagnostics):
    # The probe writes its receipt only after both native interactions and original PNGs pass.
    evidence = Path(mkdtemp(prefix="managed-slider-", dir=output))
    command = [sys.executable, "-B", str(HERE / "native_slider_interior_android.py"),
               "--probe", str(probe), "--boot-id", boot, "--output", str(evidence)]
    subprocess.run(command, cwd=ROOT, check=True, stdout=diagnostics, stderr=subprocess.STDOUT)
    receipts = list(evidence.glob("slider-interior-*/measurements.json"))
    if len(receipts) != 1:
        raise ValueError("Missing unique Android Slider contact proof")
    receipt = receipts[0]
    result = json.loads(receipt.read_bytes())
    names = {theme: path.name for _, _, theme, path in captures}
    pictures = {row["theme"]: row["image"] for row in result["captures"]}
    if (result["status"] != "diagnostic" or len(result["captures"]) != len(names) or pictures != names
            or any(row["boot"] != boot for row in result["captures"])):
        raise ValueError("Android Slider contact proof does not match the requested cases and boot")
    if not all((receipt.parent / name).is_file() for name in names.values()):
        raise ValueError("Missing original Android Slider contact PNG")
    for _, _, _, path in captures:
        shutil.copyfile(receipt.parent / path.name, path)
    return {path.stem for _, _, _, path in captures}


def standalone_states(platform):
    if platform == "windows":
        return NATIVE_STANDALONE_STATES | {"dropdown-menu-open", "input-focused"}
    return NATIVE_STANDALONE_STATES


def native_fixture_size(platform, state):
    if platform == "windows" and state == "popover-edge":
        return WINDOWS_CLIENT
    if state == "sidebar-icon-rail-collapsed" and platform in ("linux", "windows"):
        return SIDEBAR_RAIL_DESKTOP_SIZE
    return NATIVE_STANDALONE_PNG_SIZES[platform]


def passing_native_interaction_cases(receipt, captures):
    expected = {path.stem for _, _, _, path in captures}
    if not expected:
        return set()
    try:
        tests = ElementTree.parse(receipt).findall(".//testcase")
    except (OSError, ElementTree.ParseError):
        return set()
    result = set()
    for name in expected:
        matches = [test for test in tests if test.get("name") == name]
        if (len(matches) == 1 and not len(matches[0]) and not (matches[0].text or "").strip()
                and matches[0].get("status", "passed") == "passed"
                and matches[0].get("classname", "").replace("\\", "/") == ".nsh/ui-baseline-native.test.ts"):
            result.add(name)
    return result


def require_approved_android_trace(repo, commit):
    grouped = {static_baseline_paths("android", "trace", f"{ANDROID_TRACE_OPEN}-phone-{theme}.png")[0].as_posix()
               for theme in ("light", "dark")}
    entries = git(repo, "--no-replace-objects", "ls-tree", "-z", commit, "--", *sorted(grouped)).split("\0")
    blobs = {}
    for entry in filter(None, entries):
        metadata, path = entry.split("\t", 1)
        mode, kind, object_id = metadata.split()
        if mode == "100644" and kind == "blob":
            blobs[path] = object_id
    if blobs.keys() != grouped or len(set(blobs.values())) != len(grouped):
        raise ValueError("Android Trace verification needs two distinct regular grouped theme PNGs")

    # A resolved SHA or a local origin/main is not evidence of publication.
    git_env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    git_env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_NO_LAZY_FETCH="1",
                   GIT_TERMINAL_PROMPT="0")
    with TemporaryDirectory(prefix="nsh-trace-approved-") as proof:
        command = ["git", "-C", proof]
        try:
            subprocess.run([*command, "init", "--bare", "--quiet", "--template="],
                           check=True, capture_output=True, env=git_env, timeout=10)
            # The proof repository lives for one ancestry check. Background
            # maintenance can still be writing commit-graphs during cleanup.
            subprocess.run([*command, "fetch", "--quiet", "--no-auto-maintenance", "--no-tags", "--filter=tree:0",
                            BASELINE_REMOTE, "refs/heads/main:refs/heads/main"],
                           check=True, capture_output=True, env=git_env, timeout=30)
        except subprocess.SubprocessError as error:
            raise ValueError("Cannot resolve trusted baseline main for Android Trace verification") from error
        status = subprocess.run([*command, "merge-base", "--is-ancestor", commit, "refs/heads/main"],
                                env=git_env, capture_output=True, timeout=10).returncode
        if status != 0:
            raise ValueError("Android Trace baseline SHA is not published in trusted baseline main")
    return blobs


def android_trace_emulator_identity():
    if any(os.environ.get(key) for key in ("ADB_SERVER_SOCKET", "ANDROID_ADB_SERVER_ADDRESS", "ANDROID_ADB_SERVER_PORT")):
        raise ValueError("Trace verification requires the local ADB server")
    owner = subprocess.check_output(
        ["bash", str(HERE / "boot-android.sh"), "--owner"], text=True, stderr=subprocess.PIPE, timeout=5,
    ).strip()
    if not re.fullmatch(r"[1-9][0-9]* [0-9]+", owner):
        raise ValueError("Missing the live managed Android launcher owner")
    pid, _ = owner.split()
    if not managed_launch_arguments((Path("/proc") / pid / "cmdline").read_bytes()):
        raise ValueError("The managed Android launcher does not own the Trace AVD and port")
    avd_home = os.environ.get("ANDROID_AVD_HOME")
    if not avd_home:
        raise ValueError("Missing the managed Android AVD configuration")
    config = (Path(avd_home) / "nsh-baseline.avd" / "config.ini").read_text(encoding="utf-8").splitlines()
    images = [line.split("=", 1)[1].strip().rstrip("/") for line in config
              if line.split("=", 1)[0].strip() == "image.sysdir.1" and "=" in line]
    if images != ["system-images/android-35/google_apis/x86_64"]:
        raise ValueError("Trace verification requires the pinned Android 35 Google APIs x86_64 image")

    def adb(*args):
        return subprocess.check_output(["adb", "-s", "emulator-5554", *args],
                                       text=True, stderr=subprocess.PIPE, timeout=5).splitlines()

    avd = adb("emu", "avd", "name")
    guest = adb("shell", "-T", "getprop ro.build.version.sdk && getprop ro.product.cpu.abi && "
                "cat /proc/sys/kernel/random/boot_id")
    if (avd != ["nsh-baseline", "OK"] or len(guest) != 3 or guest[:2] != ["35", "x86_64"]
            or not re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", guest[2])):
        raise ValueError("The actual Trace emulator does not match its managed AVD, API, ABI, and guest boot")
    return {"owner": owner, "avd": avd[0], "image": images[0], "api": guest[0], "abi": guest[1], "boot": guest[2]}


def require_android_trace_junit(receipt, captures):
    names = {path.stem for _, _, _, path in captures}
    root = ElementTree.parse(receipt).getroot()
    suite_name = ".nsh/ui-baseline-native.test.ts"
    error = "Android Trace verification needs the original passing native JUnit"
    if root.tag != "testsuites" or root.get("name") != "nsh test" or len(root) != 1:
        raise ValueError(error)
    suite = root[0]
    if (suite.tag != "testsuite" or suite.get("name") != suite_name or len(suite) != len(names)
            or {test.get("name") for test in suite} != names
            or any(test.tag != "testcase" or test.get("classname") != suite_name or len(test)
                   or test.get("status", "passed") != "passed"
                   or (test.text or "").strip() for test in suite)
            or any(summary.get(field) != expected for summary in (root, suite)
                   for field, expected in (("tests", str(len(names))), ("errors", "0"),
                                           ("failures", "0"), ("skipped", "0")))):
        raise ValueError(error)


def evaluate(output, captures, references, mode, platform, *, native_interaction_passes=None,
             trace_android_combobox=False, trace_verification_error=None):
    rows = []
    standalone = standalone_states(platform)
    for case, profile, theme, actual in captures:
        paths = {kind: output / kind / actual.name for kind in ("expected", "repeat", "candidate", "diff")}
        paths["actual"] = actual
        expected, repeat, diff = paths["expected"], paths["repeat"], paths["diff"]
        focus_evidence = {}
        caret_samples = {}
        if actual.name in references:
            upstream, source = references[actual.name]
            if (output / upstream).is_file():
                paths.update(shadcn=output / upstream, source=output / source)
        try:
            if platform == "android" and mode in ("verify", "review") and case.state == ANDROID_TRACE_OPEN:
                if trace_verification_error is not None:
                    raise ValueError(trace_verification_error)
                if not expected.is_file():
                    raise ValueError("Missing an approved Android Trace baseline")
                log = (output / "capture.log").read_text(encoding="utf-8").splitlines()
                for frame in (actual, repeat) if mode == "review" else (actual,):
                    require_trace_original_frame(log, frame, theme, mode=mode)
            if platform != "web" and (case.state in standalone or case.state == "select-invalid"):
                required_phases = ("actual", "repeat") if mode in ("review", "record") else ("actual",)
                for phase in required_phases:
                    if actual.stem not in (native_interaction_passes or {}).get(phase, ()):
                        component = case.label if case.state in standalone else "Select"
                        raise ValueError(f"Missing passing native {component} interaction receipt for {phase}")
            if platform == "ios" and case.state == "combobox-filtered":
                for frame in (actual, repeat) if mode in ("review", "record") else (actual,):
                    caret_samples[frame.parent.name] = select_original_sample(output / "capture.log", frame)
            if trace_android_combobox and case.state == "combobox-filtered":
                for frame in (actual, repeat) if mode == "review" else (actual,):
                    proof = require_combobox_original_frame(output / "capture.log", frame, theme, burst=True)
                    caret_samples[frame.parent.name] = proof["capture"]
            for kind in ("actual", "expected", "repeat", "shadcn"):
                path = paths.get(kind)
                if path and path.is_file():
                    with Image.open(path) as image:
                        if kind in ("actual", "repeat") and platform != "web" and case.state in standalone:
                            size = native_fixture_size(platform, case.state)
                            if image.format != "PNG" or image.size != size:
                                raise ValueError(f"Expected an original {platform} {case.label} fixture PNG for {kind}")
                        image.verify()
            if case.state == "collapsible-open" and platform != "web":
                log = output / "capture.log"
                for frame in (actual, repeat) if mode in ("review", "record") else (actual,):
                    regions = require_original_frame_regions(log, frame, theme) if platform == "android" else None
                    require_collapsible_title_foreground(frame, log, theme, trace_regions=regions)
            if platform == "android" and case.state == "card-small":
                for frame in (actual, repeat) if mode in ("review", "record") else (actual,):
                    require_card_original_frame(output / "capture.log", frame, theme)
            if case.state == "input-focused":
                focus_evidence["actual"] = require_input_caret(actual, theme, paths, platform=platform)
                if mode in ("review", "record"):
                    focus_evidence["repeat"] = require_input_caret(repeat, theme, paths, platform=platform)
            if case.state == "input-keyboard-focus-ring":
                focus_evidence["actual"] = require_mobile_input_focus_ring(actual, paths, platform=platform)
                if mode in ("review", "record"):
                    focus_evidence["repeat"] = require_mobile_input_focus_ring(repeat, paths, platform=platform)
            if not actual.is_file():
                status, detail = "failed", "缺少本次截图"
            elif mode in ("review", "record") and not repeat.is_file():
                status, detail = "failed", "缺少重拍图"
            elif mode in ("review", "record") and (change := compare(repeat, actual, diff, exact=True)):
                status, detail = "failed", f"两次采集不一致 · {change}"
            elif mode in ("review", "record"):
                shutil.copyfile(actual, paths["candidate"])
                change = compare(expected, actual, diff) if expected.is_file() else "首张基准"
                status, detail = "review", f"两次截图像素一致 · {change or '现有基准通过'}"
            elif mode == "capture":
                status, detail = "pending", "已采集"
            elif not expected.is_file():
                status, detail = ("failed" if case.required else "pending"), "缺少已批准基准"
            else:
                change = compare(expected, actual, diff)
                status, detail = ("failed", change) if change else ("passed", "基准校验通过")
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            status, detail = "failed", f"截图读取或比对失败 · {error}"
        windows_focus = platform == "windows" and case.state == "input-focused" and status != "failed"
        if windows_focus:
            detail += " · Windows 空值焦点轮廓可见，未见插入光标。输入后可见插入光标"
        rows.append({
            "name": actual.stem, "case": f"{case.component}/{case.variant}/{case.screenshot_state}", "profile": profile, "platform": platform,
            "theme": theme, "status": status, "detail": detail,
            "files": {kind: path.relative_to(output).as_posix() for kind, path in paths.items() if path.is_file()},
            **({"focus_evidence": focus_evidence} if windows_focus or case.state == "input-keyboard-focus-ring" else {}),
            **({f"{platform}_combobox_caret_samples": caret_samples} if caret_samples else {}),
        })
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("capture", "review", "record", "verify", "list"))
    parser.add_argument("--platform", choices=PLATFORMS, default="web")
    parser.add_argument("--site", type=Path, default=ROOT / "dist/nsh-foundation")
    parser.add_argument("--device", help="Native Shell iOS simulator or Android serial")
    parser.add_argument("--android-slider-probe", type=Path, help="Managed Android Slider verification probe APK")
    parser.add_argument("--case", action="append", help="Case name or glob. Repeat to select more cases.")
    parser.add_argument("--component", help="Exact component slug in the platform's coverage plan")
    parser.add_argument("--baselines", type=Path, help="Checkout of csdog/nsh-foundation-baselines")
    parser.add_argument("--baseline-revision", help="Full baseline commit SHA, defaulting to the checkout HEAD")
    parser.add_argument("--shadcn-references", type=Path, help="Checkout of csdog/shadcn-baselines for visual review")
    parser.add_argument("--output", type=Path, default=OUTPUT, help="Root for this run's platform report")
    args = parser.parse_args()
    slider_boot = os.environ.get("NSH_SLIDER_BOOT_ID", "")
    if args.android_slider_probe is not None and (
        (args.mode, args.platform, args.device, args.case, args.component)
        != ("verify", "android", "emulator-5554", [ANDROID_SLIDER_DRAG], None)
        or not args.baselines or not args.baseline_revision or not args.android_slider_probe.is_file()
        or os.environ.get("NSH_MANAGED_ANDROID_SLIDER") != "1"
        or not re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", slider_boot)
    ):
        parser.error("Android Slider requires an exact managed verification and approved baseline revision")
    if args.device and args.platform not in ("android", "ios"):
        parser.error("--device applies to Android and iOS")
    if args.baseline_revision and (not args.baselines or not re.fullmatch(r"[0-9a-fA-F]{40}", args.baseline_revision)):
        parser.error("--baseline-revision requires --baselines and a full commit SHA")
    if args.baselines and args.mode == "record":
        parser.error("Use review to prepare candidates for an external baseline checkout")
    baseline_commit = revision(args.baselines, args.baseline_revision) if args.baselines else None
    all_cases = cases()
    profiles = PLAN["platforms"][args.platform]
    themes = PLAN["themes"]
    mobile = args.platform in ("android", "ios")
    native = args.platform != "web"
    alignment = set(PLAN["alignment_components"])
    if native:
        all_cases = [replace(case, required=False) if case.name in alignment else case for case in all_cases]
    if mobile:
        for component, state in (("drawer", "swipe-dismissed"), ("carousel", "swipe-next")):
            route = next(case for case in all_cases if case.name == component)
            name = f"{component}-{state}"
            all_cases.append(Case(name, route.path, route.label, route.ready, name, True))
    routes = {case.name: case for case in all_cases}
    planned = PLAN["alignment_cases"] + ([] if native else PLAN["web_cases"])
    for fixture in planned:
        if args.platform not in fixture.get("platforms", PLATFORMS):
            continue
        route = routes[fixture["component"]]
        all_cases.append(Case(fixture["name"], route.path, route.label, route.ready, state=fixture["name"],
                              full_page=fixture.get("full_page", False), variant=fixture["variant"],
                              preview=fixture.get("preview", ""), required=fixture.get("required", False),
                              reference_state=fixture.get("state", "")))
    stored_files = set() if args.case else baseline_files(args, baseline_commit)

    def has_baseline(case):
        return any(
            path.as_posix() in stored_files
            for profile in profiles for theme in themes
            for path in static_baseline_paths(args.platform, case.component,
                                              f"{case.name}-{profile}-{theme}.png")
        )

    if args.case:
        selected = [case for case in all_cases if any(fnmatch(case.name, pattern) for pattern in args.case)]
    elif args.platform == "web":
        selected = [case for case in all_cases
                    if (args.mode == "list" and not baseline_commit) or args.component or case.required or has_baseline(case)]
    else:
        defaults = PLAN["native_defaults"] + (PLAN["mobile_defaults"] if mobile else [])
        component_cases = {fixture["name"] for fixture in PLAN["alignment_cases"]} if args.component else set()
        selected = [case for case in all_cases if case.name in defaults or case.name in component_cases or (
            case.component in alignment and ((args.mode == "list" and not baseline_commit) or args.component or has_baseline(case))) or (
            case.name in standalone_states(args.platform) and has_baseline(case))]
    if args.component:
        selected = [case for case in selected if case.component == args.component]
    if args.platform == "android":
        # The managed touch proof has its own explicit invocation even after its PNGs are approved.
        if not args.case:
            selected = [case for case in selected if case.name != ANDROID_SLIDER_DRAG]
        elif args.mode == "verify" and not args.android_slider_probe and any(
            case.name == ANDROID_SLIDER_DRAG for case in selected
        ):
            parser.error("Verify Android Slider drag through its exact managed workflow dispatch")
    if not selected and (args.mode != "list" or not args.component):
        parser.error("No cases match the selection")
    if args.mode == "list":
        def scope(case):
            if native:
                return "fixtures" if case.state in standalone_states(args.platform) or case.state == "select-invalid" else "pages"
            return "pages" if case.full_page else "fixtures"

        print(json.dumps([{"name": case.name, "component": case.component, "variant": case.variant, "scope": scope(case),
                           "state": case.screenshot_state, "platform": args.platform, "profiles": profiles,
                           "themes": themes, "required": case.required} for case in selected], indent=2))
        return 0
    output = args.output.resolve() / args.platform
    probe = None
    if (args.platform == "android" and args.mode in ("review", "verify")
            and os.environ.get("NSH_MANAGED_ANDROID_RESIZABLE") == "1"
            and any(case.name == ANDROID_RESIZABLE_DRAG for case in selected)):
        from android_resizable_probe import ResizableProbe

        if args.device not in (None, "emulator-5554"):
            parser.error("Managed Android Resizable requires emulator-5554")
        if args.mode == "verify" and not args.baseline_revision:
            parser.error("Managed Android Resizable verification requires an explicit approved baseline SHA")
        args.device = "emulator-5554"
        probe = ResizableProbe(ROOT, output)
    for name in ("actual", "repeat", "expected", "diff", "candidate", "shadcn"):
        folder = output / name
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir(parents=True)
    log = output / "capture.log"
    log.unlink(missing_ok=True)
    captures = [
        (case, profile, theme, output / "actual" / f"{case.name}-{profile}-{theme}.png")
        for case in selected for profile in profiles for theme in themes
    ]
    approved_trace_blobs = {}
    check_android_trace = args.platform == "android" and args.mode in ("verify", "review") and any(
        case.state == ANDROID_TRACE_OPEN for case, _, _, _ in captures
    )
    if check_android_trace:
        if not args.baseline_revision:
            parser.error("Android Trace verification needs an explicit approved baseline SHA")
        if args.device not in (None, "emulator-5554"):
            parser.error("Android Trace verification requires emulator-5554")
        try:
            approved_trace_blobs = require_approved_android_trace(args.baselines, baseline_commit)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            parser.error(str(error))
        args.device = "emulator-5554"
    baseline, consumed = snapshot_baselines(args, captures, output, baseline_commit)
    for name, expected_blob in approved_trace_blobs.items():
        expected = output / "expected" / Path(name).name
        try:
            if git(args.baselines, "hash-object", "--no-filters", expected) != expected_blob:
                raise ValueError("The snapshotted Android Trace bytes differ from the approved Git blob")
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            parser.error(str(error))
    combobox_frames = [raw for case, _, _, raw in captures
                       if args.platform == "android" and case.state == "combobox-filtered"]
    approved_combobox = bool(combobox_frames) and all(
        (output / "expected" / raw.name).is_file() for raw in combobox_frames
    )
    explicit_combobox = bool(combobox_frames) and bool(args.case or args.component)
    if args.mode == "verify" and explicit_combobox and not approved_combobox:
        parser.error("Android Combobox verification requires both approved PNGs")
    trace_android_combobox = args.mode in ("capture", "review", "verify") and (
        approved_combobox or explicit_combobox
    )
    if probe and args.mode == "verify":
        resizable_frames = [raw for case, _, _, raw in captures if case.name == ANDROID_RESIZABLE_DRAG]
        if {raw.name for raw in resizable_frames} != {
            f"{ANDROID_RESIZABLE_DRAG}-phone-{theme}.png" for theme in ("light", "dark")
        } or any(not (output / "expected" / raw.name).is_file() for raw in resizable_frames):
            parser.error("Both approved Android Resizable PNGs are required before verification")
    if args.android_slider_probe and any(not (output / "expected" / path.name).is_file() for _, _, _, path in captures):
        parser.error("Both approved Android Slider drag PNGs are required before verification")
    references, upstream = snapshot_shadcn(args, captures, output, baseline_commit)
    renderer = f"{host.system()} {host.release()} · {args.device or 'default device'}"
    issues = []
    passes = [("actual", captures)]
    if args.mode in ("review", "record"):
        passes.append(("repeat", [(case, profile, theme, output / "repeat" / path.name)
                                  for case, profile, theme, path in captures]))
    native_interaction_passes = {}
    trace_owner = None
    for phase, capture_pass, group in native_batches(args.platform, passes):
        # Windows Basic Input runs in a separate host. A regular test failure
        # must neither suppress its capture nor supply its interaction receipt.
        focused = [item for item in capture_pass if args.platform == "windows" and item[0].state == "input-focused"]
        regular = [item for item in capture_pass if item not in focused] if focused else capture_pass
        interaction_receipt = focus_receipt = None
        if focused:
            focus_receipt = output / f"native-focus-{phase}.xml"
            focus_receipt.unlink(missing_ok=True)
        interaction_states = {case.state for case, _, _, _ in regular} & (standalone_states(args.platform) | {"select-invalid"})
        if args.platform != "web" and interaction_states and not args.android_slider_probe:
            scope = group or ("select" if interaction_states == {"select-invalid"} else "interactions")
            interaction_receipt = output / f"native-{scope}-{phase}.xml"
            interaction_receipt.unlink(missing_ok=True)
        junit = interaction_receipt.as_posix() if interaction_receipt is not None else None
        try:
            if args.platform == "web":
                renderer = asyncio.run(capture_web(args.site.resolve(), capture_pass, output))
            else:
                with log.open("a", encoding="utf-8") as diagnostics:
                    diagnostics.write(f"[{phase} native test]\n")
                    diagnostics.flush()
                    if args.android_slider_probe:
                        native_interaction_passes[phase] = verify_android_slider_contact(
                            args.android_slider_probe.resolve(), slider_boot, capture_pass, output, diagnostics)
                    elif focus_receipt is not None:
                        if regular:
                            try:
                                capture_native(args.platform, regular, args.device, diagnostics=diagnostics, junit=junit)
                            except subprocess.CalledProcessError as error:
                                # The Input host runs separately. Keep the first failure
                                # blocking, but collect the independent focus evidence too.
                                traceback.print_exc(file=diagnostics)
                                issues.append(f"采集异常 · {phase} · {error}")
                        with steady_windows_caret() as previous:
                            diagnostics.write(f"Windows Input caret blink disabled (previous setting {previous})\n")
                            diagnostics.flush()
                            capture_native(args.platform, focused, args.device, diagnostics=diagnostics,
                                           junit=focus_receipt.as_posix())
                    else:
                        if check_android_trace:
                            current = android_trace_emulator_identity()
                            diagnostics.write(f"Android Trace emulator before {json.dumps(current)}\n")
                            if trace_owner is not None and current != trace_owner:
                                raise ValueError("The managed Android Trace launcher or guest boot changed between captures")
                            trace_owner = current
                            diagnostics.flush()
                        command_runner, resizable_probe = probe.prepare(phase, capture_pass) if probe else (None, None)
                        capture_native(args.platform, capture_pass, args.device, diagnostics=diagnostics, junit=junit,
                                       trace_android_combobox=trace_android_combobox,
                                       android_trace_mode=args.mode if check_android_trace else None,
                                       command_runner=command_runner, resizable_probe=resizable_probe)
                        if check_android_trace:
                            current = android_trace_emulator_identity()
                            diagnostics.write(f"Android Trace emulator after {json.dumps(current)}\n")
                            if current != trace_owner:
                                raise ValueError("The managed Android Trace launcher or guest boot changed during capture")
        except Exception as error:
            with log.open("a", encoding="utf-8") as diagnostics:
                diagnostics.write(f"[{phase}]\n{traceback.format_exc()}\n")
            issues.append(f"采集异常 · {phase} · {error}")
            if not any(
                path.is_file() or (args.platform == "windows" and case.state == "input-focused"
                                   and path.with_name(f"{path.stem}-focus-0.png").is_file())
                or (args.platform in ("ios", "android") and case.state == "combobox-filtered"
                                   and ios_combobox_sample_paths(path)[0].is_file())
                for case, _, _, path in capture_pass
            ):
                break
        finally:
            for receipt, batch in ((interaction_receipt, regular), (focus_receipt, focused)):
                if receipt is not None:
                    native_interaction_passes.setdefault(phase, set()).update(
                        passing_native_interaction_cases(receipt, batch))
    trace_verification_error = None
    if check_android_trace:
        try:
            if issues:
                raise ValueError("Android Trace native capture failed")
            for phase, capture_pass in passes:
                require_android_trace_junit(output / f"native-interactions-{phase}.xml", capture_pass)
        except (OSError, ValueError, ElementTree.ParseError) as error:
            trace_verification_error = str(error)
    rows = evaluate(output, captures, references, args.mode, args.platform,
                    native_interaction_passes=native_interaction_passes,
                    trace_android_combobox=trace_android_combobox,
                    trace_verification_error=trace_verification_error)
    if args.mode == "verify" and not args.case and not args.component and args.platform == "web":
        issues.extend(f"未使用的基准 · {path}" for path in sorted(stored_files - consumed) if path.endswith(".png"))
    if args.mode == "record" and not issues and all(row["status"] == "review" for row in rows):
        for row in rows:
            candidate = output / row["files"]["candidate"]
            component = row["case"].split("/", 1)[0]
            grouped, flat = (GOLDENS / path for path in static_baseline_paths(args.platform, component, candidate.name))
            destination = flat if flat.is_file() and not grouped.is_file() else grouped
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(candidate, destination)
            row.update(status="passed", detail="两次截图像素一致，已录入本地基准")
    build = ""
    if args.platform == "web" and (index := args.site / "index.html").is_file():
        build = ", ".join(sorted(set(re.findall(r"nsh\.[0-9a-f]+\.wasm", index.read_text(encoding="utf-8")))))
    return int(write_report(output, {
        "platform": args.platform, "mode": args.mode, "checkout": revision(ROOT),
        "baseline": baseline, "shadcn": upstream, "renderer": renderer, "build": build,
    }, rows, issues))


if __name__ == "__main__":
    raise SystemExit(main())
