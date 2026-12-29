import { View, Text, signal } from "nsh";
import { Combobox } from "nsh/base";

export function Example() {
  const selection = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <Combobox
        items={[
          { value: "apple", title: "Apple" },
          { value: "pear", title: "Pear" },
          { value: "lime", title: "Lime" },
        ]}
        placeholder="Select a fruit"
        renderItem={({ title }) => <Text>• {title}</Text>}
        onChange={({ value }) => selection.set(value.join(", "))}
      />
      <Text>{selection()}</Text>
    </View>
  );
}
