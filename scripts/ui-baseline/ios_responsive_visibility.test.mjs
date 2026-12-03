import assert from "node:assert/strict";
import test from "node:test";

import {
  measureIosResizableLabels, measureIosSidebarSheet,
} from "../../apps/docs/tests/ui-baseline-ios-responsive-visibility.ts";

const viewport = rect(0, 0, 440, 956);
const resizableRoot = "id:visual-details-resizable-handle-dragged-light";
const frame = `${resizableRoot} >> id:baseline-resizable-frame`;
const group = `${frame} >> id:resizable-group`;
const left = `${group} >> id:resizable-panel >> nth=0`;
const right = `${group} >> id:resizable-panel >> nth=1`;
const label = `${left} >> text:Sidebar`;
const dialog = "role:dialog[Workspace sidebar]";
const panel = `${dialog} >> id:sheet-panel`;
const surface = `${panel} >> id:sidebar-panel`;
const scroll = `${surface} >> id:sidebar-content`;
const history = `${scroll} >> role:button[History]`;
const header = `${surface} >> id:sidebar-team-switcher`;
const footer = `${surface} >> role:button[shadcn]`;

function rect(x, y, width, height, clipped = false) {
  return {
    x: Math.fround(x), y: Math.fround(y), width: Math.fround(width), height: Math.fround(height),
    hidden: false, clipped,
  };
}

function appWith(boxes, hidden = []) {
  return { layout: (selector) => boxes[selector], shows: (selector) => Boolean(boxes[selector]) && !hidden.includes(selector) };
}

test("iOS Resizable allows the archived label roundoff only inside the live panel and rounded frame", () => {
  // Left panel and label are from 47202656478 after drag. The other boxes exercise the checks.
  const boxes = {
    [frame]: rect(28, 377, 384, 202),
    [group]: rect(29, 378, 382, 200),
    [left]: rect(29, 378, 151.3333282470703, 200),
    [right]: rect(181.3333282470703, 378, 229.6666717529297, 200),
    [label]: rect(78.33332824707031, 468, 52.33333206176758, 20, true),
    [`${right} >> text:Content`]: rect(268, 468, 52, 20),
  };
  assert.equal(measureIosResizableLabels(appWith(boxes), resizableRoot, viewport).labels[0].label, boxes[label]);
  assert.throws(() => measureIosResizableLabels(appWith(boxes, [label]), resizableRoot, viewport), /painted frame/);
  assert.throws(() => measureIosResizableLabels(appWith({
    ...boxes, [label]: rect(29, 378, 52.33333206176758, 20, true),
  }), resizableRoot, viewport), /painted frame/);
  assert.throws(() => measureIosResizableLabels(appWith({
    ...boxes, [label]: rect(78, 468, 52, 20, true),
  }), resizableRoot, viewport), /measured parent/);
  assert.throws(() => measureIosResizableLabels(appWith({
    ...boxes, [left]: { ...boxes[left], clipped: true },
  }), resizableRoot, viewport), /measured parent/);
});

test("iOS Sidebar requires the exact fullscreen presentation and the true inner scroll viewport", () => {
  // The 440×956 fixture and 288×956 panel are archived. Landmark measurements model live selector responses.
  const boxes = {
    [dialog]: rect(0, 0, 440, 956, true),
    [panel]: rect(0, 0, 288, 956, true),
    [surface]: rect(0, 0, 288, 956, true),
    [scroll]: rect(0, 64, 288, 828, true),
    [history]: rect(33, 138, 223, 28, true),
    [header]: rect(8, 8, 272, 48, true),
    [footer]: rect(8, 900, 272, 48, true),
  };
  assert.equal(measureIosSidebarSheet(appWith(boxes), dialog, viewport).history, boxes[history]);
  assert.throws(() => measureIosSidebarSheet(appWith(boxes, [footer]), dialog, viewport), /UIKit presentation/);
  assert.throws(() => measureIosSidebarSheet(appWith({
    ...boxes, [history]: rect(33, 16, 223, 28, true),
  }), dialog, viewport), /UIKit presentation/);
  assert.throws(() => measureIosSidebarSheet(appWith({
    ...boxes, [dialog]: rect(0, 0, 439, 956, true),
  }), dialog, viewport), /fullscreen presentation/);
  assert.throws(() => measureIosSidebarSheet(appWith({
    ...boxes, [footer]: rect(8, 880, 272, 48, true),
  }), dialog, viewport), /fullscreen presentation/);
});
