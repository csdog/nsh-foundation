import { expect, open, test } from "nsh/test";
import { captures, desktop } from "./ui-visual-button-held-cases";

for (const { theme, output } of captures) {
  test(`button-held-${theme}`, async () => {
    const app = await open("../../apps/docs/tests/ui-visual-button-held.tsx", {
      ...(desktop ? { width: 384, height: 480 } : {}),
      locale: "en-US",
      reducedMotion: true,
      colorScheme: theme,
      host: { params: { theme } },
    });
    const viewport = `id:button-held-viewport-${theme}`;
    const enabled = `${viewport} >> role:button[Available]`;
    const disabled = `${viewport} >> role:button[Unavailable]`;
    const countIs = (count: number) => app.texts().includes(`Activations ${count}`);
    const frame = (name: string) => app.screenshot(`${output}/${theme}-${name}.png`);
    await app.waitFor(enabled);
    await app.waitFor(disabled);
    expect(app.enabled(enabled)).toBe(true);
    expect(app.enabled(disabled)).toBe(false);
    await app.waitUntil(() => countIs(0));
    if (desktop) await app.hover(enabled);
    await frame("before");
    await app.dragAndHold(enabled, { x: 0, y: 0 });
    try {
      await frame("held");
      expect(countIs(0)).toBe(true);
    } finally {
      await app.drop();
    }
    await app.waitUntil(() => countIs(1));
    await frame("released");

    if (desktop) await app.hover(disabled);
    await frame("disabled-before");
    await app.dragAndHold(disabled, { x: 0, y: 0 });
    try {
      await frame("disabled-held");
      expect(countIs(1)).toBe(true);
    } finally {
      await app.drop();
    }
    await frame("disabled-released");
    expect(countIs(1)).toBe(true);
    console.log(`NSH_BUTTON_HELD ${JSON.stringify({
      theme, viewport: app.layout(viewport), enabled: app.layout(enabled), disabled: app.layout(disabled),
    })}`);
  }, 60000);
}
