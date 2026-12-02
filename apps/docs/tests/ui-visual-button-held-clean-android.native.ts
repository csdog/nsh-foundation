import { exists, readFile, rename, writeFile } from "fs/promises";
import { expect, open, test } from "nsh/test";
import { captures } from "./ui-visual-button-held-cases";

async function publish(path: string, value: object) {
  const temp = `${path}.tmp`;
  await writeFile(temp, JSON.stringify(value));
  await rename(temp, path);
}

async function waitForProbe(path: string, status: string) {
  const deadline = Date.now() + 12_000;
  while (Date.now() < deadline) {
    if (await exists(path)) {
      const reply = JSON.parse(await readFile(path, "utf8"));
      if (reply.status === status) return;
      throw new Error(reply.reason ?? `Expected ${status}, got ${reply.status}`);
    }
    await new Promise<void>((resolve) => setTimeout(resolve, 20));
  }
  throw new Error(`Android Button probe did not report ${status}`);
}

for (const { theme, output } of captures) {
  test(`button-held-clean-android-${theme}`, async () => {
    const app = await open("../../apps/docs/tests/ui-visual-button-held.tsx", {
      locale: "en-US",
      reducedMotion: true,
      colorScheme: theme,
      host: { params: { theme, observeInput: true, cleanButtonEvidence: true } },
    });
    const viewport = `id:button-held-viewport-${theme}`;
    const enabled = `${viewport} >> role:button[Available]`;
    const disabled = `${viewport} >> role:button[Unavailable]`;
    await app.waitFor(enabled);
    await app.waitFor(disabled);
    expect(app.enabled(enabled)).toBe(true);
    expect(app.enabled(disabled)).toBe(false);
    for (const kind of ["enabled", "disabled"] as const) {
      const name = `${theme}-clean-android-${kind}`;
      const prefix = `${output}/${name}`;
      await app.screenshot(`${prefix}-before.png`);
      await publish(`${prefix}-request.json`, {
        version: 2, theme, button: kind,
        viewport: app.layout(viewport), enabled: app.layout(enabled), disabled: app.layout(disabled),
      });
      await waitForProbe(`${prefix}-down.json`, "down");
      for (const index of [1, 2]) await app.screenshot(`${prefix}-held-${index}.png`);
      await publish(`${prefix}-held.json`, { status: "held" });
      await waitForProbe(`${prefix}-up.json`, "up");
      await app.screenshot(`${prefix}-released.png`);
      await publish(`${prefix}-released.json`, { status: "released" });
      await waitForProbe(`${prefix}-report.json`, "captured");
    }
  }, 60000);
}
