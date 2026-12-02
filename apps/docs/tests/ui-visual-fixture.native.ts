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
    const root = `id:visual-fixture-viewport-${theme}`;
    const fixture = `${root} >> id:visual-fixture-canvas`;
    const trigger = `${fixture} >> id:dropdown-menu-demo-trigger`;
    const menu = "role:menu";
    const first = `${menu} >> role:menuitem[Profile]`;
    const last = `${menu} >> role:menuitem[Log out]`;
    await app.waitFor(root);
    await app.waitFor(trigger);
    const anchor = app.layout(trigger);
    await app.press(trigger);
    await app.waitFor(first);
    await app.wait(settleMs);
    await app.screenshot(output);
    console.log(`NSH_VISUAL_FIXTURE ${JSON.stringify({
      theme,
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
