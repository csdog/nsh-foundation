"""Measure real TSX runs in two packaged galleries, including HTTP cache hits."""

import argparse
import json
from contextlib import ExitStack
from pathlib import Path
from statistics import median
from time import monotonic

from playwright.sync_api import sync_playwright

from project_perf import PROFILES, serve


def sample(browser, origin):
    page = browser.new_page(viewport=PROFILES["desktop"], service_workers="block")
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
        page.goto(origin + "/docs/components/accordion")
        page.get_by_text("TSX", exact=True).first.click()
        page.wait_for_function("""() => performance.getEntriesByType('resource')
            .some(r => r.name.includes('/nsh-syntaxes.'))""")
        results = {}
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
            page.frame_locator("iframe").get_by_text(title, exact=True).first.wait_for()
            elapsed = round((monotonic() - start) * 1000)
            page.wait_for_timeout(200)
            rows = [(url, size) for url, size in transfers.values() if "/examples/" in url]
            results[action] = dict(ms=elapsed, bytes=sum(size for _, size in rows),
                                   wasm=[url.split("/")[-1] for url, size in rows
                                         if url.endswith(".wasm") and size])
            panel.get_by_text("Hide example", exact=True).first.click()
            page.locator("iframe").wait_for(state="hidden")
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
                row = sample(browser, sites[name])
                data[name].append(row)
                print(name, row, flush=True)
        for name in sites:
            data[name + "_median"] = {
                action: {key: median(row[action][key] for row in data[name]) for key in ("ms", "bytes")}
                for action in ("first", "reopen", "variant")
            }
        data["chromium"] = browser.version
        args.out.write_text(json.dumps(data, indent=2) + "\n")
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--after", type=Path, required=True)
    parser.add_argument("--trials", type=int, default=5)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    options = parser.parse_args()
    if options.trials < 1:
        parser.error("--trials must be positive")
    run(options)
