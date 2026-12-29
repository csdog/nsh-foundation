import { View, Text, signal } from "nsh";
import { Textarea } from "nsh-foundation/native";

export function Example() {
  const value = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <Text class="text-sm font-medium">Textarea</Text>
      <Textarea
        accessibilityLabel="Message"
        placeholder="Write a message"
        value={value()}
        onChange={({ value: text }) => value.set(text)}
      />
    </View>
  );
}
