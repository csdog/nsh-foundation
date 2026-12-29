import { View, Text, signal } from "nsh";
import { Input } from "nsh/base";

export function Example() {
  const value = signal("");
  return (
    <View style={{ direction: "rtl" }} class="gap-3 w-full max-w-96">
      <Text class="text-sm font-medium">RTL</Text>
      <Input
        accessibilityLabel="Email"
        placeholder="Email address"
        class="border border-border p-2 rounded-md flex-1"
        value={value()}
        onChange={({ value: text }) => value.set(text)}
      />
    </View>
  );
}
