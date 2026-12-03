import type { open } from "nsh/test";

export const intersectionEpsilon = 0.001;

export function hasF32IntersectionRounding(origin: number, size: number) {
  const reconstructed = Math.fround(Math.fround(origin + size) - origin);
  return reconstructed !== size && Math.abs(reconstructed - size) <= intersectionEpsilon;
}

const androidDetailClipPaths: Readonly<Record<string, readonly string[]>> = {
  "table-footer-initial": ["id:table-viewport"],
  "chart-mobile-series": ["id:chart-interactive-card"],
  "direction-arabic-rtl": ["id:card-rtl"],
  "code-block-line-numbers": ["id:code-block-horizontal-viewport"],
  "data-table-page-two": ["id:data-table-clip", "id:data-table-viewport"],
  "message-scroller-opening-start": ["id:message-scroller-opening-card"],
};

const invoiceTable = /^role:table\[Invoices\] >> (role:row >> nth=[01]) >> (text:.+)$/;

export function requiresAndroidDetailClipProof(state: string, target: string, rounded: boolean) {
  if (state === "data-table-page-two") return invoiceTable.test(target);
  return Object.hasOwn(androidDetailClipPaths, state)
    && (rounded || (state === "chart-mobile-series" && target === "label:Daily page views"));
}

type DetailApp = Pick<Awaited<ReturnType<typeof open>>, "layout">;
type DetailBounds = NonNullable<ReturnType<DetailApp["layout"]>>;

function detailRect({ x, y, width, height }: DetailBounds) {
  return { left: x, top: y, right: Math.fround(x + width), bottom: Math.fround(y + height) };
}

function containsDetailBounds(outer: DetailBounds, inner: DetailBounds) {
  const a = detailRect(outer);
  const b = detailRect(inner);
  return !inner.hidden && a.left <= b.left && b.left < b.right && b.right <= a.right
    && a.top <= b.top && b.top < b.bottom && b.bottom <= a.bottom;
}

function withinRoundedDetail(bounds: DetailBounds, clip: DetailBounds, radius: number, border = 0) {
  const a = detailRect(clip);
  const b = detailRect(bounds);
  // An inset border reduces the radius without moving the two corner centers.
  return [b.left, b.right].every((x) => [b.top, b.bottom].every((y) =>
    Math.hypot(Math.max(a.left + radius - x, x - (a.right - radius), 0),
      Math.max(a.top + radius - y, y - (a.bottom - radius), 0)) <= radius - border));
}

export function androidDetailIsInsideClips(app: DetailApp, root: string, state: string, target: string,
  viewport: DetailBounds, bounds: DetailBounds) {
  const path = androidDetailClipPaths[state];
  if (!path) return false;
  const invoice = state === "data-table-page-two" ? invoiceTable.exec(target) : null;
  if (state === "data-table-page-two" && !invoice) return false;
  // A table's decorative edges can meet the rounded container. Prove its
  // structural table and row rectangles, then check the actual painted leaf.
  const scrollerPrefix = "id:message-scroller-viewport >> ";
  const scrollerRow = state === "message-scroller-opening-start" && target.startsWith(scrollerPrefix);
  const ancestors = invoice ? [...path, "role:table[Invoices]", invoice[1]]
    : scrollerRow ? [...path, "id:message-scroller-viewport"] : path;
  const leaf = invoice ? invoice[2] : scrollerRow ? target.slice(scrollerPrefix.length) : target;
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
  const scroller = clips["id:message-scroller-opening-card"];
  if (scroller && (!withinRoundedDetail(scoped, scroller, 24, 1)
    || (scoped.clipped && !hasF32IntersectionRounding(scoped.x, scoped.width)
      && !hasF32IntersectionRounding(scoped.y, scoped.height)))) return false;
  console.log(`Android detail clip proof ${JSON.stringify({ root, target, bounds, clips })}`);
  return true;
}
