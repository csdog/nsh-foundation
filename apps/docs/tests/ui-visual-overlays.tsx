import { colorScheme, host, mount, setColorScheme, signal, View } from "nsh";
import { DialogExample, GalleryVariant, TooltipExample } from "nsh-foundation/native";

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

const examples = {
  dialog: () => <DialogExample />,
  "dropdown-submenu": () => <GalleryVariant variant="variant_dropdown_menu_submenu" />,
  "select-alignment": () => <GalleryVariant variant="variant_select_align_item_with_trigger" />,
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
    : "flex-1 items-center justify-center bg-background p-4 text-foreground"}
    testID={`visual-overlay-${scenario}-${colorScheme()}`}>
    <Example />
  </View>
));
