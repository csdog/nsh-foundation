import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";
import { Input } from "nsh/base";

export function Example() {
  const value = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="gap-2 border border-border p-2 rounded-lg flex-row items-center">
        <Text>@</Text>
        <Input
          accessibilityLabel="Email"
          placeholder="Email address"
          class="border border-border p-2 rounded-md flex-1"
          value={value()}
          onChange={({ value: text }) => value.set(text)}
        />
        <Button onPress={() => value.set("")}>
          <Text>Clear</Text>
        </Button>
      </View>
    </View>
  );
}
