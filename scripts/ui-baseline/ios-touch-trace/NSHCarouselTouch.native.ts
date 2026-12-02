import { expect, open, test } from "nsh/test";
import { mode, output, resumeMarker } from "./ios-carousel-touch-case";

async function waitForResume() {
  if (!/^ios-carousel-resume-[a-z0-9-]+\.txt$/.test(resumeMarker)) {
    throw new Error("Expected an isolated scene resume marker");
  }
  const uri = `asset:/.nsh/${resumeMarker}`;
  const deadline = Date.now() + 40_000;
  while (Date.now() < deadline) {
    const state = await fetch(uri, { cache: "no-store" })
      .then((reply) => reply.text()).catch(() => "");
    if (state === "foreground-observed") return;
    if (state === "interruption-failed") throw new Error("System Home diagnostic failed");
    await new Promise<void>((resolve) => setTimeout(resolve, 50));
  }
  throw new Error("No foreground marker from the system Home diagnostic");
}

test(`ios-carousel-touch-${mode}`, async () => {
  if (mode !== "lift" && mode !== "interruption") throw new Error("Choose one iOS touch trial");
  const app = await open("../../apps/docs/tests/ui-baseline-carousel-last-edge.tsx", {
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
  if (!slide || slide.hidden || slide.clipped || !target || target.hidden || target.clipped) {
    throw new Error("The original first Carousel slide or its touch target is unavailable");
  }
  const x = target.x + target.width / 2;
  const y = target.y + target.height / 2;
  const distance = Math.floor(Math.min(48, slide.width * 0.2, x - 24));
  if (distance < 16) throw new Error("The Carousel slide cannot hold a controlled short drag");
  await app.screenshot(`${output}/before.png`);
  console.log(`NSH_CAROUSEL_TOUCH ${JSON.stringify({
    mode, startRect: [x - 2, y - 2, x + 2, y + 2], halfPage: slide.width / 2, distance,
  })}`);

  await app.dragAndHold(mountain, { x: -distance });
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
    await waitForResume();
  }
  await app.waitUntil(() => {
    const resting = app.layout(first);
    return Boolean(resting && !resting.hidden && !resting.clipped
      && Math.abs(resting.x - slide.x) <= 2 && Math.abs(resting.y - slide.y) <= 2
      && !app.enabled(previous));
  });
  await app.screenshot(`${output}/restored.png`);
}, 65_000);
