import { colorScheme, host, mount, setColorScheme, View } from "nsh";
import { GalleryVariant } from "nsh-foundation/native";

function ButtonDisabled() {
  return (
    <View
      class="flex-1 items-center justify-center bg-background text-foreground"
      testID={`button-disabled-${colorScheme()}`}
    >
      <GalleryVariant variant="variant_button_default" />
    </View>
  );
}

setColorScheme(host.params.theme === "dark" ? "dark" : "light");
mount(ButtonDisabled);
