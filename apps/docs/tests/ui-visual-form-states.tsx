import { colorScheme, host, mount, setColorScheme, View } from "nsh";
import { CheckboxExample, GalleryVariant, SelectExample } from "nsh-foundation/native";

const examples = {
  checkbox: () => <CheckboxExample />,
  "input-basic": () => <GalleryVariant variant="variant_input_basic" />,
  "input-disabled": () => <GalleryVariant variant="variant_input_disabled" />,
  "input-error": () => <GalleryVariant variant="variant_input_field_group" />,
  "input-value": () => <GalleryVariant variant="variant_input_field_group" />,
  select: () => <SelectExample />,
  "narrow-form": () => (
    <View class="w-full items-center gap-6">
      <GalleryVariant variant="variant_input_basic" />
      <CheckboxExample />
    </View>
  ),
};

const scenario = host.params.scenario as keyof typeof examples;
if (!Object.hasOwn(examples, scenario)) throw new Error("Select a known Web form fixture");
const Example = examples[scenario];
setColorScheme(host.params.theme === "light" || host.params.theme === "dark" ? host.params.theme : "system");
mount(() => (
  <View class="flex-1 items-center justify-center bg-background p-4 text-foreground"
    testID={`visual-form-${scenario}-${colorScheme()}`}>
    <Example />
  </View>
));
