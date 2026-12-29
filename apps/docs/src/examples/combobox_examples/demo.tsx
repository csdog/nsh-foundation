import { View, Text, signal } from "nsh";
import { Combobox } from "nsh/base";

export function Example() {
  const selection = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <Combobox
        cleanable
        items={[
          { value: "apple", title: "Apple" },
          { value: "pear", title: "Pear" },
          { value: "lime", title: "Lime" },
        ]}
        placeholder="Search for fruit"
        onChange={({ value }) => selection.set(value.join(", "))}
      />
      <Text>{selection()}</Text>
    </View>
  );
}
