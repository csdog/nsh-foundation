import type { LayoutTreeNode, open } from "nsh/test";

export const intersectionEpsilon = 0.001;

export function hasF32IntersectionRounding(origin: number, size: number) {
  const reconstructed = Math.fround(Math.fround(origin + size) - origin);
  return reconstructed !== size && Math.abs(reconstructed - size) <= intersectionEpsilon;
}

const detailClipPaths: Readonly<Record<string, readonly string[]>> = {
  "table-footer-initial": ["id:table-viewport"],
  "chart-mobile-series": ["id:chart-interactive-card"],
  "direction-arabic-rtl": ["id:card-rtl"],
  "code-block-line-numbers": ["id:code-block-horizontal-viewport"],
  "data-table-page-two": ["id:data-table-clip", "id:data-table-viewport"],
  "message-scroller-opening-start": ["id:message-scroller-opening-card"],
};

const tableHeaderCell = (column: number) =>
  `id:table >> id:table-header >> role:row >> nth=0 >> role:columnheader >> nth=${column}`;
const tableInvoiceCell = (row: number) =>
  `id:table >> id:table-body >> role:row >> nth=${row} >> role:cell >> nth=0`;

// The table scrolls horizontally. The viewport clips the caption, while
// visible cells must also contain their own text. The Amount column is offscreen.
const iosTableFooterProofs: Readonly<Record<string, { cell?: string; leaf?: string }>> = {
  "text:Invoice": { cell: tableHeaderCell(0) },
  "text:Status": { cell: tableHeaderCell(1) },
  "text:Method": { cell: tableHeaderCell(2) },
  "text:INV001": { cell: tableInvoiceCell(0) },
  "text:INV002": { cell: tableInvoiceCell(1) },
  "text:INV003": { cell: tableInvoiceCell(2) },
  "id:table-footer >> text:Total": {
    cell: "id:table >> id:table-footer >> role:row >> nth=0 >> role:cell >> nth=0",
    leaf: "text:Total",
  },
  "text:A list of your recent invoices.": {
    leaf: "id:table >> id:table-caption >> text:A list of your recent invoices.",
  },
};

const iosRoundoffTargets: Readonly<Record<string, readonly string[]>> = {
  "table-footer-initial": Object.keys(iosTableFooterProofs),
  "chart-mobile-series": ["label:Daily page views"],
  "direction-arabic-rtl": ["text:تسجيل الدخول إلى حسابك", "id:card-rtl-sign-up"],
  "message-scroller-opening-start": ["role:button[start]", "role:button[end]", "role:button[last-anchor]"],
};

const messageScrollerCard = "id:message-scroller-opening-card";

const invoiceTable = /^role:table\[Invoices\] >> (role:row >> nth=[01]) >> (text:.+)$/;

export function requiresAndroidDetailClipProof(state: string, target: string, rounded: boolean) {
  if (state === "data-table-page-two") return invoiceTable.test(target);
  return Object.hasOwn(detailClipPaths, state)
    && (rounded || (state === "chart-mobile-series" && target === "label:Daily page views"));
}

type DetailApp = Pick<Awaited<ReturnType<typeof open>>, "layout">;
export type DetailBounds = NonNullable<ReturnType<DetailApp["layout"]>>;

function detailRect({ x, y, width, height }: DetailBounds) {
  return { left: x, top: y, right: Math.fround(x + width), bottom: Math.fround(y + height) };
}

export function containsDetailBounds(outer: DetailBounds, inner: DetailBounds) {
  const a = detailRect(outer);
  const b = detailRect(inner);
  return !inner.hidden && a.left <= b.left && b.left < b.right && b.right <= a.right
    && a.top <= b.top && b.top < b.bottom && b.bottom <= a.bottom;
}

// Android's native agent locates descendants of a scroll in window pixels,
// but accumulates the other frames in f32 points. Only join unequal edges
// when both reconstruct the same physical pixel on the calibrated runner.
export function androidContains(outer: DetailBounds, inner: DetailBounds, viewport: DetailBounds) {
  if (viewport.hidden || viewport.clipped || outer.hidden || inner.hidden) return false;
  if (containsDetailBounds(outer, inner)) return true;
  const scale = 2.625;
  if (viewport.width !== Math.fround(1080 / scale) || viewport.height !== Math.fround(2400 / scale)) return false;
  const before = (lo: number, hi: number) => {
    if (lo <= hi) return true;
    const edge = Math.round(lo * scale) / scale;
    return lo - hi <= intersectionEpsilon && Math.abs(lo - edge) <= intersectionEpsilon
      && Math.abs(hi - edge) <= intersectionEpsilon;
  };
  const a = detailRect(outer);
  const b = detailRect(inner);
  return b.left < b.right && b.top < b.bottom && before(a.left, b.left) && before(b.right, a.right)
    && before(a.top, b.top) && before(b.bottom, a.bottom);
}

// ModalHost lays out its content below the status bar. The panel and
// dialog-body frames are local to that content, the inputs are not.
export function androidDialogContainers(app: ResponsiveApp, selector: string, viewport: DetailBounds,
  panel: DetailBounds, body: DetailBounds) {
  const modal = app.layout(selector);
  // The launcher can mark the separate ModalHost window clipped. As with
  // Sidebar, prove visibility in that window and contain every measured box.
  if (!modal || modal.hidden || !app.shows(selector)
    || modal.x !== viewport.x || modal.y !== viewport.y || modal.width !== viewport.width
    || !containsDetailBounds(viewport, modal) || !containsDetailBounds(modal, panel)
    || !containsDetailBounds(panel, body)) throw new Error("Invalid Android Dialog content bounds");
  const top = viewport.height - modal.height;
  return [panel, body].map((box) => ({ ...box, y: Math.fround(box.y + top) }));
}

// The standalone touch menu has one scroll. A clipped Back row needs
// evidence from that scroll, not just the larger outer menu.
export function androidBackAtScrollEdge(tree: LayoutTreeNode[], viewport: DetailBounds,
  menu: DetailBounds, row: DetailBounds) {
  const flatten = (nodes: LayoutTreeNode[]): LayoutTreeNode[] =>
    nodes.flatMap((node) => [node, ...flatten(node.children)]);
  const scrolls = flatten(tree).filter((node) => node.type === "scroll");
  if (scrolls.length !== 1) return false;
  const [scroll] = scrolls;
  const box = { ...scroll.frame, hidden: scroll.hidden, clipped: scroll.clipped };
  const back = flatten(scroll.children).some(({ hidden, frame }) => !hidden && frame.x === row.x
    && frame.y === row.y && frame.width === row.width && frame.height === row.height);
  return back && !scroll.clipped && containsDetailBounds(menu, box)
    && detailRect(row).bottom > detailRect(box).bottom && androidContains(box, row, viewport);
}

export function withinRoundedDetail(bounds: DetailBounds, clip: DetailBounds, radius: number, border = 0) {
  const a = detailRect(clip);
  const b = detailRect(bounds);
  // An inset border reduces the radius without moving the two corner centers.
  return [b.left, b.right].every((x) => [b.top, b.bottom].every((y) =>
    Math.hypot(Math.max(a.left + radius - x, x - (a.right - radius), 0),
      Math.max(a.top + radius - y, y - (a.bottom - radius), 0)) <= radius - border));
}

export function androidDetailIsInsideClips(app: DetailApp, root: string, state: string, target: string,
  viewport: DetailBounds, bounds: DetailBounds) {
  return detailIsInsideClips(app, root, state, target, viewport, bounds, "Android");
}

export function iosDetailHasProvenRoundoff(app: DetailApp, root: string, state: string, target: string,
  viewport: DetailBounds, bounds: DetailBounds) {
  return iosRoundoffTargets[state]?.includes(target) === true && bounds.clipped
    && (hasF32IntersectionRounding(bounds.x, bounds.width) || hasF32IntersectionRounding(bounds.y, bounds.height))
    && detailIsInsideClips(app, root, state, target, viewport, bounds, "iOS");
}

function detailIsInsideClips(app: DetailApp, root: string, state: string, target: string,
  viewport: DetailBounds, bounds: DetailBounds, platform: "Android" | "iOS") {
  const path = detailClipPaths[state];
  if (!path) return false;
  const invoice = state === "data-table-page-two" ? invoiceTable.exec(target) : null;
  if (state === "data-table-page-two" && !invoice) return false;
  // A table's decorative edges can meet the rounded container. Prove its
  // structural table and row rectangles, then check the actual painted leaf.
  const scrollerPrefix = "id:message-scroller-viewport >> ";
  const scrollerRow = platform === "Android" && state === "message-scroller-opening-start" && target.startsWith(scrollerPrefix);
  const iosTableProof = platform === "iOS" && state === "table-footer-initial"
    ? iosTableFooterProofs[target] : undefined;
  const ancestors = invoice ? [...path, "role:table[Invoices]", invoice[1]]
    : iosTableProof?.cell ? [...path, iosTableProof.cell]
    : scrollerRow ? [...path, "id:message-scroller-viewport"] : path;
  let scope = root;
  let container = viewport;
  const clips: Record<string, DetailBounds> = {};
  for (const id of ancestors) {
    scope += ` >> ${id}`;
    const clip = app.layout(scope);
    if (!clip || !(invoice && platform === "Android"
      ? androidContains(container, clip, viewport) : containsDetailBounds(container, clip))
      || (clip.clipped && !hasF32IntersectionRounding(clip.x, clip.width)
        && !hasF32IntersectionRounding(clip.y, clip.height))) return false;
    clips[id] = clip;
    container = clip;
  }
  const leaf = invoice?.[2] ?? iosTableProof?.leaf ?? (scrollerRow ? target.slice(scrollerPrefix.length) : target);
  const scoped = app.layout(`${scope} >> ${leaf}`);
  if (!scoped || scoped.clipped !== bounds.clipped || !containsDetailBounds(container, scoped)
    || scoped.x !== bounds.x || scoped.y !== bounds.y
    || scoped.width !== bounds.width || scoped.height !== bounds.height) return false;

  const direction = clips["id:card-rtl"];
  if (direction && !withinRoundedDetail(scoped, direction, 24)) return false;
  const chart = clips["id:chart-interactive-card"];
  if (chart && !withinRoundedDetail(scoped, chart, 24)) return false;
  const table = clips["id:data-table-clip"];
  if (table && !withinRoundedDetail(scoped, table, 10, 1)) return false;
  const scroller = clips[messageScrollerCard];
  if (scroller && (!withinRoundedDetail(scoped, scroller, 24, 1)
    || (scoped.clipped && !hasF32IntersectionRounding(scoped.x, scoped.width)
      && !hasF32IntersectionRounding(scoped.y, scoped.height)))) return false;
  console.log(`${platform} detail clip proof ${JSON.stringify({ root, target, bounds, clips })}`);
  return true;
}

type ResponsiveApp = Pick<Awaited<ReturnType<typeof open>>, "layout" | "shows">;

export function measureAndroidResizable(app: ResponsiveApp, root: string, viewport: DetailBounds) {
  const inside = (selector: string, container: DetailBounds) => {
    const bounds = app.layout(selector);
    if (!bounds || !androidContains(container, bounds, viewport)
      || (bounds.clipped && !hasF32IntersectionRounding(bounds.x, bounds.width)
        && !hasF32IntersectionRounding(bounds.y, bounds.height))) {
      throw new Error(`Android Resizable bounds outside their measured parent: ${JSON.stringify({ selector, bounds, container })}`);
    }
    return bounds;
  };
  const frameSelector = `${root} >> id:baseline-resizable-frame`;
  const groupSelector = `${frameSelector} >> id:resizable-group`;
  const leftSelector = `${groupSelector} >> id:resizable-panel >> nth=0`;
  const rightSelector = `${groupSelector} >> id:resizable-panel >> nth=1`;
  const dividerSelector = `${groupSelector} >> role:adjustable[Resize sidebar and content]`;
  const frame = inside(frameSelector, viewport);
  const group = inside(groupSelector, frame);
  const left = inside(leftSelector, group);
  const right = inside(rightSelector, group);
  const divider = inside(dividerSelector, group);
  const gripSelector = `${dividerSelector} >> id:resizable-grip`;
  const grip = inside(gripSelector, divider);
  // The structural panels span the inner frame's curved corners. The
  // actual painted content must fit inside the rounded, 1pt-bordered clip.
  const leaves = [
    [gripSelector, grip],
    [`${leftSelector} >> text:Sidebar`, inside(`${leftSelector} >> text:Sidebar`, left)],
    [`${rightSelector} >> text:Content`, inside(`${rightSelector} >> text:Content`, right)],
  ] as const;
  if (leaves.some(([selector, bounds]) => !app.shows(selector) || !withinRoundedDetail(bounds, frame, 8, 1))) {
    throw new Error(`Android Resizable content clipped by the rounded frame: ${JSON.stringify({ frame, leaves })}`);
  }
  return { left, right, grip };
}

export function measureAndroidSidebarSheet(app: ResponsiveApp, dialogSelector: string, viewport: DetailBounds) {
  const insideModal = (selector: string, container: DetailBounds) => {
    const bounds = app.layout(selector);
    // Native Android ModalHost places this subtree in its own dialog window.
    // layout().clipped also intersects the unrelated invoking preview frame.
    // shows() uses the modal boundary, and the nested boxes below prove that
    // the panel and the landmarks fit in their real dialog/scroll viewport.
    if (!bounds || !containsDetailBounds(container, bounds) || !app.shows(selector)) {
      throw new Error(`Android Sidebar content outside its native window: ${JSON.stringify({ selector, bounds, container })}`);
    }
    return bounds;
  };
  const panelSelector = `${dialogSelector} >> id:sheet-panel`;
  const surfaceSelector = `${panelSelector} >> id:sidebar-panel`;
  const scrollSelector = `${surfaceSelector} >> id:sidebar-content`;
  const dialog = insideModal(dialogSelector, viewport);
  const panel = insideModal(panelSelector, dialog);
  const surface = insideModal(surfaceSelector, panel);
  const scroll = insideModal(scrollSelector, surface);
  const history = insideModal(`${scrollSelector} >> role:button[History]`, scroll);
  const header = insideModal(`${surfaceSelector} >> id:sidebar-team-switcher`, surface);
  const footer = insideModal(`${surfaceSelector} >> role:button[shadcn]`, surface);
  if (dialog.x !== viewport.x || dialog.y !== viewport.y || dialog.width !== viewport.width
    || dialog.height >= viewport.height || panel.x !== dialog.x || panel.y !== dialog.y
    || panel.height !== dialog.height || panel.width !== Math.min(288, dialog.width)
    || surface.x !== panel.x || surface.y !== panel.y
    || surface.width !== panel.width || surface.height !== panel.height
    || detailRect(header).bottom > scroll.y || detailRect(scroll).bottom > footer.y) {
    throw new Error(`Android Sidebar panel does not fill its measured dialog and show both landmarks: ${JSON.stringify({
      viewport, dialog, panel, surface, header, scroll, history, footer,
    })}`);
  }
  return { dialog, panel, surface, scroll, history, header, footer };
}
