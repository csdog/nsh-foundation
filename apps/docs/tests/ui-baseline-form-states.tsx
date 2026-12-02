import { colorScheme, host, mount, setColorScheme, View } from "nsh";
import { GalleryVariant, SelectExample } from "nsh-foundation/native";

function FormStates() {
  const state = host.params.state;
  const example = state === "checkbox-focused" ? <GalleryVariant variant="variant_checkbox_basic" />
    : state === "input-disabled" ? <GalleryVariant variant="variant_input_disabled" />
    : state === "select-focused" || state === "select-touch-open" ? <SelectExample />
    : undefined;
  if (!example) throw new Error(`Unknown form fixture state: ${String(state)}`);
  return (
    <View
      class="flex-1 items-center justify-center bg-background p-4 text-foreground"
      testID={`form-states-${colorScheme()}`}
    >
      {example}
    </View>
  );
}

setColorScheme(host.params.theme === "dark" ? "dark" : "light");
mount(FormStates);
