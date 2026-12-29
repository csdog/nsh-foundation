import { View, Text, signal } from "nsh";
import { NativeSelect } from "nsh-foundation/native";

export function Example() {
  const selection = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="border border-destructive">
        <NativeSelect
          invalid
          accessibilityLabel="Choose fruit"
          items={[
            { value: "apple", title: "Apple" },
            { value: "pear", title: "Pear" },
            { value: "lime", title: "Lime" },
          ]}
          placeholder="Select a fruit"
          onChange={({ value }) => selection.set(value ?? "")}
        />
      </View>
      <Text class="text-destructive">Required</Text>
      <Text>{selection()}</Text>
    </View>
  );
}
