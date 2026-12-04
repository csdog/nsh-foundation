import { expect, open, test } from "nsh/test";
import { firstFrameBudgetMs, nonce } from "./calibration-session";
import { classifyStatus } from "./status";

test("frame calibration real input", async () => {
  if (!/^[0-9a-f]{16}$/.test(nonce) || nonce === "0000000000000000") throw new Error("Invalid session nonce");
  const app = await open("./FrameCadence.tsx", { locale: "en-US" });
  const viewport = "id:frame-cadence-viewport";
  const strip = "id:frame-cadence-calibration";
  const swatch = "id:frame-cadence-swatch";
  await app.waitFor(viewport);
  await app.waitFor(strip);
  await app.waitFor(swatch);
  const geometry = { viewport: app.layout(viewport), strip: app.layout(strip), swatch: app.layout(swatch) };
  if (!geometry.viewport || !geometry.strip || !geometry.swatch) throw new Error("Missing native layout");
  const scale = 1080 / geometry.viewport.width;
  if (geometry.viewport.x !== 0 || geometry.viewport.y !== 0
    || Math.abs(geometry.viewport.height * scale - 2400) > 1) throw new Error("Expected the full portrait control");
  const x = Math.round((geometry.swatch.x + geometry.swatch.width / 2) * scale);
  const y = Math.round((geometry.swatch.y + geometry.swatch.height / 2) * scale);
  const attempt = Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");
  console.log("Frame calibration layout " + JSON.stringify(geometry));
  expect(app.shows("text:Hold to mark input")).toBe(true);
  // The stock screenshot invalidates once. Finish it before permitting the RPC to start.
  await app.screenshot(`.nsh/calibration-ready-${nonce}-${attempt}-${x}-${y}.png`);
  const statusUri = `asset:/.nsh/ui-motion-recorder-calibration-${nonce}-${attempt}.txt`;
  const deadline = Date.now() + 15_000;
  while (Date.now() < deadline) {
    const status = await fetch(statusUri, { cache: "no-store" })
      .then((reply) => reply.ok ? reply.text() : "").catch(() => "");
    if (status) {
      const launchWall = Date.now();
      const acknowledgement = classifyStatus(status, nonce, attempt, launchWall, firstFrameBudgetMs);
      if (acknowledgement !== "ready") throw new Error(`Invalid capture acknowledgement (${acknowledgement})`);
      // The observer measures raw frame coverage. The native step may settle after the stream ends.
      await app.longPress("id:frame-cadence-event");
      await app.waitFor("text:Input marked");
      console.log("Frame calibration host dispatch " + JSON.stringify({ nonce, attempt, launchWall }));
      return;
    }
    // This polls a local host asset sequentially before the first-frame deadline.
    await new Promise((resolve) => setTimeout(resolve, 2));
  }
  throw new Error("No first raw host frame acknowledgement");
});
