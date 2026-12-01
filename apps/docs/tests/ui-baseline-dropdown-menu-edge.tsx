import { colorScheme, host, mount, setColorScheme, View } from "nsh";
import { GalleryVariant } from "nsh-foundation/native";

function DropdownMenuEdge() {
  return (
    <View
      class="flex-1 items-end justify-end bg-background text-foreground"
      style={{
        paddingBottom: "calc(env(safe-area-inset-bottom) + 8px)",
        paddingRight: "calc(env(safe-area-inset-right) + 8px)",
      }}
      testID={`dropdown-menu-edge-${colorScheme()}`}
    >
      <GalleryVariant variant="variant_dropdown_menu_basic" />
    </View>
  );
}

setColorScheme(host.params.theme === "dark" ? "dark" : "light");
mount(DropdownMenuEdge);
