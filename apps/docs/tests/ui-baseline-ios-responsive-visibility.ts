import type { open } from "nsh/test";
import {
  containsDetailBounds, hasF32IntersectionRounding, withinRoundedDetail, type DetailBounds,
} from "./ui-baseline-detail-visibility.ts";

type ResponsiveApp = Pick<Awaited<ReturnType<typeof open>>, "layout" | "shows">;

export function measureIosResizableLabels(app: ResponsiveApp, root: string, viewport: DetailBounds) {
  const within = (selector: string, container: DetailBounds, allowLabelRoundoff = false) => {
    const bounds = app.layout(selector);
    if (!bounds || !containsDetailBounds(container, bounds)
      || (bounds.clipped && !(allowLabelRoundoff && (hasF32IntersectionRounding(bounds.x, bounds.width)
        || hasF32IntersectionRounding(bounds.y, bounds.height))))) {
      throw new Error(`iOS Resizable bounds outside their measured parent: ${JSON.stringify({ selector, bounds, container })}`);
    }
    return bounds;
  };
  const frameSelector = `${root} >> id:baseline-resizable-frame`;
  const groupSelector = `${frameSelector} >> id:resizable-group`;
  const frame = within(frameSelector, viewport);
  const group = within(groupSelector, frame);
  const labels = ["Sidebar", "Content"].map((name, index) => {
    const panelSelector = `${groupSelector} >> id:resizable-panel >> nth=${index}`;
    const panel = within(panelSelector, group);
    const selector = `${panelSelector} >> text:${name}`;
    const label = within(selector, panel, true);
    if (!app.shows(selector) || !withinRoundedDetail(label, frame, 8, 1)) {
      throw new Error(`iOS Resizable label outside the painted frame: ${JSON.stringify({ selector, label, panel, frame })}`);
    }
    return { panel, label };
  });
  return { frame, group, labels };
}

export function measureIosSidebarSheet(app: ResponsiveApp, dialogSelector: string, viewport: DetailBounds) {
  const withinPresentation = (selector: string, container: DetailBounds) => {
    const bounds = app.layout(selector);
    // UIKit presents Sheet's fullscreen controller outside the invoking
    // preview. Screen::shown resets the clip at the modal boundary.
    if (!bounds || !containsDetailBounds(container, bounds) || !app.shows(selector)) {
      throw new Error(`iOS Sidebar content outside its UIKit presentation: ${JSON.stringify({ selector, bounds, container })}`);
    }
    return bounds;
  };
  const sameFrame = (outer: DetailBounds, inner: DetailBounds) => outer.x === inner.x && outer.y === inner.y
    && outer.width === inner.width && outer.height === inner.height;
  const panelSelector = `${dialogSelector} >> id:sheet-panel`;
  const surfaceSelector = `${panelSelector} >> id:sidebar-panel`;
  const scrollSelector = `${surfaceSelector} >> id:sidebar-content`;
  const dialog = withinPresentation(dialogSelector, viewport);
  const panel = withinPresentation(panelSelector, dialog);
  const surface = withinPresentation(surfaceSelector, panel);
  const scroll = withinPresentation(scrollSelector, surface);
  const history = withinPresentation(`${scrollSelector} >> role:button[History]`, scroll);
  const header = withinPresentation(`${surfaceSelector} >> id:sidebar-team-switcher`, surface);
  const footer = withinPresentation(`${surfaceSelector} >> role:button[shadcn]`, surface);
  if (!sameFrame(viewport, dialog) || !sameFrame(panel, surface)
    || panel.x !== dialog.x || panel.y !== dialog.y || panel.height !== dialog.height
    || panel.width !== Math.min(288, dialog.width)
    || Math.fround(header.y + header.height) > scroll.y || Math.fround(scroll.y + scroll.height) > footer.y) {
    throw new Error(`iOS Sidebar did not fill its fullscreen presentation: ${JSON.stringify({
      viewport, dialog, panel, surface, header, scroll, history, footer,
    })}`);
  }
  return { dialog, panel, surface, scroll, history, header, footer };
}
