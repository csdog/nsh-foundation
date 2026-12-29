import { View, Text, signal } from "nsh";
import { NativeSelect } from "nsh-foundation/native";

export function Example() {
  const selection = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <NativeSelect
        accessibilityLabel="Choose fruit"
        items={[
          { value: "apple", title: "Apple", group: "Orchard" },
          { value: "pear", title: "Pear", group: "Orchard" },
          { value: "lime", title: "Lime", group: "Citrus" },
        ]}
        placeholder="Select a fruit"
        onChange={({ value }) => selection.set(value ?? "")}
      />
      <Text>{selection()}</Text>
    </View>
  );
}
