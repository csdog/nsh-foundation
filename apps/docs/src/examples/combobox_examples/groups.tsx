import { View, Text, signal } from "nsh";
import { Combobox } from "nsh/base";

export function Example() {
  const selection = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <Combobox
        items={[
          { value: "apple", title: "Apple", group: "Orchard" },
          { value: "pear", title: "Pear", group: "Orchard" },
          { value: "lime", title: "Lime", group: "Citrus" },
        ]}
        placeholder="Select a fruit"
        onChange={({ value }) => selection.set(value.join(", "))}
      />
      <Text>{selection()}</Text>
    </View>
  );
}
