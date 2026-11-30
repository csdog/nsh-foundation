import { open, test } from "nsh/test";
import { cases, clockTime, windowSize } from "./ui-baseline-cases";

for (const fixture of cases) {
  test(fixture.name, async () => {
    const app = await open("../App.tsx", {
      ...windowSize,
      reducedMotion: true,
      locale: "en-US",
      clock: { time: clockTime },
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
    } else if (fixture.page !== "drawer") {
      await app.press("role:button[Search components]");
      await app.type("role:dialog[Command Palette] >> label:Search components", fixture.label);
      await app.press(`role:option[${fixture.label}]`);
    }
    await app.waitFor(`id:${fixture.ready}`);
    switch (fixture.state) {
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
        const trigger = "id:swipe-trigger";
        for (let step = 0; step < 30; step++) {
          const position = app.layout(trigger);
          if (position && !position.hidden && !position.clipped) break;
          await app.scroll("id:drawer-docs-scroll", 300);
        }
        await app.press(trigger);
        await app.waitFor("id:drawer-swipe-handle");
        await app.drag("id:drawer-swipe-handle", { y: 180 });
        await app.waitFor("id:drawer-swipe-handle", { state: "gone" });
        break;
      }
      case "carousel-swipe-next": {
        const carousel = "role:region[Featured places]";
        const previous = `${carousel} >> role:button[Previous slide]`;
        if (app.enabled(previous)) throw new Error("Carousel did not start on the first slide");
        await app.drag(`${carousel} >> role:group[Slide 1 of 3]`, { x: -120 });
        await app.waitUntil(() => app.enabled(previous));
        await app.waitFor(`${carousel} >> role:group[Slide 2 of 3]`);
        break;
      }
    }
    await app.wait(150);
    await app.screenshot(fixture.output);
  }, 30000);
}
