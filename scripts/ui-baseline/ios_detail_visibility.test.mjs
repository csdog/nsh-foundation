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

// Leaf boxes come from iOS failure receipts. The new RTL clip also comes from the native log.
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
  {
    state: "direction-arabic-rtl", target: "id:card-rtl-sign-up", clip: "id:card-rtl",
    size: rect(48, 347, 96.66666412353516, 28, true),
    accepted: rect(28, 327, 384, 374), rejected: rect(38, 347, 374, 354),
    exact: rect(48, 347, 97, 28, true),
  },
  {
    state: "message-scroller-opening-start", target: "role:button[start]", clip: "id:message-scroller-opening-card",
    size: rect(41, 657, 57.33333206176758, 28, true),
    accepted: rect(28, 270, 384, 432), rejected: rect(40, 270, 372, 415),
    exact: rect(41, 657, 57, 28, true),
  },
  {
    state: "message-scroller-opening-start", target: "role:button[end]", clip: "id:message-scroller-opening-card",
    size: rect(106.33333587646484, 657, 51, 28, true),
    accepted: rect(28, 270, 384, 432), rejected: rect(40, 270, 372, 415),
    exact: rect(106, 657, 51, 28, true),
  },
]) {
  test(`iOS ${state} / ${target} requires f32 roundoff and a contained, matching leaf`, () => {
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

for (const [row, invoice, y, width] of [
  [0, "text:INV001", 415, 48.33333206176758],
  [1, "text:INV002", 452, 50.33333206176758],
]) {
  test(`iOS Table ${invoice} must belong to its measured body cell within the scroll viewport`, () => {
    const scroll = `${root} >> id:table-viewport`;
    const cell = `${scroll} >> id:table >> id:table-body >> role:row >> nth=${row} >> role:cell >> nth=0`;
    const exactLeaf = rect(24, y, width, 20, true);
    const boxes = {
      [scroll]: rect(16, 366, 408, 224),
      [cell]: rect(16, y - 10, 100, 40),
      [`${cell} >> ${invoice}`]: exactLeaf,
      [`${scroll} >> ${invoice}`]: exactLeaf,
    };
    const app = { layout: (selector) => boxes[selector] };
    const proven = () => iosDetailHasProvenRoundoff(app, root, "table-footer-initial", invoice, viewport, exactLeaf);
    assert.equal(proven(), true);
    boxes[cell] = rect(16, y - 10, 40, 40);
    assert.equal(proven(), false);
    delete boxes[cell];
    assert.equal(proven(), false);
    boxes[cell] = rect(16, y - 10, 100, 40);
    delete boxes[`${cell} >> ${invoice}`];
    assert.equal(proven(), false);
  });
}

test("neighboring iOS leaves and Android-only states cannot request the proof", () => {
  const unexpectedLayout = { layout: () => assert.fail("out-of-scope ancestor lookup") };
  const box = rect(224, 376, 50.66666793823242, 20, true);
  assert.equal(iosDetailHasProvenRoundoff(unexpectedLayout, root, "table-footer-initial", "text:Status", viewport, box), false);
  assert.equal(iosDetailHasProvenRoundoff(unexpectedLayout, root, "data-table-page-two", "text:Method", viewport, box), false);
  assert.equal(iosDetailHasProvenRoundoff(unexpectedLayout, root, "table-footer-initial", "text:INV003", viewport, box), false);
  assert.equal(iosDetailHasProvenRoundoff(unexpectedLayout, root, "message-scroller-opening-start",
    "role:button[last-anchor]", viewport, box), false);
});
