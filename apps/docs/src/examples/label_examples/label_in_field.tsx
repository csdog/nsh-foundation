import { View, Text } from "nsh";
import { Input } from "nsh/base";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <Text class="font-medium">Email</Text>
      <Input
        class="border border-border rounded-md px-3 py-2"
        placeholder="Email address"
        keyboardType="email-address"
      />
    </View>
  );
}
