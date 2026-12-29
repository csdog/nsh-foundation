import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";
import { Input } from "nsh/base";

export function Example() {
  const selected = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="flex-row items-center gap-1">
        <Input
          class="border border-border rounded-md px-3 py-2"
          placeholder="Email address"
          keyboardType="email-address"
        />
        <Button onPress={() => selected.set("Send")}>
          <Text>Send</Text>
        </Button>
      </View>
      <Text>{selected()}</Text>
    </View>
  );
}
