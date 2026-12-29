import { View, Text, signal } from "nsh";
import { Textarea } from "nsh-foundation/native";

export function Example() {
  const value = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="gap-2 border border-border p-2 rounded-lg flex-row items-center">
        <Text>@</Text>
        <Textarea
          accessibilityLabel="Message"
          placeholder="Write a message"
          value={value()}
          onChange={({ value: text }) => value.set(text)}
        />
      </View>
    </View>
  );
}
