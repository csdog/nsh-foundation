import { colorScheme, host, mount, setColorScheme, View } from "nsh";
import { GalleryVariant } from "nsh-foundation/native";

function SelectAligned() {
  return (
    <View class="flex-1 items-center justify-center bg-background text-foreground" testID={`select-aligned-${colorScheme()}`}>
      <GalleryVariant variant="variant_select_align_item_with_trigger" />
    </View>
  );
}

setColorScheme(host.params.theme === "dark" ? "dark" : "light");
mount(SelectAligned);
