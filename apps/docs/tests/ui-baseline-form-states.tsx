import { colorScheme, host, mount, setColorScheme, signal, View } from "nsh";
import { GalleryVariant, SelectExample } from "nsh-foundation/native";

function FormStates() {
  const state = host.params.state;
  const observeFocus = state === "input-empty" || state === "select-placeholder";
  const focused = signal(false);
  const example = state === "checkbox-focused" ? <GalleryVariant variant="variant_checkbox_basic" />
    : state === "input-disabled" ? <GalleryVariant variant="variant_input_disabled" />
    : state === "input-empty" ? <GalleryVariant variant="variant_input_basic" />
    : state === "select-focused" || state === "select-touch-open" || state === "select-placeholder" ? <SelectExample />
    : undefined;
  if (!example) throw new Error(`Unknown form fixture state: ${String(state)}`);
  return (
    <View
      class="flex-1 items-center justify-center bg-background p-4 text-foreground"
      testID={`form-states-${colorScheme()}${observeFocus && focused() ? "-focused" : ""}`}
      onFocusIn={observeFocus ? () => focused.set(true) : undefined}
      onFocusOut={observeFocus ? () => focused.set(false) : undefined}
    >
      {example}
    </View>
  );
}

setColorScheme(host.params.theme === "dark" ? "dark" : "light");
mount(FormStates);
