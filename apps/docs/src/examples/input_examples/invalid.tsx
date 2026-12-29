import { View, Text, signal } from "nsh";
import { Input } from "nsh/base";

export function Example() {
  const value = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="border border-destructive rounded-lg">
        <Input
          accessibilityState={{ invalid: true }}
          accessibilityLabel="Email"
          placeholder="Email address"
          class="border border-border p-2 rounded-md flex-1"
          value={value()}
          onChange={({ value: text }) => value.set(text)}
        />
      </View>
      <Text class="text-destructive text-sm">Provide a valid email.</Text>
    </View>
  );
}
