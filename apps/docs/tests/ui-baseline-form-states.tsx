import { colorScheme, host, Keyboard, mount, setColorScheme, signal, View } from "nsh";
import {
  CheckboxExample, CollapsibleExample, ComboboxExample, CommandExample, GalleryVariant,
  RadioGroupExample, SelectExample, SliderExample, ToggleExample, ToggleGroupExample,
} from "nsh-foundation/native";

function FormStates() {
  const state = host.params.state;
  const basicInput = state === "input-empty" || state === "input-focused";
  const invalidTextarea = state === "textarea-invalid";
  const linuxInput = (basicInput || invalidTextarea) && host.params.linuxInput === "true";
  const observeFocus = !linuxInput && (basicInput || invalidTextarea || state === "input-keyboard-focus-ring"
    || state === "select-placeholder" || state === "switch-focus" || state === "checkbox-unchecked");
  const iosSearch = host.params.iosSearch === "true";
  const focused = signal(false);
  const parked = signal(false);
  const example = state === "checkbox-focused" ? <GalleryVariant variant="variant_checkbox_basic" />
    : state === "checkbox-unchecked" ? <CheckboxExample />
    : state === "checkbox-disabled" ? <GalleryVariant variant="variant_checkbox_disabled" />
    : state === "input-disabled" ? <GalleryVariant variant="variant_input_disabled" />
    : state === "input-keyboard-focus-ring" ? <GalleryVariant variant="baseline_input_mobile_focus" />
    : basicInput ? <GalleryVariant variant="variant_input_basic" />
    : state === "switch-focus" ? <GalleryVariant variant="variant_switch_switch_demo" />
    : state === "switch-disabled" ? <GalleryVariant variant="variant_switch_disabled" />
    : state === "radio-group-compact" ? <RadioGroupExample />
    : state === "radio-group-disabled" ? <GalleryVariant variant="variant_radio_group_disabled" />
    : state === "select-disabled" ? <GalleryVariant variant="variant_select_disabled" />
    : state === "select-invalid" ? <GalleryVariant variant="variant_select_invalid" />
    : state === "textarea-disabled" ? <GalleryVariant variant="baseline_textarea_disabled" />
    : invalidTextarea ? <GalleryVariant variant="baseline_textarea_invalid" />
    : state === "toggle-pressed" ? <ToggleExample />
    : state === "slider-disabled" ? <GalleryVariant variant="variant_slider_disabled" />
    : state === "slider-keyboard-value-changed" || state === "slider-touch-dragged" ? <SliderExample />
    : state === "collapsible-open" ? <CollapsibleExample />
    : state === "toggle-group-bold" ? <View class="items-center"><ToggleGroupExample /></View>
    : state === "progress-label" ? <GalleryVariant variant="variant_progress_label" />
    : state === "input-group-search-submitted" ? <GalleryVariant variant="variant_input_group_button" />
    : state === "input-otp-controlled-edited" ? <GalleryVariant variant="variant_input_otp_controlled" />
    : state === "combobox-filtered" ? <ComboboxExample />
    : state === "command-filtered" ? <CommandExample />
    : state === "select-focused" || state === "select-touch-open" || state === "select-placeholder" ? <SelectExample />
    : undefined;
  if (!example) throw new Error(`Unknown form fixture state: ${String(state)}`);
  return (
    <View
      class="flex-1 items-center justify-center bg-background p-4 text-foreground"
      testID={`form-states-${colorScheme()}${observeFocus && focused() ? "-focused" : ""}`}
      accessibilityLabel={iosSearch ? (focused() ? "Search field focused" : "Search field unfocused") : undefined}
      onFocusIn={observeFocus || iosSearch ? () => focused.set(true) : undefined}
      onFocusOut={observeFocus || iosSearch ? () => focused.set(false) : undefined}
      onPress={iosSearch ? (event) => {
        // The fixture's outer padding provides a background tap to dismiss the keyboard.
        if (event.pagePosition.x > 0 && event.pagePosition.x < 12) Keyboard.dismiss();
      } : undefined}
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
