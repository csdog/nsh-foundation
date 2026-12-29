import { View, Text, signal } from "nsh";
import { Input } from "nsh/base";

export function Example() {
  const value = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <Text class="text-sm font-medium">Email address</Text>
      <Input
        accessibilityLabel="Email"
        placeholder="Email address"
        class="border border-border p-2 rounded-md flex-1"
        value={value()}
        onChange={({ value: text }) => value.set(text)}
      />
      <Input
        class="border border-border rounded-md px-3 py-2"
        placeholder="Full name"
        keyboardType="email-address"
      />
    </View>
  );
}
