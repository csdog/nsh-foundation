import { open, test } from "nsh/test";
import { canvas, captures, mobile, settleMs } from "./ui-visual-fixture-cases";

for (const { theme, output } of captures) {
  test(`dropdown-menu-default-open-${theme}`, async () => {
    const app = await open("../../apps/docs/tests/ui-visual-dropdown-menu.tsx", {
      ...(mobile ? {} : canvas),
      locale: "en-US",
      reducedMotion: true,
      colorScheme: theme,
      host: { params: { theme } },
    });
    const rootFor = (presentation: string) => `id:visual-fixture-viewport-${theme}-${presentation}`;
    const presentations = ["anchored", "touch-sheet"] as const;
    const currentPresentation = () => presentations.find((mode) => app.layout(rootFor(mode)));
    await app.waitUntil(() => Boolean(currentPresentation()));
    const presentation = currentPresentation();
    if (!presentation) throw new Error("Cannot locate the native menu presentation");
    const root = rootFor(presentation);
    const fixture = `${root} >> id:visual-fixture-canvas`;
    const trigger = `${fixture} >> id:dropdown-menu-demo-trigger`;
    const menu = "role:menu";
    const first = `${menu} >> role:menuitem[Profile]`;
    const last = `${menu} >> role:menuitem[Log out]`;
    await app.waitFor(trigger);
    const anchor = app.layout(trigger);
    await app.press(trigger);
    await app.waitFor(first);
    if (!mobile) await app.hover(`${fixture} >> id:visual-fixture-pointer-corner`);
    await app.wait(settleMs);
    await app.screenshot(output);
    if (currentPresentation() !== presentation) throw new Error("The native menu presentation changed during capture");
    console.log(`NSH_VISUAL_FIXTURE ${JSON.stringify({
      theme,
      presentation,
      viewport: app.layout(root),
      canvas: app.layout(fixture),
      anchor,
      trigger: app.layout(trigger),
      popup: app.layout(menu),
      first: app.layout(first),
      last: app.layout(last),
    })}`);
  }, 60000);
}
