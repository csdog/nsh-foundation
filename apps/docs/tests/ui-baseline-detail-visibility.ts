import type { open } from "nsh/test";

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
};

const iosRoundoffTargets: Readonly<Record<string, readonly string[]>> = {
  "table-footer-initial": ["text:Method", "text:INV001", "text:INV002"],
  "chart-mobile-series": ["label:Daily page views"],
  "direction-arabic-rtl": ["text:تسجيل الدخول إلى حسابك", "id:card-rtl-sign-up"],
  "message-scroller-opening-start": ["role:button[start]", "role:button[end]"],
};

const messageScrollerCard = "id:message-scroller-opening-card";
const iosInvoiceRows: Readonly<Record<string, number>> = {
  "text:INV001": 0,
  "text:INV002": 1,
};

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
  const path = platform === "iOS" && state === "message-scroller-opening-start"
    ? [messageScrollerCard] : detailClipPaths[state];
  if (!path) return false;
  const invoice = state === "data-table-page-two" ? invoiceTable.exec(target) : null;
  if (state === "data-table-page-two" && !invoice) return false;
  // A table's decorative edges can meet the rounded container. Prove its
  // structural table and row rectangles, then check the actual painted leaf.
  const iosInvoiceRow = platform === "iOS" && state === "table-footer-initial" ? iosInvoiceRows[target] : undefined;
  // This table is wider than its viewport. Check each visible invoice in its own cell.
  const ancestors = invoice ? [...path, "role:table[Invoices]", invoice[1]]
    : iosInvoiceRow === undefined ? path
    : [...path, `id:table >> id:table-body >> role:row >> nth=${iosInvoiceRow} >> role:cell >> nth=0`];
  let scope = root;
  let container = viewport;
  const clips: Record<string, DetailBounds> = {};
  for (const id of ancestors) {
    scope += ` >> ${id}`;
    const clip = app.layout(scope);
    if (!clip || !containsDetailBounds(container, clip)
      || (clip.clipped && !hasF32IntersectionRounding(clip.x, clip.width)
        && !hasF32IntersectionRounding(clip.y, clip.height))) return false;
    clips[id] = clip;
    container = clip;
  }
  const scoped = app.layout(`${scope} >> ${invoice ? invoice[2] : target}`);
  if (!scoped || scoped.clipped !== bounds.clipped || !containsDetailBounds(container, scoped)
    || scoped.x !== bounds.x || scoped.y !== bounds.y
    || scoped.width !== bounds.width || scoped.height !== bounds.height) return false;

  const direction = clips["id:card-rtl"];
  if (direction && !withinRoundedDetail(scoped, direction, 24)) return false;
  const chart = clips["id:chart-interactive-card"];
  if (chart && !withinRoundedDetail(scoped, chart, 24)) return false;
  const table = clips["id:data-table-clip"];
  if (table && !withinRoundedDetail(scoped, table, 10, 1)) return false;
  const messageScroller = clips[messageScrollerCard];
  if (messageScroller && !withinRoundedDetail(scoped, messageScroller, 24, 1)) return false;
  console.log(`${platform} detail clip proof ${JSON.stringify({ root, target, bounds, clips })}`);
  return true;
}
