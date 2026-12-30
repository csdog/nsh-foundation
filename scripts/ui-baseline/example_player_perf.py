"""Measure real TSX runs in two packaged galleries, including HTTP cache hits."""

import argparse
import json
from contextlib import ExitStack
from pathlib import Path
from statistics import median
from time import monotonic

from playwright.sync_api import sync_playwright

from project_perf import PROFILES, serve
from route_lifecycle import WATCH


def sample(browser, origin, legacy, profile):
    page = browser.new_page(viewport=PROFILES[profile], service_workers="block")
    try:
        page.set_default_timeout(45000)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        session = page.context.new_cdp_session(page)
        session.send("Network.enable")
        transfers = {}
        session.on("Network.responseReceived", lambda e: transfers.update(
            {e["requestId"]: [e["response"]["url"], 0]}
        ))

        def finished(event):
            row = transfers.get(event["requestId"])
            if row:
                row[1] = event["encodedDataLength"]

        session.on("Network.loadingFinished", finished)
        def snapshot(ms):
            rows = [(url, size) for url, size in transfers.values() if url.startswith(origin + "/")]
            return dict(ms=round(ms, 1), bytes=sum(size for _, size in rows),
                        wasm=[url.split("/")[-1] for url, size in rows if url.endswith(".wasm") and size])

        watch = WATCH.replace("drawer-docs-scroll", "accordion-docs-scroll")
        page.add_init_script(f"({watch})();")
        page.goto(origin + "/docs/components/accordion", wait_until="domcontentloaded")
        cold = page.evaluate("homeReady")
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(500)
        results = {"cold": snapshot(cold)}
        transfers.clear()
        start = monotonic()
        page.get_by_text("TSX", exact=True).first.click()
        page.wait_for_function("""() => performance.getEntriesByType('resource')
            .some(r => r.name.includes('/nsh-syntaxes.'))""")
        elapsed = (monotonic() - start) * 1000
        page.wait_for_timeout(200)
        results["tab"] = snapshot(elapsed)
        for action in ("first", "reopen", "variant"):
            variant = action == "variant"
            panel = page.get_by_role("region", name="Basic", exact=True) if variant else page
            if variant:
                panel.get_by_text("TSX", exact=True).click()
            button = panel.get_by_text("Run example", exact=True).first
            button.scroll_into_view_if_needed()
            title = "How do I reset my password?" if variant else "What are your shipping options?"
            transfers.clear()
            start = monotonic()
            button.click()
            slot = panel.locator('[data-testid^="tsx-example-"]').first
            slot.wait_for()
            runner = slot.frame_locator("iframe") if legacy else slot
            runner.get_by_text(title, exact=True).first.wait_for()
            elapsed = round((monotonic() - start) * 1000)
            page.wait_for_timeout(200)
            results[action] = snapshot(elapsed)
            panel.get_by_text("Hide example", exact=True).first.click()
            slot.wait_for(state="detached")
        assert not errors, errors
        return results
    finally:
        page.close()


def run(args):
    with ExitStack() as stack:
        sites = {name: stack.enter_context(serve(path.resolve(), "br"))
                 for name, path in [("before", args.before), ("after", args.after)]}
        pw = stack.enter_context(sync_playwright())
        browser = pw.chromium.launch(executable_path=args.chromium)
        data = {name: [] for name in sites}
        for index in range(args.trials):
            for name in (sites if index % 2 == 0 else reversed(sites)):
                legacy = (getattr(args, name) / "examples/index.html").exists()
                row = sample(browser, sites[name], legacy, args.profile)
                data[name].append(row)
                print(name, row, flush=True)
        for name in sites:
            data[name + "_median"] = {
                action: {key: median(row[action][key] for row in data[name]) for key in ("ms", "bytes")}
                for action in data[name][0]
            }
        data["profile"] = args.profile
        data["chromium"] = browser.version
        args.out.write_text(json.dumps(data, indent=2) + "\n")
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--after", type=Path, required=True)
    parser.add_argument("--profile", choices=PROFILES, default="desktop")
    parser.add_argument("--trials", type=int, default=5)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    options = parser.parse_args()
    if options.trials < 1:
        parser.error("--trials must be positive")
    run(options)
