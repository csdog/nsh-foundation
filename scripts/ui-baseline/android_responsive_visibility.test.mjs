import assert from "node:assert/strict";
import test from "node:test";

import {
  androidBackAtScrollEdge,
  androidContains,
  androidDialogContainers,
  measureAndroidResizable,
  measureAndroidSidebarSheet,
} from "../../apps/docs/tests/ui-baseline-detail-visibility.ts";

function rect(x, y, width, height, clipped = false) {
  return {
    x: Math.fround(x), y: Math.fround(y), width: Math.fround(width), height: Math.fround(height),
    hidden: false, clipped,
  };
}

const viewport = rect(0, 0, 411.42856, 914.2857);
const root = "id:visual-details-resizable-handle-dragged-light";
const frame = `${root} >> id:baseline-resizable-frame`;
const group = `${frame} >> id:resizable-group`;
const left = `${group} >> id:resizable-panel >> nth=0`;
const right = `${group} >> id:resizable-panel >> nth=1`;
const divider = `${group} >> role:adjustable[Resize sidebar and content]`;
const grip = `${divider} >> id:resizable-grip`;
const leftLabel = `${left} >> text:Sidebar`;
const rightLabel = `${right} >> text:Content`;
const dialog = "role:dialog[Workspace sidebar]";
const panel = `${dialog} >> id:sheet-panel`;
const surface = `${panel} >> id:sidebar-panel`;
const scroll = `${surface} >> id:sidebar-content`;
const history = `${scroll} >> role:button[History]`;
const header = `${surface} >> id:sidebar-team-switcher`;
const footer = `${surface} >> role:button[shadcn]`;

function appWith(boxes, hidden = []) {
  return { layout: (selector) => boxes[selector], shows: (selector) => Boolean(boxes[selector]) && !hidden.includes(selector) };
}

test("Android Resizable checks rounded painted leaves while its transparent structural panels span the frame", () => {
  // Official 47202330993, Resizable actual/light before any drag.
  const boxes = {
    [frame]: rect(16, 356.19049072265625, 379.4285583496094, 201.90475463867188),
    [group]: rect(17.14285659790039, 357.3333435058594, 377.1428527832031, 200, true),
    [divider]: rect(99.42857360839844, 357.3333435058594, 24, 200, true),
    [grip]: rect(105.52381134033203, 449.14288330078125, 12.190476417541504, 16, true),
    [left]: rect(17.14285659790039, 357.3333435058594, 94.0952377319336, 200, true),
    [right]: rect(112, 357.3333435058594, 282.28570556640625, 200, true),
    [leftLabel]: rect(39.619049072265625, 447.23809814453125, 48.761905670166016, 20.190475463867188, true),
    [rightLabel]: rect(228.1904754638672, 447.23809814453125, 49.904762268066406, 20.190475463867188, true),
  };
  assert.deepEqual(measureAndroidResizable(appWith(boxes), root, viewport),
    { left: boxes[left], right: boxes[right], grip: boxes[grip] });
  const clippedLabel = { ...boxes[leftLabel], x: boxes[left].x, y: boxes[left].y };
  assert.throws(() => measureAndroidResizable(appWith({ ...boxes, [leftLabel]: clippedLabel }), root, viewport),
    /rounded frame/);
  assert.throws(() => measureAndroidResizable(appWith(boxes, [grip]), root, viewport), /rounded frame/);
  assert.throws(() => measureAndroidResizable(appWith({ ...boxes, [left]: rect(0, 0, 94, 200, true) }), root, viewport),
    /measured parent/);
  assert.throws(() => measureAndroidResizable(appWith({ ...boxes, [leftLabel]: rect(40, 440, 48, 20, true) }), root, viewport),
    /measured parent/);
});

test("Android Sidebar proves the separate dialog and its painted landmarks relative to the modal, not the launcher", () => {
  // Official 47202330993, Sidebar actual/light after Android reports dialog insets.
  const boxes = {
    [dialog]: rect(0, 0, 411.4285583496094, 865.5238037109375, true),
    [panel]: rect(0, 0, 288, 865.5238037109375, true),
    [surface]: rect(0, 0, 288, 865.5238037109375, true),
    [scroll]: rect(0, 64, 288, 737.5238037109375, true),
    [history]: rect(33.14285659790039, 137.90475463867188, 222.85714721679688, 28.190475463867188, true),
    [header]: rect(8, 8, 272, 48, true),
    [footer]: rect(8, 809.5238037109375, 272, 48, true),
  };
  assert.equal(measureAndroidSidebarSheet(appWith(boxes), dialog, viewport).history, boxes[history]);
  assert.throws(() => measureAndroidSidebarSheet(appWith(boxes, [footer]), dialog, viewport), /native window/);
  assert.throws(() => measureAndroidSidebarSheet(appWith({ ...boxes, [scroll]: rect(0, 200, 288, 600) }), dialog, viewport),
    /native window/);
  assert.throws(() => measureAndroidSidebarSheet(appWith({ ...boxes, [panel]: rect(0, 0, 288, 800) }), dialog, viewport),
    /native window/);
  assert.throws(() => measureAndroidSidebarSheet(appWith({ ...boxes, [dialog]: viewport }), dialog, viewport), /fill/);
});

test("Android joins f32 split edges for Resizable and Data Table only on the same physical pixel", () => {
  const group = rect(16.76190567, 356.95239258, 377.90475464, 200.38095093, true);
  const panel = rect(168, group.y, 226.66667175, group.height, true);
  const scroll = rect(46.47619247, 417.1428833, 318.47619629, 84.19047546, true);
  const table = rect(46.47618866, 417.14285278, scroll.width, scroll.height, true);
  for (const [outer, inner] of [[group, panel], [scroll, table]]) {
    assert(androidContains(outer, inner, viewport));
    assert(!androidContains(outer, { ...inner, hidden: true }, viewport));
    assert(!androidContains(outer, { ...inner, width: inner.width + 1 / 2.625 }, viewport));
    assert(!androidContains(outer, inner, { ...viewport, height: 800 }));
  }
});

test("Android Dialog compares inputs in the window and rejects a pixel below the body", () => {
  const role = "role:dialog[Edit profile]";
  const modal = rect(0, 0, viewport.width, 865.5238037, true);
  const panel = rect(16, 243.04762, 379.42856, 379.42856);
  const body = rect(40.761906, 357.714294, 329.90475, 144);
  const input = rect(body.x, 514.666687, body.width, 35.8095245, true);
  const measure = (app) => androidDialogContainers(app, role, viewport, panel, body);
  const [, windowBody] = measure(appWith({ [role]: modal }));
  assert.throws(() => measure(appWith({ [role]: modal }, [role])), /Invalid Android Dialog/);
  assert.throws(() => measure(appWith({ [role]: { ...modal, hidden: true } })), /Invalid Android Dialog/);
  assert.throws(() => measure(appWith({ [role]: { ...modal, height: viewport.height + 1 / 2.625 } })),
    /Invalid Android Dialog/);
  assert(androidContains(windowBody, input, viewport));
  assert(!androidContains(windowBody, { ...input, y: input.y + 1 / 2.625 }, viewport));
});

test("Android submenu requires a measured scroll edge and rejects one pixel of clipping", () => {
  const menu = rect(0, 735.619, viewport.width, 178.66667);
  const frame = rect(4.952381, 740.571411, 401.90475, 169.14285);
  const row = rect(frame.x, 877.714294, frame.width, 32, true);
  const back = { type: "view", hidden: false, clipped: true, frame: row, children: [] };
  const scroll = { type: "scroll", hidden: false, clipped: false, frame, children: [back] };
  assert(androidBackAtScrollEdge([scroll], viewport, menu, row));
  assert(!androidBackAtScrollEdge([], viewport, menu, row));
  assert(!androidBackAtScrollEdge([{ ...scroll, hidden: true }], viewport, menu, row));
  assert(!androidBackAtScrollEdge([{ ...scroll, children: [] }], viewport, menu, row));
  const shorter = { ...scroll, frame: { ...frame, height: frame.height - 1 / 2.625 } };
  assert(!androidBackAtScrollEdge([shorter], viewport, menu, row));
});
