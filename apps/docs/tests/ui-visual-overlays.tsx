import { colorScheme, host, mount, setColorScheme, signal, View } from "nsh";
import {
  AlertDialogExample, ContextMenuExample, DialogExample, GalleryVariant, HoverCardExample,
  MenubarExample, ScrollAreaExample, ToastExample, TooltipExample,
} from "nsh-foundation/native";

function TooltipFixture() {
  const parked = signal(false);
  const focused = signal(false);
  return <>
    <View class="absolute left-4 top-4 h-4 w-4" focusable
      testID={parked() ? "tooltip-away-focused" : "tooltip-away"}
      onFocus={() => parked.set(true)} onBlur={() => parked.set(false)} />
    <View testID={focused() ? "tooltip-trigger-focused" : "tooltip-trigger-unfocused"}
      onFocusIn={() => focused.set(true)} onFocusOut={() => focused.set(false)}>
      <TooltipExample />
    </View>
  </>;
}

function HoverCardFixture() {
  const focused = signal(false);
  return <>
    <View class="absolute left-4 top-4 h-4 w-4" focusable testID="hover-card-away" />
    <View testID={focused() ? "hover-card-trigger-focused" : "hover-card-trigger-unfocused"}
      onFocusIn={() => focused.set(true)} onFocusOut={() => focused.set(false)}>
      <HoverCardExample />
    </View>
  </>;
}

function ContextMenuFixture() {
  const focused = signal(false);
  const parked = signal(false);
  return <>
    <View class="absolute left-4 top-4 h-4 w-4" focusable
      testID={parked() ? "context-menu-parking-focused" : "context-menu-parking"}
      onFocus={() => parked.set(true)} onBlur={() => parked.set(false)} />
    <View class="w-full items-center"
      testID={focused() ? "context-menu-trigger-focused" : "context-menu-trigger-unfocused"}
      onFocusIn={() => focused.set(true)} onFocusOut={() => focused.set(false)}>
      <ContextMenuExample />
    </View>
  </>;
}

function KeyboardFixture({ scenario }: { scenario: "menubar" | "scroll-area" }) {
  const focused = signal(false);
  const parked = signal(false);
  return <>
    <View class="absolute left-4 top-4 h-4 w-4" focusable
      testID={parked() ? "standalone-parking-focused" : "standalone-parking"}
      onFocus={() => parked.set(true)} onBlur={() => parked.set(false)} />
    <View class="w-full items-center"
      testID={focused() ? "standalone-control-focused" : "standalone-control-unfocused"}
      onFocusIn={() => focused.set(true)} onFocusOut={() => focused.set(false)}>
      {scenario === "menubar" ? <MenubarExample /> : <ScrollAreaExample />}
    </View>
  </>;
}

const examples = {
  "alert-dialog": () => <AlertDialogExample />,
  "context-menu": () => <ContextMenuFixture />,
  "context-menu-touch": () => <GalleryVariant variant="variant_context_menu_basic" />,
  dialog: () => <DialogExample />,
  "hover-card": () => <HoverCardFixture />,
  "dropdown-submenu": () => <GalleryVariant variant="variant_dropdown_menu_submenu" />,
  "select-alignment": () => <GalleryVariant variant="variant_select_align_item_with_trigger" />,
  menubar: () => <KeyboardFixture scenario="menubar" />,
  "scroll-area": () => <KeyboardFixture scenario="scroll-area" />,
  "scroll-area-touch": () => <GalleryVariant variant="baseline_scroll_area_touch" />,
  "sheet-motion": () => <GalleryVariant variant="baseline_sheet_motion" />,
  "sheet-no-close-button": () => <GalleryVariant variant="variant_sheet_no_close_button" />,
  toast: () => <ToastExample />,
  tooltip: () => <TooltipFixture />,
};

const scenario = host.params.scenario as keyof typeof examples;
if (!Object.hasOwn(examples, scenario)) throw new Error("Select a known Web overlay fixture");
const Example = examples[scenario];
const leadingSubmenu = scenario === "dropdown-submenu" && host.params.nativeSubmenuDesktop === "true";
setColorScheme(host.params.theme === "light" || host.params.theme === "dark" ? host.params.theme : "system");
mount(() => (
  <View class={leadingSubmenu
    ? "flex-1 items-start justify-center bg-background p-4 pl-12 text-foreground"
    : scenario === "context-menu" || scenario === "context-menu-touch" || scenario === "menubar"
      ? "flex-1 items-center justify-start bg-background p-4 text-foreground"
      : "flex-1 items-center justify-center bg-background p-4 text-foreground"}
    testID={`visual-overlay-${scenario}-${colorScheme()}`}>
    <Example />
  </View>
));
