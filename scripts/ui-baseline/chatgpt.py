"""Capture the local Sliding Drawer block with synthetic data, never the source screenshot."""

import argparse
import json
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

from run import compare, serve


def capture(browser, origin, directory, theme):
    page = browser.new_page(
        viewport={"width": 392, "height": 853}, device_scale_factor=1.5,
        has_touch=True, is_mobile=True, locale="zh-CN", color_scheme="light",
        reduced_motion="reduce", service_workers="block",
    )
    # Exercise the app's own theme control. Browser media emulation alone
    # does not set NSH's active appearance for a standalone block.
    page.goto(origin + "/blocks", wait_until="domcontentloaded")
    entry = page.get_by_test_id("blocks-chatgpt")
    entry.wait_for(timeout=60000)
    if theme == "dark":
        page.get_by_test_id("docs-header").get_by_role("button", name="Theme", exact=True).tap()
    entry.tap()
    page.wait_for_url(origin + "/blocks/chatgpt")
    drawer = page.get_by_test_id("chat-history-underlay")
    main = page.get_by_test_id("chat-main-surface")
    new_chat = page.get_by_test_id("app-new-chat")
    new_chat.wait_for()
    page.evaluate("document.fonts.ready")
    page.wait_for_timeout(500)
    # Only geometry is taken from the provided reference, in 392-point coordinates.
    bounds = {key: node.bounding_box() for key, node in (
        ("drawer", drawer), ("page", main), ("new_chat", new_chat),
        ("selected", drawer.get_by_role("button", name="周末旅行计划")),
    )}
    page.screenshot(path=directory / f"drawer-{theme}.png")
    page.get_by_test_id("chat-history-return").tap()
    drawer.wait_for(state="detached")
    page.wait_for_timeout(400)
    bounds["closed"] = main.bounding_box()
    page.screenshot(path=directory / f"closed-{theme}.png")
    for state in ("drawer", "closed"):
        with Image.open(directory / f"{state}-{theme}.png") as image:
            # Mean brightness over the full frame ignores isolated text and icons.
            luminance = image.convert("L").resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))
            bounds[f"{state}_brightness"] = luminance
            if (theme == "dark" and luminance > 95) or (theme == "light" and luminance < 190):
                raise AssertionError(f"{state}-{theme}: unexpected brightness {luminance}")
    page.get_by_role("button", name="打开导航").tap()
    drawer.get_by_role("button", name="搜索").tap()
    page.get_by_label("搜索聊天", exact=True).first.fill("阅读")
    drawer.get_by_role("button", name="整理本周阅读清单和摘要").tap()
    drawer.wait_for(state="detached")
    page.get_by_role("button", name="打开导航").tap()
    new_chat.tap()
    page.get_by_test_id("relay-welcome").wait_for()
    page.close()
    return bounds


def check_drag(browser, origin):
    page = browser.new_page(
        viewport={"width": 392, "height": 853}, device_scale_factor=1.5,
        has_touch=True, is_mobile=True, reduced_motion="no-preference",
    )
    page.goto(origin + "/blocks/chatgpt", wait_until="domcontentloaded")
    page.get_by_test_id("app-new-chat").wait_for()
    client = page.context.new_cdp_session(page)
    positions = {}

    def record(tag):
        positions[tag] = page.evaluate("""() => [
            'chat-main-surface', 'chat-transcript', 'chat-composer'
        ].map(id => document.querySelector('[data-testid="' + id + '"]').getBoundingClientRect().x)""")

    def swipe(tag, start, end):
        def touch(event, x=None):
            client.send("Input.dispatchTouchEvent", {
                "type": event,
                "touchPoints": [] if x is None else [{"x": x, "y": 421, "id": 1}],
            })

        touch("touchStart", start)
        for i in range(1, 11):
            touch("touchMove", start + (end - start) * i / 10)
            page.wait_for_timeout(30)
            if i == 5:
                record(tag + "-mid")
        touch("touchEnd")
        page.wait_for_timeout(550)
        record(tag)

    page.wait_for_timeout(650)
    record("open")
    swipe("short", 354, 340)
    swipe("close", 365, 115)
    swipe("reopen", 7, 258)
    page.close()
    return positions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, default=Path("dist/nsh-foundation"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--chromium", default="/usr/bin/chromium")
    args = parser.parse_args()
    if args.reference and args.reference.resolve() in (
        args.output.resolve(), (args.output / "repeat").resolve()
    ):
        parser.error("Capture into a separate directory to preserve the reference.")
    report = {}
    failures = []
    with serve(args.site.resolve()) as origin, sync_playwright() as pw:
        for folder in (args.output, args.output / "repeat"):
            folder.mkdir(parents=True, exist_ok=True)
            browser = pw.chromium.launch(executable_path=args.chromium)
            for theme in ("light", "dark"):
                bounds = capture(browser, origin, folder, theme)
                report[f"{folder.name}/{theme}"] = bounds
                for name, key, target in [
                    ("drawer", "width", 302), ("page", "x", 302), ("page", "width", 392),
                    ("closed", "x", 0), ("closed", "width", 392),
                    ("new_chat", "width", 106), ("new_chat", "x", 37),
                ]:
                    if abs(bounds[name][key] - target) > 1:
                        failures.append(f"{theme}: {name}.{key} expected {target}")
            if folder == args.output:
                motion = check_drag(browser, origin)
                report["drag"] = motion
                for tag, (x, transcript, composer) in motion.items():
                    if max(abs(x - transcript), abs(x - composer)) > 1:
                        failures.append(f"{tag}: transcript or composer detached")
                    if tag in ("close-mid", "reopen-mid") and not 0 < x < 302:
                        failures.append(f"{tag}: no intermediate movement")
                    if not tag.endswith("-mid") and abs(x - (0 if tag == "close" else 302)) > 1:
                        failures.append(f"{tag}: incorrect resting position")
            browser.close()
    for file in sorted(args.output.glob("*.png")):
        if not file.name.startswith(("drawer-", "closed-")):
            continue
        for label, folder in [("repeat", args.output / "repeat"), ("reference", args.reference)]:
            if folder is None:
                continue
            result = compare(folder / file.name, file, args.output / f"diff-{label}-{file.name}",
                             exact=label == "repeat")
            if result:
                failures.append(f"{label}/{file.name}: {result}")
    report["failures"] = failures
    (args.output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    if failures:
        raise SystemExit("\n".join(failures))


if __name__ == "__main__":
    main()
