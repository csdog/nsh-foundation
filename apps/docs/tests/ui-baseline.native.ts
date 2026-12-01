import { open, test } from "nsh/test";
import { cases, clockTime, settleMs, windowSize } from "./ui-baseline-cases";

for (const fixture of cases) {
  test(fixture.name, async () => {
    const app = await open("../App.tsx", {
      ...windowSize,
      reducedMotion: !fixture.motion,
      locale: "en-US",
      ...(fixture.motion && (!fixture.mobile || fixture.state === "sheet-mobile-motion")
        ? {} : { clock: { time: clockTime } }),
    });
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
    const frame = async (phase: string) => {
      await app.screenshot(fixture.output.replace(/settled\.png$/, `${phase}.png`));
    };
    const motionRegion = async (selector: string) => {
      const layout = app.layout(selector);
      if (!layout || layout.hidden || layout.clipped) throw new Error(`Cannot sample ${selector}`);
      const { x, y, width, height } = layout;
      await frame(`region_${[x, y, width, height].map(Math.round).join("_")}`);
    };
    const beginGesture = async () => {
      if (!fixture.motion) return;
      await frame("ready");
      // The iOS simulator can take several seconds to start its video encoder.
      await app.wait(fixture.platform === "ios" ? 15000 : 2500);
      await frame("before");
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
    switch (fixture.state) {
      case "sheet-desktop-motion":
      case "sheet-mobile-motion": {
        const trigger = "role:region[Sheet demo] >> id:sheet-profile-trigger";
        const panel = "id:sheet-panel";
        const dialog = "role:dialog[Edit profile]";
        await app.waitFor(trigger);
        if (fixture.mobile) {
          await beginGesture();
        } else {
          await frame("before");
          await app.wait(800);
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
        if (fixture.mobile) break;
        await app.wait(500);
        await frame("open");
        await app.wait(800);
        await app.press("id:sheet-corner-close");
        await app.waitFor(panel, { state: "gone" });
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
        const previous = `${carousel} >> role:button[Previous slide]`;
        await app.waitFor(first);
        const start = app.layout(first);
        if (!start || app.enabled(previous)) throw new Error("Carousel did not start on the first slide");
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
      case "carousel-next":
        await app.press("role:region[Carousel composition] >> role:button[Next slide]");
        await app.waitFor("role:region[Carousel composition] >> role:group[Slide 2 of 3]");
        break;
      case "drawer-swipe-dismissed": {
        await app.press("id:docs-menu-trigger");
        await app.press("On this page");
        await app.press("role:link[Swipe Handle]");
        if (fixture.motion) await app.wait(700);
        await app.waitFor("id:swipe-trigger");
        await app.press("id:swipe-trigger");
        await app.waitFor("id:drawer-swipe-handle");
        await beginGesture();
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
        await beginGesture();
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
  }, fixture.motion ? 90000 : fixture.platform === "ios" || fixture.state.includes("swipe") ? 60000 : 30000);
}
