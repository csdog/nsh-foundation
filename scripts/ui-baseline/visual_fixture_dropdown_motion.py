"""Review the real standalone Web Dropdown Menu's opening and closing frames."""

import argparse
import asyncio
from hashlib import file_digest, sha256
from io import BytesIO
import json
from pathlib import Path

from PIL import Image, ImageChops
from playwright.async_api import async_playwright, expect

from run import FIXED_TIME, ROOT, revision, serve
from visual_fixture_web import CANVAS, CASE as STATIC_CASE, FIXTURE


MOTION_CASE = "dropdown-menu-default-motion"
SAMPLES_MS = (0, 25, 50, 75, 100)
CHECKPOINTS = (("before", None), *((phase, ms) for phase in ("opening", "closing") for ms in SAMPLES_MS),
               ("closed", None))
FIND_TRANSITION = """phase => {
    const menu = document.querySelector('[role="menu"]');
    if (!menu) return null;
    // Resolve the committed style before advancing the next app frame.
    getComputedStyle(menu).opacity;
    const animations = menu.getAnimations().filter(a =>
        a instanceof CSSTransition && a.transitionProperty === 'opacity'
        && a.effect.target === menu && a.playState !== 'finished');
    if (animations.length > 1) throw new Error('Multiple popup opacity transitions');
    const animation = animations[0];
    if (!animation) return null;
    const keyframes = animation.effect.getKeyframes();
    const from = Number(keyframes[0].opacity);
    const to = Number(keyframes.at(-1).opacity);
    return (phase === 'opening' ? from < to : from > to) ? animation : null;
}"""


def frame_name(theme, phase, ms):
    suffix = "" if ms is None else f"-{ms:03d}"
    return f"{theme}-{phase}{suffix}.png"


def package_fingerprint(site):
    """Hash the served package's relative paths and file contents in path order."""
    digest = sha256(b"nsh-web-package-v1\0")
    files = 0
    for path in sorted(site.rglob("*"), key=lambda entry: entry.relative_to(site).as_posix()):
        if path.is_symlink():
            raise ValueError(f"A packaged site must not contain a symlink: {path.relative_to(site)}")
        if path.is_dir():
            continue
        if not path.is_file():
            raise ValueError(f"Expected a regular package file: {path.relative_to(site)}")
        name = path.relative_to(site).as_posix().encode("utf-8")
        digest.update(len(name).to_bytes(8, "big"))
        digest.update(name)
        with path.open("rb") as file:
            digest.update(file_digest(file, "sha256").digest())
        files += 1
    return {"format": "nsh-web-package-v1", "sha256": digest.hexdigest(), "files": files}


async def get_opacity_transition(page, phase):
    # Run the app's real requestAnimationFrame callbacks. Keep the independently
    # timed browser transition paused and stay inside the exit's unmount timer.
    for step in range(9):
        if step:
            await page.clock.run_for(8)
        animation = await page.evaluate_handle(FIND_TRANSITION, phase)
        if await animation.evaluate("animation => animation !== null"):
            return animation
        await animation.dispose()
    raise AssertionError(f"The mounted Dropdown Menu never produced its {phase} opacity transition")


async def capture_transition(animation, capture, menu, phase, popup):
    try:
        duration = await animation.evaluate("animation => animation.effect.getTiming().duration")
        if duration != SAMPLES_MS[-1]:
            raise AssertionError(f"Expected a 100 ms Dropdown Menu opacity transition, got {duration}")
        opacities = []
        pictures = []
        for ms in SAMPLES_MS:
            alpha = await animation.evaluate("""(animation, ms) => {
                animation.pause();
                animation.currentTime = ms;
                return Number(getComputedStyle(animation.effect.target).opacity);
            }""", ms)
            bounds = await menu.bounding_box()
            if bounds != popup:
                raise AssertionError(f"Dropdown Menu geometry changed at {phase} {ms} ms: {bounds}, expected {popup}")
            opacities.append(alpha)
            pictures.append(await capture(phase, ms, alpha))
        progress = opacities if phase == "opening" else list(reversed(opacities))
        if not (progress[0] <= 0.001 and progress[-1] >= 0.999
                and all(left < right for left, right in zip(progress, progress[1:]))):
            raise AssertionError(f"Dropdown Menu {phase} opacity did not interpolate between 0 and 1: {opacities}")
        x, y, width, height = (int(popup[key]) for key in ("x", "y", "width", "height"))
        bounds = (x + 1, y + 1, x + width - 1, y + height - 1)
        for left, right in zip(pictures, pictures[1:]):
            diff = ImageChops.difference(left.crop(bounds), right.crop(bounds)).convert("L")
            if diff.histogram()[0] > 0.99 * diff.width * diff.height:
                raise AssertionError(f"Dropdown Menu {phase} opacity changed without a corresponding painted frame")
        await animation.evaluate("animation => animation.finish()")
    finally:
        await animation.dispose()


async def capture_menu(page, output, theme, result):
    canvas = page.get_by_test_id("visual-fixture-canvas")
    trigger = page.get_by_test_id("dropdown-menu-demo-trigger")
    menu = page.locator('[role="menu"]')
    await expect(page.get_by_test_id(f"visual-fixture-viewport-{theme}")).to_be_visible()
    await expect(trigger).to_be_visible()
    await page.evaluate("document.fonts.ready")
    if await canvas.bounding_box() != {"x": 0, "y": 0, **CANVAS}:
        raise AssertionError("The standalone fixture must fill the fixed 384 × 480 viewport")

    async def capture(phase, ms, opacity):
        name = frame_name(theme, phase, ms)
        png = await page.screenshot(path=output / name, animations="allow", caret="hide", scale="css")
        bitmap = Image.open(BytesIO(png)).convert("RGB")
        if bitmap.size != tuple(CANVAS[key] for key in ("width", "height")):
            raise AssertionError(f"Unexpected frame size {bitmap.size}")
        result["frames"].append({"phase": phase, "transition_ms": ms, "opacity": opacity, "image": name,
                                 "sha256": sha256(png).hexdigest()})
        return bitmap

    await expect(menu).to_have_count(0)
    await page.clock.pause_at(await page.evaluate("Date.now()") + 40)
    cdp = await page.context.new_cdp_session(page)
    await cdp.send("Animation.enable")
    await cdp.send("Animation.setPlaybackRate", {"playbackRate": 0})
    await capture("before", None, None)
    anchor = await trigger.bounding_box()
    if anchor is None:
        raise AssertionError("The visible Dropdown Menu trigger has no bounds")
    # A real pointer click also reaches NSH while its JavaScript clock is paused.
    await page.mouse.click(anchor["x"] + anchor["width"] / 2, anchor["y"] + anchor["height"] / 2)
    await page.mouse.move(CANVAS["width"] - 1, CANVAS["height"] - 1)

    animation = await get_opacity_transition(page, "opening")
    popup = await menu.bounding_box()
    if popup is None:
        raise AssertionError("The mounted Dropdown Menu has no bounds")
    if (popup["x"] < 0 or popup["y"] < anchor["y"] + anchor["height"] - 0.5
            or abs(popup["x"] - anchor["x"]) > 1 or popup["x"] + popup["width"] > CANVAS["width"]
            or popup["y"] + popup["height"] > CANVAS["height"]):
        raise AssertionError(f"The complete mounted Dropdown Menu must fit below the trigger: {anchor}, {popup}")
    result.update(trigger=anchor, menu=popup)
    await capture_transition(animation, capture, menu, "opening", popup)
    await page.clock.run_for(32)
    if await menu.evaluate("node => Number(getComputedStyle(node).opacity)") != 1:
        raise AssertionError("Dropdown Menu must settle at full opacity")
    await expect(menu.get_by_text("Log out", exact=True)).to_be_in_viewport(ratio=1)

    await page.keyboard.press("ArrowDown")
    await page.clock.run_for(32)
    if not await menu.evaluate("node => node.contains(document.activeElement)"):
        raise AssertionError("ArrowDown must move genuine browser focus into the open Dropdown Menu")
    result["focused_menu_before_escape"] = True
    await page.keyboard.press("Escape")
    await capture_transition(await get_opacity_transition(page, "closing"), capture, menu, "closing", popup)
    await cdp.send("Animation.setPlaybackRate", {"playbackRate": 1})
    await page.clock.run_for(256)
    await expect(menu).to_have_count(0)
    await expect(trigger).to_be_focused()
    result["focus_restored_after_escape"] = True
    await capture("closed", None, None)


async def run(args, origin):
    report = {"case": MOTION_CASE, "fixture": STATIC_CASE, "mode": "opacity-motion",
              "checkout_revision": revision(ROOT), "reduced_motion": False,
              "package": package_fingerprint(args.site), "canvas": CANVAS, "scale": 1, "captures": []}
    try:
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(executable_path=args.chromium_executable)
            report["renderer"] = f"Chromium {browser.version}"
            for theme in FIXTURE["themes"]:
                result = {"theme": theme, "frames": []}
                report["captures"].append(result)
                try:
                    async with await browser.new_context(viewport=CANVAS, device_scale_factor=1, color_scheme=theme,
                                                         locale="en-US", timezone_id="UTC",
                                                         reduced_motion="no-preference") as context:
                        page = await context.new_page()
                        page.set_default_timeout(7000)
                        await page.clock.install(time=FIXED_TIME)
                        await page.goto(origin, wait_until="load")
                        await capture_menu(page, args.output, theme, result)
                    result["status"] = "passed"
                except Exception as error:
                    result.update(status="failed", detail=str(error))
            await browser.close()
    finally:
        try:
            report["package_stable"] = package_fingerprint(args.site) == report["package"]
        except (OSError, ValueError) as error:
            report.update(package_stable=False, package_error=str(error))
        (args.output / "motion-result.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return int(not report["package_stable"] or any(capture["status"] != "passed" for capture in report["captures"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, required=True, help="Packaged standalone NSH Dropdown Menu fixture")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--chromium-executable", help="Use an installed Chromium")
    args = parser.parse_args()
    args.site = args.site.resolve()
    args.output.mkdir(parents=True, exist_ok=True)
    with serve(args.site) as origin:
        return asyncio.run(run(args, origin))


if __name__ == "__main__":
    raise SystemExit(main())
