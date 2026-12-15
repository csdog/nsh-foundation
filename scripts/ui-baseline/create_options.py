"""Capture option-by-option Create comparisons using the packaged Sites build."""

import argparse
from contextlib import nullcontext
import asyncio
import base64
import io
import json
import re
from pathlib import Path
from time import time

from PIL import Image
from playwright.async_api import TimeoutError as PlaywrightTimeout, async_playwright, expect

from create_comparison import create_settings, PROFILES, REFERENCE, forward_reference, swipe
from run import serve


# Changing a base color replaces the neutral Theme and Chart Color entries.
# Keep these dependent groups separate from the default color menus.
DESIGN = [
    ("Radius", "Radius"),
    ("Menu color", "Menu"),
    ("Menu accent", "Menu Accent"),
    ("Icon library", "Icon Library"),
    ("Body font", "Font"),
    ("Heading font", "Heading"),
    ("Style", "Style"),
    ("Theme", "Theme"),
    ("Chart color", "Chart Color"),
    ("Base color", "Base Color"),
]
PROJECT = ["Framework", "Project layout", "Package manager", "Starter"]
LOCAL = ["Component library", "Direction", "Button cursor", "Preview", "Appearance", "Zoom"]
SUBTITLES = {"Default / Solid": "Default", "Default / Translucent": "Default translucent",
             "Inverted / Solid": "Inverted", "Inverted / Translucent": "Inverted translucent"}
FONT_FIELDS = {"Body font", "Heading font"}
BASE_FAMILIES = {"stone", "zinc", "mauve", "olive", "mist", "taupe"}


def slug(label):
    return re.sub("[^a-z0-9]+", "-", label.lower()).strip("-")


def check_report(report):
    def errors(section, path):
        if isinstance(section, dict):
            for key, value in section.items():
                if key == "error":
                    yield "/".join(path), value
                else:
                    yield from errors(value, (*path, key))

    failures = dict(errors(report, ()))
    if failures:
        print(json.dumps(failures, indent=2))
        raise SystemExit(1)


def label_for(source, field, text, snapshot=""):
    if source == "shadcn":
        text = re.sub(r"\s+Aa$", "", text)
        text = re.sub(r"^Aa\s+", "", text)
        if field == "Heading font" and ("inherit" in text.casefold() or "inherit" in snapshot.casefold()):
            return "Inherit"
        text = SUBTITLES.get(text, text)
    return text


async def choose(worker, field, name):
    async with worker.settings(field):
        picker = worker.picker(field)
        if await worker.selected(field, picker) == name:
            return
        await worker.opened(picker)
        await worker.press(await worker.row(field, name))
        await expect(worker.menu()).not_to_be_visible(timeout=4200)
        actual = await worker.selected(field, picker)
        assert actual == name, (field, name, actual)


class Capture:
    def __init__(self, page, destination):
        self.page = page
        self.destination = destination
        self.frames = []
        self.started = None
        self.cdp = None

    async def start(self):
        self.cdp = await self.page.context.new_cdp_session(self.page)
        self.cdp.on("Page.screencastFrame", self.record)
        await self.cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 57, "everyNthFrame": 1})

    async def record(self, frame):
        try:
            await self.cdp.send("Page.screencastFrameAck", {"sessionId": frame["sessionId"]})
        except Exception:
            return
        stamp = frame["metadata"].get("timestamp", time())
        if self.started is not None and stamp >= self.started:
            self.frames.append((round((stamp - self.started) * 1000), frame["data"]))

    def save(self, filename, data):
        path = self.destination / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(io.BytesIO(data)) as image:
            image.thumbnail((560, 640))
            image.save(path, format="WEBP", quality=59, method=2)
        return filename

    async def photo(self, filename):
        data = await self.page.screenshot(type="jpeg", quality=75, timeout=12000)
        return self.save(filename, data)

    async def action(self, prefix, action, settle):
        self.frames = []
        self.started = time()
        try:
            await action()
            await settle()
            await asyncio.sleep(0.18)
        finally:
            self.started = None
        times = []
        for index, (stamp, data) in enumerate(self.frames):
            if index in {0, len(self.frames) // 2, len(self.frames) - 1}:
                file = self.save(f"{prefix}/frame-{index:02}.webp", base64.b64decode(data))
                times.append({"ms": stamp, "file": file})
        stable = await self.photo(f"{prefix}/settled.webp")
        return {"frames": times, "settled": stable, "emitted": len(self.frames)}

    async def end(self):
        await self.cdp.send("Page.stopScreencast")
        await self.cdp.detach()


class PageAudit:
    def __init__(self, page, source, profile, destination, origin):
        self.page = page
        self.source = source
        self.mobile = profile == "mobile"
        self.origin = origin
        self.capture = Capture(page, destination)
        self.profile = profile
        self.results = {}

    async def press(self, node):
        await (node.tap(timeout=8000) if self.mobile else node.click(timeout=8000))

    def settings(self, field):
        if self.source == "nsh" and field in LOCAL:
            return create_settings(self.page, self.mobile)
        return nullcontext()

    def picker(self, field, upstream=None):
        if self.source == "nsh":
            return self.page.get_by_role("combobox", name=field, exact=True)
        label = upstream or field
        pattern = "^" + re.escape(label) + r"\s"
        if label == "Menu":
            pattern += r"(?!Accent\b)"
        if label == "Base":
            pattern += r"(?!Color\b)"
        return self.page.get_by_role("button", name=re.compile(pattern, re.I)).first

    def menu(self):
        if self.source == "nsh":
            return self.page.get_by_role("listbox").last
        return self.page.get_by_role("menu").last

    def choices(self, menu):
        if self.source == "nsh":
            return menu.get_by_role("option")
        return menu.get_by_role("menuitemradio").or_(menu.get_by_role("menuitemcheckbox")).or_(menu.get_by_role("menuitem"))

    async def enter(self):
        if self.source == "nsh":
            await self.page.goto(self.origin+"/create", wait_until="domcontentloaded")
            await expect(self.page.get_by_test_id("create-theme-preview")).to_be_visible(timeout=45000)
        else:
            await self.page.context.route("**/*", forward_reference)
            await self.page.goto(REFERENCE, wait_until="domcontentloaded")
            welcome = self.page.get_by_role("button", name="Get Started", exact=True)
            await expect(welcome.or_(self.picker("Radius"))).to_be_visible(timeout=45000)
            if await welcome.is_visible():
                await self.press(welcome)
                await expect(welcome).not_to_be_visible(timeout=15000)
            await expect(self.page.frame_locator("iframe").first.get_by_text("Contribution History", exact=True)).to_be_visible(timeout=30000)
        await self.capture.start()

    async def close_menu(self):
        if await self.menu().is_visible():
            if self.mobile and self.source == "nsh":
                await self.page.touchscreen.tap(3, 3)
            else:
                await self.page.keyboard.press("Escape")
            await expect(self.menu()).not_to_be_visible(timeout=4200)

    async def scroll_export(self):
        width, height = self.page.viewport_size["width"], self.page.viewport_size["height"]
        if self.mobile:
            await swipe(self.page, width // 2, round(height * 0.74), round(height * 0.32))
        else:
            await self.page.mouse.move(width // 2, round(height * 0.64))
            await self.page.mouse.wheel(0, 350)
        await asyncio.sleep(0.22)

    async def opened(self, picker):
        await self.press(picker)
        await expect(self.menu()).to_be_visible(timeout=7000)

    async def selected(self, field, picker):
        if self.source == "nsh":
            # Native Shell supplies a description when the option label differs
            # from the trigger's text (for example, an inherited heading font).
            value = await picker.evaluate("""element => {
                const description = (element.getAttribute("aria-describedby") || "").split(" ")
                    .map(id => document.getElementById(id)?.textContent?.trim())
                    .filter(Boolean).join(" ");
                // The full label survives truncation in the trigger's painted text.
                const label = element.querySelector(':scope > [data-testid="select-value"]')
                    || element.querySelector(':scope > [aria-hidden="true"] > [aria-label]:nth-child(2)');
                return description || element.getAttribute("aria-valuetext") || label?.getAttribute("aria-label") || "";
            }
            """)
            if not value:
                snapshot = await picker.aria_snapshot()
                value = snapshot.splitlines()[0].partition(": ")[2].strip().strip('"') if snapshot else ""
            if not value:
                lines = (await picker.inner_text()).strip().splitlines()
                if lines:
                    value = lines[1] if len(lines) > 1 else lines[0]
            return SUBTITLES.get(value, value)
        return (await picker.inner_text()).strip().replace("\n", " ")

    async def label(self, option, snapshot=None):
        line = (snapshot or await option.aria_snapshot()).splitlines()[0]
        match = re.search(r'"([^"]+)"',line)
        return match.group(1) if match else (await option.inner_text()).strip()

    async def scroll_choices(self, delta):
        # Native Shell exposes the rows around the scroll window to accessibility.
        # Wheel and touch must reach the canvas instead of scrolling the HTML proxy.
        menu = self.menu()
        await expect(menu).to_be_visible()
        await asyncio.sleep(0.22)
        rect = await menu.bounding_box(timeout=3000)
        width, height = self.page.viewport_size["width"], self.page.viewport_size["height"]
        x = min(width - 5, max(5, round(rect["x"] + rect["width"] / 2)))
        top = max(5, round(rect["y"] + 15))
        edge = min(height - 5, round(rect["y"] + rect["height"] - 15))
        if edge - top < 40:
            raise AssertionError(f"Menu is outside the viewport: {rect}")
        if self.mobile:
            distance = min(abs(delta), edge - top)
            if delta > 0:
                await swipe(self.page, x, edge, edge - distance)
            else:
                await swipe(self.page, x, top, top + distance)
        else:
            await self.page.mouse.move(x, round((top + edge) / 2))
            await self.page.mouse.wheel(0, delta)
        await asyncio.sleep(0.42)

    async def option_records(self, field):
        choices = self.choices(self.menu())
        await expect(choices.first).to_be_attached(timeout=5100)
        for node in await choices.all():
            try:
                snapshot = await node.aria_snapshot(timeout=550)
                display = await self.label(node, snapshot)
                key = label_for(self.source, field, display, snapshot)
                if key and await node.is_enabled(timeout=550):
                    yield display, key
            except PlaywrightTimeout:
                continue

    async def options(self, picker, field):
        await self.opened(picker)
        result = {}
        async for display, key in self.option_records(field):
            result[key] = display
        if self.source == "nsh" and field in FONT_FIELDS:
            for delta in (160, 160, 550, -550, -550):
                await self.scroll_choices(delta)
                async for display, key in self.option_records(field):
                    result.setdefault(key, display)
        return [(display, key) for key, display in result.items()]

    async def row(self, field, key):
        scroll_steps = (-720, -720, 140, 140, 140, 140, 140)
        for attempt in range(len(scroll_steps) + 1):
            menu = self.menu()
            rect = await menu.bounding_box(timeout=3000)
            choices = self.choices(menu)
            direct = menu.get_by_role("option", name=key, exact=True) if self.source == "nsh" else choices.filter(has_text=re.compile(r"^\s*" + re.escape(key) + r"\s*$", re.I))
            candidates = await direct.all()
            if self.source == "shadcn" and not candidates:
                candidates = await choices.all()
            for candidate in candidates:
                try:
                    snapshot = await candidate.aria_snapshot(timeout=750)
                except PlaywrightTimeout:
                    continue
                display = await self.label(candidate, snapshot)
                if label_for(self.source, field, display, snapshot) != key:
                    continue
                if self.source != "nsh" or field not in FONT_FIELDS:
                    return candidate
                try:
                    cell = await candidate.bounding_box(timeout=650)
                except PlaywrightTimeout:
                    continue
                if cell:
                    center = cell["y"] + cell["height"] / 2
                    if max(0, rect["y"]) <= center <= min(self.page.viewport_size["height"], rect["y"] + rect["height"]):
                        return candidate
            if self.source != "nsh" or field not in FONT_FIELDS or attempt == len(scroll_steps):
                break
            await self.scroll_choices(scroll_steps[attempt])
        raise AssertionError(f"Option not reachable in {field}: {key}")

    async def native_radius(self):
        preview=self.page.get_by_test_id("create-theme-preview")
        await preview.scroll_into_view_if_needed(timeout=5000)
        button = self.page.get_by_test_id("create-preview-save-surface")
        if not await button.count():
            button = self.page.get_by_role("button", name="Save changes", exact=True)
        await button.scroll_into_view_if_needed(timeout=5000)
        rect = await button.bounding_box()
        raw = await self.page.screenshot(type="png")
        with Image.open(io.BytesIO(raw)) as image:
            rgb = image.convert("RGB")
            x, y = round(rect["x"]), round(rect["y"])
            width = round(rect["width"])
            if x < 0 or y < 0 or x + width > rgb.width or y + 6 >= rgb.height:
                raise AssertionError(f"Radius specimen outside viewport: {rect}")
            center = rgb.getpixel((x + width // 2, y + 6))
            y = next((j for j in range(y, y+6) if sum(abs(a-b) for a,b in zip(center,rgb.getpixel((x+width//2,j))))<90),y)
            left = next((j for j in range(24) if sum(abs(a-b) for a,b in zip(center,rgb.getpixel((x+j,y))))<150),None)
        if left is None:
            raise AssertionError("Could not identify the button's top edge")
        return left

    async def audit_field(self, field, upstream=None, wanted=None, restore=True):
        picker = self.picker(field, upstream)
        field_id=slug(field)
        info = self.results.setdefault(field, {"options": {}, "menu": None})
        try:
            await expect(picker).to_be_attached(timeout=6500)
            initial = await self.selected(field,picker)
            trigger_path = self.capture.destination / field_id / "trigger.png"
            trigger_path.parent.mkdir(parents=True, exist_ok=True)
            await picker.screenshot(path=trigger_path, animations="disabled")
            info["trigger"] = {"screenshot": str(trigger_path.relative_to(self.capture.destination)),
                               "bounds": await picker.bounding_box()}
            options = await self.options(picker, field)
            menu = self.menu()
            info["available"] = [key for _,key in options]
            info["menu"] = await self.capture.photo(f"{field_id}/menu.webp")
            for display, key in options:
                if wanted is not None and key.casefold() not in wanted:
                    continue
                prefix = f"{field_id}/{slug(key)}"
                try:
                    if not await self.menu().is_visible():
                        await self.opened(picker)
                    row = await self.row(field, key)
                    async def settle():
                        # A picker may stay open after selection, in particular if
                        # choosing its existing value. Read the trigger instead.
                        expected = re.sub(r"\s+Aa$", "", display).strip()
                        if self.source == "nsh":
                            await expect(picker).to_have_accessible_name(field)
                            if expected != await self.selected(field,picker):
                                await asyncio.sleep(0.16)
                            actual=await self.selected(field,picker)
                            if actual != expected:
                                raise AssertionError(f"selected {actual!r}, expected {expected!r}")
                        elif not re.search(re.escape(expected),await self.selected(field,picker),re.I):
                            await asyncio.sleep(0.24)
                            if not re.search(re.escape(expected),await self.selected(field,picker),re.I):
                                raise AssertionError(f"trigger shows {await self.selected(field,picker)!r}, expected {expected!r}")
                    result = await self.capture.action(prefix,lambda: self.press(row),settle)
                    result["selected"] = await self.selected(field,picker)
                    if await menu.is_visible():
                        await self.close_menu()
                    if field=="Radius":
                        if self.source == "nsh":
                            result["button_top_inset_px"] = await self.native_radius()
                        result["preview"] = await self.capture.photo(f"{prefix}/preview.webp")
                        if self.source == "shadcn":
                            ref=self.page.frame_locator("iframe").first
                            result["button_radius"] = await ref.get_by_role("button",name="View Full Report").first.evaluate("button => getComputedStyle(button).borderTopLeftRadius",timeout=5000)
                    info["options"][key]=result
                except Exception as option_error:
                    info["options"][key]={"error":str(option_error).splitlines()[0]}
                    try:
                        await self.capture.photo(f"{prefix}/failure.webp")
                    except Exception:
                        pass
                    try:
                        await self.close_menu()
                    except Exception:
                        pass
                print(self.profile,self.source,field,key,"error" if "error" in info["options"][key] else "ok",flush=True)
            if await self.menu().is_visible():
                await self.close_menu()
            if restore:
                initial_option = None
                for display,key in options:
                    if initial.casefold() == display.casefold() or self.source=="shadcn" and display.casefold() in initial.casefold():
                        initial_option=display
                        break
                if initial_option and initial != await self.selected(field,picker):
                    await self.opened(picker)
                    initial_key = next(key for display, key in options if display == initial_option)
                    await self.press(await self.row(field, initial_key))
                    await self.close_menu()
        except Exception as error:
            info["error"]=str(error).splitlines()[0]
            print(self.profile,self.source,field,info["error"],flush=True)
            try:
                await self.close_menu()
            except Exception:
                pass


async def audit(browser, args, origin, profile, width, height, source):
    mobile = profile=="mobile"
    new_context = await browser.new_context(viewport={"width":width,"height":height},device_scale_factor=1,
                                            has_touch=mobile,is_mobile=mobile,
                                            service_workers="block" if source == "shadcn" else "allow")
    page=await new_context.new_page()
    page.set_default_timeout(8500)
    destination=args.out/profile/source
    destination.mkdir(parents=True,exist_ok=True)
    worker=PageAudit(page,source,profile,destination,origin)
    try:
        await worker.enter()
        # The live settings specimen lets the radius audit measure a single
        # button independently of the dashboard's page geometry.
        if source == "nsh" and (not args.field or "Radius" in args.field):
            await choose(worker, "Preview", "Workspace")
        for field,upstream in DESIGN:
            if args.field and field not in args.field: continue
            await worker.audit_field(field,upstream,args.option)
        if source=="nsh":
            if not args.field or any(field in args.field for field in [*LOCAL, *PROJECT]):
                for field in LOCAL:
                    if not args.field or field in args.field:
                        async with worker.settings(field):
                            await worker.audit_field(field)
                if not args.field or any(field in args.field for field in PROJECT):
                    await worker.press(page.get_by_role("button",name="Get code",exact=True))
                    await expect(page.get_by_role("dialog",name="Get code")).to_be_visible()
                    for field in PROJECT:
                        if not args.field or field in args.field:
                            if field == "Starter":
                                await worker.scroll_export()
                            await worker.audit_field(field)
        elif mobile and (not args.field or "Component library" in args.field):
            await worker.audit_field("Component library","Base")
    except Exception as failure:
        worker.results["error"]=str(failure).splitlines()[0]
    finally:
        (destination/"report.json").write_text(json.dumps(worker.results,indent=2,ensure_ascii=False)+"\n")
        if worker.capture.cdp:
            await worker.capture.end()
        await new_context.close()
    return profile,source,worker.results


async def run(args, origin):
    async with async_playwright() as runner:
        browser=await runner.chromium.launch(executable_path=args.chromium,args=["--no-sandbox"])
        try:
            results=await asyncio.gather(*(audit(browser,args,origin,profile,w,h,source)
                                           for profile,w,h in PROFILES if not args.profile or profile in args.profile
                                           for source in ("nsh","shadcn") if not args.source or source in args.source))
            report={}
            for profile,source,result in results:
                report.setdefault(profile,{})[source]=result
            (args.out/"report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
        finally:
            await browser.close()
    check_report(report)


if __name__ == "__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--site",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--chromium",default="/usr/bin/chromium")
    cli.add_argument("--field",action="append")
    cli.add_argument("--option",action="append",type=str.casefold)
    cli.add_argument("--profile",action="append",choices=["desktop","mobile"])
    cli.add_argument("--source",action="append",choices=["nsh","shadcn"])
    args=cli.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    with serve(args.site) as origin:
        asyncio.run(run(args,origin))
