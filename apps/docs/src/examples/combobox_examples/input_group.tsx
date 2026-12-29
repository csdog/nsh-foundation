import { View, Text, signal } from "nsh";
import { Combobox } from "nsh/base";

export function Example() {
  const selection = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="flex-row items-center gap-2">
        <Text>Fruit</Text>
        <Combobox
          items={[
            { value: "apple", title: "Apple", group: "Orchard" },
            { value: "pear", title: "Pear", group: "Orchard" },
            { value: "lime", title: "Lime", group: "Citrus" },
          ]}
          placeholder="Select a fruit"
          onChange={({ value }) => selection.set(value.join(", "))}
        />
      </View>
      <Text>{selection()}</Text>
    </View>
  );
}
