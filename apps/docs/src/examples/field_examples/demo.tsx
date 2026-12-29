import { View, Text, signal } from "nsh";
import { Input } from "nsh/base";

export function Example() {
  const value = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <Text class="text-sm font-medium">Contact email</Text>
      <Input
        accessibilityLabel="Email"
        placeholder="Contact email"
        class="border border-border p-2 rounded-md flex-1"
        value={value()}
        onChange={({ value: text }) => value.set(text)}
      />
      <Text class="text-muted-foreground">
        We will use this address to contact you.
      </Text>
    </View>
  );
}
