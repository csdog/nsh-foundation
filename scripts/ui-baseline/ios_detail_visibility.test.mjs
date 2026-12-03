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

// Replay iOS failure receipts, including all three Message Scroller controls.
for (const { state, target, clip, size, accepted, rejected, exact } of [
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
    accepted: rect(28, 258, 384, 440), rejected: rect(40, 258, 372, 415),
    exact: rect(41, 657, 57, 28, true),
  },
  {
    state: "message-scroller-opening-start", target: "role:button[end]", clip: "id:message-scroller-opening-card",
    size: rect(106.33333587646484, 657, 51, 28, true),
    accepted: rect(28, 258, 384, 440), rejected: rect(40, 258, 372, 415),
    exact: rect(106, 657, 51, 28, true),
  },
  {
    state: "message-scroller-opening-start", target: "role:button[last-anchor]", clip: "id:message-scroller-opening-card",
    size: rect(165.3333282470703, 657, 102.33333587646484, 28, true),
    accepted: rect(28, 258, 384, 440), rejected: rect(28, 258, 240, 428),
    exact: rect(165, 657, 102, 28, true),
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

// The invoice and Method leaves replay native measurements. The remaining
// leaves use representative widths so their real selector paths are covered.
for (const { target, section, row, role, column, x, y, width, cellX, cellY, cellWidth } of [
  { target: "text:Invoice", section: "header", row: 0, role: "columnheader", column: 0,
    x: 24, y: 376, width: 47.333333, cellX: 16, cellY: 366, cellWidth: 100 },
  { target: "text:Status", section: "header", row: 0, role: "columnheader", column: 1,
    x: 124, y: 376, width: 43.333333, cellX: 116, cellY: 366, cellWidth: 100 },
  { target: "text:Method", section: "header", row: 0, role: "columnheader", column: 2,
    x: 224, y: 376, width: 50.66666793823242, cellX: 216, cellY: 366, cellWidth: 152 },
  { target: "text:INV001", section: "body", row: 0, role: "cell", column: 0,
    x: 24, y: 415, width: 48.33333206176758, cellX: 16, cellY: 407, cellWidth: 100 },
  { target: "text:INV002", section: "body", row: 1, role: "cell", column: 0,
    x: 24, y: 452, width: 50.33333206176758, cellX: 16, cellY: 444, cellWidth: 100 },
  { target: "text:INV003", section: "body", row: 2, role: "cell", column: 0,
    x: 24, y: 489, width: 50.33333206176758, cellX: 16, cellY: 481, cellWidth: 100 },
  { target: "id:table-footer >> text:Total", section: "footer", row: 0, role: "cell", column: 0,
    x: 24, y: 527, width: 31.333334, cellX: 16, cellY: 519, cellWidth: 352 },
]) {
  test(`iOS Table ${target} must belong to its own measured cell within the scroll viewport`, () => {
    const scroll = `${root} >> id:table-viewport`;
    const cell = `${scroll} >> id:table >> id:table-${section} >> role:row >> nth=${row} >> role:${role} >> nth=${column}`;
    const leaf = `${cell} >> ${section === "footer" ? "text:Total" : target}`;
    const measured = rect(x, y, width, 20, true);
    const cellBounds = rect(cellX, cellY, cellWidth, section === "header" ? 40 : 36);
    const boxes = {
      [scroll]: rect(16, 366, 408, 224),
      [cell]: cellBounds,
      [leaf]: measured,
    };
    const app = { layout: (selector) => boxes[selector] };
    const proven = () => iosDetailHasProvenRoundoff(app, root, "table-footer-initial", target, viewport, measured);
    assert.equal(proven(), true);
    boxes[cell] = rect(cellX, cellY, 16, cellBounds.height);
    assert.equal(proven(), false);
    delete boxes[cell];
    assert.equal(proven(), false);
    boxes[cell] = { ...cellBounds, width: 420 };
    assert.equal(proven(), false);
    boxes[cell] = cellBounds;
    boxes[leaf] = { ...measured, y: measured.y + 1 };
    assert.equal(proven(), false);
    delete boxes[leaf];
    assert.equal(proven(), false);
  });
}

test("iOS Table caption must match the text in the caption group and fit its scroll viewport", () => {
  const scroll = `${root} >> id:table-viewport`;
  const target = "text:A list of your recent invoices.";
  const caption = `${scroll} >> id:table >> id:table-caption >> ${target}`;
  const measured = rect(105, 560, 181.333333, 20, true);
  const boxes = { [scroll]: rect(16, 366, 408, 224), [caption]: measured };
  const app = { layout: (selector) => boxes[selector] };
  const proven = () => iosDetailHasProvenRoundoff(app, root, "table-footer-initial", target, viewport, measured);
  assert.equal(proven(), true);
  boxes[scroll] = rect(16, 366, 260, 224);
  assert.equal(proven(), false);
  boxes[scroll] = rect(16, 366, 408, 224);
  delete boxes[caption];
  boxes[`${scroll} >> ${target}`] = measured;
  assert.equal(proven(), false);
});

test("neighboring iOS leaves and Android-only states cannot request the proof", () => {
  const unexpectedLayout = { layout: () => assert.fail("out-of-scope ancestor lookup") };
  const box = rect(224, 376, 50.66666793823242, 20, true);
  assert.equal(iosDetailHasProvenRoundoff(unexpectedLayout, root, "table-footer-initial", "text:Amount", viewport, box), false);
  assert.equal(iosDetailHasProvenRoundoff(unexpectedLayout, root, "data-table-page-two", "text:Method", viewport, box), false);
  assert.equal(iosDetailHasProvenRoundoff(unexpectedLayout, root, "table-footer-initial", "text:INV004", viewport, box), false);
  assert.equal(iosDetailHasProvenRoundoff(unexpectedLayout, root, "message-scroller-opening-start",
    "role:button[Send]", viewport, box), false);
  assert.equal(iosDetailHasProvenRoundoff(unexpectedLayout, root, "message-scroller-opening-start",
    "id:message-scroller-viewport", viewport, box), false);
});
