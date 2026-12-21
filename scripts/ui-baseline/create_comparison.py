"""Capture matched shadcn and NSH Create states at desktop and touch sizes."""

import argparse
from contextlib import asynccontextmanager
import base64
import asyncio
from functools import lru_cache
import json
from io import BytesIO
import re
from pathlib import Path
from time import time
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from PIL import Image, ImageDraw
from playwright.async_api import async_playwright, expect

REFERENCE = "https://ui.shadcn.com/create?base=base&preset=b0"
PROFILES = [("desktop", 1280, 900), ("mobile", 390, 844)]
FRAMES_MS = (0, 60, 120, 220, 350)
PUBLIC_HOSTS = {"ui.shadcn.com", "fonts.googleapis.com", "fonts.gstatic.com"}
CARDS = {
    "contribution": "Contribution History",
    "payout": "Payout Threshold",
    "savings": "Savings Targets",
    "transactions": "Recent Transactions",
    "distribute": "Distribute Track",
    "balance": "Claimable Balance",
}


@asynccontextmanager
async def create_settings(page, mobile):
    dialog = page.get_by_role("dialog", name="Create menu", exact=True)
    trigger = page.get_by_role("button", name="Create menu", exact=True)
    await (trigger.tap() if mobile else trigger.click())
    await expect(dialog).to_be_visible()
    try:
        yield dialog
    finally:
        if await dialog.is_visible():
            close = dialog.get_by_role("button", name="Close", exact=True)
            await (close.tap() if mobile else close.click())
            await expect(dialog).not_to_be_visible()


async def expect_picker_value(picker, value):
    # A custom picker can include its field label before the selected value.
    await expect(picker).to_have_text(re.compile(rf"(?:^|\n){re.escape(value)}$"), use_inner_text=True)


def allowed_reference_url(url):
    try:
        parts = urlsplit(url)
        # Match the full authority so ports and userinfo are excluded, even
        # when urllib would normalize their empty delimiters away.
        return parts.scheme == "https" and parts.netloc.lower() in PUBLIC_HOSTS
    except ValueError:
        return False


class ReferenceRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed_reference_url(newurl):
            raise HTTPError(newurl, code, msg, headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


REFERENCE_OPENER = build_opener(ReferenceRedirect())


def fetch_public(url):
    if not allowed_reference_url(url):
        raise ValueError("Reference fetch requires a public HTTPS URL without credentials or a port")
    request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        response = REFERENCE_OPENER.open(request, timeout=20)
    except HTTPError as error:
        response = error
    with response:
        return response.status, response.headers.get("Content-Type"), response.read()


reference_cache = lru_cache(maxsize=512)(fetch_public)


async def forward_reference(route):
    # Chromium in CI may have a different trust store. urllib uses the OS
    # trust and proxy configuration without disabling certificate validation.
    url = route.request.url
    if not allowed_reference_url(url) or route.request.method != "GET":
        await route.abort()
        return
    try:
        fetch = reference_cache if "/_next/static/" in url or "fonts.gstatic.com" in url else fetch_public
        status, content_type, body = await asyncio.to_thread(fetch, url)
        await route.fulfill(status=status, content_type=content_type, body=body)
    except OSError:
        await route.abort()


class Recorder:
    def __init__(self, page, directory):
        self.page = page
        self.directory = directory
        self.report = {}
        directory.mkdir(parents=True, exist_ok=True)

    async def still(self, name, *, animations="allow"):
        return await self.page.screenshot(path=self.directory / f"{name}.png", animations=animations)

    async def transition(self, name, action):
        cdp = await self.page.context.new_cdp_session(self.page)
        frames = []
        started = float("inf")

        async def record(frame):
            timestamp = frame["metadata"].get("timestamp", time())
            if timestamp >= started:
                frames.append((round((timestamp - started) * 1000), frame["data"]))
            await cdp.send("Page.screencastFrameAck", {"sessionId": frame["sessionId"]})

        cdp.on("Page.screencastFrame", record)
        await cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 85, "everyNthFrame": 1})
        try:
            started = time()
            await action()
            await asyncio.sleep(0.5)
        finally:
            await cdp.send("Page.stopScreencast")
            await cdp.detach()
        if not frames:
            raise RuntimeError(f"Chromium did not emit frames for {name}")
        frames.sort()
        raw = self.directory / name
        raw.mkdir(exist_ok=True)
        for i, (_, data) in enumerate(frames):
            (raw / f"{i:03}.jpg").write_bytes(base64.b64decode(data))
        for i, offset in enumerate(FRAMES_MS):
            _, data = min(frames, key=lambda frame: abs(offset - frame[0]))
            with Image.open(BytesIO(base64.b64decode(data))) as image:
                image.save(self.directory / f"{name}-{i:02}.png")
        self.report[name] = [stamp for stamp, _ in frames]


async def initial_scene(rec, theme, preview, dock, picker, cards, frame=None):
    await rec.page.evaluate("document.fonts.ready.then(() => undefined)")
    if frame is not None:
        await frame.locator("html").evaluate("() => document.fonts.ready.then(() => undefined)")
    geometry = {"theme_trigger": await picker.bounding_box(), "preview": await preview.bounding_box(),
                "customizer": await dock.bounding_box(), "cards": {}}
    name = "initial" if theme == "light" else "initial-dark"
    rec.report["initial_geometry"] = geometry
    rec.report["assets"] = await rec.page.evaluate(r"""() => [...new Set(
        performance.getEntriesByType("resource").map(entry => new URL(entry.name).pathname)
            .filter(path => /\.(?:js|css|wasm)$/.test(path)).map(path => path.split("/").pop())
    )].sort()""")
    data = await rec.still(name, animations="disabled")
    crop = rec.directory / f"{name}-cards"
    crop.mkdir(exist_ok=True)
    bounds = geometry["preview"]
    with Image.open(BytesIO(data)) as image:
        for key, card in cards.items():
            if await card.count() == 0:
                geometry["cards"][key] = {"bounds": None, "visible_fraction": 0}
                continue
            box = await card.bounding_box()
            geometry["cards"][key] = {"bounds": box, "visible_fraction": 0}
            if box is None or box["width"] <= 0 or box["height"] <= 0:
                continue
            left = max(0, round(box["x"]), round(bounds["x"]))
            top = max(0, round(box["y"]), round(bounds["y"]))
            right = min(image.width, round(box["x"] + box["width"]), round(bounds["x"] + bounds["width"]))
            bottom = min(image.height, round(box["y"] + box["height"]), round(bounds["y"] + bounds["height"]))
            if right > left and bottom > top:
                image.crop((left, top, right, bottom)).save(crop / f"{key}.png")
                fraction = (right - left) * (bottom - top) / (box["width"] * box["height"])
                geometry["cards"][key]["visible_fraction"] = round(min(1, fraction), 3)


async def capture_preview_two(rec, mobile, theme, viewport, reference_frame=None):
    page = rec.page
    reference = reference_frame is not None
    selected_attribute = "data-active" if reference else "aria-pressed"
    second = page.get_by_role("button", name="02" if reference else "Preview 02", exact=True)
    first = page.get_by_role("button", name="01" if reference else "Preview 01", exact=True)
    await (second.tap() if mobile else second.click())
    await expect(second).to_have_attribute(selected_attribute, "true")
    if reference:
        await expect(reference_frame.get_by_text("Environment Variables", exact=True)).to_be_attached(timeout=30000)
        await reference_frame.locator("html").evaluate("() => document.fonts.ready.then(() => undefined)")
    else:
        showcase = page.get_by_test_id("create-showcase-preview")
        await expect(showcase).to_be_visible()
        for card in ("style-overview", "typography-specimen", "icon-grid", "ui-elements", "environment-variables"):
            await expect(showcase.get_by_test_id(f"create-{card}")).to_be_attached()
    name = "preview-02" if theme == "light" else "preview-02-dark"
    rec.report["preview_02_geometry"] = {"preview": await viewport.bounding_box()}
    await rec.still(name, animations="disabled")
    if theme == "light":
        await (first.tap() if mobile else first.click())
        await expect(first).to_have_attribute(selected_attribute, "true")


async def reference_case(rec, mobile, theme="light"):
    page = rec.page
    await page.context.route("**/*", forward_reference)
    await page.goto(REFERENCE, wait_until="domcontentloaded")
    welcome = page.get_by_role("button", name="Get Started", exact=True)
    picker = page.get_by_role("button", name=re.compile("^Theme\\s+Neutral$"))
    await expect(welcome.or_(picker)).to_be_visible(timeout=30000)
    if await welcome.is_visible():
        await welcome.click()
        await expect(welcome).not_to_be_visible()
    await expect(picker).to_be_visible()
    frame = page.frame_locator("iframe").first
    preview = frame.get_by_text("Contribution History", exact=True)
    await expect(preview).to_be_visible(timeout=30000)
    await expect(frame.locator("html")).to_have_class(re.compile(r"\b" + theme + r"\b"))
    # The contribution card heading mounts before its chart paints.
    chart = frame.locator('[data-slot="card"]').filter(has_text="Contribution History").first
    await expect(chart.locator(".recharts-bar-rectangle").first).to_be_visible(timeout=10000)
    await chart.evaluate("""card => new Promise((resolve, reject) => {
        const started = performance.now();
        let previous = "", settled = started;
        function sample(now) {
            const sizes = [...card.querySelectorAll(".recharts-bar-rectangle")]
                .map(bar => bar.getBoundingClientRect().height.toFixed(2)).join(",");
            if (sizes !== previous) {
                previous = sizes;
                settled = now;
            }
            if (sizes && now - settled >= 200) return resolve();
            if (now - started > 5000) return reject(new Error("Contribution chart did not settle"));
            requestAnimationFrame(sample);
        }
        requestAnimationFrame(sample);
    })""")
    cards = {key: frame.locator('[data-slot="card"]').filter(has_text=label).first
             for key, label in CARDS.items()}
    dock = picker.locator('xpath=ancestor::*[@data-slot="card"][1]')
    viewport = page.locator("iframe").first
    await initial_scene(rec, theme, viewport, dock, picker, cards, frame)
    await capture_preview_two(rec, mobile, theme, viewport, frame)
    if theme == "dark":
        return
    await expect(preview).to_be_visible(timeout=30000)
    if mobile:
        strip = picker.locator('xpath=ancestor::*[@data-slot="card-content"][1]')
        style = page.get_by_role("button", name="Style Nova", exact=True)
        await record_touch_dock(rec, strip, style, page.locator("iframe").first)
    await rec.transition("theme-open", picker.tap if mobile else picker.click)
    blue = page.get_by_text("Blue", exact=True).last
    await expect(blue).to_be_visible(timeout=8000)
    rec.report["blue_option"] = await blue.bounding_box()
    await rec.transition("theme-blue", blue.tap if mobile else blue.click)
    await expect(page.get_by_role("button", name=re.compile("^Theme\\s+Blue$"))).to_be_visible()
    await expect(preview).to_be_visible(timeout=30000)
    await rec.still("theme-blue-settled")
    if not mobile:
        await page.keyboard.press("Escape")
        await rec.transition("export-open", page.get_by_role("button", name="Get Code", exact=True).last.click)
        dialog = page.get_by_role("dialog").last
        await expect(dialog).to_be_visible()
        rec.report["export_geometry"] = await dialog.bounding_box()
        await rec.still("export-settled")


async def drag(page, start, end):
    cdp = await page.context.new_cdp_session(page)
    try:
        for i in range(11):
            x, y = (round(a + (b - a) * i / 10) for a, b in zip(start, end))
            await cdp.send("Input.dispatchTouchEvent", {
                "type": "touchStart" if i == 0 else "touchMove",
                "touchPoints": [{"x": x, "y": y}],
            })
            await asyncio.sleep(0.012)
        await cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    finally:
        await cdp.detach()


async def swipe(page, x, start, end):
    await drag(page, (x, start), (x, end))


async def record_touch_dock(rec, strip, style, preview):
    await strip.scroll_into_view_if_needed()
    page = rec.page
    before = await style.bounding_box()
    canvas_before = await preview.bounding_box()
    box = await strip.bounding_box()
    if not box or not before or not canvas_before:
        raise AssertionError("Missing Create dock or preview bounds")
    left = max(0, box["x"]) + 18
    right = min(page.viewport_size["width"], box["x"] + box["width"]) - 18
    y = min(page.viewport_size["height"] - 5, box["y"] + box["height"] / 2)
    await rec.transition("dock-swipe", lambda: drag(page, (right, y), (left, y)))
    after = await style.bounding_box()
    canvas_after = await preview.bounding_box()
    if not after or before["x"] - after["x"] < 24:
        raise AssertionError(f"Horizontal touch did not move the picker strip: {before} -> {after}")
    if not canvas_after or abs(canvas_before["y"] - canvas_after["y"]) > 2:
        raise AssertionError(f"Horizontal touch moved the preview vertically: {canvas_before} -> {canvas_after}")
    rec.report["dock_swipe_geometry"] = {"style_before": before, "style_after": after,
                                        "preview_before": canvas_before, "preview_after": canvas_after}


async def native_case(rec, origin, mobile, theme="light"):
    page = rec.page
    # NSH explicitly boots the site in light mode. Apply the site theme before
    # mounting Create so its default preview inherits the chosen appearance.
    route = "/create" if theme == "light" else "/"
    await page.goto(origin.rstrip("/") + route, wait_until="domcontentloaded")
    if theme == "dark":
        toggle = page.get_by_role("button", name="Theme", exact=True)
        await expect(toggle).to_be_visible(timeout=45000)
        if not await page.locator(".nsh-scheme-dark").count():
            await (toggle.tap() if mobile else toggle.click())
        launcher = page.get_by_role("button", name="New", exact=True)
        await expect(launcher).to_be_visible()
        await (launcher.tap() if mobile else launcher.click())
    preview = page.get_by_test_id("create-theme-preview")
    await expect(preview).to_be_visible(timeout=45000)
    # The layout viewport keeps its bounds while the preview content scrolls.
    viewport = page.get_by_test_id("create-preview-viewport").or_(preview).first
    dock = page.get_by_test_id("create-dock").or_(page.get_by_test_id("create-customizer")).first
    if theme == "dark":
        await expect(page.locator(".nsh-scheme-dark").first).to_be_attached()
        async with create_settings(page, mobile) as settings:
            await expect_picker_value(settings.get_by_role("combobox", name="Appearance", exact=True), "Dark")
    picker = page.get_by_role("combobox", name="Theme", exact=True)
    await expect(picker).to_have_count(1)
    cards = {key: page.get_by_test_id(f"create-{key}-card") for key in CARDS}
    await initial_scene(rec, theme, viewport, dock, picker, cards)
    geometry = rec.report["initial_geometry"]
    missing = [key for key, state in geometry["cards"].items() if state["bounds"] is None]
    if missing or geometry["cards"]["contribution"]["visible_fraction"] < 0.75:
        raise AssertionError(f"Create dashboard is missing its initial cards: {missing or geometry['cards']}")
    await capture_preview_two(rec, mobile, theme, viewport)
    if theme == "dark":
        return
    await expect(cards["contribution"]).to_be_visible()
    if mobile:
        if geometry["preview"]["y"] + geometry["preview"]["height"] > geometry["customizer"]["y"]:
            raise AssertionError("The mobile preview should be above the customizer")
        if geometry["customizer"]["y"] >= page.viewport_size["height"]:
            await swipe(page, 12, 720, 320)
        await record_touch_dock(rec, page.get_by_test_id("create-customizer"),
                                page.get_by_role("combobox", name="Style", exact=True), viewport)
    await rec.transition("theme-open", picker.tap if mobile else picker.click)
    blue = page.get_by_role("option", name="Blue", exact=True)
    await expect(blue).to_be_visible()
    rec.report["blue_option"] = await blue.bounding_box()
    await rec.transition("theme-blue", blue.tap if mobile else blue.click)
    await expect(blue).not_to_be_visible()
    await expect_picker_value(picker, "Blue")
    await rec.still("theme-blue-settled")
    trigger = page.get_by_role("button", name="Get code", exact=True)
    await rec.transition("export-open", trigger.tap if mobile else trigger.click)
    export = page.get_by_role("dialog", name="Get code")
    await expect(export).to_be_visible()
    rec.report["export_geometry"] = await export.bounding_box()
    await rec.still("export-settled")
    if not mobile:
        await page.keyboard.press("Escape")
        await expect(export).not_to_be_visible()
        await expect(page.get_by_role("button", name="Get code", exact=True)).to_be_focused()
    if not mobile:
        await page.get_by_role("button", name="Get code", exact=True).click()
    await expect(export.get_by_role("link", name="Open shadcn registry item")).to_be_attached()
    native_registry = export.get_by_role("link", name="Open Native Shell registry item")
    width, height = page.viewport_size["width"], page.viewport_size["height"]
    if mobile:
        await swipe(page, width // 2, round(height * 0.74), round(height * 0.32))
    else:
        await page.mouse.move(width // 2, round(height * 0.72))
        await page.mouse.wheel(0, 360)
    await native_registry.scroll_into_view_if_needed()
    await expect(native_registry).to_be_in_viewport()
    await rec.still("native-registry-settled")


async def check_breakpoint(browser, origin):
    page = await browser.new_page(viewport={"width": 768, "height": 900})
    try:
        await page.goto(f"{origin.rstrip('/')}/create")
        preview = page.get_by_test_id("create-preview-viewport").or_(page.get_by_test_id("create-theme-preview")).first
        customizer = page.get_by_test_id("create-dock").or_(page.get_by_test_id("create-customizer")).first
        await expect(preview).to_be_visible(timeout=45000)
        geometry = {}
        for width, height, direction in [(768, 900, "right"), (767, 900, "above"), (390, 844, "above"),
                                         (320, 844, "above"), (844, 390, "above")]:
            await page.set_viewport_size({"width": width, "height": height})
            await page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
            canvas = await preview.bounding_box()
            controls = await customizer.bounding_box()
            geometry[f"{width}x{height}"] = {"preview": canvas, "customizer": controls}
            if not canvas or not controls:
                raise AssertionError(f"Create layout missing at {width}px")
            if direction == "right" and canvas["x"] < controls["x"] + controls["width"]:
                raise AssertionError("The desktop preview should be next to the customizer")
            if direction == "above" and canvas["y"] + canvas["height"] > controls["y"]:
                raise AssertionError("The narrow preview should be above the customizer")
            trigger = page.get_by_role("button", name="Get code", exact=True)
            await expect(trigger).to_have_count(1)
            parent = page.get_by_test_id("docs-header") if 360 <= width < 768 else customizer
            await expect(parent.get_by_role("button", name="Get code", exact=True)).to_be_in_viewport()
            await trigger.click()
            dialog = page.get_by_role("dialog", name="Get code")
            await expect(dialog).to_be_visible()
            await dialog.get_by_role("button", name="Close", exact=True).click()
            await expect(dialog).not_to_be_visible()
            if width == 767:
                # Blocks unmounts the gallery layout without reloading the Web shell.
                for path, target in (("/blocks", page.get_by_test_id("blocks-gallery")), ("/create", preview)):
                    await page.evaluate("""path => {
                        history.pushState(history.state, "", path);
                        dispatchEvent(new PopStateEvent("popstate", {state: history.state}));
                    }""", path)
                    await expect(target).to_be_visible(timeout=30000)
                await expect(dialog).not_to_be_visible()
                await trigger.click()
                await expect(dialog).to_be_visible()
                await page.keyboard.press("Escape")
                await expect(dialog).not_to_be_visible()
        # Move the trigger while the dialog is open, in both directions.
        for width in (390, 768):
            await trigger.click()
            await expect(dialog).to_be_visible()
            await page.set_viewport_size({"width": width, "height": 844})
            parent = page.get_by_test_id("docs-header") if width == 390 else customizer
            active = parent.get_by_role("button", name="Get code", exact=True)
            await expect(active).to_have_count(1)
            await page.keyboard.press("Escape")
            await expect(dialog).not_to_be_visible()
            await expect(active).to_be_focused()
        await page.set_viewport_size({"width": 390, "height": 844})
        await page.route("**/*--WebDesigner.*.wasm", lambda route: route.abort())
        await page.reload()
        failure = page.get_by_test_id("load-error")
        await expect(failure.get_by_text("Could not load this page")).to_be_visible(timeout=15000)
        await expect(trigger).to_have_count(0)
        await page.unroute("**/*--WebDesigner.*.wasm")
        await failure.get_by_role("button", name="Try again").click()
        await expect(preview).to_be_visible(timeout=30000)
        await expect(failure).to_have_count(0)
        return geometry
    finally:
        await page.close()


def contact_sheet(directory, profile, transition):
    thumbs = []
    for source in ("shadcn", "nsh"):
        for i in range(len(FRAMES_MS)):
            path = directory / profile / source / f"{transition}-{i:02}.png"
            if path.exists():
                with Image.open(path) as image:
                    thumb = image.convert("RGB")
                    thumb.thumbnail((250, 270))
                    thumbs.append((source, i, thumb))
    if not thumbs:
        return
    rows = list(dict.fromkeys(source for source, _, _ in thumbs))
    result = Image.new("RGB", (250 * len(FRAMES_MS), len(rows) * 300), "white")
    labels = ImageDraw.Draw(result)
    for source, i, thumb in thumbs:
        x, y = i * 250, rows.index(source) * 300
        labels.text((x + 8, y + 6), f"{source}, frame {i + 1}", fill="black")
        result.paste(thumb, (x + (250 - thumb.width) // 2, y + 22))
    result.save(directory / f"{profile}-{transition}.png")


def compare_page(directory, profile, theme, sources, *, second_preview=False):
    key = "preview_02_geometry" if second_preview else "initial_geometry"
    geometry = []
    for source in ("shadcn", "nsh"):
        report = sources.get(source, {})
        if theme == "dark":
            report = report.get("dark", {})
        geometry.append(report.get("capture", {}).get(key, {}))
    reference_geometry, actual_geometry = geometry
    if not reference_geometry or not actual_geometry:
        return None
    name = "preview-02" if second_preview else "initial"
    if theme == "dark":
        name += "-dark"
    paths = [directory / profile / source / f"{name}.png" for source in ("shadcn", "nsh")]
    if any(not path.is_file() for path in paths):
        return None
    with Image.open(paths[0]) as reference, Image.open(paths[1]) as actual:
        width, height = reference.size
        if actual.size != reference.size:
            raise AssertionError(f"Unmatched screenshot sizes for {profile}/{theme}")
        sheet = Image.new("RGB", (2 * width, height + 28), "white")
        draw = ImageDraw.Draw(sheet)
        draw.text((8, 8), f"shadcn / {theme}", fill="black")
        draw.text((width + 8, 8), f"NSH / {theme}", fill="black")
        sheet.paste(reference, (0, 28))
        sheet.paste(actual, (width, 28))
        variant = "-preview-02" if second_preview else ""
        path = f"{profile}-{theme}{variant}-comparison.png"
        sheet.save(directory / path)
        deltas = {}
        for name in ("preview", "customizer", "theme_trigger"):
            if reference_geometry.get(name) and actual_geometry.get(name):
                deltas[name] = {key: round(actual_geometry[name][key] - number, 2)
                                for key, number in reference_geometry[name].items()}
        return {"screenshot": path, "nsh_minus_reference_px": deltas}


async def main(args, origin):
    async with async_playwright() as p:
        browser = await p.chromium.launch(executable_path=args.chromium)
        outcomes = {}
        sources = args.source or ("shadcn", "nsh")
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "provenance.json").write_text(json.dumps({
            "browser": f"Chromium {browser.version}", "reference": REFERENCE,
            "viewport": {profile: {"width": w, "height": h, "touch": profile == "mobile"}
                         for profile, w, h in PROFILES},
            "device_scale_factor": 1, "themes": ["light", "dark"],
        }, indent=2) + "\n")
        for profile, width, height in PROFILES:
            outcomes[profile] = {}
            for source in sources:
                outcomes[profile][source] = {}
                for theme in ("light", "dark"):
                    context = await browser.new_context(
                        viewport={"width": width, "height": height},
                        has_touch=profile == "mobile",
                        is_mobile=profile == "mobile",
                        device_scale_factor=1,
                        color_scheme=theme,
                        service_workers="block" if source == "shadcn" else "allow",
                    )
                    rec = Recorder(await context.new_page(), args.out / profile / source)
                    result = {"capture": rec.report}
                    try:
                        if source == "shadcn":
                            await reference_case(rec, profile == "mobile", theme)
                        else:
                            await native_case(rec, origin, profile == "mobile", theme)
                    except Exception as exc:
                        result["error"] = str(exc)
                        await rec.still(f"failure-{theme}")
                    finally:
                        if theme == "light":
                            outcomes[profile][source].update(result)
                        else:
                            outcomes[profile][source]["dark"] = result
                        await context.close()
            for transition in ("theme-open", "theme-blue", "export-open", "dock-swipe"):
                contact_sheet(args.out, profile, transition)
            comparisons = {}
            for theme in ("light", "dark"):
                outcome = compare_page(args.out, profile, theme, outcomes[profile])
                if outcome is not None:
                    comparisons[theme] = outcome
                second = compare_page(args.out, profile, theme, outcomes[profile], second_preview=True)
                if second is not None:
                    comparisons[f"{theme}_preview_02"] = second
            if comparisons:
                outcomes[profile]["comparison"] = comparisons
        if "nsh" in sources:
            try:
                outcomes["breakpoint"] = {"nsh": {"geometry": await check_breakpoint(browser, origin)}}
            except Exception as exc:
                outcomes["breakpoint"] = {"nsh": {"error": str(exc)}}
        await browser.close()
        (args.out / "report.json").write_text(json.dumps(outcomes, indent=2) + "\n")
        def failed(result):
            return isinstance(result, dict) and ("error" in result or any(map(failed, result.values())))

        if failed(outcomes):
            raise SystemExit(f"One or more captures failed. Read {args.out / 'report.json'}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--origin")
    target.add_argument("--site", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--chromium")
    parser.add_argument("--source", action="append", choices=["nsh", "shadcn"])
    args = parser.parse_args()
    if not args.site and not args.origin and args.source != ["shadcn"]:
        parser.error("NSH capture requires --origin or --site")
    if args.site:
        from run import serve

        with serve(args.site) as origin:
            asyncio.run(main(args, origin))
    else:
        asyncio.run(main(args, args.origin))
