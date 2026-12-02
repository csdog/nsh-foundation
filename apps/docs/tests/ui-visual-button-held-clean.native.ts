import { exists, readFile, rename, writeFile } from "fs/promises";
import { expect, open, test } from "nsh/test";
import { captures } from "./ui-visual-button-held-cases";

async function publish(path: string, value: object) {
  const temporary = `${path}.tmp`;
  await writeFile(temporary, JSON.stringify(value));
  await rename(temporary, path);
}

async function waitForSampler(path: string, status: string) {
  const deadline = Date.now() + 12_000;
  while (Date.now() < deadline) {
    if (await exists(path)) {
      const reply = JSON.parse(await readFile(path, "utf8"));
      if (reply.status === status) return;
      throw new Error(`Button sampler reported ${reply.status}: ${reply.reason ?? path}`);
    }
    await new Promise<void>((resolve) => setTimeout(resolve, 25));
  }
  throw new Error(`Button sampler did not report ${status} in time`);
}

for (const { theme, output } of captures) {
  test(`button-held-clean-${theme}`, async () => {
    const app = await open("../../apps/docs/tests/ui-visual-button-held.tsx", {
      width: 384,
      height: 480,
      locale: "en-US",
      reducedMotion: true,
      colorScheme: theme,
      host: { params: { theme, observeInput: true, cleanButtonEvidence: true } },
    });
    const viewport = `id:button-held-viewport-${theme}`;
    const enabled = `${viewport} >> role:button[Available]`;
    const disabled = `${viewport} >> role:button[Unavailable]`;
    const disabledContact = `${viewport} >> id:button-held-disabled-contact`;
    await app.waitFor(enabled);
    await app.waitFor(disabled);
    expect(app.enabled(enabled)).toBe(true);
    expect(app.enabled(disabled)).toBe(false);
    const button = app.layout(disabled);
    const contact = app.layout(disabledContact);
    if (!button || !contact || button.hidden || button.clipped || contact.hidden || contact.clipped) {
      throw new Error("The disabled Button contact area is not visible");
    }
    const center = (rect: { x: number; y: number; width: number; height: number }) =>
      [rect.x + rect.width / 2, rect.y + rect.height / 2];
    expect(app.enabled(disabledContact)).toBe(true);
    expect(center(contact)).toEqual(center(button));

    for (const [kind, selector, input] of [["enabled", enabled, enabled], ["disabled", disabled, disabledContact]]) {
      await app.hover(selector);
      const name = `${theme}-clean-${kind}`;
      const prefix = `${output}/${name}`;
      const before = `${name}-native-before.png`;
      await app.screenshot(`${output}/${before}`);
      await publish(`${prefix}-request.json`, {
        version: 2,
        before,
        theme,
        button: kind,
        viewport: app.layout(viewport),
        enabled: app.layout(enabled),
        disabled: app.layout(disabled),
      });
      await waitForSampler(`${prefix}-ready.json`, "ready");
      await app.longPress(input);
      await waitForSampler(`${prefix}-report.json`, "captured");
    }
  }, 60000);
}
