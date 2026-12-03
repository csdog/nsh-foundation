import { exists, readFile, rename, writeFile } from "fs/promises";
import { expect, open, test } from "nsh/test";
import { captures } from "./ui-visual-slider-interior-cases";

async function publish(path: string, payload: object) {
  await writeFile(`${path}.tmp`, JSON.stringify(payload));
  await rename(`${path}.tmp`, path);
}

async function waitFor(path: string, nonce: string, stage: string) {
  const until = Date.now() + 9000;
  while (Date.now() < until) {
    if (await exists(path)) {
      const receipt = JSON.parse(await readFile(path, "utf8"));
      if (receipt.nonce !== nonce || receipt.stage !== stage) throw new Error(`Invalid Slider receipt: ${path}`);
      return receipt;
    }
    await new Promise<void>((resolve) => setTimeout(resolve, 15));
  }
  throw new Error(`Missing Slider ${stage} receipt`);
}

for (const { theme, nonce, output } of captures) {
  test(`slider-touch-dragged-phone-${theme}`, async () => {
    const app = await open("../../apps/docs/tests/ui-visual-slider-interior-android.tsx", {
      locale: "en-US", reducedMotion: true, colorScheme: theme, host: { params: { theme, nonce } },
    });
    const track = "id:slider-track";
    const thumb = "id:slider-thumb";
    const prefix = `${output}/slider-touch-dragged-phone-${theme}`;
    const layout = (phase: "ready" | "down" | "up", value: number) => {
      const viewport = app.layout(`id:slider-interior-${theme}-${phase}`);
      const rail = app.layout(track);
      const handle = app.layout(thumb);
      if (!viewport || !rail || !handle || [viewport, rail, handle].some((box) => box.hidden || box.clipped)) return;
      const travel = rail.width - handle.width;
      if (travel <= 0 || Math.abs(handle.x - rail.x - travel * value / 100) > Math.min(0.75, travel / 250)) return;
      return { viewport, track: rail, thumb: handle };
    };
    const verify = async (phase: "ready" | "down" | "up", value: number) => {
      await app.waitUntil(() => Boolean(layout(phase, value)), { timeout: 650 });
      const observed = layout(phase, value);
      if (!observed) throw new Error(`Slider changed before recording ${phase} at ${value}`);
      return observed;
    };
    await app.waitFor(`id:slider-interior-${theme}-ready`);
    await app.waitFor(thumb);
    expect(app.accessibility(thumb)?.role).toBe("adjustable");
    expect(app.accessibility(thumb)?.name).toBe("Volume");
    expect(app.enabled(thumb)).toBe(true);
    const initial = await verify("ready", 75);
    await app.screenshot(`${prefix}-before.png`);
    await publish(`${prefix}-request.json`, { stage: "request", nonce, theme, ...initial });
    const endpoint = await waitFor(`${prefix}-endpoint.json`, nonce, "endpoint");
    await publish(`${prefix}-held.json`, {
      stage: "held", nonce, theme, endpointMs: endpoint.endpointMs, ...await verify("down", 90),
    });
    await waitFor(`${prefix}-up.json`, nonce, "up");
    const released = await verify("up", 90);
    await app.screenshot(`${prefix}.png`);
    if (!layout("up", 90)) throw new Error("Slider changed after the final original screenshot");
    await publish(`${prefix}-released.json`, { stage: "released", nonce, theme, ...released });
    await waitFor(`${prefix}-captured.json`, nonce, "captured");
  }, 65000);
}
