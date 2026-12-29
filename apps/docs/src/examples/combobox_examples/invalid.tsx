import { View, Text, signal } from "nsh";
import { Combobox } from "nsh/base";

export function Example() {
  const selection = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <View
        class="border border-destructive"
        role="group"
        accessibilityState={{ invalid: true }}
        accessibilityDescription="Please choose a fruit."
      >
        <Combobox
          accessibilityLabel="Fruit (required, invalid selection)"
          items={[
            { value: "apple", title: "Apple" },
            { value: "pear", title: "Pear" },
            { value: "lime", title: "Lime" },
          ]}
          placeholder="Select a fruit"
          onChange={({ value }) => selection.set(value.join(", "))}
        />
      </View>
      <Text class="text-destructive">Required</Text>
      <Text>{selection()}</Text>
    </View>
  );
}
