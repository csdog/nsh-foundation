import { colorScheme, host, Keyboard, keyboardFrame, mount, safeArea, setColorScheme, signal, View } from "nsh";
import {
  CheckboxExample, CollapsibleExample, ComboboxExample, CommandExample, GalleryVariant,
  RadioGroupExample, SelectExample, SliderExample, ToggleExample, ToggleGroupExample,
} from "nsh-foundation/native";

function CommandTouchFixture() {
  const focused = signal(false);
  const dismissals = signal(0);
  return <>
    <View class="w-full items-center" testID="command-touch-palette"
      onFocusIn={() => focused.set(true)} onFocusOut={() => focused.set(false)}>
      <CommandExample />
    </View>
    <View class="absolute left-8 top-24 h-10 w-10" focusable={false} testID="command-touch-dismiss-keyboard"
      accessibilityLabel={`Command keyboard ${focused() ? "focused" : "unfocused"}, height ${keyboardFrame().height}, dismissals ${dismissals()}`}
      onPress={() => {
        dismissals.set(dismissals() + 1);
        Keyboard.dismiss();
      }} />
  </>;
}

function FormStates() {
  const state = host.params.state;
  const basicInput = state === "input-empty" || state === "input-focused";
  const invalidTextarea = state === "textarea-invalid";
  const linuxInput = (basicInput || invalidTextarea) && host.params.linuxInput === "true";
  const observeFocus = !linuxInput && (basicInput || invalidTextarea || state === "input-keyboard-focus-ring"
    || state === "select-placeholder" || state === "switch-focus" || state === "checkbox-unchecked");
  const iosSearch = state === "input-group-search-submitted" && host.params.iosSearch === "true";
  const iosCombobox = state === "combobox-filtered" && host.params.iosCombobox === "true";
  const focused = signal(false);
  const parked = signal(false);
  const searchDismissRequests = signal(0);
  const searchFocus = (value: boolean) => {
    focused.set(value);
    console.log(`iOS Search preview focus ${JSON.stringify({ theme: colorScheme(), focused: value,
      keyboardHeight: keyboardFrame().height })}`);
  };
  const example = state === "checkbox-focused" ? <GalleryVariant variant="variant_checkbox_basic" />
    : state === "checkbox-unchecked" ? <CheckboxExample />
    : state === "checkbox-disabled" ? <GalleryVariant variant="variant_checkbox_disabled" />
    : state === "input-disabled" ? <GalleryVariant variant="variant_input_disabled" />
    : state === "input-keyboard-focus-ring" ? <GalleryVariant variant="baseline_input_mobile_focus" />
    : basicInput ? <GalleryVariant variant="variant_input_basic" />
    : state === "switch-focus" || state === "switch-on" ? <GalleryVariant variant="variant_switch_switch_demo" />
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
    : state === "command-touch-filtered" ? <CommandTouchFixture />
    : state === "select-focused" || state === "select-touch-open" || state === "select-placeholder" ? <SelectExample />
    : undefined;
  if (!example) throw new Error(`Unknown form fixture state: ${String(state)}`);
  return (
    <View
      class={iosCombobox
        ? "flex-1 items-center justify-start bg-background px-4 pt-32 pb-4 text-foreground"
        : "flex-1 items-center justify-center bg-background p-4 text-foreground"}
      testID={`form-states-${colorScheme()}${observeFocus && focused() ? "-focused" : ""}`}
      accessibilityLabel={iosCombobox ? JSON.stringify({ keyboardFrame: keyboardFrame(), safeArea: safeArea() }) : undefined}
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
      </> : iosSearch ? <>
        <View class="w-full items-center" testID="search-preview-focus-scope"
          accessibilityLabel={focused() ? "Search preview focused" : "Search preview unfocused"}
          onFocusIn={() => searchFocus(true)}
          onFocusOut={() => searchFocus(false)}>
          {example}
        </View>
        <View class="absolute top-24 left-8 h-10 w-10" focusable={false}
          testID="search-dismiss-keyboard"
          accessibilityLabel={`Search dismiss requests ${searchDismissRequests()}, keyboard height ${keyboardFrame().height}`}
          onPress={(event) => {
            searchDismissRequests.set(searchDismissRequests() + 1);
            console.log(`iOS Search dismiss requested ${JSON.stringify({ theme: colorScheme(),
              request: searchDismissRequests(), page: event.pagePosition, keyboardHeight: keyboardFrame().height })}`);
            Keyboard.dismiss();
          }} />
      </> : example}
    </View>
  );
}

setColorScheme(host.params.theme === "dark" ? "dark" : "light");
mount(FormStates);
