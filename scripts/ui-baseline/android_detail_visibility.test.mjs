import assert from "node:assert/strict";
import test from "node:test";

import {
  androidDetailIsInsideClips,
  hasF32IntersectionRounding,
  requiresAndroidDetailClipProof,
} from "../../apps/docs/tests/ui-baseline-detail-visibility.ts";

function rect(x, y, width, height, clipped = false) {
  return {
    x: Math.fround(x), y: Math.fround(y), width: Math.fround(width), height: Math.fround(height),
    hidden: false, clipped,
  };
}

const viewport = rect(0, 0, 1080 / 2.625, 2400 / 2.625);
const root = "id:fixture";
const rounds = ({ x, y, width, height }) =>
  hasF32IntersectionRounding(x, width) || hasF32IntersectionRounding(y, height);
const appWith = (boxes) => ({ layout: (selector) => boxes[selector] });

test("a rounded Card can genuinely clip the chart despite the archived f32 signature", () => {
  const state = "chart-mobile-series";
  const target = "label:Daily page views";
  const card = `${root} >> id:chart-interactive-card`;
  const plot = rect(28.190475463867188, 416.76190185546875, 355.4285583496094, 224, true);
  const bottom = Math.fround(plot.y + plot.height);
  const boxes = { [card]: rect(16, 272, 379.4285583, bottom - 272), [`${card} >> ${target}`]: plot };
  assert(rounds(plot));
  assert(requiresAndroidDetailClipProof(state, target, false));
  assert.equal(androidDetailIsInsideClips(appWith(boxes), root, state, target, viewport, plot), false);
  const unflaggedPlot = { ...plot, clipped: false };
  boxes[`${card} >> ${target}`] = unflaggedPlot;
  assert.equal(androidDetailIsInsideClips(appWith(boxes), root, state, target, viewport, unflaggedPlot), false);

  // The documented axis-enabled example pads its plot pane by 26dp below the chart.
  boxes[card] = rect(16, 272, 379.4285583, bottom + 26 - 272);
  assert.equal(androidDetailIsInsideClips(appWith(boxes), root, state, target, viewport, unflaggedPlot), true);
});

test("Data Table structure alone cannot certify paint inside its row and rounded frame", () => {
  const state = "data-table-page-two";
  const semanticTable = "role:table[Invoices]";
  const frame = `${root} >> id:data-table-clip`;
  const scroll = `${frame} >> id:data-table-viewport`;
  const table = `${scroll} >> ${semanticTable}`;
  const header = `${table} >> role:row >> nth=0`;
  const row = `${table} >> role:row >> nth=1`;
  const headerTarget = `${semanticTable} >> role:row >> nth=0 >> text:Invoice`;
  const itemTarget = `${semanticTable} >> role:row >> nth=1 >> text:INV-003`;
  const firstCell = `${header} >> text:Invoice`;
  const invoice = `${row} >> text:INV-003`;
  const visibleItem = rect(94.85714721679688, 468.9523620605469, 50.66666793823242, 20.190475463867188, true);
  const clippedHeader = rect(42.1, 422.25, 4.1, 4, true);
  const boxes = {
    [frame]: rect(40, 420, 320, 100),
    [scroll]: rect(41, 421, 318, 98),
    [table]: rect(41, 421, 318, 98),
    [header]: rect(41, 421, 318, 40),
    [row]: rect(41, 461, 318, 58),
    [firstCell]: clippedHeader,
    [invoice]: visibleItem,
  };
  const app = appWith(boxes);
  assert.equal(requiresAndroidDetailClipProof(state, semanticTable, true), false);
  assert.equal(androidDetailIsInsideClips(app, root, state, semanticTable, viewport, boxes[table]), false);
  assert(requiresAndroidDetailClipProof(state, headerTarget, false));
  assert(rounds(clippedHeader));
  assert.equal(androidDetailIsInsideClips(app, root, state, headerTarget, viewport, clippedHeader), false);
  boxes[firstCell] = { ...clippedHeader, clipped: false };
  assert.equal(androidDetailIsInsideClips(app, root, state, headerTarget, viewport, boxes[firstCell]), false);
  assert.equal(androidDetailIsInsideClips(app, root, state, itemTarget, viewport, visibleItem), true);
  boxes[row] = rect(41, 461, 318, 20);
  assert.equal(androidDetailIsInsideClips(app, root, state, itemTarget, viewport, visibleItem), false);
});

test("a Trace f32 signature cannot bypass the unmeasured Collapsible reveal clip", () => {
  const state = "trace-disclosure-open";
  const target = "id:trace-disclosure >> text:$ node --version";
  const body = `${root} >> id:trace-disclosure`;
  const code = `${body} >> id:code-block-vertical-viewport`;
  const text = rect(52.19047546386719, 451.4285888671875, 327.23809814453125, 17.904762268066406, true);
  assert(rounds(text));
  assert.equal(requiresAndroidDetailClipProof(state, target, true), false);
  assert.equal(androidDetailIsInsideClips(appWith({
    [body]: rect(20, 440, 372, 60),
    [code]: rect(30, 445, 360, 40),
    [`${code} >> text:$ node --version`]: text,
  }), root, state, target, viewport, text), false);
});
