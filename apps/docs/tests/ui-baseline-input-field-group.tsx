import { colorScheme, host, mount, setColorScheme, View } from "nsh";
import { GalleryVariant } from "nsh-foundation/native";

function InputFieldGroup() {
  return (
    <View
      class="flex-1 items-center justify-center bg-background text-foreground"
      testID={`input-field-group-${colorScheme()}`}
    >
      <GalleryVariant variant="variant_input_field_group" />
    </View>
  );
}

setColorScheme(host.params.theme === "dark" ? "dark" : "light");
mount(InputFieldGroup);
