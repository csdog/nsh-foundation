"""Check the Web splash, app handoff, and real failed imports followed by retries."""

import argparse
import asyncio
import re
from pathlib import Path

from playwright.async_api import async_playwright, expect

from run import serve


async def check_wave(browser, origin, output, site):
    html = (site / "index.html").read_text()
    assert "/splash.js" not in html and "/splash.css" not in html
    host = re.search(r'"host":"(/host\.[a-f0-9]{10}\.js)"', html)
    assert host, "Missing NSH web.host module"
    # Hold startup at the loading screen and advance only the splash clock.
    for width in (390, 1280):
        page = await browser.new_page(
            viewport={"width": width, "height": 844}, has_touch=width == 390,
            service_workers="block", reduced_motion="no-preference",
        )
        await page.route(origin + "/", lambda route: route.fulfill(
            content_type="text/html", body="""
            <div id="status" style="position:fixed;inset:0;pointer-events:none"></div>
            <script>
              let now = 0;
              window.draws = 0;
              const draw = WebGLRenderingContext.prototype.drawArrays;
              WebGLRenderingContext.prototype.drawArrays = function(...args) {
                if (this.getParameter(this.FRAMEBUFFER_BINDING))
                  window.field = this.getParameter(this.CURRENT_PROGRAM);
                else window.draws++;
                return draw.apply(this, args);
              };
              performance.now = () => now;
              window.requestAnimationFrame = fn => { window.next = fn; return 1 };
              window.pointerStrength = () => {
                const gl = document.querySelector('canvas').getContext('webgl');
                const program = window.field;
                return gl.getUniform(program, gl.getUniformLocation(program, 'uPtr'))[2];
              };
              window.advance = ms => {
                next(now += ms);
                const gl = document.querySelector('canvas').getContext('webgl');
                const program = gl.getParameter(gl.CURRENT_PROGRAM);
                return Array.from({length:8}, (_, i) =>
                  gl.getUniform(program, gl.getUniformLocation(program, 'uLit[' + i + ']')));
              };
            </script>
            <script type="module" src="%s"></script>""" % host[1]))
        await page.goto(origin + "/")
        canvas = page.locator("#foundation-splash")
        assert await canvas.bounding_box() == dict(x=0, y=0, width=width, height=844)
        # The background drifts before the first ring sweep. Sample away
        # from the arches so a changing highlight cannot satisfy this test.
        patch = dict(x=0, y=0, width=width, height=128)
        first = await page.screenshot(clip=patch)
        assert not any(await page.evaluate("advance(80); advance(80); advance(80)"))
        assert await page.evaluate("draws") == 4
        assert await page.screenshot(clip=patch) != first
        bead = page.locator("#foundation-bead")
        await bead.evaluate("img => img.decode()")
        assert await bead.get_attribute("src") == "/bead-light.webp"
        initial = await bead.bounding_box()
        radius = min(width * .34, 844 * .40, 330)
        press = page.touchscreen.tap if width == 390 else page.mouse.click
        await press(width / 2, 422 - radius * .63)
        for ring in reversed(range(8)):
            levels = await page.evaluate("advance(55)" if ring == 7 else "advance(110)")
            assert levels[ring] > .4 and not any(levels[:ring]), levels
            if ring == 4:
                await page.screenshot(path=output / f"wave-{width}.png")
        shifted = await bead.bounding_box()
        assert 0 < initial["y"] - shifted["y"] <= radius * .012 + .01
        settled = await page.evaluate("advance(1800)")
        assert (settled[7] > .9) == (width == 1280), settled
        if width == 1280:
            await page.mouse.move(5, 5)
            cleared = await page.evaluate("advance(300)")
            assert cleared[7] < .1, cleared
            assert await page.evaluate("pointerStrength()") > .9
            await page.mouse.move(-10, -10)
            await page.evaluate("advance(900)")
            assert await page.evaluate("pointerStrength()") < .02
        await press(5, 5)
        levels = await page.evaluate("advance(110)")
        assert levels[0] > .6 and levels[7] < .1, levels
        assert await page.evaluate("pointerStrength()") > .4
        await page.screenshot(path=output / f"flow-{width}.png")
        if width == 390:
            await page.evaluate("advance(900)")
            assert await page.evaluate("pointerStrength()") < .02
        print(width, "interactive wave passed", flush=True)
        await page.close()


async def check(browser, origin, output):
    for width, theme in [(390, "dark"), (1280, "light")]:
        page = await browser.new_page(
            viewport={"width": width, "height": 844},
            color_scheme=theme, service_workers="block",
            reduced_motion="reduce" if width == 390 else "no-preference",
        )
        release = asyncio.Event()

        async def delay_runtime(route):
            await release.wait()
            await route.continue_()

        await page.route("**/nsh.*.wasm", delay_runtime)
        article = "**/*--WebArticleAccordion.*.wasm"
        await page.route(article, lambda route: route.abort())
        await page.goto(origin + "/docs/components/accordion", wait_until="commit")
        splash = page.locator("#foundation-splash")
        try:
            await expect(splash).to_be_visible(timeout=30000)
            await page.wait_for_timeout(500)
            bead = page.locator("#foundation-bead")
            await bead.evaluate("img => img.decode()")
            assert await bead.get_attribute("src") == "/bead-light.webp"
            first = await page.screenshot(path=output / f"splash-{width}.png")
            await page.wait_for_timeout(600)
            second = await page.screenshot()
            assert (first == second) == (width == 390), "Unexpected splash motion"
        finally:
            release.set()
        error = page.get_by_test_id("load-error")
        await expect(error).to_be_visible(timeout=60000)
        await expect(splash).to_have_count(0)
        await expect(bead).to_have_count(0)
        await page.screenshot(path=output / f"error-{width}.png")
        await page.evaluate("window.sameDocument = true")
        await page.unroute(article)
        await error.get_by_role("button", name="Try again").click()
        await expect(page.get_by_test_id("accordion-docs-scroll")).to_be_visible(timeout=30000)
        await expect(error).to_have_count(0)
        print(width, "page recovered", flush=True)
        chunks = "**/examples.generated.*.js"
        await page.route(chunks, lambda route: route.abort())
        await page.get_by_text("TSX", exact=True).first.click()
        await page.get_by_text("Run example", exact=True).first.click()
        runner = page.locator('[data-testid^="tsx-example-"]')
        await expect(runner.get_by_text("Could not load this example")).to_be_visible(timeout=30000)
        await page.unroute(chunks)
        await runner.get_by_role("button", name="Try again").click()
        await expect(runner.get_by_text("What are your shipping options?", exact=True)).to_be_visible(timeout=30000)
        assert await page.evaluate("window.sameDocument")
        print(width, "example recovered", flush=True)
        # Cached module failures can require a fresh document. The alternate
        # action must be explicit, and it must return to the same article.
        await page.route(article, lambda route: route.abort())
        await page.reload()
        await expect(error).to_be_visible(timeout=60000)
        await page.unroute(article)
        before = page.url
        async with page.expect_event("domcontentloaded", timeout=30000):
            await error.get_by_role("button", name="Reload page").click()
        await expect(page.get_by_test_id("accordion-docs-scroll")).to_be_visible(timeout=30000)
        assert page.url == before
        print(width, "reload recovered", flush=True)
        await page.close()


async def main(args):
    args.output.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(
            executable_path=args.chromium, args=["--enable-unsafe-swiftshader"]
        )
        with serve(args.site.resolve()) as origin:
            await check_wave(browser, origin, args.output, args.site)
            await check(browser, origin, args.output)
        await browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, default=Path("dist/nsh-foundation"))
    parser.add_argument("--chromium")
    parser.add_argument("--output", type=Path, required=True)
    asyncio.run(main(parser.parse_args()))
