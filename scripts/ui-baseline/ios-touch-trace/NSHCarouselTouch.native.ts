import { expect, open, test } from "nsh/test";
import { trials } from "./ios-carousel-touch-case";

async function waitForHost(name: string, phase: string) {
  if (!/^ios-carousel-(?:record|finalize|resume)-[a-z0-9-]+\.txt$/.test(name)) {
    throw new Error("Expected an isolated host phase marker");
  }
  const uri = `asset:/.nsh/${name}`;
  const deadline = Date.now() + 40_000;
  while (Date.now() < deadline) {
    const state = await fetch(uri, { cache: "no-store" })
      .then((reply) => reply.text()).catch(() => "");
    if (state === phase) return;
    if (state === "interruption-failed") throw new Error(`Host diagnostic failed before ${phase}`);
    await new Promise<void>((resolve) => setTimeout(resolve, 50));
  }
  throw new Error(`No host marker for ${phase}`);
}

for (const { mode, output, recordMarker, finalizeMarker, resumeMarker } of trials) {
  test(`ios-carousel-touch-${mode}`, async () => {
    if (mode !== "lift" && mode !== "interruption" && mode !== "foreground-pan") throw new Error("Choose one iOS touch trial");
    const app = await open("./ios-carousel-pilot-fixture.tsx", {
      locale: "en-US",
      colorScheme: "light",
    });
    const carousel = "role:region[Featured places]";
    const first = `${carousel} >> role:group[Slide 1 of 3]`;
    const mountain = `${first} >> text:Mountain`;
    const previous = `${carousel} >> role:button[Previous slide]`;
    await app.waitFor(mountain);
    await app.waitFor(previous);
    expect(app.enabled(previous)).toBe(false);
    const slide = app.layout(first);
    const target = app.layout(mountain);
    const track = app.layout(carousel);
    const viewport = app.layout("id:ios-carousel-pilot-viewport");
    if (!slide || slide.hidden || slide.clipped || !target || target.hidden || target.clipped
      || !track || track.hidden || track.clipped || !viewport || viewport.hidden || viewport.clipped) {
      throw new Error("The original first Carousel slide or its touch target is unavailable");
    }
    const x = target.x + target.width / 2;
    const y = target.y + target.height / 2;
    const distance = Math.floor(Math.min(48, slide.width * 0.2, x - 24));
    if (distance < 16) throw new Error("The Carousel slide cannot hold a controlled short drag");
    // The filename keeps geometry and its point-to-pixel anchor with the same native PNG.
    const geometry = [x - 2, y - 2, x + 2, y + 2, slide.width / 2, distance,
      track.x, track.y, track.width, track.height, viewport.width]
      .map((point) => Math.round(point * 1000)).join("_");
    await app.screenshot(`${output}/before_${geometry}.png`);
    await waitForHost(recordMarker, "recording");

    const frameRestored = async () => {
      await app.waitUntil(() => {
        const resting = app.layout(first);
        return Boolean(resting && !resting.hidden && !resting.clipped
          && Math.abs(resting.x - slide.x) <= 2 && Math.abs(resting.y - slide.y) <= 2
          && !app.enabled(previous));
      });
      await app.screenshot(`${output}/restored.png`);
    };
    await app.dragAndHold(mountain, { x: -distance });
    if (mode === "foreground-pan") {
      try {
        // The SDK hook requests pan cancellation only after producing these PNG bytes.
        await app.screenshot(`${output}/held.png`);
        await app.wait(800);
        await frameRestored();
        await waitForHost(finalizeMarker, "archived");
      } finally {
        // The recording and original touch trace have been archived before cleanup.
        await app.drop();
      }
      return;
    }
    if (mode === "lift") {
      try {
        await app.screenshot(`${output}/held.png`);
        await app.wait(200);
      } finally {
        await app.drop();
      }
    } else {
      await app.screenshot(`${output}/held.png`);
      // UIKit owns the interrupted touch; an injected Up would invalidate the evidence.
      await waitForHost(resumeMarker, "foreground-observed");
    }
    await frameRestored();
    // Keep this process alive while the host stops the recorder and copies raw traces.
    await waitForHost(finalizeMarker, "archived");
  }, 145_000);
}
