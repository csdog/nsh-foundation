import { colorScheme, host, mount, setColorScheme, View } from "nsh";
import { GalleryVariant } from "nsh-foundation/native";

function PopoverEdge() {
  // Place the gallery's Align example near the edge without relying on native test scroll coordinates.
  return (
    <View
      class="flex-1 w-full items-center justify-end bg-background text-foreground"
      style={{ paddingBottom: "calc(env(safe-area-inset-bottom) + 8px)" }}
      testID={`popover-edge-${colorScheme()}`}
    >
      <GalleryVariant variant="variant_popover_align" />
    </View>
  );
}

setColorScheme(host.params.theme === "dark" ? "dark" : "light");
mount(PopoverEdge);
