import { View, Text, signal } from "nsh";
import { Input } from "nsh/base";

export function Example() {
  const value = signal("");
  const touched = signal(false);
  const invalid = () => touched() && !value().trim();
  return (
    <View class="gap-3 w-full max-w-96">
      <Text class="text-sm font-medium">Required Field *</Text>
      <Input
        accessibilityLabel="Required Field"
        accessibilityState={{ invalid: invalid() }}
        onSubmit={() => touched.set(true)}
        onBlur={() => touched.set(true)}
        placeholder="This field is required"
        class="border border-border p-2 rounded-md"
        value={value()}
        onChange={({ value: text }) => value.set(text)}
      />
      {invalid() && (
        <Text class="text-destructive" accessibilityLiveRegion="polite">
          This field is required.
        </Text>
      )}
    </View>
  );
}
