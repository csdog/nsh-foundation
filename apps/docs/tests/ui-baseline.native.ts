import { expect, open, test } from "nsh/test";
import { androidTraceMode, cases, clockTime, iosComboboxCaretDelays, resizableProbe, settleMs, traceAndroidMountStates, windowSize, windowsInputCaretDelays } from "./ui-baseline-cases";
import { androidBackAtScrollEdge, androidDialogContainers, androidDetailIsInsideClips, hasF32IntersectionRounding, intersectionEpsilon, iosDetailHasProvenRoundoff, measureAndroidResizable, measureAndroidSidebarSheet, requiresAndroidDetailClipProof } from "./ui-baseline-detail-visibility";
import { measureIosResizableLabels, measureIosSidebarSheet } from "./ui-baseline-ios-responsive-visibility";

const formCanvas = { width: 384, height: 480 };
// The actual Sidebar demo needs width >= 768 for its desktop rail and a 500-point frame.
const sidebarRailCanvas = { width: 800, height: 560 };
const questionnaireChoices = ["Relevant source files", "Existing tests", "Architecture documentation", "Recent commit history"]
  .map((label) => `role:checkbox[${label}]`);

const interactiveComponentDetails: Readonly<Record<string, readonly string[]>> = {
  "chart-mobile-series": ["text:Bar Chart - Interactive", "role:button[Desktop]", "role:button[Mobile]",
    "label:Daily page views"],
  "direction-arabic-rtl": ["role:button[English]", "role:button[العربية]", "text:Current direction: rtl",
    "text:تسجيل الدخول إلى حسابك", "id:card-rtl-sign-up"],
  "message-scroller-opening-start": ["text:Opening Position", "id:message-scroller-viewport",
    "role:button[start]", "role:button[end]", "role:button[last-anchor]"],
  "questionnaire-multiple-selected": ["role:progressbar[Questionnaire progress]", "id:questionnaire-item",
    ...questionnaireChoices, "role:button[Share context]"],
};

const componentDetails: Readonly<Record<string, readonly string[]>> = {
  "field-input-initial": ["text:Username", "label:Username",
    "text:Choose a unique username for your account.", "text:Password", "label:Password",
    "text:Use at least 8 characters."],
  "code-block-line-numbers": ["text:1", 'text:"name": "chat",', 'text:"build": "next build"', "text:8"],
  "data-table-page-two": ["role:button[Previous]", "role:button[Next]",
    "role:table[Invoices] >> role:row >> nth=1 >> text:INV-003",
    "role:table[Invoices] >> role:row >> nth=0 >> text:Invoice",
    "role:table[Invoices] >> role:row >> nth=0 >> text:Status",
    "role:table[Invoices] >> role:row >> nth=1 >> text:Overdue", "text:0 of 3 row(s) selected."],
  "calendar-booked-date": ["role:button[2025-03-14]", "role:button[2025-03-15]", "text:March", "text:2025",
    "role:button[Previous month]", "role:button[Next month]"],
  "date-picker-input-selected": ["text:Subscription Date", "label:Subscription Date",
    "id:date-picker-input"],
  "alert-destructive": ["text:Payment failed",
    "text:Your payment could not be processed. Please check your payment method and try again."],
  "badge-variants": ["text:Default", "text:Secondary", "text:Destructive", "text:Outline", "text:Ghost"],
  "breadcrumb-basic": ["text:Home", "text:Components", "text:Breadcrumb"],
  "card-small": ["id:card-small", "text:Scheduled reports", "text:Weekly snapshots. No more manual exports.",
    "text:Choose a schedule (daily, or weekly).", "text:Send to channels or specific teammates.",
    "text:Include charts, tables, and key metrics.", "role:button[Set up scheduled reports]",
    "role:button[See what's new]"],
  "kbd-demo": ["text:⌘", "text:⇧", "text:⌥", "text:⌃", "text:Ctrl", "text:+", "text:B"],
  "separator-demo": ["text:shadcn/ui", "text:The Foundation for your Design System", "id:separator-horizontal",
    "text:A set of beautifully designed components that you can customize, extend, and build on."],
  "button-group-compact": ["role:button[Archive]", "role:button[Report]", "role:button[Snooze]",
    "role:button[More Options]"],
  "item-outline-initial": ["text:Basic Item", "text:A simple item with title and description.",
    "role:button[Action]", "role:link[Your profile has been verified.]"],
  "label-terms-unchecked": ["role:checkbox[Accept terms and conditions]", "text:Accept terms and conditions"],
  "native-select-status-placeholder": ["id:native-select-trigger", "id:native-select-value", "id:native-select-chevron"],
  "pagination-page-two": ["role:button[Go to previous page]", "role:button[Page 1]", "role:button[Page 2]",
    "role:button[Page 3]", "role:button[Go to next page]"],
  "skeleton-person-static": [0, 1, 2].map((index) => `id:skeleton-placeholder >> nth=${index}`),
  ...interactiveComponentDetails,
  "attachment-upload-cancelled": ["text:selected-file.pdf", "text:Ready to upload", "text:market-research.pdf",
    "text:Processing document", "text:financial-model.xlsx", "text:Upload failed. Try again.",
    "role:button[Retry upload]", "text:uploaded-report.pdf", "text:Uploaded · 1.8 MB"],
  "bubble-opposite-alignment": [
    "text:This bubble is aligned to the start. This is the default alignment.",
    "text:This bubble is aligned to the end. Use this for user messages.",
  ],
  "marker-variants": ["text:A default marker for inline notes.", "text:A separator marker",
    "text:A border marker for row boundaries."],
  "message-header-footer": ["id:message-header >> text:Olivia", "text:I already checked the logs.",
    "text:Send the report to the team. Ping @shadcn if you need help.",
    "id:message-footer >> text:Read", "id:message-footer >> text:Yesterday"],
  "trace-disclosure-open": ["id:trace-trigger", "id:trace-disclosure >> text:$ node --version",
    "id:trace-disclosure >> text:v24.18.0"],
  "aspect-ratio-landscape": ["id:aspect-demo"],
  "avatar-initials": ["role:image[Ada Lovelace]", "text:AL"],
  "empty-projects": ["text:No Projects Yet",
    "text:You haven't created any projects yet. Get started by creating your first project.",
    "role:button[Create Project]", "role:button[Import Project]", "text:Learn More"],
  "spinner-payment-reduced": ["role:progressbar[Loading]", "text:Processing payment...", "text:$100.00"],
  "table-footer-initial": ["id:table-viewport", "text:Invoice", "text:Status", "text:Method",
    "text:INV001", "text:INV002", "text:INV003", "id:table-footer >> text:Total",
    "text:A list of your recent invoices."],
  "typography-heading-two": ["id:typography-heading", "text:The People of the Kingdom"],
};

async function interactWithComponentDetails(
  app: Awaited<ReturnType<typeof open>>, state: string, root: string, androidMessageScroller: boolean,
) {
  switch (state) {
    case "chart-mobile-series": {
      const desktop = `${root} >> role:button[Desktop]`;
      const mobile = `${root} >> role:button[Mobile]`;
      await app.waitFor(desktop);
      await app.waitFor(mobile);
      await app.waitUntil(() => app.accessibility(desktop)?.selected === true);
      expect(app.accessibility(mobile)?.selected).toBe(false);
      await app.press(mobile);
      await app.waitUntil(() => app.accessibility(desktop)?.selected === false
        && app.accessibility(mobile)?.selected === true);
      return;
    }
    case "direction-arabic-rtl": {
      const english = `${root} >> role:button[English]`;
      const arabic = `${root} >> role:button[العربية]`;
      const card = `${root} >> id:card-rtl`;
      const action = `${card} >> id:card-rtl-sign-up`;
      const actionOn = (side: "left" | "right") => {
        const surface = app.layout(card);
        const button = app.layout(action);
        if (!surface || !button || surface.width <= 0 || button.width <= 0) {
          return false;
        }
        const midpoint = surface.x + surface.width / 2;
        const center = button.x + button.width / 2;
        return side === "left" ? center < midpoint : center > midpoint;
      };
      await app.waitUntil(() => app.accessibility(arabic)?.selected === true);
      await app.press(english);
      await app.waitFor(`${root} >> text:Current direction: ltr`);
      await app.waitFor(`${card} >> text:Login to your account`);
      expect(app.accessibility(english)?.selected).toBe(true);
      await app.waitUntil(() => actionOn("right"));
      await app.press(arabic);
      await app.waitFor(`${root} >> text:Current direction: rtl`);
      await app.waitFor(`${card} >> text:تسجيل الدخول إلى حسابك`);
      expect(app.accessibility(arabic)?.selected).toBe(true);
      await app.waitUntil(() => actionOn("left"));
      return;
    }
    case "message-scroller-opening-start": {
      const viewportId = "id:message-scroller-viewport";
      const viewport = `${root} >> ${viewportId}`;
      const first = "text:We're seeing activation dip after workspace creation. Can you help me find the likely step?";
      const last = "text:What's the risk if we delay the invite prompt?";
      const start = `${root} >> role:button[start]`;
      const lastAnchor = `${root} >> role:button[last-anchor]`;
      const rowLayout = (name: string) => app.layout(`${viewport} >> ${name}`);
      const fullyVisible = (name: string) => {
        const row = rowLayout(name);
        const port = app.layout(viewport);
        if (!row || !port || row.hidden || row.width <= 0 || row.height <= 0
          || row.y < port.y - 0.5 || row.y + row.height > port.y + port.height + 0.5) return false;
        if (!androidMessageScroller) return !row.clipped;
        const scene = app.layout(root);
        return Boolean(scene && !scene.hidden && !scene.clipped
          && androidDetailIsInsideClips(app, root, state, `${viewportId} >> ${name}`, scene, row));
      };
      const outsideViewport = (name: string) => {
        const row = rowLayout(name);
        const port = app.layout(viewport);
        return Boolean(row && port && row.height > 0
          && (row.y + row.height <= port.y + 0.5 || row.y >= port.y + port.height - 0.5));
      };
      const waitForPosition = async (phase: string, predicate: () => boolean) => {
        if (!androidMessageScroller) {
          await app.waitUntil(predicate);
          return;
        }
        try {
          await app.waitUntil(predicate, { timeout: 3000 });
        } catch (error) {
          throw new Error(`Android Message Scroller ${phase}: ${error}. ${JSON.stringify({
            viewport: app.layout(viewport), first: rowLayout(first), last: rowLayout(last),
            startPressed: app.accessibility(start)?.pressed, lastAnchorPressed: app.accessibility(lastAnchor)?.pressed,
          })}`);
        }
      };
      const goToStart = async (phase: string) => {
        if (androidMessageScroller) console.log(`Android Message Scroller press: ${phase}`);
        await app.press(start);
        await waitForPosition(phase, () => app.accessibility(start)?.pressed === "true"
          && app.accessibility(lastAnchor)?.pressed === "false"
          && fullyVisible(first) && outsideViewport(last));
      };
      await app.waitFor(viewport);
      await waitForPosition("initial last-anchor control", () => app.accessibility(lastAnchor)?.pressed === "true");

      // Select a different mode first so last-anchor is a real state change.
      await goToStart("first Start selection");
      if (androidMessageScroller) console.log("Android Message Scroller press: last-anchor selection");
      await app.press(lastAnchor);
      await waitForPosition("last-anchor selection", () => app.accessibility(lastAnchor)?.pressed === "true"
        && app.accessibility(start)?.pressed === "false"
        && fullyVisible(last) && outsideViewport(first));
      await goToStart("final Start selection");
      return;
    }
    case "questionnaire-multiple-selected": {
      const choices = questionnaireChoices.map((choice) => `${root} >> ${choice}`);
      for (const choice of choices) {
        await app.waitFor(choice);
        expect(app.accessibility(choice)?.checked).toBe("false");
      }
      for (const choice of choices.slice(1, 3)) {
        await app.press(choice);
        await app.waitUntil(() => app.accessibility(choice)?.checked === "true");
      }
      expect(choices.map((choice) => app.accessibility(choice)?.checked)).toEqual(["false", "true", "true", "false"]);
      expect(app.enabled(`${root} >> role:button[Share context]`)).toBe(true);
      expect(app.shows(`${root} >> id:questionnaire-response`)).toBe(false);
    }
  }
}

const drawerArchiveStatus = (name: string) => fetch(`asset:/.nsh/ui-motion-archive-${name}.txt`,
  { cache: "no-store" }).then((response) => response.text()).catch(() => "");

for (const [index, fixture] of cases.entries()) {
  test(fixture.name, async () => {
    const mobileSwitchMotion = fixture.state === "switch-mobile-motion"
      || fixture.state === "switch-mobile-reduced-motion";
    const isolatedSheetMotion = fixture.state.startsWith("sheet-standalone-");
    const motionState = isolatedSheetMotion ? fixture.state.replace("sheet-standalone-", "sheet-") : fixture.state;
    const mobileSheetClose = motionState === "sheet-close-mobile-motion";
    const mobileSheetMotion = motionState === "sheet-mobile-motion" || mobileSheetClose;
    const wgcTrial = /^sheet-desktop-wgc-probe-(800(?:-repeat)?)$/.exec(motionState)?.[1];
    if (isolatedSheetMotion && (!fixture.motion || fixture.mobile || fixture.platform !== "windows" || !wgcTrial)) {
      throw new Error("Standalone Sheet close requires the owned Windows motion fixture");
    }
    const carouselLastEdge = fixture.state === "carousel-last-edge";
    const standaloneDrawer = fixture.state === "drawer-cancel-standalone";
    const drawerCancel = standaloneDrawer || fixture.state === "drawer-cancel";
    const preceding = cases[index - 1];
    if (drawerCancel && preceding?.state === fixture.state
        && await drawerArchiveStatus(preceding.name) !== "archived") {
      throw new Error("Previous Android Drawer evidence was not archived");
    }
    const nestedCarouselMotion = fixture.state === "carousel-nested";
    // Windows positions its separate popup against the display work area. Keep the
    // desktop window height so the bottom anchor actually exercises the flip.
    const popoverEdge = fixture.state === "popover-edge";
    const buttonDisabled = fixture.state === "button-disabled";
    const dropdownMenuEdge = fixture.state === "dropdown-menu-edge";
    const selectAligned = fixture.state === "select-aligned";
    const dialogFocusRestored = fixture.state === "dialog-standalone-focus-restored";
    const standaloneDialog = fixture.state === "dialog-standalone-open" || dialogFocusRestored;
    const standaloneSubmenu = fixture.state === "dropdown-menu-standalone-submenu";
    const keyboardTooltip = fixture.state === "tooltip-standalone-keyboard-open";
    const standaloneTooltip = keyboardTooltip || fixture.state === "tooltip-standalone-hover-open";
    const standaloneAlertDialog = fixture.state === "alert-dialog-standalone-open";
    const standaloneContextMenu = fixture.state === "context-menu-standalone-open";
    const touchContextMenu = fixture.state === "context-menu-touch-open";
    const touchHoverCard = fixture.state === "hover-card-touch-open";
    const standaloneHoverCard = fixture.state === "hover-card-standalone-open" || touchHoverCard;
    const standaloneSheet = fixture.state === "sheet-no-close-button-open";
    const standaloneScroll = fixture.state === "scroll-area-keyboard-scrolled";
    const touchScroll = fixture.state === "scroll-area-touch-scrolled";
    const iosMessageScroller = fixture.platform === "ios" && fixture.state === "message-scroller-opening-start";
    const androidMessageScroller = fixture.platform === "android" && fixture.state === "message-scroller-opening-start";
    const touchMenubar = fixture.state === "menubar-touch-open";
    const standaloneMenubar = fixture.state === "menubar-keyboard-open" || touchMenubar;
    const standaloneToast = fixture.state === "toast-visible";
    const newOverlay = standaloneSheet ? "sheet-no-close-button" : standaloneScroll ? "scroll-area"
      : touchScroll ? "scroll-area-touch" : standaloneMenubar ? "menubar" : standaloneToast ? "toast" : undefined;
    const overlayScenario = isolatedSheetMotion ? "sheet-motion"
      : standaloneDialog ? "dialog" : standaloneSubmenu ? "dropdown-submenu"
      : standaloneTooltip ? "tooltip" : standaloneAlertDialog ? "alert-dialog"
      : standaloneContextMenu ? "context-menu" : touchContextMenu ? "context-menu-touch"
      : standaloneHoverCard ? "hover-card" : newOverlay;
    const detailTargets = componentDetails[fixture.state];
    const navigationMenu = fixture.state === "navigation-menu-getting-started-open";
    const resizable = fixture.state === "resizable-handle-dragged";
    const sidebarRail = fixture.state === "sidebar-icon-rail-collapsed";
    const sidebarSheet = fixture.state === "sidebar-mobile-sheet-open";
    const responsiveDetails = navigationMenu || resizable || sidebarRail || sidebarSheet;
    const androidResizable = fixture.platform === "android" && resizable;
    const iosResizable = fixture.platform === "ios" && resizable;
    const desktopCanvas = sidebarRail ? sidebarRailCanvas : formCanvas;
    const accordionFixture = fixture.state === "accordion-standalone-expanded"
      || fixture.state === "accordion-standalone-collapsed" || fixture.state === "accordion-standalone-disabled";
    const inputValidation = fixture.state === "input-value" || fixture.state === "input-error";
    const linuxInput = fixture.platform === "linux" && inputValidation;
    const iosInput = fixture.platform === "ios" && inputValidation;
    const iosDropdown = fixture.platform === "ios" && fixture.state === "dropdown-menu-open";
    // The Windows native popup can extend beyond the docs client's top edge.
    // Use the default demo's existing top-left anchored fixture for a complete capture.
    const windowsDropdown = fixture.platform === "windows" && fixture.state === "dropdown-menu-open";
    const centeredInput = linuxInput || iosInput;
    const showInputFocus = fixture.state === "input-focused";
    const basicInput = fixture.state === "input-empty" || showInputFocus;
    const linuxBasicInput = fixture.platform === "linux" && basicInput;
    const mobileInputFocusRing = fixture.state === "input-keyboard-focus-ring";
    const invalidTextarea = fixture.state === "textarea-invalid";
    const linuxTextarea = fixture.platform === "linux" && invalidTextarea;
    const radioGroup = fixture.state === "radio-group-compact" || fixture.state === "radio-group-disabled";
    const sliderState = ["slider-keyboard-value-changed", "slider-touch-dragged", "slider-disabled"].includes(fixture.state);
    const touchCommand = fixture.state === "command-touch-filtered";
    const searchInputState = touchCommand || ["input-group-search-submitted", "input-otp-controlled-edited",
      "combobox-filtered", "command-filtered"].includes(fixture.state);
    const iosSearch = fixture.platform === "ios" && fixture.state === "input-group-search-submitted";
    const iosCombobox = fixture.platform === "ios" && fixture.state === "combobox-filtered";
    const formState = searchInputState || basicInput || mobileInputFocusRing || radioGroup || sliderState || ["checkbox-focused", "checkbox-unchecked", "checkbox-disabled", "input-disabled",
      "select-focused", "select-touch-open", "select-placeholder", "select-disabled", "select-invalid",
      "switch-focus", "switch-on", "switch-disabled", "textarea-disabled", "textarea-invalid", "toggle-pressed",
      "collapsible-open", "toggle-group-bold", "progress-label"].includes(fixture.state);
    const staticFixture = popoverEdge || buttonDisabled || dropdownMenuEdge || windowsDropdown || selectAligned || centeredInput || formState
      || accordionFixture || detailTargets !== undefined || responsiveDetails
      || overlayScenario !== undefined;
    const entry = mobileSwitchMotion
      ? "../apps/docs/tests/ui-baseline-switch-motion.tsx"
      : windowsDropdown ? "../apps/docs/tests/ui-visual-dropdown-menu.tsx"
      : centeredInput ? "../apps/docs/tests/ui-baseline-input-field-group.tsx"
      : accordionFixture ? "../apps/docs/tests/ui-visual-accordion.tsx"
      : detailTargets || responsiveDetails ? "../apps/docs/tests/ui-visual-component-details.tsx"
      : formState ? "../apps/docs/tests/ui-baseline-form-states.tsx"
      : overlayScenario ? "../apps/docs/tests/ui-visual-overlays.tsx"
      : staticFixture || carouselLastEdge || nestedCarouselMotion || standaloneDrawer
        ? `../apps/docs/tests/ui-baseline-${fixture.state}.tsx` : "../App.tsx";
    const androidCollapsibleClipProof = traceAndroidMountStates.includes(fixture.state)
      && fixture.platform === "android" && fixture.state === "collapsible-open";
    if (androidCollapsibleClipProof) {
      console.log(`Android component trace start ${JSON.stringify({ case: fixture.name, output: fixture.output })}`);
    }
    const androidComboboxClipProof = traceAndroidMountStates.includes(fixture.state)
      && fixture.platform === "android" && fixture.state === "combobox-filtered";
    if (androidComboboxClipProof) {
      console.log(`Android Combobox trace start ${JSON.stringify({ case: fixture.name, output: fixture.output })}`);
    }
    const traceAndroidCard = traceAndroidMountStates.includes(fixture.state)
      && fixture.platform === "android" && fixture.state === "card-small";
    const cardFrame = traceAndroidCard ? {
      case: fixture.name, output: fixture.output, theme: fixture.theme, phase: fixture.output.split("/").at(-2),
    } : undefined;
    if (cardFrame) console.log(`Android Card trace start ${JSON.stringify(cardFrame)}`);
    const traceFrame = fixture.platform === "android" && fixture.state === "trace-disclosure-open"
      && traceAndroidMountStates.includes(fixture.state) ? {
        case: fixture.name, output: fixture.output, theme: fixture.theme, phase: fixture.output.split("/").at(-2),
      } : undefined;
    if (traceFrame) console.log(`Android Trace ${androidTraceMode} start ${JSON.stringify(traceFrame)}`);
    const app = await open(entry, {
      ...((formState || (popoverEdge && fixture.platform !== "windows") || overlayScenario || accordionFixture || detailTargets || responsiveDetails || windowsDropdown)
        && !fixture.mobile && !isolatedSheetMotion ? desktopCanvas : windowSize),
      reducedMotion: !fixture.motion || fixture.state === "switch-mobile-reduced-motion",
      locale: "en-US",
      // UIKit presents the software keyboard on its own clock. Let this
      // fixture observe the real transition before measuring the list.
      ...(iosCombobox || touchScroll || androidMessageScroller || (fixture.motion && (!fixture.mobile || mobileSwitchMotion
        || mobileSheetMotion || carouselLastEdge || nestedCarouselMotion || drawerCancel))
        ? {} : { clock: { time: clockTime } }),
      ...(staticFixture ? {
        host: { params: { theme: fixture.theme, ...(formState || detailTargets || responsiveDetails ? { state: fixture.state } : {}),
          ...(linuxBasicInput || linuxTextarea ? { linuxInput: "true" } : {}),
          ...(iosSearch ? { iosSearch: "true" } : {}),
          ...(androidMessageScroller ? { androidMessageScroller: "true" } : {}),
          ...(iosMessageScroller ? { iosMessageScroller: "true" } : {}),
          ...(androidResizable ? { androidResizable: "true" } : {}),
          ...(iosCombobox ? { iosCombobox: "true" } : {}),
          ...(iosResizable ? { iosResizable: "true" } : {}),
          ...(overlayScenario ? { scenario: overlayScenario } : {}),
          ...(standaloneSubmenu && !fixture.mobile ? { nativeSubmenuDesktop: "true" } : {}) } },
      } : {}),
    });
    if (responsiveDetails) {
      const root = `id:visual-details-${fixture.state}-${fixture.theme}`;
      const pointerCorner = `${root} >> id:visual-details-pointer-corner`;
      await app.waitFor(root);
      if (!fixture.mobile) await app.hover(pointerCorner);
      const viewport = app.layout(root);
      if (!viewport || viewport.hidden || viewport.clipped || viewport.width <= 0 || viewport.height <= 0
        || ![viewport.x, viewport.y, viewport.width, viewport.height].every(Number.isFinite)
        || (!fixture.mobile && (Math.abs(viewport.width - desktopCanvas.width) > 0.5
          || Math.abs(viewport.height - desktopCanvas.height) > 0.5))) {
        throw new Error(`Invalid responsive component fixture viewport: ${JSON.stringify(viewport)}`);
      }
      const inside = (selector: string, container = viewport) => {
        const bounds = app.layout(selector);
        if (!bounds || bounds.hidden || bounds.clipped || bounds.width <= 0 || bounds.height <= 0
          || ![bounds.x, bounds.y, bounds.width, bounds.height].every(Number.isFinite)
          || bounds.x < container.x - 0.5 || bounds.y < container.y - 0.5
          || bounds.x + bounds.width > container.x + container.width + 0.5
          || bounds.y + bounds.height > container.y + container.height + 0.5) {
          throw new Error(`Expected ${selector} inside its responsive fixture: ${JSON.stringify({ bounds, container })}`);
        }
        return bounds;
      };
      const sidebar = "role:dialog[Workspace sidebar]";
      const history = `${sidebar} >> role:button[History]`;
      if (navigationMenu) {
        const rail = `${root} >> id:navigation-menu-list`;
        const trigger = `${rail} >> role:button[Getting started]`;
        const popup = "id:navigation-menu-viewport";
        await app.waitFor(trigger);
        expect(app.accessibility(trigger)?.expanded).toBe(false);
        expect(app.shows(popup)).toBe(false);
        if (fixture.mobile) {
          await app.press(trigger);
        } else {
          expect(app.shows(`${rail} >> role:button[Components]`)).toBe(false);
          await app.keyboard.press("tab");
          // Activate the trigger without focusing a link and showing its destination hint.
          await app.keyboard.press("enter");
        }
        await app.waitUntil(() => app.accessibility(trigger)?.expanded === true);
        const links = ["Introduction", "Installation", "Typography"].map((name) => `${popup} >> role:link[${name}]`);
        for (const link of links) await app.waitFor(link);
        await app.wait(settleMs);
        const anchor = inside(rail);
        const panel = inside(popup);
        expect(app.accessibility(popup)?.name).toBe("Getting started");
        expect(app.shows("text:https://ui.shadcn.com")).toBe(false);
        expect(panel.y >= anchor.y + anchor.height - 0.5).toBe(true);
        expect(app.count(`${popup} >> role:link`)).toBe(3);
        for (const link of links) inside(link, panel);
      } else if (resizable) {
        const group = `${root} >> id:resizable-group`;
        const divider = `${group} >> role:adjustable[Resize sidebar and content]`;
        const first = `${group} >> id:resizable-panel >> nth=0`;
        const second = `${group} >> id:resizable-panel >> nth=1`;
        await app.waitFor(divider);
        expect(app.accessibility(divider)?.value).toBe("25%");
        const initial = androidResizable ? measureAndroidResizable(app, root, viewport) : null;
        const left = initial?.left ?? inside(first);
        const right = initial?.right ?? inside(second);
        const dx = 56;
        if (androidResizable && resizableProbe) {
          const bounds = app.layout(divider);
          if (!bounds || bounds.hidden || bounds.width <= 0 || bounds.height <= 0) {
            throw new Error("Android Resizable TouchProbe requires a visible separator");
          }
          const geometry = [viewport.x, viewport.y, viewport.width, viewport.height,
            bounds.x, bounds.y, bounds.width, bounds.height];
          if (!geometry.every(Number.isFinite)) throw new Error("Invalid Resizable TouchProbe coordinates");
          const marker = geometry.map((value) => Math.round(value * 1000)).join("_");
          await app.screenshot(`${resizableProbe.directory}/${fixture.name}-${marker}.png`);
          const uri = `asset:/.nsh/ui-resizable-${resizableProbe.id}-${fixture.name}.txt`;
          let status = "";
          const deadline = Date.now() + 30000;
          while (Date.now() < deadline) {
            status = await fetch(uri, { cache: "no-store" }).then((response) => response.text()).catch(() => "");
            if (status === "injected" || status === "unavailable") break;
            await new Promise((resolve) => setTimeout(resolve, 100));
          }
          if (status !== "injected") throw new Error("Android Resizable TouchProbe did not complete the same-pointer UP");
        } else {
          await app.drag(divider, { x: dx });
        }
        await app.waitUntil(() => {
          const panel = app.layout(first);
          return !!panel && Math.abs(panel.width - left.width - dx) <= 2;
        });
        if (!fixture.mobile) await app.hover(pointerCorner);
        await app.wait(settleMs);
        const dragged = initial ? measureAndroidResizable(app, root, viewport) : null;
        expect(Math.abs((dragged?.left ?? inside(first)).width - left.width - dx) <= 2).toBe(true);
        expect(Math.abs((dragged?.right ?? inside(second)).width - right.width + dx) <= 2).toBe(true);
        expect(app.accessibility(divider)?.value).toBe(`${Math.round(25 + dx * 100 / (left.width + right.width))}%`);
        if (initial && dragged) {
          expect(Math.abs(dragged.grip.x - initial.grip.x - dx) <= 2).toBe(true);
          console.log(`Android Resizable verified geometry ${JSON.stringify({ case: fixture.name, initial, dragged })}`);
        } else if (iosResizable) {
          inside(divider);
          const labels = measureIosResizableLabels(app, root, viewport);
          console.log(`iOS Resizable rounded label proof ${JSON.stringify({ case: fixture.name, labels })}`);
        } else {
          inside(divider);
          inside(`${first} >> text:Sidebar`, inside(first));
          inside(`${second} >> text:Content`, inside(second));
        }
      } else {
        const trigger = `${root} >> role:button[Toggle Sidebar]`;
        await app.waitFor(trigger);
        if (sidebarRail) {
          const gap = `${root} >> id:sidebar-gap`;
          const panel = `${root} >> id:sidebar-panel`;
          const historyLink = `${panel} >> role:button[History]`;
          await app.waitFor(historyLink);
          expect(app.accessibility(trigger)?.expanded).toBe(true);
          expect(Math.abs(inside(gap).width - 256) <= 0.5).toBe(true);
          await app.press(trigger);
          await app.waitFor(historyLink, { state: "gone" });
          await app.waitUntil(() => app.accessibility(trigger)?.expanded === false);
          await app.hover(pointerCorner);
          await app.wait(settleMs);
          expect(Math.abs(inside(gap).width - 48) <= 0.5).toBe(true);
          expect(Math.abs(inside(panel).width - 48) <= 0.5).toBe(true);
          inside(`${panel} >> role:button[Playground]`, inside(panel));
          expect(app.shows(sidebar)).toBe(false);
        } else {
          expect(app.accessibility(trigger)?.expanded).toBe(false);
          expect(app.shows(`${root} >> id:sidebar-panel`)).toBe(false);
          await app.press(trigger);
          await app.waitFor(history);
          await app.wait(settleMs);
          if (fixture.platform === "android") {
            expect(app.accessibility(trigger)?.expanded).toBe(true);
            const modal = measureAndroidSidebarSheet(app, sidebar, viewport);
            console.log(`Android Sidebar verified geometry ${JSON.stringify({ case: fixture.name, modal })}`);
          } else if (fixture.platform === "ios") {
            expect(app.accessibility(trigger)?.expanded).toBe(true);
            const modal = measureIosSidebarSheet(app, sidebar, viewport);
            console.log(`iOS Sidebar modal geometry ${JSON.stringify({ case: fixture.name, modal })}`);
          } else {
            const panel = inside(`${sidebar} >> id:sheet-panel`);
            expect(Math.abs(panel.x - viewport.x) <= 0.5).toBe(true);
            expect(Math.abs(panel.width - Math.min(288, viewport.width)) <= 0.5).toBe(true);
            inside(history, panel);
          }
        }
      }
      await app.screenshot(fixture.output);
      if (sidebarSheet) {
        await app.press(history);
        await app.waitFor(sidebar, { state: "gone" });
        await app.waitFor(`${root} >> text:History`);
      }
      return;
    }
    if (detailTargets) {
      const root = `id:visual-details-${fixture.state}-${fixture.theme}`;
      await app.waitFor(root);
      if (fixture.platform === "windows" && fixture.theme === "light" && !fixture.motion
        && (fixture.state === "chart-mobile-series" || fixture.state === "trace-disclosure-open")) {
        // Give both independent launches an explicit native relayout before the fixture interaction.
        // The captured client area still uses the regular fixture dimensions.
        const window = app.window("main");
        const width = (expected: number) => {
          const state = window.state();
          return state?.visible === true && !state.minimized && state.scaleFactor === 1
            && state.contentBounds.size.width === expected && state.contentBounds.size.height === formCanvas.height
            && app.layout(root)?.width === expected;
        };
        await app.setViewport(formCanvas.width + 2, formCanvas.height);
        await app.waitUntil(() => width(formCanvas.width + 2));
        await app.setViewport(formCanvas.width, formCanvas.height);
        await app.waitUntil(() => width(formCanvas.width));
      }
      if (Object.hasOwn(interactiveComponentDetails, fixture.state)) {
        await interactWithComponentDetails(app, fixture.state, root, androidMessageScroller);
      } else if (fixture.state === "attachment-upload-cancelled") {
        const uploading = `${root} >> text:design-system.zip`;
        const cancel = `${root} >> role:button[Cancel upload]`;
        await app.waitFor(uploading);
        await app.waitFor(`${root} >> text:Uploading · 64%`);
        await app.waitFor(cancel);
        await app.press(cancel);
        await app.waitFor(uploading, { state: "gone" });
        await app.waitFor(cancel, { state: "gone" });
      } else if (fixture.state === "trace-disclosure-open") {
        const trigger = `${root} >> id:trace-trigger`;
        const disclosure = `${root} >> id:trace-disclosure`;
        await app.waitFor(trigger);
        await app.waitUntil(() => app.accessibility(trigger)?.expanded === false);
        expect(app.shows(`${disclosure} >> text:v24.18.0`)).toBe(false);
        await app.press(trigger);
        await app.waitUntil(() => app.accessibility(trigger)?.expanded === true);
        await app.waitFor(disclosure);
      }
      const pointerCorner = `${root} >> id:visual-details-pointer-corner`;
      if (!fixture.mobile) await app.hover(pointerCorner);
      const selectors = detailTargets.map((target) => `${root} >> ${target}`);
      if (fixture.state === "data-table-page-two") {
        const first = `${root} >> text:INV-001`;
        const second = `${root} >> text:INV-002`;
        const [previous, next, third] = selectors;
        await app.waitFor(first);
        await app.waitFor(second);
        await app.waitFor(next);
        expect(app.enabled(previous)).toBe(false);
        expect(app.shows(third)).toBe(false);
        await app.press(next);
        await app.waitFor(third);
        await app.waitFor(first, { state: "gone" });
        await app.waitFor(second, { state: "gone" });
        if (!fixture.mobile) await app.hover(pointerCorner);
      }
      for (const selector of selectors) await app.waitFor(selector);
      await app.wait(settleMs);

      const viewport = app.layout(root);
      if (!viewport || viewport.hidden || viewport.clipped || viewport.width <= 0 || viewport.height <= 0
        || ![viewport.x, viewport.y, viewport.width, viewport.height].every(Number.isFinite)
        || (!fixture.mobile && (Math.abs(viewport.width - formCanvas.width) > 0.5
          || Math.abs(viewport.height - formCanvas.height) > 0.5))) {
        throw new Error(`Invalid component fixture viewport: ${JSON.stringify(viewport)}`);
      }
      const regions: Record<string, typeof viewport> = { viewport };
      const visibleBounds = [];
      for (const [index, selector] of selectors.entries()) {
        const bounds = app.layout(selector);
        const rounds = bounds?.clipped
          && (hasF32IntersectionRounding(bounds.x, bounds.width) || hasF32IntersectionRounding(bounds.y, bounds.height));
        // Android Small Card still requires the report's original rounded mount proof.
        // Definitions for the other fixtures are limited to measurable clipping hosts.
        const needsClipProof = fixture.platform === "android"
          && requiresAndroidDetailClipProof(fixture.state, detailTargets[index], Boolean(rounds));
        const provenClip = bounds && needsClipProof
          && androidDetailIsInsideClips(app, root, fixture.state, detailTargets[index], viewport, bounds);
        const provenIosRoundoff = bounds && fixture.platform === "ios"
          && iosDetailHasProvenRoundoff(app, root, fixture.state, detailTargets[index], viewport, bounds);
        // Verification still requires replay of the mounted clips and original PNG.
        const traceLeaf = traceFrame && ["id:trace-disclosure >> text:$ node --version",
          "id:trace-disclosure >> text:v24.18.0"].includes(detailTargets[index]);
        if (!bounds || bounds.hidden || (bounds.clipped && !provenIosRoundoff && !(rounds && (cardFrame || provenClip || traceLeaf)))
          || (needsClipProof && !provenClip) || bounds.width <= 0 || bounds.height <= 0
          || ![bounds.x, bounds.y, bounds.width, bounds.height].every(Number.isFinite)
          || bounds.x < viewport.x - 0.5 || bounds.y < viewport.y - 0.5
          || bounds.x + bounds.width > viewport.x + viewport.width + 0.5
          || bounds.y + bounds.height > viewport.y + viewport.height + 0.5) {
          throw new Error(`Expected ${selector} fully visible in the component fixture: ${JSON.stringify({ bounds, viewport })}`);
        }
        visibleBounds.push(bounds);
        if (cardFrame) regions[detailTargets[index]] = bounds;
      }
      if (fixture.state === "field-input-initial") {
        expect(app.value(selectors[1])).toBe("");
        expect(app.value(selectors[4])).toBe("");
      } else if (fixture.state === "code-block-line-numbers") {
        const [first, name, build, last] = visibleBounds;
        if (!(first.y < name.y && name.y < build.y && build.y < last.y)) {
          throw new Error("Expected first and last line numbers around the rendered Code Block content");
        }
      } else if (fixture.state === "data-table-page-two") {
        const [previous, next] = selectors;
        const table = `${root} >> role:table[Invoices]`;
        expect(app.accessibility(table)?.name).toBe("Invoices");
        expect(app.count(`${table} >> role:row`)).toBe(2);
        expect(app.enabled(previous)).toBe(true);
        expect(app.enabled(next)).toBe(false);
      } else if (fixture.state === "calendar-booked-date") {
        const [selected, booked] = selectors;
        expect(app.accessibility(selected)?.selected).toBe(true);
        expect(app.enabled(booked)).toBe(false);
      } else if (fixture.state === "date-picker-input-selected") {
        expect(app.value(selectors[1])).toBe("June 01, 2025");
        expect(app.accessibility(selectors[2])?.expanded).toBe(false);
        expect(app.shows("role:dialog[Calendar]")).toBe(false);
      } else if (fixture.state === "button-group-compact") {
        expect(viewport.width < 640).toBe(true);
        expect(app.shows(`${root} >> role:button[Go Back]`)).toBe(false);
        expect(app.shows("role:menu")).toBe(false);
      } else if (fixture.state === "label-terms-unchecked") {
        expect(app.accessibility(selectors[0])?.checked).toBe("false");
      } else if (fixture.state === "native-select-status-placeholder") {
        expect(app.accessibility(selectors[0])?.expanded).toBe(false);
        expect(app.enabled(selectors[0])).toBe(true);
        expect(app.shows(`${root} >> text:Select status`)).toBe(true);
        expect(app.shows("role:listbox")).toBe(false);
      } else if (fixture.state === "pagination-page-two") {
        expect(viewport.width < 640).toBe(true);
        expect(app.shows(`${root} >> text:Previous`)).toBe(false);
        expect(app.shows(`${root} >> text:Next`)).toBe(false);
        expect(app.enabled(selectors[0])).toBe(true);
        expect(app.enabled(selectors[4])).toBe(true);
      } else if (fixture.state === "skeleton-person-static") {
        expect(app.count(`${root} >> id:skeleton-placeholder`)).toBe(3);
        for (const [index, [width, height]] of [[48, 48], [250, 16], [200, 16]].entries()) {
          const bounds = visibleBounds[index];
          if (Math.abs(bounds.width - width) > 0.5 || Math.abs(bounds.height - height) > 0.5) {
            throw new Error(`Expected complete Skeleton placeholder ${index + 1}: ${JSON.stringify(bounds)}`);
          }
        }
      }
      if (fixture.state === "attachment-upload-cancelled") {
        expect(app.shows(`${root} >> text:Uploading · 64%`)).toBe(false);
        expect(app.enabled(`${root} >> role:button[Retry upload]`)).toBe(true);
      } else if (fixture.state === "bubble-opposite-alignment") {
        const [start, end] = visibleBounds;
        expect(start.x < end.x).toBe(true);
        expect(start.x + start.width < end.x + end.width).toBe(true);
        expect(start.y + start.height <= end.y + 0.5).toBe(true);
      } else if (fixture.state === "marker-variants") {
        const [inline, separator, border] = visibleBounds;
        expect(inline.y + inline.height <= separator.y + 0.5).toBe(true);
        expect(separator.y + separator.height <= border.y + 0.5).toBe(true);
      } else if (fixture.state === "message-header-footer") {
        const [header, received, sent, read, time] = visibleBounds;
        expect(header.y + header.height <= received.y + 0.5).toBe(true);
        expect(received.y + received.height <= sent.y + 0.5).toBe(true);
        expect(sent.y + sent.height <= read.y + 0.5).toBe(true);
        expect(Math.abs(read.y - time.y) <= 0.5 && read.x + read.width <= time.x + 0.5).toBe(true);
      } else if (fixture.state === "trace-disclosure-open") {
        const [trigger, command, version] = visibleBounds;
        expect(trigger.y + trigger.height <= command.y + 0.5).toBe(true);
        expect(command.y + command.height <= version.y + 0.5).toBe(true);
        expect(app.accessibility(selectors[0])?.expanded).toBe(true);
      } else if (fixture.state === "aspect-ratio-landscape") {
        const [frame] = visibleBounds;
        if (frame.width > 384.5 || Math.abs(frame.height - frame.width * 9 / 16) > 1) {
          throw new Error(`Expected the complete 16:9 photo frame: ${JSON.stringify(frame)}`);
        }
      } else if (fixture.state === "avatar-initials") {
        const [avatar] = visibleBounds;
        expect(avatar.width).toBe(32);
        expect(avatar.height).toBe(32);
      } else if (fixture.state === "empty-projects") {
        expect(app.enabled(selectors[2])).toBe(true);
        expect(app.enabled(selectors[3])).toBe(true);
      } else if (fixture.state === "spinner-payment-reduced") {
        const [spinner] = visibleBounds;
        expect(spinner.width).toBe(16);
        expect(spinner.height).toBe(16);
        expect(app.count(`${root} >> role:progressbar`)).toBe(1);
      } else if (fixture.state === "table-footer-initial") {
        // Keep the real narrow table viewport. The rightmost amount is horizontally scrollable.
        const table = `${root} >> id:table`;
        expect(app.accessibility(table)?.name).toBe("Recent invoices");
        expect(app.count(`${table} >> id:table-body >> role:row`)).toBe(3);
        expect(app.count(`${table} >> id:table-footer >> role:cell`)).toBe(2);
      } else if (fixture.state === "typography-heading-two") {
        expect(app.accessibility(selectors[0])?.level).toBe(2);
      }
      if (cardFrame) console.log(`Android Card trace before frame ${JSON.stringify({ ...cardFrame, regions })}`);
      if (traceFrame) {
        const trigger = `${root} >> id:trace-trigger`;
        const disclosure = `${root} >> id:trace-disclosure`;
        const frameReceipt = () => ({
          ...traceFrame,
          regions: Object.fromEntries([root, disclosure, ...selectors].map((selector) => [selector, app.layout(selector)])),
          trigger: app.accessibility(trigger),
        });
        const before = frameReceipt();
        console.log(`Android Trace ${androidTraceMode} before frame ${JSON.stringify(before)}`);
        const bytes = await app.screenshot(traceFrame.output);
        const saved = frameReceipt();
        expect(JSON.stringify(saved)).toBe(JSON.stringify(before));
        const sha256 = crypto.createHash("sha256").update(bytes).digest("hex");
        console.log(`Android Trace ${androidTraceMode} saved frame ${JSON.stringify({ ...saved, sha256 })}`);
      } else {
        await app.screenshot(fixture.output);
      }
      if (cardFrame) console.log(`Android Card trace saved frame ${JSON.stringify(cardFrame)}`);
      return;
    }
    if (accordionFixture) {
      const root = `id:accordion-fixture-viewport-${fixture.theme}`;
      const subject = `${root} >> id:accordion-fixture`;
      const labels = ["Can I access my account history?", "Premium feature information", "How do I update my email address?"];
      const triggers = labels.map((label) => `${subject} >> role:button[${label}]`);
      const panels = labels.map((label) => `${subject} >> role:region[${label}]`);
      const [first, disabled, last] = triggers;
      await app.waitFor(root);
      for (const trigger of triggers) await app.waitFor(trigger);
      const assertState = async (openIndex: number | null) => {
        for (const [index, trigger] of triggers.entries()) {
          const expanded = index === openIndex;
          await app.waitUntil(() => app.accessibility(trigger)?.expanded === expanded);
          expect(app.enabled(trigger)).toBe(index !== 1);
          expect(app.accessibility(trigger)?.disabled === true).toBe(index === 1);
          if (expanded) await app.waitFor(panels[index]);
          else await app.waitFor(panels[index], { state: "gone" });
        }
      };

      await assertState(null);
      if (fixture.mobile) await app.press(first);
      else {
        await app.keyboard.press("tab");
        await app.keyboard.press("enter");
      }
      await assertState(0);

      let openIndex: number | null = 0;
      if (fixture.state !== "accordion-standalone-expanded") {
        if (fixture.mobile) await app.press(last);
        else {
          // Enter opens the last row only if ArrowDown skipped the disabled middle row.
          await app.keyboard.press("down");
          await app.keyboard.press("enter");
        }
        await assertState(2);
        openIndex = 2;
        if (fixture.state === "accordion-standalone-collapsed") {
          if (fixture.mobile) await app.press(last);
          else await app.keyboard.press("enter");
          openIndex = null;
        } else {
          await expect(app.press(disabled)).rejects.toMatchObject({ code: "ERR_NSH_TEST_DISABLED" });
          // A stationary drag sends native pointer input past the disabled precheck.
          await app.drag(disabled, { x: 0, y: 0 });
        }
      }

      await assertState(openIndex);
      await app.wait(settleMs);
      const viewport = app.layout(root);
      if (!viewport || viewport.hidden || viewport.clipped || viewport.width <= 0 || viewport.height <= 0
        || ![viewport.x, viewport.y, viewport.width, viewport.height].every(Number.isFinite)
        || (!fixture.mobile && (Math.abs(viewport.width - formCanvas.width) > 0.5
          || Math.abs(viewport.height - formCanvas.height) > 0.5))) {
        throw new Error(`Invalid Accordion client viewport: ${JSON.stringify(viewport)}`);
      }
      const android = fixture.platform === "android";
      const inside = (selector: string, containers: readonly (typeof viewport)[], insideAccordion = false) => {
        const bounds = app.layout(selector);
        // For Android only, distinguish exact f32 intersection rounding from a real clip.
        const rounding = android && insideAccordion && bounds?.clipped
          && (hasF32IntersectionRounding(bounds.x, bounds.width) || hasF32IntersectionRounding(bounds.y, bounds.height));
        if (!bounds || bounds.hidden || (bounds.clipped && !rounding) || bounds.width <= 0 || bounds.height <= 0
          || ![bounds.x, bounds.y, bounds.width, bounds.height].every(Number.isFinite)
          || containers.some((outer) => rounding
            ? bounds.x < outer.x || bounds.y < outer.y
              || Math.fround(bounds.x + bounds.width) > Math.fround(outer.x + outer.width)
              || Math.fround(bounds.y + bounds.height) > Math.fround(outer.y + outer.height)
            : bounds.x < outer.x - 0.5 || bounds.y < outer.y - 0.5
              || bounds.x + bounds.width > outer.x + outer.width + 0.5
              || bounds.y + bounds.height > outer.y + outer.height + 0.5)) {
          const detail = android ? { bounds, containers } : bounds;
          throw new Error(`Accordion fixture region ${selector} is outside its container: ${JSON.stringify(detail)}`);
        }
        return bounds;
      };
      const group = inside(subject, [viewport]);
      const accordion = android ? inside(`${subject} >> role:group`, [group, viewport]) : null;
      const containers = accordion ? [accordion, group, viewport] : [group];
      const controls = triggers.map((trigger) => inside(trigger, containers, true));
      const panel = openIndex === null ? null : inside(panels[openIndex], containers, true);
      let answer = null;
      if (openIndex !== null && panel) {
        const answerText = openIndex === 0
          ? "Yes, you can view your complete account history including all transactions, plan changes, and support tickets "
            + "in the Account History section of your dashboard."
          : "You can update your email address in your account settings. You'll receive a verification email "
            + "at your new address to confirm the change.";
        const answerSelector = `${panels[openIndex]} >> text:${answerText}`;
        await app.waitFor(answerSelector);
        answer = inside(answerSelector, accordion ? [panel, ...containers] : [panel], true);
      }
      await app.screenshot(fixture.output);
      await assertState(openIndex);
      console.log(`Standalone Accordion geometry ${JSON.stringify({
        theme: fixture.theme, state: fixture.state, viewport, group, controls, panel, answer, ...(accordion ? { accordion } : {}),
        input: fixture.mobile ? "touch" : fixture.state === "accordion-standalone-disabled" ? "keyboard,pointer" : "keyboard",
      })}`);
      return;
    }
    const frame = async (phase: string) => {
      await app.screenshot(fixture.output.replace(/settled\.png$/, `${phase}.png`));
    };
    const diagnosticFrame = async (name: string) => {
      const path = fixture.output.replace(/\.png$/, `-${name}.png`);
      await app.screenshot(path).catch((error) => console.warn(String(error)));
    };
    const beginGesture = async (before = "before") => {
      if (!fixture.motion) return true;
      await frame("ready");
      if (fixture.platform === "ios") {
        const uri = `asset:/.nsh/ui-motion-recorder-${fixture.name}.txt`;
        const deadline = Date.now() + 55000;
        let started = false;
        // This script runs on the host, so the test VM can read the recorder's status.
        while (Date.now() < deadline) {
          const status = await fetch(uri, { cache: "no-store" }).then((response) => response.text()).catch(() => "");
          if (status === "started") {
            started = true;
            break;
          }
          if (status === "unavailable") return false;
          await new Promise((resolve) => setTimeout(resolve, 200));
        }
        if (!started) throw new Error("No status from the iOS motion recorder");
        await new Promise((resolve) => setTimeout(resolve, 300));
      } else {
        await app.wait(2500);
      }
      await frame(before);
      return true;
    };
    const gesture = async (selector: string, by: { x?: number; y?: number }) => {
      if (fixture.motion && fixture.platform === "ios") {
        await app.dragAndHold(selector, by);
        try {
          await frame("held");
          await app.wait(200);
        } finally {
          await app.drop();
        }
      } else {
        await app.drag(selector, by);
      }
      if (fixture.motion) await frame("released");
    };
    if (nestedCarouselMotion) {
      const viewport = "id:nested-carousel-viewport";
      const pageTarget = "id:nested-carousel-page-gesture";
      const metrics = () => {
        const label = app.texts().find((text) => text.startsWith("Slide ") && text.includes(" · Page y "));
        const sample = label?.match(/^Slide (\d+) · Page y (-?\d+) · Peak (\d+)$/);
        return sample ? { slide: Number(sample[1]), pageY: Number(sample[2]), peak: Number(sample[3]) } : null;
      };
      await app.waitFor(viewport);
      await app.waitFor(pageTarget);
      await app.waitFor("id:nested-carousel-metrics");
      const track = app.layout(viewport);
      const surface = app.layout("id:nested-carousel-surface");
      if (!track || track.hidden || track.clipped || track.width <= 0 || track.height <= 0
        || !surface || surface.width <= 0) {
        throw new Error(`Cannot locate the visible nested Carousel track: ${JSON.stringify({ track, surface })}`);
      }
      await frame(`region_${[track.x, track.y, track.width, track.height, surface.width].map(Math.round).join("_")}`);
      if (!await beginGesture()) return;
      const before = metrics();
      if (!before || before.slide !== 2 || before.peak > 3) {
        throw new Error(`Unexpected initial nested Carousel state: ${JSON.stringify(before)}`);
      }
      await gesture(viewport, { y: -144 });
      await app.waitUntil(() => metrics()?.slide === 3);
      await app.wait(500);
      const inner = metrics();
      if (!inner || inner.slide !== 3 || inner.peak > 3) {
        throw new Error(`The inner swipe did not stay in the Carousel: ${JSON.stringify(inner)}`);
      }
      await frame("inner-settled");
      if (fixture.platform === "ios") {
        // The iOS driver releases a held touch at rest, keeping the scroll from flinging.
        await app.dragAndHold(pageTarget, { y: -80 });
        try {
          await app.wait(200);
        } finally {
          await app.drop();
        }
      } else {
        await app.drag(pageTarget, { y: -80 });
      }
      await app.waitUntil(() => (metrics()?.pageY ?? 0) >= 24);
      await app.wait(500);
      const outer = metrics();
      if (!outer || outer.slide !== 3 || outer.pageY < 24) {
        throw new Error(`The outside swipe did not stay in the page: ${JSON.stringify(outer)}`);
      }
      console.log(`Nested Carousel offsets: ${JSON.stringify({ before, inner, outer })}`);
      await app.screenshot(fixture.output);
      // Let the recorder see the final viewport before the test host exits.
      if (fixture.platform === "android") {
        await app.wait(1000);
        await frame("recording-end");
      } else {
        await app.wait(350);
      }
      return;
    }
    if (carouselLastEdge) {
      const carousel = "role:region[Featured places]";
      const next = `${carousel} >> role:button[Next slide]`;
      const previous = `${carousel} >> role:button[Previous slide]`;
      const last = `${carousel} >> role:group[Slide 3 of 3] >> text:Forest`;
      await app.waitFor(next);
      await app.press(next);
      await app.waitUntil(() => app.enabled(previous) && app.enabled(next));
      await app.wait(500);
      if (!await beginGesture("last-edge-setup")) return;
      await app.press(next);
      await app.waitUntil(() => app.shows(next) && !app.enabled(next));
      await app.waitFor(last);
      await app.wait(settleMs);
      // Use the stationary region to place the finger inside the native track.
      const target = app.layout(carousel);
      if (!target || target.clipped || target.hidden || target.width <= 96) {
        throw new Error(`Cannot target the visible Carousel viewport: ${JSON.stringify(target)}`);
      }
      await frame("before");
      await app.drag(carousel, { x: -48 });
      await app.wait(settleMs);
      if (!app.shows(next) || app.enabled(next)) throw new Error("Outward swipe left the last slide");
      await app.screenshot(fixture.output);
      return;
    }
    if (mobileSwitchMotion) {
      const root = "id:switch-motion-viewport";
      const control = `${root} >> role:switch[Notifications]`;
      await app.waitFor(`${root} >> text:Off`);
      await app.waitFor(control);
      const track = app.layout(control);
      const viewport = app.layout(root);
      if (!track || track.hidden || track.clipped || !viewport || viewport.width <= 0) {
        throw new Error(`Cannot locate the visible Switch track: ${JSON.stringify({ track, viewport })}`);
      }
      const { x, y, width, height } = track;
      await frame(`region_${[x, y, width, height, viewport.width].map(Math.round).join("_")}`);
      if (!await beginGesture()) return;
      await app.press(control);
      await app.waitFor(`${root} >> text:On`);
      await app.wait(500);
      await frame("on");
      await app.press(control);
      await app.waitFor(`${root} >> text:Off`);
      await app.wait(settleMs);
      await app.screenshot(fixture.output);
      return;
    }
    if (popoverEdge) {
      const trigger = "role:button[End]";
      const dialog = "role:dialog[Aligned to end]";
      const root = `id:popover-edge-${fixture.theme}`;
      await app.waitFor(root);
      await app.waitFor(trigger);
      // Measure the host and trigger before the modal overlay can hide the underlying tree.
      const frame = app.layout(root);
      const anchor = app.layout(trigger);
      await app.press(trigger);
      await app.waitFor(dialog);
      await app.wait(settleMs);
      const popup = app.layout(dialog);
      if (!frame || !anchor || anchor.clipped || anchor.hidden || !popup || popup.clipped || popup.hidden
        || popup.width <= 0 || popup.height <= 0 || popup.x < frame.x || popup.y < frame.y
        || popup.x + popup.width > frame.x + frame.width || popup.y + popup.height > anchor.y
        || anchor.y + anchor.height > frame.y + frame.height) {
        throw new Error("The bottom-edge popover must fit fully above its trigger after settling: "
          + JSON.stringify({ frame, anchor, popup }));
      }
      await app.screenshot(fixture.output);
      return;
    }
    if (buttonDisabled) {
      const disabled = `id:button-disabled-${fixture.theme} >> role:button[Unavailable]`;
      await app.waitFor(disabled);
      const bounds = app.layout(disabled);
      if (!bounds || bounds.hidden || bounds.clipped || app.enabled(disabled)) {
        throw new Error("Unavailable Button must be visible and disabled");
      }
      await app.wait(settleMs);
      await app.screenshot(fixture.output);
      return;
    }
    if (dropdownMenuEdge) {
      const root = `id:dropdown-menu-edge-${fixture.theme}`;
      const trigger = `${root} >> role:button[Open]`;
      const menu = "role:menu";
      await app.waitFor(trigger);
      await app.keyboard.press("tab");
      await app.keyboard.press("down");
      await app.waitFor(`${menu} >> role:menuitem[Profile]`);
      const viewport = app.layout(root);
      const anchor = app.layout(trigger);
      const popup = app.layout(menu);
      if (!viewport || !anchor || anchor.hidden || anchor.clipped || !popup || popup.hidden || popup.clipped
        || popup.y + popup.height > anchor.y || popup.y < viewport.y
        || popup.x < viewport.x || popup.x + popup.width > viewport.x + viewport.width) {
        throw new Error(`The edge menu must flip above its trigger and stay in the viewport: ${JSON.stringify({ viewport, anchor, popup })}`);
      }
      await app.wait(settleMs);
      await app.screenshot(fixture.output);
      await app.keyboard.press("escape");
      await app.waitFor(menu, { state: "gone" });
      await app.keyboard.press("enter");
      await app.waitFor(`${menu} >> role:menuitem[Profile]`);
      return;
    }
    if (selectAligned) {
      const root = `id:select-aligned-${fixture.theme}`;
      const align = `${root} >> role:switch[Align Item]`;
      const trigger = `${root} >> role:combobox[Aligned fruit]`;
      const list = "role:listbox";
      const selected = `${list} >> role:option[Banana]`;
      await app.waitFor(align);
      expect(app.accessibility(align)?.checked).toBe("true");
      expect(app.accessibility(trigger)?.value).toBe("Banana");
      const anchor = app.layout(trigger);
      if (!anchor || anchor.clipped || anchor.hidden) throw new Error("Cannot locate the aligned Select trigger");
      await app.press(trigger);
      await app.waitFor(selected);
      expect(app.accessibility(selected)?.selected).toBe(true);
      await app.waitUntil(() => {
        const row = app.layout(selected);
        return !!row && !row.hidden && !row.clipped
          && Math.min(row.y + row.height, anchor.y + anchor.height) - Math.max(row.y, anchor.y)
            >= Math.min(row.height, anchor.height) / 2;
      });
      await app.wait(settleMs);
      await app.screenshot(fixture.output);
      await app.keyboard.press("escape");
      await app.waitFor(list, { state: "gone" });
      await app.press(align);
      await app.waitUntil(() => app.accessibility(align)?.checked === "false");
      await app.press(trigger);
      await app.waitFor(selected);
      await app.waitUntil(() => {
        const popup = app.layout(list);
        return !!popup && popup.y >= anchor.y + anchor.height;
      });
      await app.keyboard.press("escape");
      await app.waitFor(list, { state: "gone" });
      return;
    }
    if (standaloneSubmenu) {
      const root = `id:visual-overlay-dropdown-submenu-${fixture.theme}`;
      const trigger = `${root} >> role:button[Open]`;
      const menu = "role:menu";
      const invite = "role:menuitem[Invite users]";
      const email = "role:menuitem[Email]";
      const back = "role:menuitem[Back]";
      await app.waitFor(trigger);
      const viewport = app.layout(root);
      if (!viewport || viewport.hidden || viewport.clipped || viewport.width <= 0 || viewport.height <= 0
        || (!fixture.mobile && (viewport.width !== formCanvas.width || viewport.height !== formCanvas.height))) {
        throw new Error(`Unexpected standalone Dropdown Menu viewport: ${JSON.stringify(viewport)}`);
      }
      const assertVisible = (selector: string, container = viewport) => {
        const bounds = app.layout(selector);
        const atEdge = bounds?.clipped && fixture.platform === "android" && selector === back
          && app.shows(back) && androidBackAtScrollEdge(app.layoutTree(), viewport, container, bounds);
        if (!bounds || bounds.hidden || (bounds.clipped && !atEdge) || bounds.width <= 0 || bounds.height <= 0
          || bounds.x < container.x - intersectionEpsilon || bounds.y < container.y - intersectionEpsilon
          || bounds.x + bounds.width > container.x + container.width + intersectionEpsilon
          || bounds.y + bounds.height > container.y + container.height + intersectionEpsilon) {
          throw new Error(`Expected ${selector} fully visible in the submenu fixture: ${JSON.stringify({ bounds, container })}`);
        }
        return bounds;
      };
      expect(app.shows(invite)).toBe(false);
      const touchAnchor = fixture.mobile ? assertVisible(trigger) : undefined;
      if (fixture.mobile) {
        expect(app.enabled(trigger)).toBe(true);
        await app.press(trigger);
        await app.waitFor(invite);
        await app.press(invite);
        await app.waitFor(back);
        await app.waitFor(invite, { state: "gone" });
      } else {
        await app.keyboard.press("tab");
        await app.keyboard.press("down");
        await app.waitFor(invite);
        await app.keyboard.press("down");
        await app.keyboard.press("right");
      }
      await app.waitFor(email);
      await app.wait(settleMs);
      try {
        const anchor = touchAnchor ?? assertVisible(trigger);
        const parent = fixture.mobile ? undefined : assertVisible(`${menu} >> nth=0`);
        if (parent) {
          for (const row of ["role:menuitem[Team]", invite, "role:menuitem[New Team]"]) assertVisible(row, parent);
        }
        const child = assertVisible(fixture.mobile ? menu : `${menu} >> nth=1`);
        if (parent && child.x < parent.x + parent.width - intersectionEpsilon) {
          throw new Error(`The submenu must fit beside the parent menu: ${JSON.stringify({ parent, child })}`);
        }
        for (const row of [email, "role:menuitem[Message]", "role:menuitem[More options]", "role:menuitem[Advanced...]"]) {
          assertVisible(row, child);
        }
        if (fixture.mobile) assertVisible(back, child);
        console.log(`Standalone submenu geometry ${JSON.stringify({ theme: fixture.theme, viewport, anchor, parent, child })}`);
      } catch (error) {
        await diagnosticFrame("layout-unverified");
        throw error;
      }
      await app.screenshot(fixture.output);
      if (fixture.mobile) {
        await app.press(back);
        await app.waitFor(email, { state: "gone" });
        await app.waitFor(invite);
        await app.press(invite);
        await app.waitFor(email);
        await app.press(email);
      } else {
        for (const key of ["left", "escape"]) {
          await app.keyboard.press(key);
          await app.waitFor(email, { state: "gone" });
          await app.waitFor(invite);
          // Reopening with Right alone verifies focus returned to Invite users.
          await app.keyboard.press("right");
          await app.waitFor(email);
        }
        await app.keyboard.press("enter");
      }
      await app.waitFor(invite, { state: "gone" });
      await app.waitFor(email, { state: "gone" });
      await app.waitFor(`${root} >> text:Selected in this preview: Email`);
      return;
    }
    if (standaloneDialog) {
      const root = `id:visual-overlay-dialog-${fixture.theme}`;
      const trigger = `${root} >> id:profile-dialog-trigger`;
      const dialog = "role:dialog[Edit profile]";
      const panel = "id:dialog-panel";
      const name = `${dialog} >> label:Name`;
      const username = `${dialog} >> label:Username`;
      const cancel = `${dialog} >> role:button[Cancel]`;
      await app.waitFor(trigger);
      const viewport = app.layout(root);
      if (!viewport || viewport.hidden || viewport.clipped || viewport.width <= 0 || viewport.height <= 0
        || (!fixture.mobile && (Math.abs(viewport.width - formCanvas.width) > 0.5
          || Math.abs(viewport.height - formCanvas.height) > 0.5))) {
        throw new Error(`Unexpected standalone Dialog viewport: ${JSON.stringify(viewport)}`);
      }
      const android = fixture.platform === "android";
      const epsilon = android ? intersectionEpsilon : 0.5;
      const assertVisible = (selector: string, ...containers: NonNullable<typeof viewport>[]) => {
        const bounds = app.layout(selector);
        // NSH 0.7 compares exact f32 extents after intersecting a control with its scrolling ancestors.
        if (!bounds || bounds.hidden || bounds.width <= 0 || bounds.height <= 0
          || (bounds.clipped && !(android && (hasF32IntersectionRounding(bounds.x, bounds.width)
            || hasF32IntersectionRounding(bounds.y, bounds.height))))
          || [viewport, ...containers].some((parent) =>
            bounds.x < parent.x - epsilon || bounds.y < parent.y - epsilon
            || bounds.x + bounds.width > parent.x + parent.width + epsilon
            || bounds.y + bounds.height > parent.y + parent.height + epsilon)) {
          throw new Error(`Expected ${selector} fully inside the Dialog viewport: ${JSON.stringify({ bounds, viewport, containers })}`);
        }
        return bounds;
      };
      expect(app.shows(dialog)).toBe(false);
      if (dialogFocusRestored) {
        // Exercise the same keyboard path as the shadcn reference. A pointer
        // press can leave the trigger hovered after the overlay disappears.
        await app.keyboard.press("tab");
        await app.keyboard.press("enter");
      } else {
        await app.press(trigger);
      }
      await app.waitFor(name);
      await app.waitFor(username);
      expect(app.value(name)).toBe("Pedro Duarte");
      expect(app.value(username)).toBe("@peduarte");
      if (dialogFocusRestored) {
        await app.keyboard.press("escape");
        await app.waitFor(dialog, { state: "gone" });
        await app.waitFor(trigger);
        await app.wait(settleMs);
        if (app.texts().some((text) => text.startsWith("Save changes · "))) {
          throw new Error("Closing the Dialog with Escape must not save the profile");
        }
        assertVisible(trigger);
        await app.screenshot(fixture.output);
        // Enter without another Tab proves the trigger recovered keyboard focus.
        await app.keyboard.press("enter");
        await app.waitFor(name);
      } else {
        await app.wait(settleMs);
        try {
          const panelBounds = assertVisible(panel);
          const panelContainers = android ? [panelBounds] : [];
          const bodyContainers = android
            ? androidDialogContainers(app, dialog, viewport, panelBounds,
              assertVisible(`${panel} >> id:dialog-body`, panelBounds)) : [];
          assertVisible(name, ...bodyContainers);
          assertVisible(username, ...bodyContainers);
          assertVisible(`${dialog} >> role:button[Save changes]`, ...panelContainers);
          assertVisible(cancel, ...panelContainers);
        } catch (error) {
          if (android) await diagnosticFrame("layout-unverified");
          throw error;
        }
        await app.screenshot(fixture.output);
      }
      await app.press(cancel);
      await app.waitFor(dialog, { state: "gone" });
      return;
    }
    if (standaloneAlertDialog || standaloneContextMenu || touchContextMenu || standaloneHoverCard || newOverlay) {
      const root = `id:visual-overlay-${overlayScenario}-${fixture.theme}`;
      await app.waitFor(root);
      const viewport = app.layout(root);
      if (!viewport || viewport.hidden || viewport.clipped || viewport.width <= 0 || viewport.height <= 0
        || ![viewport.x, viewport.y, viewport.width, viewport.height].every(Number.isFinite)
        || (!fixture.mobile && (Math.abs(viewport.width - formCanvas.width) > 0.5
          || Math.abs(viewport.height - formCanvas.height) > 0.5))) {
        throw new Error(`Invalid standalone ${overlayScenario} viewport: ${JSON.stringify(viewport)}`);
      }
      type Region = NonNullable<typeof viewport>;
      const insideLayout = (selector: string, containers: Region[], allowRoundoff = fixture.platform === "android") => {
        const bounds = app.layout(selector);
        // Exact f32 intersection can report clipping even for a contained region.
        const rounding = allowRoundoff && bounds?.clipped
          && (hasF32IntersectionRounding(bounds.x, bounds.width) || hasF32IntersectionRounding(bounds.y, bounds.height));
        if (!bounds || bounds.hidden || (bounds.clipped && !rounding) || bounds.width <= 0 || bounds.height <= 0
          || ![bounds.x, bounds.y, bounds.width, bounds.height].every(Number.isFinite)
          || [viewport, ...containers].some((outer) => rounding
            ? bounds.x < outer.x || bounds.y < outer.y
              || Math.fround(bounds.x + bounds.width) > Math.fround(outer.x + outer.width)
              || Math.fround(bounds.y + bounds.height) > Math.fround(outer.y + outer.height)
            : bounds.x < outer.x - 0.5 || bounds.y < outer.y - 0.5
              || bounds.x + bounds.width > outer.x + outer.width + 0.5
              || bounds.y + bounds.height > outer.y + outer.height + 0.5)) {
          throw new Error(`Expected ${selector} fully inside the ${overlayScenario} fixture: ${JSON.stringify({ bounds, viewport, containers })}`);
        }
        return bounds;
      };
      const inside = (selector: string, ...containers: Region[]) => insideLayout(selector, containers);

      const keyboardFocused = `${root} >> id:standalone-control-focused`;
      const focusWithTab = async () => {
        const parked = `${root} >> id:standalone-parking-focused`;
        if (app.shows(keyboardFocused)) {
          await app.keyboard.press("shift+tab");
          await app.waitFor(parked);
        } else if (!app.shows(parked)) {
          await app.keyboard.press("tab");
          await app.waitFor(parked);
        }
        await app.keyboard.press("tab");
        await app.waitFor(keyboardFocused);
      };

      if (standaloneSheet) {
        const trigger = `${root} >> role:button[Open Sheet]`;
        const panel = "id:sheet-panel";
        const overlay = "id:sheet-overlay";
        const title = `${panel} >> text:No Close Button`;
        const description = `${panel} >> text:This sheet doesn't have a close button in the top-right corner. Click outside to close.`;
        await app.waitFor(trigger);
        expect(app.shows(panel)).toBe(false);
        await app.press(trigger);
        await app.waitFor(title);
        await app.wait(settleMs);
        const surface = inside(panel);
        const backdrop = inside(overlay);
        inside(title, surface);
        inside(description, surface);
        expect(app.shows("id:sheet-corner-close")).toBe(false);
        // Find a point on the uncovered part of the real backdrop.
        const gap = surface.x - backdrop.x;
        if (gap <= 0 || gap >= backdrop.width) {
          throw new Error(`No backdrop remains to the left of the Sheet: ${JSON.stringify({ surface, backdrop })}`);
        }
        await app.screenshot(fixture.output);
        await app.press(overlay, { position: { x: gap / 2, y: backdrop.height / 2 } });
        await app.waitFor(panel, { state: "gone" });
        await app.waitFor(overlay, { state: "gone" });
        await app.waitFor(trigger);
        return;
      }

      if (touchScroll) {
        const scroll = `${root} >> id:scroll-area-viewport`;
        const first = `${scroll} >> id:scroll-area-tag-7`;
        const last = `${scroll} >> id:scroll-area-tag-1`;
        const atEdge = (selector: string, edge: "top" | "bottom") => {
          const row = app.layout(selector);
          const port = app.layout(scroll);
          if (!row || !port || row.hidden || row.height <= 0) return false;
          const inset = edge === "top" ? row.y - port.y : port.y + port.height - row.y - row.height;
          return Math.abs(inset - 12) <= 1;
        };
        await app.waitFor(scroll);
        await app.waitFor(first);
        const port = inside(scroll);
        const topText = `${first} >> text:v1.2.0-beta.7`;
        const bottomText = `${last} >> text:v1.2.0-beta.1`;
        inside(topText, inside(first, port));
        expect(atEdge(first, "top")).toBe(true);
        expect(atEdge(last, "bottom")).toBe(false);
        if (fixture.platform === "android" || fixture.platform === "ios") {
          // Native touch moves the scroll view while the mounted test layout can retain its initial frames.
          const ios = fixture.platform === "ios";
          const platform = ios ? "iOS" : "Android";
          const observer = `${scroll} >> id:scroll-area-touch-observer`;
          const readMetrics = () => {
            const value = app.accessibility(observer)?.value;
            if (!value) return undefined;
            const values = JSON.parse(value);
            if (!Array.isArray(values) || values.length !== 3 || !values.every(Number.isFinite)) {
              throw new Error(`Invalid ${platform} Scroll Area native metrics: ${value}`);
            }
            const [offset, height, content] = values;
            return { offset, height, content };
          };
          await app.waitUntil(() => {
            const measured = readMetrics();
            return !!measured && measured.height > 0 && measured.content > measured.height;
          }, ios ? { timeout: 5000 } : undefined);
          const started = readMetrics();
          if (!started || Math.abs(started.offset) > 1 || Math.abs(started.height - port.height) > 1) {
            throw new Error(`${platform} Scroll Area did not start at the native viewport top: ${JSON.stringify(started)}`);
          }
          const maxOffset = started.content - started.height;
          const geometry = (selector: string) => {
            const row = app.layout(selector);
            if (!row || row.hidden || row.width <= 0 || row.height <= 0
              || ![row.x, row.y, row.width, row.height].every(Number.isFinite)) {
              throw new Error(`Invalid ${platform} Scroll Area layout for ${selector}: ${JSON.stringify(row)}`);
            }
            return row;
          };
          const top = geometry(first);
          const bottom = geometry(last);
          const topLabel = geometry(topText);
          const bottomLabel = geometry(bottomText);
          const downSource = `${scroll} >> id:scroll-area-tag-3`;
          const upSource = `${scroll} >> id:scroll-area-tag-5`;
          const downAnchor = geometry(downSource);
          const upAnchor = geometry(upSource);
          if (Math.abs(bottom.y + bottom.height - port.y + 12 - started.content) > 1) {
            throw new Error(`${platform} Scroll Area native content does not match the mounted tag layout`);
          }
          type Rect = Pick<Region, "x" | "y" | "width" | "height">;
          const project = ({ x, y, width, height }: Rect, offset: number) =>
            ({ x, y: y + started.offset - offset, width, height });
          const contains = (outer: Rect, inner: Rect) =>
            inner.x >= outer.x && inner.y >= outer.y
              && Math.fround(inner.x + inner.width) <= Math.fround(outer.x + outer.width)
              && Math.fround(inner.y + inner.height) <= Math.fround(outer.y + outer.height);
          const verifyEndpoint = (offset: number, edge: "top" | "bottom") => {
            const atTop = edge === "top";
            const row = project(atTop ? top : bottom, offset);
            const label = project(atTop ? topLabel : bottomLabel, offset);
            const other = project(atTop ? bottom : top, offset);
            const inset = atTop ? row.y - port.y : port.y + port.height - row.y - row.height;
            if (!contains(port, row) || !contains(row, label) || contains(port, other) || Math.abs(inset - 12) > 1) {
              throw new Error(`${platform} Scroll Area ${edge} tag or text lies outside the live scroll viewport: ${JSON.stringify({
                offset, port, row, label, other,
              })}`);
            }
            return { row, label, other, inset };
          };
          const dragToEdge = async (source: string, anchor: Region, startOffset: number, endOffset: number,
            edge: "top" | "bottom") => {
            const row = project(anchor, startOffset);
            // Both anchors have room to travel in their respective directions.
            const end = port.y + (edge === "bottom" ? 16 : port.height - 16);
            const contact = { x: row.x + row.width / 2, startY: row.y + row.height / 2, endY: end };
            const travel = contact.endY - contact.startY;
            const minimumTravel = ios ? Math.abs(endOffset - startOffset) : 0;
            if (!contains(port, row) || (edge === "bottom" ? -travel : travel) <= minimumTravel) {
              throw new Error(`Invalid ${platform} Scroll Area ${edge} touch path: ${JSON.stringify({ row, port, travel })}`);
            }
            await app.drag(source, { y: travel });
            await app.wait(settleMs);
            const reached = readMetrics();
            if (!reached || Math.abs(reached.offset - endOffset) > 1 || Math.abs(reached.offset - startOffset) <= 1
              || Math.abs(reached.height - started.height) > 1 || Math.abs(reached.content - started.content) > 1) {
              throw new Error(`${platform} Scroll Area did not reach the native ${edge} by touch: ${JSON.stringify({
                startOffset, endOffset, reached, contact,
              })}`);
            }
            const endpoint = verifyEndpoint(reached.offset, edge);
            const proof = ios
              ? { reached, travel, endpoint: endpoint.row, label: endpoint.label, inset: endpoint.inset }
              : { startOffset, reached, contact, endpoint };
            console.log(`${platform} Scroll Area ${edge} reached ${JSON.stringify(proof)}`);
            return reached.offset;
          };
          if (!ios) verifyEndpoint(started.offset, "top");
          const offset = await dragToEdge(downSource, downAnchor, started.offset, maxOffset, "bottom");
          const frame = new Uint8Array(await app.screenshot(fixture.output));
          const header = new DataView(frame.buffer, frame.byteOffset, frame.byteLength);
          if (header.byteLength < 24 || header.getUint32(0) !== 0x89504e47 || header.getUint32(4) !== 0x0d0a1a0a
            || header.getUint32(12) !== 0x49484452) {
            throw new Error(`Expected the original ${platform} Scroll Area PNG`);
          }
          const pixelWidth = header.getUint32(16);
          const pixelHeight = header.getUint32(20);
          const scaleX = pixelWidth / viewport.width;
          const scaleY = pixelHeight / viewport.height;
          if (viewport.x !== 0 || viewport.y !== 0 || scaleX <= 0 || scaleY <= 0 || Math.abs(scaleX - scaleY) > 0.02) {
            throw new Error(`${platform} Scroll Area PNG does not match the full native viewport: ${JSON.stringify({
              viewport, pixelWidth, pixelHeight, scaleX, scaleY,
            })}`);
          }
          console.log(`${platform} Scroll Area bottom original ${JSON.stringify({
            output: fixture.output, viewport, scroll: port, offset, pixelWidth, pixelHeight, scaleX, scaleY,
          })}`);
          await dragToEdge(upSource, upAnchor, offset, 0, "top");
          return;
        }
        const travel = Math.floor(port.height / 2) - 16;
        await app.drag(scroll, { y: -travel });
        await app.waitUntil(() => atEdge(last, "bottom"));
        await app.wait(settleMs);
        inside(bottomText, inside(last, inside(scroll)));
        expect(atEdge(last, "bottom")).toBe(true);
        expect(atEdge(first, "top")).toBe(false);
        await app.screenshot(fixture.output);
        await app.drag(scroll, { y: travel });
        await app.waitUntil(() => atEdge(first, "top"));
        inside(first, inside(scroll));
        return;
      }

      if (standaloneScroll) {
        const scroll = `${root} >> id:scroll-area-viewport`;
        const first = `${scroll} >> text:v1.2.0-beta.50`;
        const last = `${scroll} >> text:v1.2.0-beta.1`;
        const fullyVisible = (selector: string) => {
          const row = app.layout(selector);
          const port = app.layout(scroll);
          return Boolean(row && port && !row.hidden && !row.clipped && row.width > 0 && row.height > 0
            && row.y >= port.y - 0.5 && row.y + row.height <= port.y + port.height + 0.5);
        };
        await app.waitFor(scroll);
        await focusWithTab();
        inside(first, inside(scroll));
        expect(fullyVisible(last)).toBe(false);
        await app.keyboard.press("end");
        await app.waitUntil(() => fullyVisible(last) && !fullyVisible(first));
        await app.wait(settleMs);
        inside(last, inside(scroll));
        expect(fullyVisible(first)).toBe(false);
        expect(app.shows(keyboardFocused)).toBe(true);
        await app.screenshot(fixture.output);
        await app.keyboard.press("home");
        await app.waitUntil(() => fullyVisible(first) && !fullyVisible(last));
        inside(first, inside(scroll));
        return;
      }

      if (standaloneMenubar) {
        const bar = `${root} >> role:menubar[Application menu]`;
        const file = `${bar} >> role:menuitem[File]`;
        const menu = "role:menu";
        const first = `${menu} >> role:menuitem[New Tab]`;
        const disabled = `${menu} >> role:menuitem[New Incognito Window]`;
        const print = `${menu} >> role:menuitem[Print...]`;
        const result = `${root} >> text:Selected in this preview: Print...`;
        await app.waitFor(file);
        if (!touchMenubar) await focusWithTab();
        expect(app.shows(menu)).toBe(false);
        if (touchMenubar) {
          expect(app.accessibility(file)?.expanded).toBe(false);
          await app.press(file);
        } else {
          await app.keyboard.press("down");
        }
        await app.waitFor(first);
        await app.wait(settleMs);
        if (touchMenubar) expect(app.accessibility(file)?.expanded).toBe(true);
        inside(file, inside(bar));
        const popup = inside(menu);
        for (const item of [first, `${menu} >> role:menuitem[New Window]`, disabled,
          `${menu} >> role:menuitem[Share]`, print]) inside(item, popup);
        expect(app.enabled(disabled)).toBe(false);
        await app.screenshot(fixture.output);
        if (touchMenubar) {
          await app.press(print);
          await app.waitFor(menu, { state: "gone" });
          await app.waitFor(result);
          expect(app.accessibility(file)?.expanded).toBe(false);
          return;
        }
        await app.keyboard.press("escape");
        await app.waitFor(menu, { state: "gone" });
        await app.waitFor(keyboardFocused);
        expect(app.shows(result)).toBe(false);
        await app.keyboard.press("down");
        await app.waitFor(print);
        await app.press(print);
        await app.waitFor(menu, { state: "gone" });
        await app.waitFor(result);
        return;
      }

      if (standaloneToast) {
        const trigger = `${root} >> role:button[Show Toast]`;
        const card = "id:toast-card";
        const title = `${card} >> text:Event created`;
        const description = `${card} >> text:Sunday, December 3 at 9:00 AM`;
        const undo = `${card} >> role:button[Undo]`;
        const close = `${card} >> role:button[Close toast]`;
        await app.waitFor(trigger);
        expect(app.shows(card)).toBe(false);
        await app.press(trigger);
        // The standalone app uses reduced motion and an explicit clock.
        // Bound arrival and dismissal below the demo's five-second timeout.
        await app.waitFor(title, { timeout: 1000 });
        const toast = inside(card);
        for (const item of [title, description, undo, close]) inside(item, toast);
        await app.screenshot(fixture.output);
        await app.press(undo);
        await app.waitFor(card, { state: "gone", timeout: 1000 });
        return;
      }

      if (standaloneAlertDialog) {
        const trigger = `${root} >> role:button[Show Dialog]`;
        const panel = "id:alert-dialog-panel";
        const ios = fixture.platform === "ios";
        const header = ios ? `${panel} >> id:alert-dialog-header-scroll` : panel;
        const title = `${header} >> text:Are you absolutely sure?`;
        const description = `${header} >> text:This action cannot be undone. This will permanently delete your account from our servers.`;
        const cancel = `${panel} >> role:button[Cancel]`;
        const confirm = `${panel} >> role:button[Continue]`;
        const result = `${root} >> text:Confirmed in this preview.`;
        await app.waitFor(trigger);
        inside(trigger);
        expect(app.shows(panel)).toBe(false);
        await app.press(trigger);
        await app.waitFor(title);
        await app.wait(settleMs);
        const modal = inside(panel);
        if (ios) {
          const scroll = inside(header, modal);
          const titleBounds = insideLayout(title, [modal, scroll], true);
          const descriptionBounds = insideLayout(description, [modal, scroll], true);
          console.log(`Standalone Alert Dialog header geometry ${JSON.stringify({
            frame: fixture.output.split("/").slice(-2).join("/"), theme: fixture.theme,
            viewport, modal, scroll, title: titleBounds, description: descriptionBounds,
          })}`);
        } else {
          for (const selector of [title, description]) inside(selector, modal);
        }
        for (const selector of [cancel, confirm]) inside(selector, modal);
        await app.screenshot(fixture.output);

        // Enter on a freshly opened modal proves the safer Cancel button took keyboard focus.
        if (fixture.mobile) await app.press(cancel);
        else await app.keyboard.press("enter");
        await app.waitFor(panel, { state: "gone" });
        expect(app.shows(result)).toBe(false);
        if (fixture.mobile) {
          await app.press(trigger);
        } else {
          // Reopen by Enter without Tab to prove dismissal restored trigger focus.
          await app.keyboard.press("enter");
          await app.waitFor(title);
          await app.keyboard.press("escape");
          await app.waitFor(panel, { state: "gone" });
          expect(app.shows(result)).toBe(false);
          await app.keyboard.press("enter");
        }
        await app.waitFor(title);
        await app.press(confirm);
        await app.waitFor(panel, { state: "gone" });
        await app.waitFor(result);
        return;
      }

      if (touchContextMenu) {
        const trigger = `${root} >> id:context-menu-basic`;
        const menu = "role:menu";
        const back = `${menu} >> role:menuitem[Back]`;
        const forward = `${menu} >> role:menuitem[Forward]`;
        await app.waitFor(trigger);
        inside(`${trigger} >> text:Long press here`, inside(trigger));
        expect(app.shows(menu)).toBe(false);
        // This performs a native held finger and advances the app timer while held.
        await app.longPress(trigger);
        await app.waitFor(back);
        await app.wait(settleMs);
        const popup = inside(menu);
        for (const item of [back, forward, `${menu} >> role:menuitem[Reload]`]) inside(item, popup);
        expect(app.enabled(forward)).toBe(false);
        await app.screenshot(fixture.output);
        await app.press(back);
        await app.waitFor(menu, { state: "gone" });
        await app.waitFor(`${root} >> text:Selected in this preview: Back`);
        return;
      }

      if (standaloneContextMenu) {
        const trigger = `${root} >> id:context-menu-demo`;
        const focused = `${root} >> id:context-menu-trigger-focused`;
        const parked = `${root} >> id:context-menu-parking-focused`;
        const menu = "role:menu";
        const back = "role:menuitem[Back]";
        const forward = "role:menuitem[Forward]";
        const tools = "role:menuitem[More Tools]";
        const save = "role:menuitem[Save Page...]";
        const result = `${root} >> text:Selected in this preview: Save Page...`;
        await app.waitFor(trigger);
        inside(trigger);
        expect(app.shows(back)).toBe(false);
        await app.rightClick(trigger);
        await app.waitFor(tools);
        await app.wait(settleMs);
        expect(app.enabled(forward)).toBe(false);
        const popup = inside(menu);
        for (const selector of [back, forward, "role:menuitem[Reload]", tools,
          "role:menuitemcheckbox[Show Bookmarks]", "role:menuitemcheckbox[Show Full URLs]", "text:People",
          "role:menuitemradio[Pedro Duarte]", "role:menuitemradio[Colm Tuite]"]) {
          inside(selector, popup);
        }
        await app.screenshot(fixture.output);

        await app.keyboard.press("escape");
        await app.waitFor(menu, { state: "gone" });
        expect(app.shows(result)).toBe(false);
        // A pointer-opened menu need not move keyboard focus. Establish it
        // by Tab before testing the keyboard-opened menu's focus restoration.
        if (app.shows(focused)) {
          await app.keyboard.press("shift+tab");
          await app.waitFor(parked);
        } else if (!app.shows(parked)) {
          await app.keyboard.press("tab");
          await app.waitFor(parked);
        }
        await app.keyboard.press("tab");
        await app.waitFor(focused);
        await app.keyboard.press("shift+f10");
        await app.waitFor(tools);
        await app.keyboard.press("escape");
        await app.waitFor(menu, { state: "gone" });
        await app.waitFor(focused);
        expect(app.shows(result)).toBe(false);
        await app.keyboard.press("shift+f10");
        await app.waitFor(tools);
        await app.press(tools);
        await app.waitFor(save);
        inside(save);
        await app.press(save);
        await app.waitFor(menu, { state: "gone" });
        await app.waitFor(result);
        return;
      }

      const trigger = `${root} >> role:button[Hover Here]`;
      const focused = `${root} >> id:hover-card-trigger-focused`;
      const away = `${root} >> id:hover-card-away`;
      const panel = "id:hover-card-panel";
      const title = `${panel} >> text:@nextjs`;
      await app.waitFor(trigger);
      if (touchHoverCard) {
        expect(app.accessibility(trigger)?.expanded).toBe(false);
        expect(app.shows(panel)).toBe(false);
        await app.press(trigger);
      } else {
        await app.hover(away);
        if (app.shows(focused)) {
          await app.keyboard.press("shift+tab");
          await app.waitFor(focused, { state: "gone" });
        }
        await app.waitFor(panel, { state: "gone" });
        await app.hover(trigger);
      }
      await app.waitFor(title);
      await app.wait(settleMs);
      if (touchHoverCard) expect(app.accessibility(trigger)?.expanded).toBe(true);
      else expect(app.shows(focused)).toBe(false);
      inside(trigger);
      const card = inside(panel);
      inside(title, card);
      inside(`${panel} >> text:The React Framework – created and maintained by @vercel.`, card);
      inside(`${panel} >> text:Joined December 2021`, card);
      await app.screenshot(fixture.output);
      if (touchHoverCard) {
        await app.press(trigger);
        await app.waitFor(panel, { state: "gone" });
        expect(app.accessibility(trigger)?.expanded).toBe(false);
        return;
      }

      await app.hover(panel);
      await app.wait(settleMs);
      expect(app.shows(title)).toBe(true);
      await app.hover(away);
      await app.waitFor(panel, { state: "gone" });
      expect(app.shows(focused)).toBe(false);
      return;
    }
    if (standaloneTooltip) {
      const root = `id:visual-overlay-tooltip-${fixture.theme}`;
      const trigger = `${root} >> role:button[Hover]`;
      const focused = `${root} >> id:tooltip-trigger-focused`;
      const away = `${root} >> id:tooltip-away`;
      const parked = `${root} >> id:tooltip-away-focused`;
      const content = "id:tooltip-content";
      const message = `${content} >> text:Add to library`;
      await app.waitFor(trigger);
      await app.hover(app.shows(parked) ? parked : away);
      // A desktop host may focus the trigger at startup. Move that focus
      // off the trigger before testing that a new Tab or hover opens it.
      if (app.shows(focused)) {
        await app.keyboard.press("shift+tab");
        await app.waitFor(parked);
      }
      await app.waitFor(content, { state: "gone" });
      if (keyboardTooltip) {
        if (!app.shows(parked)) {
          await app.keyboard.press("tab");
          await app.waitFor(parked);
        }
        await app.keyboard.press("tab");
        await app.waitFor(focused);
      } else {
        await app.hover(trigger);
      }
      await app.waitFor(message);
      await app.wait(settleMs);
      expect(app.shows(focused)).toBe(keyboardTooltip);
      const viewport = app.layout(root);
      if (!viewport || viewport.hidden || viewport.clipped
        || Math.abs(viewport.width - formCanvas.width) > 0.5 || Math.abs(viewport.height - formCanvas.height) > 0.5) {
        throw new Error(`Expected the full 384×480 Tooltip fixture client area: ${JSON.stringify(viewport)}`);
      }
      for (const selector of [trigger, content, message, "id:tooltip-arrow"]) {
        const bounds = app.layout(selector);
        if (!bounds || bounds.hidden || bounds.clipped || bounds.width <= 0 || bounds.height <= 0
          || bounds.x < viewport.x - 0.5 || bounds.y < viewport.y - 0.5
          || bounds.x + bounds.width > viewport.x + viewport.width + 0.5
          || bounds.y + bounds.height > viewport.y + viewport.height + 0.5) {
          throw new Error(`Expected ${selector} fully visible in the Tooltip fixture: ${JSON.stringify({ bounds, viewport })}`);
        }
      }
      await app.screenshot(fixture.output);

      if (keyboardTooltip) {
        await app.keyboard.press("escape");
      } else {
        await app.hover(app.shows(parked) ? parked : away);
      }
      await app.waitFor(content, { state: "gone" });
      await app.wait(settleMs);
      expect(app.shows(content)).toBe(false);
      expect(app.shows(focused)).toBe(keyboardTooltip);
      return;
    }
    if (formState) {
      const root = `id:form-states-${fixture.theme}`;
      const fieldLabel = invalidTextarea ? "Message" : "Text";
      const linuxNeutral = `${root} >> id:input-field-neutral >> label:${fieldLabel}`;
      const linuxFocused = `${root} >> id:input-field-focused >> label:${fieldLabel}`;
      const linuxParking = `${root} >> id:input-parking-focused`;
      let parkedAtStartup = false;
      if (linuxBasicInput || linuxTextarea) {
        const control = `${root} >> label:${fieldLabel}`;
        try {
          await app.waitFor(control);
          await app.wait(settleMs);
          const initiallyFocused = Boolean(app.layout(linuxFocused));
          const initiallyNeutral = Boolean(app.layout(linuxNeutral));
          console.log(`Linux ${fixture.state} startup: focused=${initiallyFocused}, neutral=${initiallyNeutral}`);
          if (initiallyFocused === initiallyNeutral) throw new Error("Expected one initial Linux Input focus state");
          if (initiallyFocused) await diagnosticFrame("startup-focused");
          if (initiallyNeutral && showInputFocus && !app.layout(linuxParking)) {
            await app.keyboard.press("tab");
            await app.waitUntil(() => Boolean(app.layout(linuxParking) || app.layout(linuxFocused)));
          }
          if (initiallyFocused || showInputFocus) {
            if (app.layout(linuxFocused)) await app.keyboard.press("shift+tab");
            await app.waitFor(linuxParking);
            await app.waitFor(linuxNeutral);
            parkedAtStartup = true;
          }
        } catch (error) {
          await diagnosticFrame("startup-unverified");
          throw error;
        }
      }
      if (invalidTextarea && !linuxTextarea) {
        await app.waitUntil(() => Boolean(app.layout(root) || app.layout(`${root}-focused`)));
        if (app.layout(`${root}-focused`)) {
          await diagnosticFrame("textarea-startup-focused");
          throw new Error("Expected the invalid Textarea to start without focus");
        }
      }
      await app.waitFor(root);
      const viewport = app.layout(root);
      if (!viewport || viewport.hidden || viewport.clipped) throw new Error("Cannot locate the form fixture viewport");
      if (!fixture.mobile && (Math.abs(viewport.width - formCanvas.width) > 0.5
        || Math.abs(viewport.height - formCanvas.height) > 0.5)) {
        throw new Error(`Expected a 384×480 form fixture client area: ${JSON.stringify(viewport)}`);
      }
      const assertVisible = (
        selector: string,
        captureViewport = viewport,
        roundingEnvelope?: typeof viewport,
        awaitClipProof = false,
      ) => {
        const bounds = app.layout(selector);
        // Exact f32 corner reconstruction can flag containment as clipping.
        // An ambiguous Android frame still requires the native clip trace before review.
        const rounding = bounds?.clipped
          && (hasF32IntersectionRounding(bounds.x, bounds.width) || hasF32IntersectionRounding(bounds.y, bounds.height))
          && (awaitClipProof || (roundingEnvelope
            && bounds.x >= roundingEnvelope.x && bounds.y >= roundingEnvelope.y
            && Math.fround(bounds.x + bounds.width) <= Math.fround(roundingEnvelope.x + roundingEnvelope.width)
            && Math.fround(bounds.y + bounds.height) <= Math.fround(roundingEnvelope.y + roundingEnvelope.height)));
        if (!bounds || bounds.hidden || (bounds.clipped && !rounding) || bounds.width <= 0 || bounds.height <= 0
          || bounds.x < captureViewport.x - 0.5 || bounds.y < captureViewport.y - 0.5
          || bounds.x + bounds.width > captureViewport.x + captureViewport.width + 0.5
          || bounds.y + bounds.height > captureViewport.y + captureViewport.height + 0.5) {
          throw new Error(`Expected ${selector} fully inside the form fixture: ${JSON.stringify({ bounds, viewport: captureViewport })}`);
        }
        return bounds;
      };
      const screenshot = async (...selectors: string[]) => {
        await app.wait(settleMs);
        // Opening the mobile keyboard can move or resize the form viewport.
        const captureViewport = searchInputState ? app.layout(root) : viewport;
        if (!captureViewport || captureViewport.hidden || captureViewport.clipped
          || captureViewport.width <= 0 || captureViewport.height <= 0) {
          throw new Error(`Cannot locate the form fixture viewport at capture: ${JSON.stringify(captureViewport)}`);
        }
        for (const selector of selectors) assertVisible(selector, captureViewport);
        await app.screenshot(fixture.output);
      };
      const editableField = (label: string) => {
        const labelled = `${root} >> label:${label}`;
        // The Search button and Command listbox share labels with the native inputs.
        const fields = Array.from({ length: app.count(labelled) }, (_, index) => `${labelled} >> nth=${index}`)
          .filter((candidate) => app.value(candidate) !== null);
        if (fields.length !== 1) {
          throw new Error(`Expected one input named "${label}" in the form fixture, found ${fields.length}`);
        }
        return fields[0];
      };
      if (fixture.state === "input-group-search-submitted") {
        const button = `${root} >> role:button[Search]`;
        const result = `${root} >> text:Search preview · 4189`;
        const focusScope = `${root} >> id:search-preview-focus-scope`;
        const dismiss = `${root} >> id:search-dismiss-keyboard`;
        const focusLabel = () => app.accessibility(focusScope)?.label;
        const dismissal = () => app.accessibility(dismiss)?.label;
        const searchEvidence = (phase: string) => {
          console.log(`Standalone iOS Search dismissal ${JSON.stringify({
            frame: fixture.output.split("/").slice(-2).join("/"), phase,
            focus: focusLabel(), dismiss: dismissal(), target: app.layout(dismiss),
          })}`);
        };
        try {
          await app.waitFor(button);
          const input = editableField("Search");
          expect(app.value(input)).toBe("");
          await app.type(input, "4189");
          await app.waitUntil(() => app.value(input) === "4189");
          if (iosSearch) await app.waitUntil(() => focusLabel() === "Search preview focused");
          expect(app.shows(result)).toBe(false);
          if (fixture.mobile) await app.press(button);
          else await app.submit(input);
          await app.waitFor(result);
          if (iosSearch) {
            const scene = app.layout(root);
            if (!scene || scene.hidden || scene.clipped || scene.x !== 0 || scene.y !== 0
              || ![scene.width, scene.height].every(Number.isFinite) || scene.width <= 0 || scene.height <= 0) {
              throw new Error(`Invalid iOS Search fixture viewport: ${JSON.stringify(scene)}`);
            }
            await app.waitFor(dismiss);
            const target = assertVisible(dismiss, scene);
            const preview = assertVisible(focusScope, scene);
            if (![target.x, target.y, target.width, target.height, preview.y].every(Number.isFinite)
              || target.x < 20 || target.y < 64 || target.x + target.width > scene.width - 20
              || target.y + target.height > preview.y) {
              throw new Error(`iOS Search dismissal target is outside the safe blank area: ${JSON.stringify({ scene, target, preview })}`);
            }
            expect(focusLabel()).toBe("Search preview focused");
            expect(dismissal()?.startsWith("Search dismiss requests 0, keyboard height ")).toBe(true);
            searchEvidence("before");
            await app.press(dismiss);
            await app.waitUntil(() => dismissal()?.startsWith("Search dismiss requests 1, keyboard height ") ?? false);
            await app.waitUntil(() => focusLabel() === "Search preview unfocused"
              && dismissal() === "Search dismiss requests 1, keyboard height 0");
            searchEvidence("after");
          }
          await screenshot(input, button, result);
          if (iosSearch) {
            expect(focusLabel()).toBe("Search preview unfocused");
            expect(dismissal()).toBe("Search dismiss requests 1, keyboard height 0");
          }
          expect(app.value(input)).toBe("4189");
          expect(app.shows(result)).toBe(true);
        } catch (error) {
          if (iosSearch) {
            try {
              searchEvidence("failed");
            } catch (probeError) {
              console.log(`iOS Search dismissal receipt unavailable: ${String(probeError)}`);
            }
            await diagnosticFrame("search-ios-dismissal-failed");
          }
          throw error;
        }
        return;
      }
      if (fixture.state === "input-otp-controlled-edited") {
        const group = `${root} >> id:input-otp`;
        const input = `${group} >> label:Controlled verification code`;
        const entered = `${root} >> text:You entered: 1234`;
        const edited = `${root} >> text:You entered: 123`;
        await app.waitFor(input);
        expect(app.value(input)).toBe("");
        await app.type(input, "1234");
        await app.waitUntil(() => app.value(input) === "1234");
        await app.waitFor(entered);
        await app.keyboard.press("backspace");
        await app.waitUntil(() => app.value(input) === "123");
        await app.waitFor(entered, { state: "gone" });
        await app.waitFor(edited);
        await screenshot(group, edited);
        expect(app.value(input)).toBe("123");
        expect(app.shows(edited)).toBe(true);
        return;
      }
      if (fixture.state === "combobox-filtered") {
        const input = `${root} >> role:combobox[Framework]`;
        const list = "role:listbox";
        const result = `${list} >> role:option[Nuxt.js]`;
        await app.waitFor(input);
        expect(app.value(input)).toBe("");
        // The initial capital is the same on desktop and the mobile text keyboards.
        await app.type(input, "Nu");
        await app.waitUntil(() => app.accessibility(input)?.expanded === true);
        await app.waitFor(result);
        const assertFiltered = () => {
          expect(app.value(input)).toBe("Nu");
          expect(app.count(`${list} >> role:option`)).toBe(1);
          expect(app.enabled(result)).toBe(true);
        };
        assertFiltered();
        if (androidComboboxClipProof) {
          await app.wait(settleMs);
          const phase = fixture.output.split("/").at(-2);
          if (phase !== "actual" && phase !== "repeat") throw new Error("Unknown Combobox capture phase");
          const frame = { case: fixture.name, output: fixture.output, phase, theme: fixture.theme,
            original: fixture.output };
          const selectors = { viewport: root, input, list, option: result, text: `${result} >> text:Nuxt.js` };
          const regions = Object.fromEntries(Object.entries(selectors).map(([name, selector]) => {
            const box = app.layout(selector);
            if (!box || box.hidden || ![box.x, box.y, box.width, box.height].every(Number.isFinite)
              || box.width <= 0 || box.height <= 0) {
              throw new Error(`Cannot read Android Combobox ${name}: ${JSON.stringify(box)}`);
            }
            return [name, box];
          }));
          // The report independently verifies every clipping ancestor of the original frame.
          console.log(`Android Combobox trace before frame ${JSON.stringify({ ...frame, regions })}`);
          // The Android editor blinks on its own clock. Retain complete raw
          // frames and bind each to this unchanged mount and the subsequent tap.
          const samples: string[] = [];
          for (const delay of [0, 113, 149, 173, 211]) {
            if (delay) await new Promise<void>((resolve) => setTimeout(resolve, delay));
            assertFiltered();
            const file = fixture.output.replace(/\.png$/, `-caret-${samples.length}.png`);
            const bytes = await app.screenshot(file);
            samples.push(crypto.createHash("sha256").update(bytes).digest("hex"));
          }
          console.log(`Android Combobox trace saved frame ${JSON.stringify({ ...frame, samples })}`);
          assertFiltered();
          await app.press(result);
          await app.waitFor(list, { state: "gone" });
          await app.waitUntil(() => app.accessibility(input)?.expanded === false && app.value(input) === "Nuxt.js");
          console.log(`Android Combobox trace selected ${JSON.stringify({
            ...frame, value: app.value(input), expanded: app.accessibility(input)?.expanded,
          })}`);
          return;
        }
        const assertSelected = async () => {
          await app.waitFor(list, { state: "gone" });
          await app.waitUntil(() => app.accessibility(input)?.expanded === false);
          await app.waitUntil(() => app.value(input) === "Nuxt.js");
        };
        if (iosCombobox) {
          const optionText = `${result} >> text:Nuxt.js`;
          const readKeyboardHeight = () => JSON.parse(app.accessibility(root)?.label ?? "null")?.keyboardFrame?.height;
          const recordTap = (stage: "before" | "after" | "selected" | "failed") => {
            const state = app.accessibility(input);
            const environment = app.accessibility(root)?.label;
            console.log(`iOS Combobox option text tap ${JSON.stringify({
              stage, frame: fixture.output.split("/").slice(-2).join("/"),
              environment: environment ? JSON.parse(environment) : null,
              viewport: app.layout(root), input: app.layout(input), list: app.layout(list),
              option: app.layout(result), text: app.layout(optionText),
              rawValue: app.value(input), selectedValue: state?.value ?? null,
              expanded: state?.expanded, noItems: app.shows("text:No items found."),
            })}`);
          };
          try {
            // The input can already contain "Nu" while UIKit still reports
            // a hidden keyboard. Wait for its frame before settling the sheet.
            await app.waitUntil(() => readKeyboardHeight() > 0, { timeout: 5000 });
            await app.wait(settleMs);
            assertFiltered();
            const scene = app.layout(root);
            if (!scene || scene.hidden || scene.clipped
              || ![scene.x, scene.y, scene.width, scene.height].every(Number.isFinite)
              || scene.width <= 0 || scene.height <= 0) {
              throw new Error(`Invalid iOS Combobox viewport for option tap: ${JSON.stringify(scene)}`);
            }
            const anchor = assertVisible(input, scene);
            const menu = assertVisible(list, scene);
            const option = assertVisible(result, menu);
            const title = assertVisible(optionText, option);
            if ([anchor, menu, option, title].some(({ x, y, width, height }) =>
              ![x, y, width, height].every(Number.isFinite))
              || [scene, menu].some((bounds) => option.x < bounds.x || option.y < bounds.y
                || option.x + option.width > bounds.x + bounds.width || option.y + option.height > bounds.y + bounds.height)
              || title.x < option.x || title.y < option.y
              || title.x + title.width > option.x + option.width || title.y + title.height > option.y + option.height) {
              throw new Error(`iOS Combobox option or text is not fully contained: ${JSON.stringify({ anchor, option, title, menu, scene })}`);
            }
            const keyboardHeight = readKeyboardHeight();
            const keyboardTop = scene.y + scene.height - keyboardHeight;
            if (!Number.isFinite(keyboardHeight) || keyboardHeight <= 0 || keyboardHeight >= scene.height
              || menu.y + menu.height > keyboardTop - 8) {
              throw new Error(`iOS Combobox list overlaps the software keyboard: ${JSON.stringify({ menu, keyboardHeight, keyboardTop })}`);
            }
            // UIKit's caret blinks independently of the settled component.
            // Keep the full native samples and compare one fully visible phase.
            for (const [index, delay] of iosComboboxCaretDelays.entries()) {
              if (delay > 0) await new Promise<void>((resolve) => setTimeout(resolve, delay));
              assertFiltered();
              await app.screenshot(fixture.output.replace(/\.png$/, `-caret-${index}.png`));
            }
            assertFiltered();
            expect(app.accessibility(input)?.value ?? null).toBe(null);
            recordTap("before");
            // The native driver uses the displayed text's UIKit bounds within its pressable row.
            await app.press(optionText);
            recordTap("after");
            await app.waitUntil(() => app.accessibility(input)?.value === "Nuxt.js");
            await assertSelected();
            expect(app.accessibility(input)?.value).toBe("Nuxt.js");
            recordTap("selected");
          } catch (error) {
            try {
              recordTap("failed");
            } catch (traceError) {
              console.warn(`iOS Combobox failure receipt unavailable: ${String(traceError)}`);
            }
            await diagnosticFrame("ios-combobox-text-tap-failed");
            throw error;
          }
          return;
        }
        await screenshot(input, list, result);
        assertFiltered();
        if (fixture.mobile) await app.press(result);
        else await app.keyboard.press("enter");
        await assertSelected();
        return;
      }
      if (fixture.state === "command-filtered" || touchCommand) {
        const query = touchCommand ? "Calendar" : "smile";
        const list = `${root} >> role:listbox[Command search]`;
        const disabled = `${list} >> role:option[Calculator]`;
        const result = `${list} >> role:option[${touchCommand ? "Calendar" : "Search Emoji"}]`;
        const selected = `${root} >> text:Selected: ${touchCommand ? "calendar" : "emoji"}`;
        await app.waitFor(disabled);
        expect(app.enabled(disabled)).toBe(false);
        expect(app.shows(selected)).toBe(false);
        const input = editableField("Command search");
        await app.type(input, query);
        await app.waitFor(result);
        if (touchCommand) await app.waitUntil(() => app.count(`${list} >> role:option`) === 1);
        const assertFiltered = () => {
          expect(app.value(input)).toBe(query);
          expect(app.count(`${list} >> role:option`)).toBe(1);
          expect(app.enabled(result)).toBe(true);
        };
        assertFiltered();
        const dismiss = `${root} >> id:command-touch-dismiss-keyboard`;
        const keyboard = () => app.accessibility(dismiss)?.label;
        const keyboardHidden = "Command keyboard unfocused, height 0, dismissals 1";
        if (touchCommand) {
          const keyboardFocused = /^Command keyboard focused, height [0-9]+(?:\.[0-9]+)?, dismissals 0$/;
          await app.waitUntil(() => keyboardFocused.test(keyboard() ?? ""));
          const scene = app.layout(root);
          if (!scene || scene.hidden || scene.clipped || scene.width <= 0 || scene.height <= 0) {
            throw new Error(`Invalid mobile Command fixture viewport: ${JSON.stringify(scene)}`);
          }
          const target = assertVisible(dismiss, scene);
          const palette = assertVisible(`${root} >> id:command-touch-palette`, scene);
          if (![target.x, target.y, target.width, target.height, palette.y].every(Number.isFinite)
            || target.x < scene.x + 20 || target.y < scene.y + 64
            || target.x + target.width > scene.x + scene.width - 20 || target.y + target.height > palette.y) {
            throw new Error(`Invalid mobile Command keyboard dismissal target: ${JSON.stringify({ scene, target, palette })}`);
          }
          await app.press(dismiss);
          await app.waitUntil(() => keyboard() === keyboardHidden);
          assertFiltered();
        }
        await screenshot(input, list, result);
        assertFiltered();
        if (touchCommand) {
          expect(keyboard()).toBe(keyboardHidden);
          expect(app.shows(selected)).toBe(false);
          await app.press(result);
        } else {
          await app.keyboard.press("enter");
        }
        await app.waitFor(selected);
        return;
      }
      if (fixture.state === "collapsible-open") {
        const trigger = `${root} >> role:button[Toggle details]`;
        const clippingEnvelope = fixture.platform === "android" ? `${root} >> id:collapsible-order-details` : undefined;
        const detailText = ["100 Market St, San Francisco", "2x Studio Headphones"];
        const details = detailText.map((text) => `${clippingEnvelope ?? root} >> text:${text}`);
        await app.waitFor(trigger);
        const assertExpanded = async (expanded: boolean) => {
          await app.waitUntil(() => app.accessibility(trigger)?.expanded === expanded);
          for (const detail of details) {
            if (expanded) await app.waitFor(detail);
            else await app.waitFor(detail, { state: "gone" });
          }
        };
        await assertExpanded(false);
        await app.press(trigger);
        await assertExpanded(true);
        const titles = ["Shipping address", "Items"];
        const titleSelector = (title: string) =>
          `${androidCollapsibleClipProof ? clippingEnvelope : root} >> text:${title}`;
        await app.wait(settleMs);
        const measuredViewport = assertVisible(root);
        const measuredTrigger = assertVisible(trigger);
        const envelope = clippingEnvelope ? assertVisible(clippingEnvelope, viewport, undefined, androidCollapsibleClipProof) : undefined;
        const detailBounds = Object.fromEntries(details.map((detail, index) =>
          [detailText[index], assertVisible(detail, viewport, envelope, androidCollapsibleClipProof)]));
        const titleBounds = Object.fromEntries(titles.map((title) =>
          [title, assertVisible(titleSelector(title), viewport, undefined, androidCollapsibleClipProof)]));
        console.log(`Standalone Collapsible title geometry ${JSON.stringify({
          frame: fixture.output.split("/").slice(-2).join("/"), theme: fixture.theme,
          viewport: measuredViewport, titles: titleBounds,
        })}`);
        const frame = { case: fixture.name, theme: fixture.theme, output: fixture.output,
          phase: fixture.output.split("/").at(-2) };
        if (androidCollapsibleClipProof) {
          if (!envelope) throw new Error("Missing Android Collapsible content envelope");
          console.log(`Android Collapsible source frame before ${JSON.stringify({
            ...frame, regions: { viewport: measuredViewport, trigger: measuredTrigger, content: envelope,
              ...detailBounds, ...titleBounds },
          })}`);
        }
        await app.screenshot(fixture.output);
        if (androidCollapsibleClipProof) console.log(`Android Collapsible source frame saved ${JSON.stringify(frame)}`);
        await assertExpanded(true);
        await app.press(trigger);
        await assertExpanded(false);
        return;
      }
      if (fixture.state === "toggle-group-bold") {
        const group = `${root} >> id:toggle-group`;
        const items = ["Toggle bold", "Toggle italic", "Toggle strikethrough"]
          .map((label) => `${group} >> role:button[${label}]`);
        await app.waitFor(group);
        expect(app.accessibility(group)?.role).toBe("toolbar");
        for (const item of items) await app.waitFor(item);
        const toggleReceipt = (phase: string, expected: boolean, failedItem?: string) => {
          if (fixture.platform !== "android") return;
          const frame = fixture.output.split("/").slice(-2).join("/");
          try {
            console.log(`Standalone Toggle Group interaction ${JSON.stringify({
              frame, phase, failedItem,
              items: items.map((item, index) => ({
                item, expected: expected && index === 0 ? "true" : "false",
                pressed: app.accessibility(item)?.pressed ?? null, bounds: app.layout(item),
              })),
            })}`);
          } catch (error) {
            console.log(`Standalone Toggle Group receipt unavailable ${JSON.stringify({
              frame, phase, failedItem, error: String(error),
            })}`);
          }
        };
        const assertBold = async (phase: string, pressed: boolean) => {
          for (const [index, item] of items.entries()) {
            const expected = pressed && index === 0 ? "true" : "false";
            try {
              await app.waitUntil(() => app.accessibility(item)?.pressed === expected);
            } catch (error) {
              toggleReceipt(phase, pressed, item);
              throw error;
            }
          }
          toggleReceipt(phase, pressed);
        };
        await assertBold("before-first-press", false);
        await app.press(items[0]);
        toggleReceipt("first-press-returned", true);
        await assertBold("before-screenshot", true);
        await screenshot(group, ...items);
        await assertBold("before-second-press", true);
        await app.press(items[0]);
        toggleReceipt("second-press-returned", false);
        await assertBold("after-second-press", false);
        return;
      }
      if (fixture.state === "progress-label") {
        const progress = `${root} >> role:progressbar[Upload progress]`;
        const track = `${root} >> id:progress-track`;
        const indicator = `${track} >> id:progress-indicator`;
        await app.waitFor(progress);
        await app.waitFor(indicator);
        expect(app.accessibility(progress)?.value).toBe("56%");
        const rail = assertVisible(track);
        const fill = app.layout(indicator);
        // Reduced motion sets the layout width. Ordinary animation scales a full-width view.
        const rounding = fixture.platform === "android" && fill?.clipped
          && (hasF32IntersectionRounding(fill.x, fill.width) || hasF32IntersectionRounding(fill.y, fill.height));
        if (!fill || fill.hidden || (fill.clipped && !rounding) || fill.width <= 0 || fill.height <= 0
          || ![fill.x, fill.y, fill.width, fill.height].every(Number.isFinite)
          || fill.x < rail.x || fill.y < rail.y
          || fill.x - rail.x > 0.5 || fill.y - rail.y > 0.5
          || Math.fround(fill.x + fill.width) > Math.fround(rail.x + rail.width)
          || Math.fround(fill.y + fill.height) > Math.fround(rail.y + rail.height)
          || Math.abs(fill.height - rail.height) > 0.5
          || Math.abs(fill.width - rail.width * 0.56) > 0.5) {
          throw new Error(`Expected the reduced-motion Progress fill at 56%: ${JSON.stringify({ rail, fill })}`);
        }
        console.log(`Standalone Progress geometry ${JSON.stringify({ theme: fixture.theme, viewport, rail, fill })}`);
        await screenshot(progress, track);
        expect(app.accessibility(progress)?.value).toBe("56%");
        return;
      }
      if (mobileInputFocusRing) {
        const control = `${root} >> label:Text`;
        const focusRoot = `${root}-focused`;
        const focused = `${focusRoot} >> label:Text`;
        await app.waitFor(control);
        await app.wait(settleMs);
        if (app.layout(focusRoot)) throw new Error("Expected the mobile Input to start without focus");
        expect(app.value(control)).toBe("");
        const initial = assertVisible(control);
        const geometry = [viewport.x, viewport.y, initial.x - viewport.x, initial.y - viewport.y,
          initial.width, initial.height, viewport.width, viewport.height];
        const dimensions = geometry.map((point) => point.toFixed(4)).join("_");
        await app.screenshot(fixture.output.replace(/\.png$/, `-neutral_${dimensions}.png`));
        await app.keyboard.press("tab");
        await app.waitFor(focused);
        await app.wait(settleMs);
        const current = assertVisible(focused);
        const currentViewport = assertVisible(focusRoot);
        for (const key of ["x", "y", "width", "height"] as const) {
          if (Math.abs(initial[key] - current[key]) > 0.5 || Math.abs(viewport[key] - currentViewport[key]) > 0.5) {
            throw new Error("Expected the same mobile Input and viewport geometry after Tab");
          }
        }
        console.log(`Standalone mobile Input geometry ${JSON.stringify({
          theme: fixture.theme, viewport, initial, focusedViewport: currentViewport, focused: current,
        })}`);
        expect(app.value(focused)).toBe("");
        await app.screenshot(fixture.output);
        await new Promise((resolve) => setTimeout(resolve, 1200));
        expect(app.value(focused)).toBe("");
        await app.screenshot(fixture.output.replace(/\.png$/, "-held.png"));
        await app.keyboard.press("7");
        await app.waitUntil(() => app.value(focused) === "7");
        await app.screenshot(fixture.output.replace(/\.png$/, "-typed.png"));
        return;
      }
      if (basicInput) {
        const control = `${root} >> label:Text`;
        const neutral = linuxBasicInput ? linuxNeutral : control;
        const focusedInput = linuxBasicInput ? linuxFocused : `${root}-focused >> label:Text`;
        const active = () => app.window("main").state()?.focused === true;
        await app.waitFor(neutral);
        await app.wait(settleMs);
        if (showInputFocus) await app.waitUntil(active);
        if (app.layout(linuxBasicInput ? focusedInput : `${root}-focused`)) {
          if (linuxBasicInput) await diagnosticFrame("focus-before-capture");
          throw new Error(`Expected ${fixture.state} to start without focus`);
        }
        if (parkedAtStartup && !app.layout(linuxParking)) {
          await diagnosticFrame("parking-before-capture-unverified");
          throw new Error("Linux Input's parking view lost focus before capture");
        }
        const bounds = assertVisible(neutral);
        if (linuxBasicInput && (Math.abs(bounds.width - 320) > 0.5 || Math.abs(bounds.height - 32) > 0.5
          || Math.abs(bounds.x + bounds.width / 2 - viewport.x - viewport.width / 2) > 0.5
          || Math.abs(bounds.y + bounds.height / 2 - viewport.y - viewport.height / 2) > 0.5)) {
          await diagnosticFrame("input-layout-unverified");
          throw new Error(`Expected the unchanged centered 320×32 Basic Input: ${JSON.stringify(bounds)}`);
        }
        expect(app.enabled(control)).toBe(true);
        expect(app.value(control)).toBe("");
        if (showInputFocus) {
          const coordinates = [bounds.x, bounds.y, bounds.width, bounds.height].map(Math.round).join("_");
          await app.screenshot(fixture.output.replace(/\.png$/, `-neutral_${coordinates}.png`));
          await app.keyboard.press("tab");
          await app.waitFor(focusedInput);
          if (linuxBasicInput) expect(Boolean(app.layout(linuxParking))).toBe(false);
          if (fixture.platform === "windows") {
            // RichEdit's Tab selection can include its invisible final paragraph mark.
            expect(active()).toBe(true);
            expect(app.value(focusedInput)).toBe("");
            await app.screenshot(fixture.output.replace(/\.png$/, "-tab-selection.png"));
            await app.keyboard.press("home");
            expect(active()).toBe(true);
            assertVisible(focusedInput);
            expect(app.value(focusedInput)).toBe("");
          }
          // Windows can still blink independently of the system caret setting.
          // Keep both complete bursts for phase selection and drift checks.
          for (const phase of ["focus", "held"]) {
            await new Promise((resolve) => setTimeout(resolve, phase === "focus" ? 400 : 1200));
            const windows = fixture.platform === "windows";
            const delays = windows ? windowsInputCaretDelays : [0];
            for (const [index, delay] of delays.entries()) {
              if (delay) await new Promise<void>((resolve) => setTimeout(resolve, delay));
              expect(active()).toBe(true);
              expect(app.value(focusedInput)).toBe("");
              const suffix = windows ? `-${phase}-${index}` : phase === "focus" ? "" : "-held";
              await app.screenshot(fixture.output.replace(/\.png$/, `${suffix}.png`));
            }
          }
          await app.keyboard.press("7");
        } else {
          await app.screenshot(fixture.output);
          // A digit stays unchanged with iOS's initial capitalization.
          await app.type(control, "7");
        }
        await app.waitFor(focusedInput);
        await app.waitUntil(() => app.value(focusedInput) === "7");
        if (linuxBasicInput) expect(Boolean(app.layout(linuxParking))).toBe(false);
        if (showInputFocus) await app.screenshot(fixture.output.replace(/\.png$/, "-typed.png"));
        return;
      }
      if (fixture.state === "select-placeholder") {
        const trigger = "role:combobox[Fruit]";
        const list = "role:listbox";
        const control = `${root} >> ${trigger}`;
        await app.waitFor(control);
        await app.wait(settleMs);
        if (app.layout(`${root}-focused`)) throw new Error(`Expected ${fixture.state} to start without focus`);
        assertVisible(control);
        expect(app.enabled(control)).toBe(true);
        const accessible = app.accessibility(control);
        expect(accessible?.value).toBe("Select a fruit");
        expect(accessible?.expanded).toBe(false);
        expect(Boolean(app.layout(list))).toBe(false);
        await app.screenshot(fixture.output);
        if (fixture.mobile) {
          await app.press(control);
        } else {
          await app.keyboard.press("tab");
          await app.waitFor(`${root}-focused`);
          await app.keyboard.press("down");
        }
        const banana = `${list} >> role:option[Banana]`;
        await app.waitFor(banana);
        await app.press(banana);
        await app.waitFor(list, { state: "gone" });
        const selected = app.accessibility(trigger);
        expect(selected?.value).toBe("Banana");
        expect(selected?.expanded).toBe(false);
        return;
      }
      if (sliderState) {
        const thumb = `${root} >> id:slider-thumb`;
        const rail = `${root} >> id:slider-track`;
        const disabled = fixture.state === "slider-disabled";
        const keyboard = fixture.state === "slider-keyboard-value-changed";
        const initial = disabled ? 50 : 75;
        const target = disabled ? initial : keyboard ? 76 : 90;
        const diagnoseAndroidTouch = fixture.platform === "android" && fixture.state === "slider-touch-dragged";
        const geometry = () => {
          const track = assertVisible(rail);
          const handle = assertVisible(thumb);
          return { travel: track.width - handle.width, offset: handle.x - track.x };
        };
        let lastPosition: ReturnType<typeof geometry> | undefined;
        let initialPosition: ReturnType<typeof geometry> | undefined;
        let requestedDx: number | undefined;
        const matchesPosition = (value: number) => {
          const position = geometry();
          if (diagnoseAndroidTouch) lastPosition = position;
          const { travel, offset } = position;
          // NSH 0.7 exposes accessibilityValue.text, while Slider supplies a numeric now value.
          // Match the rendered thumb's position with a tolerance smaller than half a tick.
          return travel > 0 && Math.abs(offset - travel * value / 100) <= Math.min(0.75, travel / 250);
        };
        const waitForPosition = async (value: number, phase: "before-drag" | "after-drag") => {
          try {
            await app.waitUntil(() => matchesPosition(value));
          } catch (error) {
            if (!diagnoseAndroidTouch) throw error;
            const evidence = {
              expectedValue: value, initialPosition, lastPosition, requestedDx, viewport,
              control: app.layout(`${root} >> id:slider-control`), track: app.layout(rail),
              fill: app.layout(`${root} >> id:slider-fill`), thumb: app.layout(thumb),
            };
            // A diagnostic original cannot substitute for the named passing case PNG.
            await diagnosticFrame(`slider-${phase}-unverified`);
            throw new Error(`Android Slider ${phase}: ${JSON.stringify(evidence)}; ${String(error)}`);
          }
        };
        await app.waitFor(thumb);
        await app.waitFor(rail);
        expect(app.accessibility(thumb)?.role).toBe("adjustable");
        expect(app.accessibility(thumb)?.name).toBe(disabled ? "Disabled slider" : "Volume");
        expect(app.accessibility(thumb)?.disabled).toBe(disabled);
        expect(app.enabled(thumb)).toBe(!disabled);
        await waitForPosition(initial, "before-drag");
        initialPosition = lastPosition;
        if (keyboard) {
          await app.keyboard.press("tab");
          await app.keyboard.press("right");
        } else {
          // Drag sends physical input even when a disabled thumb refuses a normal press.
          requestedDx = Math.round(geometry().travel * 0.15);
          await app.drag(thumb, { x: requestedDx });
        }
        await waitForPosition(target, "after-drag");
        await screenshot(rail, thumb);
        expect(matchesPosition(target)).toBe(true);
        if (keyboard) {
          await app.keyboard.press("left");
          await app.waitUntil(() => matchesPosition(initial));
        }
        return;
      }
      if (fixture.state === "switch-on") {
        const control = `${root} >> role:switch[Airplane Mode]`;
        await app.waitFor(control);
        expect(app.accessibility(control)?.checked).toBe("false");
        await app.press(control);
        await app.waitUntil(() => app.accessibility(control)?.checked === "true");
        await screenshot(control, `${root} >> id:switch-label`);
        return;
      }
      if (fixture.state === "switch-focus") {
        const control = `${root} >> role:switch[Airplane Mode]`;
        const focused = `${root}-focused >> role:switch[Airplane Mode]`;
        await app.waitFor(control);
        expect(app.accessibility(control)?.checked).toBe("false");
        await app.keyboard.press("tab");
        await app.waitFor(focused);
        expect(app.accessibility(focused)?.checked).toBe("false");
        await screenshot(focused);
        await app.keyboard.press("space");
        await app.waitUntil(() => app.accessibility(focused)?.checked === "true");
        return;
      }
      if (fixture.state === "switch-disabled") {
        const control = `${root} >> role:switch[Disabled]`;
        const label = `${root} >> id:switch-label`;
        await app.waitFor(control);
        await app.waitFor(label);
        const assertDisabled = () => {
          expect(app.enabled(control)).toBe(false);
          expect(app.accessibility(control)?.disabled).toBe(true);
          expect(app.accessibility(control)?.checked).toBe("false");
        };
        assertDisabled();
        await app.drag(control, { x: 0, y: 0 });
        assertDisabled();
        await app.drag(label, { x: 0, y: 0 });
        assertDisabled();
        await screenshot(control, label);
        return;
      }
      if (fixture.state === "checkbox-unchecked") {
        const terms = "id:terms-checkbox";
        const mark = `${terms} >> id:checkbox-mark`;
        const label = `${terms} >> text:Accept terms and conditions`;
        await app.waitFor(`${root} >> ${terms}`);
        expect(app.enabled(terms)).toBe(true);
        expect(app.accessibility(terms)?.checked).toBe("false");
        // Save the initial state before pointer input can move focus.
        await screenshot(root, mark, label);
        await app.press(mark);
        await app.waitUntil(() => app.accessibility(terms)?.checked === "true");
        await app.press(label);
        await app.waitUntil(() => app.accessibility(terms)?.checked === "false");
        return;
      }
      if (fixture.state === "checkbox-disabled") {
        const control = `${root} >> role:checkbox[Enable notifications]`;
        const mark = `${control} >> id:checkbox-mark`;
        const label = `${control} >> text:Enable notifications`;
        await app.waitFor(control);
        const assertDisabled = () => {
          expect(app.enabled(control)).toBe(false);
          expect(app.accessibility(control)?.disabled).toBe(true);
          expect(app.accessibility(control)?.checked).toBe("false");
        };
        assertDisabled();
        assertVisible(mark);
        assertVisible(label);
        // A stationary drag delivers physical input even when press rejects a disabled target.
        await app.drag(mark, { x: 0, y: 0 });
        assertDisabled();
        await app.drag(label, { x: 0, y: 0 });
        assertDisabled();
        await screenshot(mark, label);
        assertDisabled();
        return;
      }
      if (fixture.state === "checkbox-focused") {
        const terms = `${root} >> role:checkbox[Accept terms and conditions]`;
        await app.waitFor(terms);
        expect(app.accessibility(terms)?.checked).toBe("false");
        await app.keyboard.press("tab");
        expect(app.accessibility(terms)?.checked).toBe("false");
        await screenshot(terms);
        // Space verifies that the focused Checkbox owned keyboard input during capture.
        await app.keyboard.press("space");
        await app.waitUntil(() => app.accessibility(terms)?.checked === "true");
        return;
      }
      if (fixture.state === "textarea-disabled") {
        const field = `${root} >> label:Message`;
        await app.waitFor(field);
        const assertDisabled = () => {
          expect(app.enabled(field)).toBe(false);
          expect(app.accessibility(field)?.disabled).toBe(true);
          expect(app.value(field)).toBe("");
        };
        assertDisabled();
        assertVisible(field);
        await app.drag(field, { x: 0, y: 0 });
        await app.keyboard.press("7");
        assertDisabled();
        await screenshot(field);
        assertDisabled();
        return;
      }
      if (invalidTextarea) {
        const field = linuxTextarea ? linuxNeutral : `${root} >> label:Message`;
        const feedback = "Please enter a valid message.";
        await app.waitFor(field);
        await app.waitFor(`${root} >> text:${feedback}`);
        expect(app.enabled(field)).toBe(true);
        expect(app.value(field)).toBe("");
        await screenshot(field, `${root} >> text:${feedback}`);
        await app.type(field, "7");
        // The focus observer can change the wrapper ID once the field accepts input.
        await app.waitUntil(() => app.value("label:Message") === "7");
        await app.waitFor(`text:${feedback}`, { state: "gone" });
        expect(app.value("label:Message")).toBe("7");
        return;
      }
      if (fixture.state === "toggle-pressed") {
        const button = `${root} >> role:button[Toggle bookmark]`;
        const outline = `${root} >> id:bookmark-outline`;
        const filled = `${root} >> id:bookmark-filled`;
        await app.waitFor(button);
        await app.waitFor(outline);
        expect(app.enabled(button)).toBe(true);
        expect(app.accessibility(button)?.pressed).toBe("false");
        await app.press(button);
        await app.waitFor(filled);
        await app.waitFor(outline, { state: "gone" });
        expect(app.accessibility(button)?.pressed).toBe("true");
        await screenshot(button, filled);
        expect(app.accessibility(button)?.pressed).toBe("true");
        await app.press(button);
        await app.waitFor(outline);
        await app.waitFor(filled, { state: "gone" });
        expect(app.accessibility(button)?.pressed).toBe("false");
        return;
      }
      if (fixture.state === "input-disabled") {
        const email = `${root} >> label:Email`;
        const help = `${root} >> text:This field is currently disabled.`;
        await app.waitFor(email);
        expect(app.enabled(email)).toBe(false);
        expect(app.accessibility(email)?.disabled).toBe(true);
        expect(app.value(email)).toBe("");
        // A stationary drag supplies real pointer input even when normal press rejects a disabled control.
        await app.drag(email, { x: 0, y: 0 });
        await app.keyboard.press("x");
        expect(app.enabled(email)).toBe(false);
        expect(app.accessibility(email)?.disabled).toBe(true);
        expect(app.value(email)).toBe("");
        await screenshot(email, help);
        return;
      }
      if (radioGroup) {
        const disabled = fixture.state === "radio-group-disabled";
        const labels = disabled ? ["Disabled", "Option 2", "Option 3"] : ["Default", "Comfortable", "Compact"];
        const options = labels.map((label) => `${root} >> role:radio[${label}]`);
        const [first, , third] = options;
        const assertSelection = (selected: number) => {
          options.forEach((option, index) => {
            expect(app.accessibility(option)?.checked).toBe(index === selected ? "true" : "false");
          });
        };
        for (const option of options) await app.waitFor(option);
        assertSelection(1);
        if (disabled) {
          const assertDisabled = () => {
            expect(app.enabled(first)).toBe(false);
            expect(app.accessibility(first)?.disabled).toBe(true);
            assertSelection(1);
          };
          assertDisabled();
          assertVisible(first);
          // Deliver a stationary physical pointer sequence to the disabled radio.
          await app.drag(first, { x: 0, y: 0 });
          assertDisabled();
          await screenshot(...options);
          assertDisabled();
          // Confirm that an enabled radio in the same view can be selected.
          await app.press(third);
        } else if (fixture.mobile) {
          await app.press(third);
        } else {
          await app.keyboard.press("tab");
          assertSelection(1);
          await app.keyboard.press("down");
        }
        await app.waitUntil(() => app.accessibility(third)?.checked === "true");
        assertSelection(2);
        if (!disabled) {
          await screenshot(...options);
          assertSelection(2);
          if (!fixture.mobile) {
            await app.keyboard.press("up");
            await app.waitUntil(() => app.accessibility(options[1])?.checked === "true");
            assertSelection(1);
          }
        }
        return;
      }
      const disabledSelect = fixture.state === "select-disabled";
      const trigger = `${root} >> role:combobox[${disabledSelect ? "Disabled fruit" : "Fruit"}]`;
      const list = "role:listbox";
      const apple = `${list} >> role:option[Apple]`;
      const banana = `${list} >> role:option[Banana]`;
      await app.waitFor(trigger);
      expect(app.accessibility(trigger)?.value).toBe("Select a fruit");
      expect(app.accessibility(trigger)?.expanded).toBe(false);
      if (disabledSelect) {
        expect(app.enabled(trigger)).toBe(false);
        expect(app.accessibility(trigger)?.disabled).toBe(true);
        await expect(app.press(trigger)).rejects.toMatchObject({ code: "ERR_NSH_TEST_DISABLED" });
        // A stationary drag supplies pointer input without the press helper's disabled precheck.
        await app.drag(trigger, { x: 0, y: 0 });
        await app.waitFor(list, { state: "gone" });
        expect(app.accessibility(trigger)?.expanded).toBe(false);
        expect(app.accessibility(trigger)?.value).toBe("Select a fruit");
        await screenshot(trigger);
        return;
      }
      if (fixture.state === "select-invalid") {
        const feedback = `${root} >> text:Please select a fruit.`;
        await app.waitFor(feedback);
        expect(app.enabled(trigger)).toBe(true);
        await screenshot(trigger, feedback);
        await app.press(trigger);
        await app.waitFor(banana);
        expect(app.accessibility(trigger)?.expanded).toBe(true);
        await app.press(banana);
        await app.waitFor(list, { state: "gone" });
        expect(app.accessibility(trigger)?.expanded).toBe(false);
        expect(app.accessibility(trigger)?.value).toBe("Banana");
        return;
      }
      if (fixture.state === "select-focused") {
        await app.keyboard.press("tab");
        expect(app.accessibility(trigger)?.expanded).toBe(false);
        await screenshot(trigger);
        await app.keyboard.press("down");
        await app.waitFor(banana);
        await app.keyboard.press("escape");
        await app.waitFor(list, { state: "gone" });
        // Enter without another Tab proves Escape restored focus to the trigger.
        await app.keyboard.press("enter");
        await app.waitFor(banana);
        return;
      }
      await app.press(trigger);
      await app.waitFor(apple);
      await app.waitFor(banana);
      expect(app.accessibility(trigger)?.expanded).toBe(true);
      await app.wait(settleMs);
      try {
        const popup = assertVisible(list);
        const epsilon = intersectionEpsilon;
        for (const selector of [apple, banana]) {
          const bounds = app.layout(selector);
          // NSH 0.7's f32 intersection can round an option's extent when its origin is fractional.
          if (!bounds || bounds.hidden || bounds.width <= 0 || bounds.height <= 0
            || (bounds.clipped && !hasF32IntersectionRounding(bounds.x, bounds.width)
              && !hasF32IntersectionRounding(bounds.y, bounds.height))
            || [popup, viewport].some((parent) =>
              bounds.x < parent.x - epsilon || bounds.y < parent.y - epsilon
              || bounds.x + bounds.width > parent.x + parent.width + epsilon
              || bounds.y + bounds.height > parent.y + parent.height + epsilon)) {
            throw new Error(`Expected ${selector} fully inside the touch Select viewport: ${JSON.stringify({ bounds, popup, viewport })}`);
          }
        }
      } catch (error) {
        await app.screenshot(fixture.output.replace(/\.png$/, "-visibility-unverified.png")).catch(() => undefined);
        throw error;
      }
      await app.screenshot(fixture.output);
      await app.press(banana);
      await app.waitFor(list, { state: "gone" });
      expect(app.accessibility(trigger)?.value).toBe("Banana");
      expect(app.accessibility(trigger)?.expanded).toBe(false);
      return;
    }
    if (!centeredInput && !standaloneDrawer && !isolatedSheetMotion && !windowsDropdown) {
      // The first Android host can attach before the Drawer docs route renders.
      const coldDrawer = fixture.platform === "android" && fixture.motion
        && fixture.state === "drawer-swipe-dismissed";
      await app.waitFor("id:drawer-docs-scroll", coldDrawer ? { timeout: 12000 } : undefined);
      if (fixture.theme === "dark") {
        await app.press("role:button[Theme]");
      }
      if (fixture.page === "create") {
        await app.press("role:button[New]");
      } else if (fixture.page === "blocks") {
        const docsMenu = "id:docs-header >> role:button[Menu]";
        if (app.shows(docsMenu)) await app.press(docsMenu);
        await app.press("role:button[Blocks]");
        // The Blocks baseline captures /blocks/relay, one step past the gallery.
        const gallery = "id:blocks-gallery";
        await app.waitFor(gallery);
        const relay = `${gallery} >> id:blocks-categories >> role:button[Relay]`;
        await app.waitFor(relay);
        await app.press(relay);
      } else if (fixture.page === "installation") {
        if (fixture.mobile) await app.press("id:docs-menu-trigger");
        await app.press("role:button[Installation]");
      } else if (iosDropdown || (fixture.platform === "ios" && ["textarea", "dialog", "select"].includes(fixture.page))) {
        // The catalogue can choose the exact link when the search results contain overlapping labels.
        const menu = "id:docs-menu-panel";
        const target = `${menu} >> role:button[${fixture.label}]`;
        try {
          await app.press("id:docs-menu-trigger");
          await app.waitFor(menu);
          if (fixture.page === "textarea" || fixture.page === "select") await app.scroll(menu, 5000);
          await app.waitFor(target);
          await app.press(target);
        } catch (error) {
          if (iosDropdown) await diagnosticFrame("catalogue-failed");
          throw error;
        }
      } else if (fixture.page !== "drawer") {
        const search = "role:dialog[Command Palette] >> label:Search components";
        const option = `role:option[${fixture.label}]`;
        await app.press("role:button[Search components]");
        await app.type(search, fixture.label);
        await app.waitFor(option);
        if (fixture.platform === "ios") {
          // The search field's native Return action selects the filtered result.
          await app.submit(search);
        } else {
          await app.press(option);
        }
      }
      await app.waitFor(`id:${fixture.ready}`);
    }
    const card = centeredInput ? `id:input-field-group-${fixture.theme}`
      : windowsDropdown ? `id:visual-fixture-viewport-${fixture.theme}-anchored` : `role:region[${fixture.preview}]`;
    const motionRegion = async (selector: string) => {
      const layout = app.layout(selector);
      if (!layout || layout.hidden || layout.clipped) throw new Error(`Cannot sample ${selector}`);
      const { x, y, width, height } = layout;
      await frame(`region_${[x, y, width, height].map(Math.round).join("_")}`);
    };
    const assertSettledAt = async (selector: string, start: { x: number; y: number }) => {
      await app.waitUntil(() => {
        const end = app.layout(selector);
        return !!(end && !end.hidden && Math.abs(end.x - start.x) <= 4
          && Math.abs(end.y - start.y) <= 4);
      });
    };
    switch (motionState) {
      case "sheet-desktop-motion":
      case "sheet-desktop-motion-retry":
      case "sheet-desktop-wgc-probe-800":
      case "sheet-desktop-wgc-probe-800-repeat":
      case "sheet-close-mobile-motion":
      case "sheet-mobile-motion": {
        const root = `id:visual-overlay-sheet-motion-${fixture.theme}`;
        const trigger = isolatedSheetMotion ? `${root} >> role:button[Open]`
          : "role:region[Sheet demo] >> id:sheet-profile-trigger";
        const panel = "id:sheet-panel";
        const dialog = "role:dialog[Edit profile]";
        const close = "id:sheet-corner-close";
        const waitForWgc = async (phase: string) => {
          const uri = `asset:/.nsh/ui-motion-wgc-${wgcTrial}-${phase}.txt`;
          const deadline = Date.now() + 30000;
          while (Date.now() < deadline) {
            const status = await fetch(uri, { cache: "no-store" }).then((response) => response.text()).catch(() => "");
            if (status === "captured") return;
            if (status === "failed") throw new Error(`WGC failed at ${phase}`);
            await new Promise((resolve) => setTimeout(resolve, 100));
          }
          throw new Error(`Timed out waiting for WGC at ${phase}`);
        };
        // Shift the actual input relative to the sampler on a Windows retry.
        const beforeInput = motionState === "sheet-desktop-motion-retry" ? 830 : 800;
        await app.waitFor(trigger);
        if (isolatedSheetMotion) {
          expect(app.accessibility(trigger)?.expanded).toBe(false);
          expect(app.shows(dialog)).toBe(false);
          expect(app.shows("id:drawer-docs-scroll")).toBe(false);
          expect(app.shows("role:button[Search components]")).toBe(false);
        }
        if (fixture.mobile) {
          if (!mobileSheetClose && !await beginGesture()) return;
        } else {
          await frame("before");
          if (wgcTrial) await waitForWgc("before");
          await app.wait(beforeInput);
        }
        await app.press(trigger);
        await app.waitFor(dialog);
        await app.waitFor(panel);
        if (isolatedSheetMotion) {
          expect(app.accessibility(trigger)?.expanded).toBe(true);
          await app.waitFor(`${panel} >> ${close}`);
          expect(app.shows(`${dialog} >> label:Name`)).toBe(false);
          expect(app.shows(`${dialog} >> label:Username`)).toBe(false);
        }
        await app.waitUntil(() => {
          const edge = app.layout(panel);
          const backdrop = app.layout("id:sheet-overlay");
          return !!(edge && backdrop && !edge.hidden
            && Math.abs(edge.x + edge.width - backdrop.x - backdrop.width) <= 2);
        });
        if (fixture.mobile && !mobileSheetClose) break;
        await app.wait(500);
        if (mobileSheetClose) {
          if (!await beginGesture()) return;
        } else {
          await frame("open");
          if (wgcTrial) await waitForWgc("open");
        }
        await app.wait(beforeInput);
        await app.press(close);
        await app.waitFor(panel, { state: "gone" });
        if (mobileSheetClose || wgcTrial) await app.waitFor(dialog, { state: "gone" });
        if (isolatedSheetMotion) {
          await app.waitFor("id:sheet-overlay", { state: "gone" });
          await app.waitFor(trigger);
          expect(app.accessibility(trigger)?.expanded).toBe(false);
        }
        if (wgcTrial) {
          await app.wait(settleMs);
          await frame("settled");
          await waitForWgc("settled");
          return;
        }
        break;
      }
      case "drawer-desktop-motion": {
        const dialog = "role:dialog[Pick a delivery time]";
        await frame("before");
        await app.wait(800);
        await app.press("id:delivery-trigger");
        await app.waitFor(dialog);
        await app.wait(500);
        await frame("open");
        await app.wait(800);
        await app.press(`${dialog} >> role:button[Cancel]`);
        await app.waitFor(dialog, { state: "gone" });
        break;
      }
      case "switch-desktop-motion": {
        const region = "role:region[Switch composition]";
        const control = `${region} >> role:switch[Notifications]`;
        await app.hover(control);
        await motionRegion(control);
        await frame("before");
        await app.wait(800);
        await app.press(control);
        await app.waitFor(`${region} >> text:On`);
        await app.wait(200);
        await frame("on");
        await app.wait(800);
        await app.press(control);
        await app.waitFor(`${region} >> text:Off`);
        break;
      }
      case "carousel-desktop-motion": {
        const carousel = "role:region[Featured places]";
        const first = `${carousel} >> role:group[Slide 1 of 3]`;
        const next = `${carousel} >> role:group[Slide 2 of 3]`;
        const last = `${carousel} >> role:group[Slide 3 of 3]`;
        const previous = `${carousel} >> role:button[Previous slide]`;
        const forward = `${carousel} >> role:button[Next slide]`;
        await app.waitFor(first);
        const start = app.layout(first);
        if (!start || app.enabled(previous)) throw new Error("Carousel did not start on the first slide");
        await app.drag(first, { x: 48 });
        await app.wait(500);
        await assertSettledAt(first, start);
        if (app.enabled(previous)) throw new Error("Outward drag advanced the first slide");
        // On Linux and Windows the driver finds the slide's parent scroll
        // view and injects a native wheel event along its axis.
        const wheelTo = async (from: string, delta: number, to: string) => {
          await app.scroll(from, delta);
          await app.wait(500);
          await assertSettledAt(to, start);
        };
        await wheelTo(first, -70, first);
        await wheelTo(first, 70, next);
        await wheelTo(next, 70, last);
        await wheelTo(last, 70, last);
        if (app.enabled(forward)) throw new Error("Outward wheel input advanced the last slide");
        await wheelTo(last, -70, next);
        await wheelTo(next, -70, first);
        await motionRegion(first);
        await frame("before");
        await app.wait(800);
        await app.drag(first, { x: -160 });
        await app.waitFor(next);
        await app.waitUntil(() => {
          const position = app.layout(next);
          return !!(position && !position.clipped && !position.hidden
            && Math.abs(position.x - start.x) <= 4 && app.enabled(previous));
        });
        break;
      }
      case "drawer-open":
        await app.press("id:delivery-trigger");
        await app.waitFor("role:dialog[Pick a delivery time]");
        break;
      case "button-activated":
        await app.press(`${card} >> role:button[Save]`);
        await app.waitFor(`${card} >> text:Saved.`);
        break;
      case "checkbox-checked": {
        const terms = `${card} >> id:terms-checkbox`;
        const disabled = `${card} >> role:checkbox[Enable notifications] >> nth=0`;
        await app.waitFor(terms);
        await app.waitFor(disabled);
        expect(app.accessibility(terms)?.checked).toBe("false");
        expect(app.enabled(disabled)).toBe(false);
        expect(app.accessibility(disabled)?.checked).toBe("false");
        await expect(app.press(disabled)).rejects.toMatchObject({ code: "ERR_NSH_TEST_DISABLED" });
        await app.press(terms);
        await app.waitUntil(() => app.accessibility(terms)?.checked === "true");
        expect(app.accessibility(disabled)?.checked).toBe("false");
        await app.wait(settleMs);
        await app.screenshot(fixture.output);
        await app.press(terms);
        await app.waitUntil(() => app.accessibility(terms)?.checked === "false");
        return;
      }
      case "input-value":
      case "input-error": {
        const invalid = fixture.state === "input-error";
        const email = `${card} >> label:Email`;
        const value = invalid ? "invalid" : "sam@example.com";
        const feedback = invalid
          ? `${card} >> role:alert >> text:Enter a valid email address.`
          : `${card} >> text:Sample form validated.`;
        const submit = `${card} >> role:button[Submit]`;
        let phase = "wait for the blank Email field";
        let observed: string | null = null;
        const waitForValue = (expected: string) => app.waitUntil(() => {
          observed = app.value(email);
          return observed === expected;
        });
        try {
          await app.waitFor(email);
          observed = app.value(email);
          expect(observed).toBe("");
          // iOS capitalizes the first letter in an empty Email field. Type after
          // an uppercase prefix, then remove only that letter using the caret.
          const typed = iosInput ? `X${value}` : value;
          phase = "type into Email";
          await app.type(email, typed);
          if (iosInput) {
            phase = "read Email with its temporary leading letter";
            await waitForValue(typed);
            phase = "move the Email caret to the leading letter";
            for (let offset = 0; offset < value.length; offset += 1) {
              await app.keyboard.press("left");
            }
            phase = "remove the temporary Email letter";
            await app.keyboard.press("backspace");
          }
          phase = "read the typed Email value";
          await waitForValue(value);
          phase = "submit with the keyboard and wait for validation";
          await app.submit(email);
          await app.waitFor(feedback);
          // iOS Return already dismisses the keyboard for this single-line field.
          if (!iosInput) {
            await app.press(linuxInput ? submit : `${card} >> role:tab[Preview]`);
            await app.waitFor(feedback);
          }
          phase = "read the Email value after validation";
          observed = app.value(email);
          expect(observed).toBe(value);
          if (centeredInput) {
            phase = "frame Email, Submit and validation feedback";
            const viewport = iosInput ? app.layout(card) : {
              x: 0, y: 0, ...windowSize as { width?: number; height?: number },
            };
            if (!viewport?.width || !viewport.height) throw new Error("Cannot locate the Input capture viewport");
            await app.wait(settleMs);
            for (const selector of [email, submit, feedback]) {
              const bounds = app.layout(selector);
              if (!bounds || bounds.hidden || bounds.clipped || bounds.width <= 0 || bounds.height <= 0
                || bounds.x < viewport.x || bounds.x + bounds.width > viewport.x + viewport.width
                || bounds.y < viewport.y || bounds.y + bounds.height > viewport.y + viewport.height - 16) {
                const layout = JSON.stringify({ bounds, viewport });
                if (linuxInput) await diagnosticFrame("framing-failed");
                throw new Error(`Input baseline control is outside the capture area: ${selector} · ${layout}`);
              }
            }
            phase = "capture the validated Input";
            await app.screenshot(fixture.output);
            return;
          }
        } catch (error) {
          if (!iosInput) throw error;
          await diagnosticFrame("input-failed");
          throw new Error(`iOS Input could not ${phase}. Expected typed value ${JSON.stringify(value)}, last read ${JSON.stringify(observed)}. ${String(error)}`);
        }
        break;
      }
      case "select-selected": {
        const trigger = `${card} >> role:combobox[Fruit]`;
        const list = "role:listbox";
        const banana = `${list} >> role:option[Banana]`;
        await app.waitFor(trigger);
        expect(app.accessibility(trigger)?.value).toBe("Select a fruit");
        expect(app.accessibility(trigger)?.expanded).toBe(false);
        await app.press(trigger);
        await app.waitFor(banana);
        await app.press(banana);
        await app.waitFor(list, { state: "gone" });
        expect(app.accessibility(trigger)?.value).toBe("Banana");
        expect(app.accessibility(trigger)?.expanded).toBe(false);
        break;
      }
      case "dialog-open":
      case "dialog-close-focused": {
        const dialog = "role:dialog[Edit profile]";
        await app.press(`${card} >> id:profile-dialog-trigger`);
        await app.waitFor(dialog);
        const name = `${dialog} >> label:Name`;
        const username = `${dialog} >> label:Username`;
        await app.waitFor(name);
        await app.waitFor(username);
        expect(app.value(name)).toBe("Pedro Duarte");
        expect(app.value(username)).toBe("@peduarte");
        const keyboard = fixture.state === "dialog-close-focused";
        if (keyboard) {
          await app.waitFor(`${dialog} >> id:dialog-corner-close`);
          await app.keyboard.press("shift+tab");
        }
        await app.wait(settleMs);
        await app.screenshot(fixture.output);
        if (keyboard) {
          await app.keyboard.press("enter");
          await app.waitFor(dialog, { state: "gone" });
          await app.keyboard.press("enter");
          await app.waitFor(dialog);
        } else {
          await app.press(`${dialog} >> role:button[Cancel]`);
          await app.waitFor(dialog, { state: "gone" });
        }
        return;
      }
      case "dropdown-menu-open": {
        const menu = "role:menu";
        const api = `${menu} >> role:menuitem[API]`;
        const email = "role:menuitem[Email]";
        const trigger = `${card} >> id:dropdown-menu-demo-trigger`;
        if (windowsDropdown) await app.waitFor(trigger);
        await app.press(trigger);
        await app.waitFor(api);
        expect(app.enabled(api)).toBe(false);
        await expect(app.press(api)).rejects.toMatchObject({ code: "ERR_NSH_TEST_DISABLED" });
        if (windowsDropdown) await app.hover(`${card} >> id:visual-fixture-pointer-corner`);
        await app.wait(settleMs);
        if (windowsDropdown) {
          try {
            const viewport = app.layout(card);
            if (!viewport || viewport.hidden || viewport.clipped || viewport.width !== formCanvas.width
              || viewport.height !== formCanvas.height || ![viewport.x, viewport.y].every(Number.isFinite)) {
              throw new Error(`Unexpected Windows Dropdown Menu viewport: ${JSON.stringify(viewport)}`);
            }
            const inside = (selector: string, container = viewport) => {
              const bounds = app.layout(selector);
              if (!bounds || bounds.hidden || bounds.clipped || bounds.width <= 0 || bounds.height <= 0
                || ![bounds.x, bounds.y, bounds.width, bounds.height].every(Number.isFinite)
                || bounds.x < container.x - intersectionEpsilon || bounds.y < container.y - intersectionEpsilon
                || bounds.x + bounds.width > container.x + container.width + intersectionEpsilon
                || bounds.y + bounds.height > container.y + container.height + intersectionEpsilon) {
                throw new Error(`Expected ${selector} inside Windows Dropdown Menu fixture: ${JSON.stringify({ bounds, container })}`);
              }
              return bounds;
            };
            const canvas = inside(`${card} >> id:visual-fixture-canvas`);
            const anchor = inside(trigger, canvas);
            const popup = inside(menu, canvas);
            if (popup.y < anchor.y + anchor.height - 1 || Math.abs(popup.x - anchor.x) > 1) {
              throw new Error(`Expected Dropdown Menu below its trigger: ${JSON.stringify({ anchor, popup })}`);
            }
            const first = inside(`${menu} >> role:menuitem[Profile]`, popup);
            const last = inside(`${menu} >> role:menuitem[Log out]`, popup);
            inside(api, popup);
            console.log(`Windows Dropdown Menu geometry ${JSON.stringify({ theme: fixture.theme, viewport, canvas, anchor, popup, first, last })}`);
          } catch (error) {
            await diagnosticFrame("layout-unverified");
            throw error;
          }
        }
        await app.screenshot(fixture.output);
        await app.press(`${menu} >> role:menuitem[Invite users]`);
        await app.waitFor(email);
        await app.press(email);
        await app.waitFor(menu, { state: "gone" });
        await app.waitFor(`${card} >> text:Selected in this preview: Email`);
        return;
      }
      case "tabs-analytics":
        await app.press(`${card} >> role:tab[Analytics]`);
        await app.waitFor(`${card} >> text:Page views are up 25% compared to last month.`);
        break;
      case "tabs-focused":
        await app.press(`${card} >> role:tab[Overview]`);
        await app.keyboard.press("right");
        await app.waitFor(`${card} >> text:You have 12 active projects and 3 pending tasks.`);
        await app.wait(settleMs);
        await app.screenshot(fixture.output);
        // Activating after the screenshot proves the arrow key moved focus while selection stayed put.
        await app.keyboard.press("enter");
        await app.waitFor(`${card} >> text:Page views are up 25% compared to last month.`);
        return;
      case "popover-open": {
        const dialog = "role:dialog[Dimensions]";
        await app.press(`${card} >> role:button[Open popover]`);
        await app.waitFor(dialog);
        if (fixture.platform === "windows") {
          // Shift+Tab leaves the first field for the trigger while the popover stays open.
          await app.keyboard.press("shift+tab");
          await app.wait(settleMs);
          await app.waitFor(dialog);
          await app.screenshot(fixture.output);
          // Enter closing the popover verifies the trigger owned focus at capture time.
          await app.keyboard.press("enter");
          await app.waitFor(dialog, { state: "gone" });
          return;
        }
        break;
      }
      case "carousel-next":
        await app.press("role:region[Carousel composition] >> role:button[Next slide]");
        await app.waitFor("role:region[Carousel composition] >> role:group[Slide 2 of 3]");
        break;
      case "drawer-cancel-standalone":
      case "drawer-cancel":
      case "drawer-swipe-dismissed": {
        if (standaloneDrawer) {
          await app.waitFor("id:drawer-cancel-standalone");
        } else {
          await app.press("id:docs-menu-trigger");
          await app.press("On this page");
          await app.press("role:link[Swipe Handle]");
          if (fixture.motion) await app.wait(700);
        }
        await app.waitFor("id:swipe-trigger");
        await app.press("id:swipe-trigger");
        const handle = "id:drawer-swipe-handle";
        await app.waitFor(handle);
        if (drawerCancel) {
          const dialog = "role:dialog[Drawer]";
          const panel = "id:drawer-panel";
          await app.waitFor(dialog);
          await app.waitFor(panel);
          await app.wait(500);
          const before = app.layout(panel);
          const target = app.layout(handle);
          if (!before || before.hidden || before.width <= 0 || before.height <= 0
              || !target || target.hidden || target.width <= 0 || target.height <= 0) {
            await frame("setup-failed");
            throw new Error(`Drawer cancellation target unavailable ${JSON.stringify({ before, target })}`);
          }
          await frame(`region_${[target.x + target.width / 2, target.y + target.height / 2,
            before.x, before.y, before.width, before.height].map(Math.round).join("_")}`);
          await beginGesture();
          const uri = `asset:/.nsh/ui-motion-inject-${fixture.name}.txt`;
          const deadline = Date.now() + 40000;
          while (Date.now() < deadline) {
            const status = await fetch(uri, { cache: "no-store" }).then((response) => response.text()).catch(() => "");
            if (status === "unavailable") {
              await frame("settled");
              throw new Error("Android Drawer injector did not deliver the touch");
            }
            if (status === "injected") {
              await app.wait(700);
              await frame("settled");
              const final = app.layout(panel);
              console.log(`Drawer cancellation after input ${JSON.stringify({ before, final })}`);
              if (fixture.name === "drawer-cancel-up-light-motion") {
                if (app.shows(dialog) || app.shows(panel) || app.shows(handle)) {
                  throw new Error("The matching Drawer lift did not close");
                }
              } else if (!final || final.hidden || !app.shows(dialog) || !app.shows(handle)
                || Math.abs(final.x - before.x) > 1 || Math.abs(final.y - before.y) > 1
                || Math.abs(final.width - before.width) > 1 || Math.abs(final.height - before.height) > 1) {
                throw new Error("Drawer did not return to its original open pose");
              }
              const archiveDeadline = Date.now() + 30000;
              while (Date.now() < archiveDeadline) {
                const archived = await drawerArchiveStatus(fixture.name);
                // The native assertions above still supply evidence if archival fails.
                if (archived === "archived" || archived === "unavailable") return;
                await new Promise((resolve) => setTimeout(resolve, 100));
              }
              throw new Error("Android Drawer evidence archive did not respond");
            }
            await new Promise((resolve) => setTimeout(resolve, 100));
          }
          throw new Error("Android Drawer injector did not report its result");
        }
        if (fixture.motion) {
          await app.wait(500);
          const position = app.layout(handle);
          if (!position) throw new Error("Cannot locate the Drawer swipe handle");
          // Stay below both distance and velocity dismissal thresholds.
          await app.drag(handle, { y: 12 });
          await app.wait(500);
          await assertSettledAt(handle, position);
        }
        if (!await beginGesture()) return;
        await gesture("id:drawer-swipe-handle", { y: 180 });
        await app.waitFor("id:drawer-swipe-handle", { state: "gone" });
        break;
      }
      case "carousel-swipe-next": {
        const carousel = "role:region[Featured places]";
        const firstSlide = `${carousel} >> role:group[Slide 1 of 3]`;
        const firstText = `${firstSlide} >> text:Mountain`;
        const nextSlide = `${carousel} >> role:group[Slide 2 of 3]`;
        const previous = `${carousel} >> role:button[Previous slide]`;
        await app.waitFor(firstText);
        if (app.enabled(previous)) throw new Error("Carousel did not start on the first slide");
        const start = app.layout(firstSlide);
        const touch = app.layout(firstText);
        const textDistance = touch ? Math.min(200, touch.x + touch.width / 2 - 24) : 0;
        const targetText = start && !start.clipped && !start.hidden && textDistance >= 120;
        if (fixture.motion) {
          const boundaryTarget = targetText ? firstText : firstSlide;
          const boundaryStart = targetText ? touch : start;
          if (!boundaryStart) throw new Error("Cannot locate the first Carousel slide");
          await app.drag(boundaryTarget, { x: 48 });
          await app.wait(500);
          await assertSettledAt(boundaryTarget, boundaryStart);
          if (app.enabled(previous)) throw new Error("Outward swipe advanced the first slide");
        }
        if (!await beginGesture()) return;
        await gesture(targetText ? firstText : firstSlide, { x: targetText ? -textDistance : -120 });
        await app.waitUntil(() => {
          if (app.enabled(previous)) return true;
          const next = app.layout(nextSlide);
          return !!(start && next && !next.hidden && !next.clipped && Math.abs(next.x - start.x) <= 4);
        });
        await app.waitFor(nextSlide);
        break;
      }
    }
    await app.wait(settleMs);
    await app.screenshot(fixture.output);
    if (fixture.motion && !fixture.mobile) await app.wait(350);
  }, fixture.motion ? (fixture.platform === "ios" ? 120000 : 90000)
    : fixture.platform === "ios" || fixture.state.includes("swipe") ? 60000 : 30000);
}
