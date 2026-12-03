import { colorScheme, host, mount, setColorScheme, View } from "nsh";
import { DialogExample, GalleryVariant } from "nsh-foundation/native";

const examples = {
  dialog: () => <DialogExample />,
  "dropdown-submenu": () => <GalleryVariant variant="variant_dropdown_menu_submenu" />,
  "select-alignment": () => <GalleryVariant variant="variant_select_align_item_with_trigger" />,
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
