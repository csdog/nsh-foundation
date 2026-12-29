import { View, Text, signal } from "nsh";
import { NativeSelect } from "nsh-foundation/native";

export function Example() {
  const selection = signal("");
  return (
    <View style={{ direction: "rtl" }} class="gap-3 w-full max-w-96">
      <NativeSelect
        accessibilityLabel="Choose fruit"
        items={[
          { value: "apple", title: "Apple" },
          { value: "pear", title: "Pear" },
          { value: "lime", title: "Lime" },
        ]}
        placeholder="Select a fruit"
        onChange={({ value }) => selection.set(value ?? "")}
      />
      <Text>{selection()}</Text>
    </View>
  );
}
