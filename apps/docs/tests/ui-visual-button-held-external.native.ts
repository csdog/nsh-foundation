import { exists, readFile, rename, writeFile } from "fs/promises";
import { expect, open, test } from "nsh/test";
import { captures, desktop } from "./ui-visual-button-held-cases";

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
  test(`button-held-external-${theme}`, async () => {
    const app = await open("../../apps/docs/tests/ui-visual-button-held.tsx", {
      ...(desktop ? { width: 384, height: 480 } : {}),
      locale: "en-US",
      reducedMotion: true,
      colorScheme: theme,
      host: { params: { theme, observeInput: true } },
    });
    const viewport = `id:button-held-viewport-${theme}`;
    const enabled = `${viewport} >> role:button[Available]`;
    const disabled = `${viewport} >> role:button[Unavailable]`;
    const phase = `${viewport} >> id:button-held-input-phase`;
    const activations = `${viewport} >> id:button-held-activation-counter`;
    const disabledContact = `${viewport} >> id:button-held-disabled-contact`;
    const sampling = `${output}/${theme}-sampler`;
    const countIs = (count: number) => app.texts().includes(`Activations ${count}`);
    await app.waitFor(enabled);
    await app.waitFor(disabled);
    await app.waitFor(phase);
    await app.waitFor(activations);
    expect(app.enabled(enabled)).toBe(true);
    expect(app.enabled(disabled)).toBe(false);
    await app.waitUntil(() => countIs(0));
    if (desktop) await app.hover(enabled);
    const before = `${output}/${theme}-native-before.png`;
    await app.screenshot(before);
    await publish(`${sampling}-request.json`, {
      version: 1,
      before,
      theme,
      viewport: app.layout(viewport),
      enabled: app.layout(enabled),
      disabled: app.layout(disabled),
      phase_region: app.layout(phase),
      activation_region: app.layout(activations),
    });
    let completed = false;
    try {
      await waitForSampler(`${sampling}-ready.json`, "ready");
      await app.longPress(enabled);
      await app.waitUntil(() => countIs(1));
      await app.screenshot(`${output}/${theme}-native-enabled-released.png`);
      if (desktop) await app.hover(disabled);
      await app.screenshot(`${output}/${theme}-native-disabled-before.png`);
      if (desktop) {
        await app.drag(disabled, { x: 0, y: 0 });
      } else {
        // The view only supplies coordinates. The real disabled Button still
        // receives the physical contact at the same center point.
        const button = app.layout(disabled);
        const contact = app.layout(disabledContact);
        if (!button || !contact || button.hidden || button.clipped || contact.hidden || contact.clipped) {
          throw new Error("The disabled Button contact area is not visible");
        }
        const center = (rect: { x: number; y: number; width: number; height: number }) =>
          [rect.x + rect.width / 2, rect.y + rect.height / 2];
        expect(app.enabled(disabledContact)).toBe(true);
        expect(center(contact)).toEqual(center(button));
        await app.longPress(disabledContact);
      }
      expect(countIs(1)).toBe(true);
      await app.screenshot(`${output}/${theme}-native-disabled-released.png`);
      completed = true;
    } finally {
      await publish(`${sampling}-finished.json`, { version: 1, completed });
    }
    // Keep the native window open until the independent sampler has its last frame.
    await waitForSampler(`${sampling}-report.json`, "captured");
    expect(countIs(1)).toBe(true);
  }, 60000);
}
