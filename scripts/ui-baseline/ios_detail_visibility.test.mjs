import assert from "node:assert/strict";
import test from "node:test";

import { iosDetailHasProvenRoundoff } from "../../apps/docs/tests/ui-baseline-detail-visibility.ts";

function rect(x, y, width, height, clipped = false) {
  return {
    x: Math.fround(x), y: Math.fround(y), width: Math.fround(width), height: Math.fround(height),
    hidden: false, clipped,
  };
}

const viewport = rect(0, 0, 440, 956);
const root = "id:fixture";

// Leaf boxes come from both failed iOS rounds. Ancestors are test data.
for (const { state, target, clip, size, accepted, rejected, exact } of [
  {
    state: "table-footer-initial", target: "text:Method", clip: "id:table-viewport",
    size: rect(224, 376, 50.66666793823242, 20, true),
    accepted: rect(16, 350, 408, 300), rejected: rect(16, 350, 248, 300),
    exact: rect(224, 376, 50, 20, true),
  },
  {
    state: "chart-mobile-series", target: "label:Daily page views", clip: "id:chart-interactive-card",
    size: rect(28, 437.6666564941406, 384, 224, true),
    accepted: rect(16, 320, 408, 375), rejected: rect(16, 320, 408, 342),
    exact: rect(28, 438, 384, 224, true),
  },
  {
    state: "direction-arabic-rtl", target: "text:تسجيل الدخول إلى حسابك", clip: "id:card-rtl",
    size: rect(150.66665649414062, 347, 241.3333282470703, 24, true),
    accepted: rect(16, 318, 392, 300), rejected: rect(16, 346, 377, 300),
    exact: rect(151, 347, 241, 24, true),
  },
]) {
  test(`iOS ${state} requires f32 roundoff and a contained, matching leaf`, () => {
    const host = `${root} >> ${clip}`;
    const nested = `${host} >> ${target}`;
    const boxes = { [host]: accepted, [nested]: size };
    const app = { layout: (selector) => boxes[selector] };
    const prove = (bounds) => iosDetailHasProvenRoundoff(app, root, state, target, viewport, bounds);

    assert.equal(prove(size), true);
    assert.equal(prove({ ...size, clipped: false }), false);
    boxes[nested] = exact;
    assert.equal(prove(exact), false);
    assert.equal(prove(size), false);
    boxes[nested] = size;
    boxes[host] = rejected;
    assert.equal(prove(size), false);
    delete boxes[host];
    assert.equal(prove(size), false);
  });
}

test("neighboring iOS leaves and Android-only states cannot request the proof", () => {
  const unexpectedLayout = { layout: () => assert.fail("out-of-scope ancestor lookup") };
  const box = rect(224, 376, 50.66666793823242, 20, true);
  assert.equal(iosDetailHasProvenRoundoff(unexpectedLayout, root, "table-footer-initial", "text:Status", viewport, box), false);
  assert.equal(iosDetailHasProvenRoundoff(unexpectedLayout, root, "data-table-page-two", "text:Method", viewport, box), false);
});
