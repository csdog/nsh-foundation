"""Measure package size, cold client footprint and interactions across the Web gallery."""

import argparse
import asyncio
from contextlib import contextmanager
from functools import partial
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import platform
import statistics
from threading import Thread

from playwright.async_api import async_playwright, expect

from create_options import PageAudit, choose
from create_perf import (
    START_FRAME_TRACE, TRACK_WASM_MEMORY, artifact_sizes, client_snapshot, frame_trial,
    summarize_frames,
)
from run import LocalGallery


ROUTES = {
    "home": ("/", "drawer-docs-scroll"),
    "accordion": ("/docs/components/accordion", "accordion-docs-scroll"),
    "carousel": ("/docs/components/carousel", "carousel-docs-scroll"),
    "blocks": ("/blocks", "blocks-gallery"),
    "charts": ("/charts", "charts-page"),
    "typeset": ("/typeset", "typeset-preview-scroll"),
    "create": ("/create", "create-theme-preview"),
}
PROFILES = {
    "desktop": {"width": 1440, "height": 1000},
    "phone": {"width": 390, "height": 844},
}


class EncodedGallery(LocalGallery):
    def __init__(self, *args, encoding, **kwargs):
        self.encoding = encoding
        super().__init__(*args, **kwargs)

    def send_head(self):
        path = Path(self.translate_path(self.path))
        suffix = {"br": ".br", "gzip": ".gz"}.get(self.encoding)
        codings = {part.split(";")[0].strip() for part in self.headers.get("Accept-Encoding", "").split(",")}
        if suffix and self.encoding in codings and path.is_file():
            packed = path.with_name(path.name + suffix)
            if packed.is_file():
                stream = packed.open("rb")
                self.send_response(200)
                self.send_header("Content-Type", self.guess_type(str(path)))
                self.send_header("Content-Encoding", self.encoding)
                self.send_header("Content-Length", str(os.fstat(stream.fileno()).st_size))
                self.send_header("Vary", "Accept-Encoding")
                self.end_headers()
                return stream
        return super().send_head()


@contextmanager
def serve(site, encoding):
    if not (site / "index.html").is_file():
        raise ValueError(f"Build the gallery first: {site}")
    handler = partial(EncodedGallery, directory=site, encoding=encoding)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        worker = Thread(target=server.serve_forever)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            worker.join()


async def scroll_case(page, root, cdp, touch):
    handle = await root.evaluate_handle("""root => [root, ...root.querySelectorAll('*')]
        .filter(node => node.scrollHeight - node.clientHeight > 80 &&
            node.clientHeight > 120 &&
            ['auto', 'scroll'].includes(getComputedStyle(node).overflowY))
        .sort((a, b) => b.clientWidth * b.clientHeight - a.clientWidth * a.clientHeight)[0]""")
    scroller = handle.as_element()
    if scroller is None:
        raise AssertionError("No vertical scroll surface was found")
    rectangle = await scroller.bounding_box()
    viewport = page.viewport_size
    x = min(viewport["width"] - 12, rectangle["x"] + rectangle["width"] - 22)
    top = max(20, rectangle["y"])
    bottom = min(viewport["height"], rectangle["y"] + rectangle["height"])
    center = (top + bottom) / 2
    await page.evaluate(START_FRAME_TRACE)
    if touch:
        for direction in (-1, 1, -1):
            start = center - direction * 95
            await cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": start}]})
            for step in range(1, 13):
                await cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [
                    {"x": x, "y": start + direction * step * 16},
                ]})
            await cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    else:
        await page.mouse.move(x, center)
        for dy in (65,) * 10 + (-65,) * 10 + (65,) * 10:
            await page.mouse.wheel(0, dy)
            await asyncio.sleep(0.04)
    await asyncio.sleep(0.25)
    frames = await page.evaluate("() => window.finishCreateFrameTrace()")
    offset = await scroller.evaluate("element => element.scrollTop")
    if abs(offset) < 10:
        raise AssertionError(f"Gesture did not scroll the measured surface: {offset}")
    return {"scroll_final_px": round(offset, 1), **summarize_frames(frames)}


async def desktop_create(page, origin, output):
    worker = PageAudit(page, "nsh", "desktop", output, origin)
    picker = worker.picker("Icon library")
    glyph = page.get_by_test_id("create-transaction-icon").first.locator("img")
    selected = await glyph.get_attribute("src")
    await worker.opened(picker)
    points = []
    for name in ("Hugeicons", "Tabler"):
        bounds = await (await worker.row("Icon library", name)).bounding_box()
        points.append((bounds["x"] + 3, bounds["y"] + bounds["height"] / 2))
    frames = await frame_trial(page, points)
    await expect(glyph).not_to_have_attribute("src", selected)
    await worker.close_menu()
    await expect(glyph).to_have_attribute("src", selected)
    return frames


async def phone_create(page, origin, output):
    worker = PageAudit(page, "nsh", "mobile", output, origin)
    glyph = page.get_by_test_id("create-transaction-icon").first.locator("img")
    selected = await glyph.get_attribute("src")
    await page.evaluate(START_FRAME_TRACE)
    for library in ("Hugeicons", "Lucide") * 4:
        await choose(worker, "Icon library", library)
        if library == "Lucide":
            await expect(glyph).to_have_attribute("src", selected)
        else:
            await expect(glyph).not_to_have_attribute("src", selected)
    return summarize_frames(await page.evaluate("() => window.finishCreateFrameTrace()"))


async def trial(browser, origin, profile, case, output, network):
    touch = profile == "phone"
    context = await browser.new_context(
        viewport=PROFILES[profile], device_scale_factor=1, is_mobile=touch, has_touch=touch,
        locale="en-US", timezone_id="UTC", color_scheme="light", service_workers="block",
    )
    await context.add_init_script(TRACK_WASM_MEMORY)
    page = await context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda message: errors.append(message.text) if (
        "Failed to decode downloaded font" in message.text or "OTS parsing error" in message.text
    ) else None)
    cdp = await context.new_cdp_session(page)
    try:
        if network:
            await cdp.send("Network.enable")
            await cdp.send("Network.emulateNetworkConditions", {
                "offline": False,
                "latency": network["latency_ms"],
                "downloadThroughput": int(network["download_mbps"] * 1_000_000 / 8),
                "uploadThroughput": -1,
            })
        route, test_id = ROUTES[case]
        response = await page.goto(origin + route, wait_until="domcontentloaded")
        assert response and response.ok, route
        root = page.get_by_test_id(test_id)
        await expect(root).to_be_visible(timeout=30000)
        await page.evaluate("document.fonts.ready")
        ready_ms = await page.evaluate("() => Math.round(performance.now())")
        await asyncio.sleep(0.45)
        client = await client_snapshot(page, cdp)
        client["navigation"] = await page.evaluate("""() => {
            const entry = performance.getEntriesByType('navigation')[0];
            return {encoded_body_bytes: entry.encodedBodySize, transfer_bytes: entry.transferSize};
        }""")
        client["fonts"] = await page.evaluate("""() => performance.getEntriesByType('resource')
            .filter(entry => /[.](ttf|otf|woff2?)$/i.test(new URL(entry.name).pathname))
            .map(entry => ({path: new URL(entry.name).pathname, encoded_bytes: entry.encodedBodySize}))""")
        client["font_faces"] = await page.evaluate(
            "() => [...document.fonts].map(font => ({family: font.family, status: font.status}))"
        )
        if case == "create" and touch:
            activity = "icon_touch_switch"
            frames = await phone_create(page, origin, output)
        elif case == "create":
            activity = "icon_hover"
            frames = await desktop_create(page, origin, output)
        else:
            activity = "scroll"
            frames = await scroll_case(page, root, cdp, touch)
        memory_after = await client_snapshot(page, cdp)
        assert not errors, errors
        return {"activity": activity, "ready_ms": ready_ms, "client": client, "frames": frames, "after": memory_after}
    finally:
        await context.close()


def summary(samples):
    def median(get):
        return statistics.median(get(sample) for sample in samples)

    return {
        "activity": samples[0]["activity"],
        "ready_ms": median(lambda sample: sample["ready_ms"]),
        "encoded_body_bytes": median(lambda sample: sample["client"]["page"]["encoded_body_bytes"]
                                     + sample["client"]["navigation"]["encoded_body_bytes"]),
        "decoded_body_bytes": median(lambda sample: sample["client"]["page"]["decoded_body_bytes"]),
        "transfer_bytes": median(lambda sample: sample["client"]["page"]["transfer_bytes"]
                                 + sample["client"]["navigation"]["transfer_bytes"]),
        "font_count": median(lambda sample: len(sample["client"]["fonts"])),
        "font_bytes": median(lambda sample: sum(font["encoded_bytes"] for font in sample["client"]["fonts"])),
        "v8_used_bytes": median(lambda sample: sample["client"]["heap"]["usedSize"]),
        "wasm_linear_bytes": median(lambda sample: sample["client"]["page"]["exported_wasm_linear_bytes"] or 0),
        "post_v8_used_bytes": median(lambda sample: sample["after"]["heap"]["usedSize"]),
        "post_wasm_linear_bytes": median(lambda sample: sample["after"]["page"]["exported_wasm_linear_bytes"] or 0),
        "fps": median(lambda sample: sample["frames"]["fps"]),
        "p95_ms": median(lambda sample: sample["frames"]["p95_ms"]),
    }


async def run(args):
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(executable_path=args.chromium, args=["--no-sandbox"])
        try:
            with serve(args.site, args.encoding) as origin:
                result = {"browser": browser.version, "os": platform.platform(), "encoding": args.encoding,
                          "network": args.network,
                          "artifact": artifact_sizes(args.site), "profiles": {}}
                for profile in args.profile or PROFILES:
                    measurements = {}
                    for case in args.case or ROUTES:
                        samples = [
                            await trial(browser, origin, profile, case, args.out.parent, args.network)
                            for _ in range(args.trials)
                        ]
                        measurements[case] = {"summary": summary(samples), "trials": samples}
                        print(profile, case, measurements[case]["summary"], flush=True)
                    result["profiles"][profile] = measurements
        finally:
            await browser.close()
    args.out.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    parser.add_argument("--encoding", choices=("identity", "gzip", "br"), default="gzip")
    parser.add_argument("--profile", choices=PROFILES, action="append")
    parser.add_argument("--case", choices=ROUTES, action="append")
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--download-mbps", type=float)
    parser.add_argument("--latency-ms", type=float, default=0)
    args = parser.parse_args()
    if args.trials < 1:
        parser.error("--trials must be positive")
    if args.latency_ms < 0 or (args.download_mbps is not None and args.download_mbps <= 0):
        parser.error("download speed must be positive and latency cannot be negative")
    if args.latency_ms and args.download_mbps is None:
        parser.error("--latency-ms requires --download-mbps")
    args.network = ({"download_mbps": args.download_mbps, "latency_ms": args.latency_ms}
                    if args.download_mbps else None)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    asyncio.run(run(args))
