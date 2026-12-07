"""Capture matched shadcn and NSH Create states at desktop and touch sizes."""

import argparse
import base64
import asyncio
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


def allowed_reference_url(url):
    parts = urlsplit(url)
    return parts.scheme == "https" and parts.hostname in PUBLIC_HOSTS


class ReferenceRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed_reference_url(newurl):
            raise HTTPError(newurl, code, msg, headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


REFERENCE_OPENER = build_opener(ReferenceRedirect())


def fetch_public(url):
    request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        response = REFERENCE_OPENER.open(request, timeout=20)
    except HTTPError as error:
        response = error
    with response:
        return response.status, response.headers.get("Content-Type"), response.read()


async def forward_reference(route):
    # Chromium in CI may have a different trust store. urllib uses the OS
    # trust and proxy configuration without disabling certificate validation.
    if not allowed_reference_url(route.request.url):
        await route.abort()
        return
    try:
        status, content_type, body = await asyncio.to_thread(fetch_public, route.request.url)
        await route.fulfill(status=status, content_type=content_type, body=body)
    except OSError:
        await route.abort()


class Recorder:
    def __init__(self, page, directory):
        self.page = page
        self.directory = directory
        self.report = {}
        directory.mkdir(parents=True, exist_ok=True)

    async def still(self, name):
        await self.page.screenshot(path=self.directory / f"{name}.png")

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


async def reference_case(rec, mobile):
    page = rec.page
    await page.route("**/*", forward_reference)
    await page.goto(REFERENCE, wait_until="domcontentloaded")
    welcome = page.get_by_role("button", name="Get Started", exact=True)
    picker = page.get_by_role("button", name=re.compile("^Theme\\s+Neutral$"))
    await expect(welcome.or_(picker)).to_be_visible(timeout=30000)
    if await welcome.is_visible():
        await welcome.click()
        await expect(welcome).not_to_be_visible()
    await expect(picker).to_be_visible()
    preview = page.frame_locator("iframe").first.get_by_text("Contribution History", exact=True)
    await expect(preview).to_be_visible(timeout=30000)
    await rec.still("initial")
    rec.report["initial_geometry"] = {"theme_trigger": await picker.bounding_box(),
                                      "preview": await page.locator("iframe").first.bounding_box()}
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


async def swipe(page, x, start, end):
    cdp = await page.context.new_cdp_session(page)
    try:
        for i in range(11):
            y = round(start + (end - start) * i / 10)
            await cdp.send("Input.dispatchTouchEvent", {
                "type": "touchStart" if i == 0 else "touchMove",
                "touchPoints": [{"x": x, "y": y}],
            })
            await asyncio.sleep(0.012)
        await cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    finally:
        await cdp.detach()


async def native_case(rec, origin, mobile):
    page = rec.page
    await page.goto(f"{origin.rstrip('/')}/create", wait_until="domcontentloaded")
    await expect(page.get_by_test_id("create-theme-preview")).to_be_visible(timeout=45000)
    await rec.still("initial")
    picker = page.get_by_role("combobox", name="Theme", exact=True)
    if not await picker.count():
        picker = page.get_by_role("button", name="Theme", exact=True)
    await expect(picker).to_have_count(1)
    preview = await page.get_by_test_id("create-theme-preview").bounding_box()
    control = await picker.bounding_box()
    rec.report["initial_geometry"] = {"theme_trigger": control, "preview": preview}
    if mobile:
        if not (preview and control and preview["y"] + preview["height"] < control["y"]):
            raise AssertionError("The mobile preview should be above the customizer")
        if control["y"] >= page.viewport_size["height"]:
            await swipe(page, 12, 720, 320)
    await rec.transition("theme-open", picker.tap if mobile else picker.click)
    blue = page.get_by_role("option", name="Blue", exact=True)
    await expect(blue).to_be_visible()
    rec.report["blue_option"] = await blue.bounding_box()
    await rec.transition("theme-blue", blue.tap if mobile else blue.click)
    await expect(blue).not_to_be_visible()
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
        preview = page.get_by_test_id("create-theme-preview")
        customizer = page.get_by_test_id("create-customizer")
        await expect(preview).to_be_visible(timeout=45000)
        geometry = {}
        for width, direction in [(768, "right"), (767, "above")]:
            await page.set_viewport_size({"width": width, "height": 900})
            await page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
            canvas = await preview.bounding_box()
            controls = await customizer.bounding_box()
            geometry[width] = {"preview": canvas, "customizer": controls}
            if not canvas or not controls:
                raise AssertionError(f"Create layout missing at {width}px")
            if direction == "right" and canvas["x"] < controls["x"] + controls["width"]:
                raise AssertionError("The desktop preview should be next to the customizer")
            if direction == "above" and canvas["y"] + canvas["height"] > controls["y"]:
                raise AssertionError("The narrow preview should be above the customizer")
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
    result = Image.new("RGB", (250 * len(FRAMES_MS), 2 * 300), "white")
    labels = ImageDraw.Draw(result)
    for source, i, thumb in thumbs:
        x, y = i * 250, 0 if source == "shadcn" else 300
        labels.text((x + 8, y + 6), f"{source}, frame {i + 1}", fill="black")
        result.paste(thumb, (x + (250 - thumb.width) // 2, y + 22))
    result.save(directory / f"{profile}-{transition}.png")


async def main(args):
    async with async_playwright() as p:
        browser = await p.chromium.launch(executable_path=args.chromium)
        outcomes = {}
        for profile, width, height in PROFILES:
            outcomes[profile] = {}
            for source in ("shadcn", "nsh"):
                context = await browser.new_context(
                    viewport={"width": width, "height": height},
                    has_touch=profile == "mobile",
                    is_mobile=profile == "mobile",
                    device_scale_factor=1,
                )
                rec = Recorder(await context.new_page(), args.out / profile / source)
                try:
                    if source == "shadcn":
                        await reference_case(rec, profile == "mobile")
                    else:
                        await native_case(rec, args.origin, profile == "mobile")
                    outcomes[profile][source] = {"capture": rec.report}
                except Exception as exc:
                    outcomes[profile][source] = {"capture": rec.report, "error": str(exc)}
                    await rec.still("failure")
                finally:
                    await context.close()
            for transition in ("theme-open", "theme-blue", "export-open"):
                contact_sheet(args.out, profile, transition)
        try:
            outcomes["breakpoint"] = {"nsh": {"geometry": await check_breakpoint(browser, args.origin)}}
        except Exception as exc:
            outcomes["breakpoint"] = {"nsh": {"error": str(exc)}}
        await browser.close()
        (args.out / "report.json").write_text(json.dumps(outcomes, indent=2) + "\n")
        if any("error" in source for profile in outcomes.values() for source in profile.values()):
            raise SystemExit(f"One or more captures failed. Read {args.out / 'report.json'}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--chromium")
    asyncio.run(main(parser.parse_args()))
