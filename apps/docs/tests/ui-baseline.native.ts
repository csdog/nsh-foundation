import { open, test } from "nsh/test";
import { cases, clockTime, settleMs, windowSize } from "./ui-baseline-cases";

const drawerArchiveStatus = (name: string) => fetch(`asset:/.nsh/ui-motion-archive-${name}.txt`,
  { cache: "no-store" }).then((response) => response.text()).catch(() => "");

for (const [index, fixture] of cases.entries()) {
  test(fixture.name, async () => {
    const mobileSwitchMotion = fixture.state === "switch-mobile-motion"
      || fixture.state === "switch-mobile-reduced-motion";
    const mobileSheetClose = fixture.state === "sheet-close-mobile-motion";
    const mobileSheetMotion = fixture.state === "sheet-mobile-motion" || mobileSheetClose;
    const carouselLastEdge = fixture.state === "carousel-last-edge";
    const carouselCancel = fixture.state === "carousel-cancel";
    const drawerCancel = fixture.state === "drawer-cancel";
    const preceding = cases[index - 1];
    if (drawerCancel && preceding?.state === "drawer-cancel"
        && await drawerArchiveStatus(preceding.name) !== "archived") {
      throw new Error("Previous Android Drawer evidence was not archived");
    }
    const nestedCarouselMotion = fixture.state === "carousel-nested";
    const popoverEdge = fixture.state === "popover-edge";
    const buttonDisabled = fixture.state === "button-disabled";
    const staticFixture = popoverEdge || buttonDisabled;
    const entry = mobileSwitchMotion
      ? "../apps/docs/tests/ui-baseline-switch-motion.tsx"
      : carouselCancel ? "../apps/docs/tests/ui-baseline-carousel-last-edge.tsx"
      : staticFixture || carouselLastEdge || nestedCarouselMotion
        ? `../apps/docs/tests/ui-baseline-${fixture.state}.tsx` : "../App.tsx";
    const app = await open(entry, {
      ...windowSize,
      reducedMotion: !fixture.motion || fixture.state === "switch-mobile-reduced-motion",
      locale: "en-US",
      ...(fixture.motion && (!fixture.mobile || mobileSwitchMotion || mobileSheetMotion || carouselLastEdge || carouselCancel || drawerCancel
        || nestedCarouselMotion)
        ? {} : { clock: { time: clockTime } }),
      ...(staticFixture ? { host: { params: { theme: fixture.theme } } } : {}),
    });
    const frame = async (phase: string) => {
      await app.screenshot(fixture.output.replace(/settled\.png$/, `${phase}.png`));
    };
    const beginGesture = async (before = "before") => {
      if (!fixture.motion) return true;
      await frame("ready");
      if (fixture.platform === "ios") {
        const uri = `asset:/.nsh/ui-motion-recorder-${fixture.name}.txt`;
        const deadline = Date.now() + 55000;
        let started = false;
        // This script runs on the host, so the test VM can read the recorder's status.
        while (Date.now() < deadline) {
          const status = await fetch(uri, { cache: "no-store" }).then((response) => response.text()).catch(() => "");
          if (status === "started") {
            started = true;
            break;
          }
          if (status === "unavailable") return false;
          await new Promise((resolve) => setTimeout(resolve, 200));
        }
        if (!started) throw new Error("No status from the iOS motion recorder");
        await new Promise((resolve) => setTimeout(resolve, 300));
      } else {
        await app.wait(2500);
      }
      await frame(before);
      return true;
    };
    const gesture = async (selector: string, by: { x?: number; y?: number }) => {
      if (fixture.motion && fixture.platform === "ios") {
        await app.dragAndHold(selector, by);
        try {
          await frame("held");
          await app.wait(200);
        } finally {
          await app.drop();
        }
      } else {
        await app.drag(selector, by);
      }
      if (fixture.motion) await frame("released");
    };
    if (carouselCancel) {
      const carousel = "role:region[Featured places]";
      const previous = `${carousel} >> role:button[Previous slide]`;
      const next = `${carousel} >> role:button[Next slide]`;
      const firstSlide = `${carousel} >> role:group[Slide 1 of 3]`;
      const first = `${firstSlide} >> text:Mountain`;
      const control = (selector: string) => {
        const shown = app.shows(selector);
        return { shown, enabled: shown ? app.enabled(selector) : null, layout: app.layout(selector) };
      };
      const checkpoint = () => ({
        firstShown: app.shows(first), firstText: app.layout(first), firstSlide: app.layout(firstSlide),
        previous: control(previous), next: control(next), viewport: app.layout(carousel),
      });
      const readyError = await app.waitFor(first).then(() => null, (error) => String(error));
      const initial = checkpoint();
      console.log(`Carousel cancellation before input ${JSON.stringify(initial)}`);
      const viewport = initial.viewport;
      if (readyError || !initial.firstShown || !initial.previous.shown || initial.previous.enabled
        || !viewport || viewport.hidden || viewport.clipped || viewport.width < 120 || viewport.height <= 0) {
        await frame("setup-failed");
        throw new Error(`Carousel cancellation precondition failed ${JSON.stringify({ readyError, ...initial })}`);
      }
      // The heading is leading-aligned. Aim at the stable region center to leave room for a left swipe.
      await frame(`region_${[viewport.x + viewport.width / 2, viewport.y + viewport.height / 2,
        viewport.x, viewport.y, viewport.width, viewport.height]
        .map(Math.round).join("_")}`);
      await beginGesture();
      const uri = `asset:/.nsh/ui-motion-inject-${fixture.name}.txt`;
      const deadline = Date.now() + 40000;
      while (Date.now() < deadline) {
        const status = await fetch(uri, { cache: "no-store" }).then((response) => response.text()).catch(() => "");
        if (status === "injected" || status === "unavailable") {
          await app.wait(settleMs);
          // Keep the final screenshot even when either the probe or the app assertion fails.
          await frame("settled");
          const final = checkpoint();
          console.log(`Carousel cancellation after input ${JSON.stringify({ status, ...final })}`);
          if (status === "injected" && fixture.name === "carousel-cancel-light-motion"
            && (!final.firstShown || !final.previous.shown || final.previous.enabled)) {
            throw new Error(`Carousel did not return to the first slide ${JSON.stringify(final)}`);
          }
          return;
        }
        await new Promise((resolve) => setTimeout(resolve, 100));
      }
      throw new Error("Android Carousel injector did not report its result");
    }
    if (nestedCarouselMotion) {
      const viewport = "id:nested-carousel-viewport";
      const pageTarget = "id:nested-carousel-page-gesture";
      const metrics = () => {
        const label = app.texts().find((text) => text.startsWith("Slide ") && text.includes(" · Page y "));
        const sample = label?.match(/^Slide (\d+) · Page y (-?\d+) · Peak (\d+)$/);
        return sample ? { slide: Number(sample[1]), pageY: Number(sample[2]), peak: Number(sample[3]) } : null;
      };
      await app.waitFor(viewport);
      await app.waitFor(pageTarget);
      await app.waitFor("id:nested-carousel-metrics");
      const track = app.layout(viewport);
      const surface = app.layout("id:nested-carousel-surface");
      if (!track || track.hidden || track.clipped || track.width <= 0 || track.height <= 0
        || !surface || surface.width <= 0) {
        throw new Error(`Cannot locate the visible nested Carousel track: ${JSON.stringify({ track, surface })}`);
      }
      await frame(`region_${[track.x, track.y, track.width, track.height, surface.width].map(Math.round).join("_")}`);
      if (!await beginGesture()) return;
      const before = metrics();
      if (!before || before.slide !== 2 || before.peak > 3) {
        throw new Error(`Unexpected initial nested Carousel state: ${JSON.stringify(before)}`);
      }
      await gesture(viewport, { y: -144 });
      await app.waitUntil(() => metrics()?.slide === 3);
      await app.wait(500);
      const inner = metrics();
      if (!inner || inner.slide !== 3 || inner.peak > 3) {
        throw new Error(`The inner swipe did not stay in the Carousel: ${JSON.stringify(inner)}`);
      }
      await frame("inner-settled");
      await app.drag(pageTarget, { y: -80 });
      await app.waitUntil(() => (metrics()?.pageY ?? 0) >= 24);
      await app.wait(500);
      const outer = metrics();
      if (!outer || outer.slide !== 3 || outer.pageY < 24) {
        throw new Error(`The outside swipe did not stay in the page: ${JSON.stringify(outer)}`);
      }
      console.log(`Nested Carousel offsets: ${JSON.stringify({ before, inner, outer })}`);
      await app.screenshot(fixture.output);
      // Let the recorder see the final viewport before the test host exits.
      await app.wait(350);
      return;
    }
    if (carouselLastEdge) {
      const carousel = "role:region[Featured places]";
      const next = `${carousel} >> role:button[Next slide]`;
      const previous = `${carousel} >> role:button[Previous slide]`;
      const last = `${carousel} >> role:group[Slide 3 of 3] >> text:Forest`;
      await app.waitFor(next);
      await app.press(next);
      await app.waitUntil(() => app.enabled(previous) && app.enabled(next));
      await app.wait(500);
      if (!await beginGesture("last-edge-setup")) return;
      await app.press(next);
      await app.waitUntil(() => app.shows(next) && !app.enabled(next));
      await app.waitFor(last);
      await app.wait(settleMs);
      // Use the stationary region to place the finger inside the native track.
      const target = app.layout(carousel);
      if (!target || target.clipped || target.hidden || target.width <= 96) {
        throw new Error(`Cannot target the visible Carousel viewport: ${JSON.stringify(target)}`);
      }
      await frame("before");
      await app.drag(carousel, { x: -48 });
      await app.wait(settleMs);
      if (!app.shows(next) || app.enabled(next)) throw new Error("Outward swipe left the last slide");
      await app.screenshot(fixture.output);
      return;
    }
    if (mobileSwitchMotion) {
      const root = "id:switch-motion-viewport";
      const control = `${root} >> role:switch[Notifications]`;
      await app.waitFor(`${root} >> text:Off`);
      await app.waitFor(control);
      const track = app.layout(control);
      const viewport = app.layout(root);
      if (!track || track.hidden || track.clipped || !viewport || viewport.width <= 0) {
        throw new Error(`Cannot locate the visible Switch track: ${JSON.stringify({ track, viewport })}`);
      }
      const { x, y, width, height } = track;
      await frame(`region_${[x, y, width, height, viewport.width].map(Math.round).join("_")}`);
      if (!await beginGesture()) return;
      await app.press(control);
      await app.waitFor(`${root} >> text:On`);
      await app.wait(500);
      await frame("on");
      await app.press(control);
      await app.waitFor(`${root} >> text:Off`);
      await app.wait(settleMs);
      await app.screenshot(fixture.output);
      return;
    }
    if (popoverEdge) {
      const trigger = "role:button[End]";
      const dialog = "role:dialog[Aligned to end]";
      await app.waitFor(`id:popover-edge-${fixture.theme}`);
      await app.waitFor(trigger);
      await app.press(trigger);
      await app.waitFor(dialog);
      const anchor = app.layout(trigger);
      const popup = app.layout(dialog);
      if (!anchor || anchor.clipped || !popup || popup.clipped || popup.y < 0 || popup.y + popup.height > anchor.y) {
        throw new Error("The bottom-edge popover must flip above its trigger");
      }
      await app.wait(settleMs);
      await app.screenshot(fixture.output);
      return;
    }
    if (buttonDisabled) {
      const disabled = `id:button-disabled-${fixture.theme} >> role:button[Unavailable]`;
      await app.waitFor(disabled);
      const bounds = app.layout(disabled);
      if (!bounds || bounds.hidden || bounds.clipped || app.enabled(disabled)) {
        throw new Error("Unavailable Button must be visible and disabled");
      }
      await app.wait(settleMs);
      await app.screenshot(fixture.output);
      return;
    }
    await app.waitFor("id:drawer-docs-scroll");
    if (fixture.theme === "dark") {
      await app.press("role:button[Theme]");
    }
    if (fixture.page === "create") {
      await app.press("role:button[New]");
    } else if (fixture.page === "blocks") {
      if (fixture.mobile) await app.press("id:docs-menu-trigger");
      await app.press("role:button[Blocks]");
    } else if (fixture.page === "installation") {
      if (fixture.mobile) await app.press("id:docs-menu-trigger");
      await app.press("role:button[Installation]");
    } else if (fixture.platform === "ios" && fixture.page === "textarea") {
      // The native search sheet can dismiss without navigating to Textarea.
      const menu = "id:docs-menu-panel";
      const textarea = `${menu} >> role:button[Textarea]`;
      await app.press("id:docs-menu-trigger");
      await app.waitFor(menu);
      await app.scroll(menu, 5000);
      await app.waitFor(textarea);
      await app.press(textarea);
    } else if (fixture.page !== "drawer") {
      const search = "role:dialog[Command Palette] >> label:Search components";
      const option = `role:option[${fixture.label}]`;
      await app.press("role:button[Search components]");
      await app.type(search, fixture.label);
      await app.waitFor(option);
      if (fixture.platform === "ios") {
        // The search field's native Return action selects the filtered result.
        await app.submit(search);
      } else {
        await app.press(option);
      }
    }
    await app.waitFor(`id:${fixture.ready}`);
    const card = `role:region[${fixture.preview}]`;
    const motionRegion = async (selector: string) => {
      const layout = app.layout(selector);
      if (!layout || layout.hidden || layout.clipped) throw new Error(`Cannot sample ${selector}`);
      const { x, y, width, height } = layout;
      await frame(`region_${[x, y, width, height].map(Math.round).join("_")}`);
    };
    const assertSettledAt = async (selector: string, start: { x: number; y: number }) => {
      await app.waitUntil(() => {
        const end = app.layout(selector);
        return !!(end && !end.hidden && Math.abs(end.x - start.x) <= 4
          && Math.abs(end.y - start.y) <= 4);
      });
    };
    switch (fixture.state) {
      case "sheet-desktop-motion":
      case "sheet-desktop-motion-retry":
      case "sheet-close-mobile-motion":
      case "sheet-mobile-motion": {
        const trigger = "role:region[Sheet demo] >> id:sheet-profile-trigger";
        const panel = "id:sheet-panel";
        const dialog = "role:dialog[Edit profile]";
        // Shift the actual input relative to the sampler on a Windows retry.
        const beforeInput = fixture.state === "sheet-desktop-motion-retry" ? 830 : 800;
        await app.waitFor(trigger);
        if (fixture.mobile) {
          if (!mobileSheetClose && !await beginGesture()) return;
        } else {
          await frame("before");
          await app.wait(beforeInput);
        }
        await app.press(trigger);
        await app.waitFor(dialog);
        await app.waitFor(panel);
        await app.waitUntil(() => {
          const edge = app.layout(panel);
          const backdrop = app.layout("id:sheet-overlay");
          return !!(edge && backdrop && !edge.hidden
            && Math.abs(edge.x + edge.width - backdrop.x - backdrop.width) <= 2);
        });
        if (fixture.mobile && !mobileSheetClose) break;
        await app.wait(500);
        if (mobileSheetClose) {
          if (!await beginGesture()) return;
        } else {
          await frame("open");
        }
        await app.wait(beforeInput);
        await app.press("id:sheet-corner-close");
        await app.waitFor(panel, { state: "gone" });
        if (mobileSheetClose) await app.waitFor(dialog, { state: "gone" });
        break;
      }
      case "drawer-desktop-motion": {
        const dialog = "role:dialog[Pick a delivery time]";
        await frame("before");
        await app.wait(800);
        await app.press("id:delivery-trigger");
        await app.waitFor(dialog);
        await app.wait(500);
        await frame("open");
        await app.wait(800);
        await app.press(`${dialog} >> role:button[Cancel]`);
        await app.waitFor(dialog, { state: "gone" });
        break;
      }
      case "switch-desktop-motion": {
        const region = "role:region[Switch composition]";
        const control = `${region} >> role:switch[Notifications]`;
        await app.hover(control);
        await motionRegion(control);
        await frame("before");
        await app.wait(800);
        await app.press(control);
        await app.waitFor(`${region} >> text:On`);
        await app.wait(200);
        await frame("on");
        await app.wait(800);
        await app.press(control);
        await app.waitFor(`${region} >> text:Off`);
        break;
      }
      case "carousel-desktop-motion": {
        const carousel = "role:region[Featured places]";
        const first = `${carousel} >> role:group[Slide 1 of 3]`;
        const next = `${carousel} >> role:group[Slide 2 of 3]`;
        const last = `${carousel} >> role:group[Slide 3 of 3]`;
        const previous = `${carousel} >> role:button[Previous slide]`;
        const forward = `${carousel} >> role:button[Next slide]`;
        await app.waitFor(first);
        const start = app.layout(first);
        if (!start || app.enabled(previous)) throw new Error("Carousel did not start on the first slide");
        await app.drag(first, { x: 48 });
        await app.wait(500);
        await assertSettledAt(first, start);
        if (app.enabled(previous)) throw new Error("Outward drag advanced the first slide");
        // On Linux and Windows the driver finds the slide's parent scroll
        // view and injects a native wheel event along its axis.
        const wheelTo = async (from: string, delta: number, to: string) => {
          await app.scroll(from, delta);
          await app.wait(500);
          await assertSettledAt(to, start);
        };
        await wheelTo(first, -70, first);
        await wheelTo(first, 70, next);
        await wheelTo(next, 70, last);
        await wheelTo(last, 70, last);
        if (app.enabled(forward)) throw new Error("Outward wheel input advanced the last slide");
        await wheelTo(last, -70, next);
        await wheelTo(next, -70, first);
        await motionRegion(first);
        await frame("before");
        await app.wait(800);
        await app.drag(first, { x: -160 });
        await app.waitFor(next);
        await app.waitUntil(() => {
          const position = app.layout(next);
          return !!(position && !position.clipped && !position.hidden
            && Math.abs(position.x - start.x) <= 4 && app.enabled(previous));
        });
        break;
      }
      case "drawer-open":
        await app.press("id:delivery-trigger");
        await app.waitFor("role:dialog[Pick a delivery time]");
        break;
      case "switch-on":
        await app.press("role:switch[Notifications]");
        await app.waitFor("role:region[Switch composition] >> text:On");
        break;
      case "button-activated":
        await app.press(`${card} >> role:button[Save]`);
        await app.waitFor(`${card} >> text:Saved.`);
        break;
      case "tabs-analytics":
        await app.press(`${card} >> role:tab[Analytics]`);
        await app.waitFor(`${card} >> text:Page views are up 25% compared to last month.`);
        break;
      case "tabs-focused":
        await app.press(`${card} >> role:tab[Overview]`);
        await app.keyboard.press("right");
        await app.waitFor(`${card} >> text:You have 12 active projects and 3 pending tasks.`);
        await app.wait(settleMs);
        await app.screenshot(fixture.output);
        // Activating after the screenshot proves the arrow key moved focus while selection stayed put.
        await app.keyboard.press("enter");
        await app.waitFor(`${card} >> text:Page views are up 25% compared to last month.`);
        return;
      case "popover-open": {
        const dialog = "role:dialog[Dimensions]";
        await app.press(`${card} >> role:button[Open popover]`);
        await app.waitFor(dialog);
        if (fixture.platform === "windows") {
          // Shift+Tab leaves the first field for the trigger while the popover stays open.
          await app.keyboard.press("shift+tab");
          await app.wait(settleMs);
          await app.waitFor(dialog);
          await app.screenshot(fixture.output);
          // Enter closing the popover verifies the trigger owned focus at capture time.
          await app.keyboard.press("enter");
          await app.waitFor(dialog, { state: "gone" });
          return;
        }
        break;
      }
      case "carousel-next":
        await app.press("role:region[Carousel composition] >> role:button[Next slide]");
        await app.waitFor("role:region[Carousel composition] >> role:group[Slide 2 of 3]");
        break;
      case "drawer-cancel":
      case "drawer-swipe-dismissed": {
        await app.press("id:docs-menu-trigger");
        await app.press("On this page");
        await app.press("role:link[Swipe Handle]");
        if (fixture.motion) await app.wait(700);
        await app.waitFor("id:swipe-trigger");
        await app.press("id:swipe-trigger");
        const handle = "id:drawer-swipe-handle";
        await app.waitFor(handle);
        if (drawerCancel) {
          const dialog = "role:dialog[Drawer]";
          const panel = "id:drawer-panel";
          await app.waitFor(dialog);
          await app.waitFor(panel);
          await app.wait(500);
          const before = app.layout(panel);
          const target = app.layout(handle);
          if (!before || before.hidden || before.width <= 0 || before.height <= 0
              || !target || target.hidden || target.width <= 0 || target.height <= 0) {
            await frame("setup-failed");
            throw new Error(`Drawer cancellation target unavailable ${JSON.stringify({ before, target })}`);
          }
          await frame(`region_${[target.x + target.width / 2, target.y + target.height / 2,
            before.x, before.y, before.width, before.height].map(Math.round).join("_")}`);
          await beginGesture();
          const uri = `asset:/.nsh/ui-motion-inject-${fixture.name}.txt`;
          const deadline = Date.now() + 40000;
          while (Date.now() < deadline) {
            const status = await fetch(uri, { cache: "no-store" }).then((response) => response.text()).catch(() => "");
            if (status === "unavailable") {
              await frame("settled");
              throw new Error("Android Drawer injector did not deliver the touch");
            }
            if (status === "injected") {
              await app.wait(700);
              await frame("settled");
              const final = app.layout(panel);
              console.log(`Drawer cancellation after input ${JSON.stringify({ before, final })}`);
              if (fixture.name === "drawer-cancel-up-light-motion") {
                if (app.shows(dialog) || app.shows(panel) || app.shows(handle)) {
                  throw new Error("The matching Drawer lift did not close");
                }
              } else if (!final || final.hidden || !app.shows(dialog) || !app.shows(handle)
                || Math.abs(final.x - before.x) > 1 || Math.abs(final.y - before.y) > 1
                || Math.abs(final.width - before.width) > 1 || Math.abs(final.height - before.height) > 1) {
                throw new Error("Drawer did not return to its original open pose");
              }
              const archiveDeadline = Date.now() + 30000;
              while (Date.now() < archiveDeadline) {
                const archived = await drawerArchiveStatus(fixture.name);
                // The native assertions above still supply evidence if archival fails.
                if (archived === "archived" || archived === "unavailable") return;
                await new Promise((resolve) => setTimeout(resolve, 100));
              }
              throw new Error("Android Drawer evidence archive did not respond");
            }
            await new Promise((resolve) => setTimeout(resolve, 100));
          }
          throw new Error("Android Drawer injector did not report its result");
        }
        if (fixture.motion) {
          await app.wait(500);
          const position = app.layout(handle);
          if (!position) throw new Error("Cannot locate the Drawer swipe handle");
          // Stay below both distance and velocity dismissal thresholds.
          await app.drag(handle, { y: 12 });
          await app.wait(500);
          await assertSettledAt(handle, position);
        }
        if (!await beginGesture()) return;
        await gesture("id:drawer-swipe-handle", { y: 180 });
        await app.waitFor("id:drawer-swipe-handle", { state: "gone" });
        break;
      }
      case "carousel-swipe-next": {
        const carousel = "role:region[Featured places]";
        const firstSlide = `${carousel} >> role:group[Slide 1 of 3]`;
        const firstText = `${firstSlide} >> text:Mountain`;
        const nextSlide = `${carousel} >> role:group[Slide 2 of 3]`;
        const previous = `${carousel} >> role:button[Previous slide]`;
        await app.waitFor(firstText);
        if (app.enabled(previous)) throw new Error("Carousel did not start on the first slide");
        const start = app.layout(firstSlide);
        const touch = app.layout(firstText);
        const textDistance = touch ? Math.min(200, touch.x + touch.width / 2 - 24) : 0;
        const targetText = start && !start.clipped && !start.hidden && textDistance >= 120;
        if (fixture.motion) {
          const boundaryTarget = targetText ? firstText : firstSlide;
          const boundaryStart = targetText ? touch : start;
          if (!boundaryStart) throw new Error("Cannot locate the first Carousel slide");
          await app.drag(boundaryTarget, { x: 48 });
          await app.wait(500);
          await assertSettledAt(boundaryTarget, boundaryStart);
          if (app.enabled(previous)) throw new Error("Outward swipe advanced the first slide");
        }
        if (!await beginGesture()) return;
        await gesture(targetText ? firstText : firstSlide, { x: targetText ? -textDistance : -120 });
        await app.waitUntil(() => {
          if (app.enabled(previous)) return true;
          const next = app.layout(nextSlide);
          return !!(start && next && !next.hidden && !next.clipped && Math.abs(next.x - start.x) <= 4);
        });
        await app.waitFor(nextSlide);
        break;
      }
    }
    await app.wait(settleMs);
    await app.screenshot(fixture.output);
    if (fixture.motion && !fixture.mobile) await app.wait(350);
  }, fixture.motion ? (fixture.platform === "ios" ? 120000 : 90000)
    : fixture.platform === "ios" || fixture.state.includes("swipe") ? 60000 : 30000);
}
