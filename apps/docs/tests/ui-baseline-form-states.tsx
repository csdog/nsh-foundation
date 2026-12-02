import { colorScheme, host, mount, setColorScheme, signal, View } from "nsh";
import { GalleryVariant, SelectExample } from "nsh-foundation/native";

function FormStates() {
  const state = host.params.state;
  const linuxInput = state === "input-empty" && host.params.linuxInput === "true";
  const observeFocus = !linuxInput && (state === "input-empty" || state === "select-placeholder");
  const focused = signal(false);
  const parked = signal(false);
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
      {linuxInput ? <>
        <View class="absolute left-4 top-4 h-4 w-4" focusable
          testID={parked() ? "input-parking-focused" : "input-parking"}
          onFocus={() => parked.set(true)} onBlur={() => parked.set(false)} />
        <View class="w-full items-center" testID={focused() ? "input-field-focused" : "input-field-neutral"}
          onFocusIn={() => focused.set(true)} onFocusOut={() => focused.set(false)}>
          {example}
        </View>
      </> : example}
    </View>
  );
}

setColorScheme(host.params.theme === "dark" ? "dark" : "light");
mount(FormStates);
