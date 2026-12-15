"""Benchmark the packaged Create page using Chromium and write raw samples to JSON."""

import argparse
import asyncio
import json
import platform
import statistics
from pathlib import Path

from playwright.async_api import async_playwright, expect

from create_options import PageAudit, choose, serve


VIEWPORT = {"width": 1440, "height": 1000}
ROUTE = "/create"
START = "Lucide"
TARGET = "Hugeicons"

# Keep weak references to exported memories so sampling doesn't extend their
# lifetime. This measures Wasm linear memory separately from the V8 heap.
TRACK_WASM_MEMORY = """(() => {
    const memories = new Set();
    const seen = new WeakSet();
    for (const key of ['instantiate', 'instantiateStreaming']) {
        const original = WebAssembly[key];
        if (!original) continue;
        WebAssembly[key] = function (...args) {
            return Reflect.apply(original, this, args).then(result => {
                const instance = result.instance || result;
                for (const value of Object.values(instance.exports)) {
                    if (!(value instanceof WebAssembly.Memory) || seen.has(value)) continue;
                    seen.add(value);
                    memories.add(new WeakRef(value));
                }
                return result;
            });
        };
    }
    window.createWasmBytes = () => [...memories]
        .map(ref => ref.deref()?.buffer.byteLength || 0)
        .reduce((sum, value) => sum + value, 0);
})();"""

# Observe only the rendered preview, including replacement of the preview root
# itself. Portal menus and the selected label in the dock can change separately.
START_NODE_TRACE = """() => {
    const root = document.querySelector('[data-testid="create-preview-viewport"]');
    if (!root) throw new Error('Missing preview viewport');
    const added = new Set(), removed = new Set(), sources = new Set();
    function addTree(set, node) {
        if (node.nodeType !== Node.ELEMENT_NODE) return;
        set.add(node);
        for (const child of node.querySelectorAll('*')) set.add(child);
    }
    function count(records) {
        for (const record of records) {
            if (record.type === 'attributes') {
                if (record.target.tagName === 'IMG') sources.add(record.target);
                continue;
            }
            for (const node of record.addedNodes) addTree(added, node);
            for (const node of record.removedNodes) addTree(removed, node);
        }
    }
    const observer = new MutationObserver(count);
    observer.observe(root, {subtree: true, childList: true, attributes: true, attributeFilter: ['src']});
    window.finishCreateNodeTrace = () => {
        count(observer.takeRecords());
        observer.disconnect();
        return {
            added: added.size,
            removed: removed.size,
            replaced_or_detached: [...removed].filter(node => !root.contains(node)).length,
            inserted: [...added].filter(node => root.contains(node)).length,
            updated_image_sources: sources.size,
        };
    };
}"""

START_FRAME_TRACE = """() => {
    const frames = [];
    let frame = requestAnimationFrame(function tick(time) {
        frames.push(time);
        frame = requestAnimationFrame(tick);
    });
    window.finishCreateFrameTrace = () => {
        cancelAnimationFrame(frame);
        return frames.slice(1).map((time, index) => time - frames[index]);
    };
}"""


def summarize_frames(intervals):
    ordered = sorted(intervals)
    return {
        "frames": len(intervals),
        "fps": round(1000 / statistics.mean(intervals), 2),
        "median_ms": round(statistics.median(intervals), 2),
        "p95_ms": round(ordered[(95 * len(ordered) - 1) // 100], 2),
        "max_ms": round(max(intervals), 2),
        "over_25ms": sum(value > 25 for value in intervals),
        "intervals_ms": [round(value, 2) for value in intervals],
    }


def artifact_sizes(site):
    files = [path for path in site.rglob("*") if path.is_file()]
    wasm = sorted(site.glob("nsh.*.wasm"))
    if len(wasm) != 1:
        raise ValueError(f"Expected one primary runtime, found {wasm}")
    return {
        "directory_bytes": sum(path.stat().st_size for path in files),
        "file_count": len(files),
        "main_wasm": wasm[0].name,
        "wasm_bytes": {
            coding: Path(str(wasm[0]) + suffix).stat().st_size
            for coding, suffix in (("identity", ""), ("gzip", ".gz"), ("br", ".br"))
        },
    }


async def client_snapshot(page, cdp):
    return {
        "heap": await cdp.send("Runtime.getHeapUsage"),
        "dom": await cdp.send("Memory.getDOMCounters"),
        "page": await page.evaluate("""() => {
            const resources = performance.getEntriesByType('resource');
            return {
                navigation_elapsed_ms: Math.round(performance.now()),
                document_elements: document.querySelectorAll('*').length,
                exported_wasm_linear_bytes: window.createWasmBytes() || null,
                resource_count: resources.length,
                encoded_body_bytes: resources.reduce((n, entry) => n + entry.encodedBodySize, 0),
                decoded_body_bytes: resources.reduce((n, entry) => n + entry.decodedBodySize, 0),
                transfer_bytes: resources.reduce((n, entry) => n + entry.transferSize, 0),
                wasm: resources.filter(entry => new URL(entry.name).pathname.endsWith('.wasm')).map(entry => ({
                    path: new URL(entry.name).pathname,
                    encoded_body_bytes: entry.encodedBodySize,
                    decoded_body_bytes: entry.decodedBodySize,
                })),
            };
        }"""),
    }


async def measure_nodes(page, action):
    await page.evaluate(START_NODE_TRACE)
    await action()
    await page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
    return await page.evaluate("() => window.finishCreateNodeTrace()")


async def frame_trial(page, points):
    await page.evaluate(START_FRAME_TRACE)
    for index in range(40):
        point = points[index % len(points)]
        if point:
            await page.mouse.move(*point)
        await asyncio.sleep(0.05)
    intervals = await page.evaluate("() => window.finishCreateFrameTrace()")
    return summarize_frames(intervals)


async def commit_frames(page, picker, worker, glyph):
    await page.evaluate(START_FRAME_TRACE)
    for _ in range(8):
        before = await glyph.get_attribute("src")
        await picker.press("Enter")
        await expect(worker.menu()).to_be_visible()
        await page.keyboard.press("ArrowDown")
        await page.keyboard.press("Enter")
        await expect(worker.menu()).not_to_be_visible()
        await expect(glyph).not_to_have_attribute("src", before)
        await asyncio.sleep(0.05)
    return summarize_frames(await page.evaluate("() => window.finishCreateFrameTrace()"))


async def trial(browser, origin, output):
    context = await browser.new_context(viewport=VIEWPORT, device_scale_factor=1)
    await context.add_init_script(TRACK_WASM_MEMORY)
    page = await context.new_page()
    cdp = await context.new_cdp_session(page)
    worker = PageAudit(page, "nsh", "desktop", output, origin)
    try:
        await page.goto(origin + ROUTE, wait_until="domcontentloaded")
        glyph = page.get_by_test_id("create-transaction-icon").first.locator("img")
        await expect(glyph).to_be_visible(timeout=45000)
        ready_ms = await page.evaluate("() => Math.round(performance.now())")
        await asyncio.sleep(0.7)
        before = await client_snapshot(page, cdp)
        selected_src = await glyph.get_attribute("src")
        picker = worker.picker("Icon library")
        await worker.opened(picker)
        target = await worker.row("Icon library", TARGET)

        async def hover():
            await target.hover(position={"x": 2, "y": 2})
            await expect(glyph).not_to_have_attribute("src", selected_src)
            assert await worker.selected("Icon library", picker) == START

        async def leave():
            await page.mouse.move(3, 110)
            await expect(glyph).to_have_attribute("src", selected_src)

        async def commit():
            await worker.press(target)
            await expect(worker.menu()).not_to_be_visible()
            await expect(glyph).to_have_attribute("src", hovered_src)
            assert await worker.selected("Icon library", picker) == TARGET

        nodes = {"hover": await measure_nodes(page, hover)}
        hovered_src = await glyph.get_attribute("src")
        nodes["leave"] = await measure_nodes(page, leave)
        await hover()
        nodes["commit_hovered"] = await measure_nodes(page, commit)

        await choose(worker, "Icon library", START)
        await picker.press("Enter")
        await expect(worker.menu()).to_be_visible()

        async def keyboard_commit():
            await page.keyboard.press("ArrowDown")
            await page.keyboard.press("Enter")
            await expect(worker.menu()).not_to_be_visible()
            await expect(glyph).not_to_have_attribute("src", selected_src)
            assert await worker.selected("Icon library", picker) != START

        nodes["commit_keyboard"] = await measure_nodes(page, keyboard_commit)
        await choose(worker, "Icon library", START)
        await worker.opened(picker)
        points = []
        for name in (TARGET, "Tabler"):
            bounds = await (await worker.row("Icon library", name)).bounding_box()
            points.append((bounds["x"] + 3, bounds["y"] + bounds["height"] / 2))
        await page.mouse.move(3, 110)
        frames = {
            "idle": await frame_trial(page, [None]),
            "hover_alternating": await frame_trial(page, points),
        }
        await expect(glyph).not_to_have_attribute("src", selected_src)
        await worker.close_menu()
        frames["keyboard_switch"] = await commit_frames(page, picker, worker, glyph)
        after = await client_snapshot(page, cdp)
        return {"first_preview_ms": ready_ms, "nodes": nodes, "frames": frames, "client_before": before, "client_after": after}
    finally:
        await context.close()


async def run(args, origin):
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(executable_path=args.chromium, args=["--no-sandbox"])
        try:
            trials = [await trial(browser, origin, args.out.parent) for _ in range(args.trials)]
            result = {
                "browser": browser.version,
                "os": platform.platform(),
                "viewport": VIEWPORT,
                "artifact": artifact_sizes(args.site),
                "summary": {
                    "first_preview_ms": statistics.median(trial["first_preview_ms"] for trial in trials),
                    "nodes": {
                        action: {
                            metric: statistics.median(trial["nodes"][action][metric] for trial in trials)
                            for metric in samples
                        }
                        for action, samples in trials[0]["nodes"].items()
                    },
                    "frames": {
                        action: {
                            metric: statistics.median(trial["frames"][action][metric] for trial in trials)
                            for metric in ("fps", "p95_ms", "over_25ms")
                        }
                        for action in trials[0]["frames"]
                    },
                },
                "trials": trials,
            }
        finally:
            await browser.close()
    args.out.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    parser.add_argument("--trials", type=int, default=5)
    args = parser.parse_args()
    if args.trials < 1:
        parser.error("--trials must be positive")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with serve(args.site) as origin:
        asyncio.run(run(args, origin))
